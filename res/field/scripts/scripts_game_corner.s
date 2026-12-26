#include "macros/scrcmd.inc"
#include "res/text/bank/game_corner.h"
#include "res/text/bank/menu_entries.h"

#define LOCAL_VAR_SLOT_MACHINE_ID VAR_0x8004


    ScriptEntry GameCorner_SlotMachine_0
    ScriptEntry GameCorner_SlotMachine_1
    ScriptEntry GameCorner_SlotMachine_2
    ScriptEntry GameCorner_SlotMachine_3
    ScriptEntry GameCorner_SlotMachine_4
    ScriptEntry GameCorner_SlotMachine_5
    ScriptEntry GameCorner_SlotMachine_6
    ScriptEntry GameCorner_SlotMachine_7
    ScriptEntry GameCorner_SlotMachine_8
    ScriptEntry GameCorner_SlotMachine_9
    ScriptEntry GameCorner_SlotMachine_10
    ScriptEntry GameCorner_SlotMachine_11
    ScriptEntry GameCorner_CoinsClerk
    ScriptEntry GameCorner_LadyExplainSlotMachines
    ScriptEntry GameCorner_OldMan20Coins
    ScriptEntry GameCorner_Farmer
    ScriptEntry GameCorner_Worker
    ScriptEntry GameCorner_LadyPokeBalls
    ScriptEntry GameCorner_Guitarist
    ScriptEntry GameCorner_MaylenesDad
    ScriptEntry GameCorner_BgSignBonusRounds
    ScriptEntry GameCorner_Looker
    ScriptEntry GameCorner_Dahlia
    ScriptEntry GameCorner_SpinMachine
    ScriptEntry GameCorner_OnTransition
    ScriptEntryEnd

@ Platinum Oxide (Ian, 2026-12-25; docs/oxide/expiring-fights.md): Dahlia is
@ gone once Crasher Wake is beaten, unless the player beat her first, when she
@ stays with whatever she still owes. Her hide flag is a map-local one, which
@ the game clears on every map change, so it costs the save nothing.
GameCorner_OnTransition:
    GoToIfDefeated TRAINER_DUMMY_007, GameCorner_OnTransition_End
    CheckBadgeAcquired BADGE_ID_FEN, VAR_MAP_LOCAL_0x00
    GoToIfEq VAR_MAP_LOCAL_0x00, FALSE, GameCorner_OnTransition_End
    SetFlag FLAG_MAP_LOCAL_0x01
GameCorner_OnTransition_End:
    End

GameCorner_SlotMachine_0:
    SetVar LOCAL_VAR_SLOT_MACHINE_ID, 0
    GoTo GameCorner_SlotMachine

GameCorner_SlotMachine_1:
    SetVar LOCAL_VAR_SLOT_MACHINE_ID, 1
    GoTo GameCorner_SlotMachine

GameCorner_SlotMachine_2:
    SetVar LOCAL_VAR_SLOT_MACHINE_ID, 2
    GoTo GameCorner_SlotMachine

GameCorner_SlotMachine_3:
    SetVar LOCAL_VAR_SLOT_MACHINE_ID, 3
    GoTo GameCorner_SlotMachine

GameCorner_SlotMachine_4:
    SetVar LOCAL_VAR_SLOT_MACHINE_ID, 4
    GoTo GameCorner_SlotMachine

GameCorner_SlotMachine_5:
    SetVar LOCAL_VAR_SLOT_MACHINE_ID, 5
    GoTo GameCorner_SlotMachine

GameCorner_SlotMachine_6:
    SetVar LOCAL_VAR_SLOT_MACHINE_ID, 6
    GoTo GameCorner_SlotMachine

GameCorner_SlotMachine_7:
    SetVar LOCAL_VAR_SLOT_MACHINE_ID, 7
    GoTo GameCorner_SlotMachine

GameCorner_SlotMachine_8:
    SetVar LOCAL_VAR_SLOT_MACHINE_ID, 8
    GoTo GameCorner_SlotMachine

GameCorner_SlotMachine_9:
    SetVar LOCAL_VAR_SLOT_MACHINE_ID, 9
    GoTo GameCorner_SlotMachine

GameCorner_SlotMachine_10:
    SetVar LOCAL_VAR_SLOT_MACHINE_ID, 10
    GoTo GameCorner_SlotMachine

GameCorner_SlotMachine_11:
    SetVar LOCAL_VAR_SLOT_MACHINE_ID, 11
    GoTo GameCorner_SlotMachine

GameCorner_SlotMachine:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    CheckItem ITEM_COIN_CASE, 1, VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, GameCorner_SlotMachine_NoCoinCase
    FadeScreenOut
    WaitFadeScreen
    CreateJournalEvent LOCATION_EVENT_GAME_CORNER
    ScrCmd_267 LOCAL_VAR_SLOT_MACHINE_ID
    ReturnToField
    FadeScreenIn
    WaitFadeScreen
    ReleaseAll
    End

GameCorner_SlotMachine_NoCoinCase:
    Message GameCorner_Text_CantPlayWithoutCoinCase
    WaitButton
    CloseMessage
    ReleaseAll
    End

GameCorner_CoinsClerk:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    Message GameCorner_Text_WelcomeToGameCorner
    CheckItem ITEM_COIN_CASE, 1, VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, GameCorner_CoinsClerk_NoCoinCase
    @ Platinum Oxide: no gift for ten straight bonus rounds (Ian, 2026-10-06);
    @ its TM is the reward of Rocco, the optional trainer beside the counter.
    GoTo GameCorner_CoinsClerk_ShowCoinsAndMoney
    End

GameCorner_CoinsClerk_NoCoinCase:
    Message GameCorner_Text_NoCoinCaseToHoldCoins
    WaitButton
    CloseMessage
    ReleaseAll
    End

GameCorner_CoinsClerk_ShowCoinsAndMoney:
    ShowCoins 20, 2
    ShowMoney 20, 7
GameCorner_CoinsClerk_OpenCoinBuyMenu:
    Message GameCorner_Text_1000For50Coins
    InitGlobalTextMenu 1, 1, 0, VAR_RESULT
    AddMenuEntryImm MenuEntries_Text_GameCorner_50Coins, 0
    AddMenuEntryImm MenuEntries_Text_GameCorner_500Coins, 1
    AddMenuEntryImm MenuEntries_Text_GameCorner_NoThanks, 2
    ShowMenu
    SetVar VAR_0x8008, VAR_RESULT
    GoToIfEq VAR_0x8008, 0, GameCorner_CoinsClerk_Buy50Coins
    GoToIfEq VAR_0x8008, 1, GameCorner_CoinsClerk_Buy500Coins
    GoTo GameCorner_CoinsClerk_Cancel

GameCorner_CoinsClerk_Buy50Coins:
    GoToIfNotEnoughMoney 1000, GameCorner_CoinsClerk_NotEnoughMoney
    GoToIfCannotAddCoins 50, GameCorner_CoinsClerk_CoinCaseFull
    PlaySE SEQ_SE_DP_REGI_sseq
    AddToGameRecord RECORD_MONEY_SPENT, 1000
    RemoveMoney 1000
    UpdateMoneyDisplay
    WaitSE SEQ_SE_DP_REGI_sseq
    PlaySE SEQ_SE_PL_COIN_sseq
    AddCoins 50
    UpdateCoinDisplay
    WaitSE SEQ_SE_PL_COIN_sseq
    Message GameCorner_Text_HereAreYourCoins
    WaitTime 30, VAR_RESULT
    GoTo GameCorner_CoinsClerk_OpenCoinBuyMenu

GameCorner_CoinsClerk_Buy500Coins:
    GoToIfNotEnoughMoney 10000, GameCorner_CoinsClerk_NotEnoughMoney
    GoToIfCannotAddCoins 500, GameCorner_CoinsClerk_CoinCaseFull
    PlaySE SEQ_SE_DP_REGI_sseq
    AddToGameRecord RECORD_MONEY_SPENT, 10000
    RemoveMoney 10000
    UpdateMoneyDisplay
    WaitSE SEQ_SE_DP_REGI_sseq
    PlaySE SEQ_SE_PL_COIN_sseq
    AddCoins 500
    UpdateCoinDisplay
    WaitSE SEQ_SE_PL_COIN_sseq
    Message GameCorner_Text_HereAreYourCoins
    WaitTime 30, VAR_RESULT
    GoTo GameCorner_CoinsClerk_OpenCoinBuyMenu

GameCorner_CoinsClerk_NotEnoughMoney:
    Message GameCorner_Text_NotEnoughMoney
    WaitButton
    CloseMessage
    HideCoins
    HideMoney
    ReleaseAll
    End

GameCorner_CoinsClerk_CoinCaseFull:
    Message GameCorner_Text_CoinCaseIsFull
    WaitButton
    CloseMessage
    HideCoins
    HideMoney
    ReleaseAll
    End

GameCorner_CoinsClerk_Cancel:
    Message GameCorner_Text_PleaseComeAgain
    WaitButton
    CloseMessage
    HideCoins
    HideMoney
    ReleaseAll
    End

GameCorner_LadyExplainSlotMachines:
    NPCMessage GameCorner_Text_ExplainSlotMachines
    End

GameCorner_OldMan20Coins:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    CheckItem ITEM_COIN_CASE, 1, VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, GameCorner_OldMan20Coins_NoCoinCase
    GoToIfSet FLAG_RECEIVED_GAME_CORNER_20_COINS_OLD_MAN, GameCorner_OldMan20Coins_LineUpClefairy
    GoToIfCannotAddCoins 20, GameCorner_OldMan20Coins_LineUpClefairy
    SetFlag FLAG_RECEIVED_GAME_CORNER_20_COINS_OLD_MAN
    BufferPlayerName 0
    Message GameCorner_Text_IveBeenWinningATonToday
    WaitButton
    PlaySE SEQ_SE_PL_COIN_sseq
    AddCoins 20
    WaitSE SEQ_SE_PL_COIN_sseq
    CloseMessage
    ReleaseAll
    End

GameCorner_OldMan20Coins_NoCoinCase:
    Message GameCorner_Text_ManNextDoorHadCoinCase
    WaitButton
    CloseMessage
    ReleaseAll
    End

GameCorner_OldMan20Coins_LineUpClefairy:
    Message GameCorner_Text_ListenWhenClefairyAppears
    WaitButton
    CloseMessage
    ReleaseAll
    End

GameCorner_Farmer:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    CheckItem ITEM_COIN_CASE, 1, VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, GameCorner_Farmer_NoCoinCase
    GoToIfSet FLAG_RECEIVED_GAME_CORNER_50_COINS_FARMER, GameCorner_Farmer_CannotAddCoins
    GoToIfCannotAddCoins 50, GameCorner_Farmer_CannotAddCoins
    SetFlag FLAG_RECEIVED_GAME_CORNER_50_COINS_FARMER
    BufferPlayerName 0
    Message GameCorner_Text_ItsACarnival
    WaitButton
    PlaySE SEQ_SE_PL_COIN_sseq
    AddCoins 50
    WaitSE SEQ_SE_PL_COIN_sseq
    CloseMessage
    ReleaseAll
    End

GameCorner_Farmer_NoCoinCase:
    Message GameCorner_Text_ItsDrivingMeBananas
    WaitButton
    CloseMessage
    ReleaseAll
    End

GameCorner_Farmer_CannotAddCoins:
    Message GameCorner_Text_ClefairyIsAdorable
    WaitButton
    CloseMessage
    ReleaseAll
    End

GameCorner_Worker:
    NPCMessage GameCorner_Text_IWantCoinsOfCourse
    End

GameCorner_LadyPokeBalls:
    NPCMessage GameCorner_Text_WhenAPokeBallAppears
    End

GameCorner_Guitarist:
    NPCMessage GameCorner_Text_AFriendScoredTonOfCoins
    End

GameCorner_MaylenesDad:
    NPCMessage GameCorner_Text_NothingGoingMyWay
    End

GameCorner_BgSignBonusRounds:
    GoToIfGt VAR_CONSECUTIVE_BONUS_ROUND_WINS, 999, GameCorner_BgSignBonusRounds_GreaterThan999
    BufferNumber 0, VAR_CONSECUTIVE_BONUS_ROUND_WINS
    EventMessage GameCorner_Text_ShootFor10
    End

GameCorner_BgSignBonusRounds_GreaterThan999:
    BufferNumber 0, 999
    EventMessage GameCorner_Text_ShootFor10
    End

GameCorner_Looker:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_ARRESTED_CHARON_STARK_MOUNTAIN, GameCorner_Looker_PostStarkMountain
    Message GameCorner_Text_Looker
    GoTo GameCorner_Looker_End
    End

GameCorner_Looker_PostStarkMountain:
    Message GameCorner_Text_Looker_PostStarkMountain
    GoTo GameCorner_Looker_End
    End

GameCorner_Looker_End:
    WaitButton
    CloseMessage
    ReleaseAll
    End

@ Platinum Oxide (Ian, 2026-09-27 and 2026-10-31): Dahlia, the Arcade Star,
@ an optional boss of Maylene's split. Beating her opens the prize counter
@ next door (scripts_veilstone_city_prize_exchange.s); the slots stay open.
@ Her fight opens in a permanent Wonder Room (battle_lib.c). She asks first,
@ since a loss ends an Oxide run. Her win also gives one Mint, drawn from the
@ twenty that change a nature, once, under FLAG_UNUSED_0x03CF: Mints are few
@ on purpose, so that runs differ (Ian, 2026-12-22). Until the flag is set, a
@ player who has beaten her is offered the Mint again.
GameCorner_Dahlia:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfDefeated TRAINER_DUMMY_007, GameCorner_Dahlia_Beaten
    Message GameCorner_Text_DahliaIntro
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, GameCorner_Dahlia_Declined
    Message GameCorner_Text_DahliaLetsPlay
    CloseMessage
    StartTrainerBattle TRAINER_DUMMY_007
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, GameCorner_Dahlia_BlackOut
    SetTrainerFlag TRAINER_DUMMY_007
    Message GameCorner_Text_DahliaWin
    GoTo GameCorner_Dahlia_GiveMint
    End

@ The Mints' item numbers run from the Lonely Mint to the Naive Mint without a
@ gap, so the draw is added to the first. The Serious Mint, which comes next,
@ is left out: it favours no stat. The draw is made once, when the save starts
@ (VAR_UNUSED_0x40AF, 1 to 80, in scripts_init_new_game.s), so resetting
@ before her fight does not change it. She takes what is left after the
@ twenties; the Restaurant takes how many twenties there are.
GameCorner_Dahlia_GiveMint:
    CallIfEq VAR_UNUSED_0x40AF, 0, GameCorner_Dahlia_RollDraw
    SetVar VAR_0x8004, VAR_UNUSED_0x40AF
    SubVar VAR_0x8004, 1
GameCorner_Dahlia_DrawLoop:
    GoToIfLt VAR_0x8004, 20, GameCorner_Dahlia_HandOverMint
    SubVar VAR_0x8004, 20
    GoTo GameCorner_Dahlia_DrawLoop
    End

GameCorner_Dahlia_HandOverMint:
    AddVar VAR_0x8004, ITEM_LONELY_MINT
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, GameCorner_Dahlia_BagIsFull
    Common_GiveItemQuantity
    SetFlag FLAG_UNUSED_0x03CF
    Message GameCorner_Text_DahliaBeaten
    GoTo GameCorner_Dahlia_End
    End

@ Only a save started before the draw existed gets here.
GameCorner_Dahlia_RollDraw:
    GetRandom VAR_UNUSED_0x40AF, 80
    AddVar VAR_UNUSED_0x40AF, 1
    Return

GameCorner_Dahlia_BagIsFull:
    Message GameCorner_Text_DahliaBagIsFull
    GoTo GameCorner_Dahlia_End
    End

GameCorner_Dahlia_Declined:
    Message GameCorner_Text_DahliaDeclined
    GoTo GameCorner_Dahlia_End
    End

GameCorner_Dahlia_Beaten:
    GoToIfSet FLAG_UNUSED_0x03CF, GameCorner_Dahlia_BeatenLine
    Message GameCorner_Text_DahliaKeptMint
    GoTo GameCorner_Dahlia_GiveMint
    End

GameCorner_Dahlia_BeatenLine:
    Message GameCorner_Text_DahliaBeaten
    GoTo GameCorner_Dahlia_End
    End

GameCorner_Dahlia_End:
    WaitButton
    CloseMessage
    ReleaseAll
    End

GameCorner_Dahlia_BlackOut:
    BlackOutFromBattle
    ReleaseAll
    End

@ Platinum Oxide (Ian, 2026-12-23): the comeback spin's machine, which any
@ Trainer may use before Dahlia is beaten: the run that needs it is the one
@ least able to beat her. Jubilife TV's lottery corner has the same spin.
GameCorner_SpinMachine:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GetNuzlockeSpin VAR_0x8004, VAR_0x8005
    GoToIfEq VAR_0x8004, NUZLOCKE_SPIN_CLEAN, GameCorner_SpinMachine_Clean
    GoToIfEq VAR_0x8004, NUZLOCKE_SPIN_COUNTING, GameCorner_SpinMachine_Flickers
    GoToIfEq VAR_0x8004, NUZLOCKE_SPIN_READY, GameCorner_SpinMachine_Lit
    GoToIfEq VAR_0x8004, NUZLOCKE_SPIN_SPENT, GameCorner_SpinMachine_Spent
    Message GameCorner_Text_SpinMachineDark
    GoTo GameCorner_SpinMachine_End
    End

GameCorner_SpinMachine_Clean:
    Message GameCorner_Text_SpinMachineClean
    GoTo GameCorner_SpinMachine_End
    End

GameCorner_SpinMachine_Flickers:
    BufferNumber 0, VAR_0x8005
    Message GameCorner_Text_SpinMachineFlickers
    GoTo GameCorner_SpinMachine_End
    End

GameCorner_SpinMachine_Lit:
    Message GameCorner_Text_SpinMachineLit
    Common_NuzlockeSpin
    GoToIfEq VAR_RESULT, FALSE, GameCorner_SpinMachine_Close
    Message GameCorner_Text_SpinMachineEnd
    GoTo GameCorner_SpinMachine_End
    End

GameCorner_SpinMachine_Spent:
    Message GameCorner_Text_SpinMachineSpent
GameCorner_SpinMachine_End:
    WaitButton
GameCorner_SpinMachine_Close:
    CloseMessage
    ReleaseAll
    End

    .balign 4, 0
