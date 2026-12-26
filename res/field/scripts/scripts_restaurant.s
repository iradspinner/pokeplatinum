#include "macros/scrcmd.inc"
#include "res/text/bank/restaurant.h"
#include "res/field/events/events_restaurant.h"

@ Platinum Oxide: the Seven Stars Restaurant (Ian, 2026-12-22; the teams and
@ the reasons are in docs/oxide/restaurant.md). It stays closed until the
@ Galactic story is over, then offers two optional doubles, each won once:
@ the meal, one dish of five, for a Mint of that dish's flavor, and the
@ chef's special, for the only Leftovers outside a wild Snorlax's hands.
@
@ FLAG_UNUSED_0x03D4: a meal has been won, so the other four are gone.
@ FLAG_UNUSED_0x03D5: the meal's Mint has been handed over.
@ FLAG_UNUSED_0x03D6: the chef's Leftovers have been handed over.
@ VAR_UNUSED_0x40AF: the save's draw for its two Mints, 1 to 80, rolled when
@ the game starts (scripts_init_new_game.s). Dahlia reads it too.

    ScriptEntry Restaurant_Waiter
    ScriptEntry Restaurant_OnTransition
    ScriptEntry Restaurant_OnFrame_Closed
    ScriptEntry Restaurant_GentlemanLeonardo
    ScriptEntry Restaurant_SocialiteRebecca
    ScriptEntry Restaurant_RichBoyRoman
    ScriptEntry Restaurant_LadyKylie
    ScriptEntry Restaurant_CollectorEugene
    ScriptEntry Restaurant_AromaLadyAlison
    ScriptEntry Restaurant_VeteranEmanuel
    ScriptEntry Restaurant_LassBlythe
    ScriptEntry Restaurant_ScientistEmilio
    ScriptEntry Restaurant_BreederKaylee
    ScriptEntry Restaurant_ChefBasil
    ScriptEntry Restaurant_WaitressRosemary
    ScriptEntryEnd
    End

@ The flag is set when Rowan hears the report after the Distortion World,
@ which also takes the Collector off the road to Sunyshore.
Restaurant_OnTransition:
    SetFlag FLAG_FIRST_ARRIVAL_VALOR_LAKEFRONT_RESTAURANT
    GoToIfUnset FLAG_HIDE_VALOR_LAKEFRONT_COLLECTOR, Restaurant_SetClosed
    ClearFlag FLAG_HIDE_RESTAURANT_ROMAN_KYLIE
    ClearFlag FLAG_HIDE_RESTAURANT_LEONARDO_REBECCA
    ClearFlag FLAG_HIDE_RESTAURANT_EUGENE_ALISON
    ClearFlag FLAG_HIDE_RESTAURANT_EMANUEL_BLYTHE
    ClearFlag FLAG_HIDE_RESTAURANT_EMILIO_KAYLEE
    ClearFlag FLAG_HIDE_RESTAURANT_KENDRICK_GABRIELLA
    SetVar VAR_RESTAURANT_STATE, 0
    GoToIfUnset FLAG_UNUSED_0x03D4, Restaurant_NoMealYet
    End

@ The five meals end once Volkner is beaten (Ian, 2026-12-25;
@ docs/oxide/expiring-fights.md): their diners are gone, unless a meal was won,
@ and only the chef and his waitress stay, since the special has no deadline.
Restaurant_NoMealYet:
    CheckBadgeAcquired BADGE_ID_BEACON, VAR_MAP_LOCAL_0x00
    GoToIfEq VAR_MAP_LOCAL_0x00, FALSE, Restaurant_ClearOldBattles
    SetFlag FLAG_HIDE_RESTAURANT_ROMAN_KYLIE
    SetFlag FLAG_HIDE_RESTAURANT_LEONARDO_REBECCA
    SetFlag FLAG_HIDE_RESTAURANT_EUGENE_ALISON
    SetFlag FLAG_HIDE_RESTAURANT_EMANUEL_BLYTHE
    SetFlag FLAG_HIDE_RESTAURANT_EMILIO_KAYLEE
    End

@ An older save may have beaten these ten when they were ordinary diners.
Restaurant_ClearOldBattles:
    ClearTrainerFlag TRAINER_VETERAN_EMANUEL
    ClearTrainerFlag TRAINER_LASS_BLYTHE
    ClearTrainerFlag TRAINER_GENTLEMAN_LEONARDO
    ClearTrainerFlag TRAINER_SOCIALITE_REBECCA
    ClearTrainerFlag TRAINER_RICH_BOY_ROMAN
    ClearTrainerFlag TRAINER_LADY_KYLIE
    ClearTrainerFlag TRAINER_COLLECTOR_EUGENE
    ClearTrainerFlag TRAINER_AROMA_LADY_ALISON
    ClearTrainerFlag TRAINER_SCIENTIST_EMILIO
    ClearTrainerFlag TRAINER_BREEDER_KAYLEE
    End

Restaurant_SetClosed:
    SetFlag FLAG_HIDE_RESTAURANT_ROMAN_KYLIE
    SetFlag FLAG_HIDE_RESTAURANT_LEONARDO_REBECCA
    SetFlag FLAG_HIDE_RESTAURANT_EUGENE_ALISON
    SetFlag FLAG_HIDE_RESTAURANT_EMANUEL_BLYTHE
    SetFlag FLAG_HIDE_RESTAURANT_EMILIO_KAYLEE
    SetFlag FLAG_HIDE_RESTAURANT_KENDRICK_GABRIELLA
    SetVar VAR_RESTAURANT_STATE, 1
    End

Restaurant_OnFrame_Closed:
    LockAll
    ApplyMovement LOCALID_PLAYER, Restaurant_Movement_FaceEast
    WaitMovement
    WaitTime 20, VAR_RESULT
    Message Restaurant_Text_WeAreNowClosed
    CloseMessage
    ReleaseAll
    FadeScreenOut
    WaitFadeScreen
    Warp MAP_HEADER_VALOR_LAKEFRONT, 706, 791, DIR_SOUTH
    FadeScreenIn
    WaitFadeScreen
    End

Restaurant_Waiter:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_UNUSED_0x03D5, Restaurant_Waiter_AfterMeal
    GoToIfSet FLAG_UNUSED_0x03D4, Restaurant_Waiter_KeptMint
    CheckBadgeAcquired BADGE_ID_BEACON, VAR_RESULT
    GoToIfEq VAR_RESULT, TRUE, Restaurant_Waiter_MealsOver
    Message Restaurant_Text_Welcome
    CountAliveMonsExcept VAR_RESULT, 6
    GoToIfLt VAR_RESULT, 2, Restaurant_Waiter_NeedTwoPokemon
Restaurant_Waiter_Menu:
    Message Restaurant_Text_WhichDish
    InitLocalTextListMenu 1, 1, 0, VAR_RESULT
    AddListMenuEntry Restaurant_Text_MenuSpicy, 0
    AddListMenuEntry Restaurant_Text_MenuDry, 1
    AddListMenuEntry Restaurant_Text_MenuSweet, 2
    AddListMenuEntry Restaurant_Text_MenuBitter, 3
    AddListMenuEntry Restaurant_Text_MenuSour, 4
    AddListMenuEntry Restaurant_Text_MenuNothing, 5
    ShowListMenu
    GoToIfEq VAR_RESULT, 0, Restaurant_OrderSpicy
    GoToIfEq VAR_RESULT, 1, Restaurant_OrderDry
    GoToIfEq VAR_RESULT, 2, Restaurant_OrderSweet
    GoToIfEq VAR_RESULT, 3, Restaurant_OrderBitter
    GoToIfEq VAR_RESULT, 4, Restaurant_OrderSour
    Message Restaurant_Text_Decline
    GoTo Restaurant_EndTalk
    End

Restaurant_Waiter_MealsOver:
    Message Restaurant_Text_MealsOver
    GoToIfSet FLAG_UNUSED_0x03D6, Restaurant_Waiter_NothingLeft
    Message Restaurant_Text_SpecialStillServed
    GoTo Restaurant_EndTalk
    End

Restaurant_Waiter_NothingLeft:
    Message Restaurant_Text_NothingLeft
    GoTo Restaurant_EndTalk
    End

Restaurant_Waiter_NeedTwoPokemon:
    Message Restaurant_Text_NeedTwoPokemon
    GoTo Restaurant_EndTalk
    End

Restaurant_Waiter_AfterMeal:
    GoToIfSet FLAG_UNUSED_0x03D6, Restaurant_Waiter_AfterEverything
    Message Restaurant_Text_AfterMealSpecialLeft
    GoTo Restaurant_EndTalk
    End

Restaurant_Waiter_AfterEverything:
    Message Restaurant_Text_AfterEverything
    GoTo Restaurant_EndTalk
    End

Restaurant_OrderSpicy:
    Message Restaurant_Text_DescribeSpicy
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, Restaurant_Waiter_Menu
    CloseMessage
    StartTrainerBattle TRAINER_VETERAN_EMANUEL, TRAINER_LASS_BLYTHE
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, Restaurant_LostBattle
    SetTrainerFlag TRAINER_VETERAN_EMANUEL
    SetTrainerFlag TRAINER_LASS_BLYTHE
    GoTo Restaurant_MealWon
    End

Restaurant_OrderDry:
    Message Restaurant_Text_DescribeDry
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, Restaurant_Waiter_Menu
    CloseMessage
    StartTrainerBattle TRAINER_GENTLEMAN_LEONARDO, TRAINER_SOCIALITE_REBECCA
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, Restaurant_LostBattle
    SetTrainerFlag TRAINER_GENTLEMAN_LEONARDO
    SetTrainerFlag TRAINER_SOCIALITE_REBECCA
    GoTo Restaurant_MealWon
    End

Restaurant_OrderSweet:
    Message Restaurant_Text_DescribeSweet
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, Restaurant_Waiter_Menu
    CloseMessage
    StartTrainerBattle TRAINER_RICH_BOY_ROMAN, TRAINER_LADY_KYLIE
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, Restaurant_LostBattle
    SetTrainerFlag TRAINER_RICH_BOY_ROMAN
    SetTrainerFlag TRAINER_LADY_KYLIE
    GoTo Restaurant_MealWon
    End

Restaurant_OrderBitter:
    Message Restaurant_Text_DescribeBitter
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, Restaurant_Waiter_Menu
    CloseMessage
    StartTrainerBattle TRAINER_COLLECTOR_EUGENE, TRAINER_AROMA_LADY_ALISON
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, Restaurant_LostBattle
    SetTrainerFlag TRAINER_COLLECTOR_EUGENE
    SetTrainerFlag TRAINER_AROMA_LADY_ALISON
    GoTo Restaurant_MealWon
    End

Restaurant_OrderSour:
    Message Restaurant_Text_DescribeSour
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, Restaurant_Waiter_Menu
    CloseMessage
    StartTrainerBattle TRAINER_SCIENTIST_EMILIO, TRAINER_BREEDER_KAYLEE
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, Restaurant_LostBattle
    SetTrainerFlag TRAINER_SCIENTIST_EMILIO
    SetTrainerFlag TRAINER_BREEDER_KAYLEE
    GoTo Restaurant_MealWon
    End

Restaurant_MealWon:
    SetFlag FLAG_UNUSED_0x03D4
    Message Restaurant_Text_MealWon
    GoTo Restaurant_GiveMint
    End

Restaurant_Waiter_KeptMint:
    Message Restaurant_Text_KeptMint
    GoTo Restaurant_GiveMint
    End

@ Each flavor's four Mints have item numbers in a row, so the first of the
@ dish that was won, plus a draw of 0 to 3, is the Mint.
Restaurant_GiveMint:
    SetVar VAR_0x8004, ITEM_LONELY_MINT
    GoToIfDefeated TRAINER_VETERAN_EMANUEL, Restaurant_DrawMint
    SetVar VAR_0x8004, ITEM_MODEST_MINT
    GoToIfDefeated TRAINER_GENTLEMAN_LEONARDO, Restaurant_DrawMint
    SetVar VAR_0x8004, ITEM_TIMID_MINT
    GoToIfDefeated TRAINER_RICH_BOY_ROMAN, Restaurant_DrawMint
    SetVar VAR_0x8004, ITEM_CALM_MINT
    GoToIfDefeated TRAINER_COLLECTOR_EUGENE, Restaurant_DrawMint
    SetVar VAR_0x8004, ITEM_BOLD_MINT
Restaurant_DrawMint:
    CallIfEq VAR_UNUSED_0x40AF, 0, Restaurant_RollDraw
    SetVar VAR_0x8006, VAR_UNUSED_0x40AF
    SubVar VAR_0x8006, 1
@ How many times 20 goes into the draw: Dahlia uses what is left over, so the
@ two Mints do not depend on each other.
Restaurant_DrawMint_Loop:
    GoToIfLt VAR_0x8006, 20, Restaurant_HandOverMint
    SubVar VAR_0x8006, 20
    AddVar VAR_0x8004, 1
    GoTo Restaurant_DrawMint_Loop
    End

Restaurant_HandOverMint:
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, Restaurant_MintBagIsFull
    Common_GiveItemQuantity
    SetFlag FLAG_UNUSED_0x03D5
    Message Restaurant_Text_EnjoyTheMint
    GoTo Restaurant_EndTalk
    End

Restaurant_MintBagIsFull:
    Message Restaurant_Text_BagIsFull
    GoTo Restaurant_EndTalk
    End

@ Only a save started before the draw existed gets here.
Restaurant_RollDraw:
    GetRandom VAR_UNUSED_0x40AF, 80
    AddVar VAR_UNUSED_0x40AF, 1
    Return

Restaurant_ChefBasil:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_UNUSED_0x03D6, Restaurant_Basil_After
    GoToIfDefeated TRAINER_DUMMY_363, Restaurant_Basil_KeptLeftovers
    Message Restaurant_Text_BasilIntro
    CountAliveMonsExcept VAR_RESULT, 6
    GoToIfLt VAR_RESULT, 2, Restaurant_Basil_NeedTwoPokemon
    Message Restaurant_Text_BasilAsk
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, Restaurant_Basil_Decline
    CloseMessage
    StartTrainerBattle TRAINER_DUMMY_363, TRAINER_DUMMY_364
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, Restaurant_LostBattle
    SetTrainerFlag TRAINER_DUMMY_363
    SetTrainerFlag TRAINER_DUMMY_364
    Message Restaurant_Text_BasilWon
Restaurant_Basil_GiveLeftovers:
    SetVar VAR_0x8004, ITEM_LEFTOVERS
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, Restaurant_Basil_BagIsFull
    Common_GiveItemQuantity
    SetFlag FLAG_UNUSED_0x03D6
Restaurant_Basil_After:
    Message Restaurant_Text_BasilAfter
    GoTo Restaurant_EndTalkFaceEast
    End

Restaurant_Basil_KeptLeftovers:
    Message Restaurant_Text_BasilKept
    GoTo Restaurant_Basil_GiveLeftovers
    End

Restaurant_Basil_BagIsFull:
    Message Restaurant_Text_BasilBagIsFull
    GoTo Restaurant_EndTalkFaceEast
    End

Restaurant_Basil_NeedTwoPokemon:
    Message Restaurant_Text_BasilNeedTwoPokemon
    GoTo Restaurant_EndTalkFaceEast
    End

Restaurant_Basil_Decline:
    Message Restaurant_Text_BasilDecline
    GoTo Restaurant_EndTalkFaceEast
    End

Restaurant_WaitressRosemary:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfDefeated TRAINER_DUMMY_364, Restaurant_Rosemary_Defeated
    Message Restaurant_Text_RosemaryHint
    GoTo Restaurant_EndTalkFaceWest
    End

Restaurant_Rosemary_Defeated:
    Message Restaurant_Text_RosemaryDefeated
    GoTo Restaurant_EndTalkFaceWest
    End

@ The diners hint at how their dish fights. Once a meal is won, the pair
@ that lost it say so, and the other four pairs only watched.
Restaurant_GentlemanLeonardo:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfDefeated TRAINER_GENTLEMAN_LEONARDO, Restaurant_Leonardo_Defeated
    GoToIfSet FLAG_UNUSED_0x03D4, Restaurant_DinerWatchedFaceEast
    Message Restaurant_Text_LeonardoHint
    GoTo Restaurant_EndTalkFaceEast
    End

Restaurant_Leonardo_Defeated:
    Message Restaurant_Text_LeonardoDefeated
    GoTo Restaurant_EndTalkFaceEast
    End

Restaurant_SocialiteRebecca:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfDefeated TRAINER_SOCIALITE_REBECCA, Restaurant_Rebecca_Defeated
    GoToIfSet FLAG_UNUSED_0x03D4, Restaurant_DinerWatchedFaceWest
    Message Restaurant_Text_RebeccaHint
    GoTo Restaurant_EndTalkFaceWest
    End

Restaurant_Rebecca_Defeated:
    Message Restaurant_Text_RebeccaDefeated
    GoTo Restaurant_EndTalkFaceWest
    End

Restaurant_RichBoyRoman:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfDefeated TRAINER_RICH_BOY_ROMAN, Restaurant_Roman_Defeated
    GoToIfSet FLAG_UNUSED_0x03D4, Restaurant_DinerWatchedFaceEast
    Message Restaurant_Text_RomanHint
    GoTo Restaurant_EndTalkFaceEast
    End

Restaurant_Roman_Defeated:
    Message Restaurant_Text_RomanDefeated
    GoTo Restaurant_EndTalkFaceEast
    End

Restaurant_LadyKylie:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfDefeated TRAINER_LADY_KYLIE, Restaurant_Kylie_Defeated
    GoToIfSet FLAG_UNUSED_0x03D4, Restaurant_DinerWatchedFaceWest
    Message Restaurant_Text_KylieHint
    GoTo Restaurant_EndTalkFaceWest
    End

Restaurant_Kylie_Defeated:
    Message Restaurant_Text_KylieDefeated
    GoTo Restaurant_EndTalkFaceWest
    End

Restaurant_CollectorEugene:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfDefeated TRAINER_COLLECTOR_EUGENE, Restaurant_Eugene_Defeated
    GoToIfSet FLAG_UNUSED_0x03D4, Restaurant_DinerWatchedFaceEast
    Message Restaurant_Text_EugeneHint
    GoTo Restaurant_EndTalkFaceEast
    End

Restaurant_Eugene_Defeated:
    Message Restaurant_Text_EugeneDefeated
    GoTo Restaurant_EndTalkFaceEast
    End

Restaurant_AromaLadyAlison:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfDefeated TRAINER_AROMA_LADY_ALISON, Restaurant_Alison_Defeated
    GoToIfSet FLAG_UNUSED_0x03D4, Restaurant_DinerWatchedFaceWest
    Message Restaurant_Text_AlisonHint
    GoTo Restaurant_EndTalkFaceWest
    End

Restaurant_Alison_Defeated:
    Message Restaurant_Text_AlisonDefeated
    GoTo Restaurant_EndTalkFaceWest
    End

Restaurant_VeteranEmanuel:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfDefeated TRAINER_VETERAN_EMANUEL, Restaurant_Emanuel_Defeated
    GoToIfSet FLAG_UNUSED_0x03D4, Restaurant_DinerWatchedFaceEast
    Message Restaurant_Text_EmanuelHint
    GoTo Restaurant_EndTalkFaceEast
    End

Restaurant_Emanuel_Defeated:
    Message Restaurant_Text_EmanuelDefeated
    GoTo Restaurant_EndTalkFaceEast
    End

Restaurant_LassBlythe:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfDefeated TRAINER_LASS_BLYTHE, Restaurant_Blythe_Defeated
    GoToIfSet FLAG_UNUSED_0x03D4, Restaurant_DinerWatchedFaceWest
    Message Restaurant_Text_BlytheHint
    GoTo Restaurant_EndTalkFaceWest
    End

Restaurant_Blythe_Defeated:
    Message Restaurant_Text_BlytheDefeated
    GoTo Restaurant_EndTalkFaceWest
    End

Restaurant_ScientistEmilio:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfDefeated TRAINER_SCIENTIST_EMILIO, Restaurant_Emilio_Defeated
    GoToIfSet FLAG_UNUSED_0x03D4, Restaurant_DinerWatchedFaceEast
    Message Restaurant_Text_EmilioHint
    GoTo Restaurant_EndTalkFaceEast
    End

Restaurant_Emilio_Defeated:
    Message Restaurant_Text_EmilioDefeated
    GoTo Restaurant_EndTalkFaceEast
    End

Restaurant_BreederKaylee:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfDefeated TRAINER_BREEDER_KAYLEE, Restaurant_Kaylee_Defeated
    GoToIfSet FLAG_UNUSED_0x03D4, Restaurant_DinerWatchedFaceWest
    Message Restaurant_Text_KayleeHint
    GoTo Restaurant_EndTalkFaceWest
    End

Restaurant_Kaylee_Defeated:
    Message Restaurant_Text_KayleeDefeated
    GoTo Restaurant_EndTalkFaceWest
    End

Restaurant_DinerWatchedFaceEast:
    Message Restaurant_Text_DinerWatched
    GoTo Restaurant_EndTalkFaceEast
    End

Restaurant_DinerWatchedFaceWest:
    Message Restaurant_Text_DinerWatched
    GoTo Restaurant_EndTalkFaceWest
    End

Restaurant_EndTalk:
    WaitButton
    CloseMessage
    ReleaseAll
    End

@ The diners turn back to each other.
Restaurant_EndTalkFaceEast:
    WaitButton
    CloseMessage
    ApplyMovement VAR_LAST_TALKED, Restaurant_Movement_FaceEast
    WaitMovement
    ReleaseAll
    End

Restaurant_EndTalkFaceWest:
    WaitButton
    CloseMessage
    ApplyMovement VAR_LAST_TALKED, Restaurant_Movement_FaceWest
    WaitMovement
    ReleaseAll
    End

Restaurant_LostBattle:
    BlackOutFromBattle
    ReleaseAll
    End

    .balign 4, 0
Restaurant_Movement_FaceEast:
    FaceEast
    EndMovement

    .balign 4, 0
Restaurant_Movement_FaceWest:
    FaceWest
    EndMovement
