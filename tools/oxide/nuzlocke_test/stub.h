// What src/nuzlocke.c needs of the game, small enough to run on the computer:
// a save of plain arrays and Pokemon of plain fields. tools/oxide/
// test_nuzlocke.py makes every game header the file includes point here.
#ifndef NUZLOCKE_TEST_STUB_H
#define NUZLOCKE_TEST_STUB_H

#include <stdint.h>
#include <stdlib.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int BOOL;
#define TRUE  1
#define FALSE 0

#define NELEMS(array)             (sizeof(array) / sizeof((array)[0]))
#define SDK_COMPILER_ASSERT(expr) _Static_assert(expr, #expr)

#include "constants/species.h"
#include "generated/map_headers.h"
#include "generated/pokemon_data_params.h"
#include "generated/poketch_apps.h"

enum { HEAP_ID_FIELD2 };

#define MAX_PC_BOXES      30
#define MAX_MONS_PER_BOX  30
#define TEST_PARTY_SIZE   6
#define TEST_VAR_COUNT    0x200
#define TEST_FLAG_COUNT   0x1000
#define TEST_FIRST_VAR_ID 0x4000

typedef struct BoxPokemon {
    u16 species;
    u8 isEgg, place, fallen, metLocation;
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

typedef struct SaveData {
    Party party;
    PCBoxes boxes;
    VarsFlags varsFlags;
    Poketch poketch;
} SaveData;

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

u32 BoxPokemon_GetValue(BoxPokemon *boxMon, int param, void *dest);
void BoxPokemon_SetValue(BoxPokemon *boxMon, int param, const void *value);
u32 Pokemon_GetValue(Pokemon *mon, int param, void *dest);
#define Pokemon_SetValue(mon, param, value) BoxPokemon_SetValue(&(mon)->box, param, value)
void Pokemon_LoadBaseSpeciesTable(u16 *dest);

u32 MapHeader_GetMapLabelTextID(enum MapHeaderID mapHeaderID);
u16 SystemVars_GetLevelCapSplit(VarsFlags *varsFlags);
u8 SystemVars_GetLevelCapOfSplit(u16 split);
#define SystemVars_GetPlayerStarter(v) ((v)->starter)

#endif // NUZLOCKE_TEST_STUB_H
