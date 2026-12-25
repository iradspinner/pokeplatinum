#include "macros/btlcmd.inc"


// Oxide: Tidy Up clears the entry hazards from both sides of the field and
// every Substitute on it, then raises its user's Attack and Speed by a stage
// each, as in Generation 9. Either half is enough for the move to work: with
// nothing to clear it is a Dragon Dance, whose subscript also says when it
// fails, and with both stats at their limit it still tidies.
_000:
    TryTidyUp TIDY_UP_CHECK, _boost
    Call BATTLE_SUBSCRIPT_ATTACK_MESSAGE_AND_ANIMATION
    UpdateVar OPCODE_FLAG_ON, BTLVAR_BATTLE_CTX_STATUS, SYSCTL_SKIP_ATTACK_MESSAGE|SYSCTL_PLAYED_MOVE_ANIMATION
    TryTidyUp TIDY_UP_HAZARDS, _substitutes

_substitutes:
    TryTidyUp TIDY_UP_SUBSTITUTE, _tidied
    PlayBattleAnimation BTLSCR_MSG_TEMP, BATTLE_ANIMATION_SUBSTITUTE_OUT
    Wait
    RestoreSprite BTLSCR_MSG_TEMP
    Wait
    PlayBattleAnimation BTLSCR_MSG_TEMP, BATTLE_ANIMATION_SUB_IN
    Wait
    // {0}’s substitute faded!
    PrintMessage BattleStrings_Text_PokemonsSubstituteFaded_Ally, TAG_NICKNAME, BTLSCR_MSG_TEMP
    Wait
    WaitButtonABTime 30
    GoTo _substitutes

_tidied:
    // Tidying up is complete!
    PrintMessage BattleStrings_Text_TidyingUpIsComplete, TAG_NONE
    Wait
    WaitButtonABTime 30
    CompareMonDataToValue OPCODE_NEQ, BTLSCR_ATTACKER, BATTLEMON_ATTACK_STAGE, 12, _boost
    CompareMonDataToValue OPCODE_EQU, BTLSCR_ATTACKER, BATTLEMON_SPEED_STAGE, 12, _end

_boost:
    Call BATTLE_SUBSCRIPT_USER_ATK_AND_SPEED_UP_1_STAGE

_end:
    End
