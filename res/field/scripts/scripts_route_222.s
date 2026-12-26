#include "macros/scrcmd.inc"
#include "res/text/bank/route_222.h"
#include "res/field/events/events_route_222.h"


    ScriptEntry Route222_Fisherman
    ScriptEntry Route222_RichBoy
    ScriptEntry Route222_ArrowSignpostHotelGrandLake
    ScriptEntry Route222_ArrowSignpostSunyshoreCity
    ScriptEntry Route222_SignboardPikachuFanClub
    ScriptEntry Route222_SignboardPokemonSizeContest
    ScriptEntry Route222_PolicemanThomas
    ScriptEntry Route222_OnTransition
    ScriptEntry Route222_Bingo
    ScriptEntry Route222_Orsino
    ScriptEntryEnd

Route222_OnTransition:
    Call Route222_HideCircus
    GetTimeOfDay VAR_MAP_LOCAL_0x00
    GoToIfInRange VAR_MAP_LOCAL_0x00, TIMEOFDAY_MORNING, TIMEOFDAY_TWILIGHT, Route222_SetPolicemanThomasNoBattle
    GoToIfInRange VAR_MAP_LOCAL_0x00, TIMEOFDAY_NIGHT, TIMEOFDAY_LATE_NIGHT, Route222_SetPolicemanThomasBattle
    End

Route222_SetPolicemanThomasNoBattle:
    ClearFlag FLAG_HIDE_ROUTE_222_POLICEMAN_THOMAS_NO_BATTLE
    SetFlag FLAG_HIDE_ROUTE_222_POLICEMAN_THOMAS
    End

Route222_SetPolicemanThomasBattle:
    ClearFlag FLAG_HIDE_ROUTE_222_POLICEMAN_THOMAS
    SetFlag FLAG_HIDE_ROUTE_222_POLICEMAN_THOMAS_NO_BATTLE
    End

Route222_RichBoy:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_RECEIVED_ROUTE_222_TM56, Route222_ExplainFling
    Message Route222_Text_IGiveTMFling
    SetVar VAR_0x8004, ITEM_TM08
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, Route222_BagIsFull
    Common_GiveItemQuantity
    SetFlag FLAG_RECEIVED_ROUTE_222_TM56
    GoTo Route222_ExplainFling

Route222_ExplainFling:
    Message Route222_Text_ExplainFling
    WaitButton
    CloseMessage
    ReleaseAll
    End

Route222_BagIsFull:
    Common_MessageBagIsFull
    CloseMessage
    ReleaseAll
    End

Route222_Fisherman:
    NPCMessage Route222_Text_CatchingMadeMeHappy
    End

Route222_ArrowSignpostHotelGrandLake:
    ShowArrowSign Route222_Text_SignHotelGrandLake
    End

Route222_ArrowSignpostSunyshoreCity:
    ShowArrowSign Route222_Text_SignSunyshoreCity
    End

Route222_SignboardPikachuFanClub:
    ShowLandmarkSign Route222_Text_SignPikachuFanClub
    End

Route222_SignboardPokemonSizeContest:
    ShowLandmarkSign Route222_Text_SignPokemonSizeContest
    End

Route222_PolicemanThomas:
    NPCMessage Route222_Text_MoreAgitatedAtNight
    End

@ Platinum Oxide (Ian, 2026-12-25; docs/oxide/expiring-fights.md): the
@ travelling circus, Bingo for the Eject Button and then Orsino for the Red
@ Card, back to back with no healing between, stands here, only until Volkner
@ is beaten. The question comes first, since a loss ends an Oxide run, and the
@ prize straight after the win. Whoever still holds a prize a full Bag refused
@ stays for the player; otherwise a hide flag local to the map takes the
@ trainer away.
Route222_HideCircus:
    CheckBadgeAcquired BADGE_ID_BEACON, VAR_MAP_LOCAL_0x00
    GoToIfEq VAR_MAP_LOCAL_0x00, FALSE, Route222_HideCircus_End
    GoToIfNotDefeated TRAINER_DUMMY_158, Route222_HideCircus_Hide
    GoToIfUnset FLAG_UNUSED_0x02D7, Route222_HideCircus_End
    GoToIfNotDefeated TRAINER_DUMMY_165, Route222_HideCircus_Hide
    GoToIfUnset FLAG_UNUSED_0x02D6, Route222_HideCircus_End
Route222_HideCircus_Hide:
    SetFlag FLAG_MAP_LOCAL_0x01
Route222_HideCircus_End:
    Return

Route222_Bingo:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfDefeated TRAINER_DUMMY_158, Route222_BingoBeaten
    Message Route222_Text_CircusIntro
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, Route222_CircusDeclined
    Message Route222_Text_BingoBegin
    CloseMessage
    StartTrainerBattle TRAINER_DUMMY_158
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, Route222_CircusBlackOut
    SetTrainerFlag TRAINER_DUMMY_158
    Message Route222_Text_BingoWin
    CallIfUnset FLAG_UNUSED_0x02D7, Route222_GiveEjectButton
    Message Route222_Text_SecondAct
    CloseMessage
    ApplyMovement LOCALID_ORSINO, Route222_Movement_OrsinoBow
    WaitMovement
    GoTo Route222_OrsinoBattle
    End

Route222_BingoBeaten:
    CallIfUnset FLAG_UNUSED_0x02D7, Route222_GiveEjectButton
    GoToIfNotDefeated TRAINER_DUMMY_165, Route222_BingoPointsToOrsino
    Message Route222_Text_BingoGoodbye
    GoTo Route222_CircusEnd
    End

Route222_BingoPointsToOrsino:
    Message Route222_Text_BingoPointsToOrsino
    GoTo Route222_CircusEnd
    End

Route222_GiveEjectButton:
    Message Route222_Text_BingoGift
    SetVar VAR_0x8004, ITEM_EJECT_BUTTON
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, Route222_CircusPrizeRefused
    Common_GiveItemQuantity
    SetFlag FLAG_UNUSED_0x02D7
    Return

Route222_CircusPrizeRefused:
    Common_MessageBagIsFull
    Return

@ Orsino only battles after Bingo. Spoken to on his own once Bingo is beaten,
@ which takes a loss to him, he asks again.
Route222_Orsino:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfDefeated TRAINER_DUMMY_165, Route222_OrsinoBeaten
    GoToIfDefeated TRAINER_DUMMY_158, Route222_OrsinoAsksAgain
    Message Route222_Text_OrsinoWaits
    GoTo Route222_CircusEnd
    End

Route222_OrsinoAsksAgain:
    Message Route222_Text_OrsinoAsksAgain
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, Route222_CircusDeclined
Route222_OrsinoBattle:
    Message Route222_Text_OrsinoBegin
    CloseMessage
    StartTrainerBattle TRAINER_DUMMY_165
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, Route222_CircusBlackOut
    SetTrainerFlag TRAINER_DUMMY_165
    Message Route222_Text_OrsinoWin
Route222_OrsinoBeaten:
    CallIfUnset FLAG_UNUSED_0x02D6, Route222_GiveRedCard
    Message Route222_Text_OrsinoGoodbye
    GoTo Route222_CircusEnd
    End

Route222_GiveRedCard:
    Message Route222_Text_OrsinoGift
    SetVar VAR_0x8004, ITEM_RED_CARD
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, Route222_CircusPrizeRefused
    Common_GiveItemQuantity
    SetFlag FLAG_UNUSED_0x02D6
    Return

Route222_CircusDeclined:
    Message Route222_Text_CircusDeclined
Route222_CircusEnd:
    WaitButton
    CloseMessage
    ReleaseAll
    End

Route222_CircusBlackOut:
    BlackOutFromBattle
    ReleaseAll
    End

    .balign 4, 0
Route222_Movement_OrsinoBow:
    WalkOnSpotNormalWest
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
