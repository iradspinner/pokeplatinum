#include "macros/scrcmd.inc"
#include "res/text/bank/route_210_north.h"


    ScriptEntry Route210North_BlackBelt
    ScriptEntry Route210North_ArrowSignpostCelesticTown
    ScriptEntry Route210North_SignboardGrandmaWilmasHouse
    ScriptEntryEnd

Route210North_BlackBelt:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_UNUSED_0x03CE, Route210North_HowDoesDefogWork
    Message Route210North_Text_IveGotTwoTMs
    SetVar VAR_0x8004, ITEM_TM55
    SetVar VAR_0x8005, 2
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, Route210North_BagIsFull
    Common_GiveItemQuantity
    SetFlag FLAG_UNUSED_0x03CE
    Message Route210North_Text_ExplainBrine
    WaitButton
    CloseMessage
    ReleaseAll
    End

Route210North_HowDoesDefogWork:
    Message Route210North_Text_HowDoesDefogWork
    WaitButton
    CloseMessage
    ReleaseAll
    End

Route210North_BagIsFull:
    Common_MessageBagIsFull
    CloseMessage
    ReleaseAll
    End

Route210North_ArrowSignpostCelesticTown:
    ShowArrowSign Route210North_Text_SignCelesticTown
    End

Route210North_SignboardGrandmaWilmasHouse:
    ShowLandmarkSign Route210North_Text_SignGrandmaWilmasHouse
    End

    .balign 4, 0
