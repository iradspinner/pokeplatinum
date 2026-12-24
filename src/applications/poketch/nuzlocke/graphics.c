#include "applications/poketch/nuzlocke/graphics.h"

#include <nitro.h>

#include "constants/heap.h"
#include "constants/level_caps.h"
#include "generated/species.h"

#include "applications/poketch/poketch_graphics.h"
#include "applications/poketch/poketch_task.h"

#include "bg_window.h"
#include "font.h"
#include "graphics.h"
#include "heap.h"
#include "message.h"
#include "message_util.h"
#include "nuzlocke.h"
#include "string_gf.h"
#include "sys_task_manager.h"
#include "text.h"

#include "res/graphics/poketch/poketch.naix"
#include "res/text/bank/poketch_nuzlocke.h"

#define WINDOW_X_TILES      2
#define WINDOW_Y_TILES      2
#define WINDOW_WIDTH_TILES  24
#define WINDOW_HEIGHT_TILES 20
#define WINDOW_WIDTH        (WINDOW_WIDTH_TILES * TILE_WIDTH_PIXELS)

#define BACKGROUND_COLOR 4
#define PAGE_TEXT_COLOR  TEXT_COLOR(1, 8, BACKGROUND_COLOR)

#define MARGIN      4
#define LINE_HEIGHT 16
#define FOOTER_Y    (9 * LINE_HEIGHT)

// The status page's lines, in pairs with a gap after each.
#define PLACE_NAME_Y   0
#define ENCOUNTER_Y    16
#define CAP_Y          36
#define CAP_FIGHT_Y    52
#define NEXT_Y         72
#define NEXT_FIGHT_Y   88
#define FALLEN_Y       108
#define SECOND_CATCH_Y 124

#define STRING_LENGTH 96

enum Alignment {
    ALIGN_LEFT,
    ALIGN_CENTER,
    ALIGN_RIGHT,
};

// The fight each split's own cap is for.
static const u8 sSplitNameIDs[] = {
    [LEVEL_CAP_SPLIT_ROARK] = PoketchNuzlocke_Text_Split_Roark,
    [LEVEL_CAP_SPLIT_GARDENIA] = PoketchNuzlocke_Text_Split_Gardenia,
    [LEVEL_CAP_SPLIT_FANTINA] = PoketchNuzlocke_Text_Split_Fantina,
    [LEVEL_CAP_SPLIT_MAYLENE] = PoketchNuzlocke_Text_Split_Maylene,
    [LEVEL_CAP_SPLIT_WAKE] = PoketchNuzlocke_Text_Split_Wake,
    [LEVEL_CAP_SPLIT_BYRON] = PoketchNuzlocke_Text_Split_Byron,
    [LEVEL_CAP_SPLIT_CANDICE] = PoketchNuzlocke_Text_Split_Candice,
    [LEVEL_CAP_SPLIT_HQ] = PoketchNuzlocke_Text_Split_HQ,
    [LEVEL_CAP_SPLIT_GALACTIC] = PoketchNuzlocke_Text_Split_Galactic,
    [LEVEL_CAP_SPLIT_VOLKNER] = PoketchNuzlocke_Text_Split_Volkner,
    [LEVEL_CAP_SPLIT_BARRY] = PoketchNuzlocke_Text_Split_Barry,
    [LEVEL_CAP_SPLIT_LEAGUE] = PoketchNuzlocke_Text_Split_League,
};

static void EndTask(PoketchTaskManager *taskMan);
static void Task_Init(SysTask *task, void *taskMan);
static void Task_DrawPage(SysTask *task, void *taskMan);
static void Task_Free(SysTask *task, void *taskMan);

BOOL PoketchNuzlockeGraphics_New(NuzlockeAppGraphics **dest, const NuzlockeAppData *data, BgConfig *bgConfig)
{
    NuzlockeAppGraphics *graphics = Heap_Alloc(HEAP_ID_POKETCH_APP, sizeof(NuzlockeAppGraphics));

    if (graphics != NULL) {
        PoketchTask_InitActiveTaskList(graphics->activeTasks, NUZLOCKE_APP_TASK_SLOTS);

        graphics->data = data;
        graphics->bgConfig = PoketchGraphics_GetBgConfig();
        graphics->messages = MessageLoader_Init(MSG_LOADER_LOAD_ON_DEMAND, NARC_INDEX_MSGDATA__PL_MSG, TEXT_BANK_POKETCH_NUZLOCKE, HEAP_ID_POKETCH_APP);
        graphics->locationNames = MessageLoader_Init(MSG_LOADER_LOAD_ON_DEMAND, NARC_INDEX_MSGDATA__PL_MSG, TEXT_BANK_LOCATION_NAMES, HEAP_ID_POKETCH_APP);
        graphics->string = String_Init(STRING_LENGTH, HEAP_ID_POKETCH_APP);

        *dest = graphics;
        return TRUE;
    }

    return FALSE;
}

void PoketchNuzlockeGraphics_Free(NuzlockeAppGraphics *graphics)
{
    if (graphics != NULL) {
        String_Free(graphics->string);
        MessageLoader_Free(graphics->locationNames);
        MessageLoader_Free(graphics->messages);
        Heap_Free(graphics);
    }
}

static const PoketchTask sNuzlockeAppTasks[] = {
    { NUZLOCKE_APP_TASK_INIT, Task_Init, 0 },
    { NUZLOCKE_APP_TASK_DRAW_PAGE, Task_DrawPage, 0 },
    { NUZLOCKE_APP_TASK_FREE, Task_Free, 0 },
    { 0 }
};

void PoketchNuzlockeGraphics_StartTask(NuzlockeAppGraphics *graphics, enum NuzlockeAppTask taskID)
{
    PoketchTask_Start(sNuzlockeAppTasks, taskID, graphics, graphics->data, graphics->activeTasks, 2, HEAP_ID_POKETCH_APP);
}

BOOL PoketchNuzlockeGraphics_TaskIsNotActive(NuzlockeAppGraphics *graphics, enum NuzlockeAppTask taskID)
{
    return PoketchTask_TaskIsNotActive(graphics->activeTasks, taskID);
}

BOOL PoketchNuzlockeGraphics_NoActiveTasks(NuzlockeAppGraphics *graphics)
{
    return PoketchTask_NoActiveTasks(graphics->activeTasks);
}

static void EndTask(PoketchTaskManager *taskMan)
{
    NuzlockeAppGraphics *graphics = PoketchTask_GetTaskData(taskMan);
    PoketchTask_EndTask(graphics->activeTasks, taskMan);
}

// Prints graphics->string on the page.
static void PrintString(NuzlockeAppGraphics *graphics, enum Alignment alignment, u32 y)
{
    u32 x = MARGIN;
    u32 width = Font_CalcStringWidth(FONT_SYSTEM, graphics->string, 0);

    if (alignment == ALIGN_CENTER) {
        x = (WINDOW_WIDTH - width) / 2;
    } else if (alignment == ALIGN_RIGHT) {
        x = WINDOW_WIDTH - MARGIN - width;
    }

    Text_AddPrinterWithParamsAndColor(&graphics->window, FONT_SYSTEM, graphics->string, x, y, TEXT_SPEED_NO_TRANSFER, PAGE_TEXT_COLOR, NULL);
}

static void PrintMessage(NuzlockeAppGraphics *graphics, u32 messageID, enum Alignment alignment, u32 y)
{
    MessageLoader_GetString(graphics->messages, messageID, graphics->string);
    PrintString(graphics, alignment, y);
}

static void PrintNumber(NuzlockeAppGraphics *graphics, u32 number, u32 y)
{
    String_FormatInt(graphics->string, number, 3, PADDING_MODE_NONE, CHARSET_MODE_EN);
    PrintString(graphics, ALIGN_RIGHT, y);
}

static void AppendMessage(NuzlockeAppGraphics *graphics, u32 messageID)
{
    String *string = MessageLoader_GetNewString(graphics->messages, messageID);
    String_Concat(graphics->string, string);
    String_Free(string);
}

static void AppendNumber(NuzlockeAppGraphics *graphics, u32 number)
{
    String *string = String_Init(4, HEAP_ID_POKETCH_APP);
    String_FormatInt(string, number, 3, PADDING_MODE_NONE, CHARSET_MODE_EN);
    String_Concat(graphics->string, string);
    String_Free(string);
}

static void LoadSpeciesName(NuzlockeAppGraphics *graphics, u32 species)
{
    String *string = MessageUtil_SpeciesName(species, HEAP_ID_POKETCH_APP);
    String_Copy(graphics->string, string);
    String_Free(string);
}

static void LoadPlaceName(NuzlockeAppGraphics *graphics, const NuzlockePlace *place)
{
    MessageLoader_GetString(place->hasOwnName ? graphics->messages : graphics->locationNames, place->nameID, graphics->string);
}

static void PrintCap(NuzlockeAppGraphics *graphics, const NuzlockeCap *cap, u32 labelID, u32 y, u32 fightY)
{
    PrintMessage(graphics, labelID, ALIGN_LEFT, y);
    PrintNumber(graphics, cap->level, y);

    MessageLoader_GetString(graphics->messages, PoketchNuzlocke_Text_CapFor, graphics->string);
    AppendMessage(graphics, cap->honourFightNameID != 0 ? cap->honourFightNameID : sSplitNameIDs[cap->split]);
    PrintString(graphics, ALIGN_RIGHT, fightY);
}

static void DrawStatusPage(NuzlockeAppGraphics *graphics)
{
    const NuzlockeAppData *data = graphics->data;
    const NuzlockeAppStatus *status = &data->status;
    const NuzlockePlace *place = Nuzlocke_FindPlace(status->place);

    if (place != NULL) {
        LoadPlaceName(graphics, place);
        PrintString(graphics, ALIGN_CENTER, PLACE_NAME_Y);

        if (!status->isPlaceUsed) {
            PrintMessage(graphics, PoketchNuzlocke_Text_EncounterOpen, ALIGN_CENTER, ENCOUNTER_Y);
        } else if (data->catches[place->number] == SPECIES_NONE) {
            PrintMessage(graphics, PoketchNuzlocke_Text_EncounterUsed, ALIGN_CENTER, ENCOUNTER_Y);
        } else {
            PrintMessage(graphics, PoketchNuzlocke_Text_EncounterUsed, ALIGN_LEFT, ENCOUNTER_Y);
            LoadSpeciesName(graphics, data->catches[place->number]);
            PrintString(graphics, ALIGN_RIGHT, ENCOUNTER_Y);
        }
    } else {
        MessageLoader_GetString(graphics->locationNames, status->mapLabelTextID, graphics->string);
        PrintString(graphics, ALIGN_CENTER, PLACE_NAME_Y);
        PrintMessage(graphics, PoketchNuzlocke_Text_NoEncounter, ALIGN_CENTER, ENCOUNTER_Y);
    }

    if (!status->hasCap) {
        PrintMessage(graphics, PoketchNuzlocke_Text_NoCap, ALIGN_LEFT, CAP_Y);
    } else {
        PrintCap(graphics, &status->cap, PoketchNuzlocke_Text_LevelCap, CAP_Y, CAP_FIGHT_Y);

        if (status->nextCap.level != 0) {
            PrintCap(graphics, &status->nextCap, PoketchNuzlocke_Text_NextCap, NEXT_Y, NEXT_FIGHT_Y);
        }
    }

    PrintMessage(graphics, PoketchNuzlocke_Text_FallenCount, ALIGN_LEFT, FALLEN_Y);
    PrintNumber(graphics, data->fallenCount, FALLEN_Y);
    PrintMessage(graphics, PoketchNuzlocke_Text_SecondCatchCount, ALIGN_LEFT, SECOND_CATCH_Y);
    PrintNumber(graphics, data->secondCatchCount, SECOND_CATCH_Y);
}

// One line for each place: its name, then its catch, or whether it is open or
// used. A number after that counts the place's second catches.
static void DrawPlacesPage(NuzlockeAppGraphics *graphics)
{
    const NuzlockeAppData *data = graphics->data;
    u32 first = (data->page - 1) * NUZLOCKE_APP_PLACES_PER_PAGE;

    for (u32 line = 0; line < NUZLOCKE_APP_PLACES_PER_PAGE && first + line < data->listedCount; line++) {
        const NuzlockePlace *place = Nuzlocke_GetPlaceAt(data->listedPlaces[first + line]);
        u32 y = line * LINE_HEIGHT;

        LoadPlaceName(graphics, place);
        PrintString(graphics, ALIGN_LEFT, y);

        if (data->catches[place->number] != SPECIES_NONE) {
            LoadSpeciesName(graphics, data->catches[place->number]);
        } else {
            MessageLoader_GetString(graphics->messages, data->isUsed[place->number] ? PoketchNuzlocke_Text_Used : PoketchNuzlocke_Text_Open, graphics->string);
        }

        if (data->secondCatches[place->number] != 0) {
            AppendMessage(graphics, PoketchNuzlocke_Text_Plus);
            AppendNumber(graphics, data->secondCatches[place->number]);
        }

        PrintString(graphics, ALIGN_RIGHT, y);
    }
}

static void DrawFooter(NuzlockeAppGraphics *graphics)
{
    PrintMessage(graphics, PoketchNuzlocke_Text_Previous, ALIGN_LEFT, FOOTER_Y);
    PrintMessage(graphics, PoketchNuzlocke_Text_Next, ALIGN_RIGHT, FOOTER_Y);

    String_FormatInt(graphics->string, graphics->data->page + 1, 3, PADDING_MODE_NONE, CHARSET_MODE_EN);
    AppendMessage(graphics, PoketchNuzlocke_Text_Slash);
    AppendNumber(graphics, graphics->data->pageCount);
    PrintString(graphics, ALIGN_CENTER, FOOTER_Y);
}

static void DrawPage(NuzlockeAppGraphics *graphics)
{
    Window_FillTilemap(&graphics->window, BACKGROUND_COLOR);

    if (!graphics->data->status.isOn) {
        PrintMessage(graphics, PoketchNuzlocke_Text_RulesOff, ALIGN_LEFT, 3 * LINE_HEIGHT);
    } else {
        if (graphics->data->page == 0) {
            DrawStatusPage(graphics);
        } else {
            DrawPlacesPage(graphics);
        }

        DrawFooter(graphics);
    }

    Window_LoadTiles(&graphics->window);
}

static void Task_Init(SysTask *task, void *taskMan)
{
    static const BgTemplate bgTemplate = {
        .x = 0,
        .y = 0,
        .bufferSize = 0x800,
        .baseTile = 0,
        .screenSize = BG_SCREEN_SIZE_256x256,
        .colorMode = GX_BG_COLORMODE_16,
        .screenBase = GX_BG_SCRBASE_0x7000,
        .charBase = GX_BG_CHARBASE_0x00000,
        .bgExtPltt = GX_BG_EXTPLTT_01,
        .priority = 2,
        .areaOver = 0,
        .mosaic = FALSE,
    };
    NuzlockeAppGraphics *graphics = PoketchTask_GetTaskData(taskMan);

    Bg_InitFromTemplate(graphics->bgConfig, BG_LAYER_SUB_2, &bgTemplate, BG_TYPE_STATIC);

    // The link searcher's background is a plain screen, all the app needs.
    u32 tileCount = Graphics_LoadTilesToBgLayer(NARC_INDEX_GRAPHIC__POKETCH, link_searcher_bg_tiles_NCGR_lz, graphics->bgConfig, BG_LAYER_SUB_2, 0, 0, TRUE, HEAP_ID_POKETCH_APP);
    tileCount /= TILE_SIZE_4BPP;

    Graphics_LoadTilemapToBgLayer(NARC_INDEX_GRAPHIC__POKETCH, link_searcher_NSCR_lz, graphics->bgConfig, BG_LAYER_SUB_2, 0, 0, TRUE, HEAP_ID_POKETCH_APP);
    PoketchGraphics_LoadActivePalette(0, 0);

    Window_Add(graphics->bgConfig, &graphics->window, BG_LAYER_SUB_2, WINDOW_X_TILES, WINDOW_Y_TILES, WINDOW_WIDTH_TILES, WINDOW_HEIGHT_TILES, 0, tileCount);
    Window_PutToTilemap(&graphics->window);

    DrawPage(graphics);
    Bg_CopyTilemapBufferToVRAM(graphics->bgConfig, BG_LAYER_SUB_2);

    GXSDispCnt dispCnt = GXS_GetDispCnt();
    GXS_SetVisiblePlane(dispCnt.visiblePlane | GX_PLANEMASK_BG2);

    EndTask(taskMan);
}

static void Task_DrawPage(SysTask *task, void *taskMan)
{
    DrawPage(PoketchTask_GetTaskData(taskMan));
    EndTask(taskMan);
}

static void Task_Free(SysTask *task, void *taskMan)
{
    NuzlockeAppGraphics *graphics = PoketchTask_GetTaskData(taskMan);

    Window_Remove(&graphics->window);
    Bg_FreeTilemapBuffer(graphics->bgConfig, BG_LAYER_SUB_2);

    EndTask(taskMan);
}
