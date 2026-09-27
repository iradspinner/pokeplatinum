"""How the combined rescore moved the fight scale: story fights and the
ordinary trainers' bands per split, before (the committed stores) and after
(the working ones)."""
import collections
import json
import subprocess
import sys
sys.path.insert(0, ".")
from tools.oxide.balance import b6, calibrate  # noqa: E402

B = "tools/oxide/balance/"


def load(name, ref):
    if ref is None:
        with open(B + name, encoding="utf-8") as f:
            return json.load(f)
    return json.loads(subprocess.run(["git", "show", f"{ref}:{B}{name}"], capture_output=True,
                                     text=True, check=True).stdout)


def reading(ref):
    fights = {**load("pressure.json", ref)["fights"], **load("calibrate.json", ref)["fights"]}
    line = b6.scale_line(fights)
    trainers = load("b6.json", ref)["trainers"]
    return fights, line, trainers


bf, bl, bt = reading("HEAD")
af, al, at = reading(None)
print(f"line before {bl[0]:.2f} + {bl[1]:.2f} safe; after {al[0]:.2f} + {al[1]:.2f} safe")
print("\nstory fights (rating before, after, Ian's):")
rows = []
for k in sorted(set(bf) | set(af)):
    before = b6.on_scale(bf[k]["safe"], bl) if k in bf else None
    after = b6.on_scale(af[k]["safe"], al) if k in af else None
    rows.append((k, before, after))
for k, before, after in rows:
    ian = calibrate.IAN_RATINGS.get(k, "")
    fb = f"{before:4.1f}" if before is not None else "  - "
    fa = f"{after:4.1f}" if after is not None else "  - "
    move = f"{after - before:+.1f}" if before is not None and after is not None else ""
    print(f"  {k:22} {fb} {fa} {move:>5} {ian}")

print("\nordinary trainers by split, bottom / middle / top, all (required):")
count = {"before": collections.defaultdict(collections.Counter),
         "after": collections.defaultdict(collections.Counter)}
for tag, trs, line in (("before", bt, bl), ("after", at, al)):
    for t in trs.values():
        r = b6.on_scale(t["safe"], line)
        name = b6.band(r)
        req = t.get("how") == "required"
        count[tag][t["split"]][name] += 1
        if req:
            count[tag][t["split"]][name + " req"] += 1
splits = []
for tag in count:
    for s in count[tag]:
        if s not in splits:
            splits.append(s)
bands = [n for n, _top in b6.BANDS]
print("  bands", bands)
for s in splits:
    out = []
    for tag in ("before", "after"):
        c = count[tag].get(s, collections.Counter())
        out.append(" / ".join(f"{c[n]}({c[n + ' req']})" for n in bands))
    print(f"  {s:10} before {out[0]:30} after {out[1]}")

moved = [(t, b6.on_scale(bt[t]["safe"], bl), b6.on_scale(at[t]["safe"], al)) for t in at if t in bt]
moved.sort(key=lambda x: -abs(x[2] - x[1]))
print("\nlargest trainer moves:")
for t, x, y in moved[:12]:
    print(f"  {at[t]['name']:32} {bt[t]['split']:9} {at[t]['split']:9} {x:4.1f} {y:4.1f} {y - x:+.1f}")
big = sum(1 for _t, x, y in moved if abs(y - x) >= 0.5)
print(f"\n{len(moved)} trainers in both; {big} moved half a point or more;"
      f" {len(at) - len(moved)} only after, {len(bt) - len(moved)} only before")
