#ifndef POKEPLATINUM_NUZLOCKE_SPIN_H
#define POKEPLATINUM_NUZLOCKE_SPIN_H

#include "constants/nuzlocke_spin.h"

#include "savedata.h"

// Platinum Oxide: the comeback spin (Ian, 2026-12-23), a reason to play a hurt
// nuzlocke run out. Deaths buy a spin, Badges won while holding it light more
// reels, and the player takes one result. Each reel belongs to a fallen
// Pokemon: it holds the wild Pokemon of the place that one came from, and the
// prize takes that place over. docs/oxide/comeback-spin.md has the rules.

typedef struct NuzlockeReel {
    u32 personality; // settles its nature and gender, so that a reset changes neither
    u16 species;
    u8 level;
    u8 place; // the place the prize takes over
} NuzlockeReel;

/**
 * @brief Counts a Pokemon that fell in battle. Called once for each.
 */
void NuzlockeSpin_CountDeath(SaveData *saveData);

/**
 * @brief Says whether the player holds a spin
 *
 * @param[out] number The reels lit when a spin is ready, or the deaths still to come while counting
 * @return One of the NUZLOCKE_SPIN_ values in constants/nuzlocke_spin.h
 */
u32 NuzlockeSpin_GetState(SaveData *saveData, u32 *number);

/**
 * @brief Turns the lit reels. The same save, held as it is, always gets the same results.
 *
 * @return How many reels came up with a Pokemon, which can be fewer than are lit
 */
u32 NuzlockeSpin_Turn(SaveData *saveData);

/**
 * @brief The result of a reel that NuzlockeSpin_Turn turned
 */
const NuzlockeReel *NuzlockeSpin_GetReel(u32 index);

/**
 * @brief The location name of the place whose wild Pokemon a reel holds
 */
u32 NuzlockeSpin_GetReelLocationName(const NuzlockeReel *reel);

/**
 * @brief Puts a reel's Pokemon in the party and pays with the spin
 *
 * @return FALSE if the party is full, and then the spin is kept
 */
BOOL NuzlockeSpin_GivePrize(SaveData *saveData, u32 index);

#endif // POKEPLATINUM_NUZLOCKE_SPIN_H
