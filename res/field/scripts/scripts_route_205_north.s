#include "macros/scrcmd.inc"
#include "res/text/bank/route_205_north.h"


    ScriptEntry Route205North_Fisherman
    ScriptEntry Route205North_ArrowSignpostEternaForest
    ScriptEntry Route205North_ArrowSignpostEternaCity
    ScriptEntry Route205North_OnTransition
    ScriptEntry Route205North_Dolly
    ScriptEntry Route205North_Cameraman
    ScriptEntryEnd

Route205North_Fisherman:
    NPCMessage Route205North_Text_FishCasually
    End

Route205North_ArrowSignpostEternaForest:
    ShowArrowSign Route205North_Text_SignEternaForest
    End

Route205North_ArrowSignpostEternaCity:
    ShowArrowSign Route205North_Text_SignEternaCity
    End

@ Platinum Oxide (Ian, 2026-12-25; docs/oxide/expiring-fights.md): Idol Dolly
@ stands here for the Eviolite, only until Gardenia is beaten. The question
@ comes first, since a loss ends an Oxide run, and the prize straight after
@ the win. Whoever still holds a prize a full Bag refused stays for the
@ player; otherwise a hide flag local to the map takes the trainer away.
Route205North_OnTransition:
    CheckBadgeAcquired BADGE_ID_FOREST, VAR_MAP_LOCAL_0x00
    GoToIfEq VAR_MAP_LOCAL_0x00, FALSE, Route205North_OnTransition_End
    GoToIfNotDefeated TRAINER_DUMMY_155, Route205North_OnTransition_Hide
    GoToIfUnset FLAG_UNUSED_0x0163, Route205North_OnTransition_End
Route205North_OnTransition_Hide:
    SetFlag FLAG_MAP_LOCAL_0x01
Route205North_OnTransition_End:
    End

Route205North_Dolly:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfDefeated TRAINER_DUMMY_155, Route205North_DollyBeaten
    Message Route205North_Text_DollyIntro
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, Route205North_DollyDeclined
    Message Route205North_Text_DollyBegin
    CloseMessage
    StartTrainerBattle TRAINER_DUMMY_155
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, Route205North_DollyBlackOut
    SetTrainerFlag TRAINER_DUMMY_155
    Message Route205North_Text_DollyWin
    GoToIfSet FLAG_UNUSED_0x0163, Route205North_DollyAfterPrize
    Message Route205North_Text_DollyGift
    GoTo Route205North_DollyGivePrize
    End

@ Once beaten, a prize a full Bag refused is given here.
Route205North_DollyBeaten:
    GoToIfSet FLAG_UNUSED_0x0163, Route205North_DollyAfterPrize
    Message Route205North_Text_DollyKeptPrize
    GoTo Route205North_DollyGivePrize
    End

Route205North_DollyGivePrize:
    SetVar VAR_0x8004, ITEM_EVIOLITE
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, Route205North_DollyBagIsFull
    Common_GiveItemQuantity
    SetFlag FLAG_UNUSED_0x0163
    GoTo Route205North_DollyAfterPrize
    End

Route205North_DollyAfterPrize:
    Message Route205North_Text_DollyGoodbye
    GoTo Route205North_DollyEnd
    End

Route205North_DollyDeclined:
    Message Route205North_Text_DollyDeclined
Route205North_DollyEnd:
    WaitButton
    CloseMessage
    ReleaseAll
    End

Route205North_DollyBagIsFull:
    Common_MessageBagIsFull
    CloseMessage
    ReleaseAll
    End

Route205North_DollyBlackOut:
    BlackOutFromBattle
    ReleaseAll
    End

Route205North_Cameraman:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfDefeated TRAINER_DUMMY_155, Route205North_CameramanAfter
    Message Route205North_Text_CameramanBefore
    GoTo Route205North_DollyEnd
    End

Route205North_CameramanAfter:
    Message Route205North_Text_CameramanAfter
    GoTo Route205North_DollyEnd
    End

    .balign 4, 0
