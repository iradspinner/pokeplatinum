"""A run read again after a change (plreread), on Roark with six members of
his first box.

    PYTHONPATH=. python3 -m tools.oxide.balance.test_plreread
"""
import json
import os
import sys
import tempfile

from . import plfast, plfastpick as pick, plgoal3 as goal, plplan, plreread as rr

# A short reading that looks no further than practice does: what is tested is
# that it is the same one.
pick.REAL, pick.UNLUCKY, pick.PROVED = 12, 4, 12
plfast.READING = dict(plfast.READING, looks=plfast.LOOKS)
RESULTS = []
AT = ("was", "roark", 1)


def check(name, ok, detail=""):
    RESULTS.append(bool(ok))
    print(f"  {'ok  ' if ok else 'FAIL'}  {name:78} {detail}", flush=True)


def quiet(*_a, **_k):
    pass


def a_run():
    """A run called `was` with one short reading in it, made as plgoal3
    makes one: six of the box's members, the shared player, every fight."""
    s = goal.setup("none", "roark", 1, spares=False)
    recs = s["built"]["records"]
    st, keys, boss_keys, flags = goal.fight_state(s["key"], recs, s["stock"], s["v"], "roark", s["f"]["split"])
    team, areas = [], set()
    for k, r in zip(keys, recs):
        if r["area"] not in areas and len(r["moves"]) >= 4 and len(team) < 6:
            team.append(k)
            areas.add(r["area"])
    setup = pick.Setup(tuple(team), tuple(tuple(st["moves"][k][:4]) for k in team), (None,) * 6, 1)
    player = {"setup": setup, "weights": [], "hints": {}}
    now = {"real": [], "unlucky": []}
    for luck, dice in rr.readings():
        now[luck] += pick.by_fight(pick.read_again(st, boss_keys, flags, player, dice, luck))
    here = goal.box_dir(*AT)
    os.makedirs(here)
    pick.save_player(os.path.join(here, "player.npz"), player)
    old = {"fight": s["f"]["name"], "slug": "roark", "kind": s["f"]["kind"], "split": s["f"]["split"], "seed": 1,
           "history_from": [], "chosen": goal.uses(st, team, s["f"], s["lvl"]), "each": now,
           "foes": [f"{st['pokemon'][k]['species']} {st['pokemon'][k]['level']}" for k in boss_keys],
           **{k: rr.numbers(v) for k, v in now.items()}}
    write(old)
    return old, recs, setup, s["stock"]


def write(old):
    with open(os.path.join(goal.box_dir(*AT), "result.json"), "w", encoding="utf-8") as fh:
        json.dump(old, fh)


def the_six(old, recs, setup, stock):
    got, used, now, lost = rr.six_now(recs, old["chosen"], setup, stock)
    check("the same six is found in the same box", now.moves == setup.moves and now.lead == 1 and not lost
          and [r["area"] for r in got] == [u["area"] for u in old["chosen"]])
    gone = old["chosen"][0]
    got, used, now, lost = rr.six_now([r for r in recs if r["area"] != gone["area"]], old["chosen"], setup, stock)
    check("a catch that is gone leaves five, the same one leading",
          len(got) == len(used) == 5 and now.moves == setup.moves[1:] and now.lead == 0 and lost == [gone["label"]])
    less = [dict(r, moves=[m for m in r["moves"] if m != setup.moves[2][0]]) for r in recs]
    got, used, now, lost = rr.six_now(less, old["chosen"], setup, stock)
    check("a move it no longer learns is left out and named",
          now.moves[2] == setup.moves[2][1:] and f"{old['chosen'][2]['label']}'s {setup.moves[2][0]}" in lost)
    got, used, now, lost = rr.six_now(recs, old["chosen"], setup._replace(held=("Life Orb",) + (None,) * 5), stock)
    check("an item the run no longer has is taken off and named",
          now.held[0] is None and lost == [f"{old['chosen'][0]['label']}'s Life Orb"])
    # A member evolved holding the Metal Coat, so the search handed out the
    # Iron Plate: on Ian's PC, 9 of 132 readings lost it with nothing changed.
    steel = [dict(r, evolved_with=["ITEM_METAL_COAT"] if r["area"] == old["chosen"][1]["area"] else []) for r in recs]
    got, used, now, lost = rr.six_now(steel, old["chosen"], setup._replace(held=("Iron Plate",) + (None,) * 5),
                                      dict(stock, every={"Metal Coat": 1, "Iron Plate": 1}))
    check("the item that stands in for one an evolution used is kept", now.held[0] == "Iron Plate" and not lost, str(lost))
    # Until 2026-12-29 the rows had no item, so an Eviolite would have done nothing here.
    got, used, now, lost = rr.six_now(recs, old["chosen"], setup._replace(held=("Eviolite",) + (None,) * 5), dict(stock, every={"Eviolite": 1}))
    check("an item only damage rows can count goes in with its holder", got[0]["holds"] == now.held[0] == "Eviolite" and not lost)
    # Until 2026-12-28 a six could have a tutor's move twice, and swap more
    # abilities than the run had Capsules left.
    two = [u["area"] for u in old["chosen"][:2]]
    tutor, m, n = goal.TUTOR, setup.moves[0][0], setup.moves[1][0]
    has = {goal.CAPSULE: 1, tutor + "Superpower": 1}
    mine = [dict(r, left=has, by_machine={"Superpower": tutor + "Superpower"}, moves=r["moves"] + ["Superpower"])
            if r["area"] in two else r for r in recs]
    mine += [dict(r, swapped=True, spends=[goal.CAPSULE]) for r in mine if r["area"] in two]
    got, used, now, lost = rr.six_now(mine, [dict(u, swapped=u["area"] in two) for u in old["chosen"]],
                                      setup._replace(moves=((m, "Superpower"), (n, "Superpower"), *setup.moves[2:])), stock)
    who = old["chosen"][1]["label"]
    check("a tutor's move or a Capsule the six spent twice goes to the first of the two",
          [r["swapped"] for r in got[:2]] == [True, False] and now.moves[:2] == ((m, "Superpower"), (n,))
          and lost == [who + "'s Capsule", who + "'s Superpower"], str(lost))


def the_reading(old):
    [r] = rr.again([AT], 2, "reached", quiet)
    check("with nothing changed, every fight comes out as it did", not r["reached"] and r["real"] == old["real"],
          f"{r['real']['won']:.0%} won")
    check("and nobody practises again", not r["practised"] and "untouched" in rr.table([r]))
    rr.save("now", r)
    [again] = [json.load(open(os.path.join(goal.box_dir("now", "roark", 1), "result.json"), encoding="utf-8"))]
    check("its result can be read again in its turn", again["each"]["real"] == [list(x) for x in old["each"]["real"]]
          and again["chosen"] == old["chosen"])
    text = goal.summary("now", "a commit")
    check("and a run's summary takes it as it takes any other", "| Roark |" in text and again["winner"][0] in text)
    # The earlier reading as it would stand had the fight been easier then.
    then = dict(old, each={k: [(True, 0, 1.0)] * len(v) for k, v in old["each"].items()}, real={"won": 1.0, "faints": 0.0})
    write(then)
    rr.fight.cache_clear()
    [r] = rr.again([AT], 2, "never", quiet)
    check("a change that reaches the fight is seen, and which way", r["reached"] and "harder" in rr.table([r]))
    # Practised again, in a small way.
    real, pool, rooms = pick.practised, plplan.fork_pool, []
    pick.PRACTICES, pick.practised = 2, lambda *a: real(*a[:-1], dict(rounds=1, fights=4, endgames=4))
    plplan.fork_pool = lambda procs, room=None: rooms.append(room) or pool(procs, room)
    try:
        [r] = rr.again([AT], 2, "reached", quiet)
    finally:
        pick.PRACTICES, pick.practised, plplan.fork_pool = 8, real, pool
    check("its workers are replaced once a practice has left them large", rooms == [plplan.ROOM], str(rooms))
    check("a boss it reaches practises again, and the best of the players reads it",
          r["practised"] and 0 <= r["player"]["worth"] <= 1 and len(r["each"]["real"]) == pick.REAL
          and tuple(r["player"]["setup"]) == tuple(pick.load_player(os.path.join(goal.box_dir(*AT), "player.npz"))["setup"]),
          f"worth {r['player']['worth']:.3f}")
    write(dict(old, history_from=["barry_1"]))
    rr.fight.cache_clear()
    [r] = rr.again([AT], 2, "never", quiet)
    check("a box whose earlier fights are not in the run is not read", "earlier fight" in r.get("failed", ""))


def main():
    kept = goal.OUT
    with tempfile.TemporaryDirectory(prefix="oxide-again-") as tmp:
        goal.OUT = tmp
        try:
            plplan.reset()
            got = a_run()
            the_six(*got)
            the_reading(got[0])
        finally:
            goal.OUT = kept
    print(f"\n{sum(RESULTS)}/{len(RESULTS)} passed")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.setrecursionlimit(20000)
    sys.exit(main())
