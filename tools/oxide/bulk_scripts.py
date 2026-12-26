#!/usr/bin/env python3
"""Regenerate every changed field script from the base ROM, in bulk.

Platinum Oxide project. The per-map carry-over reads each script and rewrites it
in the repo's idiom, which is the better source but is slow. This does the whole
remaining set at once instead, by emitting each changed script straight from the
base ROM's bytecode with `scriptdis.emit_source`.

What that costs, stated plainly so nobody is surprised by it later: the output
has machine labels (`JubilifeCity_0A4C`) and numeric operands where a
hand-written file would use named labels, `NPCMessage`, and text-bank constants.
It is byte-exact, because the emitter round-trips all 574 files in both ROMs,
but it is not the readable decomp source the repo otherwise keeps, and it
replaces hand-written upstream source in the files it touches. Those versions
stay in git history, and every generated file says at the top that it was
generated, so they can be re-humanised a map at a time later.

Usage:
    python3 tools/oxide/bulk_scripts.py [--dry-run] [--limit N]

Run from the repository root.
"""
import argparse
import os
import sys

ROOT = os.getcwd()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import scriptdis as sd  # noqa: E402
import import_base_rom as imp  # noqa: E402

# Scripts that deliberately no longer match the base ROM, and must not be
# regenerated from it. Without this the restart check-list quietly undoes a fix:
# the tool's whole job is to make the build match the base ROM again.
DIVERGED = {
    "scripts_common": "uses SetRepelSteps instead of the base ROM's scratch-address "
                      "poke plus repurposed Dummy088; regenerating would reintroduce "
                      "the Repel prompt defect (Phase 3 hard stop 3); and its PC "
                      "menus follow Ian's Pocket PC rulings of 2026-09-27, not the "
                      "base ROM's (docs/oxide/pocket-pc.md)",
    "scripts_init_battleground": "the base ROM's member is the terminator byte followed "
                                 "by 53 bytes of unreachable leftovers; this builds the "
                                 "4-byte equivalent, which the engine reads identically",
    "scripts_field_moves": "field moves need only their badge (Ian, 2026-09-26, the "
                           "staples survey's answer 10), rebuilt from vanilla's script; "
                           "the base ROM's checked for the HM item instead and poked bytes "
                           "of the field overlay at vanilla's addresses, which are other "
                           "code in Oxide's build",
}

# The scripted gifts. Each of these hands out a pool of species, and the
# encounter authoring pass re-pooled every one of them onto the species
# pick-list (Ian, 2026-09-21): a gift is a capture area in a town that has no
# grass, so its pool is designed the way a table is. Every one of them is also
# flag-guarded now, where the base ROM let them repeat. Regenerating any of them
# from the base ROM would put the off-list species back and drop the guard.
DIVERGED.update({
    stem: "gift pool re-pooled onto pick-list species and flag-guarded by the "
          "encounter pass (docs/oxide/encounters/scripted-sources.md)"
    for stem in (
        "scripts_pokemon_day_care",
        # Not a gift: the Oreburgh trade, which takes any Pokemon now that the
        # two lines comparing your choice against a species are gone.
        "scripts_oreburgh_city_north_house_1f",
        "scripts_sandgem_town_house",
        "scripts_jubilife_city_south_house_1f",
        "scripts_unused_jubilife_city_south_house_3f",
        "scripts_oreburgh_city_middle_house",
        "scripts_floaroma_town_middle_house",
        "scripts_floaroma_meadow_house",
        "scripts_eterna_city_condominiums_1f",
        "scripts_hearthome_city_pokemon_fan_club",
        "scripts_solaceon_town_northeast_house",
        "scripts_veilstone_city_northeast_house",
        "scripts_pastoria_city_north_house",
        "scripts_canalave_library_2f",
    )
})

# Test.nds, the base ROM since 2026-09-25 (exported 2026-08-31), changed six
# of these after the encounter pass took them over. Five only reorder the
# same gifts, rolling first and giving after; Sandgem turns its pick menu into
# a random roll, which Oxide's version already does. So Oxide's versions stay.
for _stem in ("scripts_jubilife_city_south_house_1f", "scripts_eterna_city_condominiums_1f",
              "scripts_pastoria_city_north_house", "scripts_veilstone_city_northeast_house",
              "scripts_floaroma_meadow_house"):
    DIVERGED[_stem] += ("; Test.nds (2026-08-31) changed it only by reordering the same "
                        "gifts, which this version already gives")
DIVERGED["scripts_sandgem_town_house"] += (
    "; Test.nds (2026-08-31) turned its pick menu into a random roll, which this "
    "version already does")

# Valley Windworks' balloon Drifloon, a scripted battle before the second gym,
# is gone (Ian, 2026-09-26): the object never shows and its battle entry only
# ends, so Drifloon is met in the wild. Regenerating would bring the battle back.
DIVERGED["scripts_valley_windworks_outside"] = (
    "the Drifloon balloon battle removed by the encounter pass; Drifloon is wild "
    "(docs/oxide/encounters/scripted-sources.md)")

# Riley's egg is rolled from eight species rather than always Riolu (Ian,
# 2026-09-26). This map is upstream's, not generated, so it would otherwise
# look like a file the base ROM should overwrite.
DIVERGED["scripts_iron_island_b2f_left_room"] = (
    "Riley's egg made random by the encounter pass "
    "(docs/oxide/encounters/scripted-sources.md)")

# Swarms are gone (Ian, 2026-09-26), so the rival's younger sibling in Sandgem
# no longer turns on swarms or reports one once the game is beaten; she keeps
# her ordinary line. Regenerating would announce a swarm of an empty slot.
DIVERGED["scripts_sandgem_town_counterpart_house_1f"] = (
    "the swarm announcement removed; swarms are off in the engine "
    "(src/overlay006/wild_encounters.c)")

# Mars and Jupiter fight back to back in Stark Mountain's first room (Ian,
# 2026-12-22). Between them the script heals the Pokemon still standing with
# HealLivingParty and Jupiter has two new lines; the base ROM does neither.
DIVERGED["scripts_stark_mountain_room_1"] = (
    "the party is healed between Mars and Jupiter, and fainted Pokemon stay down "
    "(Ian, 2026-12-22, docs/oxide/galactic-build.md)")

# The seven trainers who visit Pokemon Centers by the day of the week stay away
# in alpha 1 (Ian, 2026-12-24), because their teams are still vanilla's.
DIVERGED["scripts_pokemon_center_daily_trainers"] = (
    "nobody is placed until these trainers have Oxide's teams (Ian, 2026-12-24)")

# The level caps (Phase 4 element 8): each split's closing fight raises the
# cap with RaiseLevelCap once it is won, the eight gym leaders just before
# their badge. Regenerating any of these would leave the cap stuck.
DIVERGED.update({
    stem: "RaiseLevelCap after the split's closing fight (Phase 4 element 8, "
          "include/constants/level_caps.h)"
    for stem in (
        "scripts_oreburgh_city_gym",
        "scripts_eterna_city_gym",
        "scripts_hearthome_city_gym_leader_room",
        "scripts_veilstone_city_gym",
        "scripts_pastoria_city_gym",
        "scripts_canalave_city_gym",
        "scripts_snowpoint_city_gym",
        "scripts_galactic_hq_control_room",
        "scripts_distortion_world_b7f",
        "scripts_sunyshore_city_gym_room_3",
        "scripts_pokemon_league_champion_room",
    )
})

# The Barry split ends when the player enters the Elite Four (Ian, 2026-09-27):
# Aaron's room raises the cap to the League's as its door shuts behind them.
# The base ROM leaves this script as vanilla's, so this is a record only.
DIVERGED["scripts_pokemon_league_aaron_room"] = (
    "entering the Elite Four raises the level cap to the League's (the Barry split)")

# The Battle Zone opens after Galactic HQ rather than after the Hall of Fame
# (Ian, 2026-09-26; docs/oxide/battle-zone-plan.md). Regenerating any of these
# would close the zone again or bring the post-game checks back.
DIVERGED["scripts_snowpoint_city"] = (
    "the ferry sails once Galactic HQ is cleared, not after the Hall of Fame")
DIVERGED["scripts_fight_area"] = (
    "Route 225 open from the first arrival; the Volkner and Flint tag battle "
    "waits for the Beacon Badge, and Buck introduces himself on arrival without it")
DIVERGED["scripts_stark_mountain_room_3"] = (
    "the room holds no legendary for now, Heatran included (Ian, 2026-09-27)")

# The Mt. Coronet climb opens at Charon's arrest in Stark Mountain (Ian,
# 2026-12-22), which moved ahead of the League, so what used the arrest to mean
# "after the League" tests FLAG_GAME_COMPLETED. Regenerating would open the
# climb from the HQ again and give the first League run the rematch teams.
for _stem, _why in (
    ("stark_mountain_room_3", "Charon's arrest opens the Mt. Coronet climb"),
    ("stark_mountain_outside", "the base ROM's level cap of 90 is no longer announced"),
    ("galactic_hq_control_room", "the cave painting no longer shatters here"),
    ("sendoff_spring", "Looker reaches the Game Corner from here"),
    ("pokemon_league_hall_of_fame", "Buck waits outside his place from the first League win"),
    ("pokemon_league_aaron_room", "the rematch waits for the first League win"),
    ("pokemon_league_bertha_room", "the rematch waits for the first League win"),
    ("pokemon_league_flint_room", "the rematch waits for the first League win"),
    ("pokemon_league_lucian_room", "the rematch waits for the first League win"),
    ("pokemon_league_champion_room", "the rematch waits for the first League win"),
    ("survival_area", "the Battleground's door waits for the first League win"),
    ("celestic_town_cave", "Cynthia's talk waits for the first League win"),
    ("turnback_cave_giratina_room", "the last battle waits for the first League win"),
):
    _stem, _why = f"scripts_{_stem}", f"{_why} (Ian, 2026-12-22)"
    DIVERGED[_stem] = f"{DIVERGED[_stem]}; then {_why}" if _stem in DIVERGED else _why

# The gift clowns are gone (Ian, 2026-09-27; the encounter track's
# clown-replacements.md). Regenerating would bring each one back.
for _stem in ("scripts_sandgem_town_house", "scripts_jubilife_city_south_house_1f",
              "scripts_oreburgh_city_middle_house", "scripts_floaroma_town_middle_house",
              "scripts_floaroma_meadow_house", "scripts_eterna_city_condominiums_1f",
              "scripts_solaceon_town_northeast_house", "scripts_veilstone_city_northeast_house",
              "scripts_canalave_library_2f"):
    DIVERGED[_stem] += "; then the gift clown itself was removed (Ian, 2026-09-27)"

# The starter gets a met location of its own, so that Route 201 stays a
# nuzlocke capture area (Ian, 2026-09-21).
DIVERGED["scripts_route_201"] = (
    "the starter's met location is set to Rowan's Briefcase after it is given")

# The Underground is closed (Ian, 2026-09-27): the Explorer Kit is never
# given, and whatever waited on it goes. These three match vanilla in the base
# ROM, so the regenerator would skip them anyway; they are listed as a record.
DIVERGED["scripts_eterna_city_underground_man_house"] = (
    "the Underground Man no longer gives the Explorer Kit")
DIVERGED["scripts_cycle_shop"] = (
    "the Bicycle no longer raises Eterna's exit blockade, which waited for the Explorer Kit")
DIVERGED["scripts_mining_museum"] = (
    "the fossil researcher revives without waiting for the Explorer Kit, "
    "and only once the player has come through Cycling Road (Ian, 2026-09-30)")
DIVERGED["scripts_route_206_cycling_road_south_gate"] = (
    "entering the gate sets the flag the Mining Museum's reviver waits for (Ian, 2026-09-30)")

# The base ROM's free evolution stones are gone (Ian, 2026-09-27); the balance
# track proposes where stones come from instead.
DIVERGED["scripts_route_207"] = (
    "the woman who asks the player to find Mira no longer gives all nine evolution stones")

# The Meister on Route 226 trades a Meloetta for a Finneon (2026-09-27), which
# arrives knowing Relic Song. Regenerating would drop the move.
DIVERGED["scripts_route_226_house"] = (
    "the traded Meloetta is given Relic Song in its first slot")

# Scorbunny took Chimchar's place in Rowan's briefcase (Ian, 2026-09-21), but
# these scripts still asked whether the player's starter was Chimchar, so a
# Scorbunny player fell through to the Piplup branch everywhere: Barry led with
# Turtwig, and the masks, doll and tag partners were the wrong ones. Each check
# now asks for Scorbunny (2026-09-27).
for _stem in ("scripts_battleground", "scripts_canalave_city",
              "scripts_eterna_city_underground_man_house", "scripts_fight_area",
              "scripts_jubilife_city", "scripts_jubilife_tv_2f", "scripts_pastoria_city",
              "scripts_pokemon_league_north_pokecenter_1f", "scripts_route_201",
              "scripts_route_202", "scripts_route_203", "scripts_route_207",
              "scripts_route_209_gate_to_hearthome_city",
              "scripts_sandgem_town_pokemon_research_lab", "scripts_spear_pillar",
              "scripts_trainers_school", "scripts_veilstone_city",
              "scripts_veilstone_store_1f", "scripts_victory_road_1f"):
    _why = "the player's starter is checked against Scorbunny, not Chimchar"
    DIVERGED[_stem] = DIVERGED[_stem] + "; " + _why if _stem in DIVERGED else _why

# The clown's gift moved to the Restaurant on Route 213 (Ian, 2026-09-25).
DIVERGED["scripts_pastoria_city_north_house"] += (
    "; the clown's gift then moved to the Restaurant, so it is gone from here")

# The TMs sold once, from a badge count (Ian, 2026-10-06): the prize counter
# leaves off a TM not yet offered or already bought and gives a sold TM's
# copies; and the coins clerk's gift for ten straight bonus rounds is gone,
# its TM now the reward of the optional trainer beside her.
_why = ("the prize counter skips TMs not yet offered or already bought and gives a sold "
        "TM's copies (include/data/sold_tms.h; Ian, 2026-10-06)")
DIVERGED["scripts_celestic_town_northwest_house"] = (
    "the morning Choice Specs removed, the BlackGlasses given from 4 to 20, since the player "
    "never gets a Choice item (Ian, 2026-09-27 and 2026-10-13)")
DIVERGED["scripts_veilstone_city_prize_exchange"] = (
    DIVERGED["scripts_veilstone_city_prize_exchange"] + "; " + _why
    if "scripts_veilstone_city_prize_exchange" in DIVERGED else _why)
_why = ("the coins clerk's gift for ten straight bonus rounds removed; its TM is the reward "
        "of the optional trainer beside her (Ian, 2026-10-06)")
DIVERGED["scripts_game_corner"] = (
    DIVERGED["scripts_game_corner"] + "; " + _why if "scripts_game_corner" in DIVERGED else _why)

# The reward table (step 10 of docs/oxide/alpha-readiness.md, applied
# 2026-10-07 by tools/oxide/place_rewards.py): gifts hand over the table's
# items, item balls hold them, and chosen optional trainers give theirs
# straight after the win (Ian, 2026-10-06). Regenerating would bring back the
# base ROM's items.
_why = "a gift the reward table changed (2026-10-07)"
for _stem in ("scripts_canalave_city_gym", "scripts_canalave_city_southeast_house",
              "scripts_celestic_town_cave", "scripts_eterna_city",
              "scripts_eterna_city_condominiums_2f", "scripts_eterna_city_gym",
              "scripts_floaroma_town_middle_house",
              "scripts_grand_lake_route_213_northwest_house",
              "scripts_hearthome_city_gym_leader_room", "scripts_iron_island",
              "scripts_oreburgh_city_gym", "scripts_oreburgh_gate_1f",
              "scripts_pastoria_city_gym", "scripts_route_204_north", "scripts_route_210_south",
              "scripts_route_211_east", "scripts_route_215", "scripts_route_222",
              "scripts_sandgem_town", "scripts_snowpoint_city_gym", "scripts_sunyshore_city",
              "scripts_sunyshore_city_gym_room_3", "scripts_survival_area_south_house",
              "scripts_veilstone_city", "scripts_veilstone_city_gym"):
    DIVERGED[_stem] = DIVERGED[_stem] + "; " + _why if _stem in DIVERGED else _why

# Route 210's TM55 is handed over by the Black Belt the player can reach, on
# Route 210 North, under its own flag. The base ROM's gift was a Route 210
# South script nobody reached, sharing the Survival Area's TM25 flag.
_why = "TM55 comes from Route 210 North's Black Belt, on its own flag FLAG_UNUSED_0x03CE (2026-12-22)"
for _stem in ("scripts_route_210_south", "scripts_route_210_north"):
    DIVERGED[_stem] = DIVERGED[_stem] + "; then " + _why if _stem in DIVERGED else _why

# Solaceon's "Utility Stop" (Ian, 2026-10-07): the base ROM's three vendors in
# the north house, selling Berries, evolution items, Heart Scales, herbs and
# shards, undid stone and Heart Scale scarcity and the held items behind
# optional fights. The house is vanilla's again, its two Day Care talkers
# alone; its text bank keeps the base ROM's lines, which nothing shows.
DIVERGED["scripts_solaceon_town_north_house"] = (
    "the Utility Stop's three vendors removed, so the script is vanilla's (Ian, 2026-10-07)")
# The Survival Area's south house held a second Utility Stop, its greeter
# Strudel with the same three vendors, removed for the same reasons (the
# Overseer on Ian's ruling, 2026-10-07). The Black Belt stays, with the gift
# the reward table gives him.
DIVERGED["scripts_survival_area_south_house"] += (
    "; then the second Utility Stop's greeter and three vendors removed, so the script "
    "is vanilla's but for the gift (2026-10-07)")
for _stem, _why in (
        ("scripts_visible_items", "item balls the reward table changed (2026-10-07)"),
        ("scripts_battles", "the trainer rewards, each given straight after the win "
                            "(Ian, 2026-10-06; the reward table, 2026-10-07)")):
    DIVERGED[_stem] = DIVERGED[_stem] + "; " + _why if _stem in DIVERGED else _why

# The Pokemon Mansion's knockout (Ian, 2026-10-31): the five maids and then
# Lady Celeste every time, no turn target and no Rich Boy Liam, and the
# game's one Ability Capsule straight after the first win over Celeste. The
# base ROM leaves this script as vanilla's, so the dry run never reaches it;
# the entry says why it differs from both.
DIVERGED["scripts_pokemon_mansion"] = (
    "the maid knockout always ends with Lady Celeste and gives the Ability Capsule once, "
    "under FLAG_UNUSED_0x03CC (Ian, 2026-10-31; docs/oxide/maid-knockout.md)")

# Two Frontier Brains placed (Ian, 2026-09-27 and 2026-10-31;
# docs/oxide/frontier-brains.md). Dahlia, the Arcade Star, stands inside the
# Game Corner and asks before her fight; the prize counter next door trades
# only once she is beaten. Darach and Caitlin hold the Pokemon Mansion's
# entrance hall, a trigger across its aisle holding the player until they are
# beaten, and Darach gives the Manaphy egg straight after the win, so the
# office maid no longer offers it.
for _stem, _why in (
        ("scripts_game_corner", "Dahlia, the Arcade Star, added inside the entrance"),
        ("scripts_veilstone_city_prize_exchange", "the prize counter trades only once Dahlia "
                                                  "is beaten"),
        ("scripts_pokemon_mansion", "Darach and Caitlin's gate, double battle and Manaphy egg"),
        ("scripts_pokemon_mansion_office", "the maid's yes-or-no Manaphy egg offer removed; "
                                           "Darach gives the egg after his win")):
    _why += " (Ian, 2026-10-31; docs/oxide/frontier-brains.md)"
    DIVERGED[_stem] = DIVERGED[_stem] + "; " + _why if _stem in DIVERGED else _why

# Route 214's gate from Veilstone is closed until the Cobble Badge (Ian,
# 2026-10-31, a vanilla fix): a policeman's trigger turns the player back, so
# Wake cannot be beaten before Maylene and Barry's battle outside Pastoria Gym
# cannot be skipped. The base ROM leaves this script as vanilla's, so the dry
# run never reaches it; the entry says why it differs from both.
DIVERGED["scripts_route_214_gate_to_veilstone_city"] = (
    "the policeman who turns the player back from Route 214 until the Cobble Badge "
    "(Ian, 2026-10-31)")

# Iron Island back on the story path (Ian, 2026-10-31): Barry at the library
# door waits for Riley's Iron Island section to be done, where he waited for
# HM04 or Strength, which the Mine Badge alone now allows.
DIVERGED["scripts_canalave_city"] += (
    "; Barry lets the player into the library only once Riley's Iron Island section is done "
    "(Ian, 2026-10-31)")
# The whole of Iron Island in Byron's split (Ian, 2026-10-31): Canalave's gym
# loads Riley's state into a map-local var, and the Gym Guide turns the player
# back at the entrance until Riley's tag battle on B2F is won.
DIVERGED["scripts_canalave_city_gym"] += (
    "; then the Gym Guide turns the player back at the entrance until Riley's tag battle "
    "on Iron Island is won (Ian, 2026-10-31)")

# Riley's door battle on Iron Island moves to a free slot (trainer 87), so
# that his team there and his partner team on B2F, which keeps his own slot,
# can differ (a draft for Ian, 2026-10-31, docs/oxide/archive/splits/barry5-riley.md).
DIVERGED["scripts_iron_island"] += (
    "; Riley's door battle fights trainer 87, a free slot, so his partner team on B2F can "
    "differ from it (2026-10-31)")

# The B2F grunts are Officers Boreas and Laverna (Ian, 2026-11-01), so the
# scene names their objects by them.
DIVERGED["scripts_iron_island_b2f_left_room"] += (
    "; then the grunts' objects are named for Officers Boreas and Laverna (Ian, 2026-11-01)")

# The base ROM's Lucky Egg from Lucas or Dawn on Route 207 is dropped (Ian,
# 2026-10-31), with the choose-a-hand menu that led to it; the Dowsing
# Machine stays. Vanilla's Vs. Seeker is not restored: in Oxide that item is
# the Pocket PC, already given in Sandgem Town.
DIVERGED["scripts_route_207"] += (
    "; then the Lucky Egg after Lucas or Dawn's battle dropped, with its hand menu (Ian, 2026-10-31)")

# Eterna's Oak gives the Upgrade and sets the Kanto birds roaming only after
# the Hall of Fame (Ian, 2026-10-31; docs/oxide/archive/splits/byron-scripts.md). The base
# ROM leaves Oak's house as vanilla's, so the dry run never reaches it; the
# entry says why it differs from both.
DIVERGED["scripts_eterna_city_south_house"] = (
    "Oak's Upgrade and the roaming Kanto birds wait for the Hall of Fame (Ian, 2026-10-31)")
# Pal Park's lobby gains the partner double, the player and Lucas or Dawn
# against two Galactic officers once Oak's first-entry scene is over (Ian,
# 2026-10-31; docs/oxide/archive/splits/byron-scripts.md). The base ROM leaves the lobby as
# vanilla's, so the dry run never reaches it.
DIVERGED["scripts_pal_park_lobby"] = (
    "the partner double against two Galactic officers after Oak's first-entry scene "
    "(Ian, 2026-10-31)")
# The officers are Phobos and Deimos, the Jubilife pair (Ian, 2026-10-31;
# docs/oxide/archive/splits/phobos-deimos.md), so their local ids and movements carry the names.
DIVERGED["scripts_pal_park_lobby"] += "; then the officers named Phobos and Deimos (Ian, 2026-10-31)"
DIVERGED["scripts_init_pal_park_lobby"] = (
    "the frame table runs the partner double while the lobby's state is 1 (Ian, 2026-10-31)")
# Argenta, the Hall Matron, a fourth Frontier Brain (Ian, 2026-11-01;
# docs/oxide/archive/splits/argenta-place.md), stands in the lobby's north gallery once the
# partner double is won and asks before her fight. Her win gives a bundle of
# items once, under FLAG_UNUSED_0x054D.
DIVERGED["scripts_pal_park_lobby"] += (
    "; then Argenta, the Hall Matron, added with her fight and her item bundle "
    "(Ian, 2026-11-01; docs/oxide/archive/splits/argenta-place.md)")
# Barry on Canalave's bridge sends the player to Pal Park until its partner
# double is won (Ian, 2026-10-31; docs/oxide/archive/splits/byron-scripts.md).
DIVERGED["scripts_canalave_city"] += (
    "; then Barry fights on the bridge only once the Pal Park partner double is won, and "
    "sends the player there before it (Ian, 2026-10-31)")
# Thorton, the Factory Head, a third Frontier Brain (Ian, 2026-09-27 and
# 2026-10-31; docs/oxide/frontier-brains.md), stands in Ironworks Hall's
# heart and asks before his fight. Straight after the win the player picks
# one of the two starter lines they did not choose, fully evolved at level 40,
# given under FLAG_UNUSED_0x054E.
DIVERGED["scripts_fuego_ironworks_building"] = (
    "Thorton, the Factory Head, added with his fight, and the starter pick after it "
    "(Ian, 2026-10-31; docs/oxide/frontier-brains.md)")
# HQ's split (Ian, 2026-11-02; docs/oxide/hq-split.md): Veilstone's
# storage-key grunt fights, as free slot 101, before he drops the key; the
# HQ's nap-room bed refuses while the tower's gauntlet section is open; and
# the Ability Capsule's ball in 3F west's locked room takes a new visible
# item entry.
for _stem, _why in (
        ("scripts_veilstone_city", "the storage-key grunt fights before he drops the key"),
        ("scripts_galactic_hq_2f", "the nap-room bed refuses while the tower's gauntlet "
                                   "section is open"),
        ("scripts_visible_items", "a visible item entry for the HQ's Ability Capsule")):
    _why += " (Ian, 2026-11-02; docs/oxide/hq-split.md)"
    DIVERGED[_stem] = DIVERGED[_stem] + "; " + _why if _stem in DIVERGED else _why

# The man in Veilstone's northeast house gives nothing now (Ian, 2026-11-02;
# the QA pass of 2026-10-21, finding 13). His Elekid, Oxide's swap for
# vanilla's Porygon, is gone with its lines, and he says only his line for
# after the gift. Regenerating would bring the gift back.
DIVERGED["scripts_veilstone_city_northeast_house"] += (
    "; then the man's Elekid gift was removed too (Ian, 2026-11-02)")

# The nuzlocke rules (Ian, 2026-12-23; docs/oxide/nuzlocke-rules.md): whoever
# gives the first Poke Balls explains them and asks whether to show them, and
# the PC's Misc. menu can change the answer.
for _stem, _why in (
        ("scripts_route_202", "the nuzlocke rules explained and offered with the Poke Balls"),
        ("scripts_common", "the PC's Misc. menu has the nuzlocke rules' switch")):
    _why += " (Ian, 2026-12-23)"
    DIVERGED[_stem] = DIVERGED[_stem] + "; then " + _why if _stem in DIVERGED else _why

# Vitamins leave the game (Ian, 2026-12-22): no Pokemon in Oxide has EVs, and
# every fight is built on that. Veilstone's counter goes, the Battleground's
# partners give Mints and Bottle Caps instead, and the finds on the map that
# gave the player nothing hold something useful or are gone.
for _stem, _why in (
        ("scripts_veilstone_store_2f", "the vitamin counter removed"),
        ("scripts_battleground", "five Mints or Bottle Caps in place of fifty of a vitamin"),
        ("scripts_visible_items", "entries for the Mints and Bottle Caps found on the map")):
    _why += " (Ian, 2026-12-22)"
    DIVERGED[_stem] = DIVERGED[_stem] + "; then " + _why if _stem in DIVERGED else _why

# Mints and Bottle Caps come only from Dahlia, the Restaurant's meal and
# Argenta, and the Restaurant is an optional pair of late fights
# (docs/oxide/restaurant.md).
for _stem, _why in (
        ("scripts_battleground", "Sitrus Berries in place of the Mints and Bottle Caps"),
        ("scripts_visible_items", "the Magnet and Silver Powder back in place of two Mints"),
        ("scripts_game_corner", "Dahlia gives one Mint, drawn when the save starts"),
        ("scripts_pal_park_lobby", "Argenta gives no Gold Bottle Cap"),
        ("scripts_route_221_house", "a Silk Scarf in place of the Focus Sash"),
        ("scripts_init_new_game", "the draw for the save's two Mints"),
        ("scripts_restaurant", "the one meal, the chef's special and their prizes")):
    _why += " (Ian, 2026-12-22)"
    DIVERGED[_stem] = DIVERGED[_stem] + "; then " + _why if _stem in DIVERGED else _why

# The League's build (Ian's picks of 2026-12-22; docs/oxide/league-build.md):
# Palmer, the fifth Frontier Brain, stands at Route 224's mouth and keeps the
# rest of the route shut until he is beaten, and Victory Road's
# Collector leaves once Barry is beaten at the League's door.
for _stem, _why in (
        ("scripts_route_224", "Palmer added with his fight, and a trigger that turns the player back"),
        ("scripts_victory_road_1f", "the Collector leaves once Barry 6 is beaten")):
    _why += " (Ian, 2026-12-22; docs/oxide/league-build.md)"
    DIVERGED[_stem] = DIVERGED[_stem] + "; then " + _why if _stem in DIVERGED else _why

# The comeback spin (Ian, 2026-12-23; docs/oxide/comeback-spin.md): one scene
# for two counters.
for _stem, _why in (
        ("scripts_common", "the comeback spin's scene added"),
        ("scripts_jubilife_tv_1f", "Felicity offers the comeback spin"),
        ("scripts_game_corner", "the comeback spin's machine added")):
    _why += " (Ian, 2026-12-23)"
    DIVERGED[_stem] = DIVERGED[_stem] + "; then " + _why if _stem in DIVERGED else _why

DIVERGED["scripts_route_209_lost_tower_1f"] = (
    "the keeper who counts the fallen (Ian, 2026-12-24; docs/oxide/lost-tower-keeper.md)")
DIVERGED["scripts_common"] += "; then the Lost Tower's graves added (Ian, 2026-12-24)"
# The Repel switch (Ian, 2026-12-26): L works it, and Rowan's assistant in Route
# 206's north gate hands it over once Jupiter is beaten.
DIVERGED["scripts_common"] += "; then the Repel switch's on and off added (Ian, 2026-12-26)"
DIVERGED["scripts_route_206_cycling_road_north_gate"] = (
    "the assistant gives the Repel switch once Jupiter is beaten (Ian, 2026-12-26)")
# Volkner's gym battle is a double against him alone (Ian, 2026-12-24): both foe
# slots name him, and he turns away a player with one Pokemon able to fight.
DIVERGED["scripts_sunyshore_city_gym_room_3"] += (
    "; then Volkner's battle made a double, with a turn-away for a player "
    "with fewer than two Pokemon able to fight (Ian, 2026-12-24)")

DIVERGED["scripts_route_209"] = "nobody comes out of the Hallowed Tower in alpha 1 (Ian, 2026-12-26)"

BANNER = """@ Generated by tools/oxide/bulk_scripts.py from the base ROM's bytecode.
@ Byte-exact but machine-shaped: labels are offsets and operands are mostly
@ numbers. Rewrite in the repo's idiom when this map gets proper attention.
"""

# Mira's rescue (Ian, 2026-12-25; docs/oxide/mira-rescue.md): eight of Team
# Galactic on the way out of Wayward Cave once she joins, one evolution stone
# of the player's choice from Route 207's scientist, and Mira gone once
# Fantina is beaten.
for _stem, _why in (("scripts_wayward_cave_1f", "Mira asks first, brings out Team Galactic's eight and leaves at the Relic Badge"),
                    ("scripts_route_207", "the scientist pays with one evolution stone of the player's choice"),
                    ("scripts_iron_island_b2f_left_room", "Boreas and Laverna remember the player from Wayward Cave")):
    _why += " (Ian, 2026-12-25)"
    DIVERGED[_stem] = DIVERGED[_stem] + "; then " + _why if _stem in DIVERGED else _why

# Marley to Shaymin (Ian, 2026-12-25; docs/oxide/marley-build.md).
for _stem, _why in (("scripts_victory_road_1f_room_2", "Marley asks first, fights with six and gives a Mint"),
                    ("scripts_route_224", "Palmer gives an Ability Patch and opens the road when beaten, and the scene at the "
                                          "stone tablet, with three Pokemon each against Riley and Buck, ends with Shaymin")):
    _why += " (Ian, 2026-12-25)"
    DIVERGED[_stem] = DIVERGED[_stem] + "; then " + _why if _stem in DIVERGED else _why

# The optional set fights leave with their split's badge unless they were
# beaten first (Ian, 2026-12-25; docs/oxide/expiring-fights.md).
for _stem, _why in (("scripts_game_corner", "Dahlia leaves at the Fen Badge"),
                    ("scripts_init_game_corner", "the entry that hides Dahlia"),
                    ("scripts_veilstone_city_prize_exchange", "the counter opens at the Fen Badge without Dahlia"),
                    ("scripts_pokemon_mansion", "Darach, Caitlin and the maids' knockout end at the Fen Badge"),
                    ("scripts_pokemon_mansion_office", "the maid says Darach took the Egg along"),
                    ("scripts_fuego_ironworks_building", "Thorton leaves at the Mine Badge"),
                    ("scripts_pal_park_lobby", "Argenta leaves at the Mine Badge"),
                    ("scripts_restaurant", "the five meals end at the Beacon Badge")):
    _why += " (Ian, 2026-12-25)"
    DIVERGED[_stem] = DIVERGED[_stem] + "; then " + _why if _stem in DIVERGED else _why

# Seven prizes went to trainers who are passing through and leave once their
# split's boss is beaten (Ian, 2026-12-25; docs/oxide/expiring-fights.md).
for _stem, _why in (("scripts_route_205_north", "Idol Dolly and the Eviolite"),
                    ("scripts_init_route_205_north", "the entry that hides Dolly"),
                    ("scripts_route_222", "the travelling circus, the Eject Button and the Red Card"),
                    ("scripts_route_225", "Nima and Blaise, Aura Sphere and Outrage"),
                    ("scripts_init_route_225", "the entry that hides Nima and Blaise"),
                    ("scripts_route_228", "Scientist Janus and the Ability Patch"),
                    ("scripts_route_229", "Jo and Hank and the Assault Vest"),
                    ("scripts_init_route_229", "the entry that hides Jo and Hank"),
                    ("scripts_sunyshore_city", "Gentleman Percy and the Weakness Policy")):
    _why += " (Ian, 2026-12-25)"
    DIVERGED[_stem] = DIVERGED[_stem] + "; then " + _why if _stem in DIVERGED else _why

# What the base ROM added for after the League is gone, since the game ends at
# the Hall of Fame, and so are its training maids, its healing Happinies and
# the candy clown (Ian, 2026-12-25).
for _stems, _why in (
    (("oreburgh_city", "eterna_city", "hearthome_city", "veilstone_city", "pastoria_city",
                 "canalave_city", "snowpoint_city", "sunyshore_city", "pokemon_league", "pokemon_day_care"),
                "the maid who trained the party is gone"),
    (("oreburgh_city_gym", "eterna_city_gym", "hearthome_city_gym_leader_room", "veilstone_city_gym",
                 "pastoria_city_gym", "canalave_city_gym", "snowpoint_city_gym", "sunyshore_city_gym_room_3"),
                "the healing Happiny is gone, and the leader no longer offers a rematch"),
    (("twinleaf_town",), "the esper's fifteen legendary battles and the Rare Candy clown are gone"),
    (("route_201",), "the deliveryman and his briefcase of starters are gone"),
    (("empty", "resort_area", "stark_mountain_room_1", "turnback_cave_giratina_room"), "the superboss is gone"),
    (("battleground",), "nobody offers a battle any more"),
    (("hearthome_city_pokemon_fan_club",), "the clown whose gift went before is gone"),
    (("pokemon_league_champion_room",), "the line about superbosses and resets is gone"),
    (("sandgem_town_pokemon_research_lab",), "Prof. Oak no longer gives the items that open Arceus, Darkrai and Shaymin"),
):
    for _stem in _stems:
        _stem = f"scripts_{_stem}"
        _said = f"{_why} (Ian, 2026-12-25)"
        DIVERGED[_stem] = f"{DIVERGED[_stem]}; then {_said}" if _stem in DIVERGED else _said

# Canalave's catch need not come out of the water: a sailor on the quay trades
# his talking Chatot for a Tentacool (Ian, 2026-12-25).
DIVERGED["scripts_canalave_city"] += "; then the quay sailor's trade (Ian, 2026-12-25)"

# Rotom waits for Maylene's badge and the night (Ian, 2026-12-25), and a
# delivery man in Veilstone's store tells of the TV it is in.
for _stem, _why in (("scripts_old_chateau_back_middle_west_room",
                     "Rotom, at level 35, wakes at night once the player has the Cobble Badge"),
                    ("scripts_veilstone_store_4f", "the delivery man who tells of the Old Chateau's TV")):
    _why += " (Ian, 2026-12-25)"
    DIVERGED[_stem] = DIVERGED[_stem] + "; then " + _why if _stem in DIVERGED else _why


def prefix_for(stem):
    return "".join(part.capitalize() for part in stem.split("_"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=os.path.expanduser("~/roms/base.nds"))
    ap.add_argument("--vanilla", default=os.path.expanduser("~/roms/vanilla.nds"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--built", default="build/pokeplatinum.us.nds",
                    help="skip scripts this build already gets right, so maps "
                         "already carried over by hand keep their idiomatic source")
    a = ap.parse_args()

    base, van = imp.Rom(a.base), imp.Rom(a.vanilla)
    already = set()
    if os.path.isfile(a.built):
        built = imp.Rom(a.built).narc(sd.SCRIPTS_NARC)
        ref = base.narc(sd.SCRIPTS_NARC)
        already = {i for i in range(min(len(built), len(ref)))
                   if bytes(built[i]) == bytes(ref[i])}
    bs, vs = base.narc(sd.SCRIPTS_NARC), van.narc(sd.SCRIPTS_NARC)
    order = [l.strip() for l in open(os.path.join(ROOT, "res/field/scripts/scripts.order")) if l.strip()]

    sd.use_base_rom_table(True)
    written, skipped, failed = 0, [], []
    for i in range(len(bs)):
        if bytes(bs[i]) == bytes(vs[i]):
            continue
        if i in already:
            continue  # this build already matches the base ROM here
        if i >= len(order):
            skipped.append(f"member {i}: not in scripts.order")
            continue
        stem = order[i]
        path = os.path.join(ROOT, "res", "field", "scripts", stem + ".s")
        if not os.path.isfile(path):
            skipped.append(f"{stem}: no .s in res/")
            continue
        # the diverged reason first: it is the more useful one to read
        if stem in DIVERGED:
            skipped.append(f"{stem}: deliberately diverged, left alone ({DIVERGED[stem]})")
            continue
        if sd.is_init_script(stem):
            skipped.append(f"{stem}: init script, different format")
            continue
        try:
            body = sd.emit_source(bs[i], prefix_for(stem[len("scripts_"):]))
        except Exception as exc:
            failed.append(f"{stem}: {exc}")
            continue
        text = BANNER + body
        if not a.dry_run:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        written += 1
        if a.limit and written >= a.limit:
            break

    print(f"{'would write' if a.dry_run else 'wrote'} {written} script files; "
          f"{len(skipped)} skipped, {len(failed)} failed")
    for line in (skipped + failed)[:12]:
        print("  " + line)


if __name__ == "__main__":
    main()
