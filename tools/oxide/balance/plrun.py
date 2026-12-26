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

The fallen. Each split takes its share of the box (FALLS, 47 by the League),
drawn from the half of the living that is worth most, since those are the ones
the player fields. A Pokemon that falls in a split still fights in that split
and is gone from the next. The player does not plan around its losses.

The three runs. A random three can sit far from the average run: seeds 1 to 3
were half a standard deviation or more off at 14 of 44 bosses. So the runs
are picked: --pick rolls 5,000 and takes the few that together sit closest to
the average at every boss, one starter each in turn. run_plan.json keeps the
picked runs, and what the player knows about the bosses (the survey). Both
stay as they are when a team or a table changes, so that a reading before and
after a change is on the same boxes. Refresh them only on purpose, after a big
change to the encounters or the teams, since it puts every reading on a new
scale:

    PYTHONPATH=. python3 -m tools.oxide.balance.plrun --survey    # what every Pokemon does to every boss
    PYTHONPATH=. python3 -m tools.oxide.balance.plrun --pick      # and the runs to read on
    PYTHONPATH=. python3 -m tools.oxide.balance.plrun --check     # how far the picked runs sit from the average
"""
import argparse
import functools
import hashlib
import json
import math
import multiprocessing
import os
import sys

from ..encounters import dex, likelihood
from . import pboxes, pool

PLAN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_plan.json")
LAST = "League"             # a run is rolled over every capture place of the game
STEERS = 0.5                # the share of places where the player steers
TASTE = 15.0                # one standard deviation of a run's taste for a family, in rating points
ANSWER = 60.0               # rating points for the plan's score, whose whole range is about one
AHEAD = (1.0, 0.7, 0.4)     # how much the bosses of this split and the next two count in the plan
# Who falls in each split: Ian's target is about 50 dead by the credits, 40 to
# bosses and 10 to everyone else, and the League's own deaths do not count.
FALLS = dict(zip(pool.SPLITS, (3, 3, 4, 4, 6, 8, 5, 6, 5, 1, 2, 0)))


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


@functools.lru_cache(maxsize=None)
def fallen(run):
    """{species: the number of the split it falls in}."""
    out = {}
    for now, split in enumerate(pool.SPLITS):
        values = pboxes.context(split)["values"]
        living = [sp for sp, at, _place in visits(run) if (at or 0) <= now and sp not in out]
        living.sort(key=lambda sp: -values.of(sp))
        fields = living[:max(12, len(living) // 2)]
        for sp in sorted(fields, key=lambda sp: luck(run, "falls", now, sp))[:FALLS[split]]:
            out[sp] = now
    return out


# ---- the survey, and picking the runs ------------------------------------------------------------------------

def survey_one(slug):
    """How every Pokemon a run could own by this boss fares against each of
    its enemies, by the scorer's own screen (plteam.table)."""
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
    recs = goal.records(caught, f, goal.level(f, trainer), 1)
    st, keys, boss_keys, _flags = goal.fight_state(key, recs, fs.player_items(f["split"]), v, slug, f["split"])
    mine, theirs, speed = plteam.matchups(st, keys, boss_keys)
    moves = {k: plteam.pick_moves(st, k, boss_keys, mine) for k in keys}
    table = plteam.table(st, keys, boss_keys, moves, mine, theirs, speed)
    print(f"  {f['name']}: {len(recs)} Pokemon", flush=True)
    return {"slug": slug, "split": f["split"], "columns": len(table[0])}, \
        {r["caught"]: "".join(map(letter, row)) for r, row in zip(recs, table)}


def many(work, todo, procs):
    with multiprocessing.get_context("spawn").Pool(procs) as workers:
        return workers.map(work, todo, chunksize=1)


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
    """The score of the best six, built one at a time and then swapped while
    a swap helps."""
    import numpy as np
    none = np.full((2, fares.shape[1]), -3.0)

    def top(rows):
        return np.sort(np.vstack([none, rows]), 0)[-2:]

    def with_each(rows):
        """The score of these rows with each Pokemon of the box beside them."""
        second, best = top(rows)
        b, s = np.maximum(best, fares), np.where(fares > best, best, np.maximum(second, fares))
        return (b + 0.3 * np.clip(s, 0, 3) - 2 * (b <= 0)).sum(1)
    six = []
    for _ in range(min(6, len(fares))):
        score = with_each(fares[six])
        score[six] = -np.inf
        six.append(int(score.argmax()))
    now, moved = float(score.max()), True
    while moved:
        moved = False
        for i in range(len(six)):
            rest = six[:i] + six[i + 1:]
            score = with_each(fares[rest])
            score[rest] = -np.inf
            if score.max() > now + 1e-9:
                six[i], now, moved = int(score.argmax()), float(score.max()), True
    return now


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
    import numpy as np
    sane = [i for i, s in enumerate(scores) if abs(s).max() <= 2]
    groups = [np.array([i for i in sane if i % 3 == k % 3]) for k in range(count)]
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
    return [i + 1 for i in best[1]]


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
        fh.write(f'{{\n  "picked": {json.dumps(out.get("picked", [1, 2, 3]))},\n  "bosses": [\n{bosses}\n  ],\n'
                 f'  "fares": {{\n{fares}\n  }}\n}}\n')
    saved.cache_clear()
    plan.cache_clear()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--survey", action="store_true", help="weigh every Pokemon against every boss again")
    p.add_argument("--pick", action="store_true", help="pick the runs the scorer reads")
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
