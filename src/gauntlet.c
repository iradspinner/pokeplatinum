#include "gauntlet.h"

#include <nitro.h>

#include "constants/heap.h"
#include "constants/map_object.h"
#include "constants/savedata/vars_flags.h"
#include "generated/items.h"
#include "generated/map_headers.h"
#include "generated/trainers.h"

#include "field/field_system.h"

#include "bag.h"
#include "location.h"
#include "player_avatar.h"
#include "savedata.h"
#include "script_manager.h"
#include "vars_flags.h"

// Platinum Oxide: the gauntlets (Ian, 2026-09-27 and 2026-09-29). The
// sections, and why each map and warp is listed, are in docs/oxide/gauntlets.md.
//
// VAR_GAUNTLET_SECTION holds the open section's number, or GAUNTLET_NONE. A
// section opens when the player arrives through one of its ways in and one
// of its trainers is still to beat. It stays open while the player is on one
// of its maps, which include the dead-end pockets a detour leads to, so that
// stepping into a side room does not close it. It closes on arrival anywhere
// else: its way forward, a scripted warp, a whiteout. A section whose
// trainers are all beaten, or hidden by the story, counts as closed too.

enum GauntletSectionID {
    GAUNTLET_NONE = 0,
    GAUNTLET_ETERNA_BUILDING_1F_2F,
    GAUNTLET_ETERNA_BUILDING_3F,
    GAUNTLET_GALACTIC_HQ_BASEMENT,
    GAUNTLET_GALACTIC_HQ_1F,
    GAUNTLET_GALACTIC_HQ_2F,
    GAUNTLET_GALACTIC_HQ_TOWER,
    GAUNTLET_MT_CORONET_TUNNEL,
    GAUNTLET_MT_CORONET_CLIMB,
    GAUNTLET_VICTORY_ROAD_NEAR,
    GAUNTLET_VICTORY_ROAD_FAR,
    GAUNTLET_LEAGUE,
    GAUNTLET_SECTION_COUNT,
};

typedef struct GauntletWarp {
    u16 mapHeaderID;
    u16 warpIndex;
    // A way back is refused only while the player holds this item (ITEM_NONE:
    // no such test). No section names one since section 6 moved to 3F's east
    // stairs (2026-11-02); the field stays for a way on behind a locked door.
    u16 unlessMissingItem;
    // The reverse: a way back is refused only until the player holds this
    // item (ITEM_NONE: no such test). The Galactic HQ's basement run refuses
    // its warp back to the warehouse until the Galactic Key is fetched, so a
    // player who comes back in with the key can always walk out again.
    u16 untilHeldItem;
} GauntletWarp;

typedef struct GauntletTrainer {
    u16 trainerID;
    // The trainer's map object is hidden while this flag is set (0: never).
    u16 hideFlag;
} GauntletTrainer;

#define GAUNTLET_MAX_MAPS     10
#define GAUNTLET_MAX_WARPS    4
#define GAUNTLET_MAX_TRAINERS 5

typedef struct GauntletSection {
    u16 maps[GAUNTLET_MAX_MAPS]; // ends at the first MAP_HEADER_INVALID or the size
    GauntletWarp waysIn[GAUNTLET_MAX_WARPS];
    GauntletWarp waysBack[GAUNTLET_MAX_WARPS];
    GauntletTrainer trainers[GAUNTLET_MAX_TRAINERS];
} GauntletSection;

#define END_MAPS     MAP_HEADER_INVALID
#define END_WARPS    { MAP_HEADER_INVALID, 0, ITEM_NONE, ITEM_NONE }
#define END_TRAINERS { 0, 0 }

// Today's sections (the balance plan, "The gauntlets, reworked on Ian's
// rulings"), placed on the maps as they are walked. Ian's case-by-case
// ruling on the trainers above their split's average edits the trainer lists.
static const GauntletSection sGauntletSections[GAUNTLET_SECTION_COUNT] = {
    // 3F stays among the maps for the dead-end pocket off 2F's east stairs,
    // so a detour there keeps the lock. Arriving on 3F's main side is the way
    // forward and closes the section (sGauntletExits below).
    [GAUNTLET_ETERNA_BUILDING_1F_2F] = {
        .maps = { MAP_HEADER_TEAM_GALACTIC_ETERNA_BUILDING_1F, MAP_HEADER_TEAM_GALACTIC_ETERNA_BUILDING_2F, MAP_HEADER_TEAM_GALACTIC_ETERNA_BUILDING_3F, MAP_HEADER_ROTOMS_ROOM, END_MAPS },
        .waysIn = { { MAP_HEADER_TEAM_GALACTIC_ETERNA_BUILDING_1F, 0, ITEM_NONE, ITEM_NONE }, END_WARPS },
        .waysBack = { { MAP_HEADER_TEAM_GALACTIC_ETERNA_BUILDING_1F, 0, ITEM_NONE, ITEM_NONE }, END_WARPS },
        .trainers = {
            { TRAINER_GALACTIC_GRUNT_TEAM_GALACTIC_ETERNA_BUILDING_1F_1, FLAG_HIDE_ETERNA_CITY_GALACTIC_GRUNTS },
            { TRAINER_GALACTIC_GRUNT_TEAM_GALACTIC_ETERNA_BUILDING_1F_2, FLAG_HIDE_ETERNA_CITY_GALACTIC_GRUNTS },
            { TRAINER_GALACTIC_GRUNT_TEAM_GALACTIC_ETERNA_BUILDING_2F_1, FLAG_HIDE_ETERNA_CITY_GALACTIC_GRUNTS },
            { TRAINER_GALACTIC_GRUNT_TEAM_GALACTIC_ETERNA_BUILDING_2F_2, FLAG_HIDE_ETERNA_CITY_GALACTIC_GRUNTS },
            END_TRAINERS,
        },
    },
    // Retired (Ian, 2026-10-31): 3F holds Officer Moira, and named officers
    // stay outside every gauntlet, so Scientist Travon and Moira are fought
    // with healing allowed. The entry stays, empty, so that the later
    // sections keep their numbers in VAR_GAUNTLET_SECTION; with no maps and
    // no trainers it never opens.
    [GAUNTLET_ETERNA_BUILDING_3F] = {
        .maps = { END_MAPS },
        .waysIn = { END_WARPS },
        .waysBack = { END_WARPS },
        .trainers = { END_TRAINERS },
    },
    // The HQ is two halves (Ian's answer of 2026-11-02 to
    // docs/oxide/hq-split-map.md, question 4). The basement run goes from the
    // warehouse down into B2F, then B1F, 1F's back rooms, 2F's west side
    // (3F's west side a detour off it), Fredrick's room and B2F's north end,
    // where the Galactic Key lies; its way on is back out through the
    // warehouse, so that warp is refused only until the key is held. The
    // lobby, 2F's east side and 3F's east side share no tile with it, so
    // listing all five floors keeps the lock on every pocket the run reaches.
    // Arriving in the warehouse closes it.
    [GAUNTLET_GALACTIC_HQ_BASEMENT] = {
        .maps = { MAP_HEADER_GALACTIC_HQ_B2F, MAP_HEADER_GALACTIC_HQ_B1F, MAP_HEADER_GALACTIC_HQ_1F, MAP_HEADER_GALACTIC_HQ_2F, MAP_HEADER_GALACTIC_HQ_3F, END_MAPS },
        .waysIn = { { MAP_HEADER_GALACTIC_HQ_B2F, 2, ITEM_NONE, ITEM_NONE }, END_WARPS },
        .waysBack = { { MAP_HEADER_GALACTIC_HQ_B2F, 2, ITEM_NONE, ITEM_GALACTIC_KEY }, END_WARPS },
        .trainers = {
            { TRAINER_GALACTIC_GRUNT_GALACTIC_HQ_B2F_1, FLAG_HIDE_GALACTIC_HQ_TEAM_GALACTIC },
            { TRAINER_GALACTIC_GRUNT_GALACTIC_HQ_B2F_2, FLAG_HIDE_GALACTIC_HQ_TEAM_GALACTIC },
            { TRAINER_DUMMY_100, FLAG_HIDE_GALACTIC_HQ_TEAM_GALACTIC },
            { TRAINER_GALACTIC_GRUNT_GALACTIC_HQ_1F, FLAG_HIDE_GALACTIC_HQ_TEAM_GALACTIC },
            { TRAINER_SCIENTIST_FREDRICK, FLAG_HIDE_GALACTIC_HQ_TEAM_GALACTIC },
        },
    },
    // Retired (Ian, 2026-11-02): 1F's and 2F's sections were drawn on a walk
    // that read the HQ as one climb, and the basement run and the tower now
    // hold their trainers. The entries stay, empty, so that the later
    // sections keep their numbers in VAR_GAUNTLET_SECTION.
    [GAUNTLET_GALACTIC_HQ_1F] = {
        .maps = { END_MAPS },
        .waysIn = { END_WARPS },
        .waysBack = { END_WARPS },
        .trainers = { END_TRAINERS },
    },
    [GAUNTLET_GALACTIC_HQ_2F] = {
        .maps = { END_MAPS },
        .waysIn = { END_WARPS },
        .waysBack = { END_WARPS },
        .trainers = { END_TRAINERS },
    },
    // The tower, reached with the Galactic Key from the lobby (Ian,
    // 2026-11-02): 2F's east side, the hall and Cyrus's speech, the nap room
    // on 2F's north-east side, and 3F's east side, up to the stairs to Cyrus
    // on 4F. The lobby's stairs up are its way in and its refused way back,
    // and arriving on 4F closes it, so the officers in the lobby and on 4F
    // stand outside it. The nap room's bed refuses while it is open
    // (scripts_galactic_hq_2f.s). This was section 6, 3F's east side alone,
    // from earlier on 2026-11-02; it grew down to the lobby's stairs. Until
    // then section 6 opened on 2F's west stairs and refused them while the
    // key was held, which shut a player with the key into 3F's west side.
    [GAUNTLET_GALACTIC_HQ_TOWER] = {
        .maps = { MAP_HEADER_GALACTIC_HQ_2F, MAP_HEADER_GALACTIC_HQ_HALL, MAP_HEADER_GALACTIC_HQ_3F, END_MAPS },
        .waysIn = { { MAP_HEADER_GALACTIC_HQ_2F, 2, ITEM_NONE, ITEM_NONE }, END_WARPS },
        .waysBack = { { MAP_HEADER_GALACTIC_HQ_2F, 2, ITEM_NONE, ITEM_NONE }, END_WARPS },
        .trainers = {
            { TRAINER_GALACTIC_GRUNT_GALACTIC_HQ_2F_2, FLAG_HIDE_GALACTIC_HQ_TEAM_GALACTIC },
            { TRAINER_GALACTIC_GRUNT_GALACTIC_HQ_2F_3, FLAG_HIDE_GALACTIC_HQ_TEAM_GALACTIC },
            { TRAINER_SCIENTIST_DARRIUS, FLAG_HIDE_GALACTIC_HQ_TEAM_GALACTIC },
            { TRAINER_GALACTIC_GRUNT_GALACTIC_HQ_3F_3, FLAG_HIDE_GALACTIC_HQ_TEAM_GALACTIC },
            { TRAINER_GALACTIC_GRUNT_GALACTIC_HQ_3F_4, FLAG_HIDE_GALACTIC_HQ_TEAM_GALACTIC },
        },
    },
    // The climb has two routes that meet on the outside north ledge: this
    // tunnel from Route 211's room, and the southern one below.
    [GAUNTLET_MT_CORONET_TUNNEL] = {
        .maps = { MAP_HEADER_MT_CORONET_1F_TUNNEL_ROOM, END_MAPS },
        .waysIn = { { MAP_HEADER_MT_CORONET_1F_TUNNEL_ROOM, 1, ITEM_NONE, ITEM_NONE }, END_WARPS },
        .waysBack = { { MAP_HEADER_MT_CORONET_1F_TUNNEL_ROOM, 1, ITEM_NONE, ITEM_NONE }, END_WARPS },
        .trainers = {
            { TRAINER_GALACTIC_GRUNT_MT_CORONET_TUNNEL_ROOM_2, FLAG_HIDE_MT_CORONET_GALACTIC_GRUNTS },
            { TRAINER_GALACTIC_GRUNT_MT_CORONET_TUNNEL_ROOM_3, FLAG_HIDE_MT_CORONET_GALACTIC_GRUNTS },
            { TRAINER_GALACTIC_GRUNT_MT_CORONET_TUNNEL_ROOM_1, FLAG_HIDE_MT_CORONET_GALACTIC_GRUNTS },
            END_TRAINERS,
        },
    },
    // 3F, the outside ledges and 4F, up to 5F. The north ledge's cave mouth
    // into the tunnel leads back down to Route 211, so it is a way back. 5F
    // is left out, so the section closes on arrival there: Officers Somnu
    // and Moira wait on 5F, and named officers stay outside every gauntlet
    // (Ian, 2026-10-31), so the player may heal before them.
    [GAUNTLET_MT_CORONET_CLIMB] = {
        .maps = { MAP_HEADER_MT_CORONET_3F, MAP_HEADER_MT_CORONET_2F, MAP_HEADER_MT_CORONET_OUTSIDE_SOUTH, MAP_HEADER_MT_CORONET_4F_ROOMS_1_AND_2, MAP_HEADER_MT_CORONET_OUTSIDE_NORTH, MAP_HEADER_MT_CORONET_4F_ROOM_3, END_MAPS },
        .waysIn = { { MAP_HEADER_MT_CORONET_3F, 0, ITEM_NONE, ITEM_NONE }, END_WARPS },
        .waysBack = {
            { MAP_HEADER_MT_CORONET_3F, 0, ITEM_NONE, ITEM_NONE },
            { MAP_HEADER_MT_CORONET_OUTSIDE_NORTH, 2, ITEM_NONE, ITEM_NONE },
            END_WARPS,
        },
        .trainers = {
            { TRAINER_GALACTIC_GRUNT_MT_CORONET_3F_1, FLAG_HIDE_MT_CORONET_GALACTIC_GRUNTS },
            { TRAINER_GALACTIC_GRUNT_MT_CORONET_3F_2, FLAG_HIDE_MT_CORONET_GALACTIC_GRUNTS },
            { TRAINER_GALACTIC_GRUNT_MT_CORONET_4F_1, FLAG_HIDE_MT_CORONET_GALACTIC_GRUNTS },
            { TRAINER_GALACTIC_GRUNT_MT_CORONET_4F_2, FLAG_HIDE_MT_CORONET_GALACTIC_GRUNTS },
            END_TRAINERS,
        },
    },
    // Victory Road's 1F runs from the entrance to the exit on its own; 2F and
    // B1F are detours off it, so the lock holds there. The line between the
    // two halves is in sGauntletLines.
    [GAUNTLET_VICTORY_ROAD_NEAR] = {
        .maps = { MAP_HEADER_VICTORY_ROAD_1F, MAP_HEADER_VICTORY_ROAD_2F, MAP_HEADER_VICTORY_ROAD_B1F, END_MAPS },
        .waysIn = {
            { MAP_HEADER_VICTORY_ROAD_1F, 7, ITEM_NONE, ITEM_NONE },
            { MAP_HEADER_VICTORY_ROAD_1F, 9, ITEM_NONE, ITEM_NONE },
            { MAP_HEADER_VICTORY_ROAD_1F, 10, ITEM_NONE, ITEM_NONE },
            END_WARPS,
        },
        .waysBack = {
            { MAP_HEADER_VICTORY_ROAD_1F, 7, ITEM_NONE, ITEM_NONE },
            { MAP_HEADER_VICTORY_ROAD_1F, 9, ITEM_NONE, ITEM_NONE },
            { MAP_HEADER_VICTORY_ROAD_1F, 10, ITEM_NONE, ITEM_NONE },
            END_WARPS,
        },
        .trainers = {
            { TRAINER_PSYCHIC_BRYCE, 0 },
            { TRAINER_BIRD_KEEPER_HANA, 0 },
            { TRAINER_ACE_TRAINER_MARIAH, 0 },
            END_TRAINERS,
        },
    },
    // Entered only across the line. The back rooms lead out to Route 224.
    [GAUNTLET_VICTORY_ROAD_FAR] = {
        .maps = { MAP_HEADER_VICTORY_ROAD_1F, MAP_HEADER_VICTORY_ROAD_2F, MAP_HEADER_VICTORY_ROAD_B1F, MAP_HEADER_VICTORY_ROAD_1F_ROOM_1, MAP_HEADER_VICTORY_ROAD_1F_ROOM_2, MAP_HEADER_VICTORY_ROAD_1F_ROOM_3, END_MAPS },
        .waysIn = { END_WARPS },
        .waysBack = { { MAP_HEADER_VICTORY_ROAD_1F_ROOM_3, 1, ITEM_NONE, ITEM_NONE }, END_WARPS },
        .trainers = {
            { TRAINER_BLACK_BELT_MILES, 0 },
            { TRAINER_DRAGON_TAMER_CLINTON, 0 },
            { TRAINER_VETERAN_EDGAR, 0 },
            END_TRAINERS,
        },
    },
    // The Elite Four and Cynthia are fought with one six (Ian, 2026-12-22):
    // the Pocket PC is shut from Aaron's door, and healing is left to the
    // player's own medicine. Each room's door shuts behind the player, so no
    // way back needs refusing. These five are beaten by a script that sets no
    // trainer flag, so the list never empties and only leaving the maps (the
    // hallway to the Hall of Fame, or a whiteout) closes the section. It
    // opens again on every later visit, rematches included.
    [GAUNTLET_LEAGUE] = {
        .maps = { MAP_HEADER_POKEMON_LEAGUE_AARON_ROOM, MAP_HEADER_POKEMON_LEAGUE_ELEVATOR_TO_BERTHA_ROOM, MAP_HEADER_POKEMON_LEAGUE_BERTHA_ROOM, MAP_HEADER_POKEMON_LEAGUE_ELEVATOR_TO_FLINT_ROOM, MAP_HEADER_POKEMON_LEAGUE_FLINT_ROOM, MAP_HEADER_POKEMON_LEAGUE_ELEVATOR_TO_LUCIAN_ROOM, MAP_HEADER_POKEMON_LEAGUE_LUCIAN_ROOM, MAP_HEADER_POKEMON_LEAGUE_ELEVATOR_TO_CHAMPION_ROOM, MAP_HEADER_POKEMON_LEAGUE_CHAMPION_ROOM, END_MAPS },
        .waysIn = { { MAP_HEADER_POKEMON_LEAGUE_AARON_ROOM, 1, ITEM_NONE, ITEM_NONE }, END_WARPS },
        .waysBack = { END_WARPS },
        .trainers = {
            { TRAINER_ELITE_FOUR_AARON, 0 },
            { TRAINER_ELITE_FOUR_BERTHA, 0 },
            { TRAINER_ELITE_FOUR_FLINT, 0 },
            { TRAINER_ELITE_FOUR_LUCIAN, 0 },
            { TRAINER_CHAMPION_CYNTHIA, 0 },
        },
    },
};

// A line across a corridor that splits one map between two sections: two
// tiles one step apart, each carrying a coord event that runs the field moves
// archive's line script. Stepping onto the far tile facing the way forward
// opens the section beyond; stepping onto the near tile facing back, while
// that section is open, turns the player around.
typedef struct GauntletLine {
    u16 mapHeaderID;
    u16 nearX, nearZ;
    u16 farX, farZ;
    u8 forwardDir;
    u8 sectionBeyond;
} GauntletLine;

static const GauntletLine sGauntletLines[] = {
    { MAP_HEADER_VICTORY_ROAD_1F, 13, 27, 13, 26, DIR_NORTH, GAUNTLET_VICTORY_ROAD_FAR },
};

// Arrivals that close a section although they land on one of its maps: the
// way forward leads onto a map that also holds one of the section's
// dead-end pockets.
typedef struct GauntletExit {
    u16 mapHeaderID;
    u16 warpIndex;
    u16 section;
} GauntletExit;

static const GauntletExit sGauntletExits[] = {
    // The stairs up from 2F's main side, onto 3F's main side.
    { MAP_HEADER_TEAM_GALACTIC_ETERNA_BUILDING_3F, 2, GAUNTLET_ETERNA_BUILDING_1F_2F },
};

static u16 *GetSectionVar(FieldSystem *fieldSystem)
{
    return VarsFlags_GetVarAddress(SaveData_GetVarsFlags(fieldSystem->saveData), VAR_GAUNTLET_SECTION);
}

static BOOL SectionHasMap(const GauntletSection *section, u16 mapHeaderID)
{
    for (int i = 0; i < GAUNTLET_MAX_MAPS && section->maps[i] != MAP_HEADER_INVALID; i++) {
        if (section->maps[i] == mapHeaderID) {
            return TRUE;
        }
    }

    return FALSE;
}

static const GauntletWarp *FindWarp(const GauntletWarp *warps, u16 mapHeaderID, int warpIndex)
{
    for (int i = 0; i < GAUNTLET_MAX_WARPS && warps[i].mapHeaderID != MAP_HEADER_INVALID; i++) {
        if (warps[i].mapHeaderID == mapHeaderID && warps[i].warpIndex == warpIndex) {
            return &warps[i];
        }
    }

    return NULL;
}

// A trainer counts while unbeaten and on the map: the story hides some
// sections' trainers before or after its own part, and a section must never
// wait on a trainer the player cannot reach.
static BOOL HasTrainersLeft(FieldSystem *fieldSystem, const GauntletSection *section)
{
    VarsFlags *varsFlags = SaveData_GetVarsFlags(fieldSystem->saveData);

    for (int i = 0; i < GAUNTLET_MAX_TRAINERS && section->trainers[i].trainerID != 0; i++) {
        const GauntletTrainer *trainer = &section->trainers[i];

        if (Script_IsTrainerDefeated(fieldSystem, trainer->trainerID)) {
            continue;
        }

        if (trainer->hideFlag != 0 && VarsFlags_CheckFlag(varsFlags, trainer->hideFlag)) {
            continue;
        }

        return TRUE;
    }

    return FALSE;
}

static const GauntletSection *GetOpenSection(FieldSystem *fieldSystem)
{
    u16 id = *GetSectionVar(fieldSystem);

    if (id == GAUNTLET_NONE || id >= GAUNTLET_SECTION_COUNT) {
        return NULL;
    }

    const GauntletSection *section = &sGauntletSections[id];

    if (!SectionHasMap(section, fieldSystem->location->mapHeaderID) || !HasTrainersLeft(fieldSystem, section)) {
        return NULL;
    }

    return section;
}

static void OpenSection(FieldSystem *fieldSystem, u16 id)
{
    *GetSectionVar(fieldSystem) = HasTrainersLeft(fieldSystem, &sGauntletSections[id]) ? id : GAUNTLET_NONE;
}

// noWarp: the player walked across a seam between two overworld maps, and
// the location's warp index is left over from an earlier warp.
void Gauntlet_OnMapChange(FieldSystem *fieldSystem, BOOL noWarp)
{
    const Location *location = fieldSystem->location;
    u16 *sectionVar = GetSectionVar(fieldSystem);

    if (!noWarp && location->warpId != WARP_ID_NONE) {
        for (u16 id = GAUNTLET_NONE + 1; id < GAUNTLET_SECTION_COUNT; id++) {
            if (FindWarp(sGauntletSections[id].waysIn, location->mapHeaderID, location->warpId) != NULL) {
                OpenSection(fieldSystem, id);
                return;
            }
        }

        for (int i = 0; i < NELEMS(sGauntletExits); i++) {
            const GauntletExit *wayOut = &sGauntletExits[i];

            if (wayOut->mapHeaderID == location->mapHeaderID && wayOut->warpIndex == location->warpId
                && *sectionVar == wayOut->section) {
                *sectionVar = GAUNTLET_NONE;
                return;
            }
        }
    }

    if (*sectionVar != GAUNTLET_NONE
        && (*sectionVar >= GAUNTLET_SECTION_COUNT || !SectionHasMap(&sGauntletSections[*sectionVar], location->mapHeaderID))) {
        *sectionVar = GAUNTLET_NONE;
    }
}

BOOL Gauntlet_IsOpen(FieldSystem *fieldSystem)
{
    return GetOpenSection(fieldSystem) != NULL;
}

BOOL Gauntlet_RefusesWarp(FieldSystem *fieldSystem, int warpIndex)
{
    const GauntletSection *section = GetOpenSection(fieldSystem);

    if (section == NULL) {
        return FALSE;
    }

    const GauntletWarp *wayBack = FindWarp(section->waysBack, fieldSystem->location->mapHeaderID, warpIndex);

    if (wayBack == NULL) {
        return FALSE;
    }

    Bag *bag = SaveData_GetBag(fieldSystem->saveData);

    if (wayBack->unlessMissingItem != ITEM_NONE
        && !Bag_CanRemoveItem(bag, wayBack->unlessMissingItem, 1, HEAP_ID_FIELD1)) {
        return FALSE;
    }

    if (wayBack->untilHeldItem != ITEM_NONE
        && Bag_CanRemoveItem(bag, wayBack->untilHeldItem, 1, HEAP_ID_FIELD1)) {
        return FALSE;
    }

    return TRUE;
}

enum GauntletLineResult Gauntlet_StepOnLine(FieldSystem *fieldSystem)
{
    int x = PlayerAvatar_GetXPos(fieldSystem->playerAvatar);
    int z = PlayerAvatar_GetZPos(fieldSystem->playerAvatar);
    int dir = PlayerAvatar_GetFacingDir(fieldSystem->playerAvatar);

    for (int i = 0; i < NELEMS(sGauntletLines); i++) {
        const GauntletLine *line = &sGauntletLines[i];

        if (line->mapHeaderID != fieldSystem->location->mapHeaderID) {
            continue;
        }

        if (x == line->farX && z == line->farZ && dir == line->forwardDir) {
            OpenSection(fieldSystem, line->sectionBeyond);
            return GAUNTLET_LINE_NOTHING;
        }

        if (x == line->nearX && z == line->nearZ && dir != line->forwardDir
            && *GetSectionVar(fieldSystem) == line->sectionBeyond && Gauntlet_IsOpen(fieldSystem)) {
            return GAUNTLET_LINE_TURN_BACK;
        }
    }

    return GAUNTLET_LINE_NOTHING;
}
