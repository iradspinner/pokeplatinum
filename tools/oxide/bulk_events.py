#!/usr/bin/env python3
"""Rewrite every remaining changed map's events from the base ROM, in bulk.

Platinum Oxide project. import_base_rom.py's events pass only takes maps where
the edit stands alone; this takes the rest, including the ones that gain or lose
events, by writing the whole json from the base ROM's record.

New object events need an `id`, because that is what generates the LOCALID_*
constants scripts use. Existing ids are kept so nothing already referenced moves;
anything new gets LOCALID_OBJECT_<n>, which is honest about being generated and
can be renamed once someone reads what the object is for.

Usage:
    python3 tools/oxide/bulk_events.py [--dry-run]

Run from the repository root.
"""
import argparse
import json
import os
import sys

ROOT = os.getcwd()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import import_base_rom as imp  # noqa: E402
import jsonstyle  # noqa: E402

# Event files that deliberately gained events the base ROM does not have, and
# must not be rewritten from it. Each already carries every base ROM edit to
# its existing events; rewriting would keep those and drop the additions.
DIVERGED = {
    "events_victory_road_1f": "the level 71 Lucas and Dawn fight at the start of "
                              "Victory Road adds the counterpart and a trigger "
                              "(docs/oxide/battle-zone-plan.md); then the gauntlet "
                              "line between its two halves, three coord events "
                              "(docs/oxide/gauntlets.md)",
    "events_pastoria_city_north_house": "the clown the base ROM added moved to the "
                                        "Restaurant with its gift (Ian, 2026-09-25)",
}
# The gift clowns the base ROM added are gone (Ian, 2026-09-27).
DIVERGED.update({
    f"events_{m}": "the gift clown the base ROM added removed (Ian, 2026-09-27)"
    for m in ("sandgem_town_house", "jubilife_city_south_house_1f", "oreburgh_city_middle_house",
              "floaroma_town_middle_house", "floaroma_meadow_house", "eterna_city_condominiums_1f",
              "solaceon_town_northeast_house", "veilstone_city_northeast_house",
              "canalave_library_2f")
})
# The teleporting Abra the base ROM added are hidden behind FLAG_HIDE_TELEPORT_ABRA,
# town teleporters and dungeon shortcuts alike; the gym shortcuts stay (Ian,
# 2026-09-27; docs/oxide/pocket-pc.md).
DIVERGED.update({
    f"events_{m}": "the teleporting Abra the base ROM added is hidden (Ian, 2026-09-27)"
    for m in (
    "canalave_city",
    "celestic_town",
    "eterna_city",
    "fight_area",
    "floaroma_town",
    "hearthome_city",
    "jubilife_city",
    "mt_coronet_6f",
    "mt_coronet_outside_north",
    "mt_coronet_outside_south",
    "oreburgh_city",
    "pastoria_city",
    "pokemon_league",
    "resort_area",
    "route_207",
    "route_221",
    "route_224",
    "sandgem_town",
    "snowpoint_city",
    "solaceon_town",
    "stark_mountain_outside",
    "stark_mountain_room_2",
    "sunyshore_city",
    "survival_area",
    "turnback_cave_entrance",
    "turnback_cave_giratina_room",
    "twinleaf_town",
    "veilstone_city",
    )
})
# The base ROM's free evolution stones are gone (Ian, 2026-09-27): Galactic HQ
# B2F loses the nine stone balls appended to the end of its object list.
# Officer Hesperid is a male grunt (Ian, 2026-11-02; docs/oxide/hq-split.md):
# his Mt. Coronet 6F object wears the male grunt's sprite, as at Lake Valor.
DIVERGED["events_mt_coronet_6f"] += (
    "; then Officer Hesperid in the male grunt's sprite (Ian, 2026-11-02)")
DIVERGED["events_galactic_hq_b2f"] = (
    "the nine evolution stone balls the base ROM added removed (Ian, 2026-09-27)")
# Ian's approved stone plan (2026-09-27, from the balance track's stone census):
# thirteen stone finds go, and the Oreburgh Mine B2F ball the base ROM added
# holds an Everstone rather than an Old Amber.
for _m, _why in (
    ("fuego_ironworks_building", "its Fire Stone ball removed"),
    ("stark_mountain_room_2", "its hidden Fire Stone removed"),
    ("route_230", "its hidden Water Stone removed"),
    ("resort_area", "its copy of Route 229's hidden Thunder Stone removed"),
    ("route_229", "its hidden Thunder Stone removed"),
    ("great_marsh_3", "its hidden Leaf Stone removed"),
    ("route_225", "its hidden Leaf Stone and its Dawn Stone ball removed"),
    ("route_211_west", "its copy of Eterna City's hidden Moon Stone removed"),
    ("mt_coronet_4f_rooms_1_and_2", "its hidden Sun Stone removed"),
    ("route_210_north", "its hidden Shiny Stone removed"),
    ("oreburgh_mine_b2f", "the base ROM's Old Amber ball holds an Everstone"),
):
    _why += " (Ian's stone plan, 2026-09-27)"
    DIVERGED[f"events_{_m}"] = (DIVERGED[f"events_{_m}"] + "; then " + _why
                                if f"events_{_m}" in DIVERGED else _why)
# Two base ROM item balls hid behind daily flags, so they came back every day
# (the Overseer's ruling, 2026-09-27). The Secret Key becomes a one-time find;
# the Old Amber goes, since Ian deleted it (2026-09-21), and the two fossil
# balls whose swapped explicit local ids would then collide lose them.
DIVERGED["events_galactic_hq_b2f"] += (
    "; then the Secret Key ball given a one-time flag of its own in place of a daily one")
DIVERGED["events_stark_mountain_room_2"] += (
    "; then the base ROM's Old Amber ball removed (Ian deleted the Old Amber, 2026-09-21)")
# The base ROM's Helix, Dome and Claw Fossil balls go too, under the same
# ruling (Ian, 2026-09-21: those fossils and anything that hands them out).
for _m in ("oreburgh_mine_b2f", "stark_mountain_room_2"):
    DIVERGED[f"events_{_m}"] += (
        "; then the base ROM's Helix, Dome and Claw Fossil balls removed (Ian, 2026-09-21)")
# The fossils that stay are one-time finds on flags of their own, all three in
# Oreburgh Mine B2F, so Stark Mountain room 2 loses its Root Fossil (Ian, 2026-09-27).
DIVERGED["events_oreburgh_mine_b2f"] += (
    "; then the Root, Armor and Skull Fossil balls each given a one-time flag of its own "
    "(Ian, 2026-09-27)")
DIVERGED["events_stark_mountain_room_2"] += (
    "; then its Root Fossil ball removed, the Root Fossil being Oreburgh Mine B2F's "
    "(Ian, 2026-09-27)")
# Four trainers on the way to Stark Mountain stand still and face the path, so
# the player must fight them before the climb (Ian, 2026-12-22).
for _m, _who in (("route_225", "Rodolfo and Dwayne"), ("route_226", "Graham"), ("route_227", "Griffin")):
    _why = f"{_who} fixed in place on the way to Stark Mountain (Ian, 2026-12-22)"
    _m = f"events_{_m}"
    DIVERGED[_m] = f"{DIVERGED[_m]}; then {_why}" if _m in DIVERGED else _why
# The Game Corner's challenger, an optional trainer beside the coins clerk
# whose win gives the TM she gave for ten straight bonus rounds (Ian,
# 2026-10-06).
_why = "the optional trainer Rocco added beside the coins clerk (Ian, 2026-10-06)"
DIVERGED["events_stark_mountain_outside"] += (
    "; the Life Orb ball gives a PP Up instead (visible item script 7051), since the player "
    "never gets a Life Orb (Ian, 2026-09-27 and 2026-10-13); its flag keeps its old name")
DIVERGED["events_game_corner"] = (
    DIVERGED["events_game_corner"] + "; " + _why if "events_game_corner" in DIVERGED else _why)
# The reward table (step 10 of docs/oxide/alpha-readiness.md, applied
# 2026-10-07 by tools/oxide/place_rewards.py) put its items in these maps'
# balls; regenerating would bring back the base ROM's.
_why = "item balls the reward table changed (2026-10-07)"
for _m in ("jubilife_city", "mt_coronet_2f", "stark_mountain_room_1"):
    DIVERGED[f"events_{_m}"] = (DIVERGED[f"events_{_m}"] + "; " + _why
                                if f"events_{_m}" in DIVERGED else _why)
# Two of the items the table gained later (Ian, 2026-10-13); the third, the
# Ability Patch, is a trainer reward in scripts_battles.
for _m, _why in (
    ("wayward_cave_1f", "its Revive ball holds the one Ice Stone (visible item script 7472; "
                        "Ian, 2026-10-13)"),
    ("pastoria_city", "an Ability Capsule ball at the end of the strip between the southwest "
                      "ponds (visible item script 7473; Ian, 2026-10-13), removed again when the "
                      "Capsule became the Pokemon Mansion's knockout prize (Ian, 2026-10-31)"),
):
    DIVERGED[f"events_{_m}"] = (DIVERGED[f"events_{_m}"] + "; " + _why
                                if f"events_{_m}" in DIVERGED else _why)
# Solaceon's "Utility Stop" vendors are gone (Ian, 2026-10-07; bulk_scripts.py
# says why), so the north house's events are vanilla's again.
DIVERGED["events_solaceon_town_north_house"] = (
    "the Utility Stop's three vendors removed, so the events are vanilla's (Ian, 2026-10-07)")
DIVERGED["events_survival_area_south_house"] = (
    "the second Utility Stop's greeter and three vendors removed; the Black Belt stays "
    "where the base ROM moved him (2026-10-07)")
# Ian asked on 2026-10-29 for about a dozen mandatory fights in each of
# Fantina's and Maylene's splits, so trainers the player could walk around
# were moved or re-aimed onto the story path (docs/oxide/mandatory-fights.md
# lists each one); regenerating would put them back where they can be skipped.
_why = "trainers moved onto the story path to make them mandatory (Ian, 2026-10-29)"
for _m in ("route_207", "route_208", "route_209", "route_210_south", "route_215"):
    DIVERGED[f"events_{_m}"] = (DIVERGED[f"events_{_m}"] + "; " + _why
                                if f"events_{_m}" in DIVERGED else _why)
# The two warehouse grunts of the Veilstone tag battle are Officers Tyche and
# Hermes (Ian, 2026-10-29), so the north one, Tyche, wears the female grunt's
# sprite; regenerating would dress her as a male grunt again.
DIVERGED["events_veilstone_city"] += (
    "; then the north warehouse grunt, Officer Tyche, given the female grunt's sprite "
    "(Ian, 2026-10-29)")
# The same day Ian asked for 8 in Roark's split and 12 or more in Gardenia's
# (docs/oxide/archive/splits/mandatory-fights-early.md). Fishermen Andrew and Joseph left
# Route 205 North's piers for the banks at both ends of Route 205 South's
# bridge, so the one map loses them and the other gains them.
_why = "trainers moved onto the story path to make them mandatory (Ian, 2026-10-29)"
for _m in ("route_203", "oreburgh_gate_1f", "oreburgh_mine_b2f", "route_204_south",
           "route_204_north", "eterna_forest", "route_205_south", "route_205_north"):
    DIVERGED[f"events_{_m}"] = (DIVERGED[f"events_{_m}"] + "; then " + _why
                                if f"events_{_m}" in DIVERGED else _why)

# Wake's split (docs/oxide/archive/splits/wake-split.md): three of Route 213's land trainers
# stand at its chokepoints, Fisherman Travis leaves Route 212 South's bridge for
# Route 213's neck by the grass, and Gentleman Jeremy and Socialite Reina leave
# Route 212 North for Valor Lakefront's two narrows, so those maps lose them and
# the others gain them (2026-10-31). On Route 214, with Ian's yes the same day,
# Psychic Abigail looks only west, Psychic Mitchell stands looking south, and PI
# Carlos stands at the narrows south of the berry field, looking west.
for _m in ("route_213", "valor_lakefront", "route_212_north", "route_212_south", "route_214"):
    DIVERGED[f"events_{_m}"] = (DIVERGED[f"events_{_m}"] + "; then " + _why
                                if f"events_{_m}" in DIVERGED else _why)

# Byron's split (docs/oxide/archive/splits/byron-split.md), with Ian's yes of 2026-10-31: trainers on
# Routes 210 South, 210 North, 218 and 221 and on Iron Island B1F and B2F
# stand at the path's chokepoints, each looking one fixed way, and two of
# Iron Island B2F's pairs face each other across a corridor (2026-10-31).
# Ian's yes of the same day added Ace Trainers Jake and Shannon at Pal Park's
# door on Route 221, and moved Swimmer Vincent from Route 220 to Route 219's
# islet crossing, so Route 220 loses him and Route 219 gains him.
for _m in ("route_210_south", "route_210_north", "route_218", "route_221",
           "iron_island_b1f_right_room", "iron_island_b2f_left_room", "route_219", "route_220"):
    DIVERGED[f"events_{_m}"] = (DIVERGED[f"events_{_m}"] + "; then " + _why
                                if f"events_{_m}" in DIVERGED else _why)

# The Black Belt on Route 210 South is a copy of Route 210 North's, as in
# vanilla: his tile is on the North's side of the border. The base ROM made him
# a person of his own running script 13 of a file with 8, whom nobody can reach.
DIVERGED["events_route_210_south"] += (
    "; then the Black Belt is Route 210 North's copy again, not the base ROM's missing script 13 (2026-12-22)")

# Iron Island B2F's two grunts are Officers Boreas and Laverna (Ian,
# 2026-11-01): the east one, Laverna, wears the female grunt's sprite, and
# both objects' local ids take their names.
DIVERGED["events_iron_island_b2f_left_room"] += (
    "; then the grunts are Officers Boreas and Laverna, Laverna in the female grunt's "
    "sprite (Ian, 2026-11-01)")

# Candice's split (docs/oxide/archive/splits/candice-split.md), with Ian's answers of
# 2026-11-01: Lake Valor's Grunt 1 stands at the drained lake's one-tile neck,
# Skier Edward at Route 216's west neck, and Skier Shawn and Ninja Boy Ethan
# at Route 217's south and north necks, each looking one fixed way; Black
# Belt Luke stands still at the north neck, looking north; and Lake Verity's
# talking grunt is a trainer in free slot 131, at the lake's mouth.
for _m in ("lake_valor_drained", "route_216", "route_217", "lake_verity"):
    DIVERGED[f"events_{_m}"] = (DIVERGED[f"events_{_m}"] + "; then " + _why
                                if f"events_{_m}" in DIVERGED else _why)

# Two Frontier Brains placed (Ian, 2026-10-31; docs/oxide/frontier-brains.md):
# Dahlia inside the Game Corner's entrance, and Darach and Caitlin at the top
# of the Pokemon Mansion's entrance aisle, with the trigger that holds the
# player there until they are beaten.
for _m, _why in (("game_corner", "Dahlia, the Arcade Star, added inside the entrance"),
                 ("pokemon_mansion", "Darach and Caitlin and the trigger across the entrance "
                                     "aisle added")):
    _why += " (Ian, 2026-10-31)"
    DIVERGED[f"events_{_m}"] = (DIVERGED[f"events_{_m}"] + "; " + _why
                                if f"events_{_m}" in DIVERGED else _why)
# The comeback spin's machine stands by the slot machines (docs/oxide/comeback-spin.md).
DIVERGED["events_game_corner"] += "; then the comeback spin's worker added (Ian, 2026-12-23)"
# The Lost Tower's graves each carry one of the fallen, and a keeper counts them
# (docs/oxide/lost-tower-keeper.md).
for _floor in range(1, 6):
    _why = "the graves can be read" + (", and the keeper added" if _floor == 1 else "") + " (Ian, 2026-12-24)"
    _m = f"events_route_209_lost_tower_{_floor}f"
    DIVERGED[_m] = DIVERGED[_m] + "; then " + _why if _m in DIVERGED else _why
# Route 214's gate from Veilstone is closed until the Cobble Badge (Ian,
# 2026-10-31; bulk_scripts.py says why): a policeman beside the corridor, and
# a trigger across its mouth that runs only without the badge. The base ROM
# leaves these events as vanilla's, so the dry run never reaches them.
DIVERGED["events_route_214_gate_to_veilstone_city"] = (
    "a policeman and the trigger across the corridor that turns the player back from "
    "Route 214 until the Cobble Badge (Ian, 2026-10-31)")
# Canalave's gym waits for Iron Island (Ian, 2026-10-31; bulk_scripts.py says
# why): a trigger across the row inside the entrance that runs only until
# Riley's tag battle is won. The base ROM leaves these events as vanilla's.
DIVERGED["events_canalave_city_gym"] = (
    "the trigger inside the entrance that turns the player back until Riley's tag battle "
    "on Iron Island is won (Ian, 2026-10-31)")

# Pal Park's partner double (Ian, 2026-10-31; bulk_scripts.py says why): Lucas
# or Dawn and the two Galactic officers, hidden until the scene adds them. The
# base ROM leaves these events as vanilla's.
DIVERGED["events_pal_park_lobby"] = (
    "Lucas or Dawn and two Galactic officers added for the partner double "
    "(Ian, 2026-10-31); then the officers are Phobos and Deimos, both in the male "
    "grunt's sprite as at Jubilife (Ian, 2026-10-31)")
# Argenta, the Hall Matron, at the west end of the north gallery, hidden by a
# map-local flag until the partner double is won (Ian, 2026-11-01;
# bulk_scripts.py says why).
DIVERGED["events_pal_park_lobby"] += (
    "; then Argenta, the Hall Matron, added in the north gallery (Ian, 2026-11-01)")
# Thorton, the Factory Head, in Ironworks Hall's heart beside the tile where
# the moving floor brings the player in (Ian, 2026-10-31; bulk_scripts.py says
# why).
DIVERGED["events_fuego_ironworks_building"] += (
    "; then Thorton, the Factory Head, added in the heart of the hall (Ian, 2026-10-31)")

# HQ's split (Ian, 2026-11-02; docs/oxide/hq-split.md): Scientists Fredrick
# and Darrius stand at necks of their rooms, each looking one fixed way;
# B1F's talking grunt and the laboratory's male scientist are trainers in
# free slots 100 and 115; Officers Phobos and Deimos stand at the lobby's key
# door, Boreas and Laverna at 4F's, Argo on 4F after Cyrus and Hesperid by
# the laboratory's door, in free slots 116 to 124; a new hiker (free slot
# 109) stands at the foot of Acuity Lakefront's climb; and 3F west's locked
# room holds the Ability Capsule's ball under FLAG_UNUSED_0x03CD.
for _m, _why in (("galactic_hq_1f", "Fredrick at his room's neck; Officers Phobos and Deimos "
                                    "at the lobby's key door"),
                 ("galactic_hq_2f", "Darrius at 2F east's neck"),
                 ("galactic_hq_3f", "the Ability Capsule's ball in 3F west's locked room"),
                 ("galactic_hq_4f", "Officers Boreas and Laverna at the key door, Argo after "
                                    "Cyrus"),
                 ("galactic_hq_b1f", "the talking grunt a trainer in free slot 100"),
                 ("galactic_hq_laboratory", "the male scientist a trainer in free slot 115 at "
                                            "the west neck; Officer Hesperid by the door"),
                 ("acuity_lakefront", "a hiker in free slot 109 at the climb's foot")):
    _why += " (Ian, 2026-11-02; docs/oxide/hq-split.md)"
    DIVERGED[f"events_{_m}"] = (DIVERGED[f"events_{_m}"] + "; then " + _why
                                if f"events_{_m}" in DIVERGED else _why)

# Six neighbour copies pointed at the wrong object once trainers were taken off
# Routes 205 and 212, so a copy could stand in for an item ball or a trainer.
for _m in ("eterna_city", "pastoria_city", "route_212_south"):
    DIVERGED[f"events_{_m}"] += (
        "; then its copies of the next map's objects given that map's ids again (2026-12-22)")


# Vitamins leave the game (Ian, 2026-12-22), Veilstone's counter with them.
DIVERGED["events_veilstone_store_2f"] = "the vitamin counter's clerk removed (Ian, 2026-12-22)"


# Finds that gave the player nothing (Rare Candies, Revives, X items, vitamins,
# things that only sell, and shop goods the shops already stock) either hold
# something useful or are gone (Ian, 2026-12-22: "fewer, better finds"). Where a
# script or a neighbour's copy names objects by number, the last object fills
# the removed ball's place and keeps its old number in clone_id.
_why = "useless item balls and hidden items replaced or removed (Ian, 2026-12-22)"
for _m in ("acuity_lakefront", "amity_square", "canalave_city", "eterna_city",
          "eterna_forest", "floaroma_meadow", "fuego_ironworks_building",
          "fuego_ironworks_outside", "galactic_hq_2f", "galactic_hq_3f", "galactic_hq_b2f",
          "great_marsh_1", "great_marsh_3", "great_marsh_4", "great_marsh_5",
          "great_marsh_6", "hearthome_city", "iron_island_b1f_right_room",
          "iron_island_b2f_left_room", "jubilife_city", "lake_valor_drained",
          "mt_coronet_1f_north_room_1", "mt_coronet_1f_south", "mt_coronet_1f_tunnel_room",
          "mt_coronet_2f", "mt_coronet_3f", "mt_coronet_4f_rooms_1_and_2", "mt_coronet_5f",
          "mt_coronet_b1f", "mt_coronet_outside_north", "mt_coronet_outside_south",
          "old_chateau_dining_area", "oreburgh_city", "oreburgh_gate_b1f",
          "oreburgh_mine_b1f", "oreburgh_mine_b2f", "pastoria_city",
          "pokemon_mansion_maids_room", "ravaged_path", "resort_area", "route_202",
          "route_203", "route_204_north", "route_204_south", "route_205_north",
          "route_205_south", "route_206", "route_207", "route_208", "route_209",
          "route_209_lost_tower_3f", "route_209_lost_tower_4f", "route_210_north",
          "route_210_south", "route_211_east", "route_212_north", "route_212_south",
          "route_213", "route_214", "route_215", "route_216", "route_217", "route_218",
          "route_219", "route_220", "route_221", "route_222", "route_223", "route_224",
          "route_225", "route_226", "route_227", "route_228", "route_229", "route_230",
          "snowpoint_city", "snowpoint_temple_b1f", "solaceon_ruins_room_7",
          "solaceon_town", "stark_mountain_room_1", "stark_mountain_room_2",
          "sunyshore_city", "survival_area", "team_galactic_eterna_building_2f",
          "team_galactic_eterna_building_3f", "team_galactic_eterna_building_4f",
          "trainers_school", "valley_windworks_outside", "valor_lakefront",
          "veilstone_city", "verity_lakefront", "victory_road_1f", "victory_road_1f_room_2",
          "victory_road_2f", "victory_road_b1f", "wayward_cave_1f", "wayward_cave_b1f"):
    DIVERGED[f"events_{_m}"] = (DIVERGED[f"events_{_m}"] + "; then " + _why
                                if f"events_{_m}" in DIVERGED else _why)

# Mints and Bottle Caps come only from three optional bosses, so that runs
# differ (Ian, 2026-12-22): the map's balls for them are gone, or hold a Magnet
# (Valley Windworks) or Silver Powder (the Old Chateau) again. The restaurant
# seats five dishes' diners and the chef's pair (docs/oxide/restaurant.md).
_why = "the Mints and Bottle Caps left the map (Ian, 2026-12-22)"
for _m in ("grand_lake_route_213_northeast_house", "iron_island_b2f_left_room",
          "mt_coronet_1f_north_room_1", "mt_coronet_1f_south", "mt_coronet_2f",
          "old_chateau_dining_area", "resort_area", "route_204_south", "route_208",
          "route_209", "route_211_east", "route_212_north", "route_212_south", "route_213",
          "route_215", "route_217", "route_220", "route_222", "route_225", "route_226",
          "solaceon_town", "stark_mountain_room_2", "team_galactic_eterna_building_4f",
          "trainers_school", "valley_windworks_outside", "veilstone_city", "victory_road_2f"):
    DIVERGED[f"events_{_m}"] = (DIVERGED[f"events_{_m}"] + "; then " + _why
                                if f"events_{_m}" in DIVERGED else _why)
DIVERGED["events_victory_road_1f_room_2"] += (
    "; then the Leftovers ball removed, since the Restaurant's chef gives them (Ian, 2026-12-22)")
DIVERGED["events_restaurant"] = (
    "five pairs of diners, Chef Basil and Waitress Rosemary in place of nine pairs "
    "(Ian, 2026-12-22)")

# The League's build (Ian's picks of 2026-12-22; docs/oxide/league-build.md).
for _m, _why in (("route_222", "Fishermen Brett and Cole at necks of the east end, looking one way"),
                 ("route_223", "Oscar and Gabrielle look one way, Colton and Paige face each other "
                               "across a neck, and Zachariah sees four tiles"),
                 ("route_224", "Palmer at the mouth, with a trigger across the neck north of him"),
                 ("victory_road_2f", "the Max Elixir's ball holds the third Ability Capsule, and it "
                                     "trades places with TM18's")):
    _why += " (Ian, 2026-12-22)"
    DIVERGED[f"events_{_m}"] = (DIVERGED[f"events_{_m}"] + "; then " + _why
                                if f"events_{_m}" in DIVERGED else _why)

# The Pokemon no trainer used get required trainers (Ian, 2026-12-24;
# docs/oxide/unused-pokemon.md): nineteen new trainers in free slots, each the
# last object of its map, so no local id moves.
for _m in ("route_202", "route_203", "oreburgh_mine_b1f", "oreburgh_mine_b2f", "ravaged_path",
           "route_204_north", "route_205_south", "route_206", "mt_coronet_1f_south", "route_208",
           "route_209", "route_213", "route_214", "route_215"):
    _why = "a new required trainer for the never-used Pokemon (Ian, 2026-12-24)"
    DIVERGED[f"events_{_m}"] = (DIVERGED[f"events_{_m}"] + "; then " + _why
                                if f"events_{_m}" in DIVERGED else _why)

# Mira's rescue (Ian, 2026-12-25; docs/oxide/mira-rescue.md). The first of the
# eight stands in the place of the Revive's old neighbour and the last rock
# goes back to its own number, 25, so every object is named by its place.
DIVERGED["events_wayward_cave_1f"] += (
    "; then Team Galactic's four pairs on the way out with Mira (Ian, 2026-12-25)")

# The optional set fights leave with their split's badge unless they were
# beaten first (Ian, 2026-12-25; docs/oxide/expiring-fights.md).
for _m, _why in (("game_corner", "Dahlia has a map-local hide flag"),
                 ("pokemon_mansion", "Darach and Caitlin have a map-local hide flag"),
                 ("fuego_ironworks_building", "Thorton has a map-local hide flag")):
    _why += " (Ian, 2026-12-25)"
    DIVERGED[f"events_{_m}"] = (DIVERGED[f"events_{_m}"] + "; then " + _why
                                if f"events_{_m}" in DIVERGED else _why)

# Seven prizes went to trainers who are passing through (Ian, 2026-12-25;
# docs/oxide/expiring-fights.md). Each is the last object of its map, and Nima
# stands in Deanna's place in Route 225's list, so no local id moves.
for _m, _why in (("route_205_north", "Idol Dolly and her cameraman"),
                 ("route_222", "Bingo and Orsino of the travelling circus"),
                 ("route_225", "Nima and Blaise, in Ace Trainer Deanna's place"),
                 ("route_228", "Scientist Janus"),
                 ("route_229", "Jo and Hank of the rodeo"),
                 ("sunyshore_city", "Gentleman Percy")):
    _why += " (Ian, 2026-12-25)"
    DIVERGED[f"events_{_m}"] = (DIVERGED[f"events_{_m}"] + "; then " + _why
                                if f"events_{_m}" in DIVERGED else _why)

# Marley to Shaymin (Ian, 2026-12-25; docs/oxide/marley-build.md).
DIVERGED["events_route_224"] += (
    "; then Mira in Prof. Oak's place, Marley, Riley, Buck, Cheryl and Shaymin at the stone "
    "tablet, and Armando, Jamie and Hayden across the only way up (Ian, 2026-12-25)")

# What the base ROM added for after the League is gone, since the game ends at
# the Hall of Fame, and so are its training maids, its healing Happinies and
# the candy clown (Ian, 2026-12-25). Where someone stood in the middle of a
# map's list the last object fills the place, and keeps its old number in
# clone_id if a script names it.
for _maps, _why in (
    (("oreburgh_city", "eterna_city", "hearthome_city", "veilstone_city", "pastoria_city",
                 "canalave_city", "snowpoint_city", "sunyshore_city", "pokemon_league"),
                "the maid who trained the party is gone"),
    (("oreburgh_city_gym", "eterna_city_gym", "hearthome_city_gym_leader_room", "veilstone_city_gym",
                 "pastoria_city_gym", "canalave_city_gym", "snowpoint_city_gym", "sunyshore_city_gym_room_3"),
                "the healing Happiny is gone"),
    (("twinleaf_town",), "the esper's fifteen legendary battles and the Rare Candy clown are gone"),
    (("route_201",), "the deliveryman and his briefcase of starters are gone"),
    (("mt_coronet_outside_north", "mt_coronet_outside_south", "resort_area",
                 "stark_mountain_room_1", "turnback_cave_giratina_room"), "the superboss is gone"),
    (("battleground",), "nobody offers a battle any more"),
    (("hearthome_city_pokemon_fan_club",), "the clown whose gift went before is gone"),
):
    for _m in _maps:
        _said = f"{_why} (Ian, 2026-12-25)"
        DIVERGED[f"events_{_m}"] = (DIVERGED[f"events_{_m}"] + "; then " + _said
                                    if f"events_{_m}" in DIVERGED else _said)

# Canalave's catch need not come out of the water: a sailor on the quay trades
# his talking Chatot for a Tentacool (Ian, 2026-12-25).
DIVERGED["events_canalave_city"] += "; then the quay sailor and his Chatot (Ian, 2026-12-25)"

DIVERGED["events_veilstone_store_4f"] = "the delivery man who tells of Rotom's TV (Ian, 2026-12-25)"

# Repels are counted until Jupiter is beaten (Ian, 2026-12-26): three in all,
# and no shop sells one.
for _m, _why in (("eterna_city", "a Repel behind the gym"),
                 ("route_205_south", "vanilla's Repel is back"),
                 ("route_206", "a Star Piece in the Super Repel's ball")):
    DIVERGED[f"events_{_m}"] += f"; then {_why} (Ian, 2026-12-26)"
DIVERGED["events_route_206_cycling_road_north_gate"] = (
    "a trigger for the assistant who gives the Repel switch (Ian, 2026-12-26)")


def render(record, existing, index):
    """One object event as the repo spells it, keeping the existing id."""
    out = {}
    if index < len(existing) and "id" in existing[index]:
        out["id"] = existing[index]["id"]
    else:
        out["id"] = f"LOCALID_OBJECT_{index}"
    for key, value in record.items():
        if key == "hidden_flag":
            prior = existing[index].get("hidden_flag") if index < len(existing) else None
            value = imp.render_var_or_header(value, prior)
        out[key] = value
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=os.path.expanduser("~/roms/base.nds"))
    ap.add_argument("--vanilla", default=os.path.expanduser("~/roms/vanilla.nds"))
    ap.add_argument("--built", default="build/pokeplatinum.us.nds")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    base, van = imp.Rom(a.base), imp.Rom(a.vanilla)
    be, ve = base.narc(imp.EVENTS_NARC), van.narc(imp.EVENTS_NARC)
    already = set()
    if os.path.isfile(a.built):
        built = imp.Rom(a.built).narc(imp.EVENTS_NARC)
        already = {i for i in range(min(len(built), len(be)))
                   if bytes(built[i]) == bytes(be[i])}

    written, skipped = 0, []
    for i in range(len(be)):
        if bytes(be[i]) == bytes(ve[i]) or i in already:
            continue
        path = imp.events_json(i)
        if path is None:
            skipped.append(f"events member {i}: no json in res/")
            continue
        stem = os.path.basename(path)[:-len(".json")]
        if stem in DIVERGED:
            skipped.append(f"{stem}: deliberately diverged, left alone ({DIVERGED[stem]})")
            continue
        current = json.load(open(path, encoding="utf-8"))
        decoded = imp.decode_events(be[i])
        out = {
            "bg_events": decoded["bg_events"],
            "object_events": [
                render(rec, current.get("object_events", []), n)
                for n, rec in enumerate(decoded["object_events"])
            ],
            "warp_events": decoded["warp_events"],
            "coord_events": [
                {**rec, "var": imp.render_var_or_header(
                    rec["var"],
                    current["coord_events"][n].get("var") if n < len(current.get("coord_events", [])) else None)}
                for n, rec in enumerate(decoded["coord_events"])
            ],
        }
        if not a.dry_run:
            jsonstyle.dump_file(out, path)
        written += 1

    print(f"{'would write' if a.dry_run else 'wrote'} {written} event files; {len(skipped)} skipped")
    for line in skipped[:10]:
        print("  " + line)


if __name__ == "__main__":
    main()
