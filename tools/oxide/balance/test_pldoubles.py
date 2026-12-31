"""The double battles' search (pldoubles): its options and its worth of an ending
on real fights, that a race can lead with a pair, and that the C engine plays them as the Python does.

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

from . import fightsim as fs, pldoubles as pd, plengine, plfastlearn, plfastpick, plplan, plteam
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


def moves(st, six):
    """What the tuning tries for a member out: a move at each Pokemon it can
    be aimed at, whoever stands beside it doing what it did."""
    lead = pd.leads(st, six)[0]
    b = pd.opening(st, six, lead)
    base, who, at = pd.options(b)[0], lead[0], pd._place(b, lead[0])
    tried = lambda c, name: pd._beside(c, who, name, base)[1]
    check("a move aimed at one Pokemon is tried at both foes",
          sorted(a[at][2] for a in tried(b, "Hidden Power")) == sorted(fs.spot_of(b, f) for f in b.b.on_field()),
          str(tried(b, "Hidden Power")))
    check("Protect and Helping Hand are tried once, with no target",
          [[a[at][2] for a in tried(b, m)] for m in ("Protect", "Helping Hand")] == [[None], [None]])
    check("the one beside it keeps its choice", all(a[1 - at] == base[1 - at] for a in tried(b, "Protect") if len(a) > 1))
    c = plplan.clone(b)
    for m in c.p.on_field():
        if m is not c.p.mons[who]:
            m.hp = 0
    base = pd.options(c)[0]
    check("Helping Hand is not tried with nobody beside it", tried(c, "Helping Hand") == [], str(tried(c, "Helping Hand")))
    want = {k: it for k, it in zip(six, ("Lum Berry", "Leftovers", None, "Bright Powder", "Rocky Helmet", None))}
    got = pd.opening(dict(st, held=want), six, lead).p.mons
    check("the six holds the items it was given", {m.key: m.item for m in got if m.owner == "player"} == want,
          str([m.item for m in got if m.owner == "player"]))
    check("the battle is left as it was", [m.name for m in b.p.mons[who].moves] == list(st["moves"][six[who]]))
    want = len(six) if st.get("partners") else len(six) * (len(six) - 1) // 2
    check("everyone, or every pair, may lead", len(pd.tuning(None).leads(st, plfastpick.Setup(tuple(six), (), (), 0))) == want)


def near(a, b):
    """Whether two answers are the same to six digits (plengine: a network
    adds up in another order in C)."""
    if isinstance(a, (list, tuple)):
        return isinstance(b, (list, tuple)) and len(a) == len(b) and all(map(near, a, b))
    return a == b or (isinstance(a, float) and abs(a - b) < 1e-6)


def same_tuning(st, six):
    """What the tuning reads off one fight, in Python and in C."""
    start = pd.opening(st, six, pd.leads(st, six)[0])
    names = sorted(st["moves"][six[0]])[:3] + ["Protect", "Helping Hand"]
    hands = [[(k, None), (k, "Leftovers"), (k, "Assault Vest")] for k in six]

    def probe(s):
        pd.probe_fight(s, start, 5, 8)
        out = [plfastpick.reached(s)]
        for i, n in enumerate(out[0]):
            if n:
                out += [pd.first_tries(s, i, [0], names), pd.tries(s, i, [n - 1], names)]
        return [out, pd.item_walk(s, start, 6, hands, 8), pd.worth_one(s, start, 7, 8)]
    ours, theirs = both(plengine, lambda: pd.new_search(st, six, start, seed=1, keep=True, kind=pd.PairProber), probe)
    check("trying moves and items: the same in C", near(ours, theirs))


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
    # The search forgets as it plays on, and what it told must not go with it.
    search = pd.new_search(st, six, start, seed=1)
    same_end = True
    for seed in range(3):
        won, lost, turns, foes, line = pd.read_line(search, start, seed, 24)
        b = pd.retold(start, seed, line)
        same_end &= (lost, turns, foes) == (sum(m.hp <= 0 for m in b.p.mons if m.owner == "player"), b.turn, sum(m.hp > 0 for m in b.b.mons))
    check("a read fight plays out the same from its dice and choices alone", same_end)


def a_race(st, keys):
    """A race of a few fights ends on sixes whose lead is one of the double's own: a pair where the player fills both slots."""
    st = dict(st, moves=dict(st["moves"]), pokemon=dict(st["pokemon"]))
    top, _scores, M, four = plteam.screen(st, keys, pd.enemies(st))
    pd.ready(st, plfastpick.with_items(st, top[0], {k: four[k] for k in top[0]}), {k: list(st["moves"][k]) for k in keys})
    said, how = [], dict(top=2, first=((2, 2),), new=((2, 1),), breed=1, generations=1, learned=0, last=((1, 1),), keep=2, step=1)
    with plplan.fork_pool(2) as pool:
        best = plfastpick.race(st, [list(x) for x in top], plteam.Slots(st, keys, M), four, pool, 0, said.append, how,
                               job=pd._race_job, who_leads=lambda team: pd.leads(st, team))[0]
    lead = [plteam.member_name(st["pokemon"][best.team[i]]) for i in pd.leads(st, best.team)[best.lead]]
    check("a race names who leads", f"led by {' and '.join(lead)}: " in said[-1], said[-1].strip())


def main(fight="mars_jupiter", run=1):
    st, keys, _again = pd.prepared(fight, run)
    s, six = a_six(st, keys, 5)
    choices(s, six)
    moves(s, six)
    if not shutil.which("gcc"):
        a_race(st, keys)
        print("  no gcc here, so there is no C to check")
    else:
        try:
            check("the engine starts", plengine.start())
            a_race(st, keys)                 # in C, as a reading races: in Python it is over two minutes
            plengine.prepare(s)
            same(s, six)
            same_tuning(s, six)
        finally:
            plengine.stop()
    print(f"\n{sum(RESULTS)}/{len(RESULTS)} passed")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.setrecursionlimit(20000)
    sys.exit(main(*sys.argv[1:2], *map(int, sys.argv[2:3])))
