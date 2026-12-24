"""The League read as one fight (plleague), on Mars five times over with the
hand six: what is carried from door to door, and what an ending is worth.

    PYTHONPATH=. python3 -m tools.oxide.balance.test_plleague
"""
import sys

from . import fightsim as fs, plengine, plfast, plfastpick as pick, plleague as league, test_plfast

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
    doors = league.door(bases, six.fights[1], worn_out, s)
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
    items = [m.item for m in league.door(bases, holds.fights[1], c, s)[0][1].p.mons]
    check("a Sitrus Berry eaten is one fewer for the fights after", c["eaten"] == 1 and items[:2].count("Sitrus Berry") == 1,
          str(items[:2]))


def the_worth(st, six):
    onward = [[0.0] + [0.5 + 0.08 * league.SIZE[m] for m in range(1, 64)] for _ in range(4)]
    first, last = league.worths(0, onward), league.worths(4, onward)
    check("a loss is worth less than any later one, and than any win",
          first["lost"] + first["hurt"] <= league.worths(1, onward)["lost"] and last["lost"] + last["hurt"] < min(onward[0][1:]))
    s, bases, search = league.table(0, six, league.SHARED, onward)
    b = bases[0]
    b = league.door(bases, six.fights[0], league.arriving(six, 0b000111), s)[0][1]
    for m in b.b.mons:
        m.hp = 0
    was, plfast.ENGINE = plfast.ENGINE, None
    s, bases, search = league.table(0, six, league.SHARED, onward)
    plain = plfast.Search(b, None)
    check("a win is worth what its survivors make of the rest", search.result(b) == onward[0][0b000111])
    check("with nothing behind it, a win is 1 less the faints", plain.result(b) == 1 - 3 * plfast.FAINT)
    plfast.ENGINE = was
    got = {m: (0.9 * 4 if league.SIZE[m] > 4 else 0.4 * 4, 4) for m in league.MASKS}
    got[63] = (0.0, 4)                                              # an unlucky few fights with all six standing
    t = league.smoothed(got, 0.1)
    check("one member more is never worth less", all(t[m] >= t[m & ~(1 << i)] for m in league.MASKS for i in range(6)
                                                     if m >> i & 1 and m != 1 << i), f"{t[1]:.2f} to {t[63]:.2f}")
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


def main():
    quick = plengine.start()
    st, six = five()
    if quick:
        plengine.prepare(st)
    the_doors(st, six)
    onward = the_worth(st, six)
    the_runs(st, six, onward)
    the_six(st, six)
    print(f"{sum(RESULTS)} of {len(RESULTS)} checks passed")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
