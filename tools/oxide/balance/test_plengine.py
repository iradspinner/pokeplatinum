"""The fast search in C (plengine, simc) against the Python it is written from.

    PYTHONPATH=. python3 -m tools.oxide.balance.test_plengine [fight] [sixes]

Every state is compared whole after every turn, dice and all, over random
sixes with random moves and items, where most moves and abilities get a turn.
Then whole fights, the race's, practice and the tuning's trials, which must
come out the same to the last digit when no network is asked. Skipped where
there is no gcc.
"""
import random
import shutil
import sys

import numpy as np

from . import fightsim as fs, perfectline as pl, plfast, plfastlearn, plfastpick as pick, plplan, plstep3, plteam
from .simc import engine as eng, translate

RESULTS = []
ITEMS = ("Leftovers", "Sitrus Berry", "Choice Scarf", "Choice Band", "Life Orb", "Focus Sash", "Rocky Helmet", "Quick Claw",
         "King's Rock", "Lum Berry", "Custap Berry", "White Herb", "Air Balloon", "Weakness Policy", "Eject Button", "Red Card",
         "Toxic Orb", "Flame Orb", "Black Sludge", "Expert Belt", "Loaded Dice", None)


def check(name, ok, detail=""):
    RESULTS.append(bool(ok))
    print(f"  {'ok  ' if ok else 'FAIL'}  {name:78} {detail}", flush=True)


def differences(e, a, b, path="", seen=None, out=None):
    """Where a Python value and the engine's copy of it part: [(path, ours,
    the engine's)], order and shared objects included."""
    seen, out = {} if seen is None else seen, [] if out is None else out
    if isinstance(b, eng.Seen):
        if type(a).__name__ != b.of or seen.setdefault(id(a), b) is not b:
            out.append((path, type(a).__name__, b.of))
        elif not hasattr(b, "_met"):
            b.__dict__["_met"] = True
            held = translate.state_of(a)
            for _at, k in e.fields[type(a)]:
                if k == "luck":                      # the planner's own count, which no fight reads
                    continue
                if k in held or k in b.__dict__:
                    x = held[k] if k in held else getattr(a, k, "nothing")
                    differences(e, x, b.__dict__.get(k, "nothing"), f"{path}.{k}", seen, out)
    elif a is b:
        pass
    elif isinstance(a, (list, tuple)) and type(a) is type(b) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            differences(e, x, y, f"{path}[{i}]", seen, out)
    elif isinstance(a, dict) and isinstance(b, dict) and list(a) == list(b):
        for k in a:
            differences(e, a[k], b[k], f"{path}[{k!r}]", seen, out)
    elif isinstance(a, random.Random) and isinstance(b, random.Random):
        if a.getstate()[1] != b.getstate()[1]:
            out.append((path, "dice", "other dice"))
    elif isinstance(a, (set, frozenset)) and isinstance(b, set):
        if set(a) != b:
            out.append((path, a, b))
    elif a != b or isinstance(a, float) != isinstance(b, float):
        out.append((path, a, b))
    return out


def turns(engine, st, team, boss_keys, flags, seed, after=None):
    """One fight of random choices, each turn played by both from the same
    state: (turns, the moves used, the first difference or None).
    `after(b)` is told of the position each turn leaves."""
    e = engine.ENGINE
    plplan.reset()
    e.reset()
    e.load(st, lend=True)
    b, rng, choose, used = plfast.opening(st, team, boss_keys, flags, 0), random.Random(seed), random.Random(seed + 1), set()
    b.dice, b.rng = pl.RunDice(rng, luck="unlucky" if seed % 3 == 0 else "real"), rng
    there, dice = e.load_all([b, rng])
    n = 0
    while b.turn < 60 and b.p.alive() and b.b.alive():
        options = plplan.options(b)
        d = differences(e, options, e.dump(e.call(plplan.options, there)))
        if d:
            return n, used, ("options", *d[0])
        act = choose.choice(options)
        name = act[1].name if act[0] == "move" else "switch"
        theirs = e.load(("move", fs.move(name)) if act[0] == "move" else act)
        who = b.p.cur().species, b.b.cur().species
        plplan.real_turn(b, act, rng)
        try:
            e.call(plplan.real_turn, there, theirs, dice)
        except eng.EngineError as err:
            return n, used, (name, who, str(err))
        used.add(name)
        n += 1
        if after:
            after(b)
        d = differences(e, (b, rng), (e.dump(there), e.dump(dice)))
        if d:
            return n, used, (name, who, *d[0])
    return n, used, None


def random_sixes(engine, st, boss_keys, flags, sixes, seed=7):
    """Both sides with two of their own moves each and two from anywhere in
    the game, any ability, any of ITEMS. A move with no damage row deals
    nothing, and the rest of what it does still happens."""
    r, n, used, wrong, broken = random.Random(seed), 0, set(), [], 0
    box = [k for k in st["player"] if k in st["pokemon"]]
    names = sorted({fs.move(m["name"]).name for m in fs.pokedex_moves().values()} - {"Struggle"})
    powers = sorted({a for p in fs.calc.blob()["poks"].values() for a in (p.get("abilities") or {}).values()})
    for i in range(sixes):
        team = r.sample(box, min(6, len(box)))
        both = [*team, *boss_keys]
        moves = {k: [*r.sample(list(st["moves"][k]), min(2, len(st["moves"][k]))), *r.sample(names, 2)] for k in both}
        pokemon = {k: dict(st["pokemon"][k], ability=r.choice(powers), item=r.choice(ITEMS)) for k in both}
        s = dict(st, moves=dict(st["moves"], **moves), held={k: r.choice(ITEMS) for k in team},
                 pokemon=dict(st["pokemon"], **pokemon))
        for j in range(2):
            try:
                t, m, d = turns(engine, s, team, boss_keys, flags, 1000 * seed + 2 * i + j)
            except (KeyError, TypeError, ValueError) as e:       # the simulator itself has no answer to this mix
                broken += 1
                print("    the Python stops:", type(e).__name__, str(e)[:100])
                continue
            n, used = n + t, used | m
            wrong += [d] if d else []
    check(f"{sixes} random sixes, two fights each: every turn the same, dice and all", not wrong and n > 5 * sixes,
          f"{n} turns, {len(used)} moves, {broken} fights the Python cannot play")
    for d in wrong[:12]:
        print("   ", str(d)[:300])


# The moves whose power remembers what happened before them (fightsim.next_turn),
# and the ones that make something happen: a miss, a failure, a stat that falls.
REMEMBERS = ("Stomping Tantrum", "Temper Flare", "Echoed Voice", "Retaliate", "Lash Out")
SETS_OFF = ("Protect", "Leer", "Stealth Rock", "Toxic", "Zap Cannon", "Triple Axel", "Substitute", "Sucker Punch",
            "Close Combat", "Fly", "Baton Pass", "U-turn", "Transform", "Swords Dance")


def remembering(engine, st, boss_keys, flags, sixes, seed=11):
    """Fights between Pokemon with two of REMEMBERS and two of SETS_OFF each,
    every one of them with a damage row: the pair's own first one that deals
    something."""
    r, n, wrong, seen = random.Random(seed), 0, [], set()
    box, extra = [k for k in st["player"] if k in st["pokemon"]], REMEMBERS + SETS_OFF
    rows = {}
    for k, row in st["rows"].items():
        some = next((m for m in row["moves"].values() if "error" not in m and m["rolls"][-1] > 0), None)
        rows[k] = dict(row, moves=dict(row["moves"], **{m: some for m in extra if some and fs.move(m).damaging()}))
    for i in range(sixes):
        team = r.sample(box, min(6, len(box)))
        moves = {k: [*r.sample(REMEMBERS, 2), *r.sample(SETS_OFF, 2)] for k in [*team, *boss_keys]}
        s = dict(st, moves=dict(st["moves"], **moves), rows=rows, retaliate=True)
        t, used, d = turns(engine, s, team, boss_keys, flags, 1000 * seed + i)
        n, seen, wrong = n + t, seen | used, wrong + ([d] if d else [])
    check(f"{sixes} fights with the moves whose power remembers: every turn the same", not wrong and set(REMEMBERS) <= seen,
          f"{n} turns, {len(seen)} moves")
    for d in wrong[:6]:
        print("   ", str(d)[:300])


# The items a hit, a stat or a repeated move sets off (2026-12-28), and moves
# that do it: hits of the types they answer, physical and special, and rises.
SET_OFF = ("Metronome", "Red Card", "Eject Button", "Weakness Policy", "Absorb Bulb", "Cell Battery", "Jaboca Berry",
           "Mirror Herb", "Figy Berry", "Wiki Berry", "Mago Berry", "Aguav Berry", "Iapapa Berry", "Roseli Berry")
STRIKES = ("Tackle", "Surf", "Aqua Tail", "Thunderbolt", "Thunder Punch", "Earthquake", "Rock Slide", "Moonblast",
           "Play Rough", "Double Hit", "Bullet Seed", "Triple Axel", "Dragon Tail", "U-turn", "Pluck", "Fling", "Outrage")
RISES = ("Swords Dance", "Dragon Dance", "Bulk Up", "Calm Mind", "Substitute", "Protect", "Teatime", "Rage", "Skull Bash")


def holding(engine, st, boss_keys, flags, sixes, seed=17):
    """Fights where every Pokemon holds one of SET_OFF, with a nature of its
    own and three of STRIKES to one of RISES, each with a damage row as in
    remembering; every one of the items must have been set off."""
    r, n, wrong, seen = random.Random(seed), 0, [], set()
    box, rows = [k for k in st["player"] if k in st["pokemon"]], {}
    for k, row in st["rows"].items():
        some = next((m for m in row["moves"].values() if "error" not in m and m["rolls"][-1] > 0), None)
        rows[k] = dict(row, moves=dict(row["moves"], **{m: some for m in STRIKES if some}))
    for i in range(sixes):
        team = r.sample(box, min(6, len(box)))
        both = [*team, *boss_keys]
        items = {k: r.choice(SET_OFF) for k in both}
        moves = {k: [*r.sample(STRIKES, 3), r.choice(RISES)] for k in both}
        pokemon = {k: dict(st["pokemon"][k], item=items[k], nature=r.choice(sorted(fs.NATURES))) for k in both}
        s = dict(st, moves=dict(st["moves"], **moves), rows=rows, held={k: items[k] for k in team},
                 pokemon=dict(st["pokemon"], **pokemon), mirror_herb=True)

        def after(b):
            for m in b.p.mons + b.b.mons:
                if m.recycle == items[m.key] or m.beat:
                    seen.add(items[m.key])
        t, _used, d = turns(engine, s, team, boss_keys, flags, 1000 * seed + i, after)
        n, wrong = n + t, wrong + ([d] if d else [])
    check(f"{sixes} fights with the items a hit or a rise sets off: every turn the same", not wrong and seen == set(SET_OFF),
          f"{n} turns, {len(seen)} of {len(SET_OFF)} items set off")
    for d in wrong[:6]:
        print("   ", str(d)[:300])


def both(engine, make, work):
    """What the Python and the C make of the same work."""
    out = []
    for on in (None, engine):
        plfast.ENGINE = on
        plplan.reset()
        out.append(work(make()))
    return out


def whole(engine, st, team, boss_keys, flags):
    """What the scorer asks the engine for, from start to end, on HP alone."""
    start = plfast.opening(st, team, boss_keys, flags, 0)
    starts = [plfast.opening(st, team, boss_keys, flags, i) for i in range(len(team))]
    row, race = plfast.Features(st, team, boss_keys), plfast.RaceFeatures(st, team, boss_keys)

    def reading(s):
        return [plfast.read_one(s, start, i, luck=luck) for i in range(4) for luck in ("real", "unlucky")], s.hints

    def raced(s):
        return [plfast.race_fight(s, starts, i, 24) for i in range(4)], s.hints

    def practice(s):
        rng, dice, out = random.Random(5), np.random.default_rng(1), []
        for foes in range(1, len(start.b.mons) + 1):
            for _ in range(4):
                plfastlearn.endgame(s, start, rng, foes)
                s.pack()
        for i in range(4):
            won, rows, worth = plfastlearn.lesson(s, start, i)
            out += [won, np.stack(rows).tolist(), worth]
            s.pack()
        out += [a.tolist() for a in plfastlearn.used(s, dice)]
        plfastlearn.settle(s, plfast.OwnValue(len(row(start)), seed=1))
        return [*out, rng.random(), s.size(), [a.tolist() for a in plfastlearn.used(s, dice)], plfastlearn.lesson(s, start, 9)[2]]

    def tuning(s):
        for i in range(4):
            pick.probe_fight(s, start, i)
        counts = pick.reached(s)
        k = max(range(len(counts)), key=lambda i: counts[i])
        which, names = list(range(min(6, counts[k]))), sorted({m for ms in st["moves"].values() for m in ms})[:10]
        return counts, pick.first_tries(s, k, which, names), pick.tries(s, k, which, names)

    def weighing(s):
        hands = [[(k, it) for it in (None, "Leftovers", "Sitrus Berry", "Quick Claw", "Lum Berry", "Air Balloon", "Focus Band")]
                 for k in team]
        return [pick.item_walk(s, start, i, hands) for i in range(4)]

    new = plfast.new_search
    for name, make, work in (("whole fights, at real odds and unlucky", lambda: new(start, row, seed=1), reading),
                             ("the race's fights, each led by the best-looking lead", lambda: new(start, race, seed=2), raced),
                             ("practice: made-up positions, lessons, and the values passed back",
                              lambda: new(start, row, seed=1, keep=True, extra=4), practice),
                             ("the tuning's trials of other moves",
                              lambda: new(start, race, seed=1, keep=True, kind=pick._Prober), tuning),
                             ("what other items would have done in a fight",
                              lambda: new(start, race, seed=1, keep=True, kind=pick._Prober), weighing)):
        ours, theirs = both(engine, make, work)
        check(name + ": the same", ours == theirs)

    # The networks: asked for the same rows, and asked again after a lesson.
    shared = plfast.SharedValue(race)
    ours, theirs = both(engine, lambda: new(start, race, shared, seed=1),
                        lambda s: [(r["won"], r["turns"], r["worth"]) for r in (plfast.read_one(s, start, i) for i in range(8))])
    check("with the shared networks, the same fights won", ours == theirs, f"{sum(r[0] for r in ours)} of {len(ours)}")
    x = np.array(row(start), np.float32)
    rows = np.random.default_rng(0).random((400, len(x)), np.float32)
    own, s, seen = plfast.OwnValue(len(x), seed=3), new(start, row, seed=1, keep=True), []
    for _ in range(2):
        own.fit(rows, rows[:, 0], np.ones(len(rows), np.float32))
        s.value = own
        seen.append((judged(s, x), own.one(x)))
    check("a network taught again is asked again, not remembered", all(abs(a - b) < 1e-5 for a, b in seen) and
          abs(seen[0][0] - seen[1][0]) > 1e-4, str(seen))
    new(start, row, seed=1)
    try:
        plfast.read_one(s, start, 1)
        check("an older search says its graph is gone", False)
    except eng.EngineError:
        check("an older search says its graph is gone", True)


def screen():
    """plteam.score_sixes with the C behind it against the numpy, on tables
    full of ties and on ones with none, one of them as wide as two halves."""
    r, same = np.random.default_rng(4), []
    for n, enemies, half, keep in ((24, 6, True, 500), (30, 6, False, 3000), (26, 12, True, 1000), (9, 5, True, 40), (6, 6, True, 10)):
        M = r.integers(-8, 7, (n, enemies)) / 2 if half else r.normal(0, 2, (n, enemies))
        quick, plteam.QUICK_SIXES = plteam.QUICK_SIXES, None
        slow = plteam.score_sixes(M, keep=keep, index=True)
        plteam.QUICK_SIXES = quick
        same.append(plteam.score_sixes(M, keep=keep, index=True) == slow)
    check("the screen's best sixes, scores and order: the same", all(same), str(same))


def judged(s, x):
    """What the engine's search says a row is worth."""
    e = s.e
    return e.dump(e.call(plfast.OwnValue.one, s._get("value"), e.load(x)))


def main(name="mars", sixes=30):
    if not shutil.which("gcc"):
        print("  0/0 passed: no gcc here, so the fast search plays in Python and there is no C to check")
        return 0
    from . import plengine
    f = plstep3.FIGHTS[name]
    prep = plstep3.prepare(f, f["six"], f["items"])
    boss_keys, flags, _s = prep["variants"][0]
    st, team = prep["st"], tuple(f"p{i}" for i in range(6))
    try:
        check("the engine starts", plengine.start())
        plengine.prepare(st)
        screen()
        random_sixes(plengine, st, list(boss_keys), flags, sixes)
        remembering(plengine, st, list(boss_keys), flags, sixes // 2)
        holding(plengine, st, list(boss_keys), flags, sixes // 2)
        whole(plengine, st, team, list(boss_keys), flags)
    finally:
        plengine.stop()
    print(f"\n{sum(RESULTS)}/{len(RESULTS)} passed")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.setrecursionlimit(20000)
    sys.exit(main(*sys.argv[1:2], *map(int, sys.argv[2:3])))
