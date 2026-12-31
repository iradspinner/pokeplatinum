"""Practice for the fast search (plfast): one six against one fight.

The shared player reads any fight without practice, but it knows only the
damage race, not what this fight turns on. Practice teaches a small network of
the fight's own (plfast.OwnValue), in 2 to 4.5 minutes of a core:

1. The shared player goes first (HEAD_START): it looks at made-up positions
   with one enemy left, then two, up to the whole team, and plays whole
   fights. The fight's own network learns from all of it. On a hard boss a
   practice that began from nothing won 34 to 96 percent of fights by luck,
   and one that begins here 83 to 97 (2026-12-30).
2. Then rounds of whole fights from the opening. After each round the network
   learns from every position used often enough, and from how the fights ended
   with the dice's luck taken out (luck_free).

Without a head start the network begins on the made-up positions alone, taught
after each number of enemies, so each stage's looks end at positions the last
one taught.

The graph is kept from start to finish. After each round every position in it
is valued again by the new network, and the values are passed back through the
outcomes already drawn until they settle, which costs no simulation (settle).

Practising the same six twice moves the number by several points, more than a
small change to a fight does. To compare a fight before and after a patch, read
both with one trained player.
"""
import math
import random
import time

import numpy as np

from . import plfast, plplan

ENDGAMES = 120       # made-up positions for each number of enemies left, half of them with a head start
HEAD_START = 96      # whole fights the shared player plays before the fight's own network takes over
ROUNDS = 10
FIGHTS = 48          # practice fights a round
WANDER = 0.12        # how often practice plays an option other than its best
LEAD_LOOKS = 24      # looks to pick a practice fight's lead, where it may change
EXTRA = 4            # outcomes drawn to judge a choice's luck
FIT = 24000          # graph positions a lesson uses at most
ENDINGS = 8000       # fight positions kept for lessons, newest first
USED = 4             # looks a position needs before it is taught
ENDING_SHARE = 0.7   # a fight position's lesson: its ending, the rest its looks
RATE = (2e-3, 5e-4)  # how fast it learns, first round and last


def scatter(start, rng, foes):
    """A made-up later position: `foes` enemies and some of mine left, most of
    them worn down."""
    b = plplan.clone(start)
    theirs = rng.sample(range(len(b.b.mons)), foes)
    mine = rng.sample(range(len(b.p.mons)), rng.randint(1, len(b.p.mons)))
    for side, left in ((b.p, mine), (b.b, theirs)):
        for i, m in enumerate(side.mons):
            if i not in left:
                m.hp = 0
            elif rng.random() < 0.6:
                m.hp = max(1, int(m.maxhp * rng.uniform(0.1, 1.0)))
        side.active = rng.choice(left)
    b.turn = 1 + rng.randrange(20)
    b.dice = b.rng = None
    return b


def luck_free(fight):
    """For each decision of a fight, how it ended from there with the luck of
    the dice after it taken out."""
    return [min(1.0, max(0.0, fight["worth"] * plfast.DISCOUNT ** (fight["turns"] - turn) - (fight["luck"] - luck)))
            for turn, luck in fight["at"]]


def feed(fight, ends):
    """A fight's own ending counts as one more outcome of every choice made on
    the way to it."""
    for (nd, i), z in zip(fight["visited"], ends):
        nd.out[i].append(float(z) / plfast.DISCOUNT)


@plfast.in_c
def endgame(search, start, rng, foes):
    """Look from a made-up position as a decision in a fight does."""
    nd, _new = search.get(scatter(start, rng, foes), False)
    for _ in range(plfast.LOOKS):
        search.sim(nd)


@plfast.in_c
def lesson(search, start, seed):
    """One practice fight: (won, the rows of the positions it chose at, what
    each is to be taught as)."""
    p = plfast.play(search, start, seed, wander=WANDER)
    ends = luck_free(p)
    feed(p, ends)
    return (p["won"], [search.row(nd) for nd, _i in p["visited"]],
            [ENDING_SHARE * z + (1 - ENDING_SHARE) * nd.v for (nd, _i), z in zip(p["visited"], ends)])


def used(search, rng):
    """(rows, worths) of the graph's positions looked into often enough to
    teach from, a sample of FIT where there are more."""
    if hasattr(search, "used"):
        return search.used(USED, FIT, rng)
    nodes = [x for x in search.nodes.values() if x.n >= USED]
    if len(nodes) > FIT:
        nodes = [nodes[j] for j in rng.choice(len(nodes), FIT, replace=False)]
    return np.stack([x.x for x in nodes]), np.array([x.v for x in nodes], np.float32)


def settle(search, value, sweeps=60, caution=0.04, chunk=20000):
    """Value every stored position by the new network, then pass the values
    back through every stored outcome until they stop moving: each option is
    the average of its outcomes, each position its best option's worth, mixed
    with the network's own word while that option has few outcomes."""
    if hasattr(search, "settle"):
        search.settle(value, sweeps, caution)
        return
    nodes = list(search.nodes.values())
    n, at = len(nodes), {id(x): i for i, x in enumerate(nodes)}
    v0 = np.concatenate([value.many(np.stack([x.x for x in nodes[i:i + chunk]]))
                         for i in range(0, n, chunk)]).astype(np.float64)
    # Every tried option is one row of `owner`; every outcome one row of
    # `child`, which points at a position or at a finished fight's worth.
    owner, option, count, child, row, ended = [], [], [], [], [], []
    for i, x in enumerate(nodes):
        for a, outs in enumerate(x.out if x.acts is not None else ()):
            if not outs:
                continue
            for o in outs:
                row.append(len(owner))
                j = at.get(id(o)) if isinstance(o, plfast.Node) else None
                if j is None:
                    j = n + len(ended)
                    ended.append(o.v if isinstance(o, plfast.Node) else o)
                child.append(j)
            owner.append(i)
            option.append(a)
            count.append(len(outs))
    v = v0.copy()
    if owner:
        own, kids, row = np.array(owner), np.array(child), np.array(row)
        count, m = np.array(count, float), len(owner)
        first = np.flatnonzero(np.r_[True, own[1:] != own[:-1]])     # each position's first option
        group = np.repeat(np.arange(len(first)), np.diff(np.r_[first, m]))
        here, mark = own[first], caution / np.sqrt(count)
        ended = np.array(ended, float)
        for _ in range(sweeps):
            q = plfast.DISCOUNT * np.bincount(row, np.concatenate([v, ended])[kids], m) / count
            low = q - mark
            hit = np.flatnonzero(low >= np.maximum.reduceat(low, first)[group])
            best = hit[np.r_[True, group[hit][1:] != group[hit][:-1]]]
            w = count[best] / (count[best] + 1.0)
            new = w * q[best] + (1 - w) * v0[here]
            moved = np.abs(new - v[here]).max()
            v[here] = new
            if moved < 0.002:
                break
        for i, a, worth in zip(owner, option, q):
            nodes[i].q[a] = float(worth)
    for i, x in enumerate(nodes):
        x.v0, x.v = float(v0[i]), float(v[i])


class Lessons:
    """The network and what it is taught from: the graph's positions, and the
    practice fights' own."""

    def __init__(self, search, seed):
        self.search, self.seed, self.rng = search, seed, np.random.default_rng(seed)
        self.rows, self.worth, self.value = [], [], None

    def teach(self, epochs, lr):
        """One lesson, then every stored position valued again."""
        del self.rows[:-ENDINGS], self.worth[:-ENDINGS]
        rows, worth = used(self.search, self.rng)
        weight = np.full(len(rows), 0.5 if self.rows else 1.0, np.float32)
        if self.rows:
            rows = np.concatenate([rows, np.array(self.rows, np.float32)])
            worth = np.concatenate([worth, np.array(self.worth, np.float32)])
            weight = np.concatenate([weight, np.full(len(self.rows), 3.0, np.float32)])
        self.value = self.value or plfast.OwnValue(rows.shape[1], seed=self.seed)
        err = self.value.fit(rows, np.clip(worth, 0, 1), weight, epochs=epochs, lr=lr, rng=self.rng)
        settle(self.search, self.value)
        self.search.value = self.value
        return math.sqrt(err)


class Trained:
    """A player practised on one six in one fight: `play` reads it, on its
    own graph or on a fresh one."""

    def __init__(self, search, value):
        self.search, self.value, self.seconds, self.rounds, self.head_start = search, value, 0.0, [], None

    def fresh(self, start=None, features=None):
        """A search with what was learned and an empty graph, for this fight
        or, given its opening, for the fight after a patch."""
        s = self.search
        return plfast.new_search(start or s.start, features or s.features, self.value, s.hints, seed=1)


def practise(st, team, boss_keys, flags, lead, seed=0, rounds=ROUNDS, fights=FIGHTS, endgames=ENDGAMES, log=None,
             start=None, starts=None, worth=None, head_start=HEAD_START):
    """A Trained player for this six, moves, items and lead. `head_start` is
    how many fights the shared player plays first. A fight with others behind
    it (plleague) hands in its opening, `starts`, which gives each practice
    fight the openings it may start from, one for each lead, and `worth`, the
    search's own idea of what an ending is worth."""
    t0 = time.process_time()
    plplan.reset()
    start = start or plfast.opening(st, team, boss_keys, flags, lead)
    rng = random.Random(seed)
    features = (plfast.RaceFeatures if head_start else plfast.Features)(st, team, boss_keys)
    s = plfast.new_search(start, features, plfast.SharedValue(features) if head_start else None, seed=seed + 1, keep=True,
                          extra=EXTRA)
    for name, v in (worth or {}).items():
        setattr(s, name, v)
    lessons, out, played = Lessons(s, seed), Trained(s, None), 0

    def play(count):
        """How many of so many practice fights were won."""
        nonlocal played
        won = 0
        for _ in range(count):
            here = start
            if starts:
                here = starts(rng)
                here = here[plfast.best_lead(s, here, LEAD_LOOKS)]
            w, rows, ends = lesson(s, here, 10 ** 6 + seed * 10 ** 5 + played)
            played += 1
            won += w
            lessons.rows += rows
            lessons.worth += ends
            s.pack()
        return won

    for foes in range(1, len(start.b.mons) + 1):
        for _ in range(endgames // 2 if head_start else endgames):
            endgame(s, start, rng, foes)
            s.pack()
        if not head_start:
            lessons.teach(12 if foes < 3 else 6, RATE[0])
    if head_start:
        out.head_start = play(head_start) / head_start
        lessons.teach(20, RATE[0])
    for r in range(rounds):
        won = play(fights)
        err = lessons.teach(6, RATE[0] * (RATE[1] / RATE[0]) ** (r / max(1, rounds - 1)))
        out.rounds.append(won / fights)
        if log:
            log(f"  practice round {r + 1}: {won} of {fights} won, {s.size()} positions, error {err:.3f}, "
                f"{time.process_time() - t0:.0f} s")
    out.value, out.seconds = lessons.value, time.process_time() - t0
    s.extra = 0
    return out


def read(trained, fights=100, seed0=3000, luck="real", start=None, features=None):
    """[plfast.play's result for each seed] with what practice learned, on a
    fresh graph and dice it has not seen."""
    s = trained.fresh(start, features)
    return [plfast.read_one(s, s.start, seed, luck=luck) for seed in range(seed0, seed0 + fights)]
