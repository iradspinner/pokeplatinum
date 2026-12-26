"""The Likelihood tab's figures keep the box simulator's rules (likelihood.py).

    PYTHONPATH=. python3 -m tools.oxide.encounters.test_likelihood

Read-only. Works out small worlds by hand and holds likelihood.c to them, plays
the real tables with fewer runs than the tab does, holds the player who always
steers to simulate.py's own runs, and checks the page is wired in. About half a
minute.
"""
import os
import sys
import time

from . import dex
from . import likelihood as L
from . import model
from . import simulate

RUNS, HUNTS, SECONDS = 60000, 400, 12


class Small:
    """A world made by hand: `places` is [(split, [(kind, split, repel, {family:
    share})])], each family one species worth 50 unless `worth` says other, family
    0 the starter."""

    def __init__(self, n, places, worth={}):
        lines = [f"{n} {n} {len(places)} 1", "1 4 7 11"] + [f"{f} {worth.get(f, 50)}" for f in range(n)] + ["0"]
        for split, options in places:
            lines.append(f"{split} {len(options)}")
            for kind, at, repel, shares in options:
                lines.append(f"{kind} {at} {repel} -1 {len(shares)} "
                             + " ".join(f"{f} {w}" for f, w in shares.items()))
        self.text, self.families, self.places = "\n".join(lines) + "\n", list(range(n)), places


def close(got, want, runs=RUNS):
    """Within five standard errors."""
    return abs(got - want) <= 5 * (max(want * (1 - want), 1 / runs) / runs) ** 0.5


def share(counts, family):
    return sum(counts.split[family]) / counts.runs


def check_by_hand(results):
    # Families 1 and 2 share the first grass evenly, and the second has only the
    # starter's family, 1 and 3: with 1 owned the second place is all 3's.
    grass = [{1: .5, 2: .5}, {0: .4, 1: .3, 3: .3}]
    counts, hunted = L.play(Small(4, [(0, [(3, 0, 0, g)]) for g in grass]), RUNS, HUNTS)
    walker = counts[0]
    p, links, _quiet = walker.links(3)
    link = {(links[i], links[i + 1]): links[i + 2:i + 4] for i in range(0, len(links), 4)}
    results.append(("the dupes clause: an owned family drops out and the rest share its odds",
                    close(p[3], .75) and close(p[1], .75) and p[0] == 1, f"{p}"))
    # 3 comes with 1 in the box half the time, and always after it.
    # Without 1 (half the runs) the second place gives 1 or 3 evenly.
    results.append(("a pair's link is the chance among the runs that have the first",
                    abs(link.get((1, 3), [0])[0] - 67) <= 2 and link[1, 3][1] == 0
                    and link[3, 1][1] == 100, f"{link.get((1, 3))}, {link.get((3, 1))}"))

    # Ian's own example: a rare catch, certain behind a repel once the other
    # family there is owned from an earlier place.
    rare = {1: .96, 2: .03, 3: .01}
    small = Small(4, [(1, [(0, 1, 0, {2: 1.0}), (3, 1, 0, {2: 1.0})]),
                      (1, [(0, 1, 0, rare), (0, 1, 1, {2: .75, 3: .25}), (3, 1, 0, rare)])])
    counts, hunted = L.play(small, RUNS, HUNTS)
    results.append(("owning the other family makes the last one behind a repel certain",
                    hunted[3] == 1 and close(share(counts[0], 3), .01 / .97),
                    f"hunted {hunted[3]}, taking what comes {share(counts[0], 3):.4f}"))

    # Two early places that a repel would each make certain: only one can be.
    two = [(0, [(0, 0, 0, {f: .1, 1: .9}), (0, 0, 1, {f: 1.0})]) for f in (2, 3)]
    counts, _ = L.play(Small(4, two), RUNS, HUNTS)
    results.append(("one repel at most in Roark's split",
                    share(counts[2], 2) + share(counts[2], 3) < 1.95,
                    f"{share(counts[2], 2):.2f} and {share(counts[2], 3):.2f}"))

    # Four places, each with a good catch at 10% that a repel makes certain and
    # a poor one of its own otherwise: every repel in hand is worth using.
    for at, name, most in ((0, "one in Roark's split", 1), (1, "three by the end of Gardenia's", 3),
                           (2, "no limit after it", 4)):
        four = [(at, [(0, at, 0, {f: .1, f + 4: .9}), (0, at, 1, {f: 1.0})]) for f in (1, 2, 3, 4)]
        counts, _ = L.play(Small(9, four, {f: 5 for f in (5, 6, 7, 8)}), RUNS, HUNTS)
        got = sum(share(counts[2], f) for f in (1, 2, 3, 4))
        results.append((f"repels: {name}", abs(got - (most + (4 - most) * .1)) < .1, f"{got:.2f} of 4"))


def check_real(results):
    root = model.repo_root()
    world = L.World(root)
    counts, hunted = L.play(world, RUNS, HUNTS)
    n = len(world.families)
    catches = [sum(map(sum, c.split)) / RUNS for c in counts]
    results.append(("one catch for each place, and the starter",
                    all(len(world.places) < x <= len(world.places) + 1 for x in catches), f"{catches}"))
    results.append(("no family is caught twice in a run",
                    all(share(c, f) <= 1 for c in counts for f in range(n)), ""))
    listed = [L.chances(world, f) for f in range(n)]
    results.append(("every family caught anywhere lists its places",
                    all(listed[f] or f in world.starters for f in range(n)), f"{n} families"))
    low = [f for f in range(n) if hunted[f] < max(share(c, f) for c in counts) - .1]
    results.append(("a run aimed at a family gets it at least as often as one that is not", not low,
                    ", ".join(world.families[f] for f in low)))
    sure = L.guarantees(world)
    results.append(("every guarantee names an earlier place for each family it needs",
                    sure and all(len(g["where"]) == len(g["keys"]) and all(g["where"]) for g in sure),
                    f"{len(sure)}"))

    # simulate.py's own player has no taste but values.json's, so the engine is
    # asked for the same one.
    taste, L.TASTE = L.TASTE, 0.0
    try:
        exact = L.play(world, RUNS, 1)[0][2]
    finally:
        L.TASTE = taste
    ctx, tally, runs, start = simulate.context("League", root), [0] * n, 0, time.time()
    number = {line: f for f, line in enumerate(world.families)}
    while time.time() - start < SECONDS:
        out = simulate.run("League", seed=runs, ctx=ctx)
        runs += 1
        for f in {number[dex.line_of(root, m["species"])] for m in out["box"]}:
            tally[f] += 1
    off = [abs(tally[f] / runs - share(exact, f)) / (max(share(exact, f) * (1 - share(exact, f)), 1 / runs) / runs) ** .5
           for f in range(n)]
    results.append(("the player who always steers matches the box simulator", max(off) < 5,
                    f"{runs} runs, worst {max(off):.1f} standard errors"))


def check_page(results):
    ui = os.path.join(L.HERE, "ui")
    with open(os.path.join(ui, "index.html"), encoding="utf-8") as f:
        index = f.read()
    with open(os.path.join(ui, "likelihood.html"), encoding="utf-8") as f:
        page = f.read()
    with open(os.path.join(L.HERE, "server.py"), encoding="utf-8") as f:
        server = f.read()
    results.append(("the tab, its page and its endpoint are wired",
                    'data-view="likelihood"' in index and 'frame.src = "likelihood.html"' in index
                    and "/api/likelihood" in page and "likelihood.KEEPER.view()" in server, ""))
    results.append(("the digest is steady, so an unchanged tree is not worked out twice",
                    L.digest(model.repo_root()) == L.digest(model.repo_root()), ""))


def main():
    results = []
    check_by_hand(results)
    check_real(results)
    check_page(results)
    for name, ok, detail in results:
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}  {detail}")
    bad = sum(1 for _n, ok, _d in results if not ok)
    print(f"\n{len(results) - bad}/{len(results)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
