#include "macros/scrcmd.inc"
#include "res/text/bank/route_225.h"


    ScriptEntry Route225_ArrowSignpostFightArea
    ScriptEntry Route225_ArrowSignpostSurvivalArea
    ScriptEntry Route225_OnTransition
    ScriptEntry Route225_Nima
    ScriptEntry Route225_Blaise
    ScriptEntryEnd

Route225_ArrowSignpostFightArea:
    ShowArrowSign Route225_Text_SignFightArea
    End

Route225_ArrowSignpostSurvivalArea:
    ShowArrowSign Route225_Text_SignSurvivalArea
    End

@ Platinum Oxide (Ian, 2026-12-25; docs/oxide/expiring-fights.md): Nima and
@ Blaise stand here for the Aura Sphere and Outrage TMs, a double battle in
@ Ace Trainer Deanna's place, only until Cyrus is beaten in the Distortion
@ World. The question comes first, since a loss ends an Oxide run, and the
@ prize straight after the win. Whoever still holds a prize a full Bag refused
@ stays for the player; otherwise a hide flag local to the map takes the
@ trainer away.
Route225_OnTransition:
    GoToIfLt VAR_DISTORTION_WORLD_PROGRESS, DIST_WORLD_PROGRESS_WON_CYRUS_BATTLE, Route225_OnTransition_End
    GoToIfNotDefeated TRAINER_DUMMY_151, Route225_OnTransition_Hide
    GoToIfUnset FLAG_UNUSED_0x0095, Route225_OnTransition_End
Route225_OnTransition_Hide:
    SetFlag FLAG_MAP_LOCAL_0x01
Route225_OnTransition_End:
    End

Route225_Nima:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoTo Route225_NimaBlaiseChallenge
    End

Route225_Blaise:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoTo Route225_NimaBlaiseChallenge
    End

Route225_NimaBlaiseChallenge:
    GoToIfDefeated TRAINER_DUMMY_151, Route225_NimaBlaiseBeaten
    Message Route225_Text_NimaBlaiseIntro
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, Route225_NimaBlaiseDeclined
    CheckHasTwoAliveMons VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, Route225_NimaBlaiseNeedTwo
    Message Route225_Text_NimaBlaiseBegin
    CloseMessage
    StartTrainerBattle TRAINER_DUMMY_151, TRAINER_DUMMY_152
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, Route225_NimaBlaiseBlackOut
    SetTrainerFlag TRAINER_DUMMY_151
    SetTrainerFlag TRAINER_DUMMY_152
    Message Route225_Text_NimaBlaiseWin
    GoToIfSet FLAG_UNUSED_0x0095, Route225_NimaBlaiseAfterPrize
    Message Route225_Text_NimaBlaiseGift
    GoTo Route225_NimaBlaiseGivePrize
    End

@ Once beaten, a prize a full Bag refused is given here.
Route225_NimaBlaiseBeaten:
    GoToIfSet FLAG_UNUSED_0x0095, Route225_NimaBlaiseAfterPrize
    Message Route225_Text_NimaBlaiseKeptPrize
    GoTo Route225_NimaBlaiseGivePrize
    End

Route225_NimaBlaiseGivePrize:
    SetVar VAR_0x8004, ITEM_TM21
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, Route225_NimaBlaiseBagIsFull
    SetVar VAR_0x8004, ITEM_TM70
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, Route225_NimaBlaiseBagIsFull
    SetVar VAR_0x8004, ITEM_TM21
    SetVar VAR_0x8005, 1
    Common_GiveItemQuantity
    SetVar VAR_0x8004, ITEM_TM70
    SetVar VAR_0x8005, 1
    Common_GiveItemQuantity
    SetFlag FLAG_UNUSED_0x0095
    GoTo Route225_NimaBlaiseAfterPrize
    End

Route225_NimaBlaiseAfterPrize:
    @ The first digit of Charon's code (docs/oxide/charon-build.md), which
    @ Ace Trainer Deanna gave before she made way for these two.
    SetVar VAR_0x8006, 1
    GetCharonDigit VAR_0x8006, VAR_RESULT
    BufferNumber 0, VAR_0x8006
    BufferNumber 1, VAR_RESULT
    Message Route225_Text_NimaBlaiseCharonsCode
    Message Route225_Text_NimaBlaiseGoodbye
    GoTo Route225_NimaBlaiseEnd
    End

Route225_NimaBlaiseNeedTwo:
    Message Route225_Text_NimaBlaiseNeedTwo
    GoTo Route225_NimaBlaiseEnd
    End

Route225_NimaBlaiseDeclined:
    Message Route225_Text_NimaBlaiseDeclined
Route225_NimaBlaiseEnd:
    WaitButton
    CloseMessage
    ReleaseAll
    End

Route225_NimaBlaiseBagIsFull:
    Common_MessageBagIsFull
    CloseMessage
    ReleaseAll
    End

Route225_NimaBlaiseBlackOut:
    BlackOutFromBattle
    ReleaseAll
    End

    .balign 4, 0
