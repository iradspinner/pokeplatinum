"""Checks of the whole runs (plwhole.py): that a run meets the game's fights in
order with what it can have by then, spends its stones and TMs once, buries
what falls, and goes on where it stopped. About a minute.

    PYTHONPATH=. python3 -m tools.oxide.balance.test_plwhole
"""
import json
import os
import sys
import tempfile
import types

from . import plgoal3 as goal, plrun, plwhole as w, pool

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(bool(ok))
    print(f"{'ok  ' if ok else 'FAIL'} {name}{f': {detail}' if detail else ''}")


def the_fights():
    fights = w.fights()
    with open(w.ORDER) as fh:
        order = [f for s in json.load(fh)["splits"] for f in s["fights"]]
    told = [f["boss"] for f in order if "boss" in f and f["boss"] != w.FREE]
    check("every boss of the run order is met, in that order, but for the first Barry",
          [f["slug"] for f in fights if f["role"] in ("boss", "optional boss")] == told, f"{len(told)} bosses")
    mandatory = [sorted(w.ids()[c] for c in f["trainers"]) for f in order if "trainers" in f]
    check("and every trainer it names", [sorted(f["row"]["ids"]) for f in fights if f["role"] == "ordinary"] == mandatory,
          f"{len(mandatory)} fights")
    legs = dict(w.legs())
    check("the League is one stretch of five", [fights[n]["slug"] for n in legs[w.LEAGUE]]
          == ["aaron", "bertha", "flint", "lucian", "cynthia"])
    sections = [name for name, ns in w.legs() if name == fights[ns[0]]["section"]]
    check("no gauntlet section is split in two", len(sections) == len(set(sections)), f"{len(sections)} sections")
    levels = [w.level(n, goal.trainers_of(f["row"])[0]) for n, f in enumerate(fights)]
    over = [f["slug"] for f, lvl in zip(fights, levels) if f["role"] == "ordinary" and lvl > pool.caps()[f["split"]]]
    check("nobody fights an ordinary trainer over the split's cap", not over, str(over[:3]))
    early = [f["slug"] for f, lvl in zip(fights, levels)
             if f["role"] == "prize" and lvl < min(w._ace(f) + 2, pool.caps()[f["split"]])]
    check("a prize trainer waits until the level cap is over its ace", not early, str(early[:3]))
    gyms = {s: [f for f in fights if f["role"] == "gym" and f["split"] == s] for s in pool.SPLITS}
    check("a gym's trainers stand right before their Leader", all(
        fights[fights.index(g[-1]) + 1]["slug"] == s.lower() for s, g in gyms.items() if g), {s: len(g) for s, g in gyms.items() if g})
    check("and every one that is said to be in the way is in a gym",
          {f["slug"] for f in fights if f.get("in_the_way")} == {c[len("TRAINER_"):].lower() for c in w.IN_THE_WAY})
    run, easy, hard = types.SimpleNamespace(prizes=True), {"won": 1, "faints": 0}, {"won": 0.5, "faints": 3}
    way, off = {"role": "gym", "in_the_way": True}, {"role": "gym", "in_the_way": False}
    check("nobody walks past one in the way, however hard", not any(w.passes(run, way, hard, g) for g in ("way", "cheap", "all")))
    check("the others are left alone unless asked for", [w.passes(run, off, m, g) for g in ("way", "cheap", "all") for m in (easy, hard)]
          == [True, True, False, True, False, False])


def the_catches():
    wrong, lost = [], []
    for run in range(1, 21):
        mine = w.catches(run)
        for c in mine:
            seen = [w.has(c, n) for n in range(len(w.fights()))]
            if seen != sorted(seen) or not seen[-1]:
                lost.append((run, c.area))
        areas = [c.area for c in mine]
        wrong += [run] * (len(areas) != len(set(areas)))
    check("a catch, once made, stays made, and all are made by the League", not lost, str(lost[:3]))
    check("one catch a place", not wrong)
    kept = plrun.visits(5)
    bare = [w.catches(run, True) for run in range(1, 21)]
    check("a game without Ian's favourites gives none of them, and the game with them is as it was",
          not [c for run in bare for c in run if plrun.line(c.species) in w.favourites()] and plrun.visits(5) == kept
          and any(plrun.line(c.species) in w.favourites() for c in w.catches(5)),
          f"{sum(map(len, bare)) / 20:.0f} catches a run")
    a, b = (w.Run(7, False) for _ in range(2))
    check("a run rolls the same twice", a.catches == b.catches)


def a_trainers_gift():
    """Darach's egg and Thorton's rental, to a run that beat them and to one
    that walked past."""
    held = lambda run, n: {a for a, _c in run.living(n)}
    ran, wrong = w.Run(1, True), []
    for area, n in w.prizes_of().items():
        wrong += [area] * (area in held(ran, n) or area not in held(ran, n + 1))
        ran.past.add(n)
        ran = w.Run.of(json.loads(json.dumps(ran.state())))
        wrong += [area] * (area in held(ran, len(w.fights()) - 1))
    check("a Pokemon a trainer hands over comes after that fight, and never to a run that walked past it",
          not wrong and {a: w.fights()[n]["slug"] for a, n in w.prizes_of().items()}
          == {"Pokémon Mansion": "darach", "Ironworks Hall": "thorton"}, str(wrong))


def the_spins():
    wrong, spun = [], 0
    n = next(n for n, f in enumerate(w.fights()) if f["slug"] == "wake")
    for number in range(1, 21):
        run = w.Run(number, False)
        was = {plrun.line(c.species) for c in run.catches.values() if w.has(c, n)}
        fell = [a for a, _c in run.living(n)][:20]
        for i, a in enumerate(fell):
            run.dead[a], run.fallen, run.tms[a] = "x", run.fallen + 1, ["ITEM_TM01"]
            run.spin(n)
            if len(run.spins) != sum(run.fallen >= p for p in w.PRICES):
                wrong.append((number, i, run.spins))
        new = [plrun.line(sp) for _a, sp, *_ in run.spins]
        wrong += [(number, sp) for _a, sp, *_ in run.spins if plrun.line(sp) in was or w.ghost(sp)]
        wrong += [number] * (len(set(new)) != 3 or len(run.dead) + len(run.spins) != run.fallen)
        wrong += [number] * (sum(map(len, run.tms.values())) != 20)
        again = w.Run.of(json.loads(json.dumps(run.state())))
        wrong += [number] * (again.catches != run.catches or again.state() != run.state())
        spun += len(run.spins)
    check("3, 8 and 15 deaths each buy a spin: a new family, no Ghost, in the place of one that fell", not wrong,
          f"{spun} spins {wrong[:2] or ''}")


def the_scorers_dead():
    """A run set back to what the scorer's boxes hold has the very box plgoal3
    reads at that fight, but for the trades, which it settles itself. Not so at
    a boss met back at an early place, such as Saturn 2: there the scorer
    leaves out what this split has caught."""
    wrong, at = [], {f["slug"]: n for n, f in enumerate(w.fights())}
    for number in range(1, 13):
        for slug in ("mars_1", "gardenia", "cyrus_1", "candice", "cynthia"):
            run, f = w.Run(number, False), w.fights()[at[slug]]["row"]
            traded = {a for a, c in run.catches.items() if c.cost}
            w.as_the_scorer(run, at[slug])
            home = lambda c: c.area.split(", comeback")[0]
            mine = {c.species for a, c in run.living(at[slug]) if a not in traded}
            want = {c.species for c in goal.cut(goal.run_from(number), f) if not c.gives
                    and home(c) not in traded and home(c) not in w.prizes_of()}
            late = {c.species for a, c in run.living(at[slug]) if a in w.prizes_of()}
            if mine - late != want:
                wrong.append((number, slug, sorted((mine - late) ^ want)))
    check("with the scorer's dead a run holds the scorer's box", not wrong, str(wrong[:3]))


def what_is_spent():
    run = w.Run(1, False)
    area, other = list(run.catches)[:2]
    one = next(it for it, n in goal.copies("Wake").items() if it.startswith("ITEM_TM") and n == 1)
    rec = {"path": ["A", "B"], "by_machine": {"Some Move": one}, "evolved_with": [], "scarce": True}
    first = run.allowed(area, rec, "Wake", True)
    w.bury(run, [], {area: (rec["path"], [one])})
    check("a TM the run has once goes to one Pokemon, and stays with it",
          first == {one: 1} and run.allowed(other, rec, "Wake", True) is None and run.allowed(area, rec, "Wake", True) == {})
    check("no TM is spent on an ordinary fight", w.Run(1, False).allowed(area, rec, "Wake", False) is None)
    check("a line that has gone one way cannot go another, or back",
          run.allowed(area, dict(rec, path=["A", "C"]), "Wake", True) is None
          and run.allowed(area, dict(rec, path=["A"]), "Wake", True) is None
          and run.allowed(area, dict(rec, path=["A", "B", "D"]), "Wake", True) == {})


def a_used_up_tm():
    bare = {"path": ["A"], "scarce": False, "by_machine": {}, "picks": [["Tackle", "Growl", "Peck", "Leer"]], "rows": "bare"}
    full = {"path": ["A"], "scarce": True, "by_machine": {"Surf": "TM1", "Toxic": "TM2"}, "picks": [["Surf", "Toxic", "Peck", "Leer"]], "rows": "full"}
    plain = {w.way_and_tms(bare): bare}
    got = w.in_reach(full, plain, 0, lambda it: it == "TM1")
    check("a TM used up gives way to the best move without it, and the others stay",
          got["picks"][0] == ["Surf", "Peck", "Leer", "Tackle"] and got["by_machine"] == {"Surf": "TM1"} and got["rows"] == "bare", str(got))
    check("a version with every TM in reach is played as it is, and one with none is not played",
          w.in_reach(full, plain, 0, lambda it: True) is full and w.in_reach(full, plain, 0, lambda it: False) is None)


def a_better_player():
    keeps = sorted(r.keeps for r in w.rolled(range(1, 17), least=.5))
    check("runs told to lose from half to all of it are spread evenly between",
          keeps[0] >= .5 and keeps[-1] < 1 and max(b - a for a, b in zip(keeps, keeps[1:])) < .06, f"{keeps}")
    check("and lose all of it unless told", {r.keeps for r in w.rolled(range(1, 5))} == {1.0})
    places, died, lost = ["a", "b", "c", "d", "e", "f"], 0, 0
    many = w.rolled(range(1, 401), least=.5)
    for r in many:
        r.keeps = .5
        x = {"fight": "test", "won": False, "tries": 3, "six": [{"area": a} for a in places], "fell": ["b", "d"], "to": ["X", "Y"],
             "spread": {0: 12, 2: 6, "lost": 6}, "mean": {"won": .75, "faints": 2.0, "clean": .5}, "faints": {"B|X": 10},
             "work": [{"fell": .4} for _ in places], "did": [{"fell": 1.0} if a in "bd" else {} for a in places],
             "without": [None, {"faints": 1.0, "won": .2}]}
        w.let_off(r, x, ["d", "b"], True)
        died, lost = died + len(x["fell"]), lost + (not x["won"])
        left = [a for a, d in zip(places, x["did"]) if d]
        if not (set(x["fell"]) == set(left) and x["to"] == [k for a, k in (("d", "X"), ("b", "Y")) if a in left]):
            check("each faint let off is taken out everywhere", False, str(x))
    check("one who keeps half loses half: the faints, and the lost fights", abs(died / 800 - .5) < .06 and abs(lost / 400 - .5) < .08,
          f"{died} of 800, {lost} of 400")
    check("and so do the averages, over as many goes", abs(sum(x["spread"].values()) - 24) < .01 and x["spread"]["lost"] == 3
          and x["mean"]["won"] == .875 and x["mean"]["faints"] == 1 and x["work"][0]["fell"] == .2 and x["without"][1]["faints"] == .5,
          f"{x['spread']} {x['mean']}")


def a_short_play():
    only = ["dummy_238", "barry_2"]
    with tempfile.TemporaryDirectory() as tmp:
        w.OUT = tmp
        w.MEASURE.update(boss=6, ordinary=4)
        w.RACE["boss"] = dict(w.RACE["ordinary"])
        w.WITHOUT = 2
        w.papers([1, 2, 3], os.cpu_count(), only)
        legs = [i for i, (_l, ns) in enumerate(w.legs()) if w.fights()[ns[0]]["slug"] in only]
        w.play("t", [1, 2, 3], "careful", only=only, stop=legs[0] + 1)
        w.play("t", [], "careful", only=only)
        with open(os.path.join(tmp, "t", "lines.jsonl")) as fh:
            lines = [json.loads(x) for x in fh]
        with open(os.path.join(tmp, "t", "state.json")) as fh:
            state = {r["number"]: r for r in json.load(fh)["runs"]}
        check("a play that stopped goes on with the next fight",
              [(x["fight"], x["run"]) for x in lines] == [(f, r) for f in only for r in (1, 2, 3)])
        check("a fight watched is the fight that was played", not sum(x["off"] for x in lines))
        fell = {r: [a for x in lines if x["run"] == r for a in x["fell"]] for r in (1, 2, 3)}
        check("what falls is dead, and nothing else is", all(sorted([*state[r]["dead"], *(s[0] for s in state[r]["spins"])]) == sorted(fell[r]) for r in fell),
              str(fell))
        w.back_to("t", only[1])
        w.play("t", [], "careful", only=only)
        with open(os.path.join(tmp, "t", "lines.jsonl")) as fh:
            twice = [json.loads(x) for x in fh]
        same = [k for k in lines[0] if k != "took"]
        check("a play taken back to a fight plays it the same again",
              [[x[k] for k in same] for x in twice] == [[x[k] for k in same] for x in lines])
        again = [a for x in lines if x["fight"] == only[1] for a in (m["area"] for m in x["six"])
                 if a in [b for y in lines if y["run"] == x["run"] and y["fight"] == only[0] for b in y["fell"]]]
        check("and never fights again", not again)
        # A six with a gap is filled up, and may then bring a member another way.
        ok, n = [], next(i for i, f in enumerate(w.fights()) if f["slug"] == only[1])
        w._JOB["paper"] = {n: w.kept(n)}
        for r in state.values():
            run = w.Run.of(r)
            for k in range(1, len(run.last)):
                run.last = run.last[k:]
                opt = w.options(run, n, [n], False)
                ok.append(set(opt["last"]) <= set(opt["keys"]))
        check("the last six, filled up where it has a gap, is among what a run brings", all(ok), f"{len(ok)} sixes")
        x = next(x for x in lines if x["fight"] == "barry_2")
        done = sum(m.get("damage", 0) for m in x["work"])
        check("the work of a six adds up to the team it beat",
              abs(done - len(goal.trainers_of(next(f for f in w.fights() if f["slug"] == "barry_2")["row"])[0]["party"])) < 1.5,
              f"{done:.2f} enemies' worth of damage a fight")
        w.RACE["planned"] = dict(w.RACE["ordinary"])
        w.play("p", [1], "rehearsed", only=only[1:])
        with open(os.path.join(tmp, "p", "lines.jsonl")) as fh:
            x = json.loads(fh.read())
        check("one who practises a boss is watched playing the same fight too", x["planned"] and x["won"] and not x["off"], str(x["mean"]))
        w.HARD = -1                 # so that a plain trainer counts as a hard one
        w.play("h", [1, 2], "rehearsed", only=only[:1])
        with open(os.path.join(tmp, "h", "lines.jsonl")) as fh:
            hard = [json.loads(x) for x in fh]
        check("an ordinary fight that hurts is gone back to and planned like a boss, once",
              [x["run"] for x in hard] == [1, 2] and all(x["planned"] and x["how"] == "raced" and not x["off"] for x in hard),
              str([(x["planned"], x["how"], x["off"]) for x in hard]))


def a_gauntlet():
    """One six for the whole of it: picked with every fight in mind, and what
    falls is out of the rest."""
    met, real = [], {k: getattr(m, k) for m, k in ((w, "make_again"), (w.pick, "_shared_search"), (w.plfast, "opening"),
                                                  (w.plfast, "best_lead"), (w.plfast, "read_one"))}
    # Three fights: the first costs whoever stands first, the second is won only on even dice, the third is free.
    w.make_again = lambda st, setup, stay: types.SimpleNamespace(team=[setup.team[i] for i in stay])
    w.pick._shared_search = lambda st, now, seed: (st, None, (st, now.team))
    w.plfast.opening = lambda s, team, keys, flags, i: i
    w.plfast.best_lead = lambda search, starts, looks: 0

    def read_one(search, start, seed):
        n, team = search
        met.append((n, tuple(team)))
        return {"won": n != 2 or (seed - 101) % 2 == 0, "left": [(0 if n == 1 and i == 0 else 9,) for i in range(len(team))]}
    w.plfast.read_one = read_one
    try:
        rows, _hints = w.through((types.SimpleNamespace(team=list("abcdef")), [10, 11], {}), [1, 2, 3], lambda n: (n, None, None))
    finally:
        for m, k in ((w, "make_again"), (w.pick, "_shared_search"), (w.plfast, "opening"), (w.plfast, "best_lead"), (w.plfast, "read_one")):
            setattr(m, k, real[k])
    check("a gauntlet is raced through all its fights, without those who fell, and ends where it is lost",
          met == [(1, tuple("abcdef"))] * 2 + [(2, tuple("bcdef"))] * 2 + [(3, tuple("bcdef"))] and
          [r[1:3] for r in rows] == [(True, 1), (False, 1)] and rows[0][0] > rows[1][0], str(rows))
    ns = next([n for n in ns if w.fights()[n]["single"]] for leg, ns in w.legs() if leg == w.fights()[ns[0]]["section"])
    slugs = [w.fights()[n]["slug"] for n in ns]
    with tempfile.TemporaryDirectory() as tmp:
        w.OUT, w.MEASURE["ordinary"] = tmp, 4
        w.GAUNTLET = dict(w.RACE["ordinary"], top=4)
        w.papers([1, 2], os.cpu_count(), slugs)
        w.play("g", [1, 2], "careful", only=slugs)
        with open(os.path.join(tmp, "g", "lines.jsonl")) as fh:
            lines = [json.loads(x) for x in fh if not json.loads(x).get("judged")]
        w._JOB["paper"] = {n: w.kept(n) for n in ns}
        run = w.Run(1, True)
        _k, _st, rows = w.on_paper(run, ns[-1], ns, False)
        alone = [w.on_paper(run, n, [n], False)[2].shape[1] for n in ns]
    check("its six is weighed on paper against every fight of it", rows.shape[1] == sum(alone), f"{alone}, {rows.shape[1]}")
    six = lambda x: {m["area"] for m in x["six"]}
    pairs = [(a, b) for a, b in zip(lines, lines[1:]) if a["run"] == b["run"]]
    check("and the same six goes on, less the fallen", pairs and all(six(b) == six(a) - set(a["fell"]) for a, b in pairs),
          f"{len(pairs)} times")


def the_leagues_two_readings():
    """The short reading of the League and the scorer's own, with the reading
    itself stubbed: how each asks for it, and that nothing stays patched."""
    from . import plleague
    asked, was = [], (w.OUT, plleague.read, plleague.box, w.door, w.goal.box_dir)

    def read(name, number, _procs, out_dir=None, how=None, runs=()):
        asked.append((os.path.relpath(out_dir, w.OUT), how, runs, plleague.box(None, None),
                      [os.path.relpath(w.goal.box_dir(name, slug, number), w.OUT) for slug in ("league", "aaron")]))
    with tempfile.TemporaryDirectory() as tmp:
        w.OUT, plleague.read, w.door = tmp, read, lambda run: run.number
        try:
            os.makedirs(os.path.join(tmp, "g"))
            with open(os.path.join(tmp, "g", "state.json"), "w") as fh:
                json.dump({"leg": 0, "runs": [w.Run(x, True).state() for x in (1, 2)]}, fh)
            w.league("g", [2], 1)
            w.league("g", [2], 1, full=True)
            short, full = asked
            check("the League's short reading and the scorer's own go to folders of their own, on the run's box",
                  (short[0], full[0], short[3], full[3]) == ("g/league/0002", "g/league-full/0002", 2, 2), str([x[0] for x in asked]))
            check("the full one takes the scorer's settings and starts from the short one's six",
                  short[1:3] == (w.LEAGUE_HOW, ()) and full[1:3] == (None, ("g",)) and full[4][0] == "g/league/0002"
                  and "league" not in full[4][1])
        finally:
            w.OUT, plleague.read, w.door = was[0], was[1], was[3]
    check("and the scorer's own functions are back in place after it", (plleague.box, w.goal.box_dir) == (was[2], was[4]))


if __name__ == "__main__":
    the_fights()
    the_catches()
    a_trainers_gift()
    the_spins()
    the_scorers_dead()
    what_is_spent()
    a_used_up_tm()
    a_better_player()
    a_short_play()
    a_gauntlet()
    the_leagues_two_readings()
    print(f"{sum(RESULTS)}/{len(RESULTS)} passed")
    sys.exit(0 if all(RESULTS) else 1)
