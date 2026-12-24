#include "nuzlocke_spin.h"

#include <nitro.h>
#include <string.h>

#include "constants/heap.h"
#include "constants/items.h"
#include "constants/level_caps.h"
#include "constants/narc.h"
#include "constants/nuzlocke_places.h"
#include "constants/pokemon.h"
#include "constants/savedata/vars_flags.h"
#include "constants/species.h"
#include "generated/battle_terrains.h"
#include "generated/pokemon_types.h"

#include "overlay006/wild_encounters.h"
#include "savedata/save_table.h"

#include "heap.h"
#include "narc.h"
#include "nuzlocke.h"
#include "party.h"
#include "pc_boxes.h"
#include "pokedex.h"
#include "pokemon.h"
#include "rtc.h"
#include "save_catchrecords.h"
#include "save_player.h"
#include "savedata.h"
#include "system_vars.h"
#include "trainer_info.h"
#include "vars_flags.h"

#include "res/field/encounters/pl_enc_data.naix"
#include "res/text/bank/location_names.h"

typedef struct NuzlockeWildTable {
    u16 archiveID;
    u8 place;
    u8 split; // the split its grass is first reached in
    u8 waterSplit;
} NuzlockeWildTable;

#include "data/nuzlocke_spin_tables.h"

// VAR_NUZLOCKE_SPIN holds all the save keeps of the spin.
#define DEATHS_SHIFT 0
#define DEATHS_MASK  0xFF
#define SPENT_SHIFT  8
#define SPENT_MASK   0x3
#define BADGES_SHIFT 10 // the Badges the player had when the held spin was earned
#define BADGES_MASK  0xF

// A run's spins and what each costs in deaths, on top of the ones before it.
// Ian, 2026-12-23: guesses for the alpha to correct.
static const u8 sPrices[] = { 3, 5, 7 };

// The odds of a wild table's slots, as src/overlay006/wild_encounters.c rolls them.
static const u8 sGrassOdds[MAX_GRASS_ENCOUNTERS] = { 20, 20, 10, 10, 10, 10, 5, 5, 4, 4, 1, 1 };
static const u8 sSurfAndOldRodOdds[MAX_WATER_ENCOUNTERS] = { 60, 30, 5, 4, 1 };
static const u8 sGoodAndSuperRodOdds[MAX_WATER_ENCOUNTERS] = { 40, 40, 15, 4, 1 };

typedef struct SpinSurvey {
    u16 baseSpecies[NATIONAL_DEX_COUNT + 1];
    u8 isFamilyOut[NATIONAL_DEX_COUNT + 1]; // by family: owned, lost, or already on a reel
    u8 hasLiving[NUZLOCKE_PLACE_NUMBERS]; // by place: its catch is alive
    u8 hasFallen[NUZLOCKE_PLACE_NUMBERS]; // by place: its catch has fallen
    u32 fallenCount;
} SpinSurvey;

typedef struct SpinRoll {
    u32 seed;
    u32 total; // the odds of every slot read so far that a reel may hold
    NuzlockeReel reel;
} SpinRoll;

static NuzlockeReel sReels[NUZLOCKE_SPIN_REELS];

static u32 GetSaved(SaveData *saveData, u32 shift, u32 mask)
{
    return (*VarsFlags_GetVarAddress(SaveData_GetVarsFlags(saveData), VAR_NUZLOCKE_SPIN) >> shift) & mask;
}

static void SetSaved(SaveData *saveData, u32 shift, u32 mask, u32 value)
{
    u16 *var = VarsFlags_GetVarAddress(SaveData_GetVarsFlags(saveData), VAR_NUZLOCKE_SPIN);
    *var = (*var & ~(mask << shift)) | (value << shift);
}

// How many deaths the next spin still needs, or 0 when the player holds one.
static u32 GetDeathsToGo(SaveData *saveData)
{
    u32 needed = 0;
    u32 deaths = GetSaved(saveData, DEATHS_SHIFT, DEATHS_MASK);

    for (int i = 0; i <= GetSaved(saveData, SPENT_SHIFT, SPENT_MASK); i++) {
        needed += sPrices[i];
    }

    return deaths >= needed ? 0 : needed - deaths;
}

static BOOL HasSpinsLeft(SaveData *saveData)
{
    return GetSaved(saveData, SPENT_SHIFT, SPENT_MASK) < NELEMS(sPrices);
}

static u32 GetBadgeCount(SaveData *saveData)
{
    return TrainerInfo_BadgeCount(SaveData_GetTrainerInfo(saveData));
}

// Deaths go on counting while a spin is held, towards the next one.
void NuzlockeSpin_CountDeath(SaveData *saveData)
{
    u32 deaths = GetSaved(saveData, DEATHS_SHIFT, DEATHS_MASK);

    if (deaths == DEATHS_MASK || !HasSpinsLeft(saveData)) {
        return;
    }

    BOOL wasHeld = GetDeathsToGo(saveData) == 0;
    SetSaved(saveData, DEATHS_SHIFT, DEATHS_MASK, deaths + 1);

    if (!wasHeld && GetDeathsToGo(saveData) == 0) {
        SetSaved(saveData, BADGES_SHIFT, BADGES_MASK, GetBadgeCount(saveData));
    }
}

static u32 GetPlaceToReplace(BoxPokemon *boxMon)
{
    u32 place = Nuzlocke_GetPlaceOfMon(boxMon);

    if (place == NUZLOCKE_PLACE_NONE && BoxPokemon_GetValue(boxMon, MON_DATA_MET_LOCATION, NULL) == LocationNames_Text_RowansBriefcase) {
        return NUZLOCKE_PLACE_STARTER;
    }

    return place;
}

static void SurveyMon(SpinSurvey *survey, BoxPokemon *boxMon)
{
    // Decrypted once here rather than once for each value below.
    BOOL wasDecrypted = BoxPokemon_EnterDecryptionContext(boxMon);
    u32 species = BoxPokemon_GetValue(boxMon, MON_DATA_SPECIES, NULL);

    if (species != SPECIES_NONE && !BoxPokemon_GetValue(boxMon, MON_DATA_IS_EGG, NULL)) {
        BOOL isSecondCatch = BoxPokemon_GetValue(boxMon, MON_DATA_NUZLOCKE_PLACE, NULL) & NUZLOCKE_SECOND_CATCH_BIT;
        u32 place = GetPlaceToReplace(boxMon);

        survey->isFamilyOut[Nuzlocke_GetFamily(survey->baseSpecies, species)] = TRUE;

        if (!isSecondCatch && place < NUZLOCKE_PLACE_NUMBERS) {
            if (BoxPokemon_GetValue(boxMon, MON_DATA_FALLEN, NULL)) {
                survey->hasFallen[place] = TRUE;
                survey->fallenCount++;
            } else {
                survey->hasLiving[place] = TRUE;
            }
        }
    }

    BoxPokemon_ExitDecryptionContext(boxMon, wasDecrypted);
}

static SpinSurvey *NewSurvey(SaveData *saveData)
{
    SpinSurvey *survey = Heap_AllocAtEnd(HEAP_ID_FIELD2, sizeof(SpinSurvey));
    Party *party = SaveData_GetParty(saveData);
    PCBoxes *pcBoxes = SaveData_GetPCBoxes(saveData);

    memset(survey, 0, sizeof(SpinSurvey));
    Pokemon_LoadBaseSpeciesTable(survey->baseSpecies);

    for (int i = 0; i < Party_GetCurrentCount(party); i++) {
        SurveyMon(survey, Pokemon_GetBoxPokemon(Party_GetPokemonBySlotIndex(party, i)));
    }

    for (int box = 0; box < MAX_PC_BOXES; box++) {
        for (int slot = 0; slot < MAX_MONS_PER_BOX; slot++) {
            SurveyMon(survey, PCBoxes_GetBoxMonAt(pcBoxes, box, slot));
        }
    }

    return survey;
}

u32 NuzlockeSpin_GetState(SaveData *saveData, u32 *number)
{
    *number = 0;

    if (!Nuzlocke_IsOn(saveData)) {
        return NUZLOCKE_SPIN_OFF;
    }

    if (!HasSpinsLeft(saveData)) {
        return NUZLOCKE_SPIN_SPENT;
    }

    // A save whose Pokemon fell before the spin existed is owed for them.
    SpinSurvey *survey = NewSurvey(saveData);

    while (GetSaved(saveData, DEATHS_SHIFT, DEATHS_MASK) < survey->fallenCount && survey->fallenCount <= DEATHS_MASK) {
        NuzlockeSpin_CountDeath(saveData);
    }

    Heap_Free(survey);

    if (GetSaved(saveData, DEATHS_SHIFT, DEATHS_MASK) == 0) {
        return NUZLOCKE_SPIN_CLEAN;
    }

    *number = GetDeathsToGo(saveData);

    if (*number != 0) {
        return NUZLOCKE_SPIN_COUNTING;
    }

    *number = 1 + GetBadgeCount(saveData) - GetSaved(saveData, BADGES_SHIFT, BADGES_MASK);

    if (*number > NUZLOCKE_SPIN_REELS) {
        *number = NUZLOCKE_SPIN_REELS;
    }

    return NUZLOCKE_SPIN_READY;
}

// The spin has a random number of its own, made from the trainer's ID, the
// spin and the place, so that a reset cannot turn a reel again.
static u32 GetSeed(SaveData *saveData, u32 place)
{
    u32 seed = TrainerInfo_ID(SaveData_GetTrainerInfo(saveData)) ^ (place * 0x9E3779B1) ^ (GetSaved(saveData, SPENT_SHIFT, SPENT_MASK) * 0x85EBCA77);

    seed = (seed ^ (seed >> 15)) * 0x2C1B3C6D;
    seed = (seed ^ (seed >> 12)) * 0x297A2D39;
    return seed ^ (seed >> 15);
}

static u32 NextRandom(SpinRoll *roll, u32 max)
{
    roll->seed = roll->seed * 1103515245 + 24691;
    return (roll->seed >> 16) % max;
}

static BOOL CanReelHold(const SpinSurvey *survey, u32 species)
{
    u16 family = Nuzlocke_GetFamily(survey->baseSpecies, species);

    // No Ghosts: Ian, 2026-12-23. No wild table has a legendary or a line
    // that a gift or a trade always gives (nuzlocke_tables.py checks it).
    return family != SPECIES_NONE
        && !survey->isFamilyOut[family]
        && SpeciesData_GetSpeciesValue(species, SPECIES_DATA_TYPE_1) != TYPE_GHOST
        && SpeciesData_GetSpeciesValue(species, SPECIES_DATA_TYPE_2) != TYPE_GHOST;
}

// Reads one more slot. Each slot read so far is then the result with the
// chance its odds give it, so the tables are read only once.
static void RollSlot(SpinRoll *roll, const SpinSurvey *survey, u32 species, u32 minLevel, u32 maxLevel, u32 odds)
{
    if (!CanReelHold(survey, species)) {
        return;
    }

    roll->total += odds;

    if (NextRandom(roll, roll->total) < odds) {
        roll->reel.species = species;
        roll->reel.level = minLevel + NextRandom(roll, maxLevel - minLevel + 1);
    }
}

static void RollGrass(SpinRoll *roll, const SpinSurvey *survey, const WildEncounters *wild)
{
    const GrassEncounter *slots = wild->grassEncounters.encounters;
    int timedSlots[MAX_TIMED_ENCOUNTERS] = { slots[2].species, slots[3].species };

    if (wild->grassEncounters.encounterRate == 0) {
        return;
    }

    switch (GetTimeOfDay()) {
    case TIMEOFDAY_DAY:
    case TIMEOFDAY_TWILIGHT:
        timedSlots[0] = wild->dayEncounters[0];
        timedSlots[1] = wild->dayEncounters[1];
        break;
    case TIMEOFDAY_NIGHT:
    case TIMEOFDAY_LATE_NIGHT:
        timedSlots[0] = wild->nightEncounters[0];
        timedSlots[1] = wild->nightEncounters[1];
        break;
    }

    for (int i = 0; i < MAX_GRASS_ENCOUNTERS; i++) {
        int species = i == 2 || i == 3 ? timedSlots[i - 2] : slots[i].species;
        RollSlot(roll, survey, species, slots[i].level, slots[i].level, sGrassOdds[i]);
    }
}

static void RollWater(SpinRoll *roll, const SpinSurvey *survey, const WaterEncounters *water, const u8 *odds)
{
    if (water->encounterRate == 0) {
        return;
    }

    for (int i = 0; i < MAX_WATER_ENCOUNTERS; i++) {
        RollSlot(roll, survey, water->encounters[i].species, water->encounters[i].minLevel, water->encounters[i].maxLevel, odds[i]);
    }
}

// Rolls a place's grass, in every part of it the player has reached. A place
// without any gives what the player could fish up or meet on the water.
static BOOL RollPlace(SaveData *saveData, const SpinSurvey *survey, u32 place, NuzlockeReel *reel)
{
    WildEncounters *wild = Heap_AllocAtEnd(HEAP_ID_FIELD2, sizeof(WildEncounters));
    u32 split = SystemVars_GetLevelCapSplit(SaveData_GetVarsFlags(saveData));
    u32 wildPlace = place == NUZLOCKE_PLACE_STARTER ? PLACE_ROUTE_201 : place;
    BOOL hasGrass = FALSE;
    SpinRoll roll = { 0 };

    roll.seed = GetSeed(saveData, place);
    roll.reel.place = place;

    for (int inWater = FALSE; inWater <= TRUE && !hasGrass; inWater++) {
        for (int i = 0; i < NELEMS(sWildTables); i++) {
            const NuzlockeWildTable *table = &sWildTables[i];

            if (table->place != wildPlace || (inWater ? table->waterSplit : table->split) > split) {
                continue;
            }

            NARC_ReadWholeMemberByIndexPair(wild, NARC_INDEX_FIELDDATA__ENCOUNTDATA__PL_ENC_DATA, table->archiveID);

            if (!inWater) {
                hasGrass |= wild->grassEncounters.encounterRate != 0;
                RollGrass(&roll, survey, wild);
                continue;
            }

            if (split >= SPIN_OLD_ROD_SPLIT) {
                RollWater(&roll, survey, &wild->oldRodEncounters, sSurfAndOldRodOdds);
            }

            if (split >= SPIN_GOOD_ROD_SPLIT) {
                RollWater(&roll, survey, &wild->goodRodEncounters, sGoodAndSuperRodOdds);
            }

            if (split >= SPIN_SUPER_ROD_SPLIT) {
                RollWater(&roll, survey, &wild->superRodEncounters, sGoodAndSuperRodOdds);
            }

            if (split >= SPIN_SURF_SPLIT) {
                RollWater(&roll, survey, &wild->surfEncounters, sSurfAndOldRodOdds);
            }
        }
    }

    Heap_Free(wild);
    *reel = roll.reel;
    reel->personality = NextRandom(&roll, 0x10000) << 16;
    reel->personality |= NextRandom(&roll, 0x10000);

    return roll.total != 0;
}

// The places whose fallen may set a reel, in an order that a reset or a tidied
// box cannot change. fromFallen asks for the places whose catch lies fallen in
// the party or the PC; otherwise, for those that used their catch and have
// nobody to show for it, such as a fallen Pokemon the player has released.
static u32 ListPlaces(SaveData *saveData, const SpinSurvey *survey, BOOL fromFallen, u8 *places)
{
    u32 count = 0;

    for (int place = 1; place < NUZLOCKE_PLACE_NUMBERS; place++) {
        BOOL isOpen = fromFallen ? survey->hasFallen[place]
                                 : !survey->hasFallen[place] && Nuzlocke_IsPlaceUsed(saveData, place);

        if (!isOpen || survey->hasLiving[place]) {
            continue;
        }

        u32 at = count++;

        while (at > 0 && GetSeed(saveData, places[at - 1]) > GetSeed(saveData, place)) {
            places[at] = places[at - 1];
            at--;
        }

        places[at] = place;
    }

    return count;
}

u32 NuzlockeSpin_Turn(SaveData *saveData)
{
    u8 places[NUZLOCKE_PLACE_NUMBERS];
    u32 lit, turned = 0;

    if (NuzlockeSpin_GetState(saveData, &lit) != NUZLOCKE_SPIN_READY) {
        return 0;
    }

    SpinSurvey *survey = NewSurvey(saveData);
    const Pokedex *pokedex = SaveData_GetPokedex(saveData);

    // A family the player released is still one the player had.
    for (int species = 1; species <= NATIONAL_DEX_COUNT; species++) {
        if (Pokedex_HasCaughtSpecies(pokedex, species)) {
            survey->isFamilyOut[Nuzlocke_GetFamily(survey->baseSpecies, species)] = TRUE;
        }
    }

    for (int fromFallen = TRUE; fromFallen >= FALSE; fromFallen--) {
        u32 count = ListPlaces(saveData, survey, fromFallen, places);

        for (int i = 0; i < count && turned < lit; i++) {
            if (RollPlace(saveData, survey, places[i], &sReels[turned])) {
                survey->isFamilyOut[Nuzlocke_GetFamily(survey->baseSpecies, sReels[turned].species)] = TRUE;
                turned++;
            }
        }
    }

    Heap_Free(survey);
    return turned;
}

const NuzlockeReel *NuzlockeSpin_GetReel(u32 index)
{
    GF_ASSERT(index < NUZLOCKE_SPIN_REELS);
    return &sReels[index];
}

static u32 GetLocationName(u32 place)
{
    const NuzlockePlace *info = Nuzlocke_FindPlace(place);

    // Only Mt. Coronet's five places have a name the game does not know.
    return info->hasOwnName ? LocationNames_Text_MtCoronet : info->nameID;
}

u32 NuzlockeSpin_GetReelLocationName(const NuzlockeReel *reel)
{
    return reel->place == NUZLOCKE_PLACE_STARTER ? LocationNames_Text_Route201 : GetLocationName(reel->place);
}

BOOL NuzlockeSpin_GivePrize(SaveData *saveData, u32 index)
{
    const NuzlockeReel *reel = NuzlockeSpin_GetReel(index);
    TrainerInfo *trainerInfo = SaveData_GetTrainerInfo(saveData);
    Pokemon *mon = Pokemon_New(HEAP_ID_FIELD2);

    // It was met where its reel says, as if it had been the catch there. One
    // that replaces the starter says what the starter says.
    u32 metLocation = reel->place == NUZLOCKE_PLACE_STARTER ? LocationNames_Text_RowansBriefcase : GetLocationName(reel->place);

    Pokemon_Init(mon);
    Pokemon_InitWith(mon, reel->species, reel->level, INIT_IVS_RANDOM, TRUE, reel->personality, OTID_NOT_SET, 0);
    Pokemon_SetCatchData(mon, trainerInfo, ITEM_POKE_BALL, metLocation, TERRAIN_MAX, HEAP_ID_FIELD2);
    Pokemon_SetValue(mon, MON_DATA_NUZLOCKE_PLACE, &reel->place);

    BOOL joined = Party_AddPokemon(SaveData_GetParty(saveData), mon);

    if (joined) {
        SaveData_UpdateCatchRecords(saveData, mon);
        SetSaved(saveData, SPENT_SHIFT, SPENT_MASK, GetSaved(saveData, SPENT_SHIFT, SPENT_MASK) + 1);

        // The deaths may have paid for the next spin already: it is held from now.
        SetSaved(saveData, BADGES_SHIFT, BADGES_MASK, GetBadgeCount(saveData));
    }

    Heap_Free(mon);
    return joined;
}
