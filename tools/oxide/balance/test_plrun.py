"""Checks of the test runs (plrun.py): that a run is stable under a change to
the game, plays by the nuzlocke rules, loses who it should, and that the runs
picked for the scorer stand for the average one. About 25 seconds.

    PYTHONPATH=. python3 -m tools.oxide.balance.test_plrun
"""
import collections
import itertools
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


def with_dice(runs, **settings):
    """[Fate] of these runs with some of plrun's settings changed."""
    kept = {name: getattr(pr, name) for name in settings}
    try:
        for name, value in settings.items():
            setattr(pr, name, value)
        return [pr.fallen.__wrapped__(r) for r in runs]
    finally:
        for name, value in kept.items():
            setattr(pr, name, value)


def the_sixes():
    import numpy as np
    tables = np.random.default_rng(4).normal(size=(60, 10, 5))

    def score(rows):
        second, best = np.sort(np.vstack([np.full((2, 5), -3.0), rows]), 0)[-2:]
        return (best + 0.3 * np.clip(second, 0, 3) - 2 * (best <= 0)).sum()
    got, said = pr.sixes(tables)
    true = [max(score(t[list(six)]) for six in itertools.combinations(range(10), 6)) for t in tables]
    check("the paper search finds the best six, and says its score", all(len(set(six)) == 6 for six in got)
          and all(abs(score(t[six]) - n) < 1e-9 for t, six, n in zip(tables, got, said))
          and np.mean(np.array(true) - said < 1e-9) > 0.9 and max(np.array(true) - said) < 0.5,
          f"the very best in {np.mean(np.array(true) - said < 1e-9):.0%} of 60 boxes")
    check("a small box brings everyone", sorted(pr.sixes(tables[:1, :4])[0][0]) == [0, 1, 2, 3])


def the_fallen():
    runs, must = range(1, 31), goal.must_fight()
    split = {n: x.split for n, x in enumerate(must)}
    fates = [pr.fallen(r) for r in runs]
    counts = [collections.Counter(split[n] for n in f.falls.values()) for f in fates]
    check("each split takes its share, and the League none", all(c == counts[0] for c in counts)
          and [counts[0][i] for i in range(12)] == list(pr.FALLS.values()), f"{sum(pr.FALLS.values())} in all")

    # When: over many runs, what a boss costs beside another trainer.
    now = pool.split_index("Byron")
    todo, got = pr.fights_of(now), collections.Counter(n for r in range(1, 501) for n in pr.moments(r, now))
    bosses = [n for n, _w, x in todo if x.boss]
    each = lambda some: sum(got[n] for n in some) / len(some)
    ratio = each(bosses) / each([n for n, _w, x in todo if not x.boss])
    check("a boss takes ten times what another required trainer does", abs(ratio - pr.BOSS) < 1.5 and set(got) <= {n for n, _w, _x in todo},
          f"{ratio:.1f} times over 500 runs of Byron's split")

    # Who: with all of the deaths picked for the bosses, and with none.
    now = pool.split_index("Wake")
    few, all_ = with_dice(runs, PICKED=0), with_dice(runs, PICKED=1)
    share = {}
    for name, some in (("none", few), ("half", fates), ("all", all_)):
        wanted = [pr.favoured(r, now, [(sp, n) for sp, n in pr.since(r, now) if f.falls.get(sp, 999) >= pr.fights_of(now)[0][0]])
                  for r, f in zip(runs, some)]
        share[name] = [w[sp] for w, f in zip(wanted, some) for sp, n in f.falls.items()
                       if split[n] == now and sp not in {s.species for s in f.spins}]
    mean = {name: sum(x) / len(x) for name, x in share.items()}
    check("half of the deaths take a Pokemon picked for the split's bosses, half anyone alive",
          min(share["all"]) > 0 and mean["none"] < mean["half"] < mean["all"],
          ", ".join(f"{name} picked: in {x:.0%} of the sixes" for name, x in mean.items()))
    check("a split whose boss the survey has not met takes anyone", not pr.favoured(1, pool.split_index("Volkner"), pr.since(1, 9)))
    check("the deaths of one split leave those before it alone", all(
        {sp: n for sp, n in a.falls.items() if split[n] < 6} == {sp: n for sp, n in b.falls.items() if split[n] < 6}
        for a, b in zip(fates, with_dice(runs, FALLS=dict(pr.FALLS, Candice=0)))))

    # Where it shows: the boxes at the scorer's fights.
    wrong, small = [], []
    for r in range(1, 11):
        run = goal.run_from(r)
        for f in goal.fights():
            n, box = goal.moment(f), goal.cut(run, f)
            wrong += [(r, f["slug"], c.species) for c in box if (c.falls is not None and c.falls < n) or (c.came is not None and c.came >= n)]
            wrong += [(r, f["slug"], c.species) for c in run if c not in box and c.came is not None and c.came < n
                      and (c.falls is None or c.falls >= n)]
            small += [(r, f["slug"], len(box))] * (len(box) < pr.PARTY)
            places = [c.area.split(", comeback")[0] for c in box if not c.gives]
            wrong += [(r, f["slug"], "two from one place")] * (len(places) - len(set(places)) > (
                pr.HOME in places and any(c.area.startswith(pr.HOME + ",") for c in box)))
    check("a box has nobody who fell before the fight, everyone a spin had brought, and one from a place", not wrong, str(wrong[:3]))
    check("and never fewer than a party", not small, str(small[:3]))
    by = {f["slug"]: f for f in goal.fights()}
    run = goal.run_of(1)
    names = lambda slug: {c.species for c in goal.cut(goal.roll(by[slug]["split"], 1), by[slug])}
    here = next(n for n, x in enumerate(must) if x.boss == "gardenia")
    last = next((c.species for r in runs for c in goal.run_from(r) if c.falls == here), None)
    r = next(r for r in runs if pr.fallen(r).falls.get(last) == here)
    at = lambda slug: {c.species for c in goal.cut(goal.run_from(r), by[slug])}
    check("one that falls to Gardenia is there to fight her, and gone from the fights after", last in at("gardenia")
          and last not in at("jupiter_1"), last)
    check("the box at the League is those who never fell", names("cynthia") == {c.species for c in run if c.falls is None},
          f"{len(names('cynthia'))} Pokemon")
    goal.DEATHS = False
    try:
        whole = names("cynthia")
    finally:
        goal.DEATHS = True
    check("switched off, everyone caught is there and no spin is", whole == {c.species for c in run if c.came is None},
          f"{len(whole)} Pokemon")


def the_spins():
    wrong, none = [], 0
    for r in range(1, 61):
        fate, caught = pr.fallen(r), {sp: place for sp, _now, place in pr.visits(r)}
        order, first, held = list(fate.falls.items()), pr.visits(r)[0][2], dict(caught)
        none += len(pr.PRICES) - len(fate.spins)
        lines = [pr.line(sp) for sp in [*caught, *(s.species for s in fate.spins)]]
        wrong += [(r, "a family twice")] * (len(lines) != len(set(lines)))
        for price, s in zip(pr.PRICES, fate.spins):
            sp, n = order[price - 1]
            wrong += [(r, s.species, "bought by another death")] * (s.came != n)
            wrong += [(r, s.species, "set by one alive or of another place")] * (fate.falls.get(s.fell, 999) > n or held[s.fell] != s.place)
            odds = pr.reel(pr.HOME if s.place == first else s.place, goal.must_fight()[n].split, set())
            wrong += [(r, s.species, "not on the reel")] * (s.species not in odds or pr.ghost(s.species))
            wrong += [(r, s.species, "fell before it came")] * (fate.falls.get(s.species, 999) <= n)
            held[s.species] = s.place
    check("the third, eighth and fifteenth death each buy a Pokemon of a fallen one's place: a new family, no Ghost",
          not wrong and not none, f"180 spins {wrong[:3] or ''}")


def the_rolls():
    many = [pr.born(r, 1, "Route 202", "SPECIES_SHINX") for r in range(1, 5001)]
    natures = collections.Counter(n for n, _ivs in many)
    ivs = {k: collections.Counter(i[k] for _n, i in many) for k in pr.STATS}
    check("the 25 natures and the 32 IVs of a stat all come equally often",
          len(natures) == 25 and all(140 <= c <= 260 for c in natures.values())
          and all(set(c) == set(range(32)) and all(100 <= x <= 220 for x in c.values()) for c in ivs.values()),
          f"natures {min(natures.values())} to {max(natures.values())} of 5,000")
    here = lambda *key: pr.born(*key)
    one = here(7, 1, "Route 202", "SPECIES_SHINX")
    check("a roll is its place's: the same for whatever is caught there, another at another place, run or set",
          one == here(7, 1, "Route 202", "SPECIES_BIDOOF") and one not in (
              here(7, 1, "Route 203", "SPECIES_SHINX"), here(8, 1, "Route 202", "SPECIES_SHINX"), here(7, 2, "Route 202", "SPECIES_SHINX")))
    # What the game sets itself, and that a run's box really meets it: a place
    # name that changes would send a trade back to the dice unseen.
    options = {(a["name"], sp) for a in pr.world()[0]["areas"] for o in a["options"] for sp in o.shares}
    own = [here(7, 1, *key) for key in (("Pok\u00e9mon Day Care", "SPECIES_FLOETTE"), ("Eterna City", "SPECIES_POPPLIO"),
                                        ("Route 226", "SPECIES_MELOETTA"))]
    check("Floette and the five trades keep the nature and IVs the game gives them",
          len(pr.set_ones()) == 6 and set(pr.set_ones()) <= options
          and [(n, *i.values()) for n, i in own] == [("Hardy",) + (31,) * 6, ("Bold",) + (20,) * 6, ("Mild", 15, 25, 15, 20, 25, 15)],
          str(sorted(set(pr.set_ones()) - options)))
    from . import plteam
    from ..encounters import linetester
    ivs, wrong = dict(zip(pr.STATS, (31, 30, 0, 15, 7, 22))), []
    for sp in ("SPECIES_GARCHOMP", "SPECIES_SHINX"):
        for lvl, nature in ((5, "Adamant"), (37, "Timid"), (78, "Quirky"), (50, "Lax")):
            wrong += [(sp, lvl, nature)] * (pr.stats_of(sp, lvl, nature, ivs) != linetester.stats_at(plteam.species_name(sp), lvl, nature, ivs))
    check("the paper's stats are the game's", not wrong, str(wrong))
    mv = lambda power: collections.namedtuple("Mv", "power")(power)
    check("and its damage follows the game's formula: at a low level a higher Attack adds less than its share, and a move with no set power takes all of it",
          pr.times(mv(40), 10, (20, 20), (22, 20)) == 7 / 6 and pr.times(mv(0), 10, (20, 20), (22, 20)) == 1.1)


def the_picked():
    picked, starters = pr.saved()["picked"], pr.world()[0]["starter_src"]["pool"]
    check("the scorer reads the picked runs, box k with starter k", len(goal.SEEDS) == len(picked) == len(set(picked))
          and [goal.run_of(s)[0].species for s in goal.SEEDS] == [starters[k % 3] for k in range(len(picked))], str(picked))
    rolls = pr.saved()["rolls"]
    check("each picked run has its set of rolls", len(rolls) == len(picked) and all(1 <= k <= pr.SETS for k in rolls)
          and all(goal.born(s, "Route 202", "SPECIES_SHINX") == pr.born(picked[s - 1], rolls[s - 1], "Route 202", "SPECIES_SHINX")
                  for s in goal.SEEDS), str(rolls))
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
    for part in (the_dice, the_rules, a_change_stays_put, the_plan, the_sixes, the_fallen, the_spins, the_rolls, the_picked):
        part()
    print(f"\n{sum(RESULTS)}/{len(RESULTS)} passed")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
