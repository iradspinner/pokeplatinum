// What src/nuzlocke.c and src/nuzlocke_spin.c need of the game, small enough to run on the computer:
// a save of plain arrays and Pokemon of plain fields. tools/oxide/
// test_nuzlocke.py makes every game header the file includes point here.
#ifndef NUZLOCKE_TEST_STUB_H
#define NUZLOCKE_TEST_STUB_H

#include <assert.h>
#include <stdint.h>
#include <stdlib.h>

typedef int8_t s8;
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int BOOL;
#define TRUE  1
#define FALSE 0

#define NELEMS(array)             (sizeof(array) / sizeof((array)[0]))
#define GF_ASSERT(expr)           assert(expr)
#define SDK_COMPILER_ASSERT(expr) _Static_assert(expr, #expr)

#include "constants/species.h"
#include "generated/map_headers.h"
#include "generated/pokemon_data_params.h"
#include "generated/poketch_apps.h"
#include "generated/species_data_params.h"
#include "generated/time_of_day.h"

enum { HEAP_ID_FIELD2 };

#define MAX_PC_BOXES      30
#define MAX_MONS_PER_BOX  30
#define TEST_PARTY_SIZE   6
#define TEST_VAR_COUNT    0x200
#define TEST_FLAG_COUNT   0x1000
#define TEST_FIRST_VAR_ID 0x4000

typedef struct BoxPokemon {
    u16 species;
    u8 isEgg, place, fallen, metLocation, level;
} BoxPokemon;

typedef struct Pokemon {
    BoxPokemon box;
    u16 hp;
} Pokemon;

typedef struct Party {
    int count;
    Pokemon mons[TEST_PARTY_SIZE];
} Party;

typedef struct PCBoxes {
    BoxPokemon mons[MAX_PC_BOXES][MAX_MONS_PER_BOX];
} PCBoxes;

typedef struct VarsFlags {
    u16 vars[TEST_VAR_COUNT];
    u8 flags[TEST_FLAG_COUNT];
    u16 starter;
} VarsFlags;

typedef struct Poketch {
    BOOL enabled, hasNuzlockeApp;
} Poketch;

typedef struct Pokedex {
    BOOL caught[NATIONAL_DEX_COUNT + 1];
} Pokedex;

typedef struct TrainerInfo {
    u32 id, badgeCount;
} TrainerInfo;

typedef struct SaveData {
    Party party;
    PCBoxes boxes;
    VarsFlags varsFlags;
    Poketch poketch;
    Pokedex pokedex;
    TrainerInfo trainerInfo;
} SaveData;

typedef struct FieldSystem FieldSystem;
typedef struct FieldTask FieldTask;

typedef struct FieldBattleDTO {
    u32 battleType, battleStatusMask;
    int resultMask;
    enum MapHeaderID mapHeaderID;
    Party *parties[4];
} FieldBattleDTO;

SaveData *SaveData_Ptr(void);
#define SaveData_GetParty(s)      (&(s)->party)
#define SaveData_GetPCBoxes(s)    (&(s)->boxes)
#define SaveData_GetVarsFlags(s)  (&(s)->varsFlags)
#define SaveData_GetPoketch(s)    (&(s)->poketch)
#define SaveData_GetPokedex(s)    (&(s)->pokedex)
#define SaveData_GetTrainerInfo(s) (&(s)->trainerInfo)
#define SaveData_SetFullSaveRequired()

#define VarsFlags_GetVarAddress(v, id) (&(v)->vars[(id) - TEST_FIRST_VAR_ID])
#define VarsFlags_CheckFlag(v, id)     ((v)->flags[id])
#define VarsFlags_SetFlag(v, id)       ((v)->flags[id] = 1)
#define VarsFlags_ClearFlag(v, id)     ((v)->flags[id] = 0)

#define Party_GetCurrentCount(p)             ((p)->count)
#define Party_GetPokemonBySlotIndex(p, slot) (&(p)->mons[slot])
#define PCBoxes_GetBoxMonAt(p, box, slot)    (&(p)->mons[box][slot])
#define Pokemon_GetBoxPokemon(mon)           (&(mon)->box)
#define Poketch_IsEnabled(p)                 ((p)->enabled)
#define Poketch_RegisterApp(p, id)           ((p)->hasNuzlockeApp = TRUE)
#define Heap_AllocAtEnd(heapID, size)        malloc(size)
#define Heap_Free                            free

#define Pokedex_HasCaughtSpecies(p, species) ((p)->caught[species])
#define TrainerInfo_BadgeCount(t)            ((t)->badgeCount)
#define TrainerInfo_ID(t)                    ((t)->id)

u32 BoxPokemon_GetValue(BoxPokemon *boxMon, int param, void *dest);
void BoxPokemon_SetValue(BoxPokemon *boxMon, int param, const void *value);
u32 Pokemon_GetValue(Pokemon *mon, int param, void *dest);
#define Pokemon_SetValue(mon, param, value) BoxPokemon_SetValue(&(mon)->box, param, value)
void Pokemon_LoadBaseSpeciesTable(u16 *dest);

#define BoxPokemon_EnterDecryptionContext(boxMon)     FALSE
#define BoxPokemon_ExitDecryptionContext(boxMon, was) (void)(was)
u32 SpeciesData_GetSpeciesValue(int species, int param);

#define INIT_IVS_RANDOM 32
#define OTID_NOT_SET    0
Pokemon *Pokemon_New(int heapID);
#define Pokemon_Init(mon)
void Pokemon_InitWith(Pokemon *mon, u32 species, u32 level, u32 ivs, BOOL hasPersonality, u32 personality, u32 otIDSource, u32 otID);
void Pokemon_SetCatchData(Pokemon *mon, TrainerInfo *trainerInfo, int ball, int metLocation, int metTerrain, int heapID);
BOOL Party_AddPokemon(Party *party, Pokemon *mon);
#define SaveData_UpdateCatchRecords(saveData, mon) ((saveData)->pokedex.caught[(mon)->box.species] = TRUE)

int GetTimeOfDay(void);
void NARC_ReadWholeMemberByIndexPair(void *dest, int narcID, int member);

u32 MapHeader_GetMapLabelTextID(enum MapHeaderID mapHeaderID);
u16 SystemVars_GetLevelCapSplit(VarsFlags *varsFlags);
u8 SystemVars_GetLevelCapOfSplit(u16 split);
#define SystemVars_GetPlayerStarter(v) ((v)->starter)

#endif // NUZLOCKE_TEST_STUB_H
