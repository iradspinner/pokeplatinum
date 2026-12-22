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
through every warp (Walk), and finds the moves that reach the item (needs_of). A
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
from ..balance import data, gates
from ..balance import splits as bsplits

SPLITS = list(bsplits.SPLITS)
PICKED_FILE = os.path.join("docs", "oxide", "encounters", "items-picked.json")
START = ("TWINLEAF_TOWN", 0)            # the warp the walk begins at: the player's front door
# Cycling Road's two gates turn back a player who is not on the Bicycle
# (CheckPlayerOnBike in their scripts), so their floors take it to cross.
BIKE_GATES = ("ROUTE_206_CYCLING_ROAD_NORTH_GATE", "ROUTE_206_CYCLING_ROAD_SOUTH_GATE")
PLACE_KEY = "place:"                    # the area key of a place with items and no table
HOW_ORDER = ("ball", "hidden", "gift", "trainer", "shop")
_WARP_CMD = re.compile(r"^\s*Warp MAP_HEADER_(\w+), (\d+), (\d+),", re.M)
_LOCK = threading.Lock()


def _events(header):
    stem = bsplits.headers()[header].get("eventsArchiveID")
    path = os.path.join(data.ROOT, "res", "field", "events", f"{stem}.json") if stem else None
    if not path or not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class Walk:
    """The whole game's tiles in one graph. The overworld's maps share one
    set of coordinates, so they join where they touch; every other map is an
    island its warps lead to. A node is (space, x, z), the space being the
    shared matrix or the map itself."""

    def __init__(self):
        sys.path.insert(0, os.path.join(data.ROOT, "tools", "oxide"))
        import maprender as mr  # noqa: E402
        self.tiles, self.space, self.tiles_of = {}, {}, {}
        self.blocked, self.warps = {}, collections.defaultdict(list)
        spots, exits = {}, []
        for header, fields in bsplits.headers().items():
            ev = _events(header)
            if ev is None:
                continue
            try:
                grid, _edge = bsplits._grid(header)
                name = "MAP_HEADER_" + header
                shared = mr.chunks_of(name, mr.header_fields(name))[1]
            except (SystemExit, OSError, KeyError, ValueError):
                continue        # a map with no land data, which nothing stands on
            space = self.space[header] = fields["mapMatrixID"] if shared else header
            mine = self.tiles_of[header] = []
            for (x, z), tile in grid.items():
                self.tiles[(space, x, z)] = tile
                mine.append((space, x, z))
                if header in BIKE_GATES:
                    self.blocked[(space, x, z)] = "Bicycle"
            for o in ev.get("object_events", []):
                move = bsplits.OBSTACLES.get(o.get("graphics_id"))
                if move:
                    self.blocked[(space, o["x"], o["z"])] = move
            for i, w in enumerate(ev.get("warp_events", [])):
                at = spots[(header, i)] = (space, w["x"], w["z"])
                if not gates._dead_tile(header, w["x"], w["z"]):
                    exits.append((at, w["dest_header_id"].replace("MAP_HEADER_", ""), w["dest_warp_id"]))
        for at, dest, i in exits:
            if (dest, i) in spots:
                self.warps[at].append(spots[(dest, i)])
        self.start = spots[START]
        # A boat, a tram or a lift is a script's warp, taken from anywhere on
        # the map that runs the script.
        self.rides = collections.defaultdict(set)
        for header in self.space:
            path = os.path.join(data.ROOT, "res", "field", "scripts",
                                f"{bsplits.headers()[header].get('scriptsArchiveID')}.s")
            if os.path.exists(path):
                for dest, x, z in _WARP_CMD.findall(data.read_script(path)):
                    if dest in self.space and dest != header:
                        self.rides[header].add((self.space[dest], int(x), int(z)))
        self.owner = {t: h for h, mine in self.tiles_of.items() for t in mine}

        self._regions()

    def _steps(self, at):
        """Every (node, the tiles stood on to get there) one step from a node."""
        space, x, z = at
        for there in self.warps.get(at, ()):
            yield there, ()
        tiles = self.tiles
        for dx, dz in bsplits._STEPS.values():
            t = (space, x + dx, z + dz)
            if t in self.warps:
                yield t, ()             # a door is solid, and walked into
            tile = tiles.get(t)
            if tile is None:
                continue
            behaviour = tile[1]
            ramp = bsplits._RAMPS.get(behaviour)
            if ramp and ramp != (dx, dz):
                continue
            for n in bsplits.RAMP_JUMPS if ramp else (0,):
                land = (space, t[1] + dx * n, t[2] + dz * n)
                tile = tiles.get(land)
                if tile is None:
                    continue
                ledge = bsplits._LEDGES.get(tile[1])
                if ledge:
                    (lx, lz), far = ledge
                    if (lx, lz) != (dx, dz):
                        continue
                    land = (space, land[1] + lx * far, land[2] + lz * far)
                    tile = tiles.get(land)
                    if tile is None or tile[1] in bsplits._LEDGES:
                        continue
                yield land, (t, land) if ramp else (land,)
            # A raised bike bridge is walked under, across its line, coming
            # out on the first tile past it.
            under = "TILE_BEHAVIOR_BIKE_BRIDGE_" + ("N_S" if dx else "E_W")
            if behaviour == under:
                while tiles.get(t, (0, ""))[1] == under:
                    t = (space, t[1] + dx, t[2] + dz)
                if t in tiles:
                    yield t, (t,)

    def _regions(self):
        """Every tile the player can ever stand on, gathered into regions
        walked about in freely, and the steps between regions with the sets
        of moves that allow each. A set of moves is a number, one bit a move,
        and what allows a step is a number with one bit for each such set."""
        moves = sorted(bsplits.FIELD_MOVES)
        self.bit = {m: 1 << i for i, m in enumerate(moves)}
        sets = [frozenset(m for m in moves if n & self.bit[m]) for n in range(1 << len(moves))]
        checks = [bsplits._passable(had, self.blocked) for had in sets]
        free, known = (1 << len(sets)) - 1, {}

        def allows(t):
            kind = (self.tiles[t], self.blocked.get(t))
            if kind not in known:
                known[kind] = sum(1 << n for n, ok in enumerate(checks) if ok(t, self.tiles[t]))
            return known[kind]
        parent = {self.start: self.start}

        def root(t):
            while parent[t] != t:
                parent[t] = parent[parent[t]]
                t = parent[t]
            return t
        todo, cross, ridden = [self.start], [], set()
        while todo:
            at = todo.pop()
            header = self.owner.get(at)
            steps = list(self._steps(at))
            if header in self.rides and header not in ridden:
                ridden.add(header)
                steps += [(there, ()) for there in self.rides[header]]
                # Taken from anywhere on the map, so from each tile of it.
                cross += [(t, there, free, None) for t in self.tiles_of[header] for there in self.rides[header]]
            for there, on in steps:
                bits = free
                for t in on:
                    bits &= allows(t)
                if not bits:
                    continue
                if there not in parent:
                    parent[there] = there
                    todo.append(there)
                back = abs(there[1] - at[1]) + abs(there[2] - at[2]) == 1 and there[0] == at[0]
                if bits == free and on and back and at in self.tiles and allows(at) == free:
                    parent[root(there)] = root(at)
                else:
                    cross.append((at, there, bits, self.owner.get(there) if on else None))
        self.region = {t: root(t) for t in parent}
        self.out = collections.defaultdict(set)
        for at, there, bits, header in cross:
            if at in self.region and self.region[at] != self.region[there]:
                self.out[self.region[at]].add((self.region[there], bits, header))
        self.regions_of = {h: {self.region[t] for t in mine if t in self.region} for h, mine in self.tiles_of.items()}

    def reach(self, moves, but=None):
        """The regions the player can stand in with these field moves; `but`,
        a (map, move), takes that move away on that one map alone."""
        had = sum(self.bit[m] for m in moves)
        less = had & ~self.bit[but[1]] if but else had
        start = self.region[self.start]
        seen, todo = {start}, [start]
        while todo:
            for there, bits, header in self.out.get(todo.pop(), ()):
                if there not in seen and bits >> (less if but and header == but[0] else had) & 1:
                    seen.add(there)
                    todo.append(there)
        return seen

    def beside(self, node):
        """The regions an item on this tile is picked up from."""
        space, x, z = node
        return {self.region[t] for t in (node, (space, x + 1, z), (space, x - 1, z), (space, x, z + 1),
                                         (space, x, z - 1)) if t in self.region}


def _spots(walk):
    """{pickup flag number, or trainer constant: [(map, node)]}."""
    flags, out = bsplits.flag_values(), collections.defaultdict(list)
    for header, space in walk.space.items():
        ev = _events(header)
        for o in ev.get("object_events", []):
            script, node = o.get("script"), (space, o["x"], o["z"])
            if isinstance(script, int) and bsplits.VISIBLE_ITEM_SCRIPT <= script < bsplits.HIDDEN_ITEM_SCRIPT:
                if o.get("hidden_flag") in flags:
                    out[flags[o["hidden_flag"]]].append((header, node))
            elif str(script).startswith("TRAINER_"):
                out[script].append((header, node))
        for b in ev.get("bg_events", []):
            if b.get("type") == bsplits.BG_HIDDEN_ITEM and isinstance(b.get("script"), int):
                key = flags["HIDDEN_ITEM_FLAGS_START"] + b["script"] - bsplits.HIDDEN_ITEM_SCRIPT
                out[key].append((header, (space, b["x"], b["z"])))
    return out


def _census(needs):
    return frozenset(needs.split(" and ")) if needs and needs not in ("foot", "unreached") else frozenset()


def _later(split, than):
    return split in SPLITS and than in SPLITS and SPLITS.index(split) > SPLITS.index(than)


def needs_of():
    """{pickup flag number, or trainer constant: the moves to show for it}.

    A player on a map has the moves its split gives (field_move_splits), and
    whatever the walk needs to get there at all. The item then needs the
    fewest further moves that reach it, found by putting them down one at a
    time, the last to be had first. Of all those in hand, a move is shown
    where being without it loses the item but not the map, or where being
    without it on that map alone loses the item. A key the walk cannot reach
    with every move in hand is left out."""
    walk, usable = Walk(), bsplits.field_move_splits()
    every = frozenset(bsplits.FIELD_MOVES)
    when = {m: SPLITS.index(usable[m]) if m in usable else len(SPLITS) for m in every}
    latest = sorted(every, key=lambda m: (-when[m], m))
    reach = functools.lru_cache(maxsize=None)(walk.reach)

    def further(where, had):
        """The fewest moves on top of `had` that reach any of these regions."""
        have = every
        for m in latest:
            if m not in had and where & reach(have - {m}):
                have -= {m}
        return have - had

    out = {}
    for key, places in _spots(walk).items():
        best = None
        for header, node in places:
            item, on_map = walk.beside(node), walk.regions_of[header]
            if not item & reach(every) or not on_map & reach(every):
                continue
            split = bsplits.map_split(header)[0]
            had = frozenset(m for m in every if split not in SPLITS or when[m] <= SPLITS.index(split))
            had |= further(on_map, had)
            more = further(item, had)
            have, show = had | more, set(more)
            for m in had:
                without = reach(have - {m})
                if not item & without and (on_map & without or not item & reach(have, (header, m))):
                    show.add(m)
            if best is None or len(show) < len(best):
                best = show
        if best is not None:
            out[key] = best
    return out


def _rows(root):
    """Every item as one row, with the moves it needs and the split it opens."""
    built, usable = alpha.build(root)["splits"], bsplits.field_move_splits()
    needs = needs_of()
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
