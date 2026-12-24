#include "main.h"

#include <dwc.h>

#include "constants/graphics.h"
#include "constants/heap.h"
#include "constants/versions.h"

#include "assert.h"
#include "brightness_controller.h"
#include "chatot_cry.h"
#include "comm_manager.h"
#include "communication_system.h"
#include "field_smooth.h"
#include "font.h"
#include "game_options.h"
#include "game_overlay.h"
#include "game_start.h"
#include "main.h"
#include "math_util.h"
#include "overlay_manager.h"
#include "play_time_manager.h"
#include "rtc.h"
#include "save_player.h"
#include "savedata.h"
#include "screen_fade.h"
#include "sound_system.h"
#include "sys_task_manager.h"
#include "system.h"
#include "timer.h"
#include "touch_pad.h"
#include "unk_0202419C.h"
#include "unk_02038FFC.h"
#include "unk_02039814.h"
#include "unk_02039A64.h"
#include "unk_0209A74C.h"

#ifdef OXIDE_SELFTEST
#include "battle/battle_context.h"
#include "battle/battle_controller_player.h"
#include "battle/battle_system.h"

#include "constants/charcode.h"

#include "bag.h"
#include "charcode.h"
#include "field_battle_data_transfer.h"
#include "heap.h"
#include "journal.h"
#include "party.h"
#include "pokemon.h"
#include "self_test.h"
#include "trainer_data.h"
#endif

#define RESET_COMBO (PAD_BUTTON_START | PAD_BUTTON_SELECT | PAD_BUTTON_L | PAD_BUTTON_R)

FS_EXTERN_OVERLAY(game_start);
FS_EXTERN_OVERLAY(game_opening);
FS_EXTERN_OVERLAY(battle);

typedef struct Application {
    FSOverlayID currOverlayID;
    ApplicationManager *currApplication;
    FSOverlayID nextOverlayID;
    const ApplicationManagerTemplate *nextApplication;
    ApplicationArgs args;
} Application;

static void InitApplication(void);
static void RunApplication(void);
static void WaitFrame(void);
static void TrySystemReset(enum OSResetParameter resetParam);
static void SoftReset(enum OSResetParameter resetParam);
static void HeapCanaryFailed(int resetParam, int param1);
static void CheckHeapCanary(void);
static BOOL ShouldWaitForVBlank(void);
static BOOL ShouldSmoothOverworld(void);
static void DrawSecondFieldPicture(void);

static Application sApplication;
// This variable doesn't really makes sense. If it's set to off, the game will
// repeatedly try to restore the backlight to its saved state.
static PMBackLightSwitch sSavedBacklightState;
BOOL gIgnoreCartridgeForWake;
extern const ApplicationManagerTemplate gOpeningCutsceneAppTemplate;

/**
 * @brief Whether the main loop should block on OS_WaitIrq for the next
 * VBlank, or skip the wait to uncap the frame rate.
 *
 * Platinum Oxide: hg-engine's BATTLES_UNCAPPED_FRAME_RATE, ported from a
 * frame-timing patch found in the base ROM's own synthetic-overlay
 * expansion (docs/oxide/phase3-base-rom-inventory.md section 2A), which
 * repurposes the BUTTON MODE option as an uncap selector
 * instead of its normal input-remapping meaning. Ian's choice (2026-09-15):
 * keep that repurposing rather than add new option values (the field is a
 * 2-bit save value, no room for new ones anyway) or a separate menu entry.
 * The base ROM relabels the menu to UNLOCK FPS / OFF / BATTLE / ALWAYS and
 * turns the remapping off wholesale in ApplyButtonModeToInput; both are
 * carried over here.
 *
 * Note this reads the saved option, so the values to compare against are
 * OPTIONS_BUTTON_MODE_*, not the enum ButtonMode values the option is
 * translated into.
 *
 * The third value, "ALWAYS", used to skip the wait in the overworld too, which
 * doubled its speed, crashed entering Sandgem Town and hung at its lab scene.
 * Since 2026-12-24 it smooths the overworld instead, at the normal speed
 * (ShouldSmoothOverworld below), and does the same as BATTLE in a battle.
 */
static BOOL ShouldWaitForVBlank(void)
{
    switch (Options_ButtonMode(SaveData_GetOptions(sApplication.args.saveData))) {
    case OPTIONS_BUTTON_MODE_START_IS_X: // "BATTLE": uncapped only during battle
    case OPTIONS_BUTTON_MODE_L_IS_A: // "ALWAYS": the same in battle
        // The field runs a battle as an application of its own, so
        // sApplication.currOverlayID never names it.
        return CommSys_IsInitialized() || !Overlay_IsLoaded(FS_OVERLAY_ID(battle));
    default: // "OFF"
        return TRUE;
    }
}

// "ALWAYS": the overworld draws a picture for every screen refresh and keeps its
// speed (field_smooth.h). Off while linked to another console, to leave the
// timing of the link alone.
static BOOL ShouldSmoothOverworld(void)
{
    return Options_ButtonMode(SaveData_GetOptions(sApplication.args.saveData)) == OPTIONS_BUTTON_MODE_L_IS_A
        && !CommSys_IsInitialized();
}

// When the field drew a halfway picture, shows it at the next refresh and draws
// the real one. This is the wait that the main loop otherwise makes after the
// tasks: VBlankIntr counts the refresh in frameCounter, so the loop sees that it
// has been made.
static void DrawSecondFieldPicture(void)
{
    if (!FieldSmooth_IsRealPending()) {
        return;
    }

    if (gSystem.frameCounter) {
        FieldSmooth_DropReal();
        return;
    }

    sub_020241CC();
    OS_WaitIrq(TRUE, OS_IE_V_BLANK);
    gSystem.vblankCounter++;
    FieldSmooth_DrawRealNow();
}

#ifdef OXIDE_SELFTEST
#include "self_test.c.inc"
#endif

void NitroMain(void)
{
    InitSystem();
    InitVRAM();
    InitKeypadAndTouchpad();

    SetGBACartridgeVersion(VERSION_NONE);
    PM_GetBackLight(&sSavedBacklightState, NULL);
    sub_0202419C();
    InitRTC();
    InitApplication();

    Fonts_Init();
    Font_InitManager(FONT_SYSTEM, HEAP_ID_APPLICATION);
    Font_InitManager(FONT_MESSAGE, HEAP_ID_APPLICATION);
    Font_InitManager(FONT_UNOWN, HEAP_ID_APPLICATION);

    sApplication.args.unk_00 = -1;
    sApplication.args.saveData = SaveData_Init();

    SoundSystem_Init(SaveData_GetChatotCry(sApplication.args.saveData), SaveData_GetOptions(sApplication.args.saveData));
    Timer_Start();

    if (sub_02038FFC(HEAP_ID_APPLICATION) == DWC_INIT_RESULT_DESTROY_OTHER_SETTING) {
        sub_02039A64(HEAP_ID_APPLICATION, 0);
    }

#ifdef OXIDE_SELFTEST
    EnqueueApplication(FS_OVERLAY_ID_NONE, &sSelfTestAppTemplate);
#else
    if (SaveData_BackupExists(sApplication.args.saveData) == FALSE) {
        sub_0209A74C(HEAP_ID_SYSTEM);
    } else {
        switch (OS_GetResetParameter()) {
        case RESET_CLEAN:
            sApplication.args.error = FALSE;
            EnqueueApplication(FS_OVERLAY_ID(game_opening), &gOpeningCutsceneAppTemplate);
            break;

        case RESET_ERROR:
            SetScreenColorBrightness(DS_SCREEN_MAIN, COLOR_BLACK);
            SetScreenColorBrightness(DS_SCREEN_SUB, COLOR_BLACK);
            sApplication.args.error = TRUE;
            EnqueueApplication(FS_OVERLAY_ID(game_start), &gGameStartLoadSaveAppTemplate);
            break;

        default:
            GF_ASSERT(FALSE);
        }
    }
#endif

    gSystem.showTitleScreenIntro = TRUE;
    gSystem.frameCounter = 0;

    InitRNG();
    BrightnessController_ResetAllControllers();
    PlayTime_FlagNotStarted();

    gIgnoreCartridgeForWake = FALSE;

    while (TRUE) {
        CheckHeapCanary();
        HandleConsoleFold();
        ReadKeypadAndTouchpad();

        if ((gSystem.heldKeysRaw & RESET_COMBO) == RESET_COMBO && !gSystem.inhibitReset) {
            SoftReset(RESET_CLEAN);
        }

        FieldSmooth_SetEnabled(ShouldSmoothOverworld());

        if (CommSys_Update()) {
            CheckHeapCanary();
            RunApplication();
            DrawSecondFieldPicture();
            SysTaskManager_ExecuteTasks(gSystem.mainTaskMgr);
            SysTaskManager_ExecuteTasks(gSystem.printTaskMgr);

            if (!gSystem.frameCounter) {
                OS_WaitIrq(TRUE, OS_IE_V_BLANK);
                gSystem.vblankCounter++;
            }
        }

        UpdateRTC();
        PlayTime_IncrementTimer();
        sub_020241CC();
        SysTaskManager_ExecuteTasks(gSystem.printTaskMgr);

        FieldSmooth_EndStep();
        OS_WaitIrq(ShouldWaitForVBlank(), OS_IE_V_BLANK);

        gSystem.vblankCounter++;
        gSystem.frameCounter = 0;

        BrightnessController_Update();
        ExecScreenFade();

        if (gSystem.vblankCallback != NULL) {
            gSystem.vblankCallback(gSystem.vblankCallbackData);
        }

        SoundSystem_Tick();
        SysTaskManager_ExecuteTasks(gSystem.postVBlankTaskMgr);
    }
}

static void InitApplication()
{
    sApplication.currOverlayID = FS_OVERLAY_ID_NONE;
    sApplication.currApplication = NULL;
    sApplication.nextOverlayID = FS_OVERLAY_ID_NONE;
    sApplication.nextApplication = NULL;
}

static void RunApplication(void)
{
    if (sApplication.currApplication == NULL) {
        if (sApplication.nextApplication == NULL) {
            return;
        }

        if (sApplication.nextOverlayID != FS_OVERLAY_ID_NONE) {
            Overlay_LoadByID(sApplication.nextOverlayID, OVERLAY_LOAD_NORMAL);
        }

        sApplication.currOverlayID = sApplication.nextOverlayID;
        sApplication.currApplication = ApplicationManager_New(sApplication.nextApplication, &sApplication.args, HEAP_ID_SYSTEM);
        sApplication.nextOverlayID = FS_OVERLAY_ID_NONE;
        sApplication.nextApplication = NULL;
    }

    if (ApplicationManager_Exec(sApplication.currApplication)) {
        ApplicationManager_Free(sApplication.currApplication);
        sApplication.currApplication = NULL;

        if (sApplication.currOverlayID != FS_OVERLAY_ID_NONE) {
            Overlay_UnloadByID(sApplication.currOverlayID);
        }
    }
}

void EnqueueApplication(FSOverlayID overlayID, const ApplicationManagerTemplate *template)
{
    GF_ASSERT(sApplication.nextApplication == NULL);

    sApplication.nextOverlayID = overlayID;
    sApplication.nextApplication = template;
}

static void WaitFrame(void)
{
    CommSys_Update();

    OS_WaitIrq(TRUE, OS_IE_V_BLANK);

    gSystem.vblankCounter++;
    gSystem.frameCounter = 0;

    if (gSystem.vblankCallback != NULL) {
        gSystem.vblankCallback(gSystem.vblankCallbackData);
    }
}

static void TrySystemReset(enum OSResetParameter resetParam)
{
    if (CommManager_CheckResetFinished() && CARD_TryWaitBackupAsync() == TRUE) {
        OS_ResetSystem(resetParam);
    }

    WaitFrame();
}

static void CheckHeapCanary(void)
{
    int v0 = CommManager_GetResetType();

    switch (v0) {
    case 1:
        HeapCanaryFailed(1, v0);
        break;
    case 2:
        HeapCanaryFailed(0, v0);
        break;
    case 3:
        HeapCanaryFailed(1, v0);
        break;
    }
}

static void SoftReset(enum OSResetParameter resetParam)
{
    SetScreenColorBrightness(DS_SCREEN_MAIN, COLOR_WHITE);
    SetScreenColorBrightness(DS_SCREEN_SUB, COLOR_WHITE);

    if (CommManager_ExitOrReset()) {
        SaveData_SaveStateCancel(SaveData_Ptr());
    }

    while (TRUE) {
        HandleConsoleFold();
        TrySystemReset(resetParam);
    }
}

static void HeapCanaryFailed(int resetParam, int param1)
{
    int elapsed;

    if (param1 == 3) {
        NetworkError_DisplayNetworkError(HEAP_ID_SYSTEM, 3, 0);
    } else if (resetParam == RESET_CLEAN) {
        if (CommManager_IsConnectedToWifi() == TRUE) {
            NetworkError_DisplayNetworkError(HEAP_ID_SYSTEM, 6, 0);
        } else {
            NetworkError_DisplayNetworkError(HEAP_ID_SYSTEM, 2, 0);
        }
    } else {
        if (CommManager_IsConnectedToWifi() == TRUE) {
            NetworkError_DisplayNetworkError(HEAP_ID_SYSTEM, 5, 0);
        } else {
            NetworkError_DisplayNetworkError(HEAP_ID_SYSTEM, 0, 0);
        }
    }

    CommManager_ExitOrReset();
    WaitFrame();
    SoundSystem_Tick();

    elapsed = 0;

    while (TRUE) {
        HandleConsoleFold();
        ReadKeypadAndTouchpad();

        if (elapsed >= 30 && gSystem.pressedKeys & PAD_BUTTON_A) {
            break;
        }

        WaitFrame();

        if (elapsed < 30) {
            elapsed++;
        }
    }

    SoftReset(resetParam);
}

void InitRNG(void)
{
    RTCDate date;
    RTCTime time;
    GetCurrentDateTime(&date, &time);

    u32 seed = date.year + date.month * 0x100 * date.day * 0x10000 + time.hour * 0x10000 + (time.minute + time.second) * 0x1000000 + gSystem.vblankCounter;

    MTRNG_SetSeed(seed);
    LCRNG_SetSeed(seed);
}

void HandleConsoleFold(void)
{
    PMBackLightSwitch top, bottom;
    PMWakeUpTrigger trigger;

    if (PAD_DetectFold()) {
        if (gSystem.inhibitSleep == 0) {
            BeforeSleep();

            if (CTRDG_IsPulledOut() == TRUE) {
                gIgnoreCartridgeForWake = TRUE;
            }

sleep_again:
            trigger = PM_TRIGGER_COVER_OPEN | PM_TRIGGER_CARD;

            if (gSystem.gbaCartridgeVersion && !gIgnoreCartridgeForWake) {
                trigger |= PM_TRIGGER_CARTRIDGE;
            }

            PM_GoSleepMode(trigger, 0, 0);

            if (CARD_IsPulledOut()) {
                PM_ForceToPowerOff();
            } else if (PAD_DetectFold()) {
                // Woke up because the cartridge got pulled out
                gIgnoreCartridgeForWake = TRUE;
                goto sleep_again;
            }

            AfterSleep();
        } else {
            PM_GetBackLight(&top, &bottom);

            if (top == PM_BACKLIGHT_ON) {
                PM_SetBackLight(PM_LCD_ALL, PM_BACKLIGHT_OFF);
            }
        }
    } else {
        PM_GetBackLight(&top, &bottom);

        if (top == PM_BACKLIGHT_OFF) {
            PM_SetBackLight(PM_LCD_ALL, sSavedBacklightState);
        }
    }
}
