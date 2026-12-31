"""The fast search (plfast, plfastlearn, plfastpick), on Mars with the hand six.

    PYTHONPATH=. python3 -m tools.oxide.balance.test_plfast
"""
import contextlib
import inspect
import io
import math
import os
import random
import sys
import tempfile

from . import plfast, plfastlearn, plfastpick as pick, plgoal3, plplan, plstep3
from . import fightsim as fs, plteam
import numpy as np

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(bool(ok))
    print(f"  {'ok  ' if ok else 'FAIL'}  {name:78} {detail}", flush=True)


def fight():
    f = plstep3.FIGHTS["mars"]
    prep = plstep3.prepare(f, f["six"], f["items"])
    boss_keys, flags, _s = prep["variants"][0]
    return prep["st"], tuple(f"p{i}" for i in range(6)), list(boss_keys), flags


def same_battle(a, b):
    """Whether two battles agree on everything a turn reads."""
    skip = {"p", "b", "log", "dice", "rng"}
    def side(x, y):
        return ({k: v for k, v in x.__dict__.items() if k != "mons"} == {k: v for k, v in y.__dict__.items() if k != "mons"}
                and all(m.__dict__ == n.__dict__ for m, n in zip(x.mons, y.mons)))
    return ({k: v for k, v in a.__dict__.items() if k not in skip} == {k: v for k, v in b.__dict__.items() if k not in skip}
            and side(a.p, b.p) and side(a.b, b.b))


def plain(rows):
    return [(r["won"], r["deaths"], r["turns"], round(r["worth"], 9)) for r in rows]


def the_player(st, team, boss_keys, flags):
    was = fs.player_replacement
    rows = plfast.read(st, team, boss_keys, flags, 1, 12)
    again = plfast.read(st, team, boss_keys, flags, 1, 12)
    s = plfast.summary(rows)
    check("a reading repeats, dice for dice", plain(rows) == plain(again))
    check("the shared player wins Mars with the hand six, with no practice", s["won"] >= 0.9,
          f"won {s['won']:.0%}, {s['faints']:.2f} faints")
    check("today's planner still picks its own replacements afterwards",
          was is plplan._player_replacement and fs.player_replacement is was)
    check("every faint is listed with the enemy out", all(len(r["faints"]) == r["deaths"] for r in rows))
    hard = plfast.summary(plfast.read(st, team, boss_keys, flags, 1, 12, luck="unlucky"))
    check("very unlucky dice are no kinder", hard["worth"] <= s["worth"] + 0.1,
          f"worth {hard['worth']:.2f} against {s['worth']:.2f}")


def positions(st, team, boss_keys, flags):
    """A few real positions of a fight, waiting ones among them."""
    start = plfast.opening(st, team, boss_keys, flags, 0)
    features = plfast.RaceFeatures(st, team, boss_keys)
    s = plfast.Search(start, features, plfast.SharedValue(features), seed=3, keep=True)
    for seed in range(3):
        plfast.play(s, start, seed)
    return start, features, s


def the_graph(st, team, boss_keys, flags):
    start, features, s = positions(st, team, boss_keys, flags)
    nodes = [nd for nd in s.nodes.values() if type(nd.b) is not plfast.Packed]
    before = [plplan.clone(nd.b) for nd in nodes]
    s.pack()
    after = [s.packer.unpack(nd.b) for nd in nodes]
    check("a packed position comes back whole", len(nodes) > 500 and all(map(same_battle, before, after)),
          f"{len(nodes)} positions, {sum(nd.waiting for nd in nodes)} waiting for a replacement")
    rows = np.stack([nd.x for nd in nodes[:300]])
    many = s.value.many(rows)
    check("the shared player values a position the same alone as in a batch",
          max(abs(s.value.one(x) - v) for x, v in zip(rows, many)) < 1e-5)
    b = plplan.clone(start)
    x = np.array(features(b), np.float32)
    plain_ = plfast.Features(st, team, boss_keys)
    base = len(plain_(start))
    rowsets = []
    for w in (None,) + plfast.WEATHERS:
        b.weather, b.weather_turns = w, 0
        rowsets.append(plain_(b))
    check("each weather has its own row, where the trial's never did", len(set(map(tuple, rowsets))) == 5)
    front = np.array(x)
    front[:base] = rowsets[1]
    check("and the shared player, taught without it, pays it no heed", abs(s.value.one(x) - s.value.one(front)) < 1e-6)


def the_lessons():
    """settle on a graph small enough to work by hand: A's first option leads
    to B or to a win, its second to a loss; B's only option always wins."""
    class Stub:
        def many(self, rows):
            return np.full(len(rows), 0.5)

    def node(outs):
        nd = plfast.Node()
        nd.x, nd.v, nd.v0, nd.waiting = np.zeros(1, np.float32), 0.0, 0.0, False
        nd.acts, nd.out, nd.q = list(range(len(outs))), outs, [0.0] * len(outs)
        return nd
    b = node([[1.0, 1.0, 1.0]])
    a = node([[b, 1.0], [0.0]])
    leaf = node([])
    leaf.acts = None

    class Graph:
        nodes = {1: a, 2: b, 3: leaf}
    plfastlearn.settle(Graph, Stub())
    d = plfast.DISCOUNT
    vb = 3 / 4 * d + 1 / 4 * 0.5
    qa = d * (vb + 1) / 2
    va = 2 / 3 * qa + 1 / 3 * 0.5
    check("values passed back through the graph match the sum by hand",
          abs(b.v - vb) < 1e-6 and abs(a.q[0] - qa) < 1e-6 and abs(a.v - va) < 1e-6 and leaf.v == 0.5,
          f"{a.v:.4f} against {va:.4f}")
    got = plfastlearn.luck_free({"worth": 0.9, "turns": 10, "luck": 0.3, "at": [(4, 0.1), (10, 0.3)]})
    check("an ending has the luck after each choice taken out", abs(got[0] - (0.9 * d ** 6 - 0.2)) < 1e-9
          and abs(got[1] - 0.9) < 1e-9, str(got))
    rng = np.random.default_rng(1)
    x = rng.normal(size=(3000, 6)).astype(np.float32)
    y = (1 / (1 + np.exp(-2 * x[:, 0] + x[:, 1] * x[:, 2]))).astype(np.float32)
    net = plfast.OwnValue(6)
    first = net.fit(x, y, np.ones(3000, np.float32), epochs=1)
    last = net.fit(x, y, np.ones(3000, np.float32), epochs=20)
    check("the fight's own network learns", last < first / 3, f"error {first:.4f} to {last:.4f}")


def practice(st, team, boss_keys, flags):
    small = dict(rounds=2, fights=4, endgames=4)
    t = plfastlearn.practise(st, team, boss_keys, flags, 0, head_start=4, **small)
    rows = plfastlearn.read(t, 6)
    cold = plfastlearn.practise(st, team, boss_keys, flags, 0, head_start=0, **small)
    check("a practice starts from the shared player's fights, on the row that player reads",
          t.head_start is not None and cold.head_start is None and isinstance(t.search.features, plfast.RaceFeatures)
          and not isinstance(cold.search.features, plfast.RaceFeatures), f"{t.head_start:.0%} of its first fights won")
    setup = pick.Setup(team, tuple(tuple(st["moves"][k]) for k in team), tuple(st["held"][k] for k in team), 0)
    player = {"setup": setup, "weights": t.value.w, "hints": t.search.hints}
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "player.npz")
        pick.save_player(path, player)
        kept = pick.load_player(path)
    check("a saved player comes back with its six, and plays the same fights",
          kept["setup"] == setup and plain(pick.read_again(st, boss_keys, flags, kept, range(3000, 3006))) == plain(
              pick.read_again(st, boss_keys, flags, player, range(3000, 3006))))
    old, alone = dict(player, weights=cold.value.w, hints=cold.search.hints), plfast.for_reading(cold.fresh())
    check("a player saved before there was a head start still plays as it did",
          plain(pick.read_again(st, boss_keys, flags, old, range(3000, 3004))) == plain(
              [plfast.read_one(alone, alone.start, n, plfast.READING["looks"]) for n in range(3000, 3004)]))
    # Two practices joined: one network that answers with the average.
    size = len(t.search.features(t.search.start))
    nets = [plfast.OwnValue(size, seed=i) for i in (5, 6)]
    for n in nets:
        n.w[4], n.w[5] = np.linspace(-1, 1, len(n.w[4])).astype(np.float32), np.array([0.3 * n.w[0][0, 0]], np.float32)
    both = pick.joined([dict(player, weights=n.w, worth=w, seconds=1.0, hints={"a": [w, 10.0]}) for n, w in zip(nets, (0.5, 0.7))])
    one, logit = plfast.OwnValue(size), lambda v: math.log(v / (1 - v))
    one.w, x = both["weights"], np.random.default_rng(2).normal(size=size).astype(np.float32)
    check("players joined answer with the average of what each would say",
          abs(logit(one.one(x)) - (logit(nets[0].one(x)) + logit(nets[1].one(x))) / 2) < 1e-4
          and abs(both["hints"]["a"][0] - 0.6) < 1e-9, f"{one.one(x):.4f}")
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "player.npz")
        pick.save_player(path, dict(both, hints={}))
        wide = pick.load_player(path)
    check("and play whole fights, saved or not", plain(pick.read_again(st, boss_keys, flags, wide, range(3000, 3004)))
          == plain(pick.read_again(st, boss_keys, flags, dict(both, hints={}), range(3000, 3004))))
    shared = {"setup": setup, "weights": [], "hints": {}}
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "player.npz")
        pick.save_player(path, shared)
        kept = pick.load_player(path)
    far = plain(pick.read_again(st, boss_keys, flags, kept, range(3000, 3001)))
    was, plfast.READING = plfast.READING, {"looks": plfast.LOOKS, "explore": plfast.EXPLORE, "fresh": plfast.FRESH}
    near = plain(pick.read_again(st, boss_keys, flags, kept, range(3000, 3004)))
    plfast.READING = was
    check("a player with no weights of its own is the shared one, saved or not",
          near == plain(plfast.read(st, team, boss_keys, flags, 0, 4)))
    check("a reading looks further than that, by its own settings", far != near[:1] and was["looks"] > plfast.LOOKS)
    check("a fresh graph after practice plays whole fights", len(rows) == 6 and all(r["turns"] for r in rows))


def the_choice(st, team, boss_keys, flags):
    moves = tuple(tuple(st["moves"][k]) for k in team)
    setup = pick.Setup(team, moves, tuple(st["held"][k] for k in team), 0)
    pick._start(st, list(team), boss_keys, flags, {k: list(st["moves"][k]) for k in team})
    other = setup._replace(lead=1)
    got = []
    for procs in (1, 3):
        with plplan.fork_pool(procs) as pool:
            got.append(pick.play_all(pool, [setup, other], 500, 14))
    check("a comparison does not depend on the number of workers", got[0] == got[1] and len(got[0][1]) == 14)
    # What a walk says each item would have done.
    ways = lambda *its: [[(k, None)] + [(k, it) for it in its] for k in team]
    walk = pick._walk_job((setup, ways("Leftovers", "Old Gateau"), range(6)))
    left, none = (sum(r[i][n] for r in walk for i in range(6)) for n in (1, 2))
    check("Leftovers are worth something in a fight, and an item that does nothing is not", left > 10 * abs(none),
          f"{left / 6:.3f} and {none / 6:.3f} a fight")
    # One Miracle Seed between two, and a count of the rest.
    s = {"split": "Roark", "pokemon": {"a": {}, "b": {}}, "item_stock": {"boosters": {"Grass": "Miracle Seed"}, "Leftovers": 0, "Sitrus Berry": 2,
                                          "Macho Brace": 1}}
    two = pick.Setup(("a", "b"), (("Giga Drain",), ("Giga Drain", "Tackle")), ("Miracle Seed", "Sitrus Berry"), 0)
    offered = []

    def given(st, setup, *worths):
        """The items handed out where a walk says they are worth this much."""
        def walks(hands):
            offered[:] = [[it for _k, it in mine] for mine in hands]
            return [[[w.get(it, 0.0) for _k, it in mine] for w, mine in zip(worths, hands)]] * 3
        gain, new = pick.weigh_items(st, setup, walks)
        return round(gain, 3), new.held
    check("the one booster goes to whom it is worth more, though another holds it",
          given(s, two, {"Miracle Seed": 0.1, "Sitrus Berry": 0.05}, {"Miracle Seed": 0.3, "Sitrus Berry": 0.05})
          == (0.2, ("Sitrus Berry", "Miracle Seed")) and offered == [[None, "Miracle Seed", "Sitrus Berry", "Macho Brace"]] * 2, str(offered))
    check("both hold the item there are two of, and one worth no more than another is left alone",
          given(s, two, {"Sitrus Berry": 0.2}, {"Sitrus Berry": 0.2}) == (0.2, ("Sitrus Berry", "Sitrus Berry"))
          and given(s, two, {"Miracle Seed": 0.1, "Macho Brace": 0.101}, {"Sitrus Berry": 0.1}) == (0.0, two.held))
    check("what only does harm is not held", given(s, two, {"Miracle Seed": -0.1, "Sitrus Berry": -0.1, "Macho Brace": -0.1}, {"Sitrus Berry": 0.1})
          == (0.1, (None, "Sitrus Berry")))
    s["pokemon"] = {"a": {"evolved_with": ["ITEM_MIRACLE_SEED"]}, "b": {}}
    s["item_stock"]["copies"] = {"Miracle Seed": 1, "Meadow Plate": 1}
    given(s, two._replace(held=("Meadow Plate", None)), {}, {})
    check("an item a member evolved holding is not offered again, the type's next one is",
          offered == [[None, "Meadow Plate", "Sitrus Berry", "Macho Brace"]] * 2, str(offered))
    s = {"moves": {}, "copies": {"ITEM_TM06": 1}, "pokemon": {k: {"by_machine": {"Toxic": "ITEM_TM06"}} for k in "ab"}}
    one = pick.Setup(("a", "b"), (("Toxic",), ("Tackle",)), (None, None), 0)
    check("one copy of a TM goes to one member", not pick.too_many(s, one)
          and pick.too_many(s, one._replace(moves=(("Toxic",), ("Toxic",)))))


class Catches:
    """Thirty catches, each worth something to a six that only its fights
    show: on paper the poor ones look best."""
    keys = slots = [f"c{i}" for i in range(30)]
    slot_of, cost = {k: k for k in keys}, {k: {} for k in keys}
    adds = {k: 0.08 * ((7 * i) % 30) / 29 for i, k in enumerate(keys)}

    def best(self, slots):
        six = tuple(sorted(set(slots), key=self.keys.index))
        return -sum(self.adds[k] for k in six), six

    def team(self, slots):
        return self.best(slots)[1]


def the_race():
    """The race for a six, on fights that are one throw of the dice each."""
    c = Catches()
    st = {"pokemon": {k: {"species": k} for k in c.keys}}
    worth = lambda team: 0.3 + sum(c.adds[k] for k in team)
    lost = lambda team, seed: random.Random(f"{team} {seed}").random() >= worth(team)
    job = lambda a: ([(0.0, False, 6, 0) if lost(a[0].team, s) else (1.0, True, 0, 0) for s in a[1]], a[2])
    here = type("Here", (), {"imap": staticmethod(map)})
    make = lambda team: pick.Setup(team, ((),) * 6, (None,) * 6, 0)
    poor = sorted(c.keys, key=c.adds.get)
    first = [poor[i:i + 5] + [poor[-1 - i]] for i in range(12)]
    run = lambda seed, how: pick.race(st, first, c, None, here, seed, lambda *_a: None, how, job, make)[0].team
    old = {k: v for k, v in dict(pick.RACE, generations=5).items() if k != "learned"}
    most = worth(poor[-6:])
    short = [most - np.mean([worth(run(seed, how)) for seed in range(12)]) for how in (pick.RACE, old)]
    check("the race learns which catches win, where paper has it wrong", short[0] < 0.1 and short[0] < 0.65 * short[1],
          f"{short[0]:.3f} short of the best six, {short[1]:.3f} without learning")
    check("and the same dice give the same six", run(1, pick.RACE) == run(1, pick.RACE))
    check("a race that does not ask for it breeds as it did before", run(1, old) == ("c10", "c19", "c20", "c23", "c24", "c25"),
          str(run(1, old)))


def the_tuned():
    """What goes on from the tuning, and the swaps, on fights that are one
    throw of the dice each. Until 2026-12-30 only the race's best two were
    tuned, and a tuned six always went on."""
    c = Catches()
    st = {"pokemon": {k: {"species": k} for k in c.keys}, "moves": {}, "split": "Roark",
          "item_stock": {"boosters": {}, "Leftovers": 1, "Sitrus Berry": 1, "Macho Brace": 0}}
    worth = lambda s: 0.1 + sum(c.adds[k] for k in s.team) + (0.2 if ("Good",) in s.moves else 0) - (0.2 if ("Bad",) in s.moves else 0)
    made = lambda team, *four: pick.Setup(tuple(team), (four or ("Tackle",),) * 1 + (("Tackle",),) * 5, (None,) * 6, 0)
    kept = {n: getattr(pick, n) for n in ("tune", "play_all")}
    pick.play_all = lambda _pool, setups, seed0, fights: [
        [(1.0, True, 0) if random.Random(f"{s.team} {seed0 + n}").random() < worth(s) else (0.0, False, 6) for n in range(fights)]
        for s in setups]
    pick.tune = lambda _st, s, _pool, seed, _rounds, _log: (
        s._replace(moves=((("Bad",) if seed == 7 else ("Good",)),) + s.moves[1:]), [f"seed {seed}"])
    try:
        two = [made(c.keys[:6]), made(c.keys[6:12])]
        a, b = pick.tune_all(st, two, None, [7, 8], 3, None, "race")
        check("a tuned six goes on only where it beats the one it came from",
              a.setup == two[0] and not a.changes and b.setup.moves[0] == ("Good",) and b.changes == ["seed 8"] and b.worth > b.before,
              f"{a.before:.2f} and {b.before:.2f} to {a.worth:.2f} and {b.worth:.2f}")
        check("and says what it lost, a lost fight as six", abs(b.lost - 6 * (1 - b.worth)) < 1e-9, f"{b.lost:.2f}")
        c.cands, moves, seen = {k: [k] for k in c.keys}, {k: ("Tackle",) for k in c.keys}, set()
        parent = b.setup._replace(held=("Leftovers",) + (None,) * 5)
        known = {"c20": [("c20", ("Good",))]}
        new = pick.swaps(st, [parent], known, c, moves, seen)
        into = lambda s: next(i for i, k in enumerate(s.team) if k not in parent.team)
        check("every other catch takes every seat, the rest as they were", len(new) == 24 * 6 + 6
              and all(sum(x != y for x, y in zip(s.team, parent.team)) == 1 for s in new)
              and all(s.moves[j] == parent.moves[j] and s.held[j] == parent.held[j] for s in new for j in range(6) if j != into(s)), str(len(new)))
        check("a newcomer tries the moves a tuned six gave it first, and holds what is left",
              [s.moves[1] for s in new if s.team[1] == "c20"] == [("Good",), ("Tackle",)]
              and {s.held[into(s)] for s in new if into(s)} == {"Sitrus Berry"}
              and {s.held[0] for s in new if not into(s)} == {"Leftovers"})
        check("what has been tried is not tried again", not pick.swaps(st, [parent], known, c, moves, seen))
        own = pick.swaps(st, [parent], {"c7": [("c7", ("Better",)), ("c7", ("Tackle",))]}, c, moves, seen)
        check("a member tries the moves another tuned six gave it, holding what it holds",
              [(s.team, s.moves[1], s.held) for s in own] == [(parent.team, ("Better",), parent.held)], str(len(own)))
        first = pick.halved(None, new, ((40, 60), (120, 20), (400, 2)), 100)
        every, best = [worth(s) for s in new], [worth(new[i]) for i in first]
        check("the best swaps are found by playing", len(best) == 2 and np.mean(best) > max(every) - 0.05,
              f"{np.mean(best):.2f} on average, the best there is {max(every):.2f}, all of them {np.mean(every):.2f}")
        asked, sixes = [], [0.9 + 0.004 * i for i in range(24)]
        run = lambda i, n: {"promise": sixes[i] + random.Random(f"{i} {n}").gauss(0, 0.02)}
        tried = [[run(i, 0)] for i in range(24)]
        last = pick.heated(tried, pick.HEATS, lambda some, which: asked.append((len(some), list(which))) or [
            [run(i, n) for n in which] for i in some])
        check("the sixes that do best after one practice practise on", asked == [(6, [1]), (3, list(range(2, 8)))]
              and sorted(map(len, tried)) == [1] * 18 + [2] * 3 + [8] * 3 and [len(tried[i]) for i in last] == [8] * 3
              and min(sixes[i] for i in last) > 0.95, " and ".join(f"{sixes[i]:.3f}" for i in last) + f" of {max(sixes):.3f}")
        # A six that costs two Pokemon a fight, played without a mistake, and
        # one that costs half a Pokemon, by a player that throws away one
        # fight in twenty. The second is the better six.
        steady, careless = [(0.95, True, 2)] * 40, [(1.0, True, 0), (0.975, True, 1)] * 19 + [(0.0, False, 6)] * 2
        check("a learner's lost fights do not hide what its six costs", pick.promise(careless) > pick.promise(steady)
              and pick._worth(careless) < pick._worth(steady), f"{pick.promise(careless):.3f} and {pick.promise(steady):.3f}")
        often = [(1.0, True, 0)] * 7 + [(0.0, False, 6)] * 3
        check("a six that loses often is still passed over", pick.promise(often) < pick.promise(steady), f"{pick.promise(often):.3f}")
    finally:
        for n, v in kept.items():
            setattr(pick, n, v)


def a_whole_reading(st, team, boss_keys, flags):
    """The search from its screen to its numbers, in a small way."""
    names = "PRACTICES REAL UNLUCKY PROVED PROBE_FIGHTS POSITIONS CHANGES FINALS CHECKED SETTLED".split()
    kept, pool, rooms = {n: getattr(pick, n) for n in names}, plplan.fork_pool, []
    for n, small in zip(names, (2, 6, 2, 6, 2, 4, 2, 1, 2, 6)):
        setattr(pick, n, small)
    plplan.fork_pool = lambda procs, room=None: rooms.append(room) or pool(procs, room)
    how = dict(pick.RACE, top=1, first=((2, 1),), new=((2, 1),), breed=1, generations=1, last=((2, 1),), keep=1)
    told = []
    small = lambda n=3, **more: pick.search(st, list(team), boss_keys, flags, procs=n, log=told.append, race_how=how, rounds=1,
                                            keep=1, practice=dict(rounds=1, fights=2, endgames=2, head_start=2), **more)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            got = [small(1), small(out_dir=tmp)]
            last = dict(pick.load_player(os.path.join(tmp, "player.npz")), tuned=["then"], worth=got[1]["worth"])
        told.clear()
        again = [(small(seed=1, last=x), " ".join(told), told.clear())[:2] for x in (last, dict(last, worth=0.1))]
    finally:
        plplan.fork_pool = pool
        for n, v in kept.items():
            setattr(pick, n, v)
    same = "winner_keys moves items lead real unlucky each tm_prices".split()
    check("a whole reading does not depend on the number of workers", [got[0][k] for k in same] == [got[1][k] for k in same]
          and len(got[0]["each"]["real"]) == 6, f"{got[0]['real']['won']:.0%} won")
    check("its workers are replaced once a practice has left them large", rooms == [None, None, plplan.ROOM, plplan.ROOM, plplan.ROOM] * 4, str(rooms))
    kept = [k for k in same if k != "tm_prices"]
    (a, said), (b, warned) = again
    check("the last reading's player stands as it is, on a fight that has not changed, and reads the same",
          a["kept"] and a["tuned"] == ["then"] and [a[k] for k in kept] == [got[1][k] for k in kept] and "as then" in said, said[:160])
    check("and where it plays otherwise than it did, its six is practised again too",
          "0.1 then" in warned and len(b["practice"]) == len(a["practice"]) + 2, f"{len(a['practice'])}, {len(b['practice'])}")


def switched_over():
    """The fast search reads the bosses, and the old one's numbers stay apart
    from its own (Ian, 2026-12-24)."""
    p = inspect.signature(plgoal3.read_box).parameters
    check("a boss is read by the fast search unless the old one is asked for", p["old"].default is False)

    def refused(how, job):
        kept = plgoal3.results
        plgoal3.results = lambda run: {"roark": [{"how": how, "kind": "gym leader"}]}
        try:
            job()
            return False
        except SystemExit:
            return True
        finally:
            plgoal3.results = kept
    check("the difficulty store takes no reading by the old search",
          refused(plgoal3.OLD, lambda: plgoal3.store("x", "x", path=os.devnull)))
    with contextlib.redirect_stdout(io.StringIO()):
        mixed = [refused(how, lambda: plgoal3.run_all("x", [], 1, 1, args))
                 for how in (plgoal3.OLD, plgoal3.FAST) for args in ((), ("--old",))]
    check("a run holds the readings of one search only", mixed == [True, False, False, True], str(mixed))
    src = "\n".join(inspect.getsource(m) for m in (plplan, plteam))
    check("the old planner and team search never call the fast one", "plfast" not in src)


def main():
    random.seed(0)
    f = fight()
    the_player(*f)
    the_graph(*f)
    the_lessons()
    practice(*f)
    the_choice(*f)
    the_race()
    the_tuned()
    a_whole_reading(*f)
    switched_over()
    print(f"\n{sum(RESULTS)}/{len(RESULTS)} passed")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
