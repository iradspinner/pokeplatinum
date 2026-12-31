"""The fast search's choice of a six, and its whole reading of one fight.

Everything here is decided by playing: the shared player (plfast) plays each
candidate on the same dice as the others, and what wins more stays. The steps,
each spread over a pool of workers:

1. The race (race). The screen's top sixes play a few fights each, the weak
   half drops out, and new ones are bred for ten generations. What every six
   so far won says what each catch adds to a six (Learned): half of the new
   ones are the catches that look best together, half are a strong six with
   one catch swapped for a better-looking one.
2. The tuning (tune), for the best few sixes. At positions the six really
   reaches, every other move each member could know is tried for a turn. The
   most promising sets, then the lead, each play whole fights against the six
   as it stands, and a change is kept only if it wins more on fights that had
   no say in choosing it. The held items are weighed all at once: in a few of
   the six's own fights, each turn is played once more for every item the
   member out could hold (item_walk). The worths add up over the turns, and
   the six take the items that come to the most together (handed_out). A run
   has up to 130 kinds, and playing each on each member for a dozen fights
   says less: those fights' luck is larger than what an item is worth.
3. Practice (plfastlearn), eight times each for the best two. One practice
   comes out up to twenty points better or worse than the next, so the best
   four are joined into one player (joined), which plays better than any of
   them and comes out nearly the same each time. The better six's joined
   player reads the fight; the shared player does where no practice beats it.
4. The reading: 75 fights at real odds and 25 very unlucky ones.

The result does not depend on how many workers there are: a job is a fixed
batch of fights on fixed dice. Practice is the one exception between machines,
because processors round differently.

A one-off TM is priced by its fight with and without it (tm_prices). The
trained player is saved with its six, so the same six can be read again in
seconds after a change to the game (save_player, read_again).
"""
import collections
import itertools
import json
import os
import random
import time
import warnings
from concurrent.futures import ThreadPoolExecutor

from . import plthreads  # noqa: F401  (one numpy thread per process, before numpy loads)
import numpy as np

from . import fightai, fightsim as fs, plfast, plfastlearn, plplan, plteam

BATCH = 12                   # fights a job plays, whatever the number of workers
RACE = dict(top=20, first=((4, 16), (10, 8)), new=((4, 10), (10, 6)), breed=20, generations=10, learned=0.5,
            last=((48, 3), (80, 3)), keep=8, step=4)
LEAD_LOOKS = 24              # looks spread over the openings to pick a race fight's lead
SIXES = 2                    # the race's best, tuned and practised
TUNE_ROUNDS = 3
PROBE_FIGHTS = 16            # fights the tuning's positions come from
POSITIONS = 40               # positions a member is weighed at, at most
SHORT = 14                   # moves tried on more dice at every position
CHANGES = 12                 # changes of moves a round plays out
FINALS = 4                   # and how many of them, or of the items, play on
GAIN, SURE = 0.02, 0.7       # what a change must be worth, and in standard errors
WALKS = 24                   # fights in which a round weighs every item
SPREAD = 0.03                # how far apart the items' true worths lie
SAME = 0.01                  # what an item must be worth over the one held
PRACTICES = 8                # practice runs for each six
JOINED = 4                   # and how many of them, the best, become one player
REAL, UNLUCKY = 75, 25
PROVED = 96                  # fights that tell the joined players and the shared one apart
STAY = 0.01                  # what a new player must beat an earlier reading's by to take its place
PROOF = 900_000              # the dice that tell practice runs apart start here, and the reading's own
REAL_DICE, UNLUCKY_DICE = 3_000_000, 4_000_000

Setup = collections.namedtuple("Setup", "team moves held lead")
Setup.__doc__ = """A six as it is played: its keys, each one's four moves and
item (tuples in the team's order), and which of them leads."""

_JOB = {}


def state(st, setup):
    """The fight's state with this six's moves and items written in."""
    moves = dict(zip(setup.team, map(list, setup.moves)))
    return dict(st, moves=dict(st["moves"], **moves), held=dict(zip(setup.team, setup.held)))


def with_items(st, team, moves, lead=0):
    """A Setup holding what the scorer's own rule hands these moves."""
    s = dict(st, moves=dict(st["moves"], **moves))
    s.pop("held", None)
    held = fs.assign_items(s, team)
    return Setup(tuple(team), tuple(tuple(moves[k]) for k in team), tuple(held.get(k) for k in team), lead)


def too_many(st, setup):
    """Whether these moves need more copies of a TM or a stone than the run
    has."""
    s = state(st, setup)
    return plteam.overspent(s, [plteam.spends(s, k) for k in setup.team]) > 0


# ---- the jobs ------------------------------------------------------------------------------------------

def _shared_search(st, setup, **how):
    """(the six's opening, a search with the shared player on it)."""
    s, j = state(st, setup), _JOB
    start = plfast.opening(s, setup.team, j["boss_keys"], j["flags"], setup.lead or 0)
    features = plfast.RaceFeatures(s, setup.team, j["boss_keys"])
    return s, start, plfast.new_search(start, features, plfast.SharedValue(features), **how)


def _play_job(args):
    """[(worth, won, deaths)] of this six on these dice."""
    setup, seeds = args
    plplan.reset()
    _s, start, search = _shared_search(_JOB["st"], setup, seed=1)
    out = []
    for seed in seeds:
        r = plfast.read_one(search, start, seed)
        out.append((r["worth"], r["won"], r["deaths"]))
    return out


def _race_job(args):
    """[(worth, won, deaths, lead)] of this six on these dice, and the hints
    it carries on with. Each fight's lead is the one that looks best from the
    six openings."""
    setup, seeds, hints = args
    plplan.reset()
    s, _start, search = _shared_search(_JOB["st"], setup, seed=1, hints=hints)
    starts = [plfast.opening(s, setup.team, _JOB["boss_keys"], _JOB["flags"], i) for i in range(len(setup.team))]
    return [plfast.race_fight(search, starts, seed, LEAD_LOOKS) for seed in seeds], search.hints


def _practice_job(args):
    """practised, in the search's own fight."""
    return practised(_JOB["st"], _JOB["boss_keys"], _JOB["flags"], *args)


def practised(st, boss_keys, flags, setup, seed, fights, how):
    """One practice run, and how what it learned plays on dice kept for
    telling the runs apart (PROOF)."""
    s = state(st, setup)
    t = plfastlearn.practise(s, setup.team, boss_keys, flags, setup.lead, seed=seed, **how)
    rows = plfastlearn.read(t, fights, seed0=PROOF)
    return {"setup": setup, "weights": t.value.w, "hints": t.search.hints, "rounds": t.rounds,
            "seconds": round(t.seconds, 1), "worth": float(np.mean([r["worth"] for r in rows]))}


def joined(runs):
    """One player from the best JOINED practice runs of a six. Their networks
    sit side by side in a wider one whose answer, before it is squashed, is
    the average of theirs: what one practice got wrong by chance, the others
    mostly did not. An option's hint is theirs averaged by how often each saw
    it."""
    best = sorted(runs, key=lambda r: -r["worth"])[:JOINED]
    nets, hints = [r["weights"] for r in best], {}
    a, b, c, d, e, f = zip(*nets)
    side = np.zeros((sum(len(x) for x in c), sum(x.shape[1] for x in c)), np.float32)
    i = j = 0
    for x in c:
        side[i:i + len(x), j:j + x.shape[1]] = x
        i, j = i + len(x), j + x.shape[1]
    for r in best:
        for k, v in r["hints"].items():
            hints.setdefault(k, []).append(v)
    return dict(best[0], weights=[np.concatenate(a, 1), np.concatenate(b), side, np.concatenate(d),
                                  np.concatenate(e) / len(best), np.mean(f, 0)],
                hints={k: [sum(g * n for g, n in v) / sum(n for _g, n in v), max(n for _g, n in v)]
                       for k, v in hints.items()},
                joined=[r["worth"] for r in best], seconds=round(sum(r["seconds"] for r in runs), 1))


def _read_job(args):
    """[plfast.play's result, its line left out] of a trained player."""
    player, seeds, luck = args
    out = read_again(_JOB["st"], _JOB["boss_keys"], _JOB["flags"], player, seeds, luck)
    return [{k: v for k, v in r.items() if k not in ("at", "line")} for r in out]


# ---- 1. the race -----------------------------------------------------------------------------------------

class _Racer:
    """A six in the race: what its fights were worth, and who led them."""

    def __init__(self, setup):
        self.setup, self.rows, self.hints = setup, [], {}

    def worth(self):
        return sum(r[0] for r in self.rows) / len(self.rows)

    def lead(self):
        return collections.Counter(r[3] for r in self.rows).most_common(1)[0][0]


class Learned:
    """What each catch adds to a six, judged from every six the race has
    played: a straight line through their worths, with one term for each catch
    and one for the six's score on paper. A catch seen in few sixes stays
    unsure, and guess() draws each catch's worth from what it could still be,
    so an untried catch gets its turn and a poor one drops out."""
    CATCH, PAPER = 0.10, 0.10        # how far a catch, or a good score on paper, may move a six's worth
    FIGHT, MISFIT = 0.16, 0.004      # the spread of one fight's worth, and of a six about the line

    def __init__(self, field, slots, seed):
        self.field, self.slots, self.rng = field, slots, np.random.default_rng(seed)
        self.at = {s: i for i, s in enumerate(slots.slots)}

    def paper(self, slots):
        return self.slots.best(slots)[0]

    def learn(self):
        """The line through the sixes played so far, and how unsure it is."""
        teams = [t for t, r in self.field.items() if r.rows]
        paper = np.array([self.paper([self.slots.slot_of[k] for k in t]) for t in teams])
        self.mean, self.spread = paper.mean(), paper.std() + 1e-9
        X = np.zeros((len(teams), len(self.at) + 2))
        for row, t in zip(X, teams):
            row[[self.at[self.slots.slot_of[k]] for k in t]] = 1
        X[:, -2], X[:, -1] = (paper - self.mean) / self.spread, 1
        sure = 1 / (self.FIGHT / np.array([len(self.field[t].rows) for t in teams]) + self.MISFIT)
        prior = np.diag([self.CATCH ** -2] * len(self.at) + [self.PAPER ** -2, 1e-4])
        cov = np.linalg.inv(X.T @ (X * sure[:, None]) + prior)
        self.line, self.unsure = cov @ (X.T @ (sure * [self.field[t].worth() for t in teams])), np.linalg.cholesky(cov)

    def guess(self):
        """One draw of what each catch, and a good score on paper, could be worth."""
        return self.line + self.unsure @ self.rng.standard_normal(len(self.line))

    def ranked(self, guess):
        """The catches, best first by this guess."""
        return [self.slots.slots[i] for i in np.argsort(-guess[:len(self.at)], kind="stable")]

    def sixes(self):
        """Sixes of catches that look best together by one guess, best first."""
        guess = self.guess()
        good = self.ranked(guess)[:12]
        adds = lambda six: sum(guess[self.at[s]] for s in six)
        likely = sorted(itertools.combinations(good, min(6, len(good))), key=adds, reverse=True)[:16]
        return sorted(likely, key=lambda six: adds(six) + guess[-2] * (self.paper(six) - self.mean) / self.spread, reverse=True)


def race(st, sixes, slots, moves, pool, seed=0, log=print, how=RACE, job=_race_job, make=None, begin=(),
         who_leads=None):
    """[the race's best sixes as Setups, best first]. `slots` (plteam.Slots)
    keeps a catch's versions from sharing a six, `moves` are the screen's four
    for each member. Where `how` has "learned", that share of a generation's
    sixes are what the race has learned to expect most of (Learned), and the
    swaps go by it too. `begin` holds Setups that run from the start as they
    are: an earlier reading's six. A run of fights (plleague) hands in its own
    `job`, and `make`, which readies a six for it. `who_leads` gives the places
    in a six that each lead stands for, where that is not one place each: a
    double battle's is a pair."""
    rng, field = random.Random(seed), {}
    learned = Learned(field, slots, seed) if how.get("learned") else None
    keys = slots.keys
    make = make or (lambda team: with_items(st, team, {k: moves[k] for k in team}))
    name = lambda k: plteam.member_name(st["pokemon"][k])

    def add(team):
        team = tuple(sorted(team, key=keys.index))
        if team in field:
            return None
        r = field[team] = _Racer(make(team))
        return r

    def halve(racers, schedule):
        """Every racer up to so many fights, then only the best so many go on."""
        for fights, keep in schedule:
            jobs = [(r, range(40_000 + len(r.rows), 40_000 + fights)) for r in racers if len(r.rows) < fights]
            for (r, _s), (rows, hints) in zip(jobs, pool.imap(job, [(r.setup, s, r.hints) for r, s in jobs])):
                r.rows += rows
                r.hints = hints
            racers = sorted(racers, key=lambda r: -r.worth())[:keep]
        return racers

    for setup in begin:
        field[setup.team] = _Racer(setup)
    for six in sixes[:how["top"]]:
        add(six)
    best = halve(list(field.values()), how["first"])
    for g in range(1, how["generations"] + 1):
        # Which members do well across every six they were in, for the swaps.
        seen = collections.defaultdict(list)
        for r in field.values():
            for k in r.setup.team:
                seen[k].append(r.worth())
        good = sorted(seen, key=lambda k: -np.mean(seen[k]))[:20]
        new = []
        if learned:
            learned.learn()
            share = int(how["breed"] * how["learned"])
            for _ in range(6 * share):
                if len(new) >= share:
                    break
                six = next((t for t in map(slots.team, learned.sixes()) if t not in field
                            and not plteam.overspent(st, [slots.cost[k] for k in t])), None)
                if six:
                    new.append(add(six))
        for _ in range(400):
            if len(new) >= how["breed"]:
                break
            team = list(rng.choice(best[:6]).setup.team)
            out = rng.randrange(len(team))
            rest = [slots.slot_of[k] for i, k in enumerate(team) if i != out]
            if learned and rng.random() < 0.7:
                had = {*rest, slots.slot_of[team[out]]}
                into = next((s for s in learned.ranked(learned.guess()) if s not in had), None)
                if into is None:
                    break
            elif learned or rng.random() < 0.6:
                into = rng.choice(slots.slots)
            else:
                into = slots.slot_of[rng.choice(good)]
            if into in rest or into == slots.slot_of[team[out]]:
                continue
            six = slots.team(rest + [into])
            if plteam.overspent(st, [slots.cost[k] for k in six]):
                continue
            r = add(six)
            if r:
                new.append(r)
        best = halve(best + halve(new, how["new"]), [(16 + how["step"] * g, how["keep"])])
        log(f"  race generation {g}: {len(field)} sixes, best {best[0].worth():.3f}: "
            + ", ".join(name(k) for k in best[0].setup.team))
    best = halve(best, how["last"])
    for r in best:
        n = len(r.rows)
        log(f"  race: {sum(x[1] for x in r.rows)} of {n} won, {sum(x[2] for x in r.rows) / n:.2f} faints, led by "
            + " and ".join(name(r.setup.team[i]) for i in (who_leads(r.setup.team)[r.lead()] if who_leads else [r.lead()]))
            + ": " + ", ".join(name(k) for k in r.setup.team))
    return [r.setup._replace(lead=r.lead()) for r in best]


# ---- 2. the tuning -----------------------------------------------------------------------------------------

class _Prober(plfast.Search):
    """A search that can also weigh a single turn at a position without adding
    to its graph, and notes where each member chose (`reached`)."""

    def __init__(self, *how):
        super().__init__(*how)
        self.peeking, self.reached = False, [[] for _ in self.start.p.mons]

    def get(self, b, waiting, parent=None):
        if not self.peeking:
            return super().get(b, waiting, parent)
        nd = self.nodes.get(self.key(b, waiting))
        if nd is not None and nd.n > 2:
            return nd.v, False
        return self.judge(np.array(self.features(b, waiting), np.float32), b), False

    def after(self, b, act, seeds):
        """What this option is worth at b on each of these dice, after one
        turn."""
        nd = plfast.Node()
        nd.b, nd.waiting, nd.acts, nd.n, nd.odds = b, False, [act], 0, None
        return [self.once(nd, seed) for seed in seeds]

    def once(self, nd, seed):
        """One turn of a node's only option on these dice, and what it is
        worth from there."""
        rng, self.rng, self.peeking = self.rng, random.Random(seed), True
        worth = plfast.DISCOUNT * self.draw(nd, 0)[0]
        self.rng, self.peeking = rng, False
        return worth

    def held_turn(self, nd, i, seed, who, hand):
        """Search.outcome of a position's option on these dice, this member
        holding this item: `hand` is (its key with it, the item or None)."""
        at, rng = plfast.Node(), self.rng
        at.b, at.waiting, at.acts = _holding(self.position(nd), who, hand), nd.waiting, [nd.acts[i]]
        at.n, at.odds, self.rng = 0, None, random.Random(seed)
        got = self.outcome(at, 0)
        self.rng = rng
        return got

    def item_turn(self, nd, i, seed, who, hand, bare, waits, spent, n):
        """What an item is worth to this member in one turn: the turn with
        it, over the same turn without (`bare`, or `waits` for a replacement)
        and the item still to come. spent[n] is set once it is used up. Where
        an Assault Vest keeps it from the option, it plays its next best."""
        if hand[1] == "Assault Vest" and self.status_move(nd, i, who):
            left = [j for j in range(len(nd.acts)) if nd.tried[j] and not self.status_move(nd, j, who)]
            i = max(left, key=lambda j: nd.q[j]) if left else i
        c, waiting = self.held_turn(nd, i, seed, who, hand)
        spent[n] = c.p.mons[who].item is None
        return self.look(c, waiting) - self.look(_holding(bare, who, hand), waits)

    def status_move(self, nd, i, who):
        """Whether this option is a status move of this member's."""
        a = nd.acts[i]
        return a[0] == "move" and a[1].cat == "Status"

    def look(self, b, waiting):
        """What a position is worth at sight."""
        if not waiting and (not b.p.alive() or not b.b.alive()):
            return self.result(b)
        return self.judge(np.array(self.features(b, waiting), np.float32), b)


def _holding(b, who, hand):
    """A copy of the battle in which this member came in with this item."""
    c = plplan.clone(b)
    me = c.p.mons[who]
    me.key, me.item = hand
    me.had_item = me.item is not None
    return c


def _beside(b, name):
    """(a copy of the battle in which the active member also knows this move,
    the option), or None where it cannot be used or would do nothing."""
    c = plplan.clone(b)
    me, mv = c.p.cur(), fs.move(name)
    if all(m.name != name for m in me.moves):
        me.moves, me.pp = list(me.moves) + [mv], dict(me.pp, **{name: mv.pp})
    c.rng = random.Random(0)
    bad = plplan.would_fail(c, me, c.b.cur(), mv)
    c.rng = None
    if bad or me.pp.get(name, 1) <= 0 or (me.taunt and mv.cat == "Status"):
        return None
    return c, ("move", mv)


@plfast.in_c
def probe_fight(search, start, seed):
    """Play one fight, noting the positions each member had a free choice at."""
    p = plfast.play(search, start, seed)
    plfastlearn.feed(p, plfastlearn.luck_free(p))
    for nd, _i in p["visited"]:
        if nd.waiting:
            continue
        b = search.position(nd)
        me = b.p.cur()
        if fightai.forced_choice(me) is None and me.choice is None and me.encore is None:
            search.reached[b.p.active].append(search.key(b, False))


@plfast.in_c
def item_walk(search, start, seed, hands):
    """One fight as the six stands, and what each member would have had of
    other items in it: a worth for each of `hands`, by member [(its key with
    the item, the item)], the first with none. A member that is out, or comes
    in, plays that turn once more with each item it has not used up by then."""
    p = plfast.play(search, start, seed)
    worth, spent = [[0.0] * len(h) for h in hands], [[False] * len(h) for h in hands]
    for t, (nd, i) in enumerate(p["visited"]):
        a, out = nd.acts[i], search.position(nd).p.active
        for who in ([] if nd.waiting else [out]) + ([] if a[0] == "move" else [a[1]]):
            dice = 1000 * seed + t
            bare, waits = search.held_turn(nd, i, dice, who, hands[who][0])
            for n in range(1, len(hands[who])):
                if not spent[who][n]:
                    worth[who][n] += search.item_turn(nd, i, dice, who, hands[who][n], bare, waits, spent[who], n)
    return worth


@plfast.in_c
def reached(search):
    """How many positions each member was noted at."""
    return [len(x) for x in search.reached]


@plfast.in_c
def first_tries(search, member, which, names):
    """What each of these moves is worth over the option in hand, summed over
    these of the member's positions, on one die a position."""
    out = [0.0] * len(names)
    for j, k in enumerate(which):
        nd = search.nodes[search.reached[member][k]]
        b = search.position(nd)
        now = max((q for q, n in zip(nd.q, nd.tried) if n), default=nd.v)
        for i, m in enumerate(names):
            got = _beside(b, m)
            if got:
                out[i] += max(-0.05, search.after(got[0], got[1], [j * 31 + 7])[0] - now)
    return out


@plfast.in_c
def tries(search, member, which, names):
    """For each of these positions, the worth on four dice of each of these
    moves (None where it cannot be used), then of the two best switches."""
    out = []
    for j, k in enumerate(which):
        nd, dice, row = search.nodes[search.reached[member][k]], [j * 97 + i for i in range(4)], []
        b = search.position(nd)
        for m in names:
            got = _beside(b, m)
            row.append(search.after(got[0], got[1], dice) if got else None)
        switches = sorted((-q, i) for i, (q, t) in enumerate(zip(nd.q, nd.tried)) if t and nd.acts[i][0] == "switch")
        out.append((row, [search.after(b, nd.acts[i], dice) for _q, i in switches[:2]]))
    return out


def _probe_job(args):
    """{member: [(gain, four moves)] best first}: the sets that would be worth
    most at the positions this six reaches, `gain` against its own set, in
    worth a fight. A member hardly ever out keeps its set."""
    setup, seed = args
    plplan.reset()
    s, start, search = _shared_search(_JOB["st"], setup, seed=seed, keep=True, kind=_Prober)
    for i in range(PROBE_FIGHTS):
        probe_fight(search, start, 7000 + 100 * seed + i)
    counts = reached(search)
    rng = random.Random(seed)
    idle = plteam.IDLE | plteam.idle_sports(s, _JOB["boss_keys"])
    out = {}
    for i, (k, four) in enumerate(zip(setup.team, setup.moves)):
        which = list(range(counts[i]))
        often = len(which) / PROBE_FIGHTS
        which = rng.sample(which, POSITIONS) if len(which) > POSITIONS else which
        pool_ = [m for m in _JOB["pools"][k] if m not in idle or m in four]
        out[k] = _best_sets(search, i, which, often, list(four), pool_) if len(which) >= 4 else []
    return out


def walks(pool, job, dice, *what):
    """The worths of WALKS fights, a few to a job."""
    jobs = [(*what, range(dice + i, dice + i + 3)) for i in range(0, WALKS, 3)]
    return [r for rows in pool.map(job, jobs, chunksize=1) for r in rows]


def _walk_job(args):
    """item_walk's worths for one fight on each of these dice."""
    setup, hands, seeds = args
    plplan.reset()
    _s, start, search = _shared_search(_JOB["st"], setup, seed=1, keep=True, kind=_Prober)
    return [item_walk(search, start, seed, hands) for seed in seeds]


def _best_sets(search, member, which, often, four, pool_, keep=200, turns=(first_tries, tries)):
    """The sets of four from this pool, by what they are worth at these
    positions. Two dice pick each position's best option and two others say
    what it is worth, both ways round, since the best of many rough numbers
    is mostly the luckiest. `turns` play the moves out (pldoubles has its own)."""
    others = [m for m in dict.fromkeys(pool_) if m not in four]
    first = dict(zip(others, turns[0](search, member, which[:36], others)))
    names = sorted(first, key=lambda m: -first[m])[:SHORT] + four
    n, z = len(which), len(names)
    worth = np.full((n, z + 1, 4), np.nan)          # the last column is its best switch
    for j, (row, switches) in enumerate(turns[1](search, member, which, names)):
        for i, w in enumerate(row):
            if w is not None:
                worth[j, i] = w
        for w in map(np.array, switches):
            if np.isnan(worth[j, z]).any() or w.mean() > worth[j, z].mean():
                worth[j, z] = w
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")              # a position no move can be used at has no mean
        gain = worth - np.nanmean(worth, axis=(1, 2))[:, None, None]
        overall = np.nan_to_num(np.nanmean(gain, axis=(0, 2)), nan=-.3)
        half = [np.nanmean(gain[:, :, d], -1) for d in ([0, 1], [2, 3])]
    pick = [np.where(np.isnan(h), -9, (2 * np.nan_to_num(h) + overall[None]) / 3) for h in half]
    value = [np.nan_to_num(h, nan=-1) for h in half]
    rows, sets = np.arange(n), []
    for c in itertools.combinations(range(z), min(4, z)):
        cols = np.array(c + (z,))
        one, two = cols[pick[0][:, cols].argmax(1)], cols[pick[1][:, cols].argmax(1)]
        sets.append((often * float((value[1][rows, one] + value[0][rows, two]).mean() / 2), tuple(names[i] for i in c)))
    own = next(v for v, c in sets if set(c) >= set(four))
    return sorted(((v - own, c) for v, c in sets), key=lambda t: -t[0])[:keep]


def play_all(pool, setups, seed0, fights, job=_play_job):
    """[each Setup's (worth, won, deaths) rows], all on the same dice."""
    chunks = [range(seed0 + i, seed0 + min(i + BATCH, fights)) for i in range(0, fights, BATCH)]
    got = pool.map(job, [(s, c) for s in setups for c in chunks], chunksize=1)
    n = len(chunks)
    return [[r for rows in got[i * n:(i + 1) * n] for r in rows] for i in range(len(setups))]


def _gain(new, base):
    """(mean gain in worth, its standard error) on the same dice."""
    d = np.array([a[0] for a in new]) - np.array([b[0] for b in base])
    return float(d.mean()), float(d.std() / len(d) ** .5)


def _best_change(pool, now, options, seed0, short=BATCH, long=2 * BATCH, job=_play_job):
    """[(gain, its error, option)] of the options that beat the six as it
    stands, best first. Each plays a few fights, and the best few play new
    ones, which alone decide."""
    if not options:
        return []
    base, *rows = play_all(pool, [now] + options, seed0, short, job)
    order = sorted(range(len(options)), key=lambda i: -_gain(rows[i], base)[0])[:FINALS]
    base, *rows = play_all(pool, [now] + [options[i] for i in order], seed0 + short, long, job)
    got = [(*_gain(r, base), options[i]) for r, i in zip(rows, order)]
    return sorted((g for g in got if g[0] > GAIN and g[0] > SURE * g[1]), key=lambda g: -g[0])


def _swapped(setup, i, moves):
    return setup._replace(moves=setup.moves[:i] + (tuple(moves),) + setup.moves[i + 1:])


def _move_changes(st, setup, sets):
    """The changes of moves worth playing: for each member its three best
    single swaps and its best set with more than one new move, the most
    promising first."""
    out = []
    for i, k in enumerate(setup.team):
        singles = whole = 0
        for gain, four in sets[k]:
            new = len(set(four) - set(setup.moves[i]))
            if not new or (new == 1 and singles >= 3) or (new > 1 and whole):
                continue
            change = _swapped(setup, i, four)
            if too_many(st, change):
                continue
            out.append((gain, i, change))
            singles, whole = singles + (new == 1), whole + (new > 1)
            if singles >= 3 and whole:
                break
    out.sort(key=lambda t: -t[0])
    return [c for _g, _i, c in out[:CHANGES]]


def _put(setup, i, change):
    """The six with this member as `change` has it: its version and moves."""
    return _swapped(setup, i, change.moves[i])._replace(team=setup.team[:i] + (change.team[i],) + setup.team[i + 1:])


def _ability_changes(st, setup):
    """Each member with its other regular ability, where the run has an
    Ability Capsule left for it (or it does better without the one it had)."""
    two = [(i, plteam.twin(st, k)) for i, k in enumerate(setup.team)]
    out = [setup._replace(team=setup.team[:i] + (t,) + setup.team[i + 1:]) for i, t in two if t]
    return [c for c in out if not too_many(st, c)]


def in_stock(stock, members):
    """{item: copies} the run has for these members to hold. Every held item
    and Berry where the stock names them (plgoal3.run_items), else what the
    scorer's own rule hands out. One a member evolved holding is gone; one
    used up in a battle is not, since the game gives it back after it
    (RestoreSpentHeldItems)."""
    if "every" not in stock:
        return {**{it: 1 for it in fs.boosters_for(stock, members).values()},
                **{it: stock[it] for it in ("Leftovers", "Sitrus Berry", "Macho Brace") if stock.get(it)}}
    from ..encounters import calc_trainers
    count = collections.Counter(stock["every"])
    count.subtract(calc_trainers._item_name(it) for r in members for it in r.get("evolved_with") or ())
    return {it: n for it, n in count.items() if n > 0}


def _stock(st, team):
    return in_stock(st.get("item_stock") or fs.player_items(st["split"]), [st["pokemon"][k] for k in team])


def has_items(st, setup):
    """Whether the run has every item this six holds."""
    count = _stock(st, setup.team)
    return all(n <= count.get(it, 0) for it, n in collections.Counter(filter(None, setup.held)).items())


def wear(st, setup, held):
    """The six holding these items, or None where the fight has no damage rows
    for one of them. An item that only the rows can count (an Eviolite, a
    resist Berry) has its holder stand under the key whose rows were made
    with it (fitted)."""
    rooms, team = st.get("fits") or {}, []
    for k, it in zip(setup.team, held):
        k = rooms.get(k, {"": k}).get(it if it in fs.PLAYER_ROW_ITEMS else "")
        if k is None:
            return None
        team.append(k)
    return setup._replace(team=tuple(team), held=tuple(held))


# Whose damage each of these changes, where it is one Pokemon's alone.
OWN_ITEM = {"Light Ball": {"Pikachu"}, "Thick Club": {"Cubone", "Marowak"}, "Deep Sea Tooth": {"Clamperl"},
            "Deep Sea Scale": {"Clamperl"}, "Metal Powder": {"Ditto"}, "Soul Dew": {"Latias", "Latios"}}


def _row_items(st, k, boss_keys, count):
    """The items the run has that only damage rows can count and that would
    change this member's: a resist Berry where an enemy's move of its type is
    strong against it, an Eviolite where it can still evolve, and so on."""
    r = st["pokemon"][k]
    mine = [m for m in map(fs.move, st["moves"][k]) if m.damaging()]
    cats = {m.cat for m in mine}
    foes = [(m, fs.move_type_used(e.get("ability"), m, e.get("ivs"), e.get("item"), None))
            for e, ms in ((st["pokemon"][b], st["moves"][b]) for b in boss_keys) for m in map(fs.move, ms) if m.damaging()]
    blob = fs.calc.blob()
    types = (blob["poks"].get(r["species"]) or {}).get("types") or []

    def matters(it):
        if it in fs.RESIST_BERRY:
            t = fs.RESIST_BERRY[it]
            return any(u == t for _m, u in foes) and fs.effectiveness(blob, t, types) > (t != "Normal")
        if it in OWN_ITEM:
            return r["species"] in OWN_ITEM[it]
        return {"Eviolite": fs.calc.can_evolve().get(r["species"], False),
                "Assault Vest": any(m.cat == "Special" for m, _u in foes),
                "Muscle Band": "Physical" in cats, "Choice Band": "Physical" in cats,
                "Wise Glasses": "Special" in cats, "Choice Specs": "Special" in cats}.get(it, bool(mine))
    return [it for it in count if it in fs.PLAYER_ROW_ITEMS and matters(it)]


def _altered(st, bare, worn, boss_keys):
    """The moves whose damage its item changes, by the two keys' rows: this
    member's own, and "" where an enemy's on it does."""
    out, rows = set(), st["rows"]
    for w in {w for w, _a, _d in rows}:
        for e in boss_keys:
            for a, d, a0, d0 in ((worn, e, bare, e), (e, worn, e, bare)):
                got, was = rows.get((w, a, d)), rows.get((w, a0, d0))
                if got and was:
                    out |= {m if a == worn else "" for m, r in got["moves"].items() if r != was["moves"].get(m)}
    return sorted(out)


def wanted(fights, teams):
    """[(key, item or None)]: the members of these teams, their other
    abilities too, each bare and once for every row item that would change its
    damage in one of `fights` [(state, boss keys)]."""
    st = fights[0][0]
    who = list(dict.fromkeys(k for t in teams for k in t))
    twins = {k: plteam.twin(st, k) for k in who}
    wants = {k: [it for f, bk in fights for it in _row_items(f, k, bk, _stock(f, [k]))] for k in who}
    out = [(k, it) for k in who for it in [None, *dict.fromkeys(wants[k])]]
    return list(dict.fromkeys(out + [(twins[k], it) for k, it in out if twins[k]]))


def furnish(st, keys, asked, boss_keys):
    """Note in a state prepared for `asked` (wanted) which key a member stands
    under with which item, st["fits"] {key: {item, or "" for the rest: key}}
    (wear), and what the item changes, st["alters"] (_altered)."""
    st["fits"], st["alters"], rooms = {}, {}, collections.defaultdict(dict)
    for (k, it), new in zip(asked, keys):
        rooms[k][it or ""] = new
    for room in rooms.values():
        st["fits"].update({k: room for k in room.values()})
        st["alters"].update({k: _altered(st, room[""], k, boss_keys) for it, k in room.items() if it})
    return st


def moved_in(st, asked, keys, setup):
    """A six of the state `asked` came from, in the state furnished for it."""
    bare = {k: new for (k, it), new in zip(asked, keys) if it is None}
    setup = setup._replace(team=tuple(bare[k] for k in setup.team))
    return wear(st, setup, setup.held) or setup


def fitted(st, boss_keys, setups, again):
    """The fight against these sixes' members alone, each with its other
    ability and once more for every item that only damage rows can count (what
    fightsim.player_row_item leaves to a record's "holds"): (the state
    (furnish), its boss keys, the AI's flags, the sixes there). `again`
    prepares the fight anew for wanted's pairs."""
    asked = wanted([(st, boss_keys)], [s.team for s in setups])
    new, keys, boss_keys, flags = again(asked)
    furnish(new, keys, asked, boss_keys)
    return new, boss_keys, flags, [moved_in(new, asked, keys, s) for s in setups]


def _hands(st, setup, count):
    """What each member could hold: [{kind: (its key with it, the item)}] by
    member, a kind being an item or, where one booster is as good as another,
    the type it boosts. A row item that alters none of the member's damage as
    it stands (fitted) is left out."""
    rooms, alters, out = st.get("fits") or {}, st.get("alters") or {}, []
    for k, four in zip(setup.team, setup.moves):
        room, mine = rooms.get(k, {"": k}), {}
        types = {m.type for m in map(fs.move, four) if m.damaging()}
        for it in count:
            t = fs.BOOSTER_TYPE.get(it)
            if it in fs.PLAYER_ROW_ITEMS:
                if it in room and not {*four, ""}.isdisjoint(alters[room[it]]):
                    mine[it] = (room[it], it)
            elif not t or t in types:
                mine[t or it] = (room[""], it)
        out.append(mine)
    return out


def handed_out(worths, copies, now=()):
    """The best way to hand out items worth this much, [{kind: worth}] by
    member, with this many copies of each: [the kind each gets, or None].
    One that is no better than what the member holds `now` changes nothing."""
    left, best = collections.Counter(copies), [-1.0, None]
    # Of a member's own best few, the others can take all but one.
    lists = [sorted(((w + SAME * (x == held), x) for x, w in mine.items() if left[x] > 0), key=lambda t: (-t[0], t[1]))
             [:len(worths)] + [(0.0, None)] for mine, held in zip(worths, now or [None] * len(worths))]
    rest = [sum(max(0.0, opts[0][0]) for opts in lists[i:]) for i in range(len(lists) + 1)]

    def give(i, total, got):
        if total + rest[i] <= best[0]:
            return
        if i == len(lists):
            best[:] = [total, got]
            return
        for w, x in lists[i]:
            if x is None or left[x] > 0:
                left[x] -= 1
                give(i + 1, total + w, got + [x])
                left[x] += 1
    give(0, 0.0, [])
    return best[1]


def weigh_items(st, setup, walks):
    """(what the six would gain with its items handed out anew, the six with
    them), by what every item the run has would have done turn by turn in the
    six's own fights. `walks` plays them: item_walk's worths for each."""
    count = _stock(st, setup.team)
    hands, kind = _hands(st, setup, count), lambda it: fs.BOOSTER_TYPE.get(it, it)
    rooms, asked = st.get("fits") or {}, []
    for k, mine in zip(setup.team, hands):
        asked.append([(rooms.get(k, {"": k})[""], None)] + list(mine.values()))
    rows = walks(asked)
    worths = []
    for i, mine in enumerate(hands):                 # the less sure a worth, the nearer to nothing it counts
        got = np.array([r[i][1:] for r in rows])
        sure = SPREAD ** 2 / (SPREAD ** 2 + got.var(axis=0) / len(got))
        worths.append(dict(zip(mine, (got.mean(axis=0) * sure).tolist())))
    copies, was = collections.Counter(), [kind(it) for it in setup.held]
    for it, n in count.items():
        copies[kind(it)] += n
    new = handed_out(worths, copies, was)
    held, left = [None] * len(new), collections.Counter(count)
    for i in sorted((i for i, x in enumerate(new) if x), key=lambda i: new[i] != was[i]):      # who keeps its own first
        its = ([setup.held[i]] if new[i] == was[i] else []) + sorted(count)
        held[i] = next(it for it in its if kind(it) == new[i] and left[it] > 0)
        left[held[i]] -= 1
    worth = lambda kinds: sum(w.get(x, 0.0) for w, x in zip(worths, kinds))
    return worth(new) - worth(was), wear(st, setup, held)


Jobs = collections.namedtuple("Jobs", "play probe walk leads times")
Jobs.__doc__ = """How a kind of battle plays the tuning's fights: its
_play_job, _probe_job and _walk_job, and leads(st, setup), who can lead as
{the Setup's `lead`: the members, by their places in the six}. A change is
judged on `times` as many fights as a single battle's."""

SINGLE = Jobs(_play_job, _probe_job, _walk_job, lambda st, setup: {i: (i,) for i in range(len(setup.team))}, 1)


def tune(st, setup, pool, seed=0, rounds=TUNE_ROUNDS, log=print, jobs=SINGLE):
    """(this six with its moves, abilities, items and lead chosen by play, a
    record of what changed). `jobs` play it (Jobs)."""
    name = lambda i: plteam.member_name(st["pokemon"][setup.team[i]])
    ability = lambda i: st["pokemon"][setup.team[i]]["ability"]
    changes, short = [], jobs.times * BATCH

    def note(what, gain, err):
        changes.append({"change": what, "gain": round(gain, 3), "error": round(err, 3)})
        log(f"    {what}: +{gain:.3f} (error {err:.3f})")

    def take_in(options, dice, told):
        """The six with the best of these changes, each of one member. A
        second member's goes in with the first, unless the two together play
        worse than the first."""
        nonlocal setup
        start, member = setup, lambda s: list(zip(s.team, s.moves))
        for gain, err, change in _best_change(pool, start, options, dice, short, 2 * short, jobs.play):
            i = next(i for i, (a, b) in enumerate(zip(member(change), member(start))) if a != b)
            new = _put(setup, i, change)
            if member(setup)[i] != member(start)[i] or too_many(st, new):
                continue
            if setup != start:
                alone, both = play_all(pool, [setup, new], dice + 1000, 2 * short, jobs.play)
                if _gain(both, alone)[0] < 0:
                    continue
            setup = new
            note(told(i), gain, err)

    for r in range(rounds):
        before, dice = setup, 1_000_000 * (seed + 1) + 10_000 * r
        sets = pool.apply(jobs.probe, ((setup, seed * 10 + r),))
        take_in(_move_changes(st, setup, sets), dice, lambda i: f"{name(i)} takes {', '.join(setup.moves[i])}")
        take_in(_ability_changes(st, setup), dice + 6000, lambda i: f"{name(i)} has {ability(i)}")
        gain, new = weigh_items(st, setup, lambda hands: walks(pool, jobs.walk, dice + 2000, setup, hands))
        if new != setup:
            # What the walks promise and what whole fights say are about as sure.
            alone, both = play_all(pool, [setup, new], dice + 2500, 4 * short, jobs.play)
            played, err = _gain(both, alone)
            if gain + played > 0:
                note("items: " + ", ".join(f"{name(i)} {b or 'nothing'}" for i, (a, b) in enumerate(zip(setup.held, new.held))
                                           if a != b), (gain + played) / 2, err)
                setup = new
        who = jobs.leads(st, setup)
        leads = [setup._replace(lead=i) for i in who if i != setup.lead]
        for gain, err, change in _best_change(pool, setup, leads, dice + 4000, short, 2 * short, jobs.play)[:1]:
            note(" and ".join(map(name, who[change.lead])) + (" lead" if len(who[change.lead]) > 1 else " leads"), gain, err)
            setup = change
        if setup == before:
            break
    return setup, changes


def tm_prices(st, setup, pool, fights=48, seed0=2_000_000):
    """{(member, move, TM): (what teaching it here is worth, its error)} for
    each single-use TM the six spends: the six as it is, and with the best
    other move in its place, on the same dice. `worth` runs from 0 to 1, where
    a won fight without a faint is 1 and a faint costs 0.025."""
    spent = [(i, m, st["pokemon"][k]["by_machine"][m]) for i, k in enumerate(setup.team) for m in setup.moves[i]
             if m in (st["pokemon"][k].get("by_machine") or {})]
    spent = [t for t in spent if (st.get("copies") or {}).get(t[2], 99) < 99]
    if not spent:
        return {}
    sets, = pool.map(_probe_job, [(setup, 97)])
    without = []
    for i, m, _tm in spent:
        four = next((c for _g, c in sets[setup.team[i]]
                     if m not in c and len(set(c) - set(setup.moves[i])) == 1), None)
        without.append(_swapped(setup, i, four or [x for x in setup.moves[i] if x != m]))
    base, *rows = play_all(pool, [setup] + without, seed0, fights)
    out = {}
    for (i, m, tm), r in zip(spent, rows):
        gain, err = _gain(base, r)
        out[(plteam.member_name(st["pokemon"][setup.team[i]]), m, tm)] = (round(gain, 3), round(err, 3))
    return out


# ---- 3 and 4. practice and the reading ---------------------------------------------------------------------

def played_by(player, s, team, boss_keys, start):
    """A search with what this player learned and an empty graph."""
    if player["weights"]:
        features = plfast.Features(s, team, boss_keys)
        value = plfast.OwnValue(len(features(start)))
        value.w = [np.asarray(w, np.float32) for w in player["weights"]]
    else:
        features = plfast.RaceFeatures(s, team, boss_keys)
        value = plfast.SharedValue(features)
    return plfast.new_search(start, features, value, {k: list(v) for k, v in player["hints"].items()}, seed=1)


def read_again(st, boss_keys, flags, player, seeds, luck="real"):
    """[plfast.play's result] of a trained player on these dice, in this
    state of the game. With the player saved before a patch and the state
    made after it, the difference is the patch's. A player with no weights of
    its own is the shared one."""
    setup = Setup(*player["setup"])
    s = state(st, setup)
    plplan.reset()
    start = plfast.opening(s, setup.team, boss_keys, flags, setup.lead)
    search = plfast.for_reading(played_by(player, s, setup.team, boss_keys, start))
    return [plfast.read_one(search, start, seed, plfast.READING["looks"], luck) for seed in seeds]


def save_player(path, player):
    """The trained player and its six, in one file with no code in it."""
    setup = Setup(*player["setup"])
    about = {"setup": setup._asdict(), "hints": [[list(k), v] for k, v in player["hints"].items()]}
    np.savez_compressed(path, about=np.array(json.dumps(about)), **{f"w{i}": w for i, w in enumerate(player["weights"])})


def load_player(path):
    with np.load(path) as z:
        about = json.loads(str(z["about"]))
        s = about["setup"]
        return {"setup": Setup(tuple(s["team"]), tuple(map(tuple, s["moves"])), tuple(s["held"]), s["lead"]),
                "hints": {tuple(k): v for k, v in about["hints"]},
                "weights": [z[f"w{i}"] for i in range(len(z.files) - 1)]}


def batches(fights, seed0):
    """The dice of a reading in the lots it is played in. A search learns as
    it plays, so the same dice in other lots are not the same reading."""
    return [range(seed0 + i, seed0 + min(i + BATCH, fights)) for i in range(0, fights, BATCH)]


def proof_dice():
    """The dice that tell the joined players and the shared one apart: not
    those that picked which practices to join."""
    return batches(PROVED, PROOF + 4 * BATCH)


def read_all(pool, player, fights, seed0, luck):
    jobs = [(player, c, luck) for c in batches(fights, seed0)]
    return [r for rows in pool.map(_read_job, jobs, chunksize=1) for r in rows]


def numbers(rows):
    """A reading's numbers in plteam.Tally's form."""
    n = len(rows)
    return {"fights": n, "won": sum(r["won"] for r in rows) / n, "faints": sum(r["deaths"] for r in rows) / n,
            "clean": sum(r["won"] and not r["deaths"] for r in rows) / n}


def by_fight(rows):
    """[(won, faints, worth)] of a reading's fights, which a reading on the
    same dice after a change is set against (plreread)."""
    return [(r["won"], r["deaths"], round(r["worth"], 4)) for r in rows]


def _start(st, keys, boss_keys, flags, pools):
    """What the workers read, set before they are forked."""
    _JOB.update(st=st, keys=list(keys), boss_keys=list(boss_keys), flags=flags, pools=pools)


def search(st, keys, boss_keys, flags, procs=None, out_dir=None, seed=0, sixes=None, log=print, race_how=None,
           rounds=TUNE_ROUNDS, practice=None, keep=SIXES, in_c=True, last=None, again=None):
    """One fight on one box, start to finish: {"winner", "winner_keys",
    "moves", "items", "lead", "real", "unlucky", "rows", "tuned", "minutes"
    ...}. `sixes` replaces the screen's top sixes. `last` is an earlier
    reading's player, with its "worth" then: its six races beside them, and it
    stands against the new ones as it is, so a good six once found is never
    lost and a fight that has not changed only reads better. Where it now
    plays otherwise, the fight has changed, and its six is practised again
    too. The fights are played in C (plengine) unless `in_c` is off or this
    machine has no compiler. With `again` (fitted) the tuning also tries the
    items that only damage rows can count; the result's "state" is the one
    its keys belong to."""
    from . import plengine                           # it reads this module
    t0 = time.time()
    quick = plengine.start() if in_c else plengine.stop()
    st = dict(st, moves=dict(st["moves"]), pokemon=dict(st["pokemon"]))
    pools = {k: list(st["moves"][k]) for k in keys}
    top, _scores, M, moves = plteam.screen(st, keys, boss_keys)
    slots = plteam.Slots(st, keys, M)
    _start(st, keys, boss_keys, flags, pools)
    if quick:                                        # what the workers would each work out again
        plengine.prepare(st)
        _play_job((with_items(st, top[0], {k: moves[k] for k in top[0]}), [0]))
    name = lambda k: plteam.member_name(st["pokemon"][k])
    log(f"  screened {len(keys)} in {time.time() - t0:.0f} s; fights are played in {'C' if quick else 'Python'}")
    took = {"screen": time.time() - t0}
    with plplan.fork_pool(procs or plplan.pool_size()) as pool:
        t = time.time()
        raced = race(st, [list(s) for s in sixes or top], slots, moves, pool, seed, log, race_how or RACE,
                     begin=[last["setup"]] if last else [])
        raced = [s for s in raced if not last or set(s.team) != set(last["setup"].team)][:keep]
        took["race"] = time.time() - t
    if again:
        t = time.time()
        st, boss_keys, flags, fit = fitted(st, boss_keys, raced + ([last["setup"]] if last else []), again)
        raced, last = fit[:len(raced)], last and dict(last, setup=fit[-1])
        _start(st, st["fits"], boss_keys, flags, {k: list(st["moves"][k]) for k in st["fits"]})
        if quick:
            plengine.prepare(st)
        took["fitting"] = time.time() - t
    with plplan.fork_pool(procs or plplan.pool_size()) as pool:
        t = time.time()
        with ThreadPoolExecutor(keep) as each:
            tuned = list(each.map(lambda i: tune(st, raced[i], pool, i + 10 * seed, rounds, log),
                                  range(len(raced))))
        took["tuning"] = time.time() - t
    # The six are tuned side by side from threads, which only a Pool takes. A
    # practice leaves its worker large, so from here on the workers are ones
    # that are replaced, forked with no thread left beside them.
    with plplan.fork_pool(procs or plplan.pool_size(), room=plplan.ROOM) as pool:
        t, dice = time.time(), proof_dice()

        def prove(runs):
            proof = pool.map(_read_job, [(r, d, "real") for r in runs for d in dice])
            for i, r in enumerate(runs):
                r["worth"] = float(np.mean([x["worth"] for rows in proof[i * len(dice):(i + 1) * len(dice)] for x in rows]))
        if last:
            then, last = last.get("worth"), dict(last, rounds=[], seconds=0.0)
            prove([last])
            changed = then is None or abs(last["worth"] - then) > 0.001
            log(f"  the last reading's player: worth {last['worth']:.3f}" + (f", {then} then" if changed else ", as then"))
            if changed:
                tuned.append((last["setup"], last["tuned"]))
        jobs = [(s, 100 * seed + i, 4 * BATCH, practice or {}) for s, _c in tuned for i in range(PRACTICES)]
        got = pool.map(_practice_job, jobs)
        runs = [joined(got[i:i + PRACTICES]) for i in range(0, len(got), PRACTICES)]
        runs += [{"setup": s, "weights": [], "hints": {}, "rounds": [], "seconds": 0.0} for s, _c in tuned]
        prove(runs)
        for r in runs:
            log(f"  {'practised' if r['weights'] else 'shared player on'} {', '.join(name(k) for k in r['setup'].team)}: "
                f"worth {r['worth']:.3f}, {r['seconds']:.0f} s of a core")
        took["practice"] = time.time() - t
        player = max(runs, key=lambda r: r["worth"], default=last)      # a small box may hold no other six
        if last and last["worth"] + STAY >= player["worth"]:
            player = last
        win, changes = player["setup"], last["tuned"] if player is last else next(c for s, c in tuned if s == player["setup"])
        t = time.time()
        rows = read_all(pool, player, REAL, REAL_DICE, "real")
        hard = read_all(pool, player, UNLUCKY, UNLUCKY_DICE, "unlucky")
        prices = tm_prices(st, win, pool)
        took["reading"] = time.time() - t
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        save_player(os.path.join(out_dir, "player.npz"), player)
    real, unlucky = numbers(rows), numbers(hard)
    log(f"  {', '.join(name(k) for k in win.team)}: {real['won']:.0%} won, {real['faints']:.2f} faints; very unlucky "
        f"{unlucky['won']:.0%}, {unlucky['faints']:.2f}; {(time.time() - t0) / 60:.1f} minutes")
    return {"winner": [name(k) for k in win.team], "winner_keys": list(win.team), "lead": name(win.team[win.lead]),
            "moves": {name(k): list(m) for k, m in zip(win.team, win.moves)},
            "items": {name(k): it for k, it in zip(win.team, win.held) if it},
            "real": real, "unlucky": unlucky, "tuned": changes, "setup": win._asdict(),
            "worth": round(player["worth"], 4), "kept": player is last,
            "each": {"real": by_fight(rows), "unlucky": by_fight(hard)},
            "rows": [(r["won"], r["deaths"], r["won"] and not r["deaths"], r["faints"]) for r in rows], "state": st,
            "practice": [{"six": [name(k) for k in r["setup"].team], "practised": bool(r["weights"]),
                          "worth": round(r["worth"], 3),
                          "rounds": r["rounds"], "seconds": r["seconds"]} for r in runs],
            "tm_prices": [{"member": a, "move": m, "tm": tm, "worth": v, "error": e}
                          for (a, m, tm), (v, e) in prices.items()],
            "took": {k: round(v, 1) for k, v in took.items()}, "minutes": round((time.time() - t0) / 60, 1)}
