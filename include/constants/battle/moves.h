#ifndef POKEPLATINUM_CONSTANTS_BATTLE_MOVES_H
#define POKEPLATINUM_CONSTANTS_BATTLE_MOVES_H

#include "generated/move_flags.h"
#include "generated/move_ranges.h"

#define MOVE_EFFECT_NONE                   0
#define MOVE_EFFECT_LEECH_SEED_RECIPIENT_0 (1 << 0)
#define MOVE_EFFECT_LEECH_SEED_RECIPIENT_1 (1 << 1)
#define MOVE_EFFECT_LEECH_SEED             (1 << 2)
#define MOVE_EFFECT_LOCK_ON_0              (1 << 3)
#define MOVE_EFFECT_LOCK_ON_1              (1 << 4)
#define MOVE_EFFECT_PERISH_SONG            (1 << 5)
#define MOVE_EFFECT_AIRBORNE               (1 << 6) // Fly, Bounce
#define MOVE_EFFECT_UNDERGROUND            (1 << 7) // Dig
#define MOVE_EFFECT_MINIMIZE               (1 << 8)
#define MOVE_EFFECT_CHARGE                 (1 << 9)
#define MOVE_EFFECT_INGRAIN                (1 << 10)
#define MOVE_EFFECT_YAWN_0                 (1 << 11)
#define MOVE_EFFECT_YAWN_1                 (1 << 12)
#define MOVE_EFFECT_IMPRISON               (1 << 13) // applied to mons which use Imprison
#define MOVE_EFFECT_GRUDGE                 (1 << 14)
#define MOVE_EFFECT_NO_CRITICAL            (1 << 15) // checked for, but never set
#define MOVE_EFFECT_MUD_SPORT              (1 << 16)
#define MOVE_EFFECT_WATER_SPORT            (1 << 17)
#define MOVE_EFFECT_UNDERWATER             (1 << 18) // Dive
#define MOVE_EFFECT_LASER_FOCUS_0          (1 << 19) // Oxide
#define MOVE_EFFECT_LASER_FOCUS_1          (1 << 20) // Oxide
#define MOVE_EFFECT_ABILITY_SUPPRESSED (1 << 21) // Gastro Acid
#define MOVE_EFFECT_MIRACLE_EYE        (1 << 22)
#define MOVE_EFFECT_POWER_TRICK        (1 << 23)
#define MOVE_EFFECT_AQUA_RING          (1 << 24)
#define MOVE_EFFECT_HEAL_BLOCK         (1 << 25)
#define MOVE_EFFECT_EMBARGO            (1 << 26)
#define MOVE_EFFECT_MAGNET_RISE        (1 << 27)
#define MOVE_EFFECT_CAMOUFLAGE         (1 << 28)
#define MOVE_EFFECT_SHADOW_FORCE       (1 << 29)
#define MOVE_EFFECT_IMPRISONED         (1 << 30) // applied to mons which are affected by Imprison
#define MOVE_EFFECT_SMACKED_DOWN       (1 << 31) // Oxide: grounded by Smack Down or Thousand Arrows

#define MOVE_EFFECT_LEECH_SEED_RECIPIENT (MOVE_EFFECT_LEECH_SEED_RECIPIENT_0 | MOVE_EFFECT_LEECH_SEED_RECIPIENT_1)
#define MOVE_EFFECT_LOCK_ON              (MOVE_EFFECT_LOCK_ON_0 | MOVE_EFFECT_LOCK_ON_1)
#define MOVE_EFFECT_YAWN                 (MOVE_EFFECT_YAWN_0 | MOVE_EFFECT_YAWN_1)
#define MOVE_EFFECT_LASER_FOCUS          (MOVE_EFFECT_LASER_FOCUS_0 | MOVE_EFFECT_LASER_FOCUS_1)

#define MOVE_EFFECT_SEMI_INVULNERABLE (MOVE_EFFECT_AIRBORNE | MOVE_EFFECT_UNDERGROUND | MOVE_EFFECT_UNDERWATER | MOVE_EFFECT_SHADOW_FORCE)

#define MOVE_EFFECT_BATON_PASSED (MOVE_EFFECT_LEECH_SEED_RECIPIENT | MOVE_EFFECT_LEECH_SEED | MOVE_EFFECT_LOCK_ON | MOVE_EFFECT_PERISH_SONG | MOVE_EFFECT_INGRAIN \
    | MOVE_EFFECT_MUD_SPORT | MOVE_EFFECT_WATER_SPORT | MOVE_EFFECT_NO_CRITICAL | MOVE_EFFECT_POWER_TRICK | MOVE_EFFECT_AQUA_RING                                 \
    | MOVE_EFFECT_ABILITY_SUPPRESSED | MOVE_EFFECT_EMBARGO | MOVE_EFFECT_HEAL_BLOCK | MOVE_EFFECT_MAGNET_RISE)

#define MOVE_EFFECT_NO_WEATHER_DAMAGE (MOVE_EFFECT_UNDERGROUND | MOVE_EFFECT_UNDERWATER)

#define MOVE_EFFECT_LOCK_ON_SHIFT 3
#define MOVE_EFFECT_YAWN_SHIFT    11
#define MOVE_EFFECT_LASER_FOCUS_SHIFT 19 // Oxide

#define MOVE_EFFECT_LOCK_ON_INITIAL_DURATION (1 << (MOVE_EFFECT_LOCK_ON_SHIFT + 1))

// Oxide: BattleMon's oxideFlags (BATTLEMON_OXIDE_FLAGS), the later games'
// volatile states that have no room in the move-effects mask. They clear
// when the battler leaves the field (BattleSystem_UpdateAfterSwitch,
// BattleSystem_CleanupFaintedMon).
#define OXIDE_MON_FLAG_SALT_CURED (1 << 0) // Salt Cure: loses HP at the end of every turn
#define OXIDE_MON_FLAG_OCTOLOCKED (1 << 1) // Octolock: trapped as by Mean Look, and loses Defense and Sp. Def every turn
#define OXIDE_MON_FLAG_SKY_DROP_HELD (1 << 2) // Sky Drop: held in the air by the battler in the next two bits
#define OXIDE_MON_SKY_DROP_HOLDER_SHIFT 3
#define OXIDE_MON_SKY_DROP_HOLDER (3 << OXIDE_MON_SKY_DROP_HOLDER_SHIFT)
#define OXIDE_MON_THROAT_CHOP_SHIFT 5 // Throat Chop: turns left without sound moves, 2 when it lands
#define OXIDE_MON_THROAT_CHOP (3 << OXIDE_MON_THROAT_CHOP_SHIFT)

// Oxide: the modes of the battle script command TryTeatime.
#define TEATIME_CHECK 0
#define TEATIME_NEXT  1

// Oxide: the modes of the battle script command TryTidyUp.
#define TIDY_UP_CHECK      0
#define TIDY_UP_HAZARDS    1
#define TIDY_UP_SUBSTITUTE 2

#define MOVE_STATUS_MISSED              (1 << 0)
#define MOVE_STATUS_SUPER_EFFECTIVE     (1 << 1)
#define MOVE_STATUS_NOT_VERY_EFFECTIVE  (1 << 2)
#define MOVE_STATUS_INEFFECTIVE         (1 << 3)
#define MOVE_STATUS_CRITICAL_HIT        (1 << 4)
#define MOVE_STATUS_ONE_HIT_KO          (1 << 5)
#define MOVE_STATUS_FAILED              (1 << 6)
#define MOVE_STATUS_ENDURED             (1 << 7)
#define MOVE_STATUS_ENDURED_ITEM        (1 << 8)
#define MOVE_STATUS_NO_PP               (1 << 9)
#define MOVE_STATUS_BYPASSED_ACCURACY   (1 << 10)
#define MOVE_STATUS_LEVITATED           (1 << 11)
#define MOVE_STATUS_ONE_HIT_KO_FAILED   (1 << 12)
#define MOVE_STATUS_SPLASH              (1 << 13)
#define MOVE_STATUS_MULTI_HIT_DISRUPTED (1 << 14)
#define MOVE_STATUS_PROTECTED           (1 << 15)
#define MOVE_STATUS_SEMI_INVULNERABLE   (1 << 16)
#define MOVE_STATUS_LOST_FOCUS          (1 << 17)
#define MOVE_STATUS_WONDER_GUARD        (1 << 18)
#define MOVE_STATUS_STURDY              (1 << 19)
#define MOVE_STATUS_MAGNET_RISE         (1 << 20)

#define MOVE_STATUS_NO_MORE_WORK (1 << 31)

#define MOVE_STATUS_DID_NOT_HIT (MOVE_STATUS_MISSED | MOVE_STATUS_INEFFECTIVE | MOVE_STATUS_FAILED | MOVE_STATUS_LEVITATED    \
    | MOVE_STATUS_ONE_HIT_KO_FAILED | MOVE_STATUS_MULTI_HIT_DISRUPTED | MOVE_STATUS_PROTECTED | MOVE_STATUS_SEMI_INVULNERABLE \
    | MOVE_STATUS_LOST_FOCUS | MOVE_STATUS_WONDER_GUARD | MOVE_STATUS_STURDY | MOVE_STATUS_MAGNET_RISE)

#define MOVE_STATUS_NO_EFFECTS          (MOVE_STATUS_DID_NOT_HIT | MOVE_STATUS_NO_PP | MOVE_STATUS_NO_MORE_WORK)
#define MOVE_STATUS_DID_NOT_AFFECT      (MOVE_STATUS_INEFFECTIVE | MOVE_STATUS_WONDER_GUARD)
#define MOVE_STATUS_IMMUNE              (MOVE_STATUS_DID_NOT_AFFECT | MOVE_STATUS_LEVITATED | MOVE_STATUS_MAGNET_RISE)
#define MOVE_STATUS_GENERAL_MISS        (MOVE_STATUS_MISSED | MOVE_STATUS_SEMI_INVULNERABLE)
#define MOVE_STATUS_BASIC_EFFECTIVENESS (MOVE_STATUS_SUPER_EFFECTIVE | MOVE_STATUS_NOT_VERY_EFFECTIVE)

#define RANGE_MY_SIDE (RANGE_SINGLE_TARGET_SPECIAL | RANGE_USER | RANGE_FIELD | RANGE_USER_OR_ALLY)

#endif // POKEPLATINUM_CONSTANTS_BATTLE_MOVES_H
