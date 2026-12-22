"""What there is to pick up in each place, for the Tables tab (Ian,
2026-12-22): "available items in that route with check boxes for getting them
while playing (and if they require later HMs, which are needed for them)".

    PYTHONPATH=. python3 -m tools.oxide.encounters.areaitems [Route 207]

The items are the alpha checklist's (alpha.build): balls, hidden items,
gifts, the rewards of optional trainers, and the TMs a counter sells once.
This module files each under the encounter tables of the place it is in,
works out the field moves it needs, and keeps the ticks.

The moves an item needs. The balance census reads each map on its own
(splits.item_reach): it starts at every door and edge of the map, so an item
on the far bank of a river counts as walked to from the far side, though the
far side is itself across the water. That is wrong for telling a player what
to bring. So this walks the whole game at once, from the player's front door,
through every warp (balance/walk.py), and finds the moves that reach the item. A
place the walk cannot enter (Iron Island, whose boat is not a script's warp)
falls back on the census's reading.

A town past a Surf route needs Surf for everything in it, which says nothing
to a player standing there. So an item shows only the moves it needs over and
above being on its map, and any that stand in the way on the map itself.

The walk knows nothing of the story: but for Cycling Road's gates, a guard is
not a wall to it. The split an item opens in is the census's, or its last move's if later.

The ticks are docs/oxide/encounters/items-picked.json, out of git beside the
caught list: {row id: true or false}, only what was ticked by hand. A row not
in it follows the watched save, where the game's own flag says it was picked
up. Read-only otherwise.
"""
import collections
import functools
import json
import os
import re
import subprocess
import sys
import threading

from . import alpha, locations, model
from ..balance import data
from ..balance import splits as bsplits
from ..balance import walk

SPLITS = list(bsplits.SPLITS)
PICKED_FILE = os.path.join("docs", "oxide", "encounters", "items-picked.json")
PLACE_KEY = "place:"                    # the area key of a place with items and no table
HOW_ORDER = ("ball", "hidden", "gift", "trainer", "shop")
_LOCK = threading.Lock()


def _census(needs):
    return frozenset(needs.split(" and ")) if needs and needs not in ("foot", "unreached") else frozenset()


def _later(split, than):
    return split in SPLITS and than in SPLITS and SPLITS.index(split) > SPLITS.index(than)


def _rows(root):
    """Every item as one row, with the moves it needs and the split it opens."""
    built, usable = alpha.build(root)["splits"], bsplits.field_move_splits()
    needs = walk.needs_of()
    beaten = alpha.tick_targets(root)["trainers"]
    out, seen = [], collections.Counter()

    def put(rid, zone, split, row, key=None, census=None):
        seen[rid] += 1
        if seen[rid] > 1:
            rid = f"{rid}#{seen[rid]}"
        header = (row.get("map") or "").replace("MAP_HEADER_", "")
        shown = needs[key] if key in needs else _census(census)
        opens = split
        for m in shown:
            if _later(usable.get(m), opens):
                opens = usable[m]
        out.append(dict(row, id=rid, zone=zone, split=opens, map=header,
                        needs=sorted(shown, key=lambda m: (SPLITS.index(usable[m]) if m in usable else 99, m)),
                        unsure=census == "unreached" and key not in needs))

    for block in built:
        split = block["split"]
        for z in block["zones"]:
            zone = z["zone"]
            for p in z["pickups"]:
                if not p["item"]:
                    continue
                put(f"flag:{p['flag']}" if p["flag"] is not None else f"ball:{p['map']}:{p['item']}", zone, split,
                    {"item": p["item"], "label": p["label"], "how": p["how"], "map": p["map"],
                     "flags": [] if p["flag"] is None else [p["flag"]]},
                    p["flag"], p["needs"])
            for g in z["gifts"]:
                if g["item"]:
                    put(f"gift:{g['map']}:{g['item']}", zone, split,
                        {"item": g["item"], "label": g["label"], "how": "gift", "map": g["map"]})
            for t in z["trainers"] + [t for g in z["gauntlets"] for t in g["trainers"]]:
                for r in t["rewards"]:
                    put(f"{t['key']}:{r['item']}", zone, split,
                        {"item": r["item"], "label": r["label"], "how": "trainer", "map": t["map"] or "",
                         "copies": r["copies"], "from": t["name"], "flags": beaten.get(t["key"], [])},
                        t["constants"][0])
            for s in z["shop"]:
                put(f"shop:{zone}:{s['item']}", zone, split,
                    {"item": s["item"], "label": s["label"], "how": "shop", "map": "",
                     "copies": s["copies"], "badges": s["badges"]})
    return out


def _map_label(header, zone):
    """A map's name inside its place: "B1F", "Pokecenter 1F"; empty for the
    place's own map."""
    words = header.split("_")
    for w in re.sub(r"[^A-Z0-9 ]", "", zone.upper().replace("\u00e9", "E").replace("\u00c9", "E")).split():
        if words and words[0] == w:
            words.pop(0)
    return alpha._area_label("_".join(words).lower()) if words else ""


def _build(root):
    rows = _rows(root)
    names, uses = locations.label_names(root), locations.header_uses(root)
    from . import scripted, server
    listed = {a.name for a in server.State().areas()}
    table_of, tables_in = {}, collections.defaultdict(dict)
    for stem, where in uses.items():
        for header, label in where:
            if stem in listed:
                h = header.replace("MAP_HEADER_", "")
                table_of[h] = stem
                tables_in[names.get(label, label)][h] = stem

    def owner(row):
        """The table a row is filed under: its map's, else the only one of
        its place, else that of the map its own map is named after."""
        if row["map"] in table_of:
            return table_of[row["map"]]
        mine = tables_in.get(row["zone"], {})
        if len(set(mine.values())) == 1:
            return next(iter(mine.values()))
        best = max((h for h in mine if row["map"].startswith(h + "_")), key=len, default=None)
        return mine.get(best)

    by_zone, areas = collections.defaultdict(list), {}
    for r in rows:
        r["where"] = _map_label(r["map"], r["zone"]) if r["map"] else ""
        r["table"] = owner(r)
        by_zone[r["zone"]].append(r)
    order = {h: i for i, h in enumerate(HOW_ORDER)}
    for zone, mine in by_zone.items():
        mine.sort(key=lambda r: (SPLITS.index(r["split"]), order[r["how"]], r["label"]))
        for stem in set(tables_in.get(zone, {}).values()):
            areas[stem] = {"zone": zone, "here": [r["id"] for r in mine if r["table"] == stem],
                           "around": [r["id"] for r in mine if r["table"] != stem]}
    for s in scripted.load(root):
        zone = alpha.scripted_zone(s)
        areas[s["key"]] = {"zone": zone, "here": [r["id"] for r in by_zone.get(zone, [])], "around": []}
    # A place with items and nothing to catch gets a row of its own.
    covered = {a["zone"] for a in areas.values()}
    walking, rank, places = alpha.zone_order(root), {s: i for i, s in enumerate(SPLITS)}, []
    for zone, mine in by_zone.items():
        if zone in covered:
            continue
        key = PLACE_KEY + zone
        areas[key] = {"zone": zone, "here": [r["id"] for r in mine], "around": []}
        first = min((r["split"] for r in mine), key=rank.get)
        places.append({"area": key, "label": zone, "location": zone, "split": first,
                       "order": walking.get(zone), "items": len(mine)})
    return {"rows": {r["id"]: r for r in rows}, "areas": areas, "places": places}


@functools.lru_cache(maxsize=None)
def _built(root):
    done = subprocess.run([sys.executable, "-m", __spec__.name, "--json"], cwd=root, capture_output=True, text=True,
                          encoding="utf-8", env=dict(os.environ, PYTHONPATH=root, PYTHONIOENCODING="utf-8"))
    if done.returncode:
        raise RuntimeError((done.stderr.strip().splitlines() or ["no reason given"])[-1])
    return json.loads(done.stdout)


def build(root=None):
    """{"rows": {id: row}, "areas": {area key: {zone, here, around}},
    "places": [...]}. It takes about half a minute, so it runs once a server
    run and in a process of its own, which leaves the server answering; a
    caller who comes early waits for it."""
    with _LOCK:
        return _built(root or model.repo_root())


def warm():
    """Work it out ahead of the first page, on the server's side thread."""
    try:
        build()
    except Exception as exc:        # the page's own request will report it
        print(f"the items could not be read: {type(exc).__name__}: {exc}")


def _picked_path():
    return os.environ.get("OXIDEX_ITEMS") or os.path.join(model.repo_root(), PICKED_FILE)


def load_picked():
    try:
        with open(_picked_path(), encoding="utf-8") as f:
            return {k: bool(v) for k, v in (json.load(f).get("picked") or {}).items()}
    except (FileNotFoundError, ValueError):
        return {}


def _write_picked(picked):
    path = _picked_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"picked": dict(sorted(picked.items()))}, f, indent=2)
        f.write("\n")


def set_picked(rid, on, raw=None):
    """Tick or untick one row by hand. A tick that only repeats what the save
    says is dropped, so the row goes back to following the save."""
    if rid not in build()["rows"]:
        raise KeyError(rid)
    picked = load_picked()
    if _from_save(raw)[0].get(rid, False) == bool(on):
        picked.pop(rid, None)
    else:
        picked[rid] = bool(on)
    _write_picked(picked)


def clear_picked():
    _write_picked({})


def from_save(raw):
    """{row id: had, by the save's own flags} for the rows a save can answer:
    a ball or hidden item picked up, a trainer beaten (any variant of a fight
    kept once per starter). Empty without a save; a save this build cannot
    read raises savefile.SaveError."""
    if not raw:
        return {}
    from . import savefile
    rows = build()["rows"]
    got = savefile.flags_set(raw, {f for r in rows.values() for f in r.get("flags", ())})
    return {rid: any(f in got for f in r["flags"]) for rid, r in rows.items() if r.get("flags")}


def _from_save(raw):
    """(from_save, why the save cannot be read or None)."""
    from . import savefile
    try:
        return from_save(raw), None
    except savefile.SaveError as exc:
        return {}, str(exc)


def state(raw=None):
    """{"had": [row ids], "save": [those only the save ticks], "by_hand": n,
    "save_error": why the save ticks nothing, or None}."""
    (saved, error), hand = _from_save(raw), load_picked()
    had = {rid for rid, on in {**saved, **hand}.items() if on}
    return {"had": sorted(had), "save": sorted(r for r in had if r not in hand), "by_hand": len(hand),
            "save_error": error}


def main(argv=None):
    args = argv if argv is not None else sys.argv[1:]
    out = _build(model.repo_root())
    if args == ["--json"]:
        json.dump(out, sys.stdout)
        return 0
    want = " ".join(args)
    for key, a in out["areas"].items():
        if want and want.lower() != a["zone"].lower():
            continue
        print(f"{key} ({a['zone']}): {len(a['here'])} here, {len(a['around'])} elsewhere in the place")
        for rid in a["here"] if want else ():
            r = out["rows"][rid]
            print(f"  {r['split']:9} {r['how']:8} {r['label']:24} {', '.join(r['needs']):28} {r['where']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
