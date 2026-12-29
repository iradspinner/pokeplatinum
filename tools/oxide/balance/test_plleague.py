"""The League read as one fight (plleague), on Mars five times over with the
hand six: what is carried from door to door, and what an ending is worth.

    PYTHONPATH=. python3 -m tools.oxide.balance.test_plleague
"""
import json
import os
import random
import sys
import tempfile

from . import fightsim as fs, plengine, plfast, plfastpick as pick, plgoal3 as goal, plleague as league, test_plfast

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(bool(ok))
    print(f"  {'ok  ' if ok else 'FAIL'}  {name:78} {detail}", flush=True)


def five():
    """The hand six as a Six, with Mars at every door."""
    st, team, boss_keys, flags = test_plfast.fight()
    st = dict(st, copies={"ITEM_TM01": 1}, item_stock={"boosters": {}, "Leftovers": 1, "Sitrus Berry": 2, "Macho Brace": 0})
    league._JOB.update(fights=[(st, boss_keys, flags)] * 5, refills={"ITEM_ELIXIR": 1, "ITEM_MAX_ETHER": 1})
    setup = pick.Setup(team, tuple(tuple(st["moves"][k]) for k in team), (None,) * 6, 0)
    return st, league.Six(team, (setup,) * 5, (None,) * 6, 0)


def left(st, six, **odd):
    """How a fight ended for each member: whole and unhurt but for `odd`."""
    out = []
    for i, k in enumerate(six.team):
        hp, status, item, pp = odd.get(f"m{i}", (10, None, None, {}))
        out.append((hp, status, item, dict({m: fs.move(m).pp for m in six.fights[0].moves[i]}, **pp)))
    return out


def the_doors(st, six):
    first = six.fights[0].moves[0]
    worn = {m: 1 for m in first}
    six = six._replace(status=("psn", "brn", None, None, None, None))
    end = left(st, six, m0=(3, "psn", None, worn), m1=(9, None, None, {}), m2=(0, None, None, {}), m3=(5, "par", None, {}))
    c = league.between(league.fresh(six), end, six.fights[0], 4)
    check("a fainted member stays fainted, the others stand", c["up"] == [True, True, False, True, True, True])
    check("a poison carried in on purpose is kept, one that was cured is gone, a new one is healed",
          c["status"] == ["psn"] + [None] * 5, str(c["status"]))
    check("one Elixir fills all four worn moves and leaves the stock", c["used"] == 1 and c["refills"]["ITEM_ELIXIR"] == 0
          and all(c["pp"][0][m] >= min(fs.move(m).pp, 11) for m in first), str(c["refills"]))
    dry = dict(league.fresh(six), refills={})
    worn_out = league.between(dry, end, six.fights[0], 4)
    check("with none left, worn moves stay worn", all(worn_out["pp"][0][m] == 1 for m in first) and worn_out["used"] == 0)
    s, bases = league.seated(1, six)
    doors = league.door(bases, worn_out)
    b = doors[0][1]
    check("the fallen cannot lead", [lead for lead, _b in doors] == [0, 1, 3, 4, 5])
    check("the living walk in whole, the fallen down", [m.hp for m in b.p.mons] == [m.maxhp if i != 2 else 0 for i, m in enumerate(b.p.mons)])
    check("statuses and worn PP walk in with them", b.p.mons[0].status == "psn" and b.p.mons[3].status is None
          and all(b.p.mons[0].pp[m] == 1 for m in first))
    check("the opening itself is left as it was", all(m.hp == m.maxhp and m.status is None for m in bases[0].p.mons))
    holds = six._replace(fights=tuple(f._replace(held=("Sitrus Berry", "Sitrus Berry") + (None,) * 4) for f in six.fights))
    s, bases = league.seated(0, holds)
    ate = left(st, holds, m1=(9, None, "Sitrus Berry", {}))
    c = league.between(league.fresh(holds), ate, holds.fights[0], 4)
    items = [m.item for m in league.door(bases, c)[0][1].p.mons]
    check("a Berry eaten in one fight is back for the next, as the game gives it back", items[:2] == ["Sitrus Berry"] * 2, str(items[:2]))


def the_worth(st, six):
    onward = [[0.0] + [0.05 * league.SIZE[m] for m in range(1, 64)] for _ in range(4)]
    w = league.worths(0, onward)
    check("a loss is worth less than any win, however few are left", w["lost"] + w["hurt"] < min(w["onward"][1:]))
    check("small odds are stretched until all six standing are worth 1", w["onward"][63] == 1
          and abs((w["onward"][7] - league.LOSS) / (1 - league.LOSS) - 0.5) < 1e-9)
    steep = [[0.0] + [0.1 ** (6 - league.SIZE[m]) for m in range(1, 64)] for _ in range(4)]
    bent = league.worths(0, steep)["onward"]
    check("where a member lost costs nine tenths, the player is told KEEP, and the order stays",
          abs((bent[31] - league.LOSS) / (1 - league.LOSS) - league.KEEP) < 1e-9 and bent[63] > bent[31] > bent[15] > bent[7])
    s, bases = league.seated(0, six)
    b = league.door(bases, league.arriving(six, 0b000111))[0][1]
    for m in b.b.mons:
        m.hp = 0
    was, plfast.ENGINE = plfast.ENGINE, None                        # only the Python search can be asked these
    plain, search = plfast.Search(b, None), plfast.Search(b, None)
    for name, v in w.items():
        setattr(search, name, v)
    check("a win is worth what its survivors make of the rest", search.result(b) == w["onward"][0b000111])
    check("with nothing behind it, a win is 1 less the faints", plain.result(b) == 1 - 3 * plfast.FAINT)
    _s, _b, shared = league.table(0, six, league.SHARED, onward)
    check("the unpractised player meets each fight as a single one, as its network was taught",
          shared.onward is None and shared.hurt == plfast.PROGRESS)
    plfast.ENGINE = was
    end = {"won": True, "left": left(st, six, m1=(0, None, None, {}), m4=(0, None, None, {}))}
    check("the odds carried back are the survivors' own, a loss's are none, and beating Cynthia is all of it",
          league.chance(0, end, onward) == onward[0][0b101101] and league.chance(0, dict(end, won=False), onward) == 0
          and league.chance(league.LAST, end, onward) == 1)
    got = {m: (0.9 * 4 if league.SIZE[m] > 4 else 0.4 * 4, 4) for m in league.MASKS}
    got[63] = (0.0, 4)                                              # an unlucky few fights with all six standing
    t = league.smoothed(got)
    check("one member more is never worth less", all(t[m] >= t[m & ~(1 << i)] - 1e-6 for m in league.MASKS for i in range(6)
                                                     if m >> i & 1 and m != 1 << i), f"{t[1]:.2f} to {t[63]:.2f}")
    rng = random.Random(1)
    down = [[6 - league.SIZE[league.standing(i, rng)] for _ in range(200)] for i in range(5)]
    check("practice meets Aaron with all six, and later doors with fewer", max(down[0]) == 0
          and all(sum(a) < sum(b) for a, b in zip(down, down[1:])) and max(map(max, down)) == 3,
          " ".join(f"{sum(d) / 200:.1f}" for d in down))
    return onward


def the_runs(st, six, onward):
    rows = league.runs(six, range(6), onward)
    n = league.numbers(rows)
    ups = [[f["up"] for f in r["fights"]] for r in rows]
    check("nobody comes back between fights", all(b & ~a == 0 for u in ups for a, b in zip(u, u[1:])))
    check("a run ends where it is lost, or after the fifth", all(all(f["won"] for f in r["fights"][:-1]) and (
        r["won"] == (len(r["fights"]) == 5 and r["fights"][-1]["won"])) for r in rows))
    check("faints add up over the run", all(r["deaths"] == sum(len(f["faints"]) for f in r["fights"]) for r in rows),
          f"{n['won']:.0%} of runs won, {n['faints']:.2f} faints a run")
    check("the same dice give the same runs", [r["worth"] for r in league.runs(six, range(6), onward)] == [r["worth"] for r in rows])
    if plfast.ENGINE:
        plengine.stop()
        slow = league.runs(six, range(2), onward)
        plengine.start()
        quick = league.runs(six, range(2), onward)
        key = lambda q: [(q["won"], q["deaths"], [(f["up"], f["lead"], f["turns"]) for f in q["fights"]])]
        check("the runs in C are the Python's", list(map(key, slow)) == list(map(key, quick)))


def the_six(st, six):
    k = six.team[0]
    st = dict(st, pokemon=dict(st["pokemon"], **{k: dict(st["pokemon"][k], by_machine={six.fights[0].moves[0][0]: "ITEM_TM01"},
                                                         evolved_with=[])}))
    st["pokemon"].update({q: dict(st["pokemon"][q], by_machine={}, evolved_with=[]) for q in six.team[1:]})
    was, league._JOB["fights"] = league._JOB["fights"], [(st, *league._JOB["fights"][0][1:])] * 5
    check("a TM used in all five fights is one TM", not league.too_many(six))
    st["pokemon"][six.team[1]]["by_machine"] = {six.fights[0].moves[1][0]: "ITEM_TM01"}
    check("two members cannot share it", league.too_many(six))
    late = league._with(six, 0, ("Tackle",) * 4, 3)
    check("a move written over at the fourth door is there before it", [f.moves[0] == six.fights[0].moves[0] for f in late.fights]
          == [True] * 3 + [False] * 2)
    league._JOB["fights"] = was
    info = {"a": {"types": ["Steel"]}, "b": {"types": ["Fighting"]}}
    mons = {"a": {"ability": "Guts"}, "b": {"ability": "Guts"}}
    fake = {"info": info, "pokemon": mons}
    check("a Guts Pokemon walks in burned, a Steel type cannot be poisoned",
          league.first_status(fake, "b") == "brn" and not league.can_have(fake, "a", "psn"))


def the_answers():
    """The six each trainer's own reading picked, found again in the League's box."""
    recs = [{"area": "Route 201", "caught": "SPECIES_STARLY", "moves": ["Fly", "Roost", "Brave Bird", "U-turn"]},
            {"area": "Route 201", "caught": "SPECIES_STARLY", "hold": {"SPECIES_STARAVIA": 40}, "moves": ["Fly", "Roost", "Brave Bird"]},
            {"area": "Route 202", "caught": "SPECIES_SHINX", "moves": ["Crunch"]}]
    use = lambda r: {"area": r["area"], "caught": r["caught"], "hold": r.get("hold") or {}, "take": {}}
    was = goal.box_dir
    with tempfile.TemporaryDirectory() as d:
        goal.box_dir = lambda run, slug, seed: os.path.join(d, slug)
        os.makedirs(os.path.join(d, "flint"))
        with open(os.path.join(d, "flint", "result.json"), "w") as fh:
            json.dump({"chosen": [use(recs[1]), use(recs[2])], "setup": {"moves": [["Fly", "Roost"], ["Bite"]]}}, fh)
        got = league.proven("run", 1, {"keys": ["p0", "p1", "p2"], "recs": recs})
        goal.box_dir = was
    check("a trainer's own six is found by its catches, and only with moves it still knows",
          got == [{}, {}, {"p1": ("Fly", "Roost")}, {}, {}], str(got))


def the_earlier(st, six):
    """An earlier run's six, found again in the box as it played."""
    use = lambda j: {"area": f"Route {j}", "caught": f"SPECIES_{j}", "hold": {}, "take": {}}
    recs = [dict(use(j), moves=sorted({m for f in six.fights for m in f.moves[j]})) for j in range(6)]
    names = [f"m{j}" for j in range(6)]
    back = list(reversed(range(6)))                              # the run may have had the box in another order
    old = {"chosen": [use(j) for j in back], "statuses": ["psn" if j == 2 else None for j in back],
           "moves": {names[j]: [list(f.moves[j]) for f in six.fights] for j in back},
           "items": {names[j]: [f.held[j] for f in six.fights] for j in back}}
    was = goal.box_dir
    with tempfile.TemporaryDirectory() as d:
        goal.box_dir = lambda run, slug, seed: os.path.join(d, run)
        os.makedirs(os.path.join(d, "had"))
        with open(os.path.join(d, "had", "result.json"), "w") as fh:
            json.dump(old, fh)
        x = {"keys": list(six.team), "recs": recs}
        got = league.earlier(["none", "had", "had"], 1, x)
        gone = league.earlier(["had"], 1, dict(x, recs=[dict(recs[0], moves=recs[0]["moves"][1:])] + recs[1:]))
        goal.box_dir = was
    check("an earlier run's six comes back as it played, once", len(got) == 1 and got[0].team == six.team
          and [f.moves for f in got[0].fights] == [f.moves for f in six.fights]
          and [f.held for f in got[0].fights] == [f.held for f in six.fights] and got[0].status[2] == "psn", str(got)[:200])
    check("and not if a member no longer learns a move it used", gone == [])


def climbed(st, sixes, keys, moves, trial, tune, how, log=lambda text: None):
    """The search for the six, with made-up results in place of play."""
    import collections
    import types
    import numpy as np
    slots = types.SimpleNamespace(keys=keys, slots=keys, slot_of={k: k for k in keys}, cost={}, st={"moves": {}, "pokemon": st["pokemon"]},
                                  upper=lambda: np.zeros((len(keys), sum(len(bk) for _s, bk, _f in league._JOB["fights"]))),
                                  team=lambda picked: tuple(picked))
    had = {name: getattr(league, name) for name in ("_trial_job", "tune")}
    spends, league.plteam.spends = league.plteam.spends, lambda st, k: collections.Counter()
    league._trial_job, league.tune = trial, tune
    pool = types.SimpleNamespace(map=lambda f, jobs, chunksize=1: [f(j) for j in jobs])
    try:
        return league.climb(pool, sixes, slots, moves, [{}] * 5, 1, log, how)
    finally:
        league.plteam.spends = spends
        for name, f in had.items():
            setattr(league, name, f)


def the_climb(st, six):
    import collections
    import numpy as np
    keys, moves = list(six.team), {k: tuple(st["moves"][k][:4]) for k in six.team}
    played, taught = [], ("Tackle", "Growl", "Leer", "Ember")

    def trial(job):
        i, tried, seed = job
        played.append((i, seed, tried.fights[-1].moves[0]))
        if seed % 100 == 0 and i in (0, 4):                    # the first practice is lucky with Aaron, and fails
            return (0.8 if i == 0 else 0.0), collections.Counter()               # outright against Cynthia
        return (0.9 if tried.fights[-1].moves[0] == taught else 0.5), collections.Counter()

    def tune(_pool, was, _seed, _log, rounds=0):
        return league._with(was, 0, taught, 0), []

    said = []
    best = climbed(st, [six], keys, moves, trial, tune, dict(generations=3, breed=0, new=1, keep=1, tries=3, tune=(2,)), said.append)[0]
    check("a practice that failed outright does not count against a six that did well on two others",
          "0.80 0.50 0.50 0.50 0.00" in said[0] and "0.65 0.50 0.50 0.50 0.50" in said[2], str(said))
    good = {tuple(t): [0.2 + 0.6 * ("a" in t)] * 5 for t in (("a", "b"), ("a", "c"), ("b", "c"), ("c", "d"), ("a", "d"))}
    opinion = league.member_worths(good, np.random.default_rng(1))
    guess, draws = opinion(open_minded=False), [opinion() for _ in range(200)]
    check("a member that did well in other sixes is expected to again", guess(("a", "e")) > guess(("b", "e")),
          f"{guess(('a', 'e')):.2f} {guess(('b', 'e')):.2f}")
    check("but one never seen is given a chance now and then", 0 < sum(d(("b", "e")) > d(("a", "b")) for d in draws) < 100)
    check("no practice is the same one twice", len({p[:2] for p in played}) == len(played))
    check("what the leader's members learn is kept", best.fights[-1].moves[0] == taught and moves[six.team[0]] == taught, str(said))


def the_climb_with_a_capsule(st, six):
    """The tuning can turn a member's ability round, and the six then goes by
    another name. The League on box 2 with the old teams stopped on it after
    44 minutes, at a Kingler (2026-12-27)."""
    import collections
    k, taught = six.team[0], ("Tackle", "Growl", "Leer", "Ember")
    as_twin = lambda s: s._replace(team=("twin", *s.team[1:]), fights=tuple(f._replace(team=("twin", *f.team[1:])) for f in s.fights))
    st["pokemon"]["twin"] = dict(st["pokemon"][k])
    known = {q: tuple(st["moves"][q][:4]) for q in six.team}
    known["twin"] = known[k]

    def run(sixes, tuned_wins):
        moves = dict(known)

        def trial(job):
            _i, tried, _seed = job
            tuned = tried.fights[-1].moves[0] == taught
            return (tuned_wins if tuned else 0.4 if "twin" in tried.team else 0.5), collections.Counter()

        tune = lambda _pool, was, _seed, _log, rounds=0: (league._with(as_twin(was), 0, taught, 0), [])
        how = dict(generations=2, breed=0, new=1, keep=1, tries=3, tune=(1,))
        return climbed(st, sixes, [*six.team, "twin"], moves, trial, tune, how), moves

    tuned, twin = league._with(as_twin(six), 0, taught, 0), as_twin(six)
    got, moves = run([six], 0.9)
    check("a leader tuned to its other ability takes the old one's place", got == [tuned])
    check("and what it learned is kept for that ability alone", moves == dict(known, twin=taught))
    got, moves = run([six], 0.3)
    check("one that does worse so leaves the leader as it was", got == [six] and moves == known)
    got, _moves = run([six, twin], 0.9)
    check("a six that had practised with that ability before makes way for the tuned one", got == [tuned])
    got, _moves = run([six, twin], 0.45)
    check("or stays as it was, beside the leader, where the tuned one does worse", got == [six, twin])
    del st["pokemon"]["twin"]


def the_changes(st, six):
    """The changes of moves come out in one order, however a set happens to
    keep its members in this run: two small readings alike in all but that
    chose different moves for Corviknight."""
    import types
    k, known = six.team[0], six.fights[0].moves[0]
    new = ("Ember", "Leer", "Growl", "Tackle", "Pound", "Absorb")
    gains = [{q: {} for q in six.team} for _ in range(5)]
    for g in gains:
        g[k] = {frozenset(known[:3] + (m,)): 0.5 - 0.01 * n for n, m in enumerate(new[:4])}
    pool = types.SimpleNamespace(map=lambda f, jobs, chunksize=1: gains)
    was = league.too_many
    league.too_many = lambda six: False
    got = [s.fights[0].moves[0] for s in league.move_changes(pool, six, 1)]
    league.too_many = was
    check("a member's new set keeps the moves it knew in their places", got == [(*known[:3], m) for m in new[:4]], str(got))


def the_abilities(st, six):
    """An Ability Capsule turns a member's ability round for all five fights
    (Ian's yes, 2026-12-25)."""
    k, copies = six.team[0], st["copies"]
    use = {"area": "Route 1", "caught": "SPECIES_1", "hold": {}, "take": {}}
    old, new = dict(use, swapped=False), dict(use, swapped=True)
    check("a run from before the Capsules used no swapped member", league.is_use(use, use) and not league.is_use(new, use)
          and league.is_use(new, new) and not league.is_use(old, new))
    was, info = dict(st["pokemon"]), dict(st["info"])
    st["info"]["twin"] = info[k]
    st["pokemon"][k] = dict(was[k], catch="Route 1", caught="SPECIES_1", swapped=False)
    st["pokemon"]["twin"] = dict(was[k], catch="Route 1", caught="SPECIES_1", swapped=True, ability="Guts", spends=["ITEM_ABILITY_CAPSULE"])
    st["copies"] = dict(copies, ITEM_ABILITY_CAPSULE=1)
    got = league.ability_changes(six)
    team = ("twin", *six.team[1:])
    check("the tuning tries the other ability in every fight, and walks in burned where that helps",
          len(got) == 1 and got[0].team == team and all(f.team == team for f in got[0].fights)
          and [f.moves for f in got[0].fights] == [f.moves for f in six.fights]
          and got[0].status == ((None if "Fire" in st["info"][k]["types"] else "brn"), *[None] * 5), str(got)[:120])
    check("and turns it back, healthy", league.ability_changes(got[0]) == [six])
    st["copies"] = dict(copies, ITEM_ABILITY_CAPSULE=0)
    check("not without a Capsule", league.ability_changes(six) == [] and league.too_many(got[0]))
    slot_of = {**{q: q for q in six.team}, "twin": k}
    check("a six bred from another keeps the ability each member plays with there",
          league.with_abilities_of(st, six.team, team, slot_of) == team and league.with_abilities_of(st, team, six.team, slot_of) == six.team
          and league.with_abilities_of(st, team, six.team[1:], slot_of) == team)
    st["pokemon"].clear()
    st["pokemon"].update(was)
    del st["info"]["twin"]
    st["copies"] = copies


def the_items(st, six):
    """Every held item in every fight (Ian, card, 2026-12-29): items change
    from fight to fight, and one that only damage rows can count has its
    holder stand under a key of its own there."""
    k, asked = six.team[0], [(q, None) for q in six.team] + [(six.team[0], "Eviolite")]
    more = dict(st, pokemon=dict(st["pokemon"], p6=dict(st["pokemon"][k], holds="Eviolite")), moves=dict(st["moves"], p6=st["moves"][k]),
                info=dict(st["info"], p6=st["info"][k]), rows=dict(st["rows"]))
    more["rows"].update({(w, "p6" if a == k else a, "p6" if d == k else d): r for (w, a, d), r in st["rows"].items() if k in (a, d)})
    was, old = league._JOB["fights"], league.states
    bk, flags = was[0][1:]
    league.states = lambda recs, five, stock: [(dict(more), bk, flags) for _ in range(5)]
    x = league.furnished({"keys": list(six.team), "recs": [{"level": 1, "n": n} for n in range(6)], "five": None, "stock": {}}, asked)
    league.states = old
    second = six._replace(fights=tuple(f._replace(held=("Eviolite", *f.held[1:])) if i == 1 else f for i, f in enumerate(six.fights)))
    got = league.moved_in(x, asked, second)
    league._JOB["fights"] = x["fights"]
    _s, bases = league.seated(1, got)
    check("an Eviolite worn against one trainer has its rows there and nowhere else",
          got.team == six.team and [f.team[0] for f in got.fights] == [k, "p6", k, k, k] and [r["holds"] for r in x["recs"]] == [None] * 6 + ["Eviolite"]
          and bases[0].p.mons[0].key == "p6" and bases[0].p.mons[0].item == "Eviolite", str([f.team[0] for f in got.fights]))
    walks, pick.walks = pick.walks, lambda pool, job, dice, i, six, hands: [[[0.1 * (it == "Leftovers") for _k, it in mine] for mine in hands]] * 2
    gain, new = league.new_items(None, got, 1, 0)
    pick.walks = walks
    check("and hands it in for the Leftovers in that fight alone", round(gain, 3) == 0.1 and new.fights[1].held[0] == "Leftovers"
          and new.fights[1].team == six.team and [new.fights[i] for i in (0, 2, 3, 4)] == [got.fights[i] for i in (0, 2, 3, 4)], str(new.fights[1]))
    six_ = got._replace(fights=tuple(f._replace(held=(None,) * 6) for f in six.fights))
    walk = league._walk_job((0, six_, [[(q, None), (q, "Leftovers")] for q in six.team], range(2)))
    check("a walk weighs items at that trainer's door", len(walk) == 2 and sum(m[1] for r in walk for m in r) > 0, str(walk[0]))
    league._JOB["fights"] = was


def the_practice(st, six):
    """Eight practices of 48 fights a round won Cynthia's fight 32 to 68
    percent of the time with members down; of 144, all won 62 to 68, and a six
    read at 32 percent of runs won 50."""
    asked, real = [], league.plfastlearn.practise

    def practise(*_a, **how):
        asked.append(how)
        raise StopIteration

    league.plfastlearn.practise = practise
    try:
        league._practised(4, six, None, 1, lambda rng: 63)
    except StopIteration:
        pass
    league.plfastlearn.practise = real
    check("a door is practised three times as long as a boss met alone",
          asked[0].get("fights") == 3 * league.plfastlearn.FIGHTS, str(asked[0].get("fights")))


def main():
    quick = plengine.start()
    st, six = five()
    if quick:
        plengine.prepare(st)
    the_doors(st, six)
    onward = the_worth(st, six)
    the_runs(st, six, onward)
    the_six(st, six)
    the_answers()
    the_earlier(st, six)
    the_changes(st, six)
    the_abilities(st, six)
    the_items(st, six)
    the_practice(st, six)
    the_climb(st, six)
    the_climb_with_a_capsule(st, six)
    print(f"{sum(RESULTS)} of {len(RESULTS)} checks passed")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
