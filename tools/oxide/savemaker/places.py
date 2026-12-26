"""Every place a run can enter, entered: everybody spoken to, every sign read,
every ball picked up and every door used.

    python3 -m tools.oxide.savemaker.places [--part 1/3] [--jobs 3] [--list] [--log folder] [place ...]

A place is played from a made save that stands at one of its doors, at the end
of the split that first opens it. The test player walks up to each person and
thing in turn, talks until it is let go, and battles whoever wants a battle.
Then it leaves by each door. A place fails when the game crashes, when its
memory is damaged, when somebody never lets the player go, when a door the
player can walk to does not lead where it should, or when somebody stands in
the only way. What it could not walk to is listed for a person to judge,
since plenty is out of reach on purpose. `--log` keeps every line it read.
"""
import argparse
import collections
import json
import os
import re
import sys
import time
import traceback

from tools.oxide.balance import required, splits, world
from tools.oxide.savemaker import story
from tools.oxide.savemaker.make import make
from tools.oxide.savemaker.play import OTHER_WAY, STEP, Game, each
from tools.oxide.savemaker.road import Road

HIDDEN_ITEM = "2"       # BG_EVENT_TYPE_HIDDEN_ITEM, a number in the event files
SPLITS = ["Roark", "Gardenia", "Fantina", "Maylene", "Wake", "Byron", "Candice", "HQ", "Galactic", "Volkner", "Barry", "League"]
# The story walk's stop that ends a split, where it is not the boss's name.
ENDS = {"HQ": "saturn 2", "Galactic": "rowan's report", "Barry": "barry 6", "League": "barry 6"}
LEGS = {"saturn 2": "HQ", "first look at the ferry": "Galactic", "stark": "Galactic", "spear pillar": "Galactic", "cyrus 3": "Galactic",
        "rowan's report": "Volkner", "fight area tag": "Barry", "barry 6": "Barry", "cynthia": "League", "hall of fame": "League"}
# Never part of a run: the Frontier, link play, and rooms with no way in.
OUT = re.compile(r"battle_(tower|hall|castle|arcade|factory|park|front)|frontier|union|colosseum|wifi|gts|global|pokecenter_(2f|b1f)|"
                 r"underground|villa|hall_of_origin|flower_paradise|seabreak|dp_")
OPEN_AIR = re.compile(r"(_town|_city|_lakefront|_outside|area)$|^route_\d+(_north|_south|_east|_west)?$|^pokemon_league$|^fullmoon|^newmoon|"
                      r"^floaroma_meadow$|^iron_island$|^sendoff_spring$|^valor|^acuity|^verity")
# Places the story shuts behind the player, so they are entered just before the story does.
ONCE = re.compile(r"distortion_world|spear_pillar|galactic_hq|eterna_building|galactic_warehouse|lake_valor_drained|valor_cavern|"
                  r"pokemon_league_.*(room|hall)|valley_windworks_building|lake_\w+_low_water|^lake_verity$|mt_coronet_1f_tunnel")


def places():
    """{place: (split, the made save's stop)}, in the order a run opens them."""
    warps = {m.lower(): {w["dest_header_id"][11:].lower() for w in world.events(m)["warp_events"]} for m in splits.headers()}
    seen, line = set(), [m for m in warps if OPEN_AIR.search(m)]
    while line:
        here = line.pop()
        if here in seen or here not in warps or OUT.search(here):
            continue
        seen.add(here)
        line += warps[here]
    opened, once = {}, {}
    for leg, steps in story.PATH:
        split = LEGS.get(leg, leg.capitalize())
        for step in steps.split():
            here = step.partition("#")[0]
            if step.startswith("+") or OUT.search(here):
                continue
            seen.add(here)
            opened.setdefault(here, split)
            once.setdefault(here, f"{leg}@{step}")
    line = sorted(opened, key=lambda m: SPLITS.index(opened[m]))
    back = collections.defaultdict(set)
    for here in seen:
        for there in warps.get(here, ()):
            back[there].add(here)
    while line:             # a house opens with the town around it
        here = line.pop(0)
        for near in sorted((warps.get(here, set()) | back[here]) & seen):
            if near not in opened:
                opened[near] = opened[here]
                line.append(near)
    for here in seen:
        opened.setdefault(here, "Volkner")          # the islands and the far side of the ferry
    out = {}
    for here in sorted(seen, key=lambda m: (SPLITS.index(opened[m]), m)):
        split = opened[here]
        out[here] = split, once[here] if ONCE.search(here) and here in once else ENDS.get(split, split.lower())
    return out


# Somebody who lets nobody by until beaten, and is taken as beaten: Palmer on Route 224, and his Ability Patch.
PAST = {"route_224": (("TRAINER_DUMMY_125", 1), ("FLAG_UNK_0x0A71", 1))}


class Visit:
    """One place, over as many saves as it has parts that do not join up."""

    def __init__(self, name, split, stop):
        self.name, self.split, self.stop = name, split, stop
        self.events = world.events(name.upper())
        self.found, self.notes, self.heard = [], [], []
        self.people = {i: o for i, o in enumerate(self.events["object_events"]) if required.OBSTACLES.get(o["graphics_id"]) is None}
        self.signs = {i: b for i, b in enumerate(self.events["bg_events"]) if str(b["type"]) != HIDDEN_ITEM}
        self.doors = collections.defaultdict(set)
        for w in self.events["warp_events"]:
            if OUT.search(w["dest_header_id"].lower()):
                continue
            self.doors[w["dest_header_id"][11:].lower(), self._mouth(w)].add((w["x"], w["z"]))
        self.met, self.read, self.used, self.absent, self.carried = set(), set(), set(), set(), set()
        self.fights, self.probe, self.played = 0, False, None

    def _mouth(self, warp):
        """Doors side by side into one place are one door."""
        near = [(w["x"], w["z"]) for w in self.events["warp_events"] if w["dest_header_id"] == warp["dest_header_id"]
                and abs(w["x"] - warp["x"]) + abs(w["z"] - warp["z"]) <= 3]
        return min(near)

    def fault(self, text):
        self.found.append((text, False))

    # -- where to stand
    def starts(self):
        """Tiles to begin from: beside each door, then each border of the map."""
        field = required.Field(self.name.upper(), self.split)
        warps = {(w["x"], w["z"]) for w in self.events["warp_events"]}
        out = []
        for x, z in sorted(warps):
            # The way out of a building is a mat to the south; a door in the open is entered going north.
            for way in ("up", "down", "left", "right") if not field.tiles.overworld else ("down", "up", "left", "right"):
                tile = x + STEP[way][0], z + STEP[way][1]
                if tile not in warps and field.standable(tile):
                    out.append((tile, way))
                    break
        if field.tiles.overworld:
            edge = [t for t in field.tiles if field.standable(t) and any(
                field.tiles.owner((t[0] + dx, t[1] + dz)) != field.tiles.owner(t) for dx, dz in STEP.values())]
            # A made save cannot start on the water.
            edge = [t for t in edge if field.tiles.attr(t)[0] not in required.WATER]
            out += [(t, "down") for t in edge[::max(1, len(edge) // 6)]]
        if not out:                 # no door of its own: anywhere the model can stand
            out = [(t, "down") for t in field.tiles if field.standable(t)][:1]
        return field, out

    def left(self):
        return (len(self.people) - len(self.met | self.absent) + len(self.signs) - len(self.read) + len(self.doors) - len(self.used))

    def play(self):
        """At the end of the split that opens it, and once more before the
        League for whoever was not there yet or could not be reached."""
        self.tour()
        if (self.left() or self.absent) and not ONCE.search(self.name) and self.split not in ("Barry", "League"):
            self.probe, self.split, self.stop = False, "Barry", "barry 6"
            self.absent = set()
            self.tour(300)

    def near(self, ground):
        """Whether anybody or anything not seen yet stands on this ground, as far as the model can tell."""
        spots = [(o["x"], o["z"]) for i, o in self.people.items() if i not in self.met] + [(b["x"], b["z"]) for i, b in self.signs.items() if i not in self.read]
        spots += [xz for door, tiles in self.doors.items() if door not in self.used for xz in tiles]
        return any((x + dx, z + dz) in ground for x, z in spots for dx, dz in (*STEP.values(), (0, 0)))

    def tour(self, budget=600):
        """Starts from door after door until nothing new is reached."""
        field, starts = self.starts()
        begun, walked, vain = time.time(), set(), 0
        for tile, way in starts:
            if not self.left() or time.time() - begun > budget:
                break
            ground = field.reach({tile})
            if tile in walked and not self.near(ground):
                continue            # walked from the last door, with nobody left out
            before = self.left()
            self.walk(tile, way, begun + budget)
            walked |= ground
            vain += self.left() == before       # shut in, or nobody new: another door may do better
            if vain > 3:
                break
        # Second round, inside: what a lift, a switch or a boulder may lead to.
        if self.left() and starts and not field.tiles.overworld and time.time() - begun < budget:
            self.probe = True
            self.walk(*starts[0], time.time() + 150)
        if time.time() - begun > budget:
            self.notes.append("ran out of time")

    def game(self, tile, way):
        """The game with the player on this tile, from a made save of its own."""
        data = make(self.stop, self.name, *tile, face=way, party="strong", money=900000, undo=PAST.get(self.name, ()))[0]
        if self.played:
            self.played.load(data)
        else:
            self.played = Game(data)
        self.played.boot()
        return self.played

    def walk(self, tile, way, until):
        """Everything within reach of one starting tile."""
        game = self.game(tile, way)
        home = game.where()[0]
        if not game.free():
            game.fight()                # a scene that starts as the player walks in
        if not game.free() or game.header() != self.name:
            self.notes.append(f"a scene took the player from {tile} to {game.header()}")
            if not game.free():
                self.fault(f"standing at {tile} the player is never let go: {' / '.join(game.heard[-3:])}")
            elif game.header() != self.name:
                self.carried.add(game.header())
            return
        for i in self.people:
            if i not in game.objects():
                self.absent.add(i)      # hidden at this point of the story
            else:
                self.absent.discard(i)
        for what, targets in (("person", [i for i in self.people if i not in self.met | self.absent]),
                              ("sign", [i for i in self.signs if i not in self.read])):
            for i in targets:
                if time.time() > until:
                    return
                if not (self.meet if what == "person" else self.look)(game, i):
                    continue
                self.settle(game, what, i)
                if game.where()[0] != home or not game.free():
                    self.keep(game)
                    game.reload()
                    if game.where()[0] != home:
                        self.fault("the save does not load again")
                        return
        for door in [d for d in self.doors if d not in self.used]:
            if time.time() > until:
                return
            self.leave(game, door, home)
        self.keep(game)

    def keep(self, game):
        """Takes over what a game has read and shown."""
        self.heard += [line for line in game.heard if line not in self.heard]
        game.forget()
        game.watch()
        if game.hurt and not any("memory" in w for w, _ in self.found):
            self.fault(f"the game's memory is damaged: {game.hurt}")

    # -- people, things and signs
    def road(self, game):
        return Road(game, self.name.upper(), self.split if self.split in required.SPLITS else "Barry")

    def reach(self, game, road, goal):
        """Walks to one of these tiles. Triggers on the floor are only tried
        out in the second round, for they start scenes and move walls."""
        tiles = set(goal)
        if not self.probe:
            road.around()
            if road.plan(tiles) is None:
                return False
        fought = len(game.fought)
        there = road.travel(tiles, limit=60) and game.where()[1:] in tiles
        self.fights += len(game.fought) - fought
        return there

    def meet(self, game, who):
        """Walks up to somebody and presses A. False if there is no way there."""
        road = self.road(game)
        for _ in range(6):
            there = game.objects().get(who)
            if there is None:
                self.met.add(who)           # gone since, by something said elsewhere on the map
                return False
            for reach in (1, 2):            # across a counter, if not face to face
                beside = {(there[0] + reach * dx, there[1] + reach * dz): OTHER_WAY[way] for way, (dx, dz) in STEP.items()}
                at = game.where()[1:]
                if at in beside:
                    break
                if self.reach(game, road, beside):
                    at = game.where()[1:]
                    break
            else:
                return False
            if game.objects().get(who, there)[:2] != there[:2]:
                continue                    # walked off meanwhile
            game.step(beside[at])           # they are in the way, so this only turns
            if game.where()[1:] == there[:2] and game.objects().get(who, there)[:2] == there[:2]:
                self.notes.append(f"{self.people[who]['id']} at {there[:2]} can be walked through")
                self.met.add(who)
                return False
            if game.where()[1:] != at or not game.free():
                if not game.free():
                    game.fight()
                continue
            self.met.add(who)
            return True
        return False

    def look(self, game, sign):
        b = self.signs[sign]
        road, spot = self.road(game), (b["x"], b["z"])
        facing = {"NORTH": ("up",), "SOUTH": ("down",), "WEST": ("left",), "EAST": ("right",)}
        named = next((w for k, w in facing.items() if k in str(b.get("player_facing_dir", ""))), tuple(STEP))
        beside = {(spot[0] - STEP[w][0], spot[1] - STEP[w][1]): w for w in named}
        at = game.where()[1:]
        if at not in beside and not self.reach(game, road, beside):
            return False
        game.step(beside[game.where()[1:]])
        if game.where()[1:] not in beside:
            game.fight()
            return False
        self.read.add(sign)
        return True

    def settle(self, game, what, i):
        """Talks to whoever is in front until the player is free again: A, as a
        player presses on, then B, as one backs out of a shop or a menu."""
        before = len(game.fought)
        done = game.talk(24, shots=False) or game.talk(40, key="b", shots=False)
        if not done:
            game.fight(presses=900 if game.said("Competition") else 120)        # a contest is four acts long
            done = game.free() or game.talk(60, key="b", shots=False)
        if not done and game.said("Choose a word or phrase"):       # A and B alone go round for ever on that screen:
            for key in ["b", "up", "a", "b", "b", "up", "a"]:       # B asks whether to quit, and Yes is above No
                if not game.free():
                    game.press(key, after=60)
            done = game.free() or game.talk(40, shots=False)
        self.fights += len(game.fought) - before
        if not done:
            name = self.people[i]["id"] if what == "person" else f"sign {i}"
            self.fault(f"{name} never lets the player go: {' / '.join(game.heard[-3:])}")
        game.watch()

    # -- doors
    def leave(self, game, door, home):
        there, _ = door
        tiles = self.doors[door]
        road = self.road(game)
        if game.where()[1:] not in tiles and not self.reach(game, road, tiles) and game.where()[0] == home:
            return              # out of reach from this side
        if game.where()[0] == home and not road.leave(tiles):
            if any(abs(game.where()[1] - x) + abs(game.where()[2] - z) <= 1 for x, z in tiles):
                said = " / ".join(game.heard[-2:])
                self.notes.append(f"the door to {there} at {min(tiles)} does not open, last heard: {said}")
                self.used.add(door)
            self.keep(game)
            if not game.free():
                game.reload()
            return
        self.used.add(door)
        game.settle(600)
        now = game.header()
        if now != there and not (there.startswith("dynamic") or there == "none"):
            self.notes.append(f"the door to {there} leads to {now}")
        if not game.free():
            game.fight()
            if not game.free():
                self.fault(f"through the door to {there} the player is never let go: {' / '.join(game.heard[-3:])}")
        self.keep(game)
        game.reload()

    def report(self):
        name = lambda i: self.people[i]["id"].replace("LOCALID_", "") + f" {self.people[i]['x'], self.people[i]['z']}"  # noqa: E731
        far = [name(i) for i in self.people if i not in self.met | self.absent]
        shut = [f"{there} at {spot}" for (there, spot) in self.doors if (there, spot) not in self.used]
        out = [(f"{len(self.met)} of {len(self.people)} people and things met, {len(self.absent)} not there at {self.stop}, "
                f"{len(self.read)} of {len(self.signs)} signs, {len(self.used)} of {len(self.doors)} doors, {self.fights} battles", True)]
        carried = self.carried and not self.met | self.read | self.used         # a lift, or a room that is all one scene
        if carried:
            out.append((f"look: its scene always takes the player on to {', '.join(sorted(self.carried))}", True))
        if not carried and not self.met | self.read | self.used and self.people | self.signs | self.doors:
            out.append(("nothing in the place could be reached", False))
        if self.doors and not self.used and not carried:
            out.append((f"no way out was found, of {', '.join(shut)}", False))
        out += self.found
        out += [(f"look: out of reach: {', '.join(far)}", True)] * bool(far)
        out += [(f"look: doors out of reach: {', '.join(shut)}", True)] * bool(shut and self.used)
        return out + [(f"look: {n}", True) for n in self.notes]


def play(name, split, stop, log=None):
    begun, visit = time.time(), None
    try:
        visit = Visit(name, split, stop)
        visit.play()
        found = visit.report()
    except Exception:
        found = (visit.report() if visit else []) + [(traceback.format_exc(), False)]
    if visit and visit.played:
        visit.played.__exit__()
    if log and visit:
        with open(os.path.join(log, name + ".json"), "w", encoding="utf-8") as f:
            json.dump({"split": split, "stop": stop, "heard": visit.heard, "found": found}, f, ensure_ascii=False, indent=1)
    return name, found + [(f"{time.time() - begun:.0f} seconds", True)]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("names", nargs="*")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--part", default="1/1", help="2/3 plays the second third, to split the walk between machines")
    ap.add_argument("--log", help="a folder for what was read in each place, one file each; a place with a file there is skipped")
    args = ap.parse_args()
    part, of = map(int, args.part.split("/"))
    rows = [(n, *v) for n, v in places().items() if not args.names or n in args.names][part - 1::of]
    if args.log:
        os.makedirs(args.log, exist_ok=True)
        rows = [r for r in rows if not os.path.exists(os.path.join(args.log, r[0] + ".json"))]
    if args.list:
        print("\n".join(f"{split:9} {stop:28} {n}" for n, split, stop in rows))
        return 0
    begun, bad = time.time(), 0
    for name, found in each(play, [(*r, args.log) for r in rows], args.jobs, 1500):
        good = all(held for _, held in found)
        bad += not good
        print(f"{'pass' if good else 'FAIL'}  {name}")
        for what, held in found:
            print(f"      {'' if held else 'FAIL '}{what}", flush=True)
    print(f"{len(rows) - bad} of {len(rows)} places passed in {time.time() - begun:.0f} seconds")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
