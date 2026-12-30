"""The double battles' search (pldoubles): its options and its worth of an ending
on real fights, and that the C engine plays them as the Python does.

    PYTHONPATH=. python3 -m tools.oxide.balance.test_pldoubles [FIGHT] [RUN]

The fights are Mars and Jupiter beside Barry at Spear Pillar, where the player
has one slot, and Volkner, where it has two, on a made-up box. The sixes are
random: this checks the tool, and says nothing about the fights.
"""
import random
import shutil
import sys

from . import plthreads  # noqa: F401  (one numpy thread per process, before numpy loads)
import numpy as np

from . import fightsim as fs, pldoubles as pd, plengine, plfastlearn, plfastpick, plplan
from .test_plengine import RESULTS, both, check


def a_six(st, keys, seed):
    """(this six's state, the six) with moves at random from what each knows."""
    r = random.Random(seed)
    six = r.sample(keys, 6)
    moves = {k: r.sample(list(st["moves"][k]), min(4, len(st["moves"][k]))) for k in six}
    setup = plfastpick.with_items(st, six, moves)
    return plfastpick.state(st, setup), list(setup.team)


def choices(st, six):
    """The options are ones the battle takes, and an ending counts the
    player's own Pokemon alone."""
    lead = pd.leads(st, six)[0]
    b = pd.opening(st, six, lead)
    acts = pd.options(b)
    out = len(pd.mine(b))
    check("one action for each of the player's own Pokemon out", all(len(a) == out for a in acts), str(out))
    check("no Pokemon is sent into two slots", all(len({x[1] for x in a if x[0] == "switch"}) ==
                                                   sum(x[0] == "switch" for x in a) for a in acts))
    check("no partner's Pokemon is offered as a switch",
          all(b.p.mons[x[1]].owner == "player" for a in acts for x in a if x[0] == "switch"))
    search = pd.new_search(st, six, b, seed=1)
    c = plplan.clone(b)
    for m in c.b.mons:
        m.hp = 0
    full = search.result(c)
    for m in c.p.mons:
        if m.owner != "player":
            m.hp = 0
    check("a partner's faints cost nothing", search.result(c) == full == 1.0, str((full, search.result(c))))
    c = plplan.clone(b)
    for m in c.p.mons:
        if m.owner == "player":
            m.hp = 0
    check("the fight is lost with the player's own down, whoever else stands", fs.doubles_over(c) and search.result(c) < 0.1)


def same(st, six):
    """Whole fights, practice and its network, in Python and in C."""
    lead = pd.leads(st, six)[0]
    start = pd.opening(st, six, lead)

    def reading(s):
        return [pd.read_one(s, start, i, 24, luck) for i in range(3) for luck in ("real", "unlucky")], s.hints

    def practice(s):
        rng, out = random.Random(5), []
        for foes in (1, 3):
            pd.endgame(s, start, rng, foes)
            s.pack()
        won, rows, worth = pd.lesson(s, pd.scatter(start, random.Random(3), 3), 1)      # a short one, for the Python
        s.pack()
        out += [won, np.stack(rows).tolist(), worth, *[a.tolist() for a in plfastlearn.used(s, np.random.default_rng(1))]]
        return [*out, rng.random(), s.size()]
    for name, how, work in (("whole fights, at real odds and unlucky", {}, reading),
                            ("practice", dict(keep=True, extra=4), practice)):
        ours, theirs = both(plengine, lambda: pd.new_search(st, six, start, seed=1, **how), work)
        check(name + ": the same in C", ours == theirs)


def main(fight="mars_jupiter", run=1):
    st, keys = pd.prepared(fight, run)
    s, six = a_six(st, keys, 5)
    choices(s, six)
    if not shutil.which("gcc"):
        print("  no gcc here, so there is no C to check")
    else:
        try:
            check("the engine starts", plengine.start())
            plengine.prepare(s)
            same(s, six)
        finally:
            plengine.stop()
    print(f"\n{sum(RESULTS)}/{len(RESULTS)} passed")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.setrecursionlimit(20000)
    sys.exit(main(*sys.argv[1:2], *map(int, sys.argv[2:3])))
