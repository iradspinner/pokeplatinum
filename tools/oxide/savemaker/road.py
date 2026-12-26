"""Walks a map from one end to the other in the running game, as a player who
dodges nobody would: along the shortest way, fighting whoever steps in.

The way is planned on the field model (balance/required.py) and planned again
after every battle or scene, around everybody where they stand now. So "she
cannot be passed" and "the way is open afterwards" are both seen, not worked out.
"""
import collections
import functools
import heapq
import itertools
import os
import re
import struct

from tools.oxide import maprender
from tools.oxide.balance import required, world
from tools.oxide.savemaker.play import STEP

# What stands in a way until it is dealt with, and what that takes: Team
# Galactic's doors open to an A press with their key in the bag.
OPENS = dict(required.OBSTACLES, OBJ_EVENT_GFX_GALACTIC_HQ_DOOR="galactic_key")
OTHER = {"up": "down", "down": "up", "left": "right", "right": "left"}


@functools.lru_cache(None)
def heights(header):
    """{tile: how high its ground lies}, from the plates of the map's own land
    data (src/overlay005/bdhc.c). A tile with a bridge over it has two."""
    out = collections.defaultdict(set)
    chunks, _ = maprender.chunks_of("MAP_HEADER_" + header, maprender.header_fields("MAP_HEADER_" + header))
    for row, col, number in chunks:
        with open(os.path.join(maprender.ROOT, f"res/field/maps/data/map_data_{number:03}.bin"), "rb") as f:
            data = f.read()
        at = 16 + sum(struct.unpack_from("<3I", data, 0))
        if data[at:at + 4] != b"BDHC":
            continue
        counts, at = struct.unpack_from("<4H", data, at + 4), at + 16
        parts = []
        for count, shape in zip(counts, ("<2i", "<3i", "<i", "<4H")):       # points, normals, constants, plates
            size = struct.calcsize(shape)
            parts.append([struct.unpack_from(shape, data, at + i * size) for i in range(count)])
            at += count * size
        points, normals, constants, plates = parts
        for a, b, n, d in plates:
            (x1, z1), (x2, z2), (nx, ny, nz) = points[a], points[b], normals[n]
            for tx in range(maprender.CHUNK):
                x = ((tx - 16) * 16 + 8) * 4096
                if not min(x1, x2) <= x <= max(x1, x2):
                    continue
                for tz in range(maprender.CHUNK):
                    z = ((tz - 16) * 16 + 8) * 4096
                    if min(z1, z2) <= z <= max(z1, z2) and ny:
                        out[col * 32 + tx, row * 32 + tz].add(round(-(nx * x / 4096 + nz * z / 4096 + constants[d][0]) / ny))
    return out


@functools.lru_cache(None)
def gears(room):
    """What the gears of a room of Sunyshore's gym shut at each of their four
    turns, [{tile}], and what a step on each button adds to the turn."""
    with open(os.path.join(maprender.ROOT, "src/overlay008/gym_features.c")) as f:
        code = f.read()
    regions = re.search(rf"sSunyshoreRoom{room}CollisionRegions\[\d+\] = \{{(.*?)\n\}};", code, re.S).group(1)
    regions = [tuple(map(int, re.findall(r"= (\d+)", line))) for line in regions.strip().splitlines()]
    shut = []
    for turn in range(4):
        numbers = re.search(rf"sSunyshoreRoom{room}State{turn}Collisions\[\] = \{{(.*?)\}}", code, re.S).group(1)
        shut.append({(x + i, z + j) for x, z, w, h in (regions[int(n)] for n in re.findall(r"\d+", numbers)) for i in range(w) for j in range(h)})
    name = f"sunyshore_city_gym_room_{room}"
    with open(os.path.join(maprender.ROOT, f"res/field/scripts/scripts_{name}.s")) as f:
        script = f.read()
    entries = re.findall(r"ScriptEntry (\w+)", script)
    kinds = {"0": 1, "NORMAL": 1, "1": 3, "REVERSE": 3, "2": 2, "DOUBLE": 2}
    buttons = {}
    for e in world.events(name.upper())["coord_events"]:
        kind = re.search(rf"^{entries[e['script'] - 1]}:\s+PressSunyshoreGymButton (?:SUNYSHORE_GYM_BUTTON_)?(\w+)", script, re.M).group(1)
        buttons[e["x"], e["z"]] = kinds[kind]
    return shut, buttons


def above(field, ground, warps, here, high, doors):
    """[(tile, height)] one step from a tile of that height, onto a door only
    where it is one of `doors`: the game lets nobody step 20 units up or down."""
    def kind(tile):
        return (field.tiles.attr(tile) or ("",))[0]

    near = list(field.steps(here))
    near += [(here[0] + dx, here[1] + dz) for dx, dz in world.DIRS.values() if (here[0] + dx, here[1] + dz) in doors]
    for there in near:
        on = ground.get(there) or {high}
        if abs(there[0] - here[0]) + abs(there[1] - here[1]) == 1 and there not in warps \
                and "ROCK_CLIMB" not in kind(there) + kind(here):
            on = {h for h in [min(on, key=lambda h: abs(h - high))] if abs(h - high) < 20}
        yield from ((there, h) for h in on)


def reach(field, start):
    """The tiles that can be walked to from a tile, a bridge told from the
    ground under it where the map has any; the model's own answer elsewhere."""
    ground = heights(field.header) if "DISTORTION" not in field.header else {}
    if not any(len(h) > 1 for h in ground.values()) or len(ground.get(start, ())) != 1:
        return field.reach({start})
    warps = {(w["x"], w["z"]) for w in world.events(field.header)["warp_events"]}
    first = start, next(iter(ground[start]))
    seen, line = {first}, [first]
    while line:
        for node in above(field, ground, warps, *line.pop(), warps):
            if node not in seen:
                seen.add(node)
                if node[0] not in warps:        # a door leads off the map
                    line.append(node)
    return {tile for tile, _ in seen}


class Road:
    def __init__(self, game, name, split):
        self.game, self.field = game, required.Field(name.upper(), split)
        self.events = world.events(name.upper())
        self.warps = {(w["x"], w["z"]) for w in self.events["warp_events"]}
        self.able = frozenset(self.field.can)
        self.shut = set()           # (tile, next tile, on a bridge or not) that would not let us pass
        self.under = None           # the tile of a bridge the player is known to stand under
        self.used = set()           # doors of gates already walked through
        self.trod = []           # spots that answer a step, already tried
        self.fights, self.scenes = [], 0

    def around(self):
        """Puts everybody where they are now into the model."""
        graphics = {(o["x"], o["z"]): OPENS.get(o["graphics_id"]) for o in self.events["object_events"]}
        partners = self.game.followers()
        # The game refuses to climb or surf with somebody walking behind.
        can = self.field.can = set(self.able) - ({"rock_climb", "surf"} if partners else set())
        self.field.objects = {(x, z): who for who, (x, z, _) in self.game.objects().items()
                              if who != 255 and who not in partners and not (graphics.get((x, z)) in can and graphics.get((x, z)) != "strength")}

    def kind(self, tile):
        return (self.field.tiles.attr(tile) or ("",))[0]

    def level(self, here, up, there):
        """Whether a step onto `there` is on a bridge or under it, or None when
        it would be off the bridge's side. The ends of a bridge lead onto it."""
        kind = self.kind(there)
        if kind == "BRIDGE_START":
            return True if up or "BRIDGE" not in self.kind(here) else None
        if "BRIDGE" not in kind:
            off = not up or self.kind(here) == "BRIDGE_START" or there in self.warps
            return False if off else None
        return up if up or self.ground_under(there) else None

    def ground_under(self, tile):
        """Whether there is ground to walk on under this tile of a bridge: only
        where the way passes below it, so from the side of the bridge."""
        for dx, dz in STEP.values():
            x, z = tile
            while "BRIDGE" in self.kind((x, z)) and self.kind((x, z)) != "BRIDGE_START":
                x, z = x + dx, z + dz
            if self.kind((x, z)) != "BRIDGE_START" and self.field.standable((x, z)):
                return True
        return False

    def climbs(self, goal):
        """The same as plan(), told a bridge from the ground under it by how
        high they lie: the game lets nobody step 20 units up or down."""
        ground = heights(self.field.header) if "DISTORTION" not in self.field.header else {}
        start = self.game.where()[1:]
        if len(ground.get(start, ())) < 1 or not any(len(h) > 1 for h in ground.values()):
            return None
        first = start, min(ground[start], key=lambda h: abs(h - self.game.height()))
        came, line = {first: None}, collections.deque([first])
        while line:
            node = line.popleft()
            here, high = node
            if here in goal and here != start:
                out, self.levels = [], []
                while came[node]:
                    out.append(node[0])
                    self.levels.append(("high", node[1]))
                    node = came[node]
                self.levels = [("high", node[1])] + self.levels[::-1]
                return out[::-1]
            for there, h in above(self.field, ground, self.warps, here, high, self.warps & goal):
                if (there, h) not in came and (here, there, ("high", high)) not in self.shut:
                    came[there, h] = node
                    line.append((there, h))
        return None

    def turns(self, goal):
        """The same as plan(), over the gears of Sunyshore's gym, which every
        button on the way turns."""
        shut, buttons = gears(int(self.field.header[-1]))
        first = self.game.where()[1:], self.game.gears()
        came, line = {first: None}, collections.deque([first])
        while line:
            node = line.popleft()
            here, turn = node
            if here in goal and here != first[0]:
                out = []
                while came[node]:
                    out.append(node[0])
                    node = came[node]
                self.levels = [False] * (len(out) + 1)
                return out[::-1]
            near = [(here[0] + dx, here[1] + dz) for dx, dz in STEP.values()]
            for there in [t for t in near if t in self.warps & goal] + list(self.field.steps(here)):
                node_on = there, (turn + buttons.get(there, 0)) % 4
                if there not in shut[turn] and node_on not in came and (here, there, False) not in self.shut:
                    came[node_on] = node
                    line.append(node_on)
        return None

    def plan(self, goal):
        """The tiles from here to the nearest tile of goal, or None. Found on
        the tile of a bridge and not walked there, the player is taken to
        stand on it, and once every way off is shut, under it."""
        if "SUNYSHORE_CITY_GYM_ROOM" in self.field.header:
            return self.turns(goal)
        way = self.climbs(goal)
        if way is not None:
            return way
        start = self.game.where()[1:]
        for up in (True, False) if "BRIDGE" in self.kind(start) and self.under != start else (False,):
            self.levels = []
            if not up and "BRIDGE" in self.kind(start) and self.under != start:
                self.under, self.shut = start, {s for s in self.shut if not s[2]}
            came, line = {(start, up): None}, collections.deque([(start, up)])
            while line:
                node = line.popleft()
                here, up = node
                if here in goal and here != start:
                    out = []
                    while came[node]:
                        out.append(node[0])
                        self.levels.append(node[1])
                        node = came[node]
                    self.levels = [node[1]] + self.levels[::-1]
                    return out[::-1]
                near = list(self.field.steps(here))
                near += [(here[0] + dx, here[1] + dz) for dx, dz in world.DIRS.values()
                         if (here[0] + dx, here[1] + dz) in self.warps & goal]
                for there in near:
                    level = self.level(here, up, there)
                    if level is not None and (there, level) not in came and (here, there, up) not in self.shut:
                        came[there, level] = node
                        line.append((there, level))
        return None

    def use(self):
        """Surf, a rock, a tree: A, and yes."""
        self.game.press("a", after=40)
        if self.game.free():
            return False
        return self.game.talk(12)

    def ride(self, want):
        """On or off the bicycle, which Y is set to. Nobody gets off it on the
        Cycling Road, whose gates let nobody through on foot."""
        if self.game.flag("FLAG_ON_CYCLING_ROAD"):
            return
        want = want or "CYCLING_ROAD" in self.field.header and "bike" in self.able
        if want != (self.game.cycling() is not None) and self.game.free():
            self.game.press("y", after=60)
            self.game.settle()

    def climb(self, way, there):
        """Up a mud slope or off a ramp: back for a run-up, on the bicycle, in
        its fast gear. Nobody can get on it in very tall grass."""
        dx, dz = STEP[way]
        top = there
        while self.kind(top).startswith("BIKE_SLOPE"):
            top = (top[0] + dx, top[1] + dz)
        back, tile = 0, self.game.where()[1:]
        while back < 5 and self.field.standable((tile[0] - dx, tile[1] - dz)) and self.kind((tile[0] - dx, tile[1] - dz)) != "VERY_TALL_GRASS":
            back, tile = back + 1, (tile[0] - dx, tile[1] - dz)
        self.game.walk((OTHER[way], back))
        self.ride(True)
        if self.game.cycling() == 0:
            self.game.press("b", after=20)
        if not self.game.free():
            return True
        self.game.press(way, hold=90)
        self.game.settle()
        up = (self.game.where()[2] - top[1]) * dz + (self.game.where()[1] - top[0]) * dx >= 0
        self.ride(False)
        return up or not self.game.free()

    def busy(self):
        """Something took over: a battle, a scene, a door or deep mud, which
        lets go after a few pushes of the pad."""
        if self.kind(self.game.where()[1:]).startswith("MUD_DEEP") and not self.game.battle():
            for i in range(20):
                self.game.press(("left", "right")[i % 2], hold=6, after=20)
                if self.game.free():
                    return
        won = self.game.fight()
        if won:
            self.fights.append(won)
            print(f"      {self.field.header}: {' + '.join(won)} beaten at {self.game.where()[1:]}", flush=True)
        else:
            self.scenes += 1

    def meet(self, who, counter=False, refuse=False):
        """Walks up to somebody, wherever they are now, and talks. `who` is
        their id in the map's events, without LOCALID_. `refuse` turns down
        whatever they ask."""
        local = [o["id"] for o in self.events["object_events"]].index("LOCALID_" + who)
        reach = (1, 2) if counter else (1,)
        for _ in range(8):
            there = self.game.objects().get(local)
            if there is None:
                return False
            beside = {(there[0] + n * dx, there[1] + n * dz): way for way, (dx, dz) in STEP.items() for n in reach}
            at = self.game.where()[1:]
            if at not in beside:
                if not self.travel(beside, limit=40):
                    return False
                continue
            self.game.step(OTHER[beside[at]])       # he is in the way, so this only turns
            if self.game.where()[1:] == at and (self.game.objects().get(local) or there)[:2] == there[:2]:     # not walked off meanwhile
                if refuse:
                    self.game.press("a", after=40)
                return self.game.talk(key="b" if refuse else "a") or True
        return False

    def tread(self):
        """Onto the next spot that answers a step, such as a mine's lift."""
        here = self.game.where()[1:]
        ways = {}
        for e in self.events["coord_events"]:
            spot = (e["x"], e["z"])
            if spot != here and self.trod.count((spot, len(self.fights))) < 3 and (way := self.plan({spot})):
                ways[spot] = way
        if not ways:
            return False
        spot = min(ways, key=lambda s: (self.trod.count((s, len(self.fights))), len(ways[s])))
        self.trod.append((spot, len(self.fights)))
        self.travel({spot}, limit=60)
        self.game.run(60)
        self.game.settle(900)           # a lift takes five seconds
        self.shut = set()
        return True

    def push(self, goal):
        """Pushes the first boulder in the way until the way is open, from the
        side that needs the fewest pushes. True if it moved."""
        ids = {i for i, o in enumerate(self.events["object_events"])
               if "strength" in self.able and required.OBSTACLES.get(o["graphics_id"]) == "strength"}
        boulders = {(x, z): who for who, (x, z, _) in self.game.objects().items() if who in ids}
        walls, goal = self.field.objects, set(goal)
        bare = {spot: who for spot, who in walls.items() if spot not in boulders}

        def opens(spot, stand):
            self.field.objects = {**bare, spot: "boulder"}
            try:
                return not goal.isdisjoint(self.field.reach({stand}))
            finally:
                self.field.objects = walls

        found = []
        here = self.game.where()[1:]
        for spot in boulders:
            if opens(spot, here):
                continue                # not this one's fault
            for step, (dx, dz) in STEP.items():
                stand = spot[0] - dx, spot[1] - dz
                way = [] if stand == here else self.plan({stand})
                for n in range(1, 41) if way is not None else ():       # Stark Mountain has a long corridor
                    to = spot[0] + n * dx, spot[1] + n * dz
                    if not self.field.standable(to) or to in walls:
                        break
                    if opens(to, (to[0] - dx, to[1] - dz)):
                        found.append((n, len(way), step, stand, boulders[spot]))
                        break
        if not found and not (found := self.several(goal, boulders, bare)):
            return False
        times, _, step, stand, who = min(found)
        if self.game.where()[1:] != stand and not self.travel({stand}, limit=60):
            return False
        self.ride(False)
        first, stuck = self.game.objects()[who][:2], 0
        self.game.step(step)            # it is in the way, so this only turns, or pushes once Strength was used here
        self.game.run(60)
        if self.game.objects()[who][:2] != first:
            times -= 1
        elif self.game.free():
            self.use()                  # asked once a map, and nothing after that
        while stuck < 3 and times:
            was = self.game.objects()[who][:2]
            self.game.repel()
            self.game.step(step)
            self.game.run(60)
            self.game.settle()
            if not self.game.free():
                return True             # a battle; the walk goes on after it
            if self.game.objects()[who][:2] == was:
                stuck += 1              # it may still have been rolling from the last push
            else:
                stuck, times = 0, times - 1
        self.around()
        return self.game.objects()[who][:2] != first

    def several(self, goal, boulders, bare, tries=1500):
        """The first pushes, as push() lists them, where more than one boulder
        has to move or none is alone in the way: fewest boulders moved first,
        then fewest pushes."""
        walls, steps = self.field.objects, [(name, dx, dz) for name, (dx, dz) in STEP.items()]
        start, count = tuple(sorted((who, spot) for spot, who in boulders.items())), itertools.count()
        line, seen = [(0, 0, next(count), start, self.game.where()[1:], ())], set()
        try:
            while line and tries:
                _, pushes, _, state, here, done = heapq.heappop(line)
                spots = {spot: who for who, spot in state}
                self.field.objects = {**bare, **spots}
                room = self.field.reach({here})
                if (state, min(room)) in seen:
                    continue
                seen.add((state, min(room)))
                tries -= 1
                if not goal.isdisjoint(room):
                    if not done:
                        break               # the boulders were never in the way
                    who, stand, step = done[0]
                    times = next((n for n, (w, _, d) in enumerate(done) if (w, d) != (who, step)), len(done))
                    return [(times, 0, step, stand, who)]
                for (x, z), who in spots.items():
                    for step, dx, dz in steps:
                        stand, to = (x - dx, z - dz), (x + dx, z + dz)
                        if stand in room and self.field.standable(to) and to not in self.field.objects:
                            moved = tuple((w, to if w == who else spot) for w, spot in state)
                            heapq.heappush(line, (len({w for w, a in moved if (w, a) not in start}), pushes + 1,
                                                  next(count), moved, (x, z), (*done, (who, stand, step))))
        finally:
            self.field.objects = walls
        return []

    def leave(self, doors):
        """Off this map by one of the doors. A mat needs a push the right way."""
        home = self.game.where()[0]
        self.travel(doors)
        mat = self.kind(self.game.where()[1:]).rpartition("_")[2]       # WARP_WEST and the like say which way
        for way in sorted(("down", "up", "left", "right"), key=lambda w: w != {"WEST": "left", "EAST": "right", "NORTH": "up"}.get(mat)):
            if self.game.where()[0] == home and self.game.where()[1:] not in doors:
                self.travel(doors)          # the last push only walked off the mat
            if self.game.where()[0] != home:
                break
            if self.game.where()[1:] not in doors:
                return False                    # pushing here would leave by the door just come in by
            self.game.step(way)
            self.game.run(60)
            self.game.listen()                  # a door that refuses says why
            self.game.settle()
        self.game.settle()
        return self.game.where()[0] != home

    def out_and_back(self, doors):
        """Off the map the way in and onto it again, which puts everybody back."""
        home, back = self.game.where()[0], {"up": "down", "down": "up", "left": "right", "right": "left"}
        if not self.leave(doors):
            return False
        facing = self.game.objects()[255][2]
        facing = {"north": "up", "south": "down", "west": "left", "east": "right"}[facing]
        for way in [facing] * 8 + [back[facing]] * 12:      # far enough for the map to be put away
            self.game.step(way)
            if way != facing and self.game.where()[0] == home:
                break
        self.game.settle()
        self.shut = set()
        return self.game.where()[0] == home

    def through(self):
        """Through a building with two doors onto this map, such as a gate,
        when that is the only way on. True once out of the other door."""
        name = self.field.header
        for doors in self.field.links():
            if doors & self.used or self.plan(doors) is None:
                continue
            self.used |= doors
            home = self.game.where()[0]
            inside = {(w["x"], w["z"]): w["dest_header_id"].replace("MAP_HEADER_", "") for w in self.events["warp_events"]}
            gate = inside[next(iter(doors))]
            if not self.leave(doors):
                return False
            came = self.game.where()[1:]
            out = {(w["x"], w["z"]) for w in world.events(gate)["warp_events"]
                   if w["dest_header_id"].endswith("_" + name) or w["dest_header_id"] == name}
            out = {w for w in out if abs(w[0] - came[0]) + abs(w[1] - came[1]) > 3}
            return Road(self.game, gate, self.field.split).leave(out) and self.game.where()[0] == home
        return False

    def travel(self, goal, limit=900):
        """Walks to any tile of goal. True on arrival, or once a door or a
        border has led off the map from beside one."""
        self.tried = set()
        goal, home, patience, been = set(goal), self.game.where()[0], 2, collections.Counter()
        for _ in range(limit):
            if not self.game.free():
                self.busy()
            here = self.game.where()
            if here[1:] in goal or here[0] != home:
                return True
            been[here] += 1
            if been[here] > 20:
                return False            # round and round, as on a gym's ice
            self.around()
            way = self.plan(goal)
            if way is None and (self.push(goal) or self.tread() or self.through()):
                continue
            if way is None and self.shut and patience:
                self.shut, patience = set(), patience - 1       # somebody may only have been passing
                self.game.run(60)
                continue
            if way is None:
                return False
            for n, there in enumerate(way):
                at, up = self.game.where()[1:], self.levels[n]
                step = next(w for w, (dx, dz) in STEP.items() if (there[0] - at[0]) * dx + (there[1] - at[1]) * dz > 0
                            and (dx == 0) == (there[0] == at[0]))
                self.game.repel()
                kind = self.kind(there)
                far = abs(there[0] - at[0]) + abs(there[1] - at[1]) > 2         # over a ramp
                if far or kind.startswith("BIKE_SLOPE") and step == "up":
                    if not self.climb(step, there):
                        self.shut.add((at, there, up))
                    break
                self.ride(kind in required.BIKE and not kind.startswith("BIKE_SLOPE"))
                if self.game.step(step, run=True):
                    if self.game.where()[1:] == there and not self.levels[n + 1]:
                        self.under = there
                    if not self.game.free() or self.game.where()[1:] != there:
                        break
                    continue
                if self.game.free() and (not self.use() or (at, there) in self.tried):
                    self.shut.add((at, there, up))          # nothing to use, or it was used and the way is still shut
                self.tried.add((at, there))
                break
        return False
