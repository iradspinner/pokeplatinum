#!/usr/bin/env python3
"""Plays the game's story at the script level, to learn which flags and
variables a save holds at any point in it.

A trial for the save maker (Ian, 2026-12-23): a save made by hand can hold a
mix of flags that real play never produces. So nothing here picks flags. It
walks the maps in story order and runs the field scripts the game would run
there: the map's own scripts on arrival, its step triggers whose variable
matches, and everybody the player could talk to. It answers yes, wins every
battle, and keeps the flags, variables, badges and items the scripts leave.

What it does not do: it draws nothing, moves nobody, and knows no walls, so a
wrong order in PATH shows up as a story fight whose win marker is not set
(docs/oxide/encounters/run-order.json has the markers).
"""
import collections
import json
import os
import re
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from tools.oxide import scriptindex  # noqa: E402

TEMP = 0x8000               # the script engine's own variables, never saved
STEP_LIMIT = 4000           # a script that loops on a menu is cut off here
OPS = {0: lambda c: c < 1, 1: lambda c: c == 1, 2: lambda c: c > 1,
       3: lambda c: c <= 1, 4: lambda c: c >= 1, 5: lambda c: c != 1}

# The road through the story: each stop is the maps walked since the last one.
# A map comes up again wherever the story sends the player back to it. In the
# Distortion World the engine starts some scripts itself: map#5 runs script 5
# there and nothing else. map#16@695,595 also says where that scene walks the
# player to: Veilstone's warehouse scene asks for the tile and stops without
# it. +FLAG sets a flag that only the engine sets, or that the replay misses:
# Sandgem's two scenes run on one visit instead of before and after the lab,
# and the counterpart leaves town at the end of the second.
PATH = [
    ("roark",
     "twinleaf_town_player_house_2f twinleaf_town_player_house_1f twinleaf_town twinleaf_town_rival_house_1f "
     "twinleaf_town_rival_house_2f twinleaf_town route_201 verity_lakefront lake_verity_low_water route_201 "
     "twinleaf_town_player_house_1f route_201 sandgem_town sandgem_town_pokemon_research_lab sandgem_town "
     "+FLAG_HIDE_SANDGEM_TOWN_COUNTERPART sandgem_town_pokecenter_1f sandgem_town_mart sandgem_town twinleaf_town_player_house_1f "
     "twinleaf_town_rival_house_1f sandgem_town sandgem_town_pokemon_research_lab route_202 jubilife_city "
     "trainers_school jubilife_city poketch_co_1f jubilife_city route_203 oreburgh_gate_1f oreburgh_city "
     "oreburgh_city_gym oreburgh_city oreburgh_mine_b1f oreburgh_mine_b2f oreburgh_city oreburgh_city_gym "
     "oreburgh_city oreburgh_city_pokecenter_1f "),
    ("gardenia",
     "jubilife_city jubilife_tv_1f route_204_south ravaged_path route_204_north floaroma_town route_205_south "
     "valley_windworks_outside floaroma_meadow valley_windworks_outside valley_windworks_building "
     "valley_windworks_outside route_205_south eterna_forest route_205_north eterna_city eterna_city_gym "
     "eterna_city "),
    ("fantina",
     "eterna_city_gym eterna_city eterna_city_pokecenter_1f team_galactic_eterna_building_1f "
     "team_galactic_eterna_building_2f team_galactic_eterna_building_3f team_galactic_eterna_building_4f "
     "eterna_city cycle_shop eterna_city route_206_cycling_road_north_gate route_206 "
     "route_206_cycling_road_south_gate route_207 mt_coronet_1f_south route_208 "
     "route_208_gate_to_hearthome_city hearthome_city contest_hall_lobby hearthome_city "
     "hearthome_city_gym_entrance_room hearthome_city_gym_leader_room hearthome_city "),
    ("maylene",
     "route_209_gate_to_hearthome_city route_209 solaceon_town route_210_south route_215 veilstone_city "
     "veilstone_city_gym veilstone_city#16@695,595 veilstone_city_galactic_warehouse veilstone_city "
     "veilstone_city_galactic_warehouse veilstone_city "),
    ("wake",
     "veilstone_city veilstone_city_pokecenter_1f route_214_gate_to_veilstone_city route_214 valor_lakefront "
     "route_213 pastoria_city pastoria_city_gym pastoria_city "),
    ("byron",
     "pastoria_city_gym pastoria_city pastoria_city_observatory_gate_1f route_213 grand_lake_route_213_lobby "
     "valor_lakefront route_210_south route_210_north celestic_town celestic_town_north_house celestic_town "
     "celestic_town_cave celestic_town sandgem_town route_219 route_220 route_221 pal_park_lobby jubilife_city "
     "route_218_gate_to_jubilife_city route_218 route_218_gate_to_canalave_city canalave_city canalave_city_gym#8 "
     "canalave_city iron_island iron_island_house iron_island_1f iron_island_b1f_left_room "
     "iron_island_b1f_right_room iron_island_b2f_right_room iron_island_b2f_left_room iron_island canalave_city "
     "canalave_city_gym canalave_city "),
    ("candice",
     "canalave_city canalave_library_1f canalave_library_2f canalave_library_3f canalave_city valor_lakefront "
     "lake_valor_drained valor_cavern lake_valor_drained valor_lakefront twinleaf_town verity_lakefront "
     "lake_verity lake_verity_low_water verity_lakefront mt_coronet_1f_north_room_1 mt_coronet_1f_tunnel_room "
     "route_216 route_217 acuity_lakefront snowpoint_city snowpoint_city_gym snowpoint_city "),
    ("saturn 2",
     "snowpoint_city_gym snowpoint_city acuity_lakefront lake_acuity lake_acuity_low_water acuity_lakefront "
     "veilstone_city galactic_hq_1f veilstone_city veilstone_city_galactic_warehouse galactic_hq_b2f "
     "galactic_hq_b1f galactic_hq_1f galactic_hq_2f galactic_hq_3f galactic_hq_hall galactic_hq_4f "
     "galactic_hq_laboratory galactic_hq_control_room veilstone_city "),
    ("first look at the ferry",
     "snowpoint_city "),
    ("stark",
     "snowpoint_city fight_area route_225 route_226 route_227 stark_mountain_outside stark_mountain_room_1 "
     "stark_mountain_room_2 stark_mountain_room_3 stark_mountain_outside route_227 fight_area snowpoint_city "),
    ("spear pillar",
     "route_211_east mt_coronet_1f_north_room_1 mt_coronet_1f_tunnel_room mt_coronet_2f mt_coronet_3f "
     "mt_coronet_4f_rooms_1_and_2 mt_coronet_4f_room_3 mt_coronet_5f mt_coronet_6f spear_pillar "
     "spear_pillar_distorted "),
    ("cyrus 3",
     "distortion_world_1f distortion_world_b1f distortion_world_b2f#2 distortion_world_b3f "
     "+FLAG_DISTORTION_WORLD_PUZZLE_FINISHED distortion_world_b6f#2 distortion_world_b7f distortion_world_b7f#5 "
     "distortion_world_giratina_room distortion_world_giratina_room#5 distortion_world_giratina_room#3 "
     "sendoff_spring spring_path "),
    ("rowan's report",
     "sandgem_town sandgem_town_pokemon_research_lab sandgem_town "),
    ("volkner",
     "valor_lakefront route_222 route_222_gate_to_sunyshore_city sunyshore_city vista_lighthouse sunyshore_city "
     "sunyshore_city_gym_room_1 sunyshore_city_gym_room_2 sunyshore_city_gym_room_3 sunyshore_city "),
    ("fight area tag",
     "snowpoint_city fight_area "),
    ("barry 6",
     "sunyshore_city route_223 pokemon_league victory_road_1f victory_road_2f victory_road_b1f victory_road_1f "
     "pokemon_league pokemon_league_north_pokecenter_1f "),
    ("cynthia",
     "pokemon_league_elevator_to_aaron_room pokemon_league_aaron_room pokemon_league_elevator_to_bertha_room "
     "pokemon_league_bertha_room pokemon_league_elevator_to_flint_room pokemon_league_flint_room "
     "pokemon_league_elevator_to_lucian_room pokemon_league_lucian_room "
     "pokemon_league_elevator_to_champion_room pokemon_league_champion_room "),
    ("hall of fame",
     "pokemon_league_hallway_to_hall_of_fame pokemon_league_hall_of_fame "),
]


class Stop(Exception):
    """The script ended."""


class World:
    def __init__(self, gender=0, starter="SPECIES_TURTWIG"):
        self.index = scriptindex.Index(scriptindex.Tree())
        self.values = self.index.consts.values
        for name in ("badges", "poketch_apps", "accessories", "genders", "backdrops", "time_of_day", "hidden_locations"):
            self.values.update(scriptindex.metang(self.index.tree.read(f"generated/{name}.txt")))
        self.values.update({"MENU_YES": 0, "MENU_NO": 1, "DIR_NORTH": 0, "DIR_SOUTH": 1, "DIR_WEST": 2, "DIR_EAST": 3,
                            "MAX_PARTY_SIZE": 6, "BATTLE_RESULT_WIN": 1, "BATTLE_RESULT_LOSE": 2, "BATTLE_RESULT_DRAW": 3,
                            "BATTLE_RESULT_CAPTURED_MON": 4, "BATTLE_RESULT_PLAYER_FLED": 5, "BATTLE_RESULT_ENEMY_FLED": 6})
        self.values.update({name: int(value) for name, value in re.findall(
            r"#define (LEVEL_CAP_SPLIT_\w+)\s+(\d+)", self.index.tree.read("include/constants/level_caps.h"))})
        self.spawns = self._spawns()
        steps = re.findall(r"(DIST_WORLD_PROGRESS_\w+)", self.index.tree.read("include/constants/distortion_world.h"))
        self.values.update({name: i for i, name in enumerate(steps)})
        self.engine_events = self._engine_events()
        self.gender, self.starter = gender, self.values[starter]
        self.flags, self.vars = set(), collections.defaultdict(int)
        self.items, self.badges = collections.Counter(), set()
        self.national_dex, self.apps = False, set()
        self.map, self.previous = None, None
        self.compare = 1
        self.at = (0, 0)
        self.battles, self.cut_off = [], collections.Counter()
        self.unread = collections.Counter()     # commands that answer into a variable nobody here models
        self.engine = collections.Counter()     # commands that change the save outside flags and variables
        self.resolvers, self.unknown = {}, collections.Counter()

    def _engine_events(self):
        """{map: [(progress it waits for, script or None, progress it sets)]}, the
        Distortion World's tile events, from the overlay's own tables."""
        source = self.index.tree.read("src/overlay009/ov9_02249960.c")
        params = {name: (field, value) for name, field, value in re.findall(
            r"static const \w+ (sMapEventCmdParams\w+) = \{\s*\.(scriptID|progress) = (\w+)\s*\};", source)}
        commands = {}
        for name, block in re.findall(r"static const DistWorldEventCmd (\w+)\[\] = \{(.*?)\n\};", source, re.S):
            found = dict(params[p] for p in re.findall(r"sMapEventCmdParams\w+", block) if p in params)
            if "progress" in found:
                commands[name] = int(found.get("scriptID", "0"), 0), found["progress"]
        tables = {}
        for name, block in re.findall(r"static const DistWorldEvent (sMapEvents\w+)\[\] = \{(.*?)\n\};", source, re.S):
            tables[name] = [(wait, *commands[c]) for wait, c in re.findall(
                r"FLAG_COND_WORLD_PROGRESS_EQ,\s*\.flagCondVal = (\w+),\s*\.cmds = (\w+)", block) if c in commands]
        return {header: tables[t] for header, t in re.findall(r"\{ (MAP_HEADER_DISTORTION_WORLD_\w+), (sMapEvents\w+) \}", source)}

    def _spawns(self):
        """{map: the flag its first visit sets}, from sSpawnLocations."""
        arrivals = scriptindex.metang(self.index.tree.read("generated/first_arrival_to_zones.txt"))
        first = self.values["SYSTEM_FLAGS_FIRST_ARRIVAL_TO_ZONE"]
        rows = re.findall(r"\{ \w+, \w+, \w+, (MAP_HEADER_\w+), \w+, \w+, \w+, 0x1, (\w+) \}",
                          self.index.tree.read("src/spawn_locations.c"))
        return {header: first + arrivals[name] for header, name in rows}

    # -- reading operands
    def number(self, stem, text):
        if stem not in self.resolvers:
            self.resolvers[stem] = self.index.resolver(self.index.scripts[stem])
        value = self.resolvers[stem](str(text))
        if value is None:
            self.unknown[str(text).strip()] += 1
            return 0
        return value

    def get(self, var):
        return self.vars[var] if var >= 0x4000 else var

    def state(self):
        saved = {k: v for k, v in self.vars.items() if k < TEMP and not self.index.consts.is_map_local_var(k) and v}
        return frozenset(self.flags), tuple(sorted(saved.items())), frozenset(self.badges), tuple(sorted(self.items.items()))

    # -- running
    def run(self, stem, node):
        script = self.index.scripts[stem]
        self.steps = 0
        try:
            self._block(script, stem, node)
        except Stop:
            pass

    def run_id(self, number, header):
        """A script by the number an event or init script gives it."""
        if number >= 2000:
            start, stem = self.index.chunk_of(number)
            script = self.index.scripts[stem]
            if number - start < len(script.entries):
                self.run(stem, script.labels.get(script.entries[number - start]))
            return
        stem = self.index.headers[header]["scripts"]
        script = self.index.scripts.get(stem)
        node = script.entry_node(number) if script else None
        if node is not None:
            self.run(stem, node)

    def _block(self, script, stem, i):
        while i is not None and i < len(script.nodes):
            self.steps += 1
            if self.steps > STEP_LIMIT:
                self.cut_off[stem] += 1
                raise Stop
            node = script.nodes[i]
            if node.kind != "cmd":
                return
            c, a = node.cmd, node.args
            n = lambda p: self.number(stem, a.get(p, "0"))
            v = lambda p: self.get(n(p))
            i += 1
            if c == "End":
                raise Stop
            if c in ("Return", "ReturnCommonScript"):
                return
            if c == "GoTo":
                i = script.target(node)
            elif c == "GoToIf":
                if OPS[n("condition")](self.compare):
                    i = script.target(node)
            elif c == "Call":
                self._block(script, stem, script.target(node))
            elif c == "CallIf":
                if OPS[n("condition")](self.compare):
                    self._block(script, stem, script.target(node))
            elif c == "CallCommonScript":
                start, other = self.index.chunk_of(n("scriptID"))
                there = self.index.scripts[other]
                self._block(there, other, there.labels.get(there.entries[n("scriptID") - start]))
            elif c == "CheckFlag":
                self.compare = 1 if n("flagID") in self.flags else 0
            elif c == "CheckTrainerFlag":
                self.compare = 1 if self.trainer_flag(v("trainerID")) in self.flags else 0
            elif c == "SetFlag":
                self.flags.add(n("flagID"))
            elif c == "ClearGame":                  # src/clear_game.c, as the credits begin
                self.flags |= {self.values["FLAG_GAME_COMPLETED"], self.values["FLAG_COMMUNICATION_CLUB_ACCESSIBLE"]}
            elif c == "ClearFlag":
                self.flags.discard(n("flagID"))
            elif c == "SetFlagFromVar":
                self.flags.add(v("varID"))
            elif c == "SetTrainerFlag":
                self.flags.add(self.trainer_flag(v("trainerID")))
            elif c == "ClearTrainerFlag":
                self.flags.discard(self.trainer_flag(v("trainerID")))
            elif c in ("CompareVarToValue", "CompareVarToVar"):
                x, y = (v("varID"), n("value")) if c == "CompareVarToValue" else (v("varID1"), v("varID2"))
                self.compare = 0 if x < y else 1 if x == y else 2
            elif c == "SetVarFromValue":
                self.vars[n("destVarID")] = n("value")
            elif c == "SetVarFromVar":
                self.vars[n("destVarID")] = v("srcVarID")
            elif c == "AddVar":
                self.vars[n("destVarID")] += v("valueOrVarID")
            elif c == "SubVar":
                self.vars[n("destVarID")] -= v("valueOrVarID")
            else:
                self._command(c, n, v, a)
        return

    def trainer_flag(self, trainer):
        return self.index.consts.trainer_flags_start + trainer

    def _command(self, c, n, v, a):
        def answer(value, param="destVarID"):
            self.vars[n(param if param in a else "destVar")] = value

        if c == "ShowYesNoMenu":
            answer(0)
        elif c == "GetLeagueVictories":
            for p in a:
                self.vars[n(p)] = 0
        elif c == "GetBattleResult":
            answer(self.values["BATTLE_RESULT_WIN"])
        elif c == "StartGiratinaOriginBattle":
            for _, number, *_ in self.init("OnLoad"):       # the map loads again after the battle
                self.run_id(number, self.map)
        elif c in ("StartTrainerBattle", "StartFirstBattle", "StartTagBattle", "StartPickedTagBattle"):
            foes = [v(p) for p in ("trainerID", "enemyTrainer1", "enemyTrainer2") if p in a]
            self.battles.append([self.index.consts.name("trainer", f) for f in foes if f])
        elif c in ("CheckWonBattle", "CanFitItem", "CheckHasTwoAliveMons", "CheckPoketchEnabled"):
            answer(1)
        elif c == "CheckLostBattle":
            answer(0)
        elif c == "GetPickedPokemon":           # the first three, in party order
            answer(0x321)
        elif c == "CountAliveMonsExcept":
            answer(5)
        elif c == "GetPlayerGender":
            answer(self.gender)
        elif c == "GetPlayerStarterSpecies":
            answer(self.starter)
        elif c == "GetCurrentMapID":
            answer(self.values[self.map])
        elif c == "GetPreviousMapID":
            answer(self.values.get(self.previous, 0))
        elif c == "RaiseLevelCap":
            cap = self.values["VAR_LEVEL_CAP_SPLIT"]
            self.vars[cap] = max(self.vars[cap], v(next(iter(a))))
        elif c in ("SetHiddenLocation", "EnableHiddenLocation"):    # a path stays under the trees until its variable holds its number
            with open("src/system_vars.c", encoding="utf-8") as f:
                numbers = re.findall(r"\[HIDDEN_LOCATION_\w+\] = (\w+)", f.read())
            self.vars[self.values["VAR_HIDDEN_LOCATION_FULL_MOON_ISLAND"] + v("hiddenLocation")] = int(numbers[v("hiddenLocation")], 16)
        elif c == "GiveBadge":
            self.badges.add(v("badgeID"))
        elif c == "CheckBadgeAcquired":
            answer(int(v("badgeID") in self.badges))
        elif c == "CountBadgesAcquired":
            answer(len(self.badges))
        elif c == "AddItem":
            self.items[v("item")] += v("count")
            answer(1)
        elif c == "RemoveItem":
            self.items[v("item")] -= v("count")
            answer(1)
        elif c == "CheckItem":
            answer(int(self.items[v("item")] >= max(1, v("count"))))
        elif c == "GetItemQuantity":
            answer(self.items[v("item")])
        elif c == "GetPlayerMapPos":
            self.vars[n("destVarIDX")], self.vars[n("destVarIDZ")] = self.at
        elif c == "GetPartyCount":
            answer(5)
        elif c == "GivePokemon":
            answer(1, "successVar")
            self.engine[c] += 1
        elif c == "GetSetNationalDexEnabled":
            if n("getSet") == 1:
                self.national_dex = True
            answer(int(self.national_dex))
        elif c == "RemoveObject":
            self.remove(a["localID"].strip())
        elif c == "Warp":
            self.arrive(self.index.consts.name("header", v("mapID")))
            self.at = (n("x"), n("z"))
        else:
            for p in a:
                if scriptindex.is_write(p) and p != "countdownVarID" and n(p) >= 0x4000:
                    self.vars[n(p)] = 0
                    self.unread[c] += 1
            if c == "RegisterPoketchApp":
                self.apps.add(v("appID" if "appID" in a else next(iter(a))))
            elif c == "SaveChosenStarter":
                self.vars[self.values["VAR_PLAYER_STARTER"]] = self.starter
            elif c == "GiveJournal":
                self.flags.add(self.values["FLAG_JOURNAL_ACQUIRED"])
            if c.startswith(("Give", "Enable", "Register", "Save", "Init")) and "Menu" not in c:
                self.engine[c] += 1

    def remove(self, who):
        """RemoveObject also sets the flag that keeps the object hidden."""
        events = self.index.events.get(self.index.headers[self.map]["events"]) or {}
        for i, e in enumerate(events.get("object_events", [])):
            if e.get("id") == who or str(i) == who:
                flag = self.number_of(e.get("hidden_flag") or 0)
                if flag:
                    self.flags.add(flag)

    # -- walking
    def init(self, kind):
        script = self.index.scripts.get(self.index.headers[self.map]["init"])
        return [x for x in script.init if x[0] == kind] if script else []

    def arrive(self, header):
        self.previous, self.map = self.map, header
        for var in [k for k in self.vars if self.index.consts.is_map_local_var(k)]:
            self.vars[var] = 0
        if header in self.spawns:           # TryUnlockFlyLocationByMap: Fly remembers the towns
            self.flags.add(self.spawns[header])
        compare, steps = self.compare, getattr(self, "steps", 0)
        for kind in ("OnTransition", "OnLoad", "OnResume"):
            for _, number, *_ in self.init(kind):
                self.run_id(number, header)
        self.compare, self.steps = compare, steps

    def visit(self, header, talk=True, skip=()):
        """One stop on the way: arrive by the door from the map before, then
        let everything happen that can."""
        self.arrive(header)
        doors = (self.index.events.get(self.index.headers[header]["events"]) or {}).get("warp_events", [])
        self.at = next(((int(w["x"]), int(w["z"])) for w in doors if w["dest_header_id"] == self.previous), self.at)
        for _ in range(8):
            before, here = self.state(), self.map
            for _, number, var, value, _ in self.init("FrameTable"):
                if self.map == here and var is not None and self.get(var) == value:
                    self.run_id(number, here)
            progress = self.values["VAR_DISTORTION_WORLD_PROGRESS"]
            for wait, number, then in self.engine_events.get(here, ()):
                if self.vars[progress] == self.values[wait]:
                    self.vars[progress] = self.values[then]
                    if number:
                        self.run_id(number, here)
            events = self.index.events.get(self.index.headers[here]["events"]) or {}
            for e in events.get("coord_events", []):
                if self.map == here and self.vars[self.number_of(e["var"])] == int(e["value"]) and e["script"] not in skip:
                    # A trigger several tiles long may ask which one was stepped
                    # on, and do nothing on one that is behind a wall (Sandgem's
                    # first), so walk along it until something happens.
                    untouched = self.state()
                    for i in range(int(e["width"]) * int(e["length"])):
                        self.at = (int(e["x"]) + i % int(e["width"]), int(e["z"]) + i // int(e["width"]))
                        self.run_id(int(e["script"]), here)
                        if self.map != here or self.state() != untouched:
                            break
            for e in events.get("object_events", []) + events.get("bg_events", []) if talk else ():
                number = e["script"] if isinstance(e["script"], int) else 0
                if self.map != here or number in skip or not 0 < number < 2000 or self.hidden(e):
                    continue
                self.at = (int(e["x"]), int(e["z"]) + 1)
                self.run_id(number, here)
            if self.map != here:
                self.arrive(here)
            if self.state() == before:
                break

    def step(self, step):
        """One word of PATH."""
        if step.startswith("+"):
            self.flags.add(self.values[step[1:]])
            return
        step, _, spot = step.partition("@")
        header, _, number = step.partition("#")
        header = "MAP_HEADER_" + header.upper()
        if number:
            if self.map != header:
                self.arrive(header)
            self.at = tuple(map(int, spot.split(","))) if spot else self.at
            self.run_id(int(number), header)
        else:
            self.visit(header)

    def number_of(self, name):
        return name if isinstance(name, int) else self.values[name]

    def hidden(self, event):
        flag = event.get("hidden_flag") or 0
        return self.number_of(flag) in self.flags if flag not in (0, "0") else False

    # -- checking
    def shows(self, marker):
        if "all" in marker:
            return all(self.shows(m) for m in marker["all"])
        if "badge" in marker:
            return marker["badge"] in self.badges
        if "flag" in marker:
            return self.values[marker["flag"]] in self.flags
        return self.vars[self.values[marker["var"]]] >= marker["at_least"]


def markers():
    """[(split, fight, win marker)] of the story fights a script records."""
    with open("docs/oxide/encounters/run-order.json", encoding="utf-8") as f:
        order = json.load(f)
    return [(s["split"], x.get("boss") or x["trainers"][0], x["won"]) for s in order["splits"] for x in s["fights"]
            if "won" in x and not x.get("optional")]


def replay(stop, **player):
    """The world just after the named stop of PATH, or on the way to it:
    "gardenia@route_205_south" is just before that map is first visited on the
    road to Gardenia, and "gardenia@route_205_south/2" before the second time."""
    name, _, place = stop.partition("@")
    place, _, nth = place.partition("/")
    left = int(nth or 1)
    world = World(**player)
    world.flags.add(world.values["FLAG_BAG_ACQUIRED"])      # StartNewSave, src/game_start.c
    world.run_id(9600, "MAP_HEADER_TWINLEAF_TOWN")
    for here, maps in PATH:
        for step in maps.split():
            if here == name and place == (step.partition("#")[0] if "@" in step else step):
                left -= 1
                if not left:
                    return world
            world.step(step)
        if here == name:
            if place:
                raise KeyError(f"the road to {name} does not visit {place} that often")
            return world
    raise KeyError(f"no stop called {name!r}; the stops are {', '.join(n for n, _ in PATH)}")
