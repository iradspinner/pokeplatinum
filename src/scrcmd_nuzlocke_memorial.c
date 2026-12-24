#include "scrcmd_nuzlocke_memorial.h"

#include <nitro.h>

#include "constants/narc.h"
#include "constants/nuzlocke_memorial.h"
#include "constants/pokemon.h"
#include "generated/species.h"
#include "generated/trainer_classes.h"

#include "field/field_system.h"
#include "savedata/save_table.h"

#include "battle_log.h"
#include "field_script_context.h"
#include "field_system.h"
#include "inlines.h"
#include "message.h"
#include "party.h"
#include "pc_boxes.h"
#include "pokemon.h"
#include "savedata.h"
#include "script_manager.h"
#include "string_gf.h"
#include "string_template.h"
#include "trainer_data.h"

// Platinum Oxide: the keeper on the Lost Tower's first floor, who reads out
// the names of the Pokemon a run has lost (Ian, 2026-12-24). Nothing is
// stored for it: the fallen are the ones marked in the party and the boxes,
// and how each fell comes from the battle log, which keeps the last 60
// trainer battles. docs/oxide/lost-tower-keeper.md has the scene.

#define BATTLE_LOG_SPECIES_MASK 0x7FF // the form sits in the bits above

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

// The fallen are numbered through the party, then the boxes in order. Returns
// the one with this number, or NULL past the last, with *count the fallen seen.
static BoxPokemon *FindFallen(SaveData *saveData, u32 index, u32 *count)
{
    Party *party = SaveData_GetParty(saveData);
    PCBoxes *pcBoxes = SaveData_GetPCBoxes(saveData);

    *count = 0;

    for (int i = 0; i < Party_GetCurrentCount(party); i++) {
        BoxPokemon *boxMon = Pokemon_GetBoxPokemon(Party_GetPokemonBySlotIndex(party, i));

        if (IsFallen(boxMon) && (*count)++ == index) {
            return boxMon;
        }
    }

    for (int box = 0; box < MAX_PC_BOXES; box++) {
        for (int slot = 0; slot < MAX_MONS_PER_BOX; slot++) {
            BoxPokemon *boxMon = PCBoxes_GetBoxMonAt(pcBoxes, box, slot);

            if (IsFallen(boxMon) && (*count)++ == index) {
                return boxMon;
            }
        }
    }

    return NULL;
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
    u16 *dest = ScriptContext_GetVarPointer(ctx);
    u32 count;

    FindFallen(ctx->fieldSystem->saveData, MAX_PC_BOXES * MAX_MONS_PER_BOX + MAX_PARTY_SIZE, &count);
    *dest = count;

    return FALSE;
}

BOOL ScrCmd_BufferNuzlockeFallen(ScriptContext *ctx)
{
    StringTemplate **strTemplate = FieldSystem_GetScriptMemberPtr(ctx->fieldSystem, SCRIPT_MANAGER_STR_TEMPLATE);
    SaveData *saveData = ctx->fieldSystem->saveData;
    u32 index = ScriptContext_GetVar(ctx);
    u16 *species = ScriptContext_GetVarPointer(ctx);
    u16 *hasNickname = ScriptContext_GetVarPointer(ctx);
    u16 *fate = ScriptContext_GetVarPointer(ctx);
    u32 count;
    BoxPokemon *boxMon = FindFallen(saveData, index, &count);

    GF_ASSERT(boxMon != NULL);

    if (boxMon == NULL) {
        return FALSE;
    }

    *species = BoxPokemon_GetValue(boxMon, MON_DATA_SPECIES, NULL);
    *hasNickname = BoxPokemon_GetValue(boxMon, MON_DATA_HAS_NICKNAME, NULL);

    StringTemplate_SetNickname(*strTemplate, 0, boxMon);
    StringTemplate_SetSpeciesName(*strTemplate, 1, boxMon);
    StringTemplate_SetNumber(*strTemplate, 2, BoxPokemon_GetLevel(boxMon), 3, PADDING_MODE_NONE, CHARSET_MODE_EN);
    StringTemplate_SetMetLocationName(*strTemplate, 3, BoxPokemon_GetValue(boxMon, MON_DATA_MET_LOCATION, NULL));
    *fate = SetFate(*strTemplate, saveData, boxMon);

    return FALSE;
}
