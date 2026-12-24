#include "macros/scrcmd.inc"
#include "res/text/bank/route_209_lost_tower_1f.h"


    ScriptEntry Route209LostTower1F_OnTransition
    ScriptEntry Route209LostTower1F_PokemonBreederF1
    ScriptEntry Route209LostTower1F_PokemonBreederF2
    ScriptEntry Route209LostTower1F_Keeper
    ScriptEntryEnd

Route209LostTower1F_OnTransition:
    SetFlag FLAG_FIRST_ARRIVAL_LOST_TOWER
    End

Route209LostTower1F_PokemonBreederF1:
    NPCMessage Route209LostTower1F_Text_ThisIsWhereSpiritsRest
    End

Route209LostTower1F_PokemonBreederF2:
    NPCMessage Route209LostTower1F_Text_ThisIsTheLostTower
    End

@ Platinum Oxide: the keeper reads out the Pokemon this run has lost (Ian,
@ 2026-12-24; docs/oxide/lost-tower-keeper.md). VAR_0x8004 is the one being
@ read, VAR_0x8005 how many there are and VAR_0x8009 how many of this page are
@ still to come.
Route209LostTower1F_Keeper:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    Message Route209LostTower1F_Text_Keeper_IKeepTheNames
    CountNuzlockeFallen VAR_0x8005
    GoToIfEq VAR_0x8005, 0, Route209LostTower1F_Keeper_NoneOfYours
    CallIfEq VAR_0x8005, 1, Route209LostTower1F_Keeper_OneOfYours
    CallIfGt VAR_0x8005, 1, Route209LostTower1F_Keeper_SomeOfYours
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, Route209LostTower1F_Keeper_NotToday
    SetVar VAR_0x8004, 0
Route209LostTower1F_Keeper_NextPage:
    SetVar VAR_0x8009, NUZLOCKE_MEMORIAL_PAGE
Route209LostTower1F_Keeper_NextName:
    BufferNuzlockeFallen VAR_0x8004, VAR_0x8006, VAR_0x8007, VAR_0x8008
    PlayCry VAR_0x8006
    CallIfEq VAR_0x8007, FALSE, Route209LostTower1F_Keeper_ReadSpecies
    CallIfNe VAR_0x8007, FALSE, Route209LostTower1F_Keeper_ReadNickname
    WaitCry
    CallIfEq VAR_0x8008, NUZLOCKE_FATE_FOE, Route209LostTower1F_Keeper_FellToFoe
    CallIfEq VAR_0x8008, NUZLOCKE_FATE_BATTLE, Route209LostTower1F_Keeper_FellInBattle
    AddVar VAR_0x8004, 1
    GoToIfGe VAR_0x8004, VAR_0x8005, Route209LostTower1F_Keeper_AllRead
    SubVar VAR_0x8009, 1
    GoToIfNe VAR_0x8009, 0, Route209LostTower1F_Keeper_NextName
    Message Route209LostTower1F_Text_Keeper_ShallIGoOn
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_YES, Route209LostTower1F_Keeper_NextPage
    GoTo Route209LostTower1F_Keeper_NotToday
    End

Route209LostTower1F_Keeper_OneOfYours:
    Message Route209LostTower1F_Text_Keeper_OneOfYours
    Return

Route209LostTower1F_Keeper_SomeOfYours:
    BufferNumber 0, VAR_0x8005
    Message Route209LostTower1F_Text_Keeper_SomeOfYours
    Return

Route209LostTower1F_Keeper_ReadNickname:
    Message Route209LostTower1F_Text_Keeper_ReadNickname
    Return

Route209LostTower1F_Keeper_ReadSpecies:
    Message Route209LostTower1F_Text_Keeper_ReadSpecies
    Return

Route209LostTower1F_Keeper_FellToFoe:
    Message Route209LostTower1F_Text_Keeper_FellToFoe
    Return

Route209LostTower1F_Keeper_FellInBattle:
    Message Route209LostTower1F_Text_Keeper_FellInBattle
    Return

Route209LostTower1F_Keeper_AllRead:
    Message Route209LostTower1F_Text_Keeper_AllRead
    GoTo Route209LostTower1F_Keeper_Close
    End

Route209LostTower1F_Keeper_NoneOfYours:
    Message Route209LostTower1F_Text_Keeper_NoneOfYours
    GoTo Route209LostTower1F_Keeper_Close
    End

Route209LostTower1F_Keeper_NotToday:
    Message Route209LostTower1F_Text_Keeper_NotToday
Route209LostTower1F_Keeper_Close:
    WaitButton
    CloseMessage
    ReleaseAll
    End

    .balign 4, 0
