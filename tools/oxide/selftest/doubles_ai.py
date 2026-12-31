#!/usr/bin/env python3
"""Holds the simulator's double battle AI against the game's own.

    PYTHONPATH=. python3 tools/oxide/selftest/doubles_ai.py [-n 40] [-j 4] [--fight volkner] [--state file]

It opens Mars and Jupiter at Spear Pillar beside Barry in the self-playing test
ROM (make selftest) again and again, each time with another of each trainer's
own Pokemon in front and another of a made-up box's beside Barry, and reads the
scores the game's AI gave each of its moves against each battler on the first
turn. With --fight it opens a true double instead, the player's two against two
of the one trainer's. The simulator scores the same opening many times over. Every score the
game gives has to be one the simulator can give, as many of the AI's rules roll
dice; the shares are then set side by side.

It says where the two differ. The odds of the fight are none of its business.
"""
import argparse
import collections
import json
import multiprocessing
import os
import pickle
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import engine  # noqa: E402
from engine import mon  # noqa: E402
from tools.oxide.balance import fightai, fightsim as fs, perfectline as pl, pldoubles, plgoal3, plfastpick, plplan  # noqa: E402

FIGHT = "mars_jupiter"
BENCH = [mon("BLISSEY", ["Splash"], level=60), mon("CHANSEY", ["Splash"], level=60)]
WITH_PARTNER = 1 << 3 | 1 << 6 | engine.DOUBLES | engine.TRAINER
STATUS = {None: 0, "psn": 1 << 3, "brn": 1 << 4, "par": 1 << 6}
SEATS = {0: "player", 1: "Mars", 2: "Barry", 3: "Jupiter"}
TRUE_DOUBLES = {"volkner": "leader_volkner"}        # one trainer against the player alone: the fight's name and the trainer's file


def prepared(fight, run):
    """(state, keys) of the fight on this box, every Pokemon neutral with IVs
    of 15: the kit is handed one IV for all six stats."""
    with plgoal3.neutral():
        return pldoubles.prepared(fight, run)[:2]


def flat(r):
    """The one IV a trainer's or the box's Pokemon has in every stat."""
    values = set(r["ivs"].values())
    assert len(values) == 1, r
    return values.pop()


def in_game(r, moves, constant=None, form=0):
    moves = [fs.move(m).const.removeprefix("MOVE_") for m in moves]     # the file's name for each
    return mon(constant or r["constant"].removeprefix("SPECIES_"), moves, level=r["level"], ability=r["ability"], item=r["item"] or 0,
               nature=r["nature"], ivs=flat(r), gender={"M": 0, "F": 1}.get(r.get("gender"), 2), form=form)


def files(st, trainers):
    """{key: (species constant, form)} of the trainers' Pokemon, from res/."""
    out = {}
    for keys, name in zip([*st["bosses"], *st["partners"]], trainers):
        party = json.loads((ROOT / f"res/trainers/data/{name}.json").read_text())["party"]
        for k in keys:
            m = party[int(k.split(".")[1])]
            out[k] = m["species"][len("SPECIES_"):], m.get("form", 0)
    return out


def barry(st):
    """The file of the Barry this state holds, by his party."""
    want = [st["pokemon"][k]["species"].upper() for k in st["partners"][0]]
    for path in sorted((ROOT / "res/trainers/data").glob("rival_spear_pillar_*.json")):
        party = json.loads(path.read_text())["party"]
        if [m["species"][len("SPECIES_"):].replace("_", " ") for m in party] == want:
            return path.stem
    raise SystemExit(f"no Barry at Spear Pillar has {want}")


def seated(fight, st):
    """(the trainers' files in the state's order, their ids in the battle's
    seats), and the seats named for this fight."""
    if fight in TRUE_DOUBLES:
        names = seats = [TRUE_DOUBLES[fight]]
        SEATS.update({0: "the player's first", 1: "the trainer's first", 2: "the player's second", 3: "the trainer's second"})
    else:
        names = ["commander_mars_spear_pillar", "commander_jupiter_spear_pillar", barry(st)]
        seats = names[0], names[2], names[1]
    return names, [engine.TRAINERS["TRAINER_" + n.upper()] for n in seats]


def openings(st, keys, n, seed, worn=False):
    """n openings: (the player's lead, its four moves, the three trainers'
    parties with one of their own in front, the HP and status each of the
    four starts with, by battler). In a true double the lead is a pair, with the
    moves of each, and the one party has two others in front each time."""
    r = random.Random(seed)
    plain = [k for k in keys if "-" not in st["pokemon"][k]["species"] and st["pokemon"][k]["species"] != "Wormadam" and len(st["moves"][k]) >= 4]
    first = lambda party, k: [k] + [x for x in party if x != k]    # noqa: E731
    out = []
    for i in range(n):
        if not st["partners"]:
            pair, party = r.sample(plain, 2), st["bosses"][0]
            front = r.sample(party, 2)
            out.append((pair, [r.sample(list(st["moves"][k]), 4) for k in pair], [front + [x for x in party if x not in front]],
                        [wear(r) if worn else (1.0, None) for _ in range(4)]))
            continue
        lead = r.choice(plain)
        out.append((lead, r.sample(list(st["moves"][lead]), 4),
                    [first(p, p[(i + j * (i // 6)) % len(p)]) for j, p in enumerate([*st["bosses"], *st["partners"]])],
                    [wear(r) if worn else (1.0, None) for _ in range(4)]))
    return out


def wear(r):
    """The share of its HP and the status one of the four starts a worn
    opening with."""
    return r.choice((1.0, 0.75, 0.5, 0.35, 0.2, 0.08)), r.choice((None, None, None, "brn", "par", "psn"))


def can_have(status, mon):
    """Whether the type lets it have this status; the game would keep one
    it is handed all the same, but no battle gives it."""
    return not set(mon.types) & {"brn": {"Fire"}, "par": {"Electric"}, "psn": {"Poison", "Steel"}}[status]


def simulated(st, opening, rolls=1500):
    """({(battler, target): Counter of score rows}, {battler: Counter of
    (move, target)}, the four out) by the simulator, from this opening."""
    lead, moves, parties, worn = opening
    team, sets = ([lead], [moves]) if st["partners"] else (lead, moves)
    s = dict(st, moves=dict(st["moves"], **dict(zip(team, sets))), held={}, bosses=parties[:2], partners=parties[2:], base_weather=None)
    rng = random.Random(1)
    b = pldoubles.opening(s, team, tuple(range(len(team))))
    scores, picks = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    out = {0: b.p.mons[b.p.active], 2: b.p.mons[b.p.active2], 1: b.b.mons[b.b.active], 3: b.b.mons[b.b.active2]}
    for i, (share, status) in enumerate(worn):
        m = out[i]
        if m.item in fs.BERRY_CHECK_ITEMS and share <= 0.5:
            share = 0.75        # the game would eat it as the battle opens
        m.hp, m.status = max(1, int(m.maxhp * share)), status if status is None or can_have(status, m) else None
    for _ in range(rolls):
        c = plplan.clone(b)
        c.dice, c.rng = pl.RunDice(rng, luck="real"), rng
        fs.doubles_ready(c)
        four = {0: c.p.mons[c.p.active], 2: c.p.mons[c.p.active2], 1: c.b.mons[c.b.active], 3: c.b.mons[c.b.active2]}
        at = {id(m): i for i, m in four.items()}
        for who in ((1, 2, 3) if st["partners"] else (1, 3)):
            u = four[who]
            c.ai_flags = c.flags_of[u.owner]
            flags = c.ai_flags | 1 << fightai.TAG
            for t, m in four.items():
                if t != who:
                    row = fightai.partner_scores(c, u, m, flags) if m.side == u.side else fightai.score_moves(c, u, m, flags)
                    scores[who, t][tuple(row)] += 1
            a = fightai.choose_doubles(c, u)
            picks[who][("switch", None) if a[0] == "switch" else (a[1].name, at.get(id(a[2])))] += 1
    return scores, picks, out


def _start(st, consts, trainers):
    global RUNNER, ST, CONSTS, TRAINERS
    ST, CONSTS, TRAINERS = st, consts, trainers
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
    RUNNER = engine.Runner()


def _run(job):
    """One opening in the game, on several seeds: ({(battler, target): Counter
    of score rows}, the stats of the four out, the log of the first)."""
    (lead, moves, parties, _worn), items, state, seeds = job
    rows, stats, log, turned = collections.defaultdict(collections.Counter), None, "", collections.Counter()
    parties = [[in_game(ST["pokemon"][k], ST["moves"][k], *CONSTS[k]) for k in p] for p in parties]
    if len(parties) == 1:
        two = [in_game(dict(ST["pokemon"][k], item=items[i]), moves[i]) for i, k in enumerate(lead)]
        four = two[0], parties[0][0], two[1], parties[0][1]
        play = lambda seed: RUNNER.play([*two, *BENCH], parties[0], [1], None, seed=seed, ally_script=[1],  # noqa: E731
                                        battle_type=engine.DOUBLES | engine.TRAINER, trainers=(0, *TRAINERS, 0, *TRAINERS), max_frames=12000)
    else:
        me = in_game(dict(ST["pokemon"][lead], item=items[0]), moves)
        four = me, parties[0][0], parties[2][0], parties[1][0]
        # Two more wait behind it, so that its fall does not end the battle.
        play = lambda seed: RUNNER.play([me, *BENCH], parties[0], [1], None, seed=seed, battle_type=WITH_PARTNER,  # noqa: E731
                                        ally=parties[2], foe2=parties[1], trainers=(0, *TRAINERS), max_frames=12000)
    for m, (hp, status) in zip(four, state):
        m.update(hp=hp, status=STATUS[status])
    for seed in seeds:
        r = play(seed)
        for kind, d in r.turn_events(1):
            if kind == "aimed":
                rows[d[0], d[1]][tuple(d[2:])] += 1
        # Whoever chose a move scored it against the three others first.
        turned.update({d[0] for k, d in r.turn_events(1) if k == "aimed"})
        if r.turns and stats is None:
            stats, log = r.turns[0].mons, r.transcript()
        log = log or r.transcript()
    return rows, stats, log, turned


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("-n", type=int, default=36, help="openings")
    ap.add_argument("-s", type=int, default=8, help="seeds each is played on in the game")
    ap.add_argument("-j", type=int, default=os.cpu_count())
    ap.add_argument("--run", type=int, default=1, help="the made-up box")
    ap.add_argument("--fight", default=FIGHT, choices=[FIGHT, *TRUE_DOUBLES])
    ap.add_argument("--worn", action="store_true", help="start the four worn down: lowered HP, some with a status")
    ap.add_argument("--state", help="a pickled (state, keys) to use in place of preparing one")
    ap.add_argument("--out", default="/tmp/doubles_ai.pkl")
    args = ap.parse_args()
    st, keys = pickle.load(open(args.state, "rb"))[:2] if args.state else prepared(args.fight, args.run)
    names, ids = seated(args.fight, st)
    consts = files(st, names)
    jobs = openings(st, keys, args.n, 3 + args.worn, args.worn)
    with multiprocessing.get_context("fork").Pool(args.j) as pool:
        sim = pool.starmap(simulated, [(st, o) for o in jobs], 1)
    with multiprocessing.get_context("spawn").Pool(args.j, _start, (st, consts, ids)) as pool:
        game = pool.map(_run, [(o, (x[2][0].item, x[2][2].item), [(x[2][k].hp, x[2][k].status) for k in range(4)], range(1 + i * args.s, 1 + (i + 1) * args.s)) for i, (o, x) in enumerate(zip(jobs, sim))], 1)
    pickle.dump((jobs, game, sim), open(args.out, "wb"))
    return report(jobs, game, sim, args.s)


def report(jobs, game, sim, seeds):
    """Prints what differs, and gives True if anything does."""
    seen, wrong = 0, []
    for (rows, stats, log, turned), (scores, picks, out) in zip(game, sim):
        four = " / ".join(f"{SEATS[i]}'s {out[i].species}" for i in range(4))
        if stats is None:
            wrong.append((four, "the first turn never ended in the game:", log[-200:]))
            continue
        for i, m in out.items():
            got = [stats[i][k] for k in ("max_hp", "attack", "defense", "sp_attack", "sp_defense", "speed")]
            want = [m.maxhp, *(m.stats[k] for k in ("atk", "def", "spa", "spd", "spe"))]
            place = i // 2 if out[2].owner == out[0].owner else 0      # in the party of whoever sent it out
            if stats[i]["slot"] == place and got != want:
                wrong.append((SEATS[i], out[i].species, "stats", got, want))
        for who in sorted(picks):
            stayed, switches = turned[who], picks[who]["switch", None] / sum(picks[who].values())
            if stayed < seeds and not switches or stayed == seeds and switches > .5:
                wrong.append((four, SEATS[who], f"switched {seeds - stayed} of {seeds} times, the simulator {switches:.0%}"))
        for (who, t), got in sorted(rows.items()):
            for i, m in enumerate(out[who].moves):
                can = {r[i] for r in scores[who, t]}
                seen += 1
                odd = {r[i]: n for r, n in got.items() if r[i] not in can}
                if odd:
                    wrong.append((SEATS[who], out[who].species, m.name, f"at {SEATS[t]}'s {out[t].species}", odd, sorted(can)))
    print(f"{len(jobs)} openings, {seeds} seeds each: {seen} moves scored against a battler, {len(wrong)} things the simulator can't give")
    for w in wrong[:80]:
        print("  ", *w)
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
