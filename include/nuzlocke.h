#ifndef POKEPLATINUM_NUZLOCKE_H
#define POKEPLATINUM_NUZLOCKE_H

#include "field_battle_data_transfer.h"
#include "pokemon.h"
#include "savedata.h"

// Platinum Oxide: the nuzlocke rules, shown and never enforced (Ian,
// 2026-12-23). The save remembers which places have used their one catch,
// which place each Pokemon came from and which Pokemon have fainted. The place
// banner, the party, the boxes, the summary and a Poketch app show it once the
// player has said yes to the rules. docs/oxide/nuzlocke-rules.md has the rules.

#define NUZLOCKE_PLACE_NONE    0
#define NUZLOCKE_PLACE_STARTER 95 // carried only by a prize that replaced the starter, which itself carries no place
#define NUZLOCKE_PLACE_NUMBERS 96 // one more than the highest number the save has room for

// A Pokemon's MON_DATA_NUZLOCKE_PLACE: the place's number, and a bit when the
// place had already used its catch.
#define NUZLOCKE_SECOND_CATCH_BIT 0x80
#define NUZLOCKE_PLACE_MASK       0x7F

typedef struct NuzlockePlace {
    u8 number; // what the save keeps, and never changes
    u8 split; // the LEVEL_CAP_SPLIT_ the player first reaches it in
    u8 hasOwnName; // named in the app's own text rather than by a location name
    u16 nameID;
} NuzlockePlace;

typedef struct NuzlockeCap {
    u8 level;
    u8 split;
    u16 honourFightNameID; // the app's text for a mini-boss, or 0 for the split's own fight
} NuzlockeCap;

BOOL Nuzlocke_IsOn(SaveData *saveData);
void Nuzlocke_SetOn(SaveData *saveData, BOOL on);
void Nuzlocke_RegisterApp(SaveData *saveData);

u32 Nuzlocke_GetPlaceOfMap(enum MapHeaderID mapHeaderID);
u32 Nuzlocke_GetPlaceCount(void);
const NuzlockePlace *Nuzlocke_GetPlaceAt(u32 index);
const NuzlockePlace *Nuzlocke_FindPlace(u32 number);
BOOL Nuzlocke_IsPlaceUsed(SaveData *saveData, u32 number);

void Nuzlocke_OnObtained(SaveData *saveData, BoxPokemon *boxMon, enum MapHeaderID mapHeaderID);
void Nuzlocke_OnHatched(SaveData *saveData, Pokemon *mon, enum MapHeaderID mapHeaderID);
void Nuzlocke_OnBattleEnd(SaveData *saveData, const FieldBattleDTO *dto);

BOOL Nuzlocke_IsFallen(BoxPokemon *boxMon);
BOOL Nuzlocke_IsSecondCatch(BoxPokemon *boxMon);
u32 Nuzlocke_GetPlaceOfMon(BoxPokemon *boxMon);

/**
 * @brief The species a family is known by, for the dupes rule
 *
 * @param baseSpecies What Pokemon_LoadBaseSpeciesTable gives
 */
u16 Nuzlocke_GetFamily(const u16 *baseSpecies, u32 species);

BOOL Nuzlocke_GetCaps(SaveData *saveData, NuzlockeCap *now, NuzlockeCap *next);

#endif // POKEPLATINUM_NUZLOCKE_H
