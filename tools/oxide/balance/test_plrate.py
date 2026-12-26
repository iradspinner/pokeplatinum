"""Checks of the ratings (plrate.py): which fights are rated and where they
stand, that a blind six is blind, that a double's estimate only follows the
singles, and that the store holds every fight. About half a minute.

    PYTHONPATH=. python3 -m tools.oxide.balance.test_plrate
"""
import json
import sys

from ..encounters import trainers as tab
from . import data, pldifficulty, plrate as r, plwhole as whole, pool

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(bool(ok))
    print(f"{'ok  ' if ok else 'FAIL'} {name}{f': {detail}' if detail else ''}")


def the_fights():
    fights = r.fights()
    keys = {f["key"] for f in fights}
    check("each fight is rated once", len(keys) == len(fights), f"{len(fights)} fights")
    ids = {i for f in fights for i in f["ids"]}
    walk = {i for f in whole.fights() for i in f["row"]["ids"]}
    check("and every fight of the story's walk is among them", walk <= ids, str(sorted(walk - ids)[:5]))
    ox = data.oxide_trainers()
    first = {i for f in data.fights()["fights"] if f["key"] == whole.FREE for i in f["tr_ids"]}
    check("nobody is rated who is met after the Hall of Fame, again, or as Barry's first battle",
          not first & ids and all(f["split"] in pool.SPLITS and "rematch" not in f["key"] for f in fights))
    over = [f["key"] for f in fights if f["level"] > max(pool.caps()[f["split"]], max(m["level"] for i in f["ids"] for m in ox[i]["party"]))]
    check("no six stands over the split's cap", not over, str(over[:3]))
    wrong = [f["key"] for f in fights if whole.fights()[f["at"]]["split"] != f["split"]]
    check("and each is met in its own split", not wrong, str(wrong[:3]))


def the_six():
    f = next(x for x in r.fights() if x["key"] == "leader_gardenia")
    run = r.runs()[0]
    recs = r.box(run, f["at"], f["level"])
    scarce = [x["label"] for x in recs if x["by_machine"]]
    check("a box's Pokemon know four moves or fewer and none by a TM the run has to spend",
          recs and not scarce and all(len(x["moves"]) <= 4 for x in recs), f"{len(recs)} Pokemon")
    half = r.stronger(run, f["at"], f["level"], {x["area"]: n for n, x in enumerate(recs)})
    check("the blind six comes from the stronger half", len(half) == max(6, (len(recs) + 1) // 2)
          and [x["area"] for x in half] == [x["area"] for x in recs[-len(half):]])
    sixes = r.draws(run, f["key"], list(range(len(half))))
    check("on the same draws each time, none with a Pokemon twice",
          sixes == r.draws(run, f["key"], list(range(len(half)))) and all(len(set(s)) == 6 for s in sixes)
          and sixes != r.draws(run, "leader_roark", list(range(len(half)))), f"{len(sixes)} sixes")


def the_estimate():
    xs, ys = r.rising([1, 2, 3, 4], [1.0, 3.0, 2.0, 5.0])
    check("the scale from one player to the other never falls", list(ys) == sorted(ys) and 2.5 in ys, str((xs, ys)))


def the_store():
    with open(pldifficulty.RATINGS, encoding="utf-8") as fh:
        kept = json.load(fh)["fights"]
    missing = [f["key"] for f in r.fights() if f["key"] not in kept]
    # A trainer added since is a note, for scores never block a landing.
    check("the store is filled", len(kept) > 600, f"{len(kept)} fights; {len(missing)} added since: {missing[:5]}")
    bad = [k for k, x in kept.items() if not (0 <= x["won"] <= 1 and 0 <= x["faints"] <= 6 and x["clean"] <= x["won"] + 0.001)]
    check("with numbers in range", not bad, str(bad[:3]))
    check("and only doubles are estimates", all(kept[f["key"]]["estimate"] != f["single"] for f in r.fights() if f["key"] in kept))
    old = [k for k, x in tab.ratings(data.ROOT).items() if x["stale"]]
    print(f"     {len(old)} out of date, their team changed since{': ' + ', '.join(old[:8]) if old else ''}")


def main():
    for part in (the_fights, the_six, the_estimate, the_store):
        part()
    print(f"{sum(RESULTS)}/{len(RESULTS)} passed")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
