#include "macros/scrcmd.inc"
#include "constants/ball_capsule.h"
#include "res/text/bank/solaceon_town_east_house.h"


    ScriptEntry SolaceonTownEastHouse_NinjaBoy
    ScriptEntry SolaceonTownEastHouse_PokefanF
    ScriptEntryEnd
    End

SolaceonTownEastHouse_NinjaBoy:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfUnset FLAG_RECEIVED_SOLACEON_TOWN_EAST_HOUSE_SEAL_CASE, SolaceonTownEastHouse_YouDontHaveASealCase
    Message SolaceonTownEastHouse_Text_ShowMeAPokemon
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, SolaceonTownEastHouse_ComeBackToSpell
    CloseMessage
    FadeScreenOut
    WaitFadeScreen
    SelectMoveTutorPokemon
    GetSelectedPartySlot VAR_0x8004
    ReturnToField
    FadeScreenIn
    WaitFadeScreen
    GoToIfEq VAR_0x8004, PARTY_SLOT_NONE, SolaceonTownEastHouse_ComeBackToSpell
    GetPartyMonSpecies VAR_0x8004, VAR_RESULT
    GoToIfEq VAR_RESULT, SPECIES_NONE, SolaceonTownEastHouse_EggHasNoName
    GiveNameSeals VAR_0x8004, VAR_0x8005
    GoToIfEq VAR_0x8005, 0, SolaceonTownEastHouse_NoSealsForThatName
    BufferPartyMonNickname 0, VAR_0x8004
    Message SolaceonTownEastHouse_Text_LetMeFindTheLetters
    Message SolaceonTownEastHouse_Text_TheSealsWerePutAway
    CallIfGt VAR_0x8005, SEALS_PER_CAPSULE, SolaceonTownEastHouse_LongName
    WaitButton
    CloseMessage
    ReleaseAll
    End

SolaceonTownEastHouse_LongName:
    WaitButton
    Message SolaceonTownEastHouse_Text_LongName
    Return

SolaceonTownEastHouse_ComeBackToSpell:
    Message SolaceonTownEastHouse_Text_ComeBackToSpell
    WaitButton
    CloseMessage
    ReleaseAll
    End

SolaceonTownEastHouse_EggHasNoName:
    Message SolaceonTownEastHouse_Text_EggHasNoName
    WaitButton
    CloseMessage
    ReleaseAll
    End

SolaceonTownEastHouse_NoSealsForThatName:
    Message SolaceonTownEastHouse_Text_NoSealsForThatName
    WaitButton
    CloseMessage
    ReleaseAll
    End

SolaceonTownEastHouse_YouDontHaveASealCase:
    Message SolaceonTownEastHouse_Text_TalkToMyMom
    WaitButton
    CloseMessage
    ReleaseAll
    End

SolaceonTownEastHouse_PokefanF:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_RECEIVED_SOLACEON_TOWN_EAST_HOUSE_SEAL_CASE, SolaceonTownEastHouse_IllExplainHowSealsWork
    Message SolaceonTownEastHouse_Text_YouDontHaveASealCase
    SetVar VAR_0x8004, ITEM_SEAL_CASE
    SetVar VAR_0x8005, 1
    Common_GiveItemQuantity
    SetFlag FLAG_RECEIVED_SOLACEON_TOWN_EAST_HOUSE_SEAL_CASE
    Call SolaceonTownEastHouse_GiveRandomSeals
    Message SolaceonTownEastHouse_Text_IllExplainHowSealsWork
    WaitButton
    CloseMessage
    ReleaseAll
    End

SolaceonTownEastHouse_IllExplainHowSealsWork:
    Message SolaceonTownEastHouse_Text_IllExplainHowSealsWork
    WaitButton
    CloseMessage
    ReleaseAll
    End

SolaceonTownEastHouse_GiveRandomSeals:
    Message SolaceonTownEastHouse_Text_NextSomeSeals
    GetRandom VAR_0x8007, 6
    AddVar VAR_0x8007, 1
    GiveOrTakeSeal VAR_0x8007, 1
    GetRandom VAR_0x8007, 6
    AddVar VAR_0x8007, 7
    GiveOrTakeSeal VAR_0x8007, 1
    GetRandom VAR_0x8007, 6
    AddVar VAR_0x8007, 7
    GiveOrTakeSeal VAR_0x8007, 1
    GetRandom VAR_0x8007, 4
    AddVar VAR_0x8007, 25
    GiveOrTakeSeal VAR_0x8007, 1
    GetRandom VAR_0x8007, 7
    AddVar VAR_0x8007, 43
    GiveOrTakeSeal VAR_0x8007, 1
    Return

    .balign 4, 0
