"""The switch-in half of the screen, the planning count and the tuning
(plteam.entry_margins and planning_count, pltune, plplanning).

    PYTHONPATH=. python3 -m tools.oxide.balance.test_pltune
"""
import os
import sys
import tempfile

import numpy as np

from . import fightsim as fs, plplanning, plplan, plteam as pt, pltune

ROARK = [("Geodude", "SPECIES_GEODUDE", "Sturdy", ["Rock Throw", "Defense Curl", "Magnitude", "Tackle"]),
         ("Budew", "SPECIES_BUDEW", "Natural Cure", ["Absorb", "Growth", "Stun Spore", "Synthesis", "Mega Drain"]),
         ("Piplup", "SPECIES_PIPLUP", "Torrent", ["Bubble", "Peck", "Growl", "Water Sport", "Pound"]),
         ("Machop", "SPECIES_MACHOP", "Guts", ["Low Kick", "Karate Chop", "Leer", "Focus Energy", "Rock Tomb"]),
         ("Shinx", "SPECIES_SHINX", "Rivalry", ["Tackle", "Leer", "Spark", "Bite"]),
         ("Starly", "SPECIES_STARLY", "Keen Eye", ["Quick Attack", "Wing Attack", "Growl", "Tackle"])]


def fight():
    recs = [pt.record(c, 14, "Hardy", ab, 15, mv, label=n) for n, c, ab, mv in ROARK]
    return pt.prepare("roark", recs, {"boosters": {}, "Leftovers": 0, "Sitrus Berry": 0})


def tables():
    """The two margins by hand: one member, one enemy, shares given."""
    st = {"trick_room": False, "moves": {}, "pokemon": {}}
    one = lambda mine, theirs, fast, moves=("Tackle",), pools=None: (
        pt.margins(st, ["p"], ["b"], {"p": list(moves)}, {("p", "Tackle"): [mine]}, {("b", "p"): theirs},
                   {"p": 2 if fast else 1, "b": 2 if not fast else 1})[0, 0],
        pt.entry_margins(st, ["p"], ["b"], {"p": list(moves)}, {("p", "Tackle"): [mine]}, {("b", "p"): theirs},
                         {"p": 2 if fast else 1, "b": 2 if not fast else 1}, pools)[0, 0])
    out = [("a member two hits from winning and three from fainting wins the duel, and loses a hit coming in",
            one(0.5, 0.4, True) == (1.5, 0.5), one(0.5, 0.4, True)),
           ("one the hit knocks out as it comes in answers nothing", one(1.0, 1.0, True)[1] == -3.0,
            one(1.0, 1.0, True)),
           ("a healing move in the pool outlasts a hit of under half",
            one(0.2, 0.45, False)[1] < 0 and one(0.2, 0.45, False, pools={"p": ["Tackle", "Recover"]})[1] == 1.0,
            one(0.2, 0.45, False, pools={"p": ["Tackle", "Recover"]})),
           ("but not one of half or more", one(0.2, 0.5, False, pools={"p": ["Tackle", "Recover"]})[1] < 0, "")]
    st["trick_room"] = True
    out.append(("in a permanent Trick Room the slower one moves first", one(0.5, 0.4, False) == (1.5, 0.5),
                one(0.5, 0.4, False)))
    return out


def main():
    results = tables()
    st, keys, bk, fl = fight()
    pc = pt.planning_count(st, keys, bk)
    results.append(("the planning count is a share of the box for each enemy",
                    set(pc) == set(bk) and all(0 <= v <= 1 for v in pc.values()), pc))
    pools = {k: list(st["moves"][k]) for k in keys}
    twice = dict(st, pokemon={k: dict(st["pokemon"][k], catch="one") if k in keys[:2] else st["pokemon"][k]
                              for k in st["pokemon"]})
    results.append(("two versions of a catch count once",
                    all(abs(v * 5 - round(v * 5)) < 1e-9 for v in pt.planning_count(twice, keys, bk).values()), ""))
    _six, _sc, M, _mv = pt.screen(st, keys, bk)
    results.append(("the screen's table holds each enemy twice, the duel and the switch-in, and keeps the pools",
                    M.shape == (6, 2 * len(bk)) and st["pools"] == pools, M.shape))
    results.append(("the duel half is the old table", np.array_equal(
        M[:, :len(bk)], pt.margins(st, keys, bk, {k: st["moves"][k] for k in keys}, *pt.matchups(st, keys, bk))), ""))

    team = tuple(keys)
    mine = pt.matchups(dict(st, moves=dict(st["moves"], **pools)), keys, bk)[0]
    cands = {k: pltune.candidates(st, k, bk, mine) for k in keys}
    results.append(("candidates come from the pool, none already carried, none idle",
                    all(set(c) <= set(pools[k]) - set(st["moves"][k]) - pt.IDLE for k, c in cands.items()), cands))
    b = plplan.make_battle(st, list(team), bk, fl, 1)
    extra = cands[keys[1]]
    before = [m.name for m in b.p.cur().moves]
    t = pltune.trial(b, extra, 1)
    results.append(("a trial weighs the options there are and the moves put beside them, and leaves the battle alone",
                    set(before) & set(t) and set(extra) & set(t) and [m.name for m in b.p.cur().moves] == before,
                    {n: [round(x, 2) for x in v] for n, v in t.items()}))
    both = lambda **v: {n.replace("_", " "): (x, x) for n, x in v.items()}
    rows = [both(Absorb=1.0, Growth=0.0, Recover=3.0, Tackle=0.0, switch_to_X=0.5),
            both(Absorb=1.0, Growth=0.0, Recover=-3.0, Tackle=3.5)] * 4
    pick, gain = pltune.best_four(rows, [0, 0, 1, 1, 2, 2, 3, 3], ["Absorb", "Growth"], ["Recover", "Tackle", "Pound"],
                                  lambda c: "Growth" not in c)
    results.append(("the best four are those worth most over the positions, within what is allowed",
                    set(pick) == {"Absorb", "Recover", "Tackle", "Pound"} and gain == 2.25, (pick, gain)))
    # Thirty moves no better than the four, each read with noise.
    rng = np.random.default_rng(1)
    many = [f"extra {i}" for i in range(30)]
    noise = [{n: tuple(rng.normal(0, 1, 2)) for n in ["Absorb", "Growth", "Tackle", "Bubble"] + many}
             for _ in range(24)]
    pick, gain = pltune.best_four(noise, range(24), ["Absorb", "Growth", "Tackle", "Bubble"], many,
                                  lambda c: "Absorb" in c)
    results.append(("moves that only had lucky trials change nothing", gain == 0.0, (pick, round(gain, 2))))
    s2 = pltune.put(st, team, moves={keys[1]: ["Absorb", "Synthesis"]}, lead=2)
    got, lead = pt.tuned(s2, team)
    results.append(("a tuned six plays its own moves and lead, and no other six does",
                    got["moves"][keys[1]] == ["Absorb", "Synthesis"] and lead == 2
                    and pt.tuned(s2, team[:5]) == (s2, None) and s2["moves"][keys[1]] != ["Absorb", "Synthesis"], ""))
    # The readings' own job, with the fight itself left out.
    met, play = [], plplan.play
    plplan.play = lambda st_, six, _b, _f, lead_, *_a, **_k: met.append((st_["moves"][six[1]], lead_)) or {
        "won": True, "deaths": 0, "clean": True, "faints": [], "seconds": 0}
    try:
        pt._JOB.update(st=s2, boss_keys=bk, flags=fl)
        pt._fight_job((team, 1, {}, "real", False))
    finally:
        plplan.play = play
    results.append(("the readings play it", met == [(["Absorb", "Synthesis"], 2)], met))

    # Leads, with the fights replaced by how often each member's lead wins.
    def lead_from(rates):
        was = pltune.played
        def fake(st_, six, _b, _f, _c, seeds, _p=None):
            t = pt.Tally()
            for i, _s in enumerate(seeds):
                t.add(six, i < rates[pt.tuned(st_, six)[1]] * len(seeds), 3, False, [])
            return t
        pltune.played = fake
        try:
            return pltune.leads(pltune.put(st, team, lead=1), team, bk, fl, {}, log=lambda _m: None)[0]
        finally:
            pltune.played = was
    got = lead_from([.5, .25, 1, .5, 0, 0]), lead_from([.5, .75, .75, .5, 0, 0])
    results.append(("a clearly better lead is taken, and the six keeps its own otherwise", got == (2, 1), got))

    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "planning.json")
        plplanning.put({"TRAINER_LEADER_ROARK": [(2, [("Onix", 0.1)]), (1, [("Onix", 0.3)])]}, path)
        e = plplanning.load(path)["TRAINER_LEADER_ROARK"]
        party = plplanning.party_of("TRAINER_LEADER_ROARK")
        results.append(("the store averages the boxes and marks the team it counted",
                        e["enemies"] == [["Onix", 0.2]] and e["boxes"] == [1, 2]
                        and e["team"] == plplanning.fingerprint(party)
                        and plplanning.fingerprint([dict(party[0], level=1)] + party[1:]) != e["team"], e))
        plplanning.put({"TRAINER_LEADER_BYRON": [(1, [("Onix", 0.5), ("Steelix", 0.02)])],
                        "TRAINER_LEADER_WAKE": [(1, [("Gyarados", 0.1)])]}, path)
        order = plplanning.ranked(path)
        results.append(("the ranking puts the lowest average first, and each boss's hardest enemy first",
                        [r[1] for r in order] == ["TRAINER_LEADER_WAKE", "TRAINER_LEADER_ROARK", "TRAINER_LEADER_BYRON"]
                        and order[2][2][0][0] == "Steelix", [(round(r[0], 2), r[1]) for r in order]))
    known = {t["constant"] for t in plplanning.data.oxide_trainers().values()}
    results.append(("every trainer in the store is one of the game's", set(plplanning.load()) <= known,
                    f"{len(plplanning.load())} trainers"))

    width = max(len(r[0]) for r in results)
    for name, ok, note in results:
        print(f"  {'ok  ' if ok else 'FAIL'}  {name:{width}}  {str(note)[:160]}")
    passed = sum(1 for r in results if r[1])
    print(f"\n{passed}/{len(results)} passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
