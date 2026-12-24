#include <nitro.h>
#include <nitro/sinit.h>
#include <string.h>

#include "constants/heap.h"
#include "constants/pokemon.h"
#include "generated/species.h"

#include "applications/poketch/nuzlocke/graphics.h"
#include "applications/poketch/poketch_button.h"
#include "applications/poketch/poketch_system.h"
#include "field/field_system.h"
#include "savedata/save_table.h"

#include "bg_window.h"
#include "heap.h"
#include "location.h"
#include "map_header.h"
#include "nuzlocke.h"
#include "party.h"
#include "pc_boxes.h"
#include "pokemon.h"
#include "savedata.h"
#include "sys_task.h"
#include "sys_task_manager.h"
#include "system_vars.h"
#include "touch_screen.h"
#include "vars_flags.h"

#include "res/sound/pl_sound_data.naix"

// Platinum Oxide: the nuzlocke app. The first page has the encounter where the
// player stands, the level caps and the counts of the fallen and of second
// catches. The pages after it list the places reached so far, each with its
// catch. Touching the right half turns to the next page, the left half to the
// one before. It took the place of the first unused vanilla app.

#define BOXES_READ_PER_FRAME 2
#define STATUS_CHECK_FRAMES  30

enum {
    BUTTON_PREVIOUS = 0,
    BUTTON_NEXT,
};

enum NuzlockeAppState {
    STATE_LOAD_APP = 0,
    STATE_UPDATE_LOOP,
    STATE_SHUTDOWN,
};

typedef struct PoketchNuzlocke {
    u8 state;
    u8 subState;
    u8 shouldExit;
    u8 boxesRead; // the Pokemon are read again from the start when this is 0
    u8 statusTimer;
    u8 pressedButton;
    u8 wasPressed;
    NuzlockeAppData data;
    NuzlockeAppGraphics *graphics;
    PoketchSystem *poketchSys;
    PoketchButtonManager *buttonManager;
} PoketchNuzlocke;

typedef BOOL (*StateFunc)(PoketchNuzlocke *);

static void NitroStaticInit(void);

static BOOL New(void **appData, PoketchSystem *poketchSys, BgConfig *bgConfig, u32 appID);
static BOOL Init(PoketchNuzlocke *appData, PoketchSystem *poketchSys, BgConfig *bgConfig, u32 appID);
static void Free(PoketchNuzlocke *appData);
static void Exit(void *appData);
static void TouchCallback(u32 buttonID, u32 buttonState, u32 touchState, void *appData);

static void Task_Main(SysTask *task, void *appData);
static void ChangeState(PoketchNuzlocke *appData, enum NuzlockeAppState newState);
static BOOL State_LoadApp(PoketchNuzlocke *appData);
static BOOL State_UpdateApp(PoketchNuzlocke *appData);
static BOOL State_UnloadApp(PoketchNuzlocke *appData);

static void NitroStaticInit(void)
{
    PoketchSystem_SetAppFunctions(New, Exit);
}

static BOOL New(void **appData, PoketchSystem *poketchSys, BgConfig *bgConfig, u32 appID)
{
    PoketchNuzlocke *nuzlocke = Heap_Alloc(HEAP_ID_POKETCH_APP, sizeof(PoketchNuzlocke));

    if (nuzlocke != NULL) {
        if (Init(nuzlocke, poketchSys, bgConfig, appID)) {
            if (SysTask_Start(Task_Main, nuzlocke, 1) != NULL) {
                *appData = nuzlocke;
                return TRUE;
            }
        }

        Heap_Free(nuzlocke);
    }

    return FALSE;
}

static BOOL Init(PoketchNuzlocke *appData, PoketchSystem *poketchSys, BgConfig *bgConfig, u32 appID)
{
    static const TouchScreenRect hitboxes[] = {
        [BUTTON_PREVIOUS] = { .rect = { .top = 16, .bottom = 175, .left = 16, .right = 111 } },
        [BUTTON_NEXT] = { .rect = { .top = 16, .bottom = 175, .left = 112, .right = 207 } },
    };

    memset(appData, 0, sizeof(PoketchNuzlocke));

    if (PoketchNuzlockeGraphics_New(&appData->graphics, &appData->data, bgConfig)) {
        appData->state = STATE_LOAD_APP;
        appData->poketchSys = poketchSys;
        appData->buttonManager = PoketchButtonManager_New(hitboxes, NELEMS(hitboxes), TouchCallback, appData, HEAP_ID_POKETCH_APP);

        return TRUE;
    }

    return FALSE;
}

static void Free(PoketchNuzlocke *appData)
{
    PoketchButtonManager_Free(appData->buttonManager);
    PoketchNuzlockeGraphics_Free(appData->graphics);
    Heap_Free(appData);
}

static void Task_Main(SysTask *task, void *appData)
{
    static const StateFunc stateFuncs[] = {
        State_LoadApp,
        State_UpdateApp,
        State_UnloadApp
    };

    PoketchNuzlocke *nuzlocke = appData;

    if (nuzlocke->state < NELEMS(stateFuncs)) {
        PoketechSystem_UpdateButtonManager(nuzlocke->poketchSys, nuzlocke->buttonManager);

        if (stateFuncs[nuzlocke->state](nuzlocke)) {
            PoketchSystem *poketchSys = nuzlocke->poketchSys;

            Free(nuzlocke);
            SysTask_Done(task);
            PoketchSystem_NotifyAppUnloaded(poketchSys);
        }
    }
}

static void Exit(void *appData)
{
    ((PoketchNuzlocke *)appData)->shouldExit = TRUE;
}

static void TouchCallback(u32 buttonID, u32 buttonState, u32 touchState, void *appData)
{
    PoketchNuzlocke *nuzlocke = appData;

    if (buttonState == BUTTON_MANAGER_STATE_TOUCH) {
        nuzlocke->pressedButton = buttonID;
        nuzlocke->wasPressed = TRUE;
    }
}

static void ChangeState(PoketchNuzlocke *appData, enum NuzlockeAppState newState)
{
    if (!appData->shouldExit) {
        appData->state = newState;
    } else {
        appData->state = STATE_SHUTDOWN;
    }

    appData->subState = 0;
}

static void ReadStatus(PoketchNuzlocke *appData, NuzlockeAppStatus *status)
{
    SaveData *saveData = PoketchSystem_GetSaveData(appData->poketchSys);
    FieldSystem *fieldSystem = PoketchSystem_GetFieldSystem(appData->poketchSys);

    // Cleared first, padding included, since two of these are compared whole.
    memset(status, 0, sizeof(NuzlockeAppStatus));

    status->isOn = Nuzlocke_IsOn(saveData);
    status->mapLabelTextID = MapHeader_GetMapLabelTextID(fieldSystem->location->mapHeaderID);
    status->place = Nuzlocke_GetPlaceOfMap(fieldSystem->location->mapHeaderID);
    status->isPlaceUsed = status->place != NUZLOCKE_PLACE_NONE && Nuzlocke_IsPlaceUsed(saveData, status->place);
    status->partyCount = Party_GetCurrentCount(SaveData_GetParty(saveData));
    status->hasCap = Nuzlocke_GetCaps(saveData, &status->cap, &status->nextCap);
}

static void ReadMon(NuzlockeAppData *data, BoxPokemon *boxMon)
{
    // Decrypted once here rather than once for each value below.
    BOOL wasDecrypted = BoxPokemon_EnterDecryptionContext(boxMon);
    u32 species = BoxPokemon_GetValue(boxMon, MON_DATA_SPECIES, NULL);

    if (species != SPECIES_NONE && !BoxPokemon_GetValue(boxMon, MON_DATA_IS_EGG, NULL)) {
        u32 place = Nuzlocke_GetPlaceOfMon(boxMon);
        BOOL isFallen = Nuzlocke_IsFallen(boxMon);

        if (isFallen) {
            data->fallenCount++;
        }

        if (Nuzlocke_IsSecondCatch(boxMon)) {
            data->secondCatchCount++;

            if (place < NUZLOCKE_PLACE_NUMBERS) {
                data->secondCatches[place]++;
            }
        } else if (place < NUZLOCKE_PLACE_NUMBERS && (!isFallen || data->catches[place] == SPECIES_NONE)) {
            // A comeback spin's prize stands for the fallen one it replaced.
            data->catches[place] = species;
        }
    }

    BoxPokemon_ExitDecryptionContext(boxMon, wasDecrypted);
}

// The places the player has reached, in play order, and any other that was
// used or gave a Pokemon anyway.
static void ListPlaces(PoketchNuzlocke *appData)
{
    NuzlockeAppData *data = &appData->data;
    SaveData *saveData = PoketchSystem_GetSaveData(appData->poketchSys);
    u32 split = SystemVars_GetLevelCapSplit(SaveData_GetVarsFlags(saveData));

    data->listedCount = 0;

    for (int i = 0; i < Nuzlocke_GetPlaceCount(); i++) {
        const NuzlockePlace *place = Nuzlocke_GetPlaceAt(i);
        data->isUsed[place->number] = Nuzlocke_IsPlaceUsed(saveData, place->number);

        if (place->split <= split || data->isUsed[place->number] || data->catches[place->number] != SPECIES_NONE) {
            data->listedPlaces[data->listedCount++] = i;
        }
    }

    data->pageCount = 1 + (data->listedCount + NUZLOCKE_APP_PLACES_PER_PAGE - 1) / NUZLOCKE_APP_PLACES_PER_PAGE;

    if (data->page >= data->pageCount) {
        data->page = 0;
    }
}

// Reads the party and then two boxes a frame. Returns TRUE once all is read.
static BOOL ReadMons(PoketchNuzlocke *appData)
{
    NuzlockeAppData *data = &appData->data;
    SaveData *saveData = PoketchSystem_GetSaveData(appData->poketchSys);

    if (appData->boxesRead == 0) {
        Party *party = SaveData_GetParty(saveData);

        data->fallenCount = 0;
        data->secondCatchCount = 0;
        memset(data->catches, 0, sizeof(data->catches));
        memset(data->secondCatches, 0, sizeof(data->secondCatches));

        for (int i = 0; i < Party_GetCurrentCount(party); i++) {
            ReadMon(data, Pokemon_GetBoxPokemon(Party_GetPokemonBySlotIndex(party, i)));
        }
    }

    PCBoxes *pcBoxes = SaveData_GetPCBoxes(saveData);

    for (int i = 0; i < BOXES_READ_PER_FRAME && appData->boxesRead < MAX_PC_BOXES; i++) {
        for (int slot = 0; slot < MAX_MONS_PER_BOX; slot++) {
            ReadMon(data, PCBoxes_GetBoxMonAt(pcBoxes, appData->boxesRead, slot));
        }

        appData->boxesRead++;
    }

    if (appData->boxesRead < MAX_PC_BOXES) {
        return FALSE;
    }

    ReadStatus(appData, &data->status);
    ListPlaces(appData);
    appData->boxesRead = 0;

    return TRUE;
}

static BOOL State_LoadApp(PoketchNuzlocke *appData)
{
    switch (appData->subState) {
    case 0:
        if (ReadMons(appData)) {
            PoketchNuzlockeGraphics_StartTask(appData->graphics, NUZLOCKE_APP_TASK_INIT);
            appData->subState++;
        }
        break;
    case 1:
        if (PoketchNuzlockeGraphics_TaskIsNotActive(appData->graphics, NUZLOCKE_APP_TASK_INIT)) {
            PoketchSystem_NotifyAppLoaded(appData->poketchSys);
            ChangeState(appData, STATE_UPDATE_LOOP);
        }
        break;
    }

    return FALSE;
}

static BOOL HasStatusChanged(PoketchNuzlocke *appData)
{
    NuzlockeAppStatus status;

    if (++appData->statusTimer < STATUS_CHECK_FRAMES) {
        return FALSE;
    }

    appData->statusTimer = 0;
    ReadStatus(appData, &status);

    return memcmp(&status, &appData->data.status, sizeof(NuzlockeAppStatus)) != 0;
}

static BOOL State_UpdateApp(PoketchNuzlocke *appData)
{
    NuzlockeAppData *data = &appData->data;

    if (appData->shouldExit) {
        ChangeState(appData, STATE_SHUTDOWN);
        return FALSE;
    }

    switch (appData->subState) {
    case 0:
        if (appData->wasPressed) {
            appData->wasPressed = FALSE;

            if (data->status.isOn) {
                if (appData->pressedButton == BUTTON_NEXT) {
                    data->page = (data->page + 1) % data->pageCount;
                } else {
                    data->page = (data->page + data->pageCount - 1) % data->pageCount;
                }

                PoketchSystem_PlaySoundEffect(SEQ_SE_DP_POKETCH_003_sseq);
                PoketchNuzlockeGraphics_StartTask(appData->graphics, NUZLOCKE_APP_TASK_DRAW_PAGE);
                appData->subState = 2;
            }
        } else if (HasStatusChanged(appData)) {
            appData->subState = 1;
        }
        break;
    case 1:
        if (ReadMons(appData)) {
            PoketchNuzlockeGraphics_StartTask(appData->graphics, NUZLOCKE_APP_TASK_DRAW_PAGE);
            appData->subState = 2;
        }
        break;
    case 2:
        if (PoketchNuzlockeGraphics_TaskIsNotActive(appData->graphics, NUZLOCKE_APP_TASK_DRAW_PAGE)) {
            appData->subState = 0;
        }
        break;
    }

    return FALSE;
}

static BOOL State_UnloadApp(PoketchNuzlocke *appData)
{
    switch (appData->subState) {
    case 0:
        PoketchNuzlockeGraphics_StartTask(appData->graphics, NUZLOCKE_APP_TASK_FREE);
        appData->subState++;
        break;
    case 1:
        if (PoketchNuzlockeGraphics_NoActiveTasks(appData->graphics)) {
            return TRUE;
        }
        break;
    }

    return FALSE;
}
