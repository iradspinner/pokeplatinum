"""The whole game walked as one map: which field moves an item needs.

splits.item_reach floods each map from every door and edge it has, so an
item whose own door is itself across water counted as walked to: Floaroma
Meadow's Leaf Stone from Gardenia's split, though the way in is by Surf
(found on 2026-12-22 for the Tables tab's items, encounters/areaitems.py).
This walks every map at once, from the player's front door, through every
warp. The census takes its later splits from here (Ian, 2026-12-22), and the
Tables tab the moves it shows.

The walk knows nothing of the story: but for Cycling Road's gates, a guard is
not a wall to it. A place it cannot enter (Iron Island, whose boat is not a
script's warp) keeps the census's own reading.
"""
import collections
import functools
import json
import os
import re
import sys

from . import data, gates
from . import splits as bsplits

SPLITS = list(bsplits.SPLITS)
START = ("TWINLEAF_TOWN", 0)            # the warp the walk begins at: the player's front door
# Cycling Road's two gates turn back a player who is not on the Bicycle
# (CheckPlayerOnBike in their scripts), so their floors take it to cross.
BIKE_GATES = ("ROUTE_206_CYCLING_ROAD_NORTH_GATE", "ROUTE_206_CYCLING_ROAD_SOUTH_GATE")
_WARP_CMD = re.compile(r"^\s*Warp MAP_HEADER_(\w+), (\d+), (\d+),", re.M)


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


def _soil(ev):
    """[(patch number, x, z)] of a map's Berry soil: the object's one datum is
    its place in berry_init.h's list, which says what grows there. With no
    datum it is the first."""
    return [((o.get("data") or [0])[0], o["x"], o["z"]) for o in ev.get("object_events", [])
            if o.get("graphics_id") == "OBJ_EVENT_GFX_BERRY_SOIL"]


@functools.lru_cache(maxsize=None)
def soil_spots():
    """{("soil", patch number): [map]} for every Berry tree on a map."""
    out = collections.defaultdict(list)
    for header in bsplits.headers():
        for patch, _x, _z in _soil(_events(header) or {}):
            out[("soil", patch)].append(header)
    return out


def _spots(walk):
    """{pickup flag number, trainer constant, or ("soil", patch number):
    [(map, node)]}."""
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
        for patch, x, z in _soil(ev):
            out[("soil", patch)].append((header, (space, x, z)))
    return out


@functools.lru_cache(maxsize=None)
def needs_of():
    """{pickup flag number, trainer constant, or ("soil", patch number): the
    moves to show for it}.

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
