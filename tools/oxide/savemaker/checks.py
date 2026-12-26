"""In-game checks played from made saves, one emulator each, side by side.

    python3 -m tools.oxide.savemaker.checks [--sheets folder] [name ...]

A check makes its save, plays the ordinary ROM and returns a list of
(what was looked at, whether it held). `--sheets` keeps the screens it saw.
"""
import argparse
import json
import os
import re
import sys
import time
import traceback

from tools.oxide.encounters import battlelog, calc_trainers, savefile
from tools.oxide.savemaker import save as writer
from tools.oxide.savemaker import wild
from tools.oxide.savemaker.make import make
from tools.oxide.savemaker.play import Game, each
from tools.oxide.savemaker.road import Road
from tools.oxide.savemaker.scenes import SCENES, act, judge

CHECKS = {}
VEILSTONE_GATE = "route_214_gate_to_veilstone_city"
STRONG = ("SPECIES_TURTWIG", 0, "strong")


def check(name, save, **more):
    """Registers a check under `name`; `save` and `more` are make()'s arguments."""
    def add(body):
        CHECKS[name] = (body, save, more)
        return body
    return add


def header(name):
    with open("generated/map_headers.txt", encoding="utf-8") as f:
        return [line.strip() for line in f].index("MAP_HEADER_" + name.upper())


def ask(game, *words):
    """Whether each of these was said since the last look, and a clean slate."""
    found = [(f"says: {w}", game.said(w)) for w in words]
    game.forget()
    return found


# -- the ferry ---------------------------------------------------------------
@check("ferry before HQ", ("candice", "snowpoint_city", 356, 246, "down"))
def ferry_before(game):
    game.talk()
    return [("the sailor keeps you in Snowpoint", game.where()[0] == header("snowpoint_city")),
            ("no voyage is recorded", not game.flag("FLAG_SAILED_TO_BATTLE_ZONE"))]


@check("ferry after HQ", ("saturn 2", "snowpoint_city", 356, 246, "down"))
def ferry_after(game):
    game.talk()
    game.fight()
    return [("the ship reaches the Fight Area", game.where()[0] == header("fight_area")),
            ("the voyage is recorded", game.flag("FLAG_SAILED_TO_BATTLE_ZONE"))]


# -- gates and people who hold the road --------------------------------------
def gate(game, column, opens):
    for _ in range(40):             # a man wanders the east column and can stand in the way
        game.step("down")
        if not game.free():
            game.talk()
            break
        if game.where()[2] > 6:
            break
        game.run(60)
    game.shot()
    held = ask(game, "Only Trainers with Veilstone") if not opens else []
    return held + [(f"column {column}: " + ("the corridor is open" if opens else "the policeman stops you"),
                    (game.where()[2] > 6) == opens)]


for _column in (4, 5, 6):
    for _stop, _opens in (("fantina", False), ("maylene", True)):
        check(f"Route 214 gate, column {_column}, after {_stop}", (_stop, VEILSTONE_GATE, _column, 4, "down"))(
            lambda game, column=_column, opens=_opens: gate(game, column, opens))


@check("the fossil man waits for Cycling Road", ("fantina@cycle_shop", "mining_museum", 6, 4, "up"))
def fossils_wait(game):
    game.talk()
    return ask(game, "Come back after riding that road")


@check("Psyduck and the SecretPotion", ("byron@route_210_south", "route_210_south", 560, 588, "up", *STRONG))
def psyduck(game):
    game.talk()
    found = ask(game, "Would you like to use the SecretPotion?", "deliver this Old Charm")
    game.walk(("up", 4))
    return found + [("the way north is open", game.where()[2] == 584)]


@check("Pal Park's double", ("byron@pal_park_lobby", "pal_park_lobby", 7, 19, "up", *STRONG))
def pal_park(game):
    game.run(60)                    # Oak speaks a moment after the player arrives
    fought = game.fight()
    found = [("Phobos and Deimos are fought together", fought == ["TRAINER_DUMMY_009", "TRAINER_DUMMY_050"]),
             ("both are recorded as beaten", all(game.beaten(t) for t in fought))]
    found += ask(game, "This is Pal Park!", "Dawn: Team Galactic, here too?", "Trainer Dawn sent out")
    game.walk(("up", 2))
    return found + [("the lobby is free again", game.where()[2] == 15 and game.free())]


for _row in (723, 724, 725, 726):
    @check(f"Barry holds Canalave's bridge, row {_row}", ("byron@pal_park_lobby", "canalave_city", 49, _row, "left", *STRONG))
    def bridge_held(game):
        game.walk(("left", 2))
        fought = game.fight()
        return ask(game, "Have you been to Pal Park yet?") + [
            ("he does not battle", not fought), ("you are put back east", game.where()[1] == 48)]


@check("Barry battles on Canalave's bridge", ("byron@canalave_city", "canalave_city", 49, 724, "left", *STRONG))
def bridge_battle(game):
    game.walk(("left", 2))
    fought = game.fight()
    game.walk(("left", 2))
    return [("he battles", fought == ["TRAINER_RIVAL_CANALAVE_CITY_TURTWIG"]), ("the bridge is open", game.where()[1] == 45)]


@check("Byron's gym before Iron Island", ("byron@iron_island", "canalave_city_gym", 16, 27, "up", *STRONG))
def gym_shut(game):
    game.step("up")
    game.fight()
    return ask(game, "Byron only takes challengers who", "Ask the sailor at the harbor") + [
        ("you are put back at the door", game.where()[2] == 27)]


@check("Byron's gym after Iron Island", ("byron@canalave_city_gym", "canalave_city_gym", 16, 27, "up", *STRONG))
def gym_open(game):
    return [("nobody stops you", game.walk(("up", 3)) == 3)]


# -- the ferry's far side, Stark Mountain and Mt. Coronet ---------------------
@check("Fight Area without the Beacon Badge", ("stark@fight_area", "fight_area", 620, 436, "right", *STRONG))
def fight_area(game):
    fought = game.fight()
    return [("no battle", not fought)] + ask(
        game, "Come with me, will ya?", "win my Beacon Badge first", "go get that Badge", "The name") + [
        ("Buck has gone", game.flag("FLAG_HIDE_FIGHT_AREA_BUCK"))]


@check("Volkner and Flint at the Fight Area", ("fight area tag@fight_area", "fight_area", 651, 428, "up", *STRONG))
def fight_area_tag(game):
    Road(game, "FIGHT_AREA", "Barry").meet("RIVAL")
    game.fight()
    found = [(f"{t} battles", t in game.fought) for t in ("TRAINER_LEADER_VOLKNER_FIGHT_AREA", "TRAINER_ELITE_FOUR_FLINT_FIGHT_AREA")]
    return found + ask(game, "Trainer Barry sent out", "Palmer: Huh? Ah! If it isn", "Battle Frontier challenge?") + [
        ("Buck's part does not play twice", not game.said("The name\u2019s Buck")), ("you can walk on", game.free())]


@check("the painted wall before Stark Mountain", ("stark@fight_area", "mt_coronet_2f", 7, 24, "up", *STRONG))
def wall_whole(game):
    game.talk()
    return ask(game, "seals off the way to the summit") + [("the way is shut", not game.step("up"))]


@check("Mars, then Jupiter", ("stark@stark_mountain_room_1", "stark_mountain_room_1", 20, 28, "up", *STRONG))
def commanders(game):
    fought = game.fight()
    return [("Mars, then Jupiter", fought == ["TRAINER_COMMANDER_MARS_STARK_MOUNTAIN", "TRAINER_COMMANDER_JUPITER_STARK_MOUNTAIN"])
            ] + ask(game, "But whatever she put down stays down", "still standing were restored to full health") + [
        ("they are gone", game.flag("FLAG_HIDE_STARK_MOUNTAIN_ROOM_1_TEAM_GALACTIC"))]


@check("Charon's arrest", ("stark@stark_mountain_room_3", "stark_mountain_room_3", 7, 16, "up", *STRONG))
def arrest(game):
    fought = game.fight()
    game.step("up")
    fought = fought or game.fight()
    game.fight()
    cap = game.said("90")
    return [("Charon battles", fought == ["TRAINER_SCIENTIST_CHARON_STARK_MOUNTAIN"])] + ask(game, "he has shattered a wall in Mt. Coronet", "My sums! All of them wrong!", "The way to the summit, it is open!") + [
        ("no level cap is announced", not cap)]


@check("Looker at the broken wall", ("spear pillar@mt_coronet_2f", "mt_coronet_2f", 10, 24, "right", *STRONG))
def wall_broken(game):
    game.step("right")
    game.fight()
    return ask(game, "It lies in pieces", "Obtained the Black Flute!", "You must stop Team Galactic!")


# -- Victory Road and Route 224 -----------------------------------------------
@check("Dawn in Victory Road", ("barry 6@victory_road_1f", "victory_road_1f", 15, 78, "up", *STRONG))
def victory_road(game):
    game.step("up")
    fought = game.fight()
    found = ask(game, "you\u2019ll have to get past me first!", "Go show the Elite Four your stuff!")
    game.step("up")
    return [("she battles", fought == ["TRAINER_DUMMY_779"])] + found + [("the way is open", game.where()[2] == 76)]


@check("Victory Road's side door before Barry 6", ("barry 6@pokemon_league/2", "victory_road_1f", 45, 34, "up", *STRONG))
def side_door_shut(game):
    game.talk()
    return ask(game, "Aim for the Pok\u00e9mon League!") + [("he does not move", not game.step("up"))]


@check("Victory Road's side door after Barry 6",
       ("cynthia@pokemon_league_elevator_to_aaron_room", "victory_road_1f", 45, 34, "up", *STRONG))
def side_door_open(game):
    game.walk(("up", 2))
    game.settle()
    return [("the door is free", game.where()[0] != header("victory_road_1f") or game.where()[2] < 34)]


# -- items and menus ----------------------------------------------------------
@check("another Repel when one wears off", ("gardenia", "route_204_south", 174, 748, "up"), party="strong", bag={"ITEM_REPEL": 5})
def repel(game):
    game.repel(1)
    game.walk(("down", 2))
    game.talk()
    return ask(game, "Would you like to use another one?") + [(f"one Repel is used, {game.count('ITEM_REPEL')} left", game.count("ITEM_REPEL") == 4)]


@check("another Super Repel lasts its 200 steps", ("gardenia", "route_204_south", 174, 748, "up"), party="strong", bag={"ITEM_SUPER_REPEL": 5})
def super_repel(game):
    game.repel(1)
    game.walk(("down", 2))
    game.talk()
    return [(f"200 steps, seen {game.repel_left()}", game.repel_left() == 200)]


@check("the Repel switch keeps weak Pokemon away", ("wake", "jubilife_city", 169, 763, "up"), party="strong", undo=[("FLAG_RECEIVED_REPEL_SWITCH", 1)])
def repel_switch(game):
    game.repel(40)
    game.press("l", after=120)
    game.press("a", after=40)
    met = wild.meet(game, "down", "up", 1, steps=150)
    left = game.repel_left()
    game.press("l", after=120)
    game.press("a", after=40)
    game.repel(0)
    after = wild.meet(game, "down", "up", 1)
    return [(f"150 steps in the grass meet nobody, seen {met}", not met), (f"a Repel at work keeps its 40 steps, seen {left}", left == 40),
            (f"switched off, somebody comes, seen {after}", bool(after))]


# Where the start menu finds the bag, and what follows once an item or a
# Pokemon is chosen. The save's bag holds the item first in its pocket.
MENU = {"Pocket PC": ["y"], "Pocket PC on R": ["r"], "Escape Rope": ["x", "down", "down", "a", "a", "a", "a"],
        "Dig": ["x", "down", "a", None, "a", "down", "a", "a"]}
KIT = dict(bag={"ITEM_ESCAPE_ROPE": 3, "ITEM_VS_SEEKER": 1}, register="ITEM_VS_SEEKER",
           party=[("SPECIES_GARCHOMP", ["MOVE_DIG", "MOVE_TACKLE"], None)])
REFUSAL = "use that here yet! Press on, or beat the Trainers here."


def use(game, what):
    game.forget()
    for key in MENU[what]:
        if key:
            game.press(key, after=70)
        else:
            game.run(120)
        game.listen()
        game.shot()
    game.run(120)
    game.listen()
    game.shot()


for _what in MENU:
    @check(f"the League refuses the {_what}", ("cynthia@pokemon_league_elevator_to_aaron_room",
                                              "pokemon_league_north_pokecenter_1f", 11, 5, "up"), **KIT)
    def league_lock(game, what=_what):
        game.walk(("up", 3))
        for _ in range(30):
            game.run(60)
            if game.header() == "pokemon_league_aaron_room":
                break
            game.walk(("up", 2))
        game.run(150)
        game.settle(300)
        game.shot()
        use(game, what)
        return [("Aaron's room is reached", game.header() == "pokemon_league_aaron_room")] + ask(
            game, "You can\u2019t use that here" if what == "Dig" else REFUSAL)


for _what in ("Escape Rope", "Dig"):
    @check(f"Mt. Coronet's tunnel refuses the {_what}", ("candice@mt_coronet_1f_tunnel_room", "mt_coronet_1f_north_room_1", 21, 60, "down"), **KIT)
    def tunnel_lock(game, what=_what):
        act(game, "mt_coronet_1f_north_room_1", "%21,61")
        use(game, what)
        return [("the tunnel is reached", game.header() == "mt_coronet_1f_tunnel_room")] + ask(game, "use that here yet!")


@check("Mars and Jupiter with a hurt party", ("stark@stark_mountain_room_1", "stark_mountain_room_1", 20, 28, "up"), level=100, quick=True, party=[
    ("SPECIES_MEWTWO", ["MOVE_ERUPTION", "MOVE_HEAT_WAVE", "MOVE_EARTH_POWER"], "ABILITY_MOLD_BREAKER"),
    ("SPECIES_GARCHOMP", None, None, 20, 8), ("SPECIES_LUCARIO", None, None, 0), ("SPECIES_GYARADOS", None, None, 50)])
def hurt_party(game):
    game.fight()
    second = game.parties.get("TRAINER_COMMANDER_JUPITER_STARK_MOUNTAIN", [])
    return [(f"the hurt are whole for Jupiter, {second}", len(second) == 4 and all(second[i][0] == second[i][1] for i in (1, 3))),
            ("the fallen one stays down", len(second) == 4 and second[2][0] == 0)]


@check("the Department Store sells a TM once", ("volkner", "veilstone_store_3f", 5, 4, "left"), money=900000)
def sold_once(game):
    before = game.count("ITEM_TM26")
    act(game, None, "a wait*2 a wait*2")
    listed = game.said("Earthquake")
    act(game, None, "down wait a wait*2 a wait*2 a wait*2 a wait*2 b wait*2 b wait*2 b wait*2")
    found = [("Earthquake is listed", listed), (f"one copy comes, seen {game.count('ITEM_TM26') - before}", game.count("ITEM_TM26") - before == 1)]
    act(game, None, "%7,8 wait %12,8 wait @5,4 left")
    game.forget()
    act(game, None, "a wait*2 a wait*3")
    return found + [("after leaving the floor the counter still lists Iron Tail", game.said("Iron Tail")), ("and not Earthquake", not game.said("Earthquake"))]


# -- wild Pokemon ------------------------------------------------------------
def table(name):
    """Every species the map's own encounter table can give on foot."""
    with open(f"res/field/encounters/encounters_{name}.json", encoding="utf-8") as f:
        return set(re.findall(r"SPECIES_\w+", json.dumps({k: v for k, v in json.load(f).items() if "rod" not in k and "surf" not in k})))


for _after, _map, _x, _z in (("wake", "amity_square", 38, 27), ("wake", "verity_lakefront", 88, 847), ("wake", "sandgem_town", 177, 847),
                             ("wake", "jubilife_city", 169, 763), ("wake", "floaroma_town", 172, 642), ("wake", "solaceon_town", 554, 658),
                             ("wake", "pastoria_city", 594, 850), ("volkner", "resort_area", 816, 450), ("volkner", "sunyshore_city", 856, 738),
                             ("volkner", "pokemon_league", 840, 580)):
    @check(f"the new grass in {_map}", (_after, _map, _x, _z, "up"))
    def grass(game, name=_map):
        met = [who for who, _ in wild.meet(game, "down", "up", 4)]
        return [(f"4 walks meet the table's own: {' '.join(met)}", len(met) == 4 and set(met) <= table(name))]


@check("the Lakefront's grass before the starter", ("roark@verity_lakefront", "verity_lakefront", 88, 847, "up"), party=[])
def bare_grass(game):
    return [("nothing is met in 150 steps", not wild.meet(game, "down", "up", 1, steps=150))]


for _where, _map, _x, _z, _ways in (("Lost Tower", "route_209_lost_tower_2f", 8, 11, ("left", "right")), ("Lost Tower", "route_209_lost_tower_4f", 8, 8, ("left", "right")),
                                    ("Route 209", "route_209", 556, 696, ("left", "right"))):
    @check(f"a catch in {_map}", ("fantina", _map, _x, _z, "up"), bag={"ITEM_MASTER_BALL": 5}, party=["SPECIES_KOFFING"])
    def caught(game, where=_where, ways=_ways):
        met = wild.meet(game, *ways, 1)
        wild.catch(game)
        team = game.look()["party"]
        return [(f"{met} is caught, party {[m['species'] for m in team]}", len(team) == 2),
                (f"it was met at {team[-1]['met_location']}", len(team) == 2 and team[-1]["met_location"] == where)]


@check("Pickup finds something after a wild battle", ("gardenia", "route_203", 233, 748, "up"), level=20,
       party=["SPECIES_SNORLAX"] + [("SPECIES_PHANPY", None, "ABILITY_PICKUP")] * 5)
def pickup(game):
    with open("include/data/pickup.h", encoding="utf-8") as f:
        table = {i.replace("_", " ").title() for i in re.findall(r"ITEM_(\w+)", f.read())}
    found, won = [], 0
    while not found and won < 12:       # each empty hand has a tenth of a chance a battle
        if not wild.find(game, None, "up", "down", tries=1, start=won):
            break
        game.fight()
        won += 1
        found = [m["item"] for m in game.look()["party"] if m["item"]]
    return [(f"{won} wild battles, then held: {' '.join(found) or 'nothing'}", bool(found) and set(found) <= table)]


@check("Thief keeps what a wild Pokemon held", ("candice", "route_211_west", 358, 529, "up"),
       party=[("SPECIES_WEAVILE", ["MOVE_THIEF"])])
def stolen(game):
    met = wild.find(game, "SPECIES_VULPIX", "up", "down")        # every one of them holds a Rawst Berry
    game.fight()
    held = game.look()["party"][0]["item"]
    return [(f"a wild Vulpix is met ({met}), and after the battle the thief holds {held}", held == "Rawst Berry")]


@check("a trainer's Switcheroo gives the item back after the battle", ("roark", "route_205_south", 215, 621, "up"), level=30,
       party=[("SPECIES_SNORLAX", ["MOVE_LICK"], None, None, 0, "ITEM_LEFTOVERS")])
def swapped(game):
    game.talk()                         # Picnicker Siena, whose Linoone hands over an Iron Ball
    for _ in range(80):                 # her foes are left whole until it has been used
        game.listen()
        if game.said("obtained one Iron Ball"):
            break
        game.press("a", after=30)
    game.fight()
    held = game.look()["party"][0]["item"]
    return [("Siena is fought", "TRAINER_PICNICKER_SIENA" in game.fought),
            ("Linoone's Switcheroo is used", bool(game.said("obtained one Iron Ball"))),
            (f"after the battle mine holds {held}", held == "Leftovers")]


for _full in (False, True):
    @check(f"an item handed over with Trick, {'to the box' if _full else 'to the party'}", ("roark", "route_201", 118, 853, "left"), level=40, bag={"ITEM_MASTER_BALL": 5},
           party=[("SPECIES_ALAKAZAM", ["MOVE_TRICK"], None, None, 0, "ITEM_ORAN_BERRY")] + ["SPECIES_SNORLAX"] * 5 * _full)
    def handed(game, full=_full):
        met = wild.find(game, "SPECIES_WOOLOO", "left", "right")
        for _ in range(60):             # the menu, then Fight, Trick and its target until it is out
            game.listen()
            if done := game.said("used Trick!"):
                break
            game.press("a", after=60) if game.said("What will") else game.run(30)
        game.heard.clear()
        game.run(400)                   # the turn plays out; the next "What will" is the catch's
        wild.catch(game)
        now = game.look()
        caught = now["boxes"][0] if full else now["party"][-1]
        return [(f"Trick is used on a wild Wooloo ({met}, {done}), then it is caught: {caught['species']}", bool(met and done) and caught["species"] == "SPECIES_WOOLOO"),
                (f"mine holds {now['party'][0]['item']}, the caught one {caught['item']}", now["party"][0]["item"] == "Oran Berry" and not caught["item"])]


def share(game, wanted, ways, count=8):
    met = wild.meet(game, *ways, count)
    return met, sum(who == wanted or sex == wanted for who, sex in met)


# Each with its Pokemon in front, and once without: (map, tile, the lead, its ability, what it draws)
DRAWN = {"Flash Fire": (("gardenia", "oreburgh_mine_b1f", 16, 18, "up"), "SPECIES_VULPIX", "SPECIES_MAGBY"),
         "Lightning Rod": (("gardenia", "route_203", 233, 748, "up"), "SPECIES_RHYHORN", "SPECIES_SHINX")}
for _ability, (_save, _lead, _wanted) in DRAWN.items():
    for _with in (True, False):
        @check(f"{_ability} {'in front' if _with else 'away'}", _save, level=20,
               party=[(_lead, None, "ABILITY_" + _ability.upper().replace(" ", "_"), 0)] * _with + ["SPECIES_SNORLAX"])
        def drawn(game, wanted=_wanted, there=_with):
            met, seen = share(game, wanted, ("down", "up"))
            return [(f"{seen} of {len(met)} are {wanted}", len(met) == 8 and (seen >= 2 if there else seen <= 2))]


for _with in (True, False):
    @check(f"Sticky Hold {'in front' if _with else 'away'}", ("fantina", "route_203", 220, 749, "right"), bag={"ITEM_OLD_ROD": 1}, register="ITEM_OLD_ROD",
           party=[("SPECIES_MUK", None, "ABILITY_STICKY_HOLD", 0)] * _with + ["SPECIES_SNORLAX"])
    def bites(game, there=_with):
        met = wild.fish(game, 16)
        seen = sum(m is not None for m in met)
        return [(f"{seen} of 16 casts bite", seen >= 6 if there else 0 < seen <= 6)]

@check("Cute Charm in front", ("gardenia", "jubilife_city", 169, 763, "up"), level=20, party=[("SPECIES_SKITTY", None, "ABILITY_CUTE_CHARM", 0), "SPECIES_SNORLAX"])
def charmed(game):
    lead = game.look()["party"][0]
    lead, met = wild.sex(lead["species"], lead["personality"]), [g for _, g in wild.meet(game, "down", "up", 10)]
    return [(f"the lead is {lead}, met {met}", sum(g not in (None, lead) for g in met) >= 6)]


for _sea, _save, _form in (("west", ("maylene", "route_205_south", 206, 653, "left"), 0), ("east", ("volkner", "route_222", 731, 796, "down"), 1)):
    @check(f"Shellos fished in the {_sea}", _save, bag={"ITEM_GOOD_ROD": 1}, register="ITEM_GOOD_ROD", party=["SPECIES_SNORLAX"])
    def shellos(game, form=_form):
        met = [m for m in wild.fish(game, 14, lambda g: (wild.foe(g)[0], wild.form(g))) if m]
        forms = [f for who, f in met if who in ("SPECIES_SHELLOS", "SPECIES_GASTRODON")]
        return [(f"{len(met)} fish ({' '.join(sorted({who[8:].title() for who, _ in met}))}), the Shellos of form {forms}", bool(forms) and set(forms) == {form})]


# -- battles fought in earnest, with nobody's HP touched ------------------------
def eats(name, item, hp, level, words):
    @check(name, ("gardenia", "route_202", 166, 814, "up"), level=level, undo=["TRAINER_YOUNGSTER_TRISTAN"],
           party=[("SPECIES_SNORLAX", ["MOVE_TACKLE"], None, hp, 0, item), ("SPECIES_MEWTWO", ["MOVE_CONFUSION"], None)])
    def held(game):
        game.press("a", after=60)
        game.fight(hurry=False)
        first = game.look()["party"][0]
        return ask(game, words) + [("never asks to switch", not game.said("Will you switch")), (f"fought {game.fought}", len(game.fought) == 1),
                                   (f"it holds {first['item']} again", (first["item"] or "").replace(" ", "_").upper() == item[5:])]


eats("a Sitrus Berry comes back", "ITEM_SITRUS_BERRY", 25, 9, "Sitrus Berry")


@check("the comeback spin from real deaths", ("gardenia", "route_202", 184, 804, "right"), level=9, undo=["TRAINER_YOUNGSTER_LOGAN", ("FLAG_NUZLOCKE_RULES", 1)],
       party=[("SPECIES_MAGIKARP", ["MOVE_SPLASH"], None, 1, 0, None, met) for met in (17, 18, 19)] + [("SPECIES_MEWTWO", ["MOVE_CONFUSION"], None)])
def spin(game):
    game.press("a", after=60)
    game.fight(hurry=False)
    fell = [m["hp"][0] for m in game.look()["party"]]
    act(game, "route_202", "%174,800")
    act(game, "jubilife_city", "%164,751")
    game.forget()
    act(game, "jubilife_tv_1f", "&ACE_TRAINER_SNOW_F+ play play")
    team = game.look()["party"]
    return [(f"three fell: {fell}, fought {game.fought}", fell[:3] == [0, 0, 0]),
            (f"the prize joins: {[(m['species'], m['met_location'], m['level']) for m in team]}, after {' / '.join(h for h in game.heard if len(h) > 14)[:900]}",
             len(team) == 5)]


for _name, (_save, _do, _want, _more) in SCENES.items():
    check(_name, _save, **{"party": "strong", **_more})(
        lambda game, header=_save[1], do=_do, want=_want: judge(game, header, do, want))


KEEPER_LAST = "you. Go the rest of the way for them."
# The Lost Tower's graves: docs/oxide/lost-tower-keeper.md. Each of the lost is
# a species, its nickname, its level, the trainer it fell against, and that
# trainer's Pokemon by slot, where 7 is poison and the like. No trainer: the
# log has nothing on it. Out of order on purpose, since the stones go by level.
FALLEN = (
    ("SPECIES_STARAPTOR", "Biscuit", 44, "TRAINER_LEADER_ROARK", 0),
    ("SPECIES_GOLBAT", "Vlad", 30, None, None),
    ("SPECIES_LUXRAY", None, 20, "TRAINER_LEADER_GARDENIA", 7),
    ("SPECIES_GYARADOS", None, 31, None, None),
    ("SPECIES_BIBAREL", "Plank", 25, None, None),
    ("SPECIES_ROSERADE", None, 40, "TRAINER_LEADER_FANTINA", 2),
    ("SPECIES_GARDEVOIR", None, 35, None, None),
)


def crowd(count):
    """`count` of the lost, the last of them the highest level."""
    return (("SPECIES_STARAPTOR", "Biscuit", 60, None, None),) + tuple(
        ("SPECIES_BIBAREL", None, 5 + i // 2, None, None) for i in range(count - 1))


def bury(fallen):
    """Marks `fallen` as lost, one in the party and the rest in the boxes, with
    the battles they fell in."""
    def edit(made, level, trainer):
        ids = calc_trainers._tables(".")["ids"]
        names = savefile._tables()["species"]
        mons = [writer.pokemon(species, at, trainer, i, nickname=nickname, fallen=True)
                for i, (species, nickname, at, _, _) in enumerate(fallen)]
        alive = writer.pokemon("SPECIES_LUCARIO", level, trainer, 80)
        made.party([alive] + mons[:1])
        made.box([writer.pokemon("SPECIES_EEVEE", level, trainer, 81)] + mons[1:])
        for raw, (species, _, at, foe, slot) in zip(mons, fallen):
            if foe:
                with open(f"res/trainers/data/{foe[8:].lower()}.json", encoding="utf-8") as f:
                    team = json.load(f)["party"]
                made.battles.append({
                    "trainer_a": ids[foe], "turns": 5, "flags": battlelog.FLAG_WON, "split": 0,
                    "player": [names.index("SPECIES_LUCARIO"), names.index(species)], "player_pid8": [1, raw[0]],
                    "player_levels": [level, at], "opponents": [names.index(m["species"]) for m in team],
                    "opponent_levels": [m["level"] for m in team], "ko_of_opponent": [0] * len(team),
                    "ko_of_player": [battlelog.NONE, slot]})
    return edit


def tower(floor, x, z, fallen=()):
    """A save on that floor of the Lost Tower, facing up."""
    return ("maylene", f"route_209_lost_tower_{floor}f", x, z, "up", "SPECIES_TURTWIG", 0, None, None, 50000,
            bury(fallen))


def hear(game, lines, last, limit=12):
    """Reads a scene through to the message holding `last`, closes it, and
    returns which of `lines` were said, and whether the player can walk again.
    Each is looked for as its message stands, since the next writes over it."""
    heard = set()
    for _ in range(limit):
        game.press("a", after=100)
        game.shot()
        heard |= game.on_screen((*lines, last))
        if last in heard:
            break
    game.press("a", after=100)
    before = game.where()
    moved = False
    for key in ("down", "left", "right"):
        game.walk((key, 2))
        moved = moved or game.where() != before
    return [(f"it says: {line}", line in heard) for line in (*lines, last)] + [
        ("the scene ends and lets the player go", moved)]


@check("the Lost Tower's keeper, nobody lost", tower(1, 7, 6))
def keeper_none(game):
    return hear(game, [], "May I never have to carve one.")


@check("the Lost Tower's keeper, one lost", tower(1, 7, 6, FALLEN[:1]))
def keeper_one(game):
    return hear(game, ["One of your own rests here."], KEEPER_LAST)


@check("the Lost Tower's keeper, seven lost", tower(1, 7, 6, FALLEN))
def keeper_seven(game):
    return hear(game, ["7 of your own rest here.", "The last stone is on floor 2."], KEEPER_LAST)


@check("the Lost Tower's graves, a blank stone", tower(1, 7, 10))
def grave_blank(game):
    return hear(game, [], "Nothing is carved on this stone.")


@check("the Lost Tower's graves, the lowest level on the first stone", tower(1, 7, 10, FALLEN))
def grave_first(game):
    return hear(game, ["LUXRAY, level 20.", "First met: Route 201.", "Fell in battle against"], "Leader Gardenia.")


@check("the Lost Tower's graves, a loss in this very tower", ("fantina", "route_209_lost_tower_2f", 8, 11, "up"), level=60, undo=[("FLAG_NUZLOCKE_RULES", 1)],
       party=[("SPECIES_MAGIKARP", ["MOVE_SPLASH"], None, 1), ("SPECIES_SNORLAX", ["MOVE_BODY_SLAM"])])
def grave_real(game):
    act(game, "route_209_lost_tower_2f", "a linger wait linger %11,3")
    act(game, "route_209_lost_tower_1f", "@7,10")
    game.step("up")
    fell = [m["hp"] for m in game.look()["party"]]
    return [(f"beside {game.fought} the Magikarp falls: {fell}", fell[0][0] == 0 and bool(game.fought))] + hear(
        game, ["MAGIKARP, level 60.", "First met:", "Fell to the"], "Youngster Oliver.")


@check("the Lost Tower's graves, the seventh on the second floor", tower(2, 13, 6, FALLEN))
def grave_seventh(game):
    return hear(game, ["Biscuit the STARAPTOR, level 44.", "Fell to the NACLSTACK of"], "Leader Roark.")


@check("the Lost Tower's graves, the stone that hides an item", tower(2, 10, 14, crowd(14)))
def grave_item(game):
    return hear(game, ["Biscuit the STARAPTOR, level 60."], "First met: Route 201.")


@check("the Lost Tower's graves, the first big tomb", tower(2, 8, 7, crowd(58)))
def grave_tomb(game):
    return hear(game, ["Biscuit the STARAPTOR, level 60."], "First met: Route 201.")


# Mira asks before she comes along (Ian, 2026-12-25), and nobody else is in the cave until then.
@check("Mira waits for a player who says no", ("fantina@hearthome_city", "wayward_cave_1f", 72, 15, "up"), undo=[("FLAG_UNK_0x0A74", 1)])
def mira_waits(game):
    road = Road(game, "WAYWARD_CAVE_1F", "Fantina")
    mira, first = (next(i for i, o in enumerate(road.events["object_events"]) if o["id"] == "LOCALID_" + who)
                   for who in ("MIRA", "GRUNT_WAY_OUT_1"))
    for _ in range(8):              # she wanders
        x, z, _ = game.objects()[mira]
        beside = {(x, z + 1): "up", (x, z - 1): "down", (x + 1, z): "left", (x - 1, z): "right"}
        if game.where()[1:] in beside or road.travel(beside, limit=40):
            game.step(beside.get(game.where()[1:], "up"))
            game.press("a", after=40)
            if not game.free():
                break
    game.talk(key="b")
    return ask(game, "I counted eight", "hide here and wait") + [
        ("no battle", not game.fought), ("nobody walks behind", not game.followers()),
        ("Team Galactic is not there", first not in game.objects()), ("you can walk on", game.free())]


# Volkner's gym battle is a double against him alone (Ian, 2026-12-24), and
# he turns away a player with fewer than two Pokemon able to fight.
VOLKNER_ROOM = ("volkner@sunyshore_city_gym_room_3", "sunyshore_city_gym_room_3", 11, 4, "up")


@check("Volkner turns away a single Pokemon",
       VOLKNER_ROOM + ("SPECIES_TURTWIG", 0, [("SPECIES_GARCHOMP", ["MOVE_DRAGON_CLAW"])], 100))
def volkner_one(game):
    game.talk()
    return ask(game, "Come back with two that can fight.") + [
        ("no battle", "TRAINER_LEADER_VOLKNER" not in game.fought), ("you can walk on", game.free())]


@check("Volkner fights as a double", VOLKNER_ROOM + STRONG)
def volkner_double(game):
    game.talk()
    return [("he battles", "TRAINER_LEADER_VOLKNER" in game.fought)] + ask(
        game, "LANTURN and VIKAVOLT!", "the Beacon Badge from Volkner.") + [("you can walk on", game.free())]


# The end of Route 224 (Ian, 2026-12-25; docs/oxide/marley-build.md): three Pokemon each,
# picked on the Battle Frontier's screen, and the party of six put back together after it.
BLAZE = ["MOVE_ERUPTION", "MOVE_HEAT_WAVE", "MOVE_EARTH_POWER"]
FRAIL = [("SPECIES_KOFFING", ["MOVE_TACKLE"], None, 30), ("SPECIES_PONYTA", ["MOVE_TACKLE"], None, 40), ("SPECIES_MAGIKARP", ["MOVE_SPLASH"])]
SIX = [("SPECIES_MEWTWO", BLAZE, "ABILITY_MOLD_BREAKER"), *FRAIL[:2], ("SPECIES_LUGIA", BLAZE, "ABILITY_MOLD_BREAKER"),
       ("SPECIES_HO_OH", BLAZE, "ABILITY_MOLD_BREAKER"), FRAIL[2]]
AT_TABLET = ("cynthia", "route_224", 901, 496, "right")
WON_ROAD = [("TRAINER_DUMMY_125", 1), ("FLAG_UNK_0x0A71", 1), ("FLAG_TRAVELED_WITH_MARLEY", 1)]
WON_THREE = WON_ROAD + [("TRAINER_RILEY_ROUTE_224", 1), ("TRAINER_BUCK_ROUTE_224", 1), ("VAR_ROUTE_224_STATE", 2)]


def to_picking(game, who="RILEY"):
    """Through Marley's call and up to the picking screen, by saying yes."""
    road = Road(game, "ROUTE_224", "Barry")
    road.travel({(904, 496)})
    road.travel({(910, 493)} if who == "RILEY" else {(911, 494)})
    game.step("up")
    for _ in range(40):
        game.press("a", after=50)
        game.listen()
        if game.said("Choose Pok\u00e9mon and confirm."):
            break
    game.run(60)


def pick(game, *slots):
    at = 0
    for slot in slots:
        for way, count in (("down", slot // 2 - at // 2), ("up", at // 2 - slot // 2), ("right", slot % 2 - at % 2), ("left", at % 2 - slot % 2)):
            for _ in range(count):
                game.press(way, after=10)
        at = slot
        game.press("a", after=40)
        game.press("a", after=60)
        game.shot()


def health(game):
    return [(m["species"][8:], *m["hp"]) for m in game.look()["party"]]


@check("three each at the tablet, won with one of the picks lost", AT_TABLET + ("SPECIES_TURTWIG", 0, SIX, 100), undo=WON_ROAD, quick=True)
def three_each(game):
    before = health(game)
    to_picking(game)
    pick(game, 5, 3, 0)
    game.press("a", after=60)           # the cursor has gone to CONFIRM
    game.forget()
    hit = []
    for _ in range(150):                # Magikarp opens, and the battle takes its course until it falls
        battle = game.battle()
        if battle:
            hit = [m["hp"] for m in battle["player_party"] if m]
            if hit[0][0] == 0:
                break
        game.press("a", after=30)
    fallen = len(hit) == 3 and hit[0][0] == 0
    game.fight(shots=True)
    after = health(game)
    return [(f"three went in, Magikarp first and down: {hit}", fallen and hit[0][1] == before[5][2]),
            (f"they are fought together: {game.fought}", game.fought == ["TRAINER_RILEY_ROUTE_224", "TRAINER_BUCK_ROUTE_224"]),
            ("both are recorded as beaten", all(game.beaten(t) for t in game.fought)),
            (f"the six are in their old order: {after}", [m[0] for m in after] == [m[0] for m in before]),
            ("Magikarp is down and the two at home were healed and unharmed", after[5][1] == 0 and all(after[i][1] == after[i][2] for i in (1, 2, 4)))
            ] + ask(game, "They moved as one", "I think it\u2019s waiting for you") + [("you can walk on", game.free())]


@check("three each at the tablet, lost with three left out", AT_TABLET + ("SPECIES_TURTWIG", 0, SIX[:1] + FRAIL + SIX[3:5], 20), undo=WON_ROAD, quick=True)
def three_lost(game):
    to_picking(game, "BUCK")
    pick(game, 1, 2, 3)
    game.press("a", after=60)
    game.forget()
    fought = game.fight(hurry=False, shots=True)
    return [(f"both battle: {fought}", len(fought) == 2), ("neither is recorded as beaten", not any(game.beaten(t) for t in fought)),
            ("the player is off the road", game.where()[0] != header("route_224")), (f"the six are in their old order: {health(game)}",
             [m[0] for m in health(game)] == ["MEWTWO", "KOFFING", "PONYTA", "MAGIKARP", "LUGIA", "HO_OH"])] + ask(game, "blacked out")


@check("three each at the tablet, called off on the picking screen", AT_TABLET + ("SPECIES_TURTWIG", 0, SIX, 100), undo=WON_ROAD)
def three_off(game):
    to_picking(game)
    pick(game, 2)
    for _ in range(3):
        game.press("b", after=60)
    game.talk()
    return [("no battle", not game.fought), ("you can walk on", game.free()), ("Riley is not beaten", not game.beaten("TRAINER_RILEY_ROUTE_224")),
            (f"the six are as they were, healed: {health(game)}", all(now == most for _, now, most in health(game)))]


@check("the tablet turns away a pick of two", AT_TABLET + ("SPECIES_TURTWIG", 0, SIX, 100), undo=WON_ROAD)
def three_short(game):
    to_picking(game)
    pick(game, 2, 0)
    for _ in range(3):              # below the last of the party stands CONFIRM
        game.press("down", after=10)
    game.shot()
    game.press("a", after=60)
    game.shot()
    game.listen()
    return ask(game, "Three Pok\u00e9mon are needed") + [("no battle begins", not game.battle() and not game.free())]


def thank(game, name=True):
    """Writes the letter under the cursor on the tablet, or leaves it bare, and
    stays with the scene until the map is free again or a nickname is asked."""
    Road(game, "ROUTE_224", "Barry").travel({(908, 492)})
    game.step("up")
    game.press("a", after=60)
    for _ in range(12):
        game.listen()
        game.shot()
        if game.said("BACK") or game.said("OK"):
            break
        game.press("a", after=90)
    game.run(120)
    game.shot()
    if name:
        game.press("a", after=30)
    game.press("start", after=30)
    game.press("a", after=200)
    game.shot()


@check("the tablet, and Shaymin joins", AT_TABLET + ("SPECIES_TURTWIG", 0, SIX[:5], 71), undo=WON_THREE + [("FLAG_TRAVELED_WITH_MIRA", 1)], quick=True)
def shaymin_joins(game):
    thank(game)
    for _ in range(40):
        game.listen()
        game.shot()
        if game.said("nickname"):
            break
        game.press("a", after=90)
    for _ in range(4):              # the question about a nickname types itself out first
        game.press("b", after=60)
    game.talk(key="b")
    new = game.look()["party"][-1]
    return ask(game, "Marley: Thank you", "was joined by") + [
        (f"Shaymin at 71 with Seed Flare: {new['species']} {new['level']} {new['moves']} from {new['met_location']}",
         (new["species"], new["level"], new["moves"][0], new["met_location"]) == ("SPECIES_SHAYMIN", 71, "Seed Flare", "Flower Paradise")),
        ("the Gracidea", game.count("ITEM_GRACIDEA") == 1), ("you can walk on", game.free())]


@check("the tablet with a full party, and Shaymin waits", AT_TABLET + ("SPECIES_TURTWIG", 0, SIX, 71), undo=WON_THREE, quick=True)
def shaymin_waits(game):
    thank(game)
    game.talk()
    return [("the party is as it was", [m["species"] for m in game.look()["party"]] == [m[0] for m in SIX]), ("you can walk on", game.free()),
            ("Shaymin stands there", 16 in game.objects()), ("it has not joined", not game.flag("FLAG_CAUGHT_SHAYMIN"))]


@check("Shaymin joins later, once there is room", AT_TABLET + ("SPECIES_TURTWIG", 0, SIX[:2], 71),
       undo=WON_THREE + [("FLAG_WROTE_ON_ROUTE_224_TABLET", 1)], quick=True)
def shaymin_later(game):
    alone = [i for i in (21, 24, 25, 26) if i in game.objects()]
    Road(game, "ROUTE_224", "Barry").meet("SHAYMIN")
    return [(f"nobody else is left there: {alone}", not alone), ("it has joined", [m["species"] for m in game.look()["party"]][2:] == ["SPECIES_SHAYMIN"]),
            ("it is gone from the tablet", 16 not in game.objects()), ("you can walk on", game.free())]


@check("two Pokemon are enough for the three each", AT_TABLET + ("SPECIES_TURTWIG", 0, SIX[3:5], 100), undo=WON_ROAD, quick=True)
def three_with_two(game):
    to_picking(game)
    pick(game, 1, 0)
    game.press("a", after=60)
    fought = game.fight(shots=True)
    return [(f"both battle: {fought}", len(fought) == 2), (f"the two are in their old order: {health(game)}", [m[0] for m in health(game)] == ["LUGIA", "HO_OH"])
            ] + ask(game, "They moved as one") + [("you can walk on", game.free())]


# Rotom's TV by the clock, which the emulator takes from this process's own.
CLOCK = {"the Gracidea by day": 12, "the Gracidea by night": 22}
for _hour, _stop, _wakes in ((23, "fantina", False), (12, "maylene", False), (19, "maylene", False),
                             (20, "maylene", True), (2, "maylene", True)):
    _name = f"Rotom's TV at {_hour}:00 after {_stop.title()}"
    CLOCK[_name] = _hour

    @check(_name, (_stop, "old_chateau_back_middle_west_room", 11, 4, "up"))
    def tv(game, wakes=_wakes):
        game.press("a", after=40)
        game.talk(key="b")          # B says no to thumping it
        said = " ".join(game.heard)
        return [("the TV holds a Pokemon", ("Want to thump the TV?" in said) == wakes),
                ("the TV only stares", ("malevolent feel" in said) != wakes)]


def set_clock(hour):
    """Shifts this process's time zone, so the emulator's clock starts in `hour`."""
    ahead = (hour - time.gmtime().tm_hour + 12) % 24 - 12
    os.environ["TZ"] = f"XXX{-ahead:+d}"
    time.tzset()


def play(name, sheets):
    body, save, more = CHECKS[name]
    if name in CLOCK:
        set_clock(CLOCK[name])
    try:
        with Game(make(*save, **more)[0]) as game:
            game.boot()
            game.shot()
            found = body(game)
            game.watch()
            if game.hurt:
                found.append((f"the game's memory is damaged: {game.hurt}", False))
            if sheets:
                game.sheet(os.path.join(sheets, name.replace(" ", "_").replace(",", "") + ".png"))
        return name, found
    except Exception:
        return name, [(traceback.format_exc(), False)]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("names", nargs="*", help="part of a check's name; none plays them all")
    ap.add_argument("--sheets")
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    args = ap.parse_args()
    wanted = [n for n in CHECKS if not args.names or any(p.lower() in n.lower() for p in args.names)]
    if args.sheets:
        os.makedirs(args.sheets, exist_ok=True)
    bad = 0
    for name, found in each(play, [(n, args.sheets) for n in wanted], args.jobs):
        for what, held in found:
            bad += not held
            print(f"{'ok  ' if held else 'FAIL'}  {name}: {what}", flush=True)
    print("all passed" if not bad else f"{bad} failed")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
