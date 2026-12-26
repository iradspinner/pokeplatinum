#include "nuzlocke.h"

#include <nitro.h>

#include "constants/battle.h"
#include "constants/heap.h"
#include "constants/level_caps.h"
#include "constants/nuzlocke_places.h"
#include "constants/pokemon.h"
#include "constants/savedata/vars_flags.h"
#include "generated/map_headers.h"
#include "generated/poketch_apps.h"
#include "generated/species.h"

#include "savedata/save_table.h"

#include "field_battle_data_transfer.h"
#include "field_overworld_state.h"
#include "heap.h"
#include "location.h"
#include "map_header.h"
#include "nuzlocke_spin.h"
#include "party.h"
#include "pc_boxes.h"
#include "pokemon.h"
#include "poketch.h"
#include "savedata.h"
#include "system_vars.h"
#include "vars_flags.h"

#include "res/text/bank/location_names.h"
#include "res/text/bank/poketch_nuzlocke.h"

typedef struct NuzlockeMapPlace {
    u16 mapHeaderID;
    u8 place;
} NuzlockeMapPlace;

typedef struct NuzlockeHonourCap {
    u8 split;
    u8 level;
    u16 marker; // the variable or the flag that says the mini-boss is beaten
    u8 atLeast; // the variable's lowest beaten value, or 0 when marker is a flag
    u16 nameID;
} NuzlockeHonourCap;

#include "data/nuzlocke_tables.h"

#define BITS_PER_VAR 16

// One bit per place, by its number. The variables were unused in vanilla and
// in the base ROM.
static const u16 sPlaceVars[] = {
    VAR_NUZLOCKE_PLACES_0,
    VAR_NUZLOCKE_PLACES_1,
    VAR_NUZLOCKE_PLACES_2,
    VAR_NUZLOCKE_PLACES_3,
    VAR_NUZLOCKE_PLACES_4,
    VAR_NUZLOCKE_PLACES_5,
};

BOOL Nuzlocke_IsOn(SaveData *saveData)
{
    return VarsFlags_CheckFlag(SaveData_GetVarsFlags(saveData), FLAG_NUZLOCKE_RULES);
}

// Counting starts with the first Poke Balls, on Route 202: a Pokemon met
// before the player could catch it uses nothing up. It goes on whether or not
// the rules are shown, so that turning them on later shows a true record.
static BOOL IsCounting(SaveData *saveData)
{
    return *VarsFlags_GetVarAddress(SaveData_GetVarsFlags(saveData), VAR_ROUTE_202_STATE) >= 1;
}

BOOL Nuzlocke_IsPlaceUsed(SaveData *saveData, u32 number)
{
    u16 *var = VarsFlags_GetVarAddress(SaveData_GetVarsFlags(saveData), sPlaceVars[number / BITS_PER_VAR]);
    return (*var >> (number % BITS_PER_VAR)) & 1;
}

static void UsePlace(SaveData *saveData, u32 number)
{
    u16 *var = VarsFlags_GetVarAddress(SaveData_GetVarsFlags(saveData), sPlaceVars[number / BITS_PER_VAR]);
    *var |= 1 << (number % BITS_PER_VAR);
}

SDK_COMPILER_ASSERT(NELEMS(sPlaceVars) * BITS_PER_VAR == NUZLOCKE_PLACE_NUMBERS);

static u32 GetPlaceOfLocationName(u32 labelTextID)
{
    for (int i = 0; i < NELEMS(sPlaces); i++) {
        if (!sPlaces[i].hasOwnName && sPlaces[i].nameID == labelTextID) {
            return sPlaces[i].number;
        }
    }

    return NUZLOCKE_PLACE_NONE;
}

u32 Nuzlocke_GetPlaceOfMap(enum MapHeaderID mapHeaderID)
{
    for (int i = 0; i < NELEMS(sMapPlaces); i++) {
        if (sMapPlaces[i].mapHeaderID == mapHeaderID) {
            return sMapPlaces[i].place;
        }
    }

    return GetPlaceOfLocationName(MapHeader_GetMapLabelTextID(mapHeaderID));
}

u32 Nuzlocke_GetPlaceCount(void)
{
    return NELEMS(sPlaces);
}

const NuzlockePlace *Nuzlocke_GetPlaceAt(u32 index)
{
    return &sPlaces[index];
}

const NuzlockePlace *Nuzlocke_FindPlace(u32 number)
{
    for (int i = 0; i < NELEMS(sPlaces); i++) {
        if (sPlaces[i].number == number) {
            return &sPlaces[i];
        }
    }

    return NULL;
}

// A Pokemon that comes from a place: it uses the place's catch, and is a
// second catch if the place had used it already. A catch counts even when it
// is a duplicate, since the player took it.
static void TakeFromPlace(SaveData *saveData, BoxPokemon *boxMon, u32 number)
{
    if (number == NUZLOCKE_PLACE_NONE || !IsCounting(saveData)) {
        return;
    }

    u8 value = number;

    if (Nuzlocke_IsPlaceUsed(saveData, number)) {
        value |= NUZLOCKE_SECOND_CATCH_BIT;
    }

    BoxPokemon_SetValue(boxMon, MON_DATA_NUZLOCKE_PLACE, &value);
    UsePlace(saveData, number);
}

// For a catch, a gift, a fossil or a trade. An egg waits until it hatches. The Shaymin
// that joins at Route 224's tablet counts as Flower Paradise's, where it comes from, so
// that a wild catch on the route does not make a prize a second catch.
void Nuzlocke_OnObtained(SaveData *saveData, BoxPokemon *boxMon, enum MapHeaderID mapHeaderID)
{
    u32 place = Nuzlocke_GetPlaceOfMap(mapHeaderID);

    if (BoxPokemon_GetValue(boxMon, MON_DATA_SPECIES, NULL) == SPECIES_SHAYMIN) {
        place = PLACE_FLOWER_PARADISE;
    }

    TakeFromPlace(saveData, boxMon, place);
}

// An egg uses the place where it hatches, except the Manaphy egg, which
// counts as the Pokemon Mansion's wherever it hatches (Ian, 2026-10-31).
void Nuzlocke_OnHatched(SaveData *saveData, Pokemon *mon, enum MapHeaderID mapHeaderID)
{
    u32 place = Nuzlocke_GetPlaceOfMap(mapHeaderID);

    if (Pokemon_GetValue(mon, MON_DATA_SPECIES, NULL) == SPECIES_MANAPHY) {
        place = PLACE_POKEMON_MANSION;
    }

    TakeFromPlace(saveData, Pokemon_GetBoxPokemon(mon), place);
}

// The species a family is known by. baseSpecies is the game's own table of
// base species, which keeps a few families apart that the dupes rule joins.
u16 Nuzlocke_GetFamily(const u16 *baseSpecies, u32 species)
{
    if (species == SPECIES_NONE || species > NATIONAL_DEX_COUNT) {
        return SPECIES_NONE;
    }

    u16 family = baseSpecies[species];

    for (int i = 0; i < NELEMS(sFamilyRoots); i++) {
        if (sFamilyRoots[i][0] == family) {
            return sFamilyRoots[i][1];
        }
    }

    return family;
}

static BOOL IsMonOfFamily(const u16 *baseSpecies, BoxPokemon *boxMon, u16 family)
{
    return Nuzlocke_GetFamily(baseSpecies, BoxPokemon_GetValue(boxMon, MON_DATA_SPECIES, NULL)) == family
        && !BoxPokemon_GetValue(boxMon, MON_DATA_IS_EGG, NULL);
}

static BOOL IsFamilyOwned(SaveData *saveData, const u16 *baseSpecies, u16 family)
{
    Party *party = SaveData_GetParty(saveData);
    PCBoxes *pcBoxes = SaveData_GetPCBoxes(saveData);

    for (int i = 0; i < Party_GetCurrentCount(party); i++) {
        if (IsMonOfFamily(baseSpecies, Pokemon_GetBoxPokemon(Party_GetPokemonBySlotIndex(party, i)), family)) {
            return TRUE;
        }
    }

    for (int box = 0; box < MAX_PC_BOXES; box++) {
        for (int slot = 0; slot < MAX_MONS_PER_BOX; slot++) {
            if (IsMonOfFamily(baseSpecies, PCBoxes_GetBoxMonAt(pcBoxes, box, slot), family)) {
                return TRUE;
            }
        }
    }

    return FALSE;
}

// A wild battle that ended without a catch used the place if any Pokemon in
// it was new to the player. A dead Pokemon's family still counts as owned.
static BOOL MetNewFamily(SaveData *saveData, const FieldBattleDTO *dto)
{
    static const u8 enemies[] = { BATTLER_ENEMY_1, BATTLER_ENEMY_2 };
    u16 *baseSpecies = Heap_AllocAtEnd(HEAP_ID_FIELD2, sizeof(u16) * (NATIONAL_DEX_COUNT + 1));
    BOOL metNew = FALSE;

    Pokemon_LoadBaseSpeciesTable(baseSpecies);

    for (int i = 0; i < NELEMS(enemies); i++) {
        Party *enemyParty = dto->parties[enemies[i]];

        for (int j = 0; j < Party_GetCurrentCount(enemyParty); j++) {
            u32 species = Pokemon_GetValue(Party_GetPokemonBySlotIndex(enemyParty, j), MON_DATA_SPECIES, NULL);
            u16 family = Nuzlocke_GetFamily(baseSpecies, species);

            if (family != SPECIES_NONE && !IsFamilyOwned(saveData, baseSpecies, family)) {
                metNew = TRUE;
            }
        }
    }

    Heap_Free(baseSpecies);
    return metNew;
}

static void MarkFallen(SaveData *saveData)
{
    Party *party = SaveData_GetParty(saveData);
    u8 fallen = TRUE;

    for (int i = 0; i < Party_GetCurrentCount(party); i++) {
        Pokemon *mon = Party_GetPokemonBySlotIndex(party, i);

        if (Pokemon_GetValue(mon, MON_DATA_HP, NULL) != 0
            || Pokemon_GetValue(mon, MON_DATA_IS_EGG, NULL)
            || Pokemon_GetValue(mon, MON_DATA_FALLEN, NULL)) {
            continue;
        }

        Pokemon_SetValue(mon, MON_DATA_FALLEN, &fallen);

        // A second catch was never the run's to lose.
        if (!(Pokemon_GetValue(mon, MON_DATA_NUZLOCKE_PLACE, NULL) & NUZLOCKE_SECOND_CATCH_BIT)) {
            NuzlockeSpin_CountDeath(saveData);
        }
    }
}

// Runs once the battle's party is back in the save and before anything heals
// it: a story partner heals the fallen straight after a wild battle.
void Nuzlocke_OnBattleEnd(SaveData *saveData, const FieldBattleDTO *dto)
{
    if (dto->battleType & (BATTLE_TYPE_LINK | BATTLE_TYPE_FRONTIER | BATTLE_TYPE_PAL_PARK | BATTLE_TYPE_CATCH_TUTORIAL)) {
        return;
    }

    // The first battle with Barry on Route 201 is the one loss that does not
    // end a run, so a faint in it is no death.
    if (!(dto->battleStatusMask & BATTLE_STATUS_FIRST_BATTLE)) {
        MarkFallen(saveData);
    }

    if ((dto->battleType & BATTLE_TYPE_TRAINER) || dto->resultMask == BATTLE_RESULT_CAPTURED_MON) {
        return;
    }

    u32 place = Nuzlocke_GetPlaceOfMap(dto->mapHeaderID);

    if (place != NUZLOCKE_PLACE_NONE && IsCounting(saveData) && !Nuzlocke_IsPlaceUsed(saveData, place) && MetNewFamily(saveData, dto)) {
        UsePlace(saveData, place);
    }
}

BOOL Nuzlocke_IsFallen(BoxPokemon *boxMon)
{
    return Nuzlocke_IsOn(SaveData_Ptr()) && BoxPokemon_GetValue(boxMon, MON_DATA_FALLEN, NULL);
}

BOOL Nuzlocke_IsSecondCatch(BoxPokemon *boxMon)
{
    return Nuzlocke_IsOn(SaveData_Ptr()) && (BoxPokemon_GetValue(boxMon, MON_DATA_NUZLOCKE_PLACE, NULL) & NUZLOCKE_SECOND_CATCH_BIT);
}

u32 Nuzlocke_GetPlaceOfMon(BoxPokemon *boxMon)
{
    return BoxPokemon_GetValue(boxMon, MON_DATA_NUZLOCKE_PLACE, NULL) & NUZLOCKE_PLACE_MASK;
}

// A Pokemon from before this ROM carries no place, so it is read from where it
// was met. Mt. Coronet's five places share one name, so a Pokemon met there is
// left without one, and nobody can say which of two catches came first, so
// neither is called a second catch. The starter came before the first Poke
// Balls, so it used nothing up.
static void PlaceOldMon(SaveData *saveData, const u16 *baseSpecies, BoxPokemon *boxMon)
{
    if (BoxPokemon_GetValue(boxMon, MON_DATA_SPECIES, NULL) == SPECIES_NONE
        || BoxPokemon_GetValue(boxMon, MON_DATA_IS_EGG, NULL)
        || BoxPokemon_GetValue(boxMon, MON_DATA_NUZLOCKE_PLACE, NULL)
        || IsMonOfFamily(baseSpecies, boxMon, Nuzlocke_GetFamily(baseSpecies, SystemVars_GetPlayerStarter(SaveData_GetVarsFlags(saveData))))) {
        return;
    }

    u8 place = GetPlaceOfLocationName(BoxPokemon_GetValue(boxMon, MON_DATA_MET_LOCATION, NULL));

    if (place != NUZLOCKE_PLACE_NONE) {
        BoxPokemon_SetValue(boxMon, MON_DATA_NUZLOCKE_PLACE, &place);
        UsePlace(saveData, place);
    }
}

static void PlaceOldMons(SaveData *saveData)
{
    Party *party = SaveData_GetParty(saveData);
    PCBoxes *pcBoxes = SaveData_GetPCBoxes(saveData);
    u16 *baseSpecies = Heap_AllocAtEnd(HEAP_ID_FIELD2, sizeof(u16) * (NATIONAL_DEX_COUNT + 1));

    Pokemon_LoadBaseSpeciesTable(baseSpecies);

    for (int i = 0; i < Party_GetCurrentCount(party); i++) {
        PlaceOldMon(saveData, baseSpecies, Pokemon_GetBoxPokemon(Party_GetPokemonBySlotIndex(party, i)));
    }

    for (int box = 0; box < MAX_PC_BOXES; box++) {
        for (int slot = 0; slot < MAX_MONS_PER_BOX; slot++) {
            PlaceOldMon(saveData, baseSpecies, PCBoxes_GetBoxMonAt(pcBoxes, box, slot));
        }
    }

    Heap_Free(baseSpecies);
    SaveData_SetFullSaveRequired();
}

// The app comes with the rules, once the player has a Poketch to put it on.
void Nuzlocke_RegisterApp(SaveData *saveData)
{
    Poketch *poketch = SaveData_GetPoketch(saveData);

    if (Nuzlocke_IsOn(saveData) && Poketch_IsEnabled(poketch)) {
        Poketch_RegisterApp(poketch, POKETCH_APPID_NUZLOCKE);
    }
}

void Nuzlocke_SetOn(SaveData *saveData, BOOL on)
{
    VarsFlags *varsFlags = SaveData_GetVarsFlags(saveData);

    if (!on) {
        VarsFlags_ClearFlag(varsFlags, FLAG_NUZLOCKE_RULES);
        return;
    }

    VarsFlags_SetFlag(varsFlags, FLAG_NUZLOCKE_RULES);

    if (IsCounting(saveData)) {
        PlaceOldMons(saveData);
    }

    Nuzlocke_RegisterApp(saveData);
}

static BOOL IsHonourFightBeaten(VarsFlags *varsFlags, const NuzlockeHonourCap *cap)
{
    if (cap->atLeast == 0) {
        return VarsFlags_CheckFlag(varsFlags, cap->marker);
    }

    return *VarsFlags_GetVarAddress(varsFlags, cap->marker) >= cap->atLeast;
}

// The cap in force and the next different one: each mini-boss still to beat in
// play order, then the split's own fight, from the player's split on. Returns
// FALSE after the Champion, when there is none. next->level is 0 for the last
// cap. The OxiDex's companion page works it out the same way (companion.py).
BOOL Nuzlocke_GetCaps(SaveData *saveData, NuzlockeCap *now, NuzlockeCap *next)
{
    VarsFlags *varsFlags = SaveData_GetVarsFlags(saveData);
    BOOL found = FALSE;

    next->level = 0;

    for (int split = SystemVars_GetLevelCapSplit(varsFlags); split < LEVEL_CAP_SPLIT_NONE; split++) {
        for (int i = 0; i <= NELEMS(sHonourCaps); i++) {
            NuzlockeCap cap;
            cap.split = split;

            if (i == NELEMS(sHonourCaps)) {
                cap.level = SystemVars_GetLevelCapOfSplit(split);
                cap.honourFightNameID = 0;
            } else if (sHonourCaps[i].split == split && !IsHonourFightBeaten(varsFlags, &sHonourCaps[i])) {
                cap.level = sHonourCaps[i].level;
                cap.honourFightNameID = sHonourCaps[i].nameID;
            } else {
                continue;
            }

            if (!found) {
                *now = cap;
                found = TRUE;
            } else if (cap.level != now->level) {
                *next = cap;
                return TRUE;
            }
        }
    }

    return found;
}
