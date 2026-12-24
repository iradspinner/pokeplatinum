#include "scrcmd_nuzlocke_memorial.h"

#include <nitro.h>

#include "constants/narc.h"
#include "constants/nuzlocke_memorial.h"
#include "constants/pokemon.h"
#include "generated/map_headers.h"
#include "generated/species.h"
#include "generated/trainer_classes.h"

#include "field/field_system.h"
#include "savedata/save_table.h"

#include "battle_log.h"
#include "field_script_context.h"
#include "field_system.h"
#include "heap.h"
#include "inlines.h"
#include "location.h"
#include "map_header_data.h"
#include "message.h"
#include "party.h"
#include "pc_boxes.h"
#include "player_move.h"
#include "pokemon.h"
#include "savedata.h"
#include "script_manager.h"
#include "string_gf.h"
#include "string_template.h"
#include "trainer_data.h"

// Platinum Oxide: the gravestones of the Lost Tower, each of which carries one
// of the Pokemon a run has lost, and the keeper who counts them (Ian,
// 2026-12-24). Nothing is stored for them: the fallen are the ones marked in
// the party and the boxes, and how each fell comes from the battle log, which
// keeps the last 60 trainer battles. docs/oxide/lost-tower-keeper.md has the
// rules.

#define BATTLE_LOG_SPECIES_MASK 0x7FF // the form sits in the bits above

typedef struct LostTowerFloor {
    u8 firstStone; // the number of its first gravestone
    u8 stoneCount;
    u8 firstTomb; // the same for its big tombs, which fill once every stone is taken
    u8 tombCount;
} LostTowerFloor;

// The stones are the background events with GRAVE_SCRIPT in each floor's
// events file, nearest the way in first: one event for each gravestone, then
// two for each big tomb, which is two tiles wide.
static const LostTowerFloor sFloors[] = {
    { 0, 5, 57, 0 },
    { 5, 17, 57, 10 },
    { 22, 16, 67, 9 },
    { 38, 17, 76, 10 },
    { 55, 2, 86, 0 },
};

#define LOST_TOWER_GRAVES 86
#define GRAVE_SCRIPT      SCRIPT_ID(COMMON_SCRIPTS, 60) // Common_NuzlockeGrave
#define NO_GRAVE          0xFF

typedef struct Fallen {
    BoxPokemon *boxMon;
    u32 level;
    u32 personality;
} Fallen;

static BOOL IsFallen(BoxPokemon *boxMon)
{
    // Decrypted once here rather than once for each value below.
    BOOL wasDecrypted = BoxPokemon_EnterDecryptionContext(boxMon);
    BOOL isFallen = BoxPokemon_GetValue(boxMon, MON_DATA_SPECIES, NULL) != SPECIES_NONE
        && !BoxPokemon_GetValue(boxMon, MON_DATA_IS_EGG, NULL)
        && BoxPokemon_GetValue(boxMon, MON_DATA_FALLEN, NULL);

    BoxPokemon_ExitDecryptionContext(boxMon, wasDecrypted);
    return isFallen;
}

// Keeps the list in order of level, then personality, so that moving a Pokemon
// between boxes never moves its grave. With more fallen than graves, the
// highest levels go without.
static void AddFallen(Fallen *fallen, u32 *count, BoxPokemon *boxMon)
{
    if (!IsFallen(boxMon)) {
        return;
    }

    u32 level = BoxPokemon_GetLevel(boxMon);
    u32 personality = BoxPokemon_GetValue(boxMon, MON_DATA_PERSONALITY, NULL);
    int i = *count < LOST_TOWER_GRAVES ? *count : LOST_TOWER_GRAVES;

    (*count)++;

    while (i > 0 && (fallen[i - 1].level > level || (fallen[i - 1].level == level && fallen[i - 1].personality > personality))) {
        if (i < LOST_TOWER_GRAVES) {
            fallen[i] = fallen[i - 1];
        }

        i--;
    }

    if (i < LOST_TOWER_GRAVES) {
        fallen[i].boxMon = boxMon;
        fallen[i].level = level;
        fallen[i].personality = personality;
    }
}

// Lists the fallen of the party and the boxes, and returns how many there are.
static u32 ListFallen(SaveData *saveData, Fallen *fallen)
{
    Party *party = SaveData_GetParty(saveData);
    PCBoxes *pcBoxes = SaveData_GetPCBoxes(saveData);
    u32 count = 0;

    for (int i = 0; i < Party_GetCurrentCount(party); i++) {
        AddFallen(fallen, &count, Pokemon_GetBoxPokemon(Party_GetPokemonBySlotIndex(party, i)));
    }

    for (int box = 0; box < MAX_PC_BOXES; box++) {
        for (int slot = 0; slot < MAX_MONS_PER_BOX; slot++) {
            AddFallen(fallen, &count, PCBoxes_GetBoxMonAt(pcBoxes, box, slot));
        }
    }

    return count;
}

// The number of the grave the player is facing, by its place among the graves
// of this floor's events.
static u32 FindFacedGrave(FieldSystem *fieldSystem)
{
    u32 floorIndex = fieldSystem->location->mapHeaderID - MAP_HEADER_ROUTE_209_LOST_TOWER_1F;
    const BgEvent *events = MapHeaderData_GetBgEvents(fieldSystem);
    int x, z, index = 0;

    if (floorIndex >= NELEMS(sFloors)) {
        return NO_GRAVE;
    }

    const LostTowerFloor *floor = &sFloors[floorIndex];
    PlayerAvatar_GetFacingTileCoords(fieldSystem->playerAvatar, &x, &z);

    for (int i = 0; i < MapHeaderData_GetNumBgEvents(fieldSystem); i++) {
        if (events[i].script != GRAVE_SCRIPT) {
            continue;
        }

        if (events[i].x == x && events[i].z == z) {
            return index < floor->stoneCount
                ? floor->firstStone + index
                : floor->firstTomb + (index - floor->stoneCount) / 2;
        }

        index++;
    }

    return NO_GRAVE;
}

static u32 GetGraveFloor(u32 grave)
{
    for (int i = 0; i < NELEMS(sFloors); i++) {
        if ((grave >= sFloors[i].firstStone && grave < sFloors[i].firstStone + sFloors[i].stoneCount)
            || (grave >= sFloors[i].firstTomb && grave < sFloors[i].firstTomb + sFloors[i].tombCount)) {
            return i + 1;
        }
    }

    return NELEMS(sFloors);
}

// The oldest logged battle this Pokemon fainted in, since a run's rules end it
// there. The log knows a Pokemon by its species and the low byte of its
// personality, which a fallen one keeps.
static const BattleLogRecord *FindLastBattle(SaveData *saveData, BoxPokemon *boxMon, u32 *partySlot)
{
    u32 species = BoxPokemon_GetValue(boxMon, MON_DATA_SPECIES, NULL);
    u8 personality = BoxPokemon_GetValue(boxMon, MON_DATA_PERSONALITY, NULL);
    u32 count = BattleLog_GetCount(saveData);

    for (int i = 0; i < count; i++) {
        const BattleLogRecord *record = BattleLog_GetRecord(saveData, i);

        for (int slot = 0; slot < record->playerCount; slot++) {
            if ((record->playerSpecies[slot] & BATTLE_LOG_SPECIES_MASK) == species
                && record->playerPersonality[slot] == personality
                && BattleLog_GetKnockOut(record->playerKnockedOutBy, slot) != BATTLE_LOG_KO_NONE) {
                *partySlot = slot;
                return record;
            }
        }
    }

    return NULL;
}

static void SetTrainer(StringTemplate *strTemplate, SaveData *saveData, u32 trainerID)
{
    u32 trainerClass = Trainer_LoadParam(trainerID, TRDATA_CLASS);

    StringTemplate_SetTrainerClassName(strTemplate, 5, trainerClass);

    if (trainerClass == TRAINER_CLASS_RIVAL) {
        StringTemplate_SetRivalName(strTemplate, 6, saveData);
    } else {
        StringTemplate_SetTrainerName(strTemplate, 6, trainerID);
    }
}

static void SetFoeSpecies(StringTemplate *strTemplate, u32 species)
{
    MessageLoader *speciesNames = MessageLoader_Init(MSG_LOADER_LOAD_ON_DEMAND, NARC_INDEX_MSGDATA__PL_MSG, TEXT_BANK_SPECIES_NAME, HEAP_ID_FIELD1);
    String *name = MessageLoader_GetNewString(speciesNames, species);

    StringTemplate_SetString(strTemplate, 4, name, 0, 0, GAME_LANGUAGE);
    String_Free(name);
    MessageLoader_Free(speciesNames);
}

static u32 SetFate(StringTemplate *strTemplate, SaveData *saveData, BoxPokemon *boxMon)
{
    u32 partySlot;
    const BattleLogRecord *record = FindLastBattle(saveData, boxMon, &partySlot);

    if (record == NULL) {
        return NUZLOCKE_FATE_UNKNOWN;
    }

    u32 foe = BattleLog_GetKnockOut(record->playerKnockedOutBy, partySlot);

    // Trainer A's Pokemon come first in the record, then B's.
    if (foe < MAX_PARTY_SIZE) {
        SetTrainer(strTemplate, saveData, record->trainerIDs[foe < (record->enemyCounts & 0xF) ? 0 : 1]);
        SetFoeSpecies(strTemplate, record->enemySpecies[foe] & BATTLE_LOG_SPECIES_MASK);
        return NUZLOCKE_FATE_FOE;
    }

    SetTrainer(strTemplate, saveData, record->trainerIDs[0]);
    return NUZLOCKE_FATE_BATTLE;
}

BOOL ScrCmd_CountNuzlockeFallen(ScriptContext *ctx)
{
    u16 *destCount = ScriptContext_GetVarPointer(ctx);
    u16 *destFloor = ScriptContext_GetVarPointer(ctx);
    Fallen *fallen = Heap_Alloc(HEAP_ID_FIELD1, sizeof(Fallen) * LOST_TOWER_GRAVES);
    u32 count = ListFallen(ctx->fieldSystem->saveData, fallen);

    Heap_Free(fallen);

    *destCount = count;
    *destFloor = 0;

    if (count != 0) {
        *destFloor = GetGraveFloor((count < LOST_TOWER_GRAVES ? count : LOST_TOWER_GRAVES) - 1);
    }

    return FALSE;
}

BOOL ScrCmd_BufferNuzlockeGrave(ScriptContext *ctx)
{
    StringTemplate **strTemplate = FieldSystem_GetScriptMemberPtr(ctx->fieldSystem, SCRIPT_MANAGER_STR_TEMPLATE);
    SaveData *saveData = ctx->fieldSystem->saveData;
    u16 *species = ScriptContext_GetVarPointer(ctx);
    u16 *hasNickname = ScriptContext_GetVarPointer(ctx);
    u16 *fate = ScriptContext_GetVarPointer(ctx);
    u32 grave = FindFacedGrave(ctx->fieldSystem);
    Fallen *fallen = Heap_Alloc(HEAP_ID_FIELD1, sizeof(Fallen) * LOST_TOWER_GRAVES);
    u32 count = ListFallen(saveData, fallen);

    *species = SPECIES_NONE;

    if (grave < LOST_TOWER_GRAVES && grave < count) {
        BoxPokemon *boxMon = fallen[grave].boxMon;

        *species = BoxPokemon_GetValue(boxMon, MON_DATA_SPECIES, NULL);
        *hasNickname = BoxPokemon_GetValue(boxMon, MON_DATA_HAS_NICKNAME, NULL);

        StringTemplate_SetNickname(*strTemplate, 0, boxMon);
        StringTemplate_SetSpeciesName(*strTemplate, 1, boxMon);
        StringTemplate_SetNumber(*strTemplate, 2, fallen[grave].level, 3, PADDING_MODE_NONE, CHARSET_MODE_EN);
        StringTemplate_SetMetLocationName(*strTemplate, 3, BoxPokemon_GetValue(boxMon, MON_DATA_MET_LOCATION, NULL));
        *fate = SetFate(*strTemplate, saveData, boxMon);
    }

    Heap_Free(fallen);
    return FALSE;
}
