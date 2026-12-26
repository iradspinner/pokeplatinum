"""Checks of the test runs (plrun.py): that a run is stable under a change to
the game, plays by the nuzlocke rules, loses who it should, and that the runs
picked for the scorer stand for the average one. About 25 seconds.

    PYTHONPATH=. python3 -m tools.oxide.balance.test_plrun
"""
import collections
import random
import sys

from . import plgoal3 as goal, plrun as pr, pool

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(bool(ok))
    print(f"{'ok  ' if ok else 'FAIL'} {name}{f': {detail}' if detail else ''}")


def where(run):
    return {place: sp for sp, _now, place in pr.visits(run)}


def with_areas(change, runs):
    """{run: its catches by place} with the encounter places changed."""
    areas = pr.world()[0]["areas"]
    kept = list(areas)
    pr.visits.cache_clear()
    try:
        change(areas)
        return {r: where(r) for r in runs}
    finally:
        areas[:] = kept
        pr.visits.cache_clear()


def the_dice():
    odds = {"A": 0.6, "B": 0.3, "C": 0.1}
    got = collections.Counter(pr.draw(r, "a place", odds, lambda sp: False) for r in range(20000))
    check("a draw follows the table's odds", all(abs(got[sp] / 20000 - p) < 0.015 for sp, p in odds.items()), str(dict(got)))
    got = collections.Counter(pr.draw(r, "a place", odds, lambda sp: sp == "A") for r in range(20000))
    check("under the dupes clause the rest share the odds as they stood", abs(got["B"] / 20000 - 0.75) < 0.015 and not got["A"])
    check("nothing is drawn where everything is barred", pr.draw(1, "a place", odds, lambda sp: True) is None)


def the_rules():
    ctx = pr.world()[0]
    rank, areas = ctx["rank"], {a["name"]: a for a in ctx["areas"]}
    dupes, late, wrong = [], [], []
    for r in range(1, 41):
        run = pr.visits(r)
        lines = [pr.line(sp) for sp, _now, _place in run]
        dupes += [r] * (len(lines) != len(set(lines)) or len(run) != len({p for _s, _n, p in run}))
        for sp, now, place in run[1:]:
            ways = [o for o in areas[place]["options"] if not o.requires]
            wrong += [(r, sp, place)] * (not any(sp in o.shares and rank[o.split] <= now for o in ways))
            late += [(r, place)] * (now != min(rank[o.split] for o in ways))
    check("a run catches one of a family and one at a place", not dupes, str(dupes[:3]))
    check("each where it lives, by a way open by then", not wrong, str(wrong[:3]))
    # A place whose first tables hold nothing new is tried again later.
    check("nobody waits for Surf or a rod", len(late) < 40, f"{len(late)} of about 3,300 catches made later")
    starters = ctx["starter_src"]["pool"]
    check("each run has its starter in turn", [pr.visits(r)[0][0] for r in range(1, 7)] == starters * 2)
    fossils = collections.Counter(where(r).get("Mining Museum") for r in range(1, 121))
    check("three runs do not make the same choices: every fossil is revived in a fair share of runs",
          len(fossils) == 3 and min(fossils.values()) > 20, str(dict(fossils)))


def a_change_stays_put():
    runs = range(1, 13)
    before = {r: where(r) for r in runs}
    differ = lambda after: [sum(before[r].get(p) != after[r].get(p) for p in {**before[r], **after[r]}) for r in runs]
    check("a run is the same every time", not any(differ(with_areas(lambda areas: None, runs))))

    # The change that showed the fault: one gift moved to a later split.
    areas = pr.world()[0]["areas"]
    gift = next(i for i, a in enumerate(areas) if a["name"] == "Mining Museum")

    def later(areas):
        a = areas.pop(gift)
        areas.append(dict(a, split="Galactic", options=[o._replace(split="Galactic") for o in a["options"]]))
    moved = differ(with_areas(later, runs))
    check("a gift moved to a later split changes little else", sum(moved) / len(moved) < 6 and max(moved) < 15, str(moved))

    rng, moved = random.Random(5), []
    for i in rng.sample(range(len(areas)), 8):
        def swap(areas, i=i):
            a = areas[i]
            owned = sorted({sp for o in a["options"] for sp in o.shares})
            old, new = rng.choice(owned), rng.choice(sorted(pr.saved()["fares"]))
            areas[i] = dict(a, options=[o._replace(shares={new if sp == old else sp: p for sp, p in o.shares.items()})
                                        for o in a["options"]])
        moved += differ(with_areas(swap, runs))
    check("one species swapped at a place changes about that place", sum(moved) / len(moved) < 2,
          f"{sum(moved) / len(moved):.2f} catches on average, {max(moved)} at most")


def the_plan():
    survey = {"bosses": [{"slug": "a", "split": "Roark", "columns": 2}, {"slug": "b", "split": "Volkner", "columns": 1}],
              "fares": {"GOOD": pr.letter(2) + pr.letter(-1) + pr.letter(3), "SAME": pr.letter(2) + pr.letter(-2) + pr.letter(0),
                        "FILLS": pr.letter(-3) + pr.letter(1) + " "}}
    p = pr.Plan(survey)
    check("a margin survives being written as a letter", all(abs(pr.margin(pr.letter(m / 10)) - m / 10) < 1e-9 for m in range(-30, 31))
          and pr.margin(" ") == -3)
    check("the player values the Pokemon that beats what its box cannot",
          p.points("FILLS", ["GOOD"], 0) > p.points("SAME", ["GOOD"], 0) > 0
          and p.points("GOOD", [], 0) > p.points("GOOD", ["SAME"], 0), f"{p.points('FILLS', ['GOOD'], 0):.0f} points against "
          f"{p.points('SAME', ['GOOD'], 0):.0f}")
    check("it looks at this split's bosses and the next two, no further",
          len(p.columns[0]) == 2 and not p.columns[2] == p.columns[0] and p.points("GOOD", [], pool.split_index("Barry")) == 0)
    check("a Pokemon the survey has not met goes by its rating", p.points("NEW", ["GOOD"], 0) == 0)


def the_fallen():
    by = {f["slug"]: f for f in goal.fights()}
    counts = [collections.Counter(pr.fallen(r).values()) for r in range(1, 21)]
    check("each split takes its share, and the League none", all(c == counts[0] for c in counts)
          and [counts[0][i] for i in range(12)] == list(pr.FALLS.values()), f"{sum(pr.FALLS.values())} in all")
    run = goal.run_of(1)
    split = {c.species: c.falls for c in run if not c.gives}
    last = next(c for c in run if c.falls == "Gardenia" and not c.gives)
    names = lambda slug: {c.species for c in goal.cut(goal.roll(by[slug]["split"], 1), by[slug])}
    check("one that falls in a split still fights its boss, and is gone from the next", last.species in names("gardenia")
          and last.species not in names("fantina"), last.species)
    check("the box at the League is those who never fell", names("cynthia") - {c.species for c in run if c.gives}
          == {sp for sp, falls in split.items() if falls is None}, f"{len(names('cynthia'))} Pokemon")
    goal.DEATHS = False
    try:
        whole = names("cynthia")
    finally:
        goal.DEATHS = True
    check("switched off, everyone caught is there", whole == {c.species for c in run}, f"{len(whole)} Pokemon")


def the_picked():
    picked, starters = pr.saved()["picked"], pr.world()[0]["starter_src"]["pool"]
    check("the scorer reads the picked runs, box k with starter k", len(goal.SEEDS) == len(picked) == len(set(picked))
          and [goal.run_of(s)[0].species for s in goal.SEEDS] == [starters[k % 3] for k in range(len(picked))], str(picked))
    bosses = [f["slug"] for f in goal.fights() if f["kind"] != goal.ACE]
    slugs = [b["slug"] for b in pr.saved()["bosses"]]
    check("the survey knows every boss the scorer reads", set(slugs) == set(bosses),
          f"{len(slugs)} bosses; not in both: {sorted(set(slugs) ^ set(bosses))}")
    width = sum(b["columns"] for b in pr.saved()["bosses"])
    check("and has every Pokemon's margin at each", {len(row) for row in pr.saved()["fares"].values()} == {width})
    import numpy as np
    rng = np.random.default_rng(3)
    scores = np.clip(rng.normal(size=(300, 20)), -1.9, 1.9)
    scores[30] = 0
    scores[31, 0] = 9
    got = pr.pick(scores, 3)
    off = lambda runs: float((scores[[r - 1 for r in runs]].mean(0) ** 2).mean())
    check("picking finds runs far nearer the average than chance does, one of each starter, no freak",
          [r % 3 for r in got] == [1, 2, 0] and 32 not in got and off(got) < off([1, 2, 3]) / 3, f"{got}: {off(got):.3f}")


def main():
    for part in (the_dice, the_rules, a_change_stays_put, the_plan, the_fallen, the_picked):
        part()
    print(f"\n{sum(RESULTS)}/{len(RESULTS)} passed")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
