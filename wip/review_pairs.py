"""Every pair of Ian's with the fitted headline and the raw readings, for
the hand review of the misses: direction by the headline, and by Pokemon
lost alone, which needs no fitted weight."""
import json
import sys
sys.path.insert(0, ".")
from tools.oxide.balance import fightfit as ff  # noqa: E402

path = sys.argv[1] if len(sys.argv) > 1 else ff.cache_path()
with open(path, encoding="utf-8") as f:
    reads = json.load(f)
w, level, err = ff.fit(reads)
print("weights", dict(zip(ff.FEATURES, (round(float(x), 3) for x in w))), f"level {level:.2f}")


def fmt(r):
    return f"lost {r['losses']:.2f} 3+ {r['three_plus']:.2f} wipe {r['wipe']:.2f} hp {r['hp_lost']:.2f}"


def order(x, y, close):
    if abs(x - y) <= close:
        return "="
    return "A" if x > y else "B"


agree_h = agree_l = 0
for n, (a, b, harder, grade, held) in enumerate(ff.PAIRS, 1):
    ra, rb = reads[ff.fight_id(a)], reads[ff.fight_id(b)]
    ha, hb = ff.headline(ra, w, level), ff.headline(rb, w, level)
    ian = harder or "="
    by_h = order(ha, hb, ff.CLOSE if grade in ("same", "very close") else 0)
    key = lambda r: (r["losses"], r["hp_lost"])
    by_l = "A" if key(ra) > key(rb) else "B" if key(rb) > key(ra) else "="
    ok_h = by_h == ian or (grade in ("same", "very close") and abs(ha - hb) <= ff.CLOSE)
    ok_l = by_l == ian or (ian == "=" and abs(ra["losses"] - rb["losses"]) < 0.25)
    agree_h += ok_h
    agree_l += ok_l
    mark = ("held " if held else "fit  ") + ("ok " if ok_h else "MISS")
    print(f"{n:>2} {mark} Ian {ian} {grade:10} | {ff.fight_id(a):20} {ha:5.2f} | {ff.fight_id(b):20} {hb:5.2f}"
          f" | by losses {by_l}")
    if not ok_h:
        print(f"      A {fmt(ra)}  {ra.get('teams')}")
        print(f"      B {fmt(rb)}  {rb.get('teams')}")
print(f"\nheadline agrees on {agree_h} of {len(ff.PAIRS)}; losses then HP alone on {agree_l}")
