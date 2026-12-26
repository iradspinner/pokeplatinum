"""One unbroken run: a cartridge nobody has played, from the title screen to
the Hall of Fame, saved and loaded again at every badge.

    python3 -m tools.oxide.savemaker.journey [--saves folder] [--from stop] [--to stop]

Every other check starts from a made save, so it trusts the story replay
(story.py) for the flags. This one does not. The test player plays the
opening, then walks story.PATH on foot, map by map, in one save that only the
game has written. The replay is used as a guide and never as a source: before
each act it is given the running game's own flags, variables, badges and bag,
and asked which person or tile would move the story on from there.

The player's team is swapped for one that wins everything once the first
battle is over, since the battles have checks of their own. Where the walker
cannot solve a way through (a sliding floor, a lift), it is put down past it
and the run says so: that is a gap in the walk, listed as "carried", and not
in the save. After each stop the fights the story asks for must be recorded
as won, and the save must load again. `--saves` keeps the save of every stop,
and `--from` goes on from one of them.
"""
import argparse
import collections
import functools
import heapq
import os
import re
import struct
import sys
import time

from tools.oxide.balance import required, splits, world
from tools.oxide.encounters import savefile
from tools.oxide.savemaker import layout, places, road, story
from tools.oxide.savemaker import save as writer
from tools.oxide.savemaker.make import STRONG
from tools.oxide.savemaker.play import STEP, Game, symbol
from tools.oxide.savemaker.road import OTHER, Road

HEADER = "MAP_HEADER_"
FIELD_MOVES = {"rock_smash": "BADGE_ID_COAL", "cut": "BADGE_ID_FOREST", "surf": "BADGE_ID_RELIC", "strength": "BADGE_ID_MINE",
               "rock_climb": "BADGE_ID_ICICLE", "waterfall": "BADGE_ID_BEACON"}
NO_ANIMATIONS = 1 << 7
SAVE_ROW = 4            # START_MENU_OPTION_SAVE, src/start_menu.c
TRIES = 3               # how often one person or tile is tried in one visit


def names():
    with open("generated/map_headers.txt", encoding="utf-8") as f:
        return [line.strip()[len(HEADER):] for line in f]


class Oracle(story.World):
    """The story replay, given the running game's state before each question."""
    asking, left, wanted, wins = False, None, (), False

    def take(self, game):
        lay, ram = game.lay, game.ram()
        raw = ram.bytes(game._at(writer.VARS, 0), 2 * lay["num_vars"] + lay["num_flags"] // 8)
        start = self.values["VARS_START"]
        self.vars = collections.defaultdict(int, {start + i: v for i, v in enumerate(struct.unpack_from(f"<{lay['num_vars']}H", raw)) if v})
        bits = raw[2 * lay["num_vars"]:]
        self.flags = {8 * i + b for i, byte in enumerate(bits) if byte for b in range(8) if byte >> b & 1}
        mask = ram.bytes(game._at(writer.PLAYER, layout.offsets()["PlayerSave.info.badgeMask"]), 1)[0]
        self.badges = {b for b in range(8) if mask >> b & 1}
        bag = ram.bytes(game._at(writer.BAG, 0), layout.offsets()["Bag.registeredItem"])
        self.items = collections.Counter()
        for item, count in struct.iter_unpack("<HH", bag):
            if item and count:
                self.items[item] += count
        self.map = HEADER + game.header().upper()

    def arrive(self, header):
        if self.asking and self.left is None:
            self.left = self.state()            # what the map ahead does by itself is not this script's doing
        super().arrive(header)

    def _command(self, c, n, v, a):
        super()._command(c, n, v, a)
        if c == "PlayBoatCutscene":
            self.arrive(self.index.consts.name("header", v("mapID")))

    def ask(self, number, at):
        """(what a script would change, the map it would end on), changing
        nothing. `wins` then says whether it would record a win that is wanted."""
        kept = self.flags, self.vars, self.items, self.badges, self.map, self.previous, self.at, self.compare
        self.flags, self.vars, self.items, self.badges = set(self.flags), self.vars.copy(), self.items.copy(), set(self.badges)
        fought, before, self.at, self.asking, self.left = len(self.battles), self.state(), at, True, None
        owed, self.wins = [m for m in self.wanted if not self.shows(m)], False
        try:
            self.run_id(number, self.map)
            changed = [i for i, (a, b) in enumerate(zip(before, self.left or self.state())) if a != b]
            self.wins = any(self.shows(m) for m in owed)
            return changed + ["battle"] * (len(self.battles) > fought), self.map
        finally:
            self.asking = False
            self.flags, self.vars, self.items, self.badges, self.map, self.previous, self.at, self.compare = kept


class TurnedBack(Exception):
    """The same scene put the player back in the same place twice."""


class Walk(Road):
    """A Road that notices when somebody keeps sending the player back."""

    def __init__(self, game, name, split, can):
        super().__init__(game, name, split)
        self.able, self.field.can, self.sent = frozenset(can), set(can), collections.Counter()

    def busy(self):
        if self.game.in_mud():
            self.game.settle()
            return                              # held, and not sent back
        fights = len(self.fights)
        super().busy()
        if len(self.fights) == fights and self.game.free() and "SUNYSHORE_CITY_GYM_ROOM" not in self.field.header:     # its buttons
            self.sent[self.game.where()] += 1
            if self.sent[self.game.where()] > 1:
                raise TurnedBack


@functools.lru_cache(None)
def lift(name):
    """Where a lift takes whoever steps in: [(map, tile)] of the warps in its
    script, for a room that has nobody and nothing in it."""
    if "ELEVATOR" not in name or world.events(name)["object_events"]:
        return []
    with open(f"res/field/scripts/scripts_{name.lower()}.s", encoding="utf-8") as f:
        script = f.read()
    return [] if "Menu" in script else [(on, (int(x), int(z))) for on, x, z in re.findall(r"Warp MAP_HEADER_(\w+), (\d+), (\d+)", script)]


class Journey:
    def __init__(self, saves=None):
        self.saves, self.names, self.oracle = saves, names(), Oracle()
        self.game, self.found, self.carried, self.shut = None, [], [], collections.Counter()
        self.split, self.reaches, self.begun = "Roark", {}, time.time()
        self.team, self.corks, self.set_down = [], collections.Counter(), set()

    def say(self, text, held=True):
        self.found.append((text, held))
        print(f"{time.time() - self.begun:6.0f}s {'' if held else 'FAIL '}{text}", flush=True)

    # -- the opening
    def start(self):
        """The title screen, Rowan's words and both names, to the bedroom."""
        self.game = game = Game(None)
        for key in ("start", "a", "start", "a"):
            game.run(300)
            game.press(key)
        for i in range(400):
            game.listen()
            if game.free():
                break
            if game.said("NO INFO NEEDED") and not game.said("widely inhabited"):
                game.press("down", after=20)            # past the two lessons, to NO INFO NEEDED
                game.press("down", after=20)
            if i % 4 == 3 and game.said("widely inhabited") and not game.said("live alongside"):
                game.touch(128, 100, after=200)         # the button of his Poke Ball
            game.press("a", after=80)
        self.say(f"a new game reaches {game.header()} after {i} presses", game.free())
        at = game._at(writer.PLAYER, layout.offsets()["PlayerSave.options"])
        game.emu.memory.write_short(at, writer.OPTIONS | NO_ANIMATIONS)

    def arm(self):
        """The team that wins everything, in the place of the player's own, and
        from then on its health and its moves made whole."""
        game = self.game
        at, ram = game._at(writer.PARTY, 0), game.ram()
        held = ram.get(at + 4, "I")
        if not held or not game.free():
            return
        if not self.team:
            info, o = game._at(writer.PLAYER, 0), layout.offsets()
            code = {v: k for k, v in writer.charmap().items()}
            raw = struct.unpack("<8H", ram.bytes(info + o["PlayerSave.info.name"], 16))
            name = "".join(code.get(c, "") for c in raw[:raw.index(0xFFFF)])
            trainer = {"id": ram.get(info + o["PlayerSave.info.id"], "I"), "name": name, "gender": 0, "met": 16}
            self.team = [writer.pokemon(m, 100, trainer, i, moves, ability=ability, pp=60)
                         for i, (m, moves, ability) in enumerate(STRONG)]
            self.say("the test team takes the place of the player's own")
        self.poke(at + 8, b"".join(self.team))
        game.emu.memory.write_long(at + 4, max(held, len(self.team)))
        if game.count("ITEM_BICYCLE"):              # on the Y button, where Road.ride looks for it
            game.emu.memory.write_long(game._at(writer.BAG, layout.offsets()["Bag.registeredItem"]),
                                       savefile._tables()["items"].index("ITEM_BICYCLE"))

    def poke(self, at, raw):
        raw += bytes(-len(raw) % 4)
        for i, (word,) in enumerate(struct.iter_unpack("<I", raw)):
            self.game.emu.memory.write_long(at + 4 * i, word)

    # -- the map as the player finds it now
    def able(self):
        has = {move for move, badge in FIELD_MOVES.items() if self.oracle.values[badge] in self.oracle.badges}
        return has | {what for what, item in (("bike", "ITEM_BICYCLE"), ("galactic_key", "ITEM_GALACTIC_KEY")) if self.game.count(item)}

    def field(self, name):
        """The field model of a map, with everybody the flags leave there. On
        the player's own map whoever has stepped aside, as the League's door
        guard does, stands where they are; a trainer who walked up is put back,
        for corked() to see."""
        field = required.Field(name, self.split, self.can)
        now = self.game.objects() if name == self.names[self.game.where()[0]] else {}
        field.objects = {tuple(now[i][:2]) if i in now and o["trainer_type"] == "TRAINER_TYPE_NONE" else (o["x"], o["z"]): o
                         for i, o in enumerate(world.events(name)["object_events"])
                         if not self.oracle.hidden(o) and "WANDER" not in o["movement_type"]
                         and road.OPENS.get(o["graphics_id"], "none") not in self.can}
        return field

    def road(self):
        return Walk(self.game, self.game.header().upper(), self.split, self.can)

    # -- from map to map
    def ways(self, name, tile):
        """[(next map, tile there, how)] from a tile: doors, borders, and
        people who take the player somewhere."""
        field = self.field(name)
        key = name, tile, frozenset(field.objects), frozenset(self.can)
        if key not in self.reaches:
            reach, out = road.reach(field, tile), []
            for i, w in enumerate(world.events(name)["warp_events"]):
                there = w["dest_header_id"][len(HEADER):]
                if (w["x"], w["z"]) in reach and there in self.names and there != "DYNAMIC":
                    doors = world.events(there)["warp_events"]
                    if int(w["dest_warp_id"]) < len(doors):
                        d = doors[int(w["dest_warp_id"])]
                        out.append((there, (d["x"], d["z"]), ("door", (w["x"], w["z"]))))
                        out += [(on, spot, ("door", (w["x"], w["z"]))) for on, spot in lift(there) if on != name]
            if field.tiles.overworld:
                parts = collections.defaultdict(list)       # a border may lead to a ledge with no way on
                for x, z in sorted(reach):
                    for way, (dx, dz) in STEP.items():
                        near = x + dx, z + dz
                        there = field.tiles.owner(near)
                        if there and there != name and self.field(there).standable(near):
                            on = self.field(there).reach({near})
                            if not any(near in part and first in on for first, part in parts[there, way]):
                                parts[there, way].append((near, on))
                                out.append((there, near, ("border", way, near)))
            self.reaches[key] = out
        return self.reaches[key]

    def rides(self, name):
        """Sailors and the like: the same three, from what their words lead to."""
        out, kept = [], self.oracle.map
        self.oracle.map = HEADER + name
        for i, o in enumerate(world.events(name)["object_events"]):
            if isinstance(o["script"], int) and 0 < o["script"] < 2000 and not self.oracle.hidden(o):
                there = self.oracle.ask(o["script"], (o["x"], o["z"] + 1))[1][len(HEADER):]
                if there != name:
                    out.append((there, None, ("ride", i)))
        self.oracle.map = kept
        return out

    @staticmethod
    def house(name):
        """Whether every door of a map leads back to one spot of one other map.
        A cave floor may have all its doors on the floor above and be the way on."""
        doors = world.events(name)["warp_events"]
        if len({w["dest_header_id"] for w in doors}) != 1 or splits.headers()[name]["mapMatrixID"].endswith("_000"):
            return False
        above = doors[0]["dest_header_id"][len(HEADER):]
        out = world.events(above)["warp_events"] if above in splits.headers() else []
        spots = [(out[int(w["dest_warp_id"])]["x"], out[int(w["dest_warp_id"])]["z"]) for w in doors if int(w["dest_warp_id"]) < len(out)]
        return all(abs(x - spots[0][0]) + abs(z - spots[0][1]) <= 3 for x, z in spots)

    def route(self, target, spot=None):
        """The first leg of the shortest way to a map, or to the part of it
        that a spot lies on, or None."""
        here = self.game.where()
        name = self.names[here[0]]
        line, seen, n = [(0, 0, name, here[1:], None)], set(), 0
        while line:
            cost, _, name, tile, first = heapq.heappop(line)
            if name == target and (spot is None or spot in road.reach(self.field(name), tile)):
                return first
            if (name, tile) in seen or len(seen) > 600:
                continue
            seen.add((name, tile))
            for there, on, how in self.ways(name, tile) + self.rides(name):
                if self.shut[name, how] >= 2:
                    continue
                if on is None:
                    doors = world.events(there)["warp_events"]
                    on = (doors[0]["x"], doors[0]["z"]) if doors else (0, 0)
                if there != target and self.house(there):
                    continue
                n += 1
                far = 0 if how[0] == "ride" else abs(tile[0] - on[0]) + abs(tile[1] - on[1]) if how[0] == "border" else \
                    abs(tile[0] - how[1][0]) + abs(tile[1] - how[1][1])
                heapq.heappush(line, (cost + far + 20 + 200 * self.shut[name, how], n, there, on, first or (name, there, how)))
        return None

    def leg(self, name, there, how):
        """Plays one leg. True once on another map."""
        game, road = self.game, self.road()
        home, (kind, what, *part) = game.where()[0], how
        if kind == "door" and there == name:            # a pad that throws the player across the same floor
            doors = world.events(name)["warp_events"]
            out = next(doors[int(w["dest_warp_id"])] for w in doors if (w["x"], w["z"]) == what)
            out = out["x"], out["z"]
            road.travel({what, out})
            self.settle()
            return sum(abs(a - b) for a, b in zip(game.where()[1:], out)) <= 2
        if kind == "door":
            return road.leave({what})
        if kind == "ride":
            self.see(road, world.events(name)["object_events"][what]["id"].replace("LOCALID_", ""))
            self.settle()
            return game.where()[0] != home
        dx, dz = STEP[what]
        beyond = self.field(there)
        edge = {t for t in road.field.tiles if road.field.standable(t) and road.field.tiles.owner((t[0] + dx, t[1] + dz)) == there
                and part[0] in beyond.reach({(t[0] + dx, t[1] + dz)})}
        for _ in range(4):
            if game.where()[1:] not in edge and not road.travel(edge):
                return False
            if game.where()[0] != home:
                return True
            if game.where()[1:] in edge:
                game.repel()
                game.step(what)
                game.run(20)
                if game.free() and game.where()[0] == home:
                    road.use()                  # the sea begins on the next map
                self.settle()
            if game.where()[0] != home:
                return True
            edge -= {game.where()[1:]}
        return False

    def settle(self):
        """Lets a scene or a battle play out, then arms the player."""
        game = self.game
        for _ in range(6):
            if game.free():
                game.run(30)
                if game.free():
                    break
            game.fight()
            if not game.free():
                game.talk(30, key="b", shots=False)
        if not game.free():
            self.say(f"never let go on {game.header()}: {' / '.join(game.heard[-3:])}", False)
            raise RuntimeError("the run is stuck")
        self.oracle.take(game)
        self.can = self.able()
        self.arm()
        if game.hurt:
            self.say(f"the game's memory is damaged: {game.hurt}", False)
            raise RuntimeError("memory damaged")

    def go(self, target, carry=False):
        """To a map of the story, whatever lies between. Without `carry` it
        says False when there is no way there now."""
        for n in range(80):
            self.settle()
            if self.names[self.game.where()[0]] == target:
                return True
            leg = self.route(target)
            if leg is None and self.fetch():
                continue
            if leg is None:
                break
            before = self.game.where()
            try:
                through = self.leg(*leg)
            except TurnedBack:
                through = False
            if through and leg[1] == target:
                self.settle()               # a lift is a place of the story, and has carried the player on by now
                return True
            if not through:
                self.settle()
                if self.names[self.game.where()[0]] == target:
                    return True
                if self.game.where()[0] == before[0]:
                    if self.corked(leg):
                        continue
                    self.shut[leg[0], leg[2]] += 1
                    if "_GYM" in leg[0]:        # the puzzle is in the way out as well
                        self.carry(leg[1], out_of=leg[0])
                        continue
                    print(f"        {leg[0]} at {self.game.where()[1:]}: no way by {leg[2]} to {leg[1]}", flush=True)
                    self.act()                  # somebody here may have to be seen first
        self.shut.clear()
        return carry and self.carry(target)

    def fetch(self):
        """The Galactic Key, once the way on through the headquarters needs it.
        True once it is in the bag."""
        spot = 21, 4            # beside it on B2F, which only the back rooms lead to
        if not self.names[self.game.where()[0]].startswith("GALACTIC_HQ") or "galactic_key" in self.can:
            return False
        for _ in range(12):
            name, here = self.names[self.game.where()[0]], self.game.where()[1:]
            if name == "GALACTIC_HQ_B2F" and spot in road.reach(self.field(name), here):
                self.see(self.road(), "ITEM_GALACTIC_KEY")
                self.settle()
                self.can = self.able()
                self.say("took the Galactic Key", "galactic_key" in self.can)
                return "galactic_key" in self.can
            leg = self.route("GALACTIC_HQ_B2F", spot)
            if leg is None or not self.leg(*leg):
                print(f"        no way to the Galactic Key from {name} at {here}: {leg}", flush=True)
                return False
            self.settle()
        return False

    def corked(self, leg):
        """After a way that is open while everybody stands at home: a trainer
        who walked up to the player may fill it until the map is entered again.
        Leaves by another way if so, notes it, and says whether that worked."""
        name, here = leg[0], self.game.where()[1:]
        people = world.events(name)["object_events"]
        moved = {tuple(at[:2]): people[i]["id"] for i, at in self.game.objects().items()
                 if i < len(people) and people[i]["trainer_type"] != "TRAINER_TYPE_NONE"
                 and "WALK" not in people[i]["movement_type"] and at[:2] != (people[i]["x"], people[i]["z"])}
        close = [t for t in moved if abs(t[0] - here[0]) + abs(t[1] - here[1]) <= 2]
        if not close or self.corks[name] > 1:
            return False
        for there, _, how in self.ways(name, here):
            if how != leg[2] and how[0] != "ride" and self.leg(name, there, how):
                self.corks[name] += 1
                self.say(f"{name.lower()}: {moved[close[0]]} fills the way {leg[2]} from {close[0]} after the battle,"
                         " until the map is left", False)
                return True
        return False

    def carry(self, target, out_of=None):
        """Puts the player down on a map the walker cannot get to, by way of a
        save, and notes it."""
        at = self.game.header()
        field, starts = places.Visit(target.lower(), self.split, "").starts()
        starts = [((w["x"], w["z"] + 1), "down") for w in world.events(target)["warp_events"]
                  if out_of and w["dest_header_id"] == HEADER + out_of] + starts
        (x, z), way = starts[0]
        self.carried.append((at, target.lower()))
        self.say(f"carried from {at} {self.game.where()[1:]} to {target.lower()} {(x, z)}")
        self.save()
        self.open(self.moved(self.export(), target, x, z, way))
        return True

    def save(self):
        """Saves by the start menu, which opens on the row last used: SAVE,
        whatever rows the player has by now."""
        game = self.game
        field = game.ram().get(symbol("sFieldSystem"), "I")
        game.emu.memory.write_long(field + layout.offsets()["FieldSystem.menuCursorPos"], SAVE_ROW)
        game.save(rows=0)

    def export(self):
        path = os.path.join(self.game.folder, "kept.sav")
        self.game.emu.backup.export_file(path)
        with open(path, "rb") as f:
            return f.read()

    def moved(self, data, name, x, z, way):
        """The same save, standing somewhere else."""
        data, block = bytearray(data), savefile.blocks(data)[savefile.BLOCK_NORMAL]
        entry, _ = layout.entries()
        start, o = block["start"] + entry[writer.FIELD][1], layout.offsets()
        spot = struct.pack("<iiiii", self.names.index(name), -1, x, z, {"up": 0, "down": 1, "left": 2, "right": 3}[way])
        for which in ("player", "entrance", "previous", "special", "exit"):
            at = start + o["FieldOverworldState." + which]
            data[at:at + len(spot)] = spot
        flag = self.oracle.values["FLAG_COMMUNICATION_CLUB_ACCESSIBLE"]
        at = block["start"] + entry[writer.VARS][1] + 2 * savefile._vars_layout()["num_vars"] + flag // 8
        self.club = data[at] >> flag % 8 & 1
        data[at] |= 1 << flag % 8
        struct.pack_into("<H", data, block["at"] + 18, savefile.crc16(bytes(data[block["start"]:block["at"]])))
        return bytes(data)

    def open(self, data):
        if self.game:
            self.game.load(data)
        else:
            self.game = Game(data)
        self.game.boot()
        if not getattr(self, "club", 1):        # only a way to be put down; the game sets it with the credits
            flag = self.oracle.values["FLAG_COMMUNICATION_CLUB_ACCESSIBLE"]
            at = self.game._at(writer.VARS, 2 * self.game.lay["num_vars"] + flag // 8)
            memory = self.game.emu.memory.unsigned
            memory[at] = memory.read_byte(at) & ~(1 << flag % 8)
        self.club = 1
        self.settle()

    # -- what there is to do on a map
    def candidates(self):
        """{who: (tiles to act from, what it would change)} for whatever moves
        the story on from the state the game is in now."""
        name, out = self.names[self.game.where()[0]], {}
        events, there = world.events(name), self.game.objects()
        for i, e in enumerate(events["coord_events"]):
            if self.oracle.vars[self.oracle.number_of(e["var"])] != int(e["value"]):
                continue
            spots = [(int(e["x"]) + a, int(e["z"]) + b) for a in range(int(e["width"])) for b in range(int(e["length"]))]
            change, end = self.oracle.ask(int(e["script"]), spots[0])
            if change or end != HEADER + name:
                out["tile", i] = set(spots), change
        for i, o in enumerate(events["object_events"]):
            if i in there and isinstance(o["script"], int) and 0 < o["script"] < 2000:
                x, z = there[i][:2]
                change, _ = self.oracle.ask(o["script"], (x, z + 1))
                if change:
                    out["who", i] = {(x + n * dx, z + n * dz) for dx, dz in STEP.values() for n in (1, 2)}, change
        for i, b in enumerate(events["bg_events"]):
            if isinstance(b["script"], int) and 0 < b["script"] < 2000 and str(b["type"]) != places.HIDDEN_ITEM:
                change, _ = self.oracle.ask(b["script"], (b["x"], b["z"] + 1))
                if change:
                    out["sign", i] = {(b["x"] + dx, b["z"] + dz) for dx, dz in STEP.values()}, change
        return out

    def act(self):
        """Everything on this map that moves the story on, nearest first."""
        game, home, tried = self.game, self.game.where()[0], collections.Counter()
        for _ in range(40):
            self.settle()
            if game.where()[0] != home:
                return
            left = self.candidates()
            todo = {k: v for k, v in left.items() if tried[k] < TRIES}
            if not todo:
                if self.beside(left):
                    tried.clear()
                    continue
                return
            road = self.road()
            road.around()
            at = game.where()[1:]
            near = next((k for k, (tiles, _) in todo.items() if at in tiles and k[0] != "tile"), None)
            way = near is None and road.plan(set().union(*(tiles for tiles, _ in todo.values())))
            if near is None and not way:
                if self.beside(left):
                    tried.clear()
                    continue
                return
            pick = near or next(k for k, (tiles, _) in todo.items() if way[-1] in tiles)
            tried[pick] += 1
            heard, before, event = len(game.heard), self.oracle.state(), world.events(self.names[home])
            try:
                self.do(road, event, pick, todo[pick][0])
            except TurnedBack:
                tried[pick] = TRIES
            self.settle()
            print(f"        {self.names[home].lower()}: {self.called(event, pick)}, "
                  f"{'moved the story on' if self.oracle.state() != before else 'nothing changed: ' + ' / '.join(game.heard[heard:])[-200:]}", flush=True)

    def beside(self, todo):
        """Past the puzzle in front of a gym's leader, whom the walker sees and
        cannot reach: the save is made and loaded with the player next to them.
        Noted, as every carry is."""
        game, there = self.game, self.game.objects()
        name = self.names[game.where()[0]]
        people, field = world.events(name)["object_events"], self.field(name)
        for kind, i in todo:
            if kind != "who" or (name, i) in self.set_down:
                continue
            x, z = there[i][:2]
            self.oracle.ask(people[i]["script"], (x, z + 1))
            faces = {"north": "up", "south": "down", "west": "left", "east": "right"}[there[i][2]]
            spots = [((x + dx, z + dz), OTHER[way]) for way, (dx, dz) in sorted(STEP.items(), key=lambda s: s[0] != faces)
                     if field.standable((x + dx, z + dz))]
            if self.oracle.wins and spots:
                (spot, way), who = spots[0], self.called(world.events(name), (kind, i))
                self.set_down.add((name, i))
                self.carried.append((name.lower(), who))
                self.say(f"carried over the puzzle of {name.lower()}, from {game.where()[1:]} to {who} at {spot}")
                self.save()
                self.open(self.moved(self.export(), name, *spot, way))
                game.lift(i)
                return True
        return False

    def do(self, road, event, pick, tiles):
        game, (kind, i) = self.game, pick
        if kind == "tile":
            road.travel(tiles, limit=60)
        elif kind == "who":
            self.see(road, event["object_events"][i]["id"].replace("LOCALID_", ""))
        elif game.where()[1:] in tiles or road.travel(tiles, limit=60) and game.where()[1:] in tiles:
            b, (x, z) = event["bg_events"][i], game.where()[1:]
            game.step(next(w for w, d in STEP.items() if d == (b["x"] - x, b["z"] - z)))
            game.talk(24, shots=False)

    def see(self, road, who):
        """Face to face if there is a way, and across a counter if not."""
        return road.meet(who) or self.game.free() and road.meet(who, counter=True)

    def called(self, event, pick):
        kind, i = pick
        return event["object_events"][i]["id"].replace("LOCALID_", "") if kind == "who" else \
            f"the tile at {event['coord_events'][i]['x'], event['coord_events'][i]['z']}" if kind == "tile" else f"sign {i}"

    # -- the whole road
    def stop(self, name, steps, wanted, skip=0):
        leg = places.LEGS.get(name, name.capitalize())
        self.split = leg if leg in required.SPLITS else "Barry"
        self.oracle.wanted = [marker for _, marker in wanted]
        road = [(i, step.partition("#")[0].upper()) for i, step in enumerate(steps.split()) if not step.startswith("+")]
        missed = []
        for self.at, target in road:
            if self.at < skip:
                continue
            if self.go(target):
                self.act()
                missed = []
                continue
            missed.append(target)           # the game may well keep this for later, as Roark's gym before the mine
            print(f"        no way to {target.lower()} now", flush=True)
            if len(missed) == 4:
                for target in missed:
                    self.go(target, carry=True)
                    self.act()
                missed = []
        self.settle()
        if not all(self.oracle.shows(marker) for _, marker in wanted):
            for _, target in road:          # something was passed by: once more, over whatever is in the way
                self.go(target, carry=True)
                self.act()
        for fight, marker in wanted:
            self.say(f"{name}: {fight} is recorded as won", self.oracle.shows(marker))
        self.save()
        data, before = self.export(), self.oracle.state()
        self.open(data)
        self.say(f"{name}: saved, loaded again on {self.game.header()} with {len(self.oracle.badges)} badges", self.oracle.state() == before)
        if self.saves:
            with open(os.path.join(self.saves, name.replace(" ", "_").replace("'", "") + ".sav"), "wb") as f:
                f.write(data)

    def play(self, start=None, end=None):
        won, model = {}, story.replay(story.PATH[0][0])
        for i, (name, steps) in enumerate(story.PATH):      # what the replay has recorded as won by each stop
            for step in steps.split() if i else ():
                model.step(step)
            won[name] = {fight: marker for _, fight, marker in story.markers() if model.shows(marker)}
        stops = [n for n, _ in story.PATH]
        if start:
            with open(os.path.join(self.saves, start.replace(" ", "_").replace("'", "") + ".sav"), "rb") as f:
                self.open(f.read())
        else:
            self.start()
        first = stops.index(start) + 1 if start else 0
        for i, (name, steps) in enumerate(story.PATH):
            if i < first:
                continue
            earlier = won[stops[i - 1]] if i else {}
            self.stop(name, steps, [(f, m) for f, m in won[name].items() if f not in earlier])
            if name == end:
                break
        return self.found


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--saves", help="a folder for the save at every stop")
    ap.add_argument("--from", dest="start", choices=[n for n, _ in story.PATH])
    ap.add_argument("--to", dest="end", choices=[n for n, _ in story.PATH])
    args = ap.parse_args()
    if args.saves:
        os.makedirs(args.saves, exist_ok=True)
    run = Journey(args.saves)
    try:
        run.play(args.start, args.end)
    finally:
        bad = [text for text, held in run.found if not held]
        for a, b in run.carried:
            print(f"      carried from {a} to {b}")
        print(f"{len(run.found) - len(bad)} held, {len(bad)} failed, carried {len(run.carried)} times, {len(run.game.fought)} battles")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
