"""How often the player's new tactics fire in a story fight's battles."""
import collections
import random
import sys
sys.path.insert(0, ".")
from tools.oxide.balance import data, fightsim as fs, pressure  # noqa: E402

counts = collections.Counter()
orig_use = fs.use_move
orig_pick = fs.pick_switch


def use_move(b, att, mv, dfn, first, targets=None):
    if att.side == "p" and att.alive() and mv.cat == "Status":
        counts["status " + mv.name] += 1
    return orig_use(b, att, mv, dfn, first, targets)


def pick_switch(b, me, foe, pred):
    got = orig_pick(b, me, foe, pred)
    if got[0] is not None:
        counts["pivot" if got[1] else "switch"] += 1
    return got


fs.use_move = use_move
fs.pick_switch = pick_switch

for key in sys.argv[1:]:
    counts.clear()
    fight = next(f for f in data.fights()["fights"] if f["key"] == key)
    trainers = data.fight_trainers("oxide", fight)
    tr_ids = [t["tr_id"] for t in trainers]
    st = fs.prepare(fight["split"], [t["party"] for t in trainers], pressure.fight_weather(tr_ids),
                    bool(fight.get("trick_room")), cap=fs.fight_cap(fight["split"], key))
    rng = random.Random(20260927)
    flags = trainers[0]["ai"]
    team = fs.plan_team(st, 0, flags, rng)
    counts.clear()
    stalls = turns = 0
    orig_battle = fs.Battle

    lost = []
    for _ in range(100):
        made = []

        class Tracked(orig_battle):
            def __init__(self, *a, **k):
                super().__init__(*a, **k)
                made.append(self)
        fs.Battle = Tracked
        l, w = fs.battle(st, team, 0, rng, flags)
        fs.Battle = orig_battle
        lost.append(l)
        for b in made:
            stalls += getattr(b, "stalled", 0)
            turns += b.turn
    print(key, [st["pokemon"][k]["species"] for k in team])
    print(f"  lost {sum(lost) / len(lost):.2f}, turns {turns / 100:.1f}, stall switches {stalls / 100:.2f}")
    for k, n in counts.most_common():
        print(f"  {k:28} {n / 100:.2f} a battle")
