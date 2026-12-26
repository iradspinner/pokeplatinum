@ The base ROM's teleporting Abra (Route224_Entry6 and its branches) came from its
@ bytecode through tools/oxide/bulk_scripts.py. The rest is Platinum Oxide's: Palmer
@ (docs/oxide/league-build.md) and the scene at the stone tablet
@ (docs/oxide/marley-build.md), in place of Prof. Oak's scene after the League.
#include "macros/scrcmd.inc"
#include "res/text/bank/location_names.h"
#include "res/text/bank/route_224.h"
#include "res/field/events/events_route_224.h"


    ScriptEntry Route224_OnTransition
    ScriptEntry Route224_OnResume
    ScriptEntry Route224_StoneTablet
    ScriptEntry Route224_Mira
    ScriptEntry Route224_CoordEvent_ArriveAtTablet
    ScriptEntry Route224_Marley
    ScriptEntry Route224_Entry6
    ScriptEntry Route224_Palmer
    ScriptEntry Route224_CoordEvent_PalmerTurnsBack
    ScriptEntry Route224_Riley
    ScriptEntry Route224_Buck
    ScriptEntry Route224_Cheryl
    ScriptEntry Route224_Shaymin
    ScriptEntryEnd

@ Palmer keeps the neck north of the cave shut until the player beats him. The trigger
@ there reads a map-local variable, which the game clears on every map change, so it
@ costs the save nothing. The five at the tablet come once he is beaten and leave with
@ the next arrival after Shaymin was called. Shaymin itself stays until it has joined.
Route224_OnTransition:
    SetFlag FLAG_HIDE_ROUTE_224_MARLEY
    SetFlag FLAG_HIDE_ROUTE_224_MIRA
    SetFlag FLAG_HIDE_ROUTE_224_SHAYMIN
    GoToIfNotDefeated TRAINER_DUMMY_125, Route224_CloseTheRoad
    GoToIfSet FLAG_WROTE_ON_ROUTE_224_TABLET, Route224_LeaveShayminWaiting
    Call Route224_CallEveryoneToTheTablet
    End

Route224_CloseTheRoad:
    SetVar VAR_MAP_LOCAL_0x01, 1
    End

Route224_LeaveShayminWaiting:
    GoToIfSet FLAG_CAUGHT_SHAYMIN, Route224_OnTransition_End
    ClearFlag FLAG_HIDE_ROUTE_224_SHAYMIN
Route224_OnTransition_End:
    End

@ Marley, Riley, Buck and Cheryl share one flag. Mira comes if the player led her out of
@ Wayward Cave.
Route224_CallEveryoneToTheTablet:
    ClearFlag FLAG_HIDE_ROUTE_224_MARLEY
    CallIfEq VAR_ROUTE_224_STATE, 0, Route224_ReadyTheArrival
    CallIfSet FLAG_TRAVELED_WITH_MIRA, Route224_CallMira
    Return

Route224_CallMira:
    ClearFlag FLAG_HIDE_ROUTE_224_MIRA
    Return

Route224_ReadyTheArrival:
    SetVar VAR_ROUTE_224_STATE, 1
    Return

Route224_OnResume:
    End

Route224_Entry6:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    CheckFlag FLAG_UNK_0x0A77
    GoToIf 0, Route224_0651
    Message 14
    ShowYesNoMenu VAR_0x800C
    CompareVarToValue VAR_0x800C, 0
    GoToIf 1, Route224_065E
    GoTo Route224_0690

@ Palmer, the Tower Tycoon, the fifth Frontier Brain and Barry's father, is
@ the last optional boss before the Elite Four (Ian, 2026-12-22;
@ docs/oxide/league-build.md). He asks before the fight. Beating him gives an
@ Ability Patch and opens the road north (Ian, 2026-12-25).
Route224_Palmer:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    BufferPlayerName 0
    BufferRivalName 1
    GoToIfDefeated TRAINER_DUMMY_125, Route224_PalmerBeaten
    Message Route224_Text_PalmerIntro
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, Route224_PalmerDeclined
    Message Route224_Text_PalmerBegin
    CloseMessage
    StartTrainerBattle TRAINER_DUMMY_125
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, Route224_PalmerBlackOut
    SetTrainerFlag TRAINER_DUMMY_125
    SetVar VAR_MAP_LOCAL_0x01, 0
    Call Route224_CallEveryoneToTheTablet
    AddObject LOCALID_MARLEY
    AddObject LOCALID_RILEY
    AddObject LOCALID_BUCK
    AddObject LOCALID_CHERYL
    CallIfSet FLAG_TRAVELED_WITH_MIRA, Route224_AddMira
    BufferRivalName 1
    Message Route224_Text_PalmerWin
    GoTo Route224_PalmerGivePatch
    End

Route224_AddMira:
    AddObject LOCALID_MIRA
    Return

Route224_PalmerBeaten:
    GoToIfSet FLAG_RECEIVED_PALMER_ABILITY_PATCH, Route224_PalmerBeatenLine
    Message Route224_Text_PalmerKeptPatch
Route224_PalmerGivePatch:
    SetVar VAR_0x8004, ITEM_ABILITY_PATCH
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, Route224_PalmerBagIsFull
    Common_GiveItemQuantity
    SetFlag FLAG_RECEIVED_PALMER_ABILITY_PATCH
Route224_PalmerBeatenLine:
    Message Route224_Text_PalmerBeaten
    GoTo Route224_EndTalk
    End

Route224_PalmerBagIsFull:
    Message Route224_Text_PalmerBagIsFull
    GoTo Route224_EndTalk
    End

Route224_PalmerDeclined:
    Message Route224_Text_PalmerDeclined
Route224_EndTalk:
    WaitButton
    CloseMessage
    ReleaseAll
    End

Route224_PalmerBlackOut:
    BlackOutFromBattle
    ReleaseAll
    End

@ The neck is two tiles wide, and he stands just west of it.
Route224_CoordEvent_PalmerTurnsBack:
    LockAll
    ApplyMovement LOCALID_TOWER_TYCOON_PALMER, Route224_Movement_PalmerFaceEast
    ApplyMovement LOCALID_PLAYER, Route224_Movement_PlayerFaceWest
    WaitMovement
    Message Route224_Text_PalmerTurnsBack
    WaitButton
    CloseMessage
    ApplyMovement LOCALID_PLAYER, Route224_Movement_PlayerStepSouth
    WaitMovement
    ReleaseAll
    End

@ The end of the road (Ian, 2026-12-25): the player and Marley against Riley and Buck,
@ three Pokemon each, and then Shaymin. The column every way up to the tablet crosses
@ plays Marley's call once.
Route224_CoordEvent_ArriveAtTablet:
    LockAll
    SetVar VAR_ROUTE_224_STATE, 2
    ApplyMovement LOCALID_MARLEY, Route224_Movement_MarleyNotice
    ApplyMovement LOCALID_PLAYER, Route224_Movement_PlayerFaceEast
    WaitMovement
    BufferPlayerName 0
    Message Route224_Text_MarleyArrival
    CloseMessage
    ReleaseAll
    End

Route224_Marley:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_WROTE_ON_ROUTE_224_TABLET, Route224_MarleyThanks
    GoToIfDefeated TRAINER_RILEY_ROUTE_224, Route224_MarleyTablet
    Message Route224_Text_MarleyBefore
    GoTo Route224_EndTalk
    End

Route224_MarleyTablet:
    Message Route224_Text_MarleyLookAtTablet
    GoTo Route224_EndTalk
    End

Route224_MarleyThanks:
    Message Route224_Text_ThankYouToo
    GoTo Route224_EndTalk
    End

Route224_Mira:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    BufferPlayerName 0
    GoToIfDefeated TRAINER_RILEY_ROUTE_224, Route224_MiraAfter
    Message Route224_Text_MiraBefore
    GoTo Route224_EndTalk
    End

Route224_MiraAfter:
    Message Route224_Text_MiraAfter
    GoTo Route224_EndTalk
    End

Route224_Cheryl:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    BufferPlayerName 0
    Message Route224_Text_CherylHeals
    CloseMessage
    FadeScreenOut
    WaitFadeScreen
    Call Route224_CherylHealParty
    FadeScreenIn
    WaitFadeScreen
    Message Route224_Text_CherylHealed
    GoTo Route224_EndTalk
    End

Route224_CherylHealParty:
    PlayFanfare SEQ_ASA_sseq
    WaitFanfare
    HealParty
    Return

Route224_Riley:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfNotDefeated TRAINER_RILEY_ROUTE_224, Route224_ThreeEach
    Message Route224_Text_RileyAfter
    GoTo Route224_EndTalk
    End

Route224_Buck:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfNotDefeated TRAINER_RILEY_ROUTE_224, Route224_ThreeEach
    Message Route224_Text_BuckAfter
    GoTo Route224_EndTalk
    End

@ Riley asks for both of them, whichever the player spoke to. The picking screen is the
@ Battle Frontier's, and backing out of it calls the battle off. The three left out stay
@ in the party behind the scenes, and are there again after the battle.
Route224_ThreeEach:
    Message Route224_Text_RileyChallenge
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, Route224_RileyDeclined
    Message Route224_Text_CherylHealsFirst
    CloseMessage
    FadeScreenOut
    WaitFadeScreen
    Call Route224_CherylHealParty
    PickPokemonForBattle
    GetPickedPokemon VAR_0x8008
    ReturnToField
    FadeScreenIn
    WaitFadeScreen
    GoToIfEq VAR_0x8008, 0, Route224_RileyChooseAgain
    Message Route224_Text_BattleBegin
    CloseMessage
    StartPickedTagBattle TRAINER_MARLEY_ROUTE_224, TRAINER_RILEY_ROUTE_224, TRAINER_BUCK_ROUTE_224, VAR_0x8008
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, Route224_PalmerBlackOut
    SetTrainerFlag TRAINER_RILEY_ROUTE_224
    SetTrainerFlag TRAINER_BUCK_ROUTE_224
    Message Route224_Text_BattleWon
    CloseMessage
    ReleaseAll
    End

Route224_RileyDeclined:
    Message Route224_Text_RileyDeclined
    GoTo Route224_EndTalk
    End

Route224_RileyChooseAgain:
    Message Route224_Text_RileyChooseAgain
    GoTo Route224_EndTalk
    End

@ The tablet can only be examined from the tile south of it, so the player stands at
@ (908,492) through the scene and Shaymin's place is the tile to the east.
Route224_StoneTablet:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    GoToIfSet FLAG_WROTE_ON_ROUTE_224_TABLET, Route224_TabletReadName
    GoToIfDefeated TRAINER_RILEY_ROUTE_224, Route224_TabletAsk
    Message Route224_Text_SurfaceIsUnmarked
    GoTo Route224_EndTalk
    End

Route224_TabletReadName:
    BufferTabletName 1
    Message Route224_Text_NameWhomIThank
    GoTo Route224_EndTalk
    End

Route224_TabletAsk:
    Message Route224_Text_TabletAsks
    CloseMessage
Route224_TabletName:
    FadeScreenOut
    WaitFadeScreen
    OpenShayminTabletNamingScreen VAR_RESULT
    SetVar VAR_0x8008, VAR_RESULT
    FadeScreenIn
    WaitFadeScreen
    GoToIfEq VAR_0x8008, 1, Route224_TabletNoOne
    BufferTabletName 1
    Message Route224_Text_ExpressThanksToName
    ShowYesNoMenu VAR_RESULT
    CloseMessage
    GoToIfEq VAR_RESULT, MENU_NO, Route224_TabletName
    SetFlag FLAG_WROTE_ON_ROUTE_224_TABLET
    WaitTime 15, VAR_RESULT
    FadeOutBGM 0, 10
    FadeScreenOut 6, COLOR_WHITE
    WaitFadeScreen
    PlayCry SPECIES_SHAYMIN
    WaitCry
    ClearFlag FLAG_HIDE_ROUTE_224_SHAYMIN
    AddObject LOCALID_SHAYMIN
    FadeScreenIn 6, COLOR_WHITE
    WaitFadeScreen
    ApplyMovement LOCALID_MARLEY, Route224_Movement_Exclamation
    ApplyMovement LOCALID_RILEY, Route224_Movement_Exclamation
    ApplyMovement LOCALID_BUCK, Route224_Movement_Exclamation
    ApplyMovement LOCALID_CHERYL, Route224_Movement_Exclamation
    CallIfSet FLAG_TRAVELED_WITH_MIRA, Route224_MiraNotices
    WaitMovement
    ApplyMovement LOCALID_SHAYMIN, Route224_Movement_ShayminFaceWest
    ApplyMovement LOCALID_PLAYER, Route224_Movement_PlayerFaceEast
    WaitMovement
    PlayCry SPECIES_SHAYMIN
    WaitCry
    Message Route224_Text_ThankYou
    CloseMessage
    FadeInBGM 10
    GoTo Route224_ShayminOffer
    End

Route224_MiraNotices:
    ApplyMovement LOCALID_MIRA, Route224_Movement_Exclamation
    Return

Route224_TabletNoOne:
    Message Route224_Text_NotSuggestingNoOne
    GoTo Route224_EndTalk
    End

@ With a full party Shaymin waits by the tablet and joins when spoken to.
Route224_Shaymin:
    LockAll
    FacePlayer
    PlayCry SPECIES_SHAYMIN
    WaitCry
Route224_ShayminOffer:
    BufferPlayerName 0
    Message Route224_Text_ShayminWantsToCome
    GetPartyCount VAR_0x8006
    GoToIfEq VAR_0x8006, MAX_PARTY_SIZE, Route224_ShayminPartyFull
    SetVar VAR_0x8004, ITEM_GRACIDEA
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, Route224_ShayminBagIsFull
    @ It comes at the split's level cap. Seed Flare takes the first of its four moves: it
    @ would learn it a few levels later, and without it all four are status moves.
    GivePokemon SPECIES_SHAYMIN, 71, ITEM_NONE, VAR_RESULT
    SetPartyMonMetLocation VAR_0x8006, LocationNames_Text_FlowerParadise
    ResetPartyMonMoveSlot_Unused VAR_0x8006, 0, MOVE_SEED_FLARE
    SetFlag FLAG_CAUGHT_SHAYMIN
    SetFlag FLAG_HIDE_ROUTE_224_SHAYMIN
    PlayFanfare SEQ_FANFA4_sseq
    Message Route224_Text_ShayminJoined
    WaitFanfare
    WaitButton
    Message Route224_Text_ShayminFlower
    Common_GiveItemQuantity
    CloseMessage
    RemoveObject LOCALID_SHAYMIN
    Message Route224_Text_ShayminNickname
    ShowYesNoMenu VAR_RESULT
    CloseMessage
    GoToIfEq VAR_RESULT, MENU_NO, Route224_ShayminEnd
    FadeScreenOut
    WaitFadeScreen
    OpenPokemonNamingScreen VAR_0x8006, VAR_RESULT
    CallIfNe VAR_RESULT, 1, Route224_ShayminRecordNickname
    FadeScreenIn
    WaitFadeScreen
Route224_ShayminEnd:
    ReleaseAll
    End

Route224_ShayminRecordNickname:
    IncrementGameRecord RECORD_POKEMON_NICKNAMED
    Return

Route224_ShayminPartyFull:
    Message Route224_Text_ShayminPartyFull
    GoTo Route224_EndTalk
    End

Route224_ShayminBagIsFull:
    Common_MessageBagIsFull
    CloseMessage
    ReleaseAll
    End

Route224_0651:
    Message 13
    SetFlag FLAG_UNK_0x0A77
    CloseMessage
    ReleaseAll
    End
Route224_065E:
    CloseMessage
    PlayCry SPECIES_ABRA, 0
    WaitCry
    FadeScreen 6, 1, 0, 0
    WaitFadeScreen
    Warp 172, 847, 562, 1
    FadeScreen 6, 1, 1, 0
    WaitFadeScreen
    ReleaseAll
    End
Route224_0690:
    CloseMessage
    ReleaseAll
    End

@ Movement data read from an odd address freezes the scene.
    .balign 4, 0
Route224_Movement_PalmerFaceEast:
    EmoteExclamationMark 1
    WalkOnSpotNormalEast 1
    EndMovement

    .balign 4, 0
Route224_Movement_PlayerFaceWest:
    Delay8 2
    WalkOnSpotNormalWest 1
    EndMovement

    .balign 4, 0
Route224_Movement_PlayerStepSouth:
    WalkNormalSouth 1
    EndMovement

    .balign 4, 0
Route224_Movement_PlayerFaceEast:
    WalkOnSpotNormalEast 1
    EndMovement

    .balign 4, 0
Route224_Movement_MarleyNotice:
    WalkOnSpotNormalWest 1
    EmoteExclamationMark 1
    EndMovement

    .balign 4, 0
Route224_Movement_Exclamation:
    EmoteExclamationMark 1
    EndMovement

    .balign 4, 0
Route224_Movement_ShayminFaceWest:
    WalkOnSpotNormalWest 1
    EndMovement
