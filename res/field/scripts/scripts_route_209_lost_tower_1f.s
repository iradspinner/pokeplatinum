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

@ Platinum Oxide: the keeper says how many of the run's Pokemon lie in the
@ tower and on which floor the last one is (Ian, 2026-12-24;
@ docs/oxide/lost-tower-keeper.md). The stones are Common_NuzlockeGrave.
Route209LostTower1F_Keeper:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    Message Route209LostTower1F_Text_Keeper_ITendTheStones
    CountNuzlockeFallen VAR_0x8005, VAR_0x8006
    BufferNumber 0, VAR_0x8005
    BufferNumber 1, VAR_0x8006
    GoToIfEq VAR_0x8005, 0, Route209LostTower1F_Keeper_NoneOfYours
    CallIfEq VAR_0x8005, 1, Route209LostTower1F_Keeper_OneOfYours
    CallIfGt VAR_0x8005, 1, Route209LostTower1F_Keeper_SomeOfYours
    Message Route209LostTower1F_Text_Keeper_GoTheRest
    GoTo Route209LostTower1F_Keeper_Close

Route209LostTower1F_Keeper_OneOfYours:
    Message Route209LostTower1F_Text_Keeper_OneOfYours
    Return

Route209LostTower1F_Keeper_SomeOfYours:
    Message Route209LostTower1F_Text_Keeper_SomeOfYours
    Return

Route209LostTower1F_Keeper_NoneOfYours:
    Message Route209LostTower1F_Text_Keeper_NoneOfYours
Route209LostTower1F_Keeper_Close:
    WaitButton
    CloseMessage
    ReleaseAll
    End

    .balign 4, 0
