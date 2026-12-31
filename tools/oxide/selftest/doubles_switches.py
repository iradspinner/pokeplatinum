#!/usr/bin/env python3
"""Holds when the simulator's trainers switch in a double battle against the
game's own.

    PYTHONPATH=. python3 tools/oxide/selftest/doubles_switches.py [-n 40] [-s 12] [-j 2] [--often 0.15]
                                                                   [--fight volkner] [--state file]

A switch answers what happened the turn before, so each opening of Mars and
Jupiter at Spear Pillar beside Barry (doubles_ai) is played through its first
turn, in the game and in the simulator, the player making the same two choices
in both. On the second turn it counts how often each trainer passes over its
moves without scoring them, which is a switch, or a move that goes on from the
turn before. The game's count is then set beside the simulator's odds, opening
by opening and over all of them, with who came in. With --fight it plays a true
double, where the trainer's two share one party and the player picks for both of
its own.

A trainer seldom switches, so `--often` plays only the openings in which the
simulator has one of them do it at least that often: they say whether a rule
comes up as often as it should. Only a run without it can find a rule that the
simulator lacks.
"""
import argparse
import collections
import math
import multiprocessing
import os
import pickle
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import doubles_ai as da  # noqa: E402
import engine  # noqa: E402
from tools.oxide.balance import fightai, fightsim as fs, perfectline as pl, pldoubles, plplan  # noqa: E402


PIVOTS = {"U-turn", "Volt Switch", "Flip Turn", "Parting Shot", "Baton Pass", "Teleport", "Chilly Reception", "Shed Tail"}


def openings(st, keys, n, seed):
    """n openings: (the player's three, the moves of each, the trainers'
    parties, its choices on two turns as (move slot, target battler)). A true
    double has four of the player's, and two turns for each of its two slots."""
    r, out = random.Random(seed), []
    # A pivot is left out: the kit and the simulator need not bring in the same Pokemon on one.
    st = dict(st, moves={k: [m for m in v if fs.move(m).name not in PIVOTS] for k, v in st["moves"].items()})
    plain = [k for k in keys if "-" not in st["pokemon"][k]["species"] and st["pokemon"][k]["species"] != "Wormadam" and len(st["moves"][k]) >= 4]
    first = lambda party, k: [k] + [x for x in party if x != k]    # noqa: E731
    for i in range(n):
        team, taken = [], set()
        while len(team) < (3 if st["partners"] else 4):
            k = r.choice(plain)
            if st["pokemon"][k]["species"] not in taken:
                team.append(k)
                taken.add(st["pokemon"][k]["species"])
        moves = {}
        for k in team:
            hits = [m for m in st["moves"][k] if fs.move(m).damaging() and fs.move(m).range == "SINGLE_TARGET"]
            moves[k] = (r.sample(hits, min(4, len(hits))) + [m for m in st["moves"][k] if m not in hits])[:4]
        if not st["partners"]:
            party = st["bosses"][0]
            front = r.sample(party, 2)
            out.append((team, moves, [front + [x for x in party if x not in front]],
                        [[(r.randint(1, 4), r.choice((1, 3))) for _ in range(2)] for _ in range(2)]))
            continue
        out.append((team, moves, [first(p, p[(i + j * (i // 6)) % len(p)]) for j, p in enumerate([*st["bosses"], *st["partners"]])],
                    [(r.randint(1, 4), r.choice((1, 3))) for _ in range(2)]))
    return out


def simulated(st, opening, rolls):
    """({battler: how often of `rolls` it chose a second turn's move without
    scoring any}, {battler: how often it got to choose}, {battler: Counter of
    who it switched to}, the item each of the player's holds)."""
    team, moves, parties, script = opening
    s = dict(st, moves=dict(st["moves"], **moves), held={}, bosses=parties[:2], partners=parties[2:], base_weather=None)
    alone = not parties[2:]
    b, rng = pldoubles.opening(s, team, (0, 1) if alone else (0,)), random.Random(1)
    skipped, asked, to = collections.Counter(), collections.Counter(), collections.defaultdict(collections.Counter)
    four = lambda c: {0: c.p.mons[c.p.active], 2: c.p.mons[c.p.active2], 1: c.b.mons[c.b.active], 3: c.b.mons[c.b.active2]}    # noqa: E731
    for _ in range(rolls):
        c = plplan.clone(b)
        c.dice, c.rng = pl.RunDice(rng, luck="real"), rng
        fs.doubles_ready(c)
        c.down = fs.fallen(c)
        mine = []
        for me, (slot, target) in zip([four(c)[i] for i in ((0, 2) if alone else (0,))], [x[0] for x in script] if alone else script):
            forced = fightai.forced_choice(me)
            mine.append((me, ("move", forced[1], None) if forced else ("move", me.moves[slot - 1], four(c)[target])))
        if fs.doubles_turn(c, mine + fs.doubles_foes(c)):
            fell = [me for me, _a in mine if me.hp <= 0]
            if len(fell) == 2:
                continue                             # left out of both counts: _run says why
            out = {c.p.active, c.p.active2} if alone else {c.p.active}
            while True:                              # the kit sends in the first that can fight
                if not fs.doubles_refill(c, pick=next((i for i in range(len(team)) if c.p.mons[i].hp > 0 and i not in out), None)
                                         if fell else None):
                    break
            fs.next_turn(c, c.down)
        if fs.doubles_over(c):
            continue
        fs.doubles_ready(c)
        at = four(c)
        for mon, a in fs.doubles_foes(c):
            who = next(i for i, m in at.items() if m is mon)
            asked[who] += 1
            if a[0] == "switch" or mon.lock or mon.charging is not None or mon.recharge:
                skipped[who] += 1
                to[who][(c.p if mon.side == "p" else c.b).mons[a[1]].species if a[0] == "switch" else "goes on"] += 1
    return dict(skipped), dict(asked), dict(to), [m.item for m in b.p.mons[:len(team)]]


def came_in(events, alone=False):
    """[(battler, who came in)] of the trainers' switches among a turn's events.
    One trainer's two are not told apart: both are given as battler 1."""
    said, out = [d[0].strip() for k, d in events if k == "msg"], []
    for i, line in enumerate(said):
        if "withdrew" in line or "come back!" in line:
            who = 1 if alone or "Mars" in line else 3 if "Jupiter" in line else 2
            new = next((x for x in said[i + 1:] if "sent out" in x or x.startswith("Go!")), "")
            out.append((who, new.rstrip("!").split("sent out ")[-1].split("Go! ")[-1].title()))
    return out


def _run(job):
    """The same from the game, over these seeds: how often each skipped its
    moves, got to choose, who it switched to, and the logs of those battles. A
    true double in which both of the player's fell on turn 1 is left out, since
    the kit's and the simulator's order of sending in need not agree."""
    (team, moves, parties, script), held, seeds = job
    ST, CONSTS = da.ST, da.CONSTS
    parties = [[da.in_game(ST["pokemon"][k], ST["moves"][k], *CONSTS[k]) for k in p] for p in parties]
    mine = [da.in_game(dict(ST["pokemon"][k], item=h), moves[k]) for k, h in zip(team, held)]
    skipped, asked, to, logs = collections.Counter(), collections.Counter(), collections.defaultdict(collections.Counter), []
    alone = len(parties) == 1
    how = dict(battle_type=engine.DOUBLES | engine.TRAINER, trainers=(0, *da.TRAINERS, 0, *da.TRAINERS)) if alone else \
        dict(battle_type=da.WITH_PARTNER, ally=parties[2], foe2=parties[1], trainers=(0, *da.TRAINERS))
    if alone:
        script, how["ally_script"] = script
    for seed in seeds:
        r = da.RUNNER.play(mine, parties[0], script, None, seed=seed, max_frames=20000, **how)
        if len(r.turns) < 2:
            continue
        if alone and sum(d[0].strip().endswith("fainted!") and "foe's" not in d[0] for k, d in r.turn_events(1) if k == "msg") == 2:
            continue
        for who, name in came_in(r.turn_events(2), alone):
            to[who][name] += 1
        scored = {d[0] for k, d in r.turn_events(2) if k == "aimed"}
        for who in ((1, 3) if alone else (1, 2, 3)):
            asked[who] += 1
            if who not in scored:
                skipped[who] += 1
                logs.append((who, r.transcript()))
    return dict(skipped), dict(asked), dict(to), logs


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("-n", type=int, default=40, help="openings")
    ap.add_argument("-s", type=int, default=12, help="seeds each is played on in the game")
    ap.add_argument("-r", type=int, default=200, help="times each is played in the simulator")
    ap.add_argument("-j", type=int, default=2)
    ap.add_argument("--run", type=int, default=1, help="the made-up box")
    ap.add_argument("--fight", default=da.FIGHT, choices=[da.FIGHT, *da.TRUE_DOUBLES])
    ap.add_argument("--state", help="a pickled (state, keys) to use in place of preparing one")
    ap.add_argument("--often", type=float, default=0, help="play only the openings where a trainer switches at least this share of the time")
    ap.add_argument("--sim-only", action="store_true")
    ap.add_argument("--out", default="/tmp/doubles_switches.pkl")
    args = ap.parse_args()
    st, keys = pickle.load(open(args.state, "rb"))[:2] if args.state else pldoubles.prepared(args.fight, args.run)[:2]
    names, ids = da.seated(args.fight, st)
    jobs = openings(st, keys, args.n, 7)
    with multiprocessing.get_context("fork").Pool(args.j) as pool:
        sim = pool.starmap(simulated, [(st, o, args.r) for o in jobs], 1)
    if args.often:
        kept = [(o, x) for o, x in zip(jobs, sim) if any(n >= args.often * x[1][who] for who, n in x[0].items())]
        print(f"{len(kept)} of {len(jobs)} openings have a trainer switch at least {args.often:.0%} of the time", flush=True)
        jobs, sim = [o for o, _ in kept], [x for _, x in kept]
    pickle.dump((jobs, None, sim), open(args.out, "wb"))
    game = [({}, {}, {}, [])] * len(jobs)
    if not args.sim_only:
        with multiprocessing.get_context("spawn").Pool(args.j, da._start, (st, da.files(st, names), ids)) as pool:
            game = []
            for one in pool.imap(_run, [(o, x[3], range(1 + i * args.s, 1 + (i + 1) * args.s)) for i, (o, x) in enumerate(zip(jobs, sim))]):
                game.append(one)
                print(f"  {len(game)} of {len(jobs)} openings played", flush=True)
        pickle.dump((jobs, game, sim), open(args.out, "wb"))
    return report(st, jobs, game, sim)


def report(st, jobs, game, sim):
    """Prints both sides' counts by trainer; True where they are too far apart
    for luck."""
    bad, alone = False, len(jobs[0][2]) == 1
    if alone:                                        # who came in is one list for the trainer's two
        sim = [(s, t, {1: collections.Counter(to.get(1, {})) + collections.Counter(to.get(3, {}))}, i) for s, t, to, i in sim]
    for who in ((1, 3) if alone else (1, 2, 3)):
        got = n = want = var = 0
        for o, (g, asked, _in, _logs), (s, tried, _to, _items) in zip(jobs, game, sim):
            p, k = s.get(who, 0) / max(1, tried.get(who, 0)), asked.get(who, 0)
            got, n, want, var = got + g.get(who, 0), n + k, want + p * k, var + k * p * (1 - p) + k * k * p * (1 - p) / max(1, tried.get(who, 0))
            if k and (p == 0) != (g.get(who, 0) == 0) and abs(g.get(who, 0) - p * k) > 3 * math.sqrt(k * max(p, .02) * (1 - min(p, .98))):
                front = " / ".join(st["pokemon"][x]["species"] for x in
                                   ((o[0][0], o[2][0][0], o[0][1], o[2][0][1]) if alone else (o[0][0], o[2][0][0], o[2][2][0], o[2][1][0])))
                print(f"  {da.SEATS[who]}: {g.get(who, 0)} of {k} in the game, the simulator {p:.0%}: {front}")
        shares = [s.get(who, 0) / max(1, t.get(who, 0)) for s, t, _to, _i in sim]
        off = (got - want) / math.sqrt(var) if var else 0
        bad |= abs(off) > 3
        print(f"{da.SEATS[who]}: switched or went on {got} of {n} times in the game, {want:.1f} expected by the simulator "
              f"({off:+.1f} standard errors); it does so in {sum(x > 0 for x in shares)} of {len(shares)} openings")
        plain = lambda n: n.replace("-Galar", "").replace("-Mow", "").title()    # noqa: E731
        new = [(n, k, {plain(x) for x in to.get(who, ())}) for (_g, _a, into, _l), (_s, _t, to, _i) in zip(game, sim)
               for n, k in into.get(who, {}).items()]
        odd = [n for n, _k, can in new if n not in can]
        print(f"  {sum(k for _n, k, _c in new)} Pokemon came in, {len(odd)} that the simulator didn't send in there {odd or ''}")
    return bad


if __name__ == "__main__":
    sys.exit(main())
