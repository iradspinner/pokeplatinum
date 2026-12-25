#include "macros/btlcmd.inc"


_000:
    CheckAbility CHECK_HAVE, BTLSCR_SWITCHED_MON, ABILITY_MAGIC_GUARD, _105
    CompareVarToValue OPCODE_FLAG_SET, BTLVAR_FIELD_CONDITIONS, FIELD_CONDITION_GRAVITY, _037
    CheckItemHoldEffect CHECK_HAVE, BTLSCR_SWITCHED_MON, HOLD_EFFECT_SPEED_DOWN_GROUNDED, _037
    CheckAbility CHECK_HAVE, BTLSCR_SWITCHED_MON, ABILITY_LEVITATE, _085
    CheckItemHoldEffect CHECK_HAVE, BTLSCR_SWITCHED_MON, HOLD_EFFECT_AIR_BALLOON, _085 // Oxide, element 7
    CompareMonDataToValue OPCODE_EQU, BTLSCR_SWITCHED_MON, BATTLEMON_TYPE_1, TYPE_FLYING, _085
    CompareMonDataToValue OPCODE_EQU, BTLSCR_SWITCHED_MON, BATTLEMON_TYPE_2, TYPE_FLYING, _085
    CompareMonDataToValue OPCODE_FLAG_SET, BTLSCR_SWITCHED_MON, BATTLEMON_MOVE_EFFECTS_MASK, MOVE_EFFECT_MAGNET_RISE, _085

_037:
    CheckItemHoldEffect CHECK_HAVE, BTLSCR_SWITCHED_MON, HOLD_EFFECT_IGNORE_HAZARDS, _boots_on_the_ground
    CheckToxicSpikes BTLSCR_SWITCHED_MON, _065
    CompareVarToValue OPCODE_EQU, BTLVAR_CALC_TEMP, 0x00000002, _063
    CompareVarToValue OPCODE_EQU, BTLVAR_CALC_TEMP, 0x00000001, _059
    // The poison spikes disappeared from around your team’s feet!
    PrintMessage BattleStrings_Text_ThePoisonSpikesDisappearedFromAroundYourTeamsFeet, TAG_NONE_SIDE_CONSCIOUS, BTLSCR_SWITCHED_MON
    Wait 
    WaitButtonABTime 30
    GoTo _065

_059:
    Call BATTLE_SUBSCRIPT_POISON
    GoTo _065

_063:
    Call BATTLE_SUBSCRIPT_BADLY_POISON

_065:
    CheckSpikes BTLSCR_SWITCHED_MON, _085
    UpdateVarFromVar OPCODE_SET, BTLVAR_MSG_BATTLER_TEMP, BTLVAR_SWITCHED_MON
    UpdateVar OPCODE_FLAG_ON, BTLVAR_BATTLE_CTX_STATUS, SYSCTL_SKIP_SPRITE_BLINK
    Call BATTLE_SUBSCRIPT_UPDATE_HP
    // {0} is hurt by the spikes!
    PrintMessage BattleStrings_Text_PokemonIsHurtByTheSpikes_Ally, TAG_NICKNAME, BTLSCR_SWITCHED_MON
    Wait 
    WaitButtonABTime 30

_085:
    // Oxide: Heavy-Duty Boots keep out every hazard. The check stands here for a
    // holder off the ground, and again at the web for one with Magic Guard.
    CheckItemHoldEffect CHECK_HAVE, BTLSCR_SWITCHED_MON, HOLD_EFFECT_IGNORE_HAZARDS, _end
    CheckStealthRock BTLSCR_SWITCHED_MON, _105
    UpdateVarFromVar OPCODE_SET, BTLVAR_MSG_BATTLER_TEMP, BTLVAR_SWITCHED_MON
    UpdateVar OPCODE_FLAG_ON, BTLVAR_BATTLE_CTX_STATUS, SYSCTL_SKIP_SPRITE_BLINK
    Call BATTLE_SUBSCRIPT_UPDATE_HP
    // Pointed stones dug into {0}!
    PrintMessage BattleStrings_Text_PointedStonesDugIntoPokemon_Ally, TAG_NICKNAME, BTLSCR_SWITCHED_MON
    Wait 
    WaitButtonABTime 30

_105:
    // Oxide: Sticky Web, which Magic Guard does not stop, so it comes last.
    CheckItemHoldEffect CHECK_HAVE, BTLSCR_SWITCHED_MON, HOLD_EFFECT_IGNORE_HAZARDS, _end
    CheckStickyWeb BTLSCR_SWITCHED_MON, _end
    // {0} was caught in a sticky web!
    PrintMessage BattleStrings_Text_PokemonWasCaughtInAStickyWeb_Ally, TAG_NICKNAME, BTLSCR_SWITCHED_MON
    Wait
    WaitButtonABTime 30
    CompareVarToValue OPCODE_EQU, BTLVAR_CALC_TEMP, 3, _sticky_web_rise
    CompareVarToValue OPCODE_NEQ, BTLVAR_CALC_TEMP, 0, _sticky_web_message
    PlayBattleAnimation BTLSCR_SWITCHED_MON, BATTLE_ANIMATION_STAT_DROP
    Wait
    GoTo _sticky_web_message

_sticky_web_rise:
    PlayBattleAnimation BTLSCR_SWITCHED_MON, BATTLE_ANIMATION_STAT_BOOST
    Wait

_sticky_web_message:
    PrintBufferedMessage
    Wait
    WaitButtonABTime 30
    // Oxide, element 5: Defiant and Competitive answer the web's drop.
    TryDefiant _end
    PlayBattleAnimation BTLSCR_SWITCHED_MON, BATTLE_ANIMATION_STAT_BOOST
    Wait
    PrintBufferedMessage
    Wait
    WaitButtonABTime 30

_boots_on_the_ground:
    // Oxide: as in the later games, a grounded Poison type still soaks up the
    // Toxic Spikes under its boots. Nothing else on the field touches a holder.
    CompareMonDataToValue OPCODE_EQU, BTLSCR_SWITCHED_MON, BATTLEMON_TYPE_1, TYPE_POISON, _boots_soak_up_spikes
    CompareMonDataToValue OPCODE_NEQ, BTLSCR_SWITCHED_MON, BATTLEMON_TYPE_2, TYPE_POISON, _end

_boots_soak_up_spikes:
    CheckToxicSpikes BTLSCR_SWITCHED_MON, _end
    // The poison spikes disappeared from around your team’s feet!
    PrintMessage BattleStrings_Text_ThePoisonSpikesDisappearedFromAroundYourTeamsFeet, TAG_NONE_SIDE_CONSCIOUS, BTLSCR_SWITCHED_MON
    Wait
    WaitButtonABTime 30

_end:
    End 
