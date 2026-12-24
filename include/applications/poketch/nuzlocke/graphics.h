#ifndef POKEPLATINUM_POKETCH_NUZLOCKE_GRAPHICS_H
#define POKEPLATINUM_POKETCH_NUZLOCKE_GRAPHICS_H

#include "bg_window.h"
#include "message.h"
#include "nuzlocke.h"
#include "string_gf.h"

#define NUZLOCKE_APP_TASK_SLOTS      8
#define NUZLOCKE_APP_PLACES_PER_PAGE 9
#define NUZLOCKE_APP_MAX_PLACES      NUZLOCKE_PLACE_NUMBERS

// What the first page shows, besides the counts. The app compares it now and
// then with the save and draws again when it changed.
typedef struct NuzlockeAppStatus {
    u16 mapLabelTextID;
    u8 isOn;
    u8 hasCap;
    u8 place;
    u8 isPlaceUsed;
    u8 partyCount;
    NuzlockeCap cap;
    NuzlockeCap nextCap;
} NuzlockeAppStatus;

typedef struct NuzlockeAppData {
    NuzlockeAppStatus status;
    u16 page; // 0 is the status page, and the list of places follows
    u16 pageCount;
    u16 fallenCount;
    u16 secondCatchCount;
    u16 listedCount;
    u8 listedPlaces[NUZLOCKE_APP_MAX_PLACES]; // indexes for Nuzlocke_GetPlaceAt
    u16 catches[NUZLOCKE_PLACE_NUMBERS]; // the species each place's encounter gave, by the place's number
    u8 secondCatches[NUZLOCKE_PLACE_NUMBERS];
    u8 isUsed[NUZLOCKE_PLACE_NUMBERS];
} NuzlockeAppData;

typedef struct NuzlockeAppGraphics {
    const NuzlockeAppData *data;
    BgConfig *bgConfig;
    Window window;
    MessageLoader *messages;
    MessageLoader *locationNames;
    String *string;
    u32 activeTasks[NUZLOCKE_APP_TASK_SLOTS + 2];
} NuzlockeAppGraphics;

enum NuzlockeAppTask {
    NUZLOCKE_APP_TASK_INIT = 0,
    NUZLOCKE_APP_TASK_DRAW_PAGE,
    NUZLOCKE_APP_TASK_FREE,
};

BOOL PoketchNuzlockeGraphics_New(NuzlockeAppGraphics **dest, const NuzlockeAppData *data, BgConfig *bgConfig);
void PoketchNuzlockeGraphics_Free(NuzlockeAppGraphics *graphics);
void PoketchNuzlockeGraphics_StartTask(NuzlockeAppGraphics *graphics, enum NuzlockeAppTask taskID);
BOOL PoketchNuzlockeGraphics_TaskIsNotActive(NuzlockeAppGraphics *graphics, enum NuzlockeAppTask taskID);
BOOL PoketchNuzlockeGraphics_NoActiveTasks(NuzlockeAppGraphics *graphics);

#endif // POKEPLATINUM_POKETCH_NUZLOCKE_GRAPHICS_H
