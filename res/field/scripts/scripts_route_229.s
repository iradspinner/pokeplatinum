#include "macros/scrcmd.inc"
#include "res/text/bank/route_229.h"


    ScriptEntry Route229_PokefanM
    ScriptEntry Route229_ArrowSignpostResortArea
    ScriptEntry Route229_OnTransition
    ScriptEntry Route229_Jo
    ScriptEntry Route229_Hank
    ScriptEntryEnd

Route229_PokefanM:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_RECEIVED_ROUTE_229_NUGGET, Route229_ThoseAreMyNuggets
    Message Route229_Text_MakeItUpWithThis
    SetVar VAR_0x8004, ITEM_NUGGET
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, Route229_BagIsFull
    Common_GiveItemQuantity
    SetFlag FLAG_RECEIVED_ROUTE_229_NUGGET
    SetVar VAR_0x8004, ITEM_NUGGET
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, Route229_ThoseAreMyNuggets
    Message Route229_Text_TakeAnother
    Common_GiveItemQuantity
    GoTo Route229_ThoseAreMyNuggets
    End

Route229_ThoseAreMyNuggets:
    Message Route229_Text_ThoseAreMyNuggets
    WaitButton
    CloseMessage
    ReleaseAll
    End

Route229_BagIsFull:
    Common_MessageBagIsFull
    CloseMessage
    ReleaseAll
    End

Route229_ArrowSignpostResortArea:
    ShowArrowSign Route229_Text_SignResortArea
    End

@ Platinum Oxide (Ian, 2026-12-25; docs/oxide/expiring-fights.md): Jo and Hank
@ stand here for the Assault Vest, a double battle, only until Cyrus is beaten
@ in the Distortion World. The question comes first, since a loss ends an
@ Oxide run, and the prize straight after the win. Whoever still holds a prize
@ a full Bag refused stays for the player; otherwise a hide flag local to the
@ map takes the trainer away.
Route229_OnTransition:
    GoToIfLt VAR_DISTORTION_WORLD_PROGRESS, DIST_WORLD_PROGRESS_WON_CYRUS_BATTLE, Route229_OnTransition_End
    GoToIfNotDefeated TRAINER_DUMMY_156, Route229_OnTransition_Hide
    GoToIfUnset FLAG_UNUSED_0x02D9, Route229_OnTransition_End
Route229_OnTransition_Hide:
    SetFlag FLAG_MAP_LOCAL_0x01
Route229_OnTransition_End:
    End

Route229_Jo:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoTo Route229_RodeoChallenge
    End

Route229_Hank:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoTo Route229_RodeoChallenge
    End

Route229_RodeoChallenge:
    GoToIfDefeated TRAINER_DUMMY_156, Route229_RodeoBeaten
    Message Route229_Text_RodeoIntro
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, Route229_RodeoDeclined
    CheckHasTwoAliveMons VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, Route229_RodeoNeedTwo
    Message Route229_Text_RodeoBegin
    CloseMessage
    StartTrainerBattle TRAINER_DUMMY_156, TRAINER_DUMMY_157
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, Route229_RodeoBlackOut
    SetTrainerFlag TRAINER_DUMMY_156
    SetTrainerFlag TRAINER_DUMMY_157
    Message Route229_Text_RodeoWin
    GoToIfSet FLAG_UNUSED_0x02D9, Route229_RodeoAfterPrize
    Message Route229_Text_RodeoGift
    GoTo Route229_RodeoGivePrize
    End

@ Once beaten, a prize a full Bag refused is given here.
Route229_RodeoBeaten:
    GoToIfSet FLAG_UNUSED_0x02D9, Route229_RodeoAfterPrize
    Message Route229_Text_RodeoKeptPrize
    GoTo Route229_RodeoGivePrize
    End

Route229_RodeoGivePrize:
    SetVar VAR_0x8004, ITEM_ASSAULT_VEST
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, Route229_RodeoBagIsFull
    Common_GiveItemQuantity
    SetFlag FLAG_UNUSED_0x02D9
    GoTo Route229_RodeoAfterPrize
    End

Route229_RodeoAfterPrize:
    Message Route229_Text_RodeoGoodbye
    GoTo Route229_RodeoEnd
    End

Route229_RodeoNeedTwo:
    Message Route229_Text_RodeoNeedTwo
    GoTo Route229_RodeoEnd
    End

Route229_RodeoDeclined:
    Message Route229_Text_RodeoDeclined
Route229_RodeoEnd:
    WaitButton
    CloseMessage
    ReleaseAll
    End

Route229_RodeoBagIsFull:
    Common_MessageBagIsFull
    CloseMessage
    ReleaseAll
    End

Route229_RodeoBlackOut:
    BlackOutFromBattle
    ReleaseAll
    End

    .balign 4, 0
