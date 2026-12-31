"""One test run through the whole game: what the player catches, place by
place, and who has fallen by each split. plgoal3 builds the scorer's boxes,
and the Battle tab's, from these runs.

Ian asked for it on 2026-12-25 and chose it the same day ("let's do A").
Until then a run took a random way to catch at each place, every way as
likely as the next, on one string of dice, and nobody ever died. The study
behind each rule here is https://claude.ai/artifact/FSzCneGsv4QuFydZgWshKv.

The dice. Every place has its own: the draw at a place hangs on the run's
number, the place and the species, and on nothing else (luck). So a change to
one encounter table moves the catches at that place, and only what follows
from them. On the old string, moving Rotom to a later split changed 41 of box
1's 81 catches.

The player. At half the places (STEERS) it takes what comes: the grass at an
hour of the day chosen by the dice, or, where there is no grass, any other way
open. At the other half it steers: it weighs every way open, repels included
(one before Gardenia, then freely, as the Likelihood tab has it), and takes
the one that is worth most on average, or the best of a choice such as the
fossils. What a Pokemon is worth to it is

- the encounter tool's rating (values.json),
- its own taste, a fixed number of points a family gets for the whole run, so
  that three runs do not chase the same favourites, and
- what the Pokemon adds to the answers its box has for the bosses of this
  split and the next two (Plan).

Nobody waits for Surf or a rod (Ian, 2026-10-15): a place is caught at as soon
as any way of catching there is open.

The fallen (Ian, 2026-12-29). Each split takes its share of the box (FALLS, 47
by the League), and each death happens in one of the split's required fights: a
boss costs ten times what another trainer does (BOSS). Half the time it takes
one of the Pokemon the player would bring to the split's bosses, by how often
each is in a good six on paper (favoured), and half the time anyone alive,
since a played-out run also loses Pokemon it would not have picked. The third,
the eighth and the fifteenth death each buy a comeback spin, whose Pokemon
comes from a fallen one's place (docs/oxide/comeback-spin.md). A Pokemon still
fights in the fight it falls in and is gone from the next. The player does not
plan around its losses. Until then the dead came from the half of the living
the encounter tool rates highest, every one as likely as the next, and were
gone only from the next split on, with no spins. The study is
https://claude.ai/artifact/6teiXmykgp9yhvkm7vSND7.

The natures and IVs (Ian, 2026-12-30, on a card: "Yes, roll them"). Every
catch has a nature and six IVs rolled as the game rolls them, on dice of its
own (born), for the whole run and through its evolutions. The starter, the
eggs, the fossils and the other plain gifts roll as a wild catch does, because
the game rolls them too. The five trades and the day care's Floette come as the
game sets them (set_ones). The player does not weigh them when it catches, and
the draw of the dead does not see them: the survey is of every Pokemon with a
neutral nature and IVs of 15, which until then was what the boxes had. The study
is https://claude.ai/artifact/2tJSe1LccRW7gjjEdvqtaB.

The three runs. A random three can sit far from the average run: seeds 1 to 3
were half a standard deviation or more off at 14 of 44 bosses. So the runs
are picked: --pick rolls 5,000 and takes the few that together sit closest to
the average at every boss, one starter each in turn. Their natures and IVs are
picked too: --rolls tries 300 sets on each run and keeps those that bring the
three closest to the average run with rolls of its own. run_plan.json keeps the
picked runs, their sets of rolls, and what the player knows about the bosses (the survey). Both
stay as they are when a team or a table changes, so that a reading before and
after a change is on the same boxes. Refresh them only on purpose, after a big
change to the encounters or the teams, since it puts every reading on a new
scale:

    PYTHONPATH=. python3 -m tools.oxide.balance.plrun --survey    # what every Pokemon does to every boss
    PYTHONPATH=. python3 -m tools.oxide.balance.plrun --pick      # the runs to read on, and their rolls
    PYTHONPATH=. python3 -m tools.oxide.balance.plrun --rolls     # only the rolls of the runs as picked (20 minutes on four cores)
    PYTHONPATH=. python3 -m tools.oxide.balance.plrun --check     # how far the picked runs sit from the average
"""
import argparse
import collections
import functools
import hashlib
import json
import math
import multiprocessing
import os
import sys

from ..encounters import dex, likelihood
from . import data, pboxes, pool

PLAN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_plan.json")
LAST = "League"             # a run is rolled over every capture place of the game
STEERS = 0.5                # the share of places where the player steers
TASTE = 15.0                # one standard deviation of a run's taste for a family, in rating points
ANSWER = 60.0               # rating points for the plan's score, whose whole range is about one
AHEAD = (1.0, 0.7, 0.4)     # how much the bosses of this split and the next two count in the plan
# Who falls in each split: Ian's target is about 50 dead by the credits, 40 to
# bosses and 10 to everyone else, and the League's own deaths do not count.
FALLS = dict(zip(pool.SPLITS, (3, 3, 4, 4, 6, 8, 5, 6, 5, 1, 2, 0)))
BOSS = 10                   # what a boss costs beside another required trainer, from his 40 dead to bosses and 10 to the rest
PICKED = 0.5                # the share of the deaths that takes one of the Pokemon picked for the bosses
TRIES, UNSURE = 10, 0.6     # good sixes a boss is given, and how unsure the player is of a margin
PARTY = 6                   # a run down to a party of six or fewer waits with a death
PRICES = 3, 8, 15           # the deaths that buy the first, the second and the third comeback spin
HOME = "Route 201"          # the place that stands behind a starter
STATS = ("hp", "at", "df", "sp", "sa", "sd")
SETS, AVERAGE = 300, 1000   # sets of natures and IVs tried on each picked run, and the runs their average is taken over
# The Pokemon the game hands over with a nature and IVs of its own: the day
# care's Floette, and the five trades, each by the place of its trader.
DAY_CARE = {("Pok\u00e9mon Day Care", "SPECIES_FLOETTE"): ("Hardy", dict.fromkeys(STATS, 31))}
TRADERS = {"SPECIES_POPPLIO": "Eterna City", "SPECIES_VULLABY": "Oreburgh City", "SPECIES_CHATOT": "Canalave City",
           "SPECIES_SUICUNE": "Snowpoint City", "SPECIES_MELOETTA": "Route 226"}
WILD = ("land", "surf", "old_rod", "good_rod", "super_rod", "honey")


# ---- the dice ---------------------------------------------------------------------------------------------

def luck(*key):
    """A number between 0 and 1 that hangs on these words alone."""
    h = hashlib.blake2b("/".join(map(str, key)).encode(), digest_size=8).digest()
    return (int.from_bytes(h, "big") + 0.5) / 2 ** 64


def bell(*key):
    """The same, from a normal distribution around 0."""
    return math.sqrt(-2 * math.log(luck(*key, "a"))) * math.cos(2 * math.pi * luck(*key, "b"))


def draw(run, place, shares, barred):
    """The species caught here, by the table's own odds among those not
    barred. Each species races on its own number and the first home wins, which
    gives exact odds, and leaves the winner alone unless its own share, or a
    faster species, changes."""
    race = [(-math.log(luck(run, place, sp)) / p, sp) for sp, p in shares.items() if p > 0 and not barred(sp)]
    return min(race)[1] if race else None


# ---- what the player knows of the bosses ---------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def saved():
    with open(PLAN) as fh:
        return json.load(fh)


# The survey keeps a margin as one letter: how a Pokemon fares against one
# enemy, from -3 to 3 in tenths, and a space where it cannot be had by then.
def letter(margin):
    return chr(ord("0") + round((max(-3.0, min(3.0, margin)) + 3) * 10))


def margin(c):
    return -3.0 if c == " " else (ord(c) - ord("0")) / 10 - 3


class Plan:
    """What a Pokemon adds to the answers a box has. The survey gives each
    Pokemon's margin against each enemy of each boss. A box's score is its best
    margin against each enemy, a little for a second answer and a fine for an
    enemy nobody beats, as the scorer's own screen of a six has it."""

    def __init__(self, survey):
        self.fares = survey["fares"]
        self.columns = {}       # {split number: [(column, weight)]}
        for now in range(len(pool.SPLITS)):
            cols, at = [], 0
            for b in survey["bosses"]:
                ahead = pool.split_index(b["split"]) - now
                if 0 <= ahead < len(AHEAD):
                    cols += [(at + i, AHEAD[ahead] / b["columns"]) for i in range(b["columns"])]
                at += b["columns"]
            whole = sum(w for _c, w in cols) or 1
            self.columns[now] = [(c, w / whole) for c, w in cols]
        self.rows = {}
        self.known = (None, None)

    def row(self, sp, now):
        if (sp, now) not in self.rows:
            fares = self.fares.get(sp)
            self.rows[sp, now] = fares and [margin(fares[c]) for c, _w in self.columns[now]]
        return self.rows[sp, now]

    def best_two(self, box, now):
        """The box's best and second margin against each enemy ahead."""
        key = (now, tuple(box))
        if self.known[0] != key:
            rows = [r for r in (self.row(sp, now) for sp in box) if r] + [[-3.0] * len(self.columns[now])] * 2
            self.known = (key, [sorted(col, reverse=True)[:2] for col in zip(*rows)])
        return self.known[1]

    def points(self, sp, box, now):
        mine = self.row(sp, now)
        if not mine:
            return 0.0      # placed since the survey: the player goes by its rating alone
        score = lambda best, second: best + 0.3 * max(0.0, second) - 2 * (best <= 0)
        gain = 0.0
        for m, (best, second), (_c, w) in zip(mine, self.best_two(box, now), self.columns[now]):
            if m > second:
                gain += w * (score(max(m, best), min(m, best)) - score(best, second))
        return ANSWER * gain


@functools.lru_cache(maxsize=None)
def plan():
    return Plan(saved())


# ---- the run ----------------------------------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def world():
    """(context, {place: its grass at each hour})."""
    ctx = pboxes.context(LAST)
    return ctx, likelihood._walks(ctx["root"], ctx["rank"])


@functools.lru_cache(maxsize=None)
def line(sp):
    return dex.line_of(world()[0]["root"], sp)


@functools.lru_cache(maxsize=None)
def rating(sp):
    return world()[0]["values"].pref(sp)


class Player:
    """One run's box as it grows, and what it thinks of a Pokemon."""

    def __init__(self, run):
        self.run, self.box, self.owned, self.drawn, self.worths, self.repelled = run, [], set(), set(), [], False

    def barred(self, sp):
        """The dupes clause, and a legendary met only once."""
        return line(sp) in self.owned or sp in self.drawn

    def worth(self, sp, now):
        return max(1.0, rating(sp) + TASTE * bell(self.run, "taste", line(sp)) + plan().points(sp, self.box, now))

    def value(self, option, now):
        """What this way of catching is worth on average, a Pokemon that would
        make the box's best six counting a quarter of its lead extra; the best
        one of a choice."""
        sixth = self.worths[5] if len(self.worths) > 5 else 0
        live = {sp: p for sp, p in option.shares.items() if p > 0 and not self.barred(sp)}
        if not live:
            return 0.0
        each = {}
        for sp in live:
            v = self.worth(sp, now)
            each[sp] = v + 0.25 * max(0.0, v - sixth)
        if option.kind == "choice":
            return max(each.values())
        return sum(p * each[sp] for sp, p in live.items()) / sum(live.values())

    def take(self, sp, now):
        self.worths = sorted(self.worths + [self.worth(sp, now)], reverse=True)
        self.box.append(sp)
        self.owned.add(line(sp))


def comes(me, place, ways, walks):
    """What comes to a player who does not choose: the grass first, else any
    other way, whichever the dice put first of those with something new."""
    for group in (walks, [o for o in ways if o.kind != "land" and o.repel is None]):
        for o in sorted(group, key=lambda o: luck(me.run, place, "way", o.label, o.split)):
            if any(not me.barred(sp) for sp in o.shares):
                return o
    return None


def steered(me, ways, now, later):
    """The way worth most. Before Gardenia the player has one repel, and keeps
    it where a place still to come gains more by it (`later`, their ways)."""
    def gain(ways):
        best = lambda some: max((me.value(o, now) for o in some), default=0.0)
        return best(o for o in ways if o.repel is not None) - best(o for o in ways if o.repel is None)
    if now == 0 and (me.repelled or any(gain(w) > gain(ways) for w in later)):
        ways = [o for o in ways if o.repel is None]
    worth, _i, pick = max(((me.value(o, now), -i, o) for i, o in enumerate(ways)), default=(0, 0, None))
    if now == 0 and worth > 0 and pick.repel is not None:
        me.repelled = True
    return pick if worth > 0 else None


@functools.lru_cache(maxsize=None)
def visits(run):
    """[(species, split number, place)] in the order caught, the starter first
    (its split None)."""
    ctx, walks = world()
    rank, me = ctx["rank"], Player(run)
    starters, home = ctx["starter_src"]["pool"], ctx["starter_src"].get("capture_area") or "Route 201"
    out = [(starters[(run - 1) % len(starters)], None, home)]
    me.take(out[0][0], 0)
    steers = {a["name"]: luck(run, a["name"], "steer") < STEERS for a in ctx["areas"]}
    waiting = [a for a in ctx["areas"] if a["name"] != home]
    for now in range(len(pool.SPLITS)):
        # What a place offers by now. A trade that costs a Pokemon is no catch
        # (plgoal3.trade_offers).
        ways = {a["name"]: [o for o in a["options"] if rank.get(o.split, 99) <= now and not o.requires] for a in waiting}
        due = [a for a in waiting if rank.get(a["split"], 99) <= now and ways[a["name"]]]
        for i, a in enumerate(due):
            name = a["name"]
            if steers[name]:
                later = [ways[b["name"]] for b in due[i + 1:] if steers[b["name"]]] if now == 0 else []
                pick = steered(me, ways[name], now, later)
            else:
                pick = comes(me, name, ways[name], [o for o in walks.get(name, []) if rank[o.split] <= now])
            if pick is None:
                continue        # nothing new here yet: back when more is open
            if pick.kind == "choice" and steers[name]:
                sp = max((s for s in pick.shares if not me.barred(s)), key=lambda s: me.worth(s, now))
            else:
                sp = draw(run, name, pick.shares, me.barred)
            waiting.remove(a)
            if (name, sp) in pboxes.HELD_BACK:
                continue
            if pick.kind == "legendary":
                me.drawn.add(sp)
            me.take(sp, now)
            out.append((sp, now, name))
    return tuple(out)


# ---- the fallen, and the comeback spins ---------------------------------------------------------------------

# falls: {species: the fight it falls in}. spins: [Spin]. A fight is its number
# in plgoal3.must_fight.
Fate = collections.namedtuple("Fate", "falls spins")
Spin = collections.namedtuple("Spin", "species came place fell")
Spin.__doc__ = "A comeback spin: what it gave, the fight it came after, the place of its reel and the fallen one that set it."


@functools.lru_cache(maxsize=None)
def fights_of(now):
    """[(number, what it costs beside the split's others, the fight)] of this
    split's required fights."""
    from . import plgoal3 as goal
    return [(n, BOSS if x.boss else 1, x) for n, x in enumerate(goal.must_fight()) if x.split == now]


@functools.lru_cache(maxsize=None)
def columns():
    """{boss: (its first column in the survey, the one after its last)}."""
    out, at = {}, 0
    for b in saved()["bosses"]:
        out[b["slug"]] = at, at + b["columns"]
        at += b["columns"]
    return out


@functools.lru_cache(maxsize=None)
def margins(sp):
    """A Pokemon's margin at every column of the survey, its worst where the
    survey has not met it."""
    import numpy as np
    row = saved()["fares"].get(sp)
    return np.array([margin(c) for c in row]) if row else np.full(max(b for _a, b in columns().values()), -3.0)


def bells(count, *key):
    """That many numbers from a normal distribution, that hang on these words
    alone."""
    import numpy as np
    raw = hashlib.shake_256("/".join(map(str, key)).encode()).digest(16 * count)
    u = (np.frombuffer(raw, ">u8").astype(float) + 0.5) / 2 ** 64
    return np.sqrt(-2 * np.log(u[:count])) * np.cos(2 * np.pi * u[count:])


def favoured(run, now, box):
    """{species: how often it is in a good six for this split's bosses}. Each
    boss is given TRIES sixes, the best on paper by a player who is a little
    unsure of every Pokemon and of every match-up. Empty for a split with no
    boss in the survey. `box` is [(species, the first fight it can be at)]."""
    import numpy as np
    out, bosses = collections.Counter(), [(n, x.boss) for n, _w, x in fights_of(now) if x.boss in columns()]
    for n, slug in bosses:
        a, b = columns()[slug]
        here = [sp for sp, since in box if since <= n]
        if not here:
            continue
        noise = np.array([bells(TRIES * (1 + b - a), run, "six", slug, sp) for sp in here]).reshape(len(here), TRIES, -1)
        table = np.array([margins(sp)[a:b] for sp in here])[:, None] + UNSURE * (noise[:, :, :1] + noise[:, :, 1:])
        for six in sixes(table.transpose(1, 0, 2))[0]:
            out.update({here[i]: 1 / TRIES / len(bosses) for i in six})
    return out


def moments(run, now):
    """[the fight each of this split's deaths happens in]. The deaths are
    spread evenly over what the split's fights cost."""
    todo, split = fights_of(now), pool.SPLITS[now]
    whole, out = sum(w for _n, w, _x in todo), []
    for j in range(FALLS[split]):
        left = (j + luck(run, "falls", split, j, "when")) / FALLS[split] * whole
        for n, w, _x in todo:
            left -= w
            if left <= 0:
                break
        out.append(n)
    return out


def since(run, now):
    """[(species, the first required fight of this split it can be at)] of
    the run's catches by the split's end."""
    from . import plgoal3 as goal
    areas, out = {a["name"]: a for a in world()[0]["areas"]}, []
    for sp, at, name in visits(run):
        if (at or 0) > now:
            break
        split, place = (None, None) if at is None else (pool.SPLITS[at], goal.area_place(areas[name]))
        first = next((n for n, _w, x in fights_of(now) if goal.made(split, place, now, x.place, x.closes)), None)
        if first is not None:
            out.append((sp, first))
    return out


@functools.lru_cache(maxsize=None)
def ghost(sp):
    from . import calc, plteam
    return "Ghost" in calc.blob()["poks"][plteam.species_name(sp)]["types"]


def reel(name, now, known):
    """{species: its share} of a comeback spin's reel: the wild Pokemon of
    this place that are no Ghosts and of no family in `known`."""
    ctx, odds = world()[0], collections.Counter()
    for o in next(a for a in ctx["areas"] if a["name"] == name)["options"]:
        if o.kind in WILD and o.repel is None and not o.requires and ctx["rank"].get(o.split, 99) <= now:
            for sp, share in o.shares.items():
                if line(sp) not in known and not ghost(sp):
                    odds[sp] += share
    return odds


def spin(run, k, now, dead, home):
    """(species, place, the fallen one that set the reel) of the run's spin
    number k, or None where no reel holds anything. `dead` is {place: the one
    that fell}, `home` {everything the run ever catches: its place}, those
    still to come too, so that no later catch is a second of its family."""
    known, first = {line(sp) for sp in home}, visits(run)[0][2]
    for name in sorted(dead, key=lambda name: luck(run, name, k, "reel")):
        odds = reel(HOME if name == first else name, now, known)
        if odds:
            return draw(run, f"{name} / spin {k}", odds, lambda sp: False), name, dead[name]
    return None


@functools.lru_cache(maxsize=None)
def fallen(run):
    """Fate: who falls in which fight, and what the comeback spins brought."""
    falls, spins, home = {}, [], {sp: place for sp, _now, place in visits(run)}
    dead, deaths = {}, 0        # {place: the one of it that fell, while nobody has taken its place}
    for now, split in enumerate(pool.SPLITS):
        if not FALLS[split]:
            continue
        box = [(sp, first) for sp, first in since(run, now) if sp not in falls]
        box += [(s.species, s.came + 1) for s in spins if s.species not in falls]
        wanted, last, todo = favoured(run, now, box), fights_of(now)[-1][0], moments(run, now)
        for j, n in enumerate(todo):
            here = lambda n: [sp for sp, first in box if first <= n and sp not in falls]
            while len(here(n)) <= PARTY and n < last:
                n += 1
            odds, whole = here(n), sum(wanted[sp] for sp in here(n))
            odds = {sp: (1 - PICKED if whole else 1) / len(odds) + (PICKED * wanted[sp] / whole if whole else 0) for sp in odds}
            sp = draw(run, f"falls / {split} / {j}", odds, lambda sp: False)
            falls[sp], dead[home[sp]], deaths = n, sp, deaths + 1
            if len(spins) < len(PRICES) and deaths >= PRICES[len(spins)]:
                got = spin(run, len(spins), now, dead, home)
                if got:
                    spins.append(Spin(got[0], n, *got[1:]))
                    home[got[0]] = got[1]
                    del dead[got[1]]
                    box.append((got[0], n + 1))
    return Fate(falls, tuple(spins))


# ---- the natures and IVs --------------------------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def set_ones():
    """{(place, species): (nature, IVs)} of DAY_CARE and the five trades: a
    trade's IVs are its file's (res/npc_trades), and its nature its
    personality's (npc_trade.c)."""
    from . import fightsim as fs
    out, folder = dict(DAY_CARE), os.path.join(data.ROOT, "res", "npc_trades")
    natures = list(fs.NATURES)
    for name in sorted(os.listdir(folder)):
        with open(os.path.join(folder, name)) as fh:
            t = json.load(fh)
        ivs = dict(zip(STATS, (t[k] for k in ("hpIV", "atkIV", "defIV", "speedIV", "spAtkIV", "spDefIV"))))
        out[TRADERS[t["species"]], t["species"]] = natures[t["personality"] % 25], ivs
    return out


def born(run, rolls, place, sp):
    """(nature, {stat: IV}) of what this run catches here, by the `rolls`-th
    set of dice. It hangs on the place alone, so another species there, or a
    change to another place, moves nothing."""
    from . import fightsim as fs
    if (place, sp) in set_ones():
        return set_ones()[place, sp]
    roll = lambda what, sides: int(luck(run, place, what, rolls) * sides)
    return list(fs.NATURES)[roll("nature", 25)], {k: roll(f"{k} IV", 32) for k in STATS}


# ---- the survey, and picking the runs ------------------------------------------------------------------------

def met(slug):
    """This boss before every Pokemon a run could own by it, each with a
    neutral nature and IVs of 15: (its row of plgoal3.fights, their records,
    the fight's state, their keys, its enemies' keys, plteam.matchups)."""
    from . import fightsim as fs, plgoal3 as goal, plteam
    ctx = world()[0]
    f = next(x for x in goal.fights() if x["slug"] == slug)
    starters, first = ctx["starter_src"]["pool"], {}
    start = goal.Catch(starters[0], None, None, None)
    for a in ctx["areas"]:
        for o in a["options"]:
            c = goal.Catch(None, o.split, goal.area_place(a), None)
            if ctx["rank"].get(o.split, 99) <= ctx["rank"][f["split"]] and goal.cut([start, c], f)[1:]:
                for sp in o.shares:
                    if sp not in first or ctx["rank"][o.split] < ctx["rank"][first[sp].split]:
                        first[sp] = c._replace(species=sp, area=sp)
    for sp in starters:
        first[sp] = goal.Catch(sp, None, None, sp)
    caught = [first[sp] for sp in sorted(first)]
    key, v, trainer = goal.met(f, starters[0])
    with goal.neutral():
        recs = goal.records(caught, f, goal.level(f, trainer), 1)
    st, keys, boss_keys, _flags = goal.fight_state(key, recs, fs.player_items(f["split"]), v, slug, f["split"])
    return f, recs, st, keys, boss_keys, plteam.matchups(st, keys, boss_keys)


def survey_one(slug):
    """How every Pokemon a run could own by this boss fares against each of
    its enemies, by the scorer's own screen (plteam.table)."""
    from . import plteam
    f, recs, st, keys, boss_keys, (mine, theirs, speed) = met(slug)
    moves = {k: plteam.pick_moves(st, k, boss_keys, mine) for k in keys}
    table = plteam.table(st, keys, boss_keys, moves, mine, theirs, speed)
    print(f"  {f['name']}: {len(recs)} Pokemon", flush=True)
    return {"slug": slug, "split": f["split"], "columns": len(table[0])}, \
        {r["caught"]: "".join(map(letter, row)) for r, row in zip(recs, table)}


def many(work, todo, procs, chunk=1):
    with multiprocessing.get_context("spawn").Pool(procs) as workers:
        return workers.map(work, todo, chunksize=chunk)


def survey(procs):
    from . import plgoal3 as goal
    boss = {f["slug"] for f in goal.fights() if f["kind"] != goal.ACE}
    got = many(survey_one, [s for s in goal.play_order() if s in boss], procs)
    names = sorted({sp for _b, rows in got for sp in rows})
    return {"bosses": [b for b, _r in got],
            "fares": {sp: "".join(rows.get(sp, " " * b["columns"]) for b, rows in got) for sp in names}}


def on_paper(run):
    """[the best six's paper score at each boss]: how strong the run's box is
    there, by the survey."""
    import numpy as np
    from . import plgoal3 as goal
    fights, out, at = {f["slug"]: f for f in goal.fights()}, [], 0
    whole = goal.run_from(run)
    for b in saved()["bosses"]:
        box = [c.species for c in goal.cut(whole, fights[b["slug"]]) if not c.gives]
        rows = [saved()["fares"][sp][at:at + b["columns"]] for sp in box if sp in saved()["fares"]]
        out.append(best_six(np.array([[margin(c) for c in r] for r in rows])) / b["columns"])
        at += b["columns"]
    return out


def best_six(fares):
    """The score of the best six on paper."""
    return float(sixes(fares[None])[1][0])


def sixes(tables):
    """([the best six of each table, as row numbers], [its score]), built one
    at a time and then swapped while a swap helps. A table is [a Pokemon's
    margin against each enemy], and all of them hold the same Pokemon."""
    import numpy as np
    count, size, width = tables.shape
    each = np.arange(count)

    def with_each(six):
        """The score of these rows with each Pokemon of the box beside them,
        those of the six out of the running."""
        rows = np.concatenate([np.full((count, 2, width), -3.0), tables[each[:, None], six]], 1)
        rows.partition(rows.shape[1] - 2, 1)
        second, best = np.sort(rows[:, -2:], 1).transpose(1, 0, 2)[:, :, None]
        b, s = np.maximum(best, tables), np.where(tables > best, best, np.maximum(second, tables))
        score = (b + 0.3 * np.clip(s, 0, 3) - 2 * (b <= 0)).sum(2)
        score[each[:, None], six] = -np.inf
        return score
    six = np.zeros((count, 0), int)
    for _ in range(min(6, size)):
        score = with_each(six)
        six = np.concatenate([six, score.argmax(1)[:, None]], 1)
    now, moved = score.max(1), True
    while moved:
        moved = False
        for i in range(six.shape[1]):
            score = with_each(np.delete(six, i, 1))
            better = score.max(1) > now + 1e-9
            six[better, i], now = score.argmax(1)[better], np.maximum(now, score.max(1))
            moved = moved or better.any()
    return six, now


def spread(rolled, procs):
    """Each run's paper score at each boss, in standard deviations from the
    average run."""
    import numpy as np
    with multiprocessing.get_context("spawn").Pool(procs) as workers:
        paper = np.array(workers.map(on_paper, range(1, rolled + 1), chunksize=20))
    return (paper - paper.mean(0)) / np.maximum(paper.std(0), 1e-9)


def pick(scores, count):
    """The `count` runs whose average sits closest to the average run's over
    every boss, run k with starter k in turn, none of them a freak, more than
    two standard deviations off at any one boss."""
    sane = [i for i, s in enumerate(scores) if abs(s).max() <= 2]
    return [i + 1 for i in nearest(scores, [[i for i in sane if i % 3 == k % 3] for k in range(count)])]


def nearest(scores, groups):
    """One row of `scores` out of each group, no row twice, whose average sits
    closest to nought over every boss."""
    import numpy as np
    count, groups = len(groups), [np.array(g) for g in groups]
    off = lambda total: ((total / count) ** 2).mean(-1)
    best = None
    for start in range(200):        # from many starts, swap one run at a time while it helps
        got = [int(g[int(luck("pick", start, k) * len(g))]) for k, g in enumerate(groups)]
        now, moved = off(scores[got].sum(0)), True
        while moved:
            moved = False
            for k, g in enumerate(groups):
                rest = got[:k] + got[k + 1:]
                free = g[~np.isin(g, rest)]
                each = off(scores[rest].sum(0) + scores[free])
                if each.min() < now - 1e-12:
                    got[k], now, moved = int(free[each.argmin()]), each.min(), True
        if best is None or now < best[0]:
            best = (now, got)
    return best[1]


# How a nature and IVs move a Pokemon's row on paper. Running the calculator
# for every set of rolls would take days, so the neutral row's damage is moved
# by what the stats do to the game's own damage formula. Where the survey's
# Pokemon and the box's are otherwise the same, 93 to 96 of 100 match-ups came
# out as the calculator has them, at Gardenia, Byron and Saturn 2 (2026-12-30).

def stats_of(sp, level, nature, ivs):
    """{stat: its value}, by the game's formula."""
    from . import fightsim as fs, plteam
    base, (up, down) = plteam.mon_data(sp)["base_stats"], fs.NATURES[nature]
    names = dict(hp="hp", at="attack", df="defense", sp="speed", sa="special_attack", sd="special_defense")
    core = {k: (2 * base[names[k]] + ivs[k]) * level // 100 + (level + 10 if k == "hp" else 5) for k in STATS}
    return {k: v * (110 if k == up else 90 if k == down else 100) // 100 for k, v in core.items()}


def times(mv, level, was, now):
    """How many times the damage a move does once (attack, defence) goes from
    `was` to `now`. A move whose power is not fixed goes by the stats alone."""
    if not mv.power or mv.power <= 1:
        return now[0] / now[1] / (was[0] / was[1])
    before, after = ((2 * level // 5 + 2) * mv.power * a // d // 50 + 2 for a, d in (was, now))
    return after / before


def boxes_of(job):
    """[[(species, nature, IVs)] at each boss] for one run by one set of rolls."""
    from . import plgoal3 as goal
    run, rolls = job
    fights, whole = {f["slug"]: f for f in goal.fights()}, goal.run_from(run)
    has = {c: (c.species, *born(run, rolls, c.area, c.species)) for c in whole if not c.gives}
    return [[has[c] for c in goal.cut(whole, fights[b["slug"]]) if c in has] for b in saved()["bosses"]]


def rolled_one(job):
    """[the best six's paper score at this boss] for each of these boxes."""
    import numpy as np
    from . import fightsim as fs, plfeat, plteam
    slug, boxes = job
    _f, recs, st, keys, foes, (mine, _theirs, speed) = met(slug)
    who, w = {r["caught"]: (k, r) for r, k in zip(recs, keys)}, sorted({x for x, _a, _d in st["rows"]}, key=str)[0]
    info, plain = st["info"], dict.fromkeys(STATS, 15)
    uses = lambda n: (("at", "atk"), ("df", "def")) if fs.move(n).cat == "Physical" else (("sa", "spa"), ("sd", "spd"))
    hits = {}       # {(enemy, member): [(share of its HP, the move)]}
    for e in foes:
        for k in keys:
            row = st["rows"].get((w, e, k)) or st["rows"].get((None, e, k))
            hits[e, k] = [(plfeat._expected(row["moves"].get(n), fs.move(n), info.get(e)) / info[k]["hp"], n)
                          for n in st["moves"][e] if row and fs.move(n).damaging()]

    @functools.lru_cache(maxsize=None)
    def row(sp, nature, ivs):
        k, r = who[sp]
        lvl = r["level"]
        was, now = stats_of(r["constant"], lvl, "Hardy", plain), stats_of(r["constant"], lvl, nature, dict(zip(STATS, ivs)))

        def deals(n):
            (at, _), (_, guard) = uses(n)
            against = (info[e]["stats"][guard] for e in foes)
            return [d * times(fs.move(n), lvl, (was[at], g), (now[at], g)) for d, g in zip(mine[k, n], against)]

        def takes(e):
            out = [0.0]
            for d, n in hits[e, k]:
                (_, strong), (df, _) = uses(n)
                a = info[e]["stats"][strong]
                out.append(d * times(fs.move(n), st["pokemon"][e]["level"], (a, was[df]), (a, now[df])) * was["hp"] / now["hp"])
            return max(out)
        # Hidden Power's type and power are the IVs', so its neutral row says nothing.
        pool_ = [n for n in st["moves"][k] if n != "Hidden Power"]
        its, took = {(k, n): deals(n) for n in pool_ if (k, n) in mine}, {(e, k): takes(e) for e in foes}
        here = dict(st, moves=dict(st["moves"], **{k: pool_}))
        return plteam.table(here, [k], foes, {k: plteam.pick_moves(here, k, foes, its)}, its, took,
                            dict(speed, **{k: speed[k] * now["sp"] / was["sp"]}))[0]
    out = []
    for box in boxes:
        rows = np.array([row(sp, nature, tuple(ivs[k] for k in STATS)) for sp, nature, ivs in box if sp in who])
        out.append(best_six(np.clip(rows, -3, 3).round(1)) / rows.shape[1])
    print(f"  {slug}", flush=True)
    return out


def pick_rolls(runs, procs):
    """The set of rolls each of these runs is read with: those that bring the
    runs' average closest to the average run's, over every boss. The average is
    of AVERAGE runs, each with rolls of its own."""
    import numpy as np
    jobs = [(r, 1) for r in range(1, AVERAGE + 1)] + [(r, k) for r in runs for k in range(1, SETS + 1)]
    boxes = many(boxes_of, jobs, procs, 20)
    paper = np.array(many(rolled_one, [(b["slug"], [x[i] for x in boxes]) for i, b in enumerate(saved()["bosses"])], procs)).T
    each, tried = paper[:AVERAGE], paper[AVERAGE:]
    scores = (tried - each.mean(0)) / np.maximum(each.std(0), 1e-9)
    got = nearest(scores, [range(SETS * k, SETS * (k + 1)) for k in range(len(runs))])
    far = lambda rows: np.sqrt((scores[rows].mean(0) ** 2).mean())
    rolls = [i % SETS + 1 for i in got]
    chance = np.median([far([SETS * n + k for n in range(len(runs))]) for k in range(SETS)])
    print(f"rolls {', '.join(map(str, rolls))}: {far(got):.2f} standard deviations off on average, {chance:.2f} with rolls "
          "left to chance")
    return rolls


def report(scores, runs):
    """How far the runs' average sits from the average run's."""
    import numpy as np
    mean = scores[[r - 1 for r in runs]].mean(0)
    names = [b["slug"] for b in saved()["bosses"]]
    far = [f"{names[i]} {mean[i]:+.1f}" for i in np.argsort(-abs(mean)) if abs(mean[i]) > 0.5]
    print(f"runs {', '.join(map(str, runs))}: {np.sqrt((mean ** 2).mean()):.2f} standard deviations off on average, over "
          f"half at {len(far)} of {len(names)} bosses{': ' + ', '.join(far) if far else ''}")
    new = sorted({sp for a in world()[0]["areas"] for o in a["options"] for sp in o.shares} - set(saved()["fares"]))
    if new:
        print(f"placed since the survey, so the player does not plan for them: {', '.join(new)}")


def save(**new):
    out = dict(saved() if os.path.exists(PLAN) else {}, **new)
    fares = ",\n".join(f"    {json.dumps(sp)}: {json.dumps(row)}" for sp, row in out["fares"].items())
    bosses = ",\n".join(f"    {json.dumps(b)}" for b in out["bosses"])
    with open(PLAN, "w") as fh:
        fh.write(f'{{\n  "picked": {json.dumps(out.get("picked", [1, 2, 3]))},\n'
                 f'  "rolls": {json.dumps(out.get("rolls", [1, 1, 1]))},\n  "bosses": [\n{bosses}\n  ],\n'
                 f'  "fares": {{\n{fares}\n  }}\n}}\n')
    saved.cache_clear()
    plan.cache_clear()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--survey", action="store_true", help="weigh every Pokemon against every boss again")
    p.add_argument("--pick", action="store_true", help="pick the runs the scorer reads")
    p.add_argument("--rolls", action="store_true", help="pick the natures and IVs of the picked runs (--pick does too)")
    p.add_argument("--check", action="store_true", help="how far the picked runs sit from the average run")
    p.add_argument("--count", type=int, help="with --pick, how many runs (as many as now)")
    p.add_argument("--rolled", type=int, default=5000, help="how many runs to pick from")
    p.add_argument("--procs", type=int, default=min(8, os.cpu_count() or 1))
    args = p.parse_args(argv)
    if args.survey:
        save(**survey(args.procs))
    if args.pick or args.check:
        scores = spread(args.rolled, args.procs)
        if args.check:
            report(scores, saved()["picked"])
        if args.pick:
            save(picked=pick(scores, args.count or len(saved()["picked"])))
            report(scores, saved()["picked"])
    if args.pick or args.rolls:
        save(rolls=pick_rolls(saved()["picked"], args.procs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
