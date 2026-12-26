#include "macros/scrcmd.inc"
#include "res/text/bank/route_206_cycling_road_north_gate.h"
#include "res/field/events/events_route_206_cycling_road_north_gate.h"


    ScriptEntry Route206CyclingRoadNorthGate_OnTransition
    ScriptEntry Route206CyclingRoadNorthGate_CashierM
    ScriptEntry Route206CyclingRoadNorthGate_CoordEvent_OnlyBicycles
    ScriptEntry Route206CyclingRoadNorthGate_CoordEvent_ClearFlagForceBikingInGate
    ScriptEntry Route206CyclingRoadNorthGate_ScientistM
    ScriptEntry Route206CyclingRoadNorthGate_OnFrame_TryForceBiking
    ScriptEntry Route206CyclingRoadNorthGate_CoordEvent_RepelSwitch
    ScriptEntryEnd

Route206CyclingRoadNorthGate_OnFrame_TryForceBiking:
    GetPlayerMapPos VAR_MAP_LOCAL_0x04, VAR_MAP_LOCAL_0x05
    CallIfGe VAR_MAP_LOCAL_0x05, 12, Route206CyclingRoadNorthGate_ForceBikingInGateOnFrame
    SetVar VAR_MAP_LOCAL_0x03, 1
    End

Route206CyclingRoadNorthGate_ForceBikingInGateOnFrame:
    SetFlag FLAG_FORCE_BIKING_IN_GATE
    Return

Route206CyclingRoadNorthGate_OnTransition:
    CallIfSet FLAG_RECEIVED_ROUTE_206_CYCLING_ROAD_NORTH_GATE_EXP_SHARE, Route206CyclingRoadNorthGate_HideScientistM
    CallIfSet FLAG_TEAM_GALACTIC_LEFT_ETERNA_BUILDING, Route206CyclingRoadNorthGate_CheckRepelSwitch
    End

@ Platinum Oxide: once Jupiter is beaten he waits here with the Repel switch,
@ whether or not he has given the Exp. Share (Ian, 2026-12-26).
Route206CyclingRoadNorthGate_CheckRepelSwitch:
    GoToIfSet FLAG_RECEIVED_REPEL_SWITCH, Route206CyclingRoadNorthGate_Return
    ClearFlag FLAG_HIDE_ROUTE_206_CYCLING_ROAD_NORTH_GATE_SCIENTIST_M
    SetVar VAR_MAP_LOCAL_0x06, 1
Route206CyclingRoadNorthGate_Return:
    Return

Route206CyclingRoadNorthGate_HideScientistM:
    SetFlag FLAG_HIDE_ROUTE_206_CYCLING_ROAD_NORTH_GATE_SCIENTIST_M
    Return

Route206CyclingRoadNorthGate_CashierM:
    NPCMessage Route206CyclingRoadNorthGate_Text_LearnHowToShiftGears
    End

Route206CyclingRoadNorthGate_CoordEvent_OnlyBicycles:
    LockAll
    CheckPlayerOnBike VAR_RESULT
    GoToIfEq VAR_RESULT, TRUE, Route206CyclingRoadNorthGate_ForceBikingInGateCoordEvent
    ApplyMovement LOCALID_CASHIER_M_WEST, Route206CyclingRoadNorthGate_Movement_CashierMExclamationMark
    WaitMovement
    Message Route206CyclingRoadNorthGate_Text_OnlyForBicycles
    CloseMessage
    ApplyMovement LOCALID_PLAYER, Route206CyclingRoadNorthGate_Movement_PlayerWalkNorth
    WaitMovement
    ReleaseAll
    End

Route206CyclingRoadNorthGate_ForceBikingInGateCoordEvent:
    SetFlag FLAG_FORCE_BIKING_IN_GATE
    SetVar VAR_MAP_LOCAL_0x02, 1
    ReleaseAll
    End

    .balign 4, 0
Route206CyclingRoadNorthGate_Movement_CashierMExclamationMark:
    EmoteExclamationMark
    EndMovement

    .balign 4, 0
Route206CyclingRoadNorthGate_Movement_PlayerWalkNorth:
    WalkNormalNorth
    EndMovement

Route206CyclingRoadNorthGate_CoordEvent_ClearFlagForceBikingInGate:
    LockAll
    ClearFlag FLAG_FORCE_BIKING_IN_GATE
    SetVar VAR_MAP_LOCAL_0x02, 0
    ReleaseAll
    End

Route206CyclingRoadNorthGate_ScientistM:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfEq VAR_MAP_LOCAL_0x06, 1, Route206CyclingRoadNorthGate_TalkRepelSwitch
    GoToIfSet FLAG_RECEIVED_ROUTE_206_CYCLING_ROAD_NORTH_GATE_EXP_SHARE, Route206CyclingRoadNorthGate_HoldingExpShareGetExpPoints
    BufferPlayerName 0
    BufferCounterpartName 1
    GetPlayerGender VAR_MAP_LOCAL_0x00
    GoToIfEq VAR_MAP_LOCAL_0x00, GENDER_MALE, Route206CyclingRoadNorthGate_MetHowManyPokemonMale
    GoTo Route206CyclingRoadNorthGate_MetHowManyPokemonFemale

Route206CyclingRoadNorthGate_MetHowManyPokemonMale:
    Message Route206CyclingRoadNorthGate_Text_PlayerMetHowManyPokemon
    GoTo Route206CyclingRoadNorthGate_CheckAmountPokemonSeen

Route206CyclingRoadNorthGate_MetHowManyPokemonFemale:
    Message Route206CyclingRoadNorthGate_Text_PlayerMetHowManyPokemon2
    GoTo Route206CyclingRoadNorthGate_CheckAmountPokemonSeen

Route206CyclingRoadNorthGate_CheckAmountPokemonSeen:
    GetNationalDexSeenCount VAR_0x8004
    BufferNumber 1, VAR_0x8004
    GoToIfLt VAR_0x8004, 35, Route206CyclingRoadNorthGate_FindAtLeast35
    Message Route206CyclingRoadNorthGate_Text_SomethingForYou
    SetVar VAR_0x8004, ITEM_EXP_SHARE
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, Route206CyclingRoadNorthGate_BagIsFull
    SetFlag FLAG_RECEIVED_ROUTE_206_CYCLING_ROAD_NORTH_GATE_EXP_SHARE
    Common_GiveItemQuantityNoLineFeed
    CloseMessage
    ReleaseAll
    End

Route206CyclingRoadNorthGate_BagIsFull:
    Common_MessageBagIsFull
    CloseMessage
    ReleaseAll
    End

Route206CyclingRoadNorthGate_HoldingExpShareGetExpPoints:
    Message Route206CyclingRoadNorthGate_Text_HoldingExpShareGetExpPoints
    WaitButton
    CloseMessage
    ReleaseAll
    End

Route206CyclingRoadNorthGate_FindAtLeast35:
    Message Route206CyclingRoadNorthGate_Text_FindAtLeast35
    WaitButton
    CloseMessage
    ReleaseAll
    End

@ He steps in front of whoever comes past, so nobody rides by without it.
Route206CyclingRoadNorthGate_CoordEvent_RepelSwitch:
    LockAll
    ApplyMovement LOCALID_SCIENTIST_M, Route206CyclingRoadNorthGate_Movement_ScientistMExclamationMark
    WaitMovement
    GetPlayerMapPos VAR_MAP_LOCAL_0x04, VAR_MAP_LOCAL_0x05
    CallIfEq VAR_MAP_LOCAL_0x04, 6, Route206CyclingRoadNorthGate_MeetPlayerWest
    CallIfEq VAR_MAP_LOCAL_0x04, 7, Route206CyclingRoadNorthGate_MeetPlayerMiddle
    CallIfEq VAR_MAP_LOCAL_0x04, 8, Route206CyclingRoadNorthGate_MeetPlayerEast
    Call Route206CyclingRoadNorthGate_GiveRepelSwitch
    CallIfEq VAR_MAP_LOCAL_0x04, 7, Route206CyclingRoadNorthGate_GoBackFromMiddle
    CallIfEq VAR_MAP_LOCAL_0x04, 8, Route206CyclingRoadNorthGate_GoBackFromEast
    ReleaseAll
    End

Route206CyclingRoadNorthGate_TalkRepelSwitch:
    Call Route206CyclingRoadNorthGate_GiveRepelSwitch
    ReleaseAll
    End

Route206CyclingRoadNorthGate_GiveRepelSwitch:
    BufferPlayerName 0
    BufferCounterpartName 1
    Message Route206CyclingRoadNorthGate_Text_ProfessorSentRepelSwitch
    PlayFanfare SEQ_FANFA4_sseq
    Message Route206CyclingRoadNorthGate_Text_ReceivedRepelSwitch
    WaitFanfare
    WaitButton
    SetFlag FLAG_RECEIVED_REPEL_SWITCH
    SetVar VAR_MAP_LOCAL_0x06, 0
    Message Route206CyclingRoadNorthGate_Text_HowRepelSwitchWorks
    WaitButton
    CloseMessage
    Return

Route206CyclingRoadNorthGate_MeetPlayerWest:
    ApplyMovement LOCALID_SCIENTIST_M, Route206CyclingRoadNorthGate_Movement_ScientistMFaceNorth
    ApplyMovement LOCALID_PLAYER, Route206CyclingRoadNorthGate_Movement_PlayerFaceSouth
    WaitMovement
    Return

Route206CyclingRoadNorthGate_MeetPlayerMiddle:
    ApplyMovement LOCALID_SCIENTIST_M, Route206CyclingRoadNorthGate_Movement_ScientistMWalkToMiddle
    ApplyMovement LOCALID_PLAYER, Route206CyclingRoadNorthGate_Movement_PlayerFaceWest
    WaitMovement
    Return

Route206CyclingRoadNorthGate_MeetPlayerEast:
    ApplyMovement LOCALID_SCIENTIST_M, Route206CyclingRoadNorthGate_Movement_ScientistMWalkToEast
    ApplyMovement LOCALID_PLAYER, Route206CyclingRoadNorthGate_Movement_PlayerFaceWest
    WaitMovement
    Return

Route206CyclingRoadNorthGate_GoBackFromMiddle:
    ApplyMovement LOCALID_SCIENTIST_M, Route206CyclingRoadNorthGate_Movement_ScientistMWalkBackFromMiddle
    WaitMovement
    Return

Route206CyclingRoadNorthGate_GoBackFromEast:
    ApplyMovement LOCALID_SCIENTIST_M, Route206CyclingRoadNorthGate_Movement_ScientistMWalkBackFromEast
    WaitMovement
    Return

    .balign 4, 0
Route206CyclingRoadNorthGate_Movement_ScientistMExclamationMark:
    EmoteExclamationMark
    EndMovement

    .balign 4, 0
Route206CyclingRoadNorthGate_Movement_ScientistMFaceNorth:
    FaceNorth
    EndMovement

    .balign 4, 0
Route206CyclingRoadNorthGate_Movement_ScientistMWalkToMiddle:
    WalkNormalNorth
    FaceEast
    EndMovement

    .balign 4, 0
Route206CyclingRoadNorthGate_Movement_ScientistMWalkToEast:
    WalkNormalNorth
    WalkNormalEast
    EndMovement

    .balign 4, 0
Route206CyclingRoadNorthGate_Movement_ScientistMWalkBackFromMiddle:
    WalkNormalSouth
    EndMovement

    .balign 4, 0
Route206CyclingRoadNorthGate_Movement_ScientistMWalkBackFromEast:
    WalkNormalWest
    WalkNormalSouth
    EndMovement

    .balign 4, 0
Route206CyclingRoadNorthGate_Movement_PlayerFaceSouth:
    FaceSouth
    EndMovement

    .balign 4, 0
Route206CyclingRoadNorthGate_Movement_PlayerFaceWest:
    FaceWest
    EndMovement

    .balign 4, 0
