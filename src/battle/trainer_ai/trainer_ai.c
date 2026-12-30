#include "constants/battle/trainer_ai.h"

#include <nitro.h>
#include <string.h>

#include "constants/battle.h"
#include "constants/items.h"
#include "constants/species.h"
#include "generated/abilities.h"

#include "struct_decls/battle_system.h"
#include "struct_defs/battle_system.h"

#include "battle/ai_context.h"
#include "battle/battle_context.h"
#include "battle/battle_controller_player.h"
#include "battle/battle_lib.h"
#include "battle/battle_system.h"
#include "battle/common.h"
#include "battle/trainer_ai.h"
#include "pch/global_pch.h"

#include "assert.h"
#include "flags.h"
#include "party.h"
#include "pokemon.h"

#ifdef OXIDE_SELFTEST
#include "self_test.h"
#endif

#define AI_CONTEXT (battleCtx->aiContext)

// Moves with an effect ID in either of these tables do not use the standard damage-calculation during scoring.
static const u16 sNoDamageCalcMoveEffects[] = {
    BATTLE_EFFECT_HALVE_DEFENSE,
    BATTLE_EFFECT_RECOVER_DAMAGE_SLEEP,
    BATTLE_EFFECT_CHARGE_TURN_HIGH_CRIT,
    BATTLE_EFFECT_CHARGE_TURN_HIGH_CRIT_FLINCH,
    BATTLE_EFFECT_RECHARGE_AFTER,
    BATTLE_EFFECT_CHARGE_TURN_DEF_UP,
    BATTLE_EFFECT_SKIP_CHARGE_TURN_IN_SUN,
    BATTLE_EFFECT_SPIT_UP,
    BATTLE_EFFECT_HIT_LAST_WHIFF_IF_HIT,
    BATTLE_EFFECT_LOWER_OWN_ATK_AND_DEF,
    BATTLE_EFFECT_DECREASE_POWER_WITH_LESS_USER_HP,
    BATTLE_EFFECT_HIT_FIRST_IF_TARGET_ATTACKING,
    // Oxide: half recoil (Head Smash's) is costed as an ordinary attack, as in
    // Kaizo, whose Hyper Beam, Giga Impact, Outrage and Hydro Cannon carry it
    // with a "fixed AI" note (the move reworks, Ian, 2026-10-06).
    0xFFFF
};

static const u16 sAltPowerMoveEffects[] = {
    BATTLE_EFFECT_RANDOM_POWER_BASED_ON_IVS,
    BATTLE_EFFECT_POWER_BASED_ON_LOW_SPEED,
    BATTLE_EFFECT_NATURAL_GIFT,
    BATTLE_EFFECT_JUDGEMENT,
    BATTLE_EFFECT_40_DAMAGE_FLAT,
    BATTLE_EFFECT_LEVEL_DAMAGE_FLAT,
    BATTLE_EFFECT_RANDOM_DAMAGE_1_TO_150_LEVEL,
    BATTLE_EFFECT_POWER_BASED_ON_FRIENDSHIP,
    BATTLE_EFFECT_POWER_BASED_ON_LOW_FRIENDSHIP,
    BATTLE_EFFECT_20_DAMAGE_FLAT,
    BATTLE_EFFECT_INCREASE_POWER_WITH_WEIGHT,
    // Oxide (Ian, 2026-10-21): Heavy Slam and Heat Crash, listed at power 1
    // and costed by weight, as Low Kick is.
    BATTLE_EFFECT_HEAVY_SLAM,
    0xFFFF
};

// Oxide: plain hits whose power the battle works out, listed at power 1 (the
// type chart reads a power of 0 as a status move). The power check that lets
// a move into the damage comparison would otherwise leave them out, as it
// leaves out a status move.
static const u16 sComputedPowerHits[] = {
    MOVE_ELECTRO_BALL,
    MOVE_HARD_PRESS,
    0xFFFF
};

static BOOL AI_IsComputedPowerHit(u16 move)
{
    for (int i = 0; sComputedPowerHits[i] != 0xFFFF; i++) {
        if (sComputedPowerHits[i] == move) {
            return TRUE;
        }
    }

    return FALSE;
}

typedef void (*AICommandFunc)(BattleSystem *, BattleContext *);

enum AIEvalStep {
    AI_EVAL_STEP_INIT,
    AI_EVAL_STEP_EVAL,
    AI_EVAL_STEP_END,
};

static void AICmd_IfRandomLessThan(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfRandomGreaterThan(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfRandomEqualTo(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfRandomNotEqualTo(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_AddToMoveScore(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfHPPercentLessThan(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfHPPercentGreaterThan(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfHPPercentEqualTo(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfHPPercentNotEqualTo(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfStatus(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfNotStatus(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfVolatileStatus(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfNotVolatileStatus(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfMoveEffect(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfNotMoveEffect(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfSideCondition(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfNotSideCondition(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfLoadedLessThan(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfLoadedGreaterThan(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfLoadedEqualTo(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfLoadedNotEqualTo(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfLoadedMask(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfLoadedNotMask(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfMoveEqualTo(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfMoveNotEqualTo(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfLoadedInTable(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfLoadedNotInTable(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfAttackerHasDamagingMoves(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfAttackerHasNoDamagingMoves(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadTurnCount(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadTypeFrom(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadMovePower(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_FlagMoveDamageScore(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadBattlerPreviousMove(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfTempEqualTo(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfTempNotEqualTo(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfSpeedCompareEqualTo(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfSpeedCompareNotEqualTo(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_CountAlivePartyBattlers(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadCurrentMove(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadCurrentMoveEffect(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadBattlerAbility(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_CalcMaxEffectiveness(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfMoveEffectivenessEquals(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfPartyMemberStatus(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfPartyMemberNotStatus(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadCurrentWeather(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfCurrentMoveEffectEqualTo(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfCurrentMoveEffectNotEqualTo(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfStatStageLessThan(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfStatStageGreaterThan(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfStatStageEqualTo(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfStatStageNotEqualTo(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfCurrentMoveKills(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfCurrentMoveDoesNotKill(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfMoveKnown(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfMoveNotKnown(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfMoveEffectKnown(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfMoveEffectNotKnown(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfBattlerUnderEffect(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfCurrentMoveMatchesEffect(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_Escape(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_Dummy3E(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_Dummy3F(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadHeldItem(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadHeldItemEffect(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadGender(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadIsFirstTurnInBattle(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadStockpileCount(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadBattleType(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadRecycleItem(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadTypeOfLoadedMove(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadPowerOfLoadedMove(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadEffectOfLoadedMove(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadProtectChain(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_PushAndGoTo(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_GoTo(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_PopOrEnd(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfLevel(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfTargetIsTaunted(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfTargetIsNotTaunted(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfTargetIsPartner(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_FlagBattlerIsType(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_CheckBattlerAbility(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfActivatedFlashFire(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfHeldItemEqualTo(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfFieldConditionsMask(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadSpikesLayers(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfAnyPartyMemberIsWounded(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfAnyPartyMemberUsedPP(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadFlingPower(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadCurrentMovePP(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfCanUseLastResort(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadCurrentMoveClass(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadDefenderLastUsedMoveClass(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadBattlerSpeedRank(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadBattlerTurnCount(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfPartyMemberDealsMoreDamage(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfHasSuperEffectiveMove(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfBattlerDealsMoreDamage(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_SumPositiveStatStages(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_DiffStatStages(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfBattlerHasHigherStat(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfBattlerHasLowerStat(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfBattlerHasEqualStat(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_CheckIfHighestDamageWithPartner(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfBattlerFainted(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfBattlerNotFainted(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_LoadAbility(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfMoveHasRaisedPriority(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfMoveCanBeDrawnIn(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfPranksterBlockedByDark(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfPartnerEffectivenessEquals(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfMoveCanBeReflected(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfMoldBreakerIgnores(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfBattlerKnowsPriorityMove(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfHoldEffectActive(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfWishIsPending(BattleSystem *battleSys, BattleContext *battleCtx);
static void AICmd_IfNoFoeSharesMove(BattleSystem *battleSys, BattleContext *battleCtx);

static u8 TrainerAI_MainSingles(BattleSystem *battleSys, BattleContext *battleCtx);
static u8 TrainerAI_MainDoubles(BattleSystem *battleSys, BattleContext *battleCtx);
static void TrainerAI_EvalMoves(BattleSystem *battleSys, BattleContext *battleCtx);
static void TrainerAI_RecordLastMove(BattleSystem *battleSys, BattleContext *battleCtx);
static void AIScript_PushCursor(BattleSystem *battleSys, BattleContext *battleCtx, int address);
static BOOL AIScript_PopCursor(BattleSystem *battleSys, BattleContext *battleCtx);
static int AIScript_Read(BattleContext *battleCtx);
static int AIScript_ReadOffset(BattleContext *battleCtx, int ofs);
static void AIScript_Iter(BattleContext *battleCtx, int i);
static u8 AIScript_Battler(BattleContext *battleCtx, u8 inBattler);
static s32 TrainerAI_CalcAllDamage(BattleSystem *battleSys, BattleContext *battleCtx, int attacker, u16 *moves, s32 *damageVals, u16 heldItem, u8 *ivs, int ability, BOOL embargo, BOOL varyDamage);
static s32 TrainerAI_CalcDamage(BattleSystem *battleSys, BattleContext *battleCtx, u16 move, u16 heldItem, u8 *ivs, int attacker, int ability, BOOL embargo, u8 variance);
static s32 TrainerAI_ExpectedHitsDamage(BattleContext *battleCtx, u16 move, int ability, s32 damage);
static int TrainerAI_MoveType(BattleSystem *battleSys, BattleContext *battleCtx, int battler, int move);
static void TrainerAI_GetStats(BattleContext *battleCtx, int battler, int *buf1, int *buf2, int stat);

static BOOL AI_PerishSongKO(BattleContext *battleCtx, int battler);
static BOOL AI_CannotDamageWonderGuard(BattleSystem *battleSys, BattleContext *battleCtx, int battler);
static BOOL AI_OnlyIneffectiveMoves(BattleSystem *battleSys, BattleContext *battleCtx, int battler);
static BOOL AI_HasSuperEffectiveMove(BattleSystem *battleSys, BattleContext *battleCtx, int battler, BOOL alwaysSwitch);
static BOOL AI_HasAbsorbAbilityInParty(BattleSystem *battleSys, BattleContext *battleCtx, int battler);
static BOOL AI_HasPartyMemberWithSuperEffectiveMove(BattleSystem *battleSys, BattleContext *battleCtx, int battler, u32 checkEffectiveness, u8 rand);
static BOOL AI_IsAsleepWithNaturalCure(BattleSystem *battleSys, BattleContext *battleCtx, int battler);
static BOOL AI_IsHeavilyStatBoosted(BattleSystem *battleSys, BattleContext *battleCtx, int battler);
static BOOL TrainerAI_ShouldSwitch(BattleSystem *battleSys, BattleContext *battleCtx, int battler);
static BOOL TrainerAI_ShouldUseItem(BattleSystem *battleSys, int battler);

static const AICommandFunc sAICommandTable[] = {
#include "data/scripts/aicmd.h"
};

void TrainerAI_Init(BattleSystem *battleSys, BattleContext *battleCtx, u8 battler, u8 initScore)
{
    // must declare these up here to match
    int i;
    u8 invalidMoves;

    // explicit memset
    u8 *adrs = (u8 *)&AI_CONTEXT;
    for (i = 0; i < XtOffset(AIContext *, battlerMoves); i++) {
        adrs[i] = 0;
    }

    for (i = 0; i < LEARNED_MOVES_MAX; i++) {
        if (initScore & 1) {
            AI_CONTEXT.moveScore[i] = 100;
        } else {
            AI_CONTEXT.moveScore[i] = 0;
        }

        initScore = initScore >> 1;
    }

    // pick damage rolls for moves and score invalid moves to 0
    invalidMoves = BattleSystem_CheckInvalidMoves(battleSys, battleCtx, battler, 0, CHECK_INVALID_ALL);
    for (i = 0; i < LEARNED_MOVES_MAX; i++) {
        if (invalidMoves & FlagIndex(i)) {
            AI_CONTEXT.moveScore[i] = 0;
        }

        AI_CONTEXT.moveDamageRolls[i] = 100 - (BattleSystem_RandNext(battleSys) % 16);
    }

    AI_CONTEXT.scriptStackSize = 0;

    // roaming Pokemon have special AI; otherwise, copy the AI behavior from the trainer data
    if (battleSys->battleType & BATTLE_TYPE_ROAMER) {
        AI_CONTEXT.thinkingMask = AI_FLAG_ROAMING_POKEMON;
    } else {
        AI_CONTEXT.thinkingMask = battleSys->trainers[battler].header.aiMask;
    }

    // force double-battle strategies, if applicable
    if (battleSys->battleType & BATTLE_TYPE_DOUBLES) {
        AI_CONTEXT.thinkingMask |= AI_FLAG_TAG_STRATEGY;
    }
}

u8 TrainerAI_Main(BattleSystem *battleSys, u8 battler)
{
    u8 result;
    BattleContext *battleCtx = battleSys->battleCtx;

    if ((AI_CONTEXT.stateFlags & AI_STATUS_FLAG_CONTINUE) == FALSE) {
        AI_CONTEXT.attacker = battler;
        AI_CONTEXT.defender = BattleSystem_RandomOpponent(battleSys, battleCtx, battler);

        TrainerAI_Init(battleSys, battleCtx, AI_CONTEXT.attacker, AI_INIT_SCORE_ALL_MOVES);
    }

    if ((battleSys->battleType & BATTLE_TYPE_DOUBLES) == FALSE) {
        result = TrainerAI_MainSingles(battleSys, battleCtx);
    } else {
        result = TrainerAI_MainDoubles(battleSys, battleCtx);
    }

    return result;
}

/**
 * @brief Main action-choice routine for single battles.
 *
 * @param battleSys
 * @param battleCtx
 * @return The action that the AI picked for its turn. See enum AIActionChoice.
 */
static u8 TrainerAI_MainSingles(BattleSystem *battleSys, BattleContext *battleCtx)
{
    int i;
    u8 maxScoreMoves[4];
    u8 maxScoreMoveSlots[4];
    u8 numMaxScoreMoves;
    u8 action = AI_ENEMY_ATTACK_1;
    u16 move;

    TrainerAI_RecordLastMove(battleSys, battleCtx);

    while (AI_CONTEXT.thinkingMask) {
        if (AI_CONTEXT.thinkingMask & AI_FLAG_BASIC) {
            if ((AI_CONTEXT.stateFlags & AI_STATUS_FLAG_CONTINUE) == FALSE) {
                AI_CONTEXT.evalStep = AI_EVAL_STEP_INIT;
            }

            TrainerAI_EvalMoves(battleSys, battleCtx);
        }

        AI_CONTEXT.thinkingMask = AI_CONTEXT.thinkingMask >> 1;
        AI_CONTEXT.thinkingBitShift++;
        AI_CONTEXT.moveSlot = 0;
    }

#ifdef OXIDE_SELFTEST
    SelfTest_LogAIScores(AI_CONTEXT.attacker, AI_CONTEXT.moveScore);
#endif

    if (AI_CONTEXT.stateFlags & AI_STATUS_FLAG_ESCAPE) {
        action = AI_ENEMY_ESCAPE;
    } else if (AI_CONTEXT.stateFlags & AI_STATUS_FLAG_SAFARI) {
        action = AI_ENEMY_SAFARI;
    } else {
        // Get the move with the highest score; break ties randomly
        numMaxScoreMoves = 1;
        maxScoreMoves[0] = AI_CONTEXT.moveScore[0];
        maxScoreMoveSlots[0] = AI_ENEMY_ATTACK_1;

        for (i = 1; i < LEARNED_MOVES_MAX; i++) {
            if (battleCtx->battleMons[AI_CONTEXT.attacker].moves[i]) { // Attacker has a move in this slot
                // Append to the list of max-score moves if equal score to the current max
                if (maxScoreMoves[0] == AI_CONTEXT.moveScore[i]) {
                    maxScoreMoves[numMaxScoreMoves] = AI_CONTEXT.moveScore[i];
                    maxScoreMoveSlots[numMaxScoreMoves++] = i;
                }

                // Set to be the maximum score if higher score than the current max
                if (maxScoreMoves[0] < AI_CONTEXT.moveScore[i]) {
                    numMaxScoreMoves = 1;
                    maxScoreMoves[0] = AI_CONTEXT.moveScore[i];
                    maxScoreMoveSlots[0] = i;
                }
            }
        }

        action = maxScoreMoveSlots[BattleSystem_RandNext(battleSys) % numMaxScoreMoves];
    }

    AI_CONTEXT.selectedTarget[AI_CONTEXT.attacker] = AI_CONTEXT.defender;
    return action;
}

/**
 * @brief Main action-choice routine for double battles.
 *
 * @param battleSys
 * @param battleCtx
 * @return The action that the AI picked for its turn. See enum AIActionChoice.
 */
static u8 TrainerAI_MainDoubles(BattleSystem *battleSys, BattleContext *battleCtx)
{
    int battler, battlerCount, thinkingMask;
    s16 maxScoreForBattler[MAX_BATTLERS];
    u8 battlerTemp[MAX_BATTLERS];
    s8 actionForBattler[MAX_BATTLERS];
    s16 maxScore;
    u16 move;
    s8 moveSlot;

    for (battler = 0; battler < MAX_BATTLERS; battler++) {
        if (battler == AI_CONTEXT.attacker || battleCtx->battleMons[battler].curHP == 0) {
            actionForBattler[battler] = -1;
            maxScoreForBattler[battler] = -1;
            continue;
        }

        TrainerAI_Init(battleSys, battleCtx, AI_CONTEXT.attacker, 0xf);

        // Record the last moves of enemy battlers
        AI_CONTEXT.defender = battler;
        if ((battler & 1) != (AI_CONTEXT.attacker & 1)) {
            TrainerAI_RecordLastMove(battleSys, battleCtx);
        }

        AI_CONTEXT.thinkingBitShift = 0;
        AI_CONTEXT.moveSlot = 0;
        thinkingMask = AI_CONTEXT.thinkingMask;

        // Evaluate moves according with the current battler as the target
        while (thinkingMask) {
            if (thinkingMask & AI_FLAG_BASIC) {
                if ((AI_CONTEXT.stateFlags & AI_STATUS_FLAG_CONTINUE) == FALSE) {
                    AI_CONTEXT.evalStep = AI_EVAL_STEP_INIT;
                }

                TrainerAI_EvalMoves(battleSys, battleCtx);
            }

            thinkingMask >>= 1;
            AI_CONTEXT.thinkingBitShift++;
            AI_CONTEXT.moveSlot = 0;
        }

#ifdef OXIDE_SELFTEST
        // One line for each battler it could aim at, which the high half names.
        SelfTest_LogAIScores(AI_CONTEXT.attacker | (battler + 1) << 4, AI_CONTEXT.moveScore);
#endif

        if (AI_CONTEXT.stateFlags & AI_STATUS_FLAG_ESCAPE) {
            actionForBattler[battler] = AI_ENEMY_ESCAPE;
        } else if (AI_CONTEXT.stateFlags & AI_STATUS_FLAG_SAFARI) {
            actionForBattler[battler] = AI_ENEMY_SAFARI;
        } else {
            u8 tmpMaxScores[4];
            u8 tmpMaxScoreMoveSlots[4];
            int numMaxScoreMoves, i;

            // Pick a random move from among the highest-scored moves on this target
            tmpMaxScores[0] = AI_CONTEXT.moveScore[0];
            tmpMaxScoreMoveSlots[0] = 0;
            numMaxScoreMoves = 1;

            for (i = 1; i < LEARNED_MOVES_MAX; i++) {
                if (battleCtx->battleMons[AI_CONTEXT.attacker].moves[i]) {
                    // Same score as max: append to list of possible max-score moves
                    if (tmpMaxScores[0] == AI_CONTEXT.moveScore[i]) {
                        tmpMaxScores[numMaxScoreMoves] = AI_CONTEXT.moveScore[i];
                        tmpMaxScoreMoveSlots[numMaxScoreMoves] = i;
                        numMaxScoreMoves++;
                    }

                    // Higher score than max: set as new max score
                    if (tmpMaxScores[0] < AI_CONTEXT.moveScore[i]) {
                        tmpMaxScores[0] = AI_CONTEXT.moveScore[i];
                        tmpMaxScoreMoveSlots[0] = i;
                        numMaxScoreMoves = 1;
                    }
                }
            }

            actionForBattler[battler] = tmpMaxScoreMoveSlots[BattleSystem_RandNext(battleSys) % numMaxScoreMoves];
            maxScoreForBattler[battler] = tmpMaxScores[0];

            // Score moves on an ally below 100 to -1 (basically, never use them)
            if (battler == (AI_CONTEXT.attacker ^ 2)) {
                if (maxScoreForBattler[battler] < 100) {
                    maxScoreForBattler[battler] = -1;
                }
            }
        }
    }

    // Get the highest overall score among all the possible targets
    maxScore = maxScoreForBattler[0];
    battlerTemp[0] = 0;
    battlerCount = 1;
    for (battler = 1; battler < MAX_BATTLERS; battler++) {
        if (maxScore == maxScoreForBattler[battler]) {
            battlerTemp[battlerCount++] = battler;
        }

        if (maxScore < maxScoreForBattler[battler]) {
            maxScore = maxScoreForBattler[battler];
            battlerTemp[0] = battler;
            battlerCount = 1;
        }
    }

    // Pick a random target from among the maximum-scored targets
    AI_CONTEXT.selectedTarget[AI_CONTEXT.attacker] = battlerTemp[(BattleSystem_RandNext(battleSys) % battlerCount)];
    moveSlot = actionForBattler[AI_CONTEXT.selectedTarget[AI_CONTEXT.attacker]];
    move = battleCtx->battleMons[AI_CONTEXT.attacker].moves[moveSlot];

    // Override targets as needed
    if (AI_CONTEXT.moveTable[move].range == RANGE_USER_OR_ALLY
        && BattleSystem_GetBattlerSide(battleSys, AI_CONTEXT.selectedTarget[AI_CONTEXT.attacker]) == 0) {
        AI_CONTEXT.selectedTarget[AI_CONTEXT.attacker] = AI_CONTEXT.attacker;
    }

    if (move == MOVE_CURSE && Move_IsGhostCurse(battleCtx, move, AI_CONTEXT.attacker) == FALSE) {
        AI_CONTEXT.selectedTarget[AI_CONTEXT.attacker] = AI_CONTEXT.attacker;
    }

    return moveSlot;
}

/**
 * @brief Evaluation loop for scoring each move available to the AI.
 *
 * This does NOT score the potential choices of using an item or switching
 * a Pokemon for turn.
 *
 * @param battleSys
 * @param battleCtx
 */
static void TrainerAI_EvalMoves(BattleSystem *battleSys, BattleContext *battleCtx)
{
    while (AI_CONTEXT.evalStep != AI_EVAL_STEP_END) {
        switch (AI_CONTEXT.evalStep) {
        case AI_EVAL_STEP_INIT:
            battleCtx->aiScriptCursor = battleCtx->aiScriptTemp[AI_CONTEXT.thinkingBitShift];

            if (battleCtx->battleMons[AI_CONTEXT.attacker].ppCur[AI_CONTEXT.moveSlot] == 0) {
                AI_CONTEXT.move = MOVE_NONE;
            } else {
                AI_CONTEXT.move = battleCtx->battleMons[AI_CONTEXT.attacker].moves[AI_CONTEXT.moveSlot];
            }

            AI_CONTEXT.evalStep++;
            break;

        case AI_EVAL_STEP_EVAL:
            if (AI_CONTEXT.move != MOVE_NONE) {
                sAICommandTable[battleCtx->aiScriptTemp[battleCtx->aiScriptCursor]](battleSys, battleCtx);
            } else {
                AI_CONTEXT.moveScore[AI_CONTEXT.moveSlot] = 0;
                AI_CONTEXT.stateFlags |= AI_STATUS_FLAG_DONE;
            }

            if (AI_CONTEXT.stateFlags & AI_STATUS_FLAG_DONE) {
                // If we haven't gone through all the moves, loop back to INIT state and evaluate the next move
                AI_CONTEXT.moveSlot++;
                if (AI_CONTEXT.moveSlot < LEARNED_MOVES_MAX
                    && (AI_CONTEXT.stateFlags & AI_STATUS_FLAG_BREAK) == FALSE) {
                    AI_CONTEXT.evalStep = AI_EVAL_STEP_INIT;
                } else {
                    AI_CONTEXT.evalStep++;
                }

                AI_CONTEXT.stateFlags &= AI_STATUS_FLAG_DONE_OFF;
            }

            break;

        case AI_EVAL_STEP_END:
            break;
        }
    }
}

static void AICmd_IfRandomLessThan(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int val = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    if ((BattleSystem_RandNext(battleSys) % 256) < val) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfRandomGreaterThan(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int val = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    if ((BattleSystem_RandNext(battleSys) % 256) > val) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfRandomEqualTo(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int val = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    if ((BattleSystem_RandNext(battleSys) % 256) == val) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfRandomNotEqualTo(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int val = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    if ((BattleSystem_RandNext(battleSys) % 256) != val) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_AddToMoveScore(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int val = AIScript_Read(battleCtx);
    AI_CONTEXT.moveScore[AI_CONTEXT.moveSlot] += val;

    if (AI_CONTEXT.moveScore[AI_CONTEXT.moveSlot] < 0) {
        AI_CONTEXT.moveScore[AI_CONTEXT.moveSlot] = 0;
    }
}

static void AICmd_IfHPPercentLessThan(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int targetPercent = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);
    u32 hpPercent = battleCtx->battleMons[battler].curHP * 100 / battleCtx->battleMons[battler].maxHP;

    if (hpPercent < targetPercent) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfHPPercentGreaterThan(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int targetPercent = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);
    u32 hpPercent = battleCtx->battleMons[battler].curHP * 100 / battleCtx->battleMons[battler].maxHP;

    if (hpPercent > targetPercent) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfHPPercentEqualTo(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int targetPercent = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);
    u32 hpPercent = battleCtx->battleMons[battler].curHP * 100 / battleCtx->battleMons[battler].maxHP;

    if (hpPercent == targetPercent) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfHPPercentNotEqualTo(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int targetPercent = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);
    u32 hpPercent = battleCtx->battleMons[battler].curHP * 100 / battleCtx->battleMons[battler].maxHP;

    if (hpPercent != targetPercent) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfStatus(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    u32 mask = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    if (battleCtx->battleMons[battler].status & mask) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfNotStatus(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    u32 mask = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    if ((battleCtx->battleMons[battler].status & mask) == FALSE) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfVolatileStatus(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    u32 mask = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    if (battleCtx->battleMons[battler].statusVolatile & mask) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfNotVolatileStatus(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    u32 mask = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    if ((battleCtx->battleMons[battler].statusVolatile & mask) == FALSE) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfMoveEffect(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    u32 mask = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    if (battleCtx->battleMons[battler].moveEffectsMask & mask) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfNotMoveEffect(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    u32 mask = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    if ((battleCtx->battleMons[battler].moveEffectsMask & mask) == FALSE) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfSideCondition(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    u32 mask = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);
    u8 side = BattleSystem_GetBattlerSide(battleSys, battler);

    if (battleCtx->sideConditionsMask[side] & mask) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfNotSideCondition(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    u32 mask = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);
    u8 side = BattleSystem_GetBattlerSide(battleSys, battler);

    if ((battleCtx->sideConditionsMask[side] & mask) == FALSE) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfLoadedLessThan(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int val = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    if (AI_CONTEXT.calcTemp < val) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfLoadedGreaterThan(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int val = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    if (AI_CONTEXT.calcTemp > val) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfLoadedEqualTo(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int val = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    if (AI_CONTEXT.calcTemp == val) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfLoadedNotEqualTo(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int val = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    if (AI_CONTEXT.calcTemp != val) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfLoadedMask(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int mask = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    if (AI_CONTEXT.calcTemp & mask) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfLoadedNotMask(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int mask = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    if ((AI_CONTEXT.calcTemp & mask) == FALSE) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfMoveEqualTo(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int val = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    if (AI_CONTEXT.move == val) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfMoveNotEqualTo(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int val = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    if (AI_CONTEXT.move != val) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfLoadedInTable(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int ofs = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    int val;

    while ((val = AIScript_ReadOffset(battleCtx, ofs)) != 0xFFFFFFFF) {
        if (AI_CONTEXT.calcTemp == val) {
            AIScript_Iter(battleCtx, jump);
            break;
        }

        ofs++;
    }
}

static void AICmd_IfLoadedNotInTable(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int ofs = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    int val;

    while ((val = AIScript_ReadOffset(battleCtx, ofs)) != 0xFFFFFFFF) {
        if (AI_CONTEXT.calcTemp == val) {
            return;
        }

        ofs++;
    }

    AIScript_Iter(battleCtx, jump);
}

static void AICmd_IfAttackerHasDamagingMoves(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);
    int jump = AIScript_Read(battleCtx);

    int i;
    for (i = 0; i < LEARNED_MOVES_MAX; i++) {
        if (battleCtx->battleMons[AI_CONTEXT.attacker].moves[i] != MOVE_NONE
            && MOVE_DATA(battleCtx->battleMons[AI_CONTEXT.attacker].moves[i]).power) {
            break;
        }
    }

    if (i < LEARNED_MOVES_MAX) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfAttackerHasNoDamagingMoves(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);
    int jump = AIScript_Read(battleCtx);

    int i;
    for (i = 0; i < LEARNED_MOVES_MAX; i++) {
        if (battleCtx->battleMons[AI_CONTEXT.attacker].moves[i] != MOVE_NONE
            && MOVE_DATA(battleCtx->battleMons[AI_CONTEXT.attacker].moves[i]).power) {
            break;
        }
    }

    if (i == LEARNED_MOVES_MAX) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_LoadTurnCount(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);
    AI_CONTEXT.calcTemp = battleCtx->totalTurns;
}

/**
 * @brief The type the AI script reads for a move.
 *
 * Oxide, vanilla fix (Ian, 2026-09-22): the script read every move's listed
 * type, so Weather Ball in weather read as Normal and, for one, a rain Weather
 * Ball into Water Absorb was not refused. Weather Ball now reads the type the
 * weather gives it, as TrainerAI_MoveType works it out (only the field's
 * weather matters for it, so the battler passed does not). Every other move
 * keeps its listed type, as in vanilla.
 */
static int AI_ScriptMoveType(BattleSystem *battleSys, BattleContext *battleCtx, u16 move)
{
    if (move == MOVE_WEATHER_BALL) {
        return TrainerAI_MoveType(battleSys, battleCtx, AI_CONTEXT.attacker, move);
    }

    return MOVE_DATA(move).type;
}

static void AICmd_LoadTypeFrom(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int param = AIScript_Read(battleCtx);
    int partner;

    switch (param) {
    case LOAD_ATTACKER_TYPE_1:
        AI_CONTEXT.calcTemp = BattleMon_Get(battleCtx, AI_CONTEXT.attacker, BATTLEMON_TYPE_1, NULL);
        break;

    case LOAD_DEFENDER_TYPE_1:
        AI_CONTEXT.calcTemp = BattleMon_Get(battleCtx, AI_CONTEXT.defender, BATTLEMON_TYPE_1, NULL);
        break;

    case LOAD_ATTACKER_TYPE_2:
        AI_CONTEXT.calcTemp = BattleMon_Get(battleCtx, AI_CONTEXT.attacker, BATTLEMON_TYPE_2, NULL);
        break;

    case LOAD_DEFENDER_TYPE_2:
        AI_CONTEXT.calcTemp = BattleMon_Get(battleCtx, AI_CONTEXT.defender, BATTLEMON_TYPE_2, NULL);
        break;

    case LOAD_MOVE_TYPE:
        AI_CONTEXT.calcTemp = AI_ScriptMoveType(battleSys, battleCtx, AI_CONTEXT.move);
        break;

    case LOAD_ATTACKER_PARTNER_TYPE_1:
        partner = BattleSystem_GetPartner(battleSys, AI_CONTEXT.attacker);
        AI_CONTEXT.calcTemp = BattleMon_Get(battleCtx, partner, BATTLEMON_TYPE_1, NULL);
        break;

    case LOAD_DEFENDER_PARTNER_TYPE_1:
        partner = BattleSystem_GetPartner(battleSys, AI_CONTEXT.defender);
        AI_CONTEXT.calcTemp = BattleMon_Get(battleCtx, partner, BATTLEMON_TYPE_1, NULL);
        break;

    case LOAD_ATTACKER_PARTNER_TYPE_2:
        partner = BattleSystem_GetPartner(battleSys, AI_CONTEXT.attacker);
        AI_CONTEXT.calcTemp = BattleMon_Get(battleCtx, partner, BATTLEMON_TYPE_2, NULL);
        break;

    case LOAD_DEFENDER_PARTNER_TYPE_2:
        partner = BattleSystem_GetPartner(battleSys, AI_CONTEXT.defender);
        AI_CONTEXT.calcTemp = BattleMon_Get(battleCtx, partner, BATTLEMON_TYPE_1, NULL);
        break;

    default:
        GF_ASSERT(FALSE);
        break;
    }
}

static void AICmd_FlagBattlerIsType(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int type = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    if (MON_HAS_TYPE(battler, type)) {
        AI_CONTEXT.calcTemp = TRUE;
    } else {
        AI_CONTEXT.calcTemp = FALSE;
    }
}

static void AICmd_LoadMovePower(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);
    AI_CONTEXT.calcTemp = MOVE_DATA(AI_CONTEXT.move).power;
}

static void AICmd_FlagMoveDamageScore(BattleSystem *battleSys, BattleContext *battleCtx)
{
    int i = 0, noCalcIdx, altPowerIdx;
    s32 moveDamage[LEARNED_MOVES_MAX];
    BOOL varyDamage;
    u8 ivs[STAT_MAX];

    AIScript_Iter(battleCtx, 1);

    varyDamage = AIScript_Read(battleCtx);

    for (noCalcIdx = 0; sNoDamageCalcMoveEffects[noCalcIdx] != 0xFFFF; noCalcIdx++) {
        if (MOVE_DATA(AI_CONTEXT.move).effect == sNoDamageCalcMoveEffects[noCalcIdx]) {
            break;
        }
    }

    for (altPowerIdx = 0; sAltPowerMoveEffects[altPowerIdx] != 0xFFFF; altPowerIdx++) {
        if (MOVE_DATA(AI_CONTEXT.move).effect == sAltPowerMoveEffects[altPowerIdx]) {
            break;
        }
    }

    if (sAltPowerMoveEffects[altPowerIdx] != 0xFFFF
        || AI_IsComputedPowerHit(AI_CONTEXT.move) // Oxide
        || (MOVE_DATA(AI_CONTEXT.move).power > 1 && sNoDamageCalcMoveEffects[noCalcIdx] == 0xFFFF)) {
        for (i = 0; i < STAT_MAX; i++) {
            ivs[i] = BattleMon_Get(battleCtx, AI_CONTEXT.attacker, BATTLEMON_HP_IV + i, NULL);
        }

        TrainerAI_CalcAllDamage(battleSys,
            battleCtx,
            AI_CONTEXT.attacker,
            battleCtx->battleMons[AI_CONTEXT.attacker].moves,
            moveDamage,
            battleCtx->battleMons[AI_CONTEXT.attacker].heldItem,
            ivs,
            Battler_Ability(battleCtx, AI_CONTEXT.attacker),
            battleCtx->battleMons[AI_CONTEXT.attacker].moveEffectsData.embargoTurns,
            varyDamage);

        for (i = 0; i < LEARNED_MOVES_MAX; i++) {
            if (moveDamage[i] > moveDamage[AI_CONTEXT.moveSlot]) {
                break;
            }
        }

        if (i == LEARNED_MOVES_MAX) {
            AI_CONTEXT.calcTemp = AI_MOVE_IS_HIGHEST_DAMAGE;
        } else {
            AI_CONTEXT.calcTemp = AI_NOT_HIGHEST_DAMAGE;
        }
    } else {
        AI_CONTEXT.calcTemp = AI_NO_COMPARISON_MADE;
    }
}

static void AICmd_LoadBattlerPreviousMove(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    AI_CONTEXT.calcTemp = battleCtx->movePrevByBattler[battler];
}

static void AICmd_IfTempEqualTo(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int val = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    if (val == AI_CONTEXT.calcTemp) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfTempNotEqualTo(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int val = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    if (val != AI_CONTEXT.calcTemp) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfSpeedCompareEqualTo(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int val = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    if (BattleSystem_CompareBattlerSpeed(battleSys, battleCtx, AI_CONTEXT.attacker, AI_CONTEXT.defender, TRUE) == val) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfSpeedCompareNotEqualTo(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int val = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    if (BattleSystem_CompareBattlerSpeed(battleSys, battleCtx, AI_CONTEXT.attacker, AI_CONTEXT.defender, TRUE) != val) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_CountAlivePartyBattlers(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);

    AI_CONTEXT.calcTemp = 0;

    u8 battler = AIScript_Battler(battleCtx, inBattler);
    Party *party = BattleSystem_GetParty(battleSys, battler);
    u8 battlerSlot, partnerSlot;

    if (battleSys->battleType & BATTLE_TYPE_DOUBLES) {
        battlerSlot = battleCtx->selectedPartySlot[battler];
        partnerSlot = battleCtx->selectedPartySlot[BattleSystem_GetPartner(battleSys, battler)];
    } else {
        battlerSlot = partnerSlot = battleCtx->selectedPartySlot[battler];
    }

    for (int i = 0; i < BattleSystem_GetPartyCount(battleSys, battler); i++) {
        Pokemon *mon = Party_GetPokemonBySlotIndex(party, i);

        if (i != battlerSlot
            && i != partnerSlot
            && Pokemon_GetValue(mon, MON_DATA_HP, NULL) != 0
            && Pokemon_GetValue(mon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_NONE
            && Pokemon_GetValue(mon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_EGG) {
            AI_CONTEXT.calcTemp++;
        }
    }
}

static void AICmd_LoadCurrentMove(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);
    AI_CONTEXT.calcTemp = AI_CONTEXT.move;
}

static void AICmd_LoadCurrentMoveEffect(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);
    AI_CONTEXT.calcTemp = MOVE_DATA(AI_CONTEXT.move).effect;
}

static void AICmd_LoadBattlerAbility(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    // Oxide: Neutralizing Gas suppresses an ability as Gastro Acid does, and
    // announces itself, so the AI knows it is out.
    if ((battleCtx->battleMons[battler].moveEffectsMask & MOVE_EFFECT_ABILITY_SUPPRESSED)
        || BattleSystem_NeutralizingGasSuppresses(battleCtx, battleCtx->battleMons[battler].ability)) {
        AI_CONTEXT.calcTemp = ABILITY_NONE;
    } else if (AI_CONTEXT.attacker != battler && inBattler != AI_BATTLER_ATTACKER_PARTNER) {
        // If we already know an opponent's ability, load that ability
        if (AI_CONTEXT.battlerAbilities[battler]) {
            AI_CONTEXT.calcTemp = AI_CONTEXT.battlerAbilities[battler];
        } else {
            // If the opponent has an ability that traps us, we should already know about it (because it self-announces)
            if (battleCtx->battleMons[battler].ability == ABILITY_SHADOW_TAG
                || battleCtx->battleMons[battler].ability == ABILITY_MAGNET_PULL
                || battleCtx->battleMons[battler].ability == ABILITY_ARENA_TRAP) {
                AI_CONTEXT.calcTemp = battleCtx->battleMons[battler].ability;
            } else {
                // Try to guess the opponent's ability (flip a coin)
                int ability1 = SpeciesData_GetSpeciesValue(battleCtx->battleMons[battler].species, SPECIES_DATA_ABILITY_1);
                int ability2 = SpeciesData_GetSpeciesValue(battleCtx->battleMons[battler].species, SPECIES_DATA_ABILITY_2);

                if (ability1 && ability2) {
                    if (BattleSystem_RandNext(battleSys) & 1) {
                        AI_CONTEXT.calcTemp = ability1;
                    } else {
                        AI_CONTEXT.calcTemp = ability2;
                    }
                } else if (ability1) {
                    AI_CONTEXT.calcTemp = ability1;
                } else {
                    AI_CONTEXT.calcTemp = ability2;
                }
            }
        }
    } else {
        AI_CONTEXT.calcTemp = battleCtx->battleMons[battler].ability;
    }
}

static void AICmd_CheckBattlerAbility(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int expected = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);
    int tmpAbility;

    if ((battleCtx->battleMons[battler].moveEffectsMask & MOVE_EFFECT_ABILITY_SUPPRESSED)
        || BattleSystem_NeutralizingGasSuppresses(battleCtx, battleCtx->battleMons[battler].ability)) { // Oxide
        tmpAbility = ABILITY_NONE;
    } else if (inBattler == AI_BATTLER_DEFENDER || inBattler == AI_BATTLER_DEFENDER_PARTNER) {
        // If we already know an opponent's ability, load that ability
        if (AI_CONTEXT.battlerAbilities[battler]) {
            tmpAbility = AI_CONTEXT.battlerAbilities[battler];
            AI_CONTEXT.calcTemp = AI_CONTEXT.battlerAbilities[battler];
        } else {
            // If the opponent has an ability that traps us, we should already know about it (because it self-announces)
            if (battleCtx->battleMons[battler].ability == ABILITY_SHADOW_TAG
                || battleCtx->battleMons[battler].ability == ABILITY_MAGNET_PULL
                || battleCtx->battleMons[battler].ability == ABILITY_ARENA_TRAP) {
                tmpAbility = battleCtx->battleMons[battler].ability;
            } else {
                // Try to guess the opponent's ability (flip a coin)
                int ability1 = SpeciesData_GetSpeciesValue(battleCtx->battleMons[battler].species, SPECIES_DATA_ABILITY_1);
                int ability2 = SpeciesData_GetSpeciesValue(battleCtx->battleMons[battler].species, SPECIES_DATA_ABILITY_2);

                if (ability1 && ability2) {
                    // If the opponent has two abilities, but neither are the expected one,
                    // prefer ability 1 for the final check
                    if (ability1 != expected && ability2 != expected) {
                        tmpAbility = ability1;
                        // Otherwise, pretend that we don't know about it
                    } else {
                        tmpAbility = ABILITY_NONE;
                    }
                } else if (ability1) {
                    tmpAbility = ability1;
                } else {
                    tmpAbility = ability2;
                }
            }
        }
    } else {
        tmpAbility = battleCtx->battleMons[battler].ability;
    }

    if (tmpAbility == ABILITY_NONE) {
        AI_CONTEXT.calcTemp = AI_UNKNOWN;
    } else if (tmpAbility == expected) {
        AI_CONTEXT.calcTemp = AI_HAVE;
    } else {
        AI_CONTEXT.calcTemp = AI_NOT_HAVE;
    }
}

static void AICmd_CalcMaxEffectiveness(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    AI_CONTEXT.calcTemp = TYPE_MULTI_IMMUNE;

    for (int i = 0; i < LEARNED_MOVES_MAX; i++) {
        u32 damage = TYPE_MULTI_BASE_DAMAGE;
        u32 effectiveness = 0;
        u16 move = battleCtx->battleMons[AI_CONTEXT.attacker].moves[i];
        int moveType = TrainerAI_MoveType(battleSys, battleCtx, AI_CONTEXT.attacker, move);

        if (move) {
            damage = BattleSystem_ApplyTypeChart(battleSys,
                battleCtx,
                move,
                moveType,
                AI_CONTEXT.attacker,
                AI_CONTEXT.defender,
                damage,
                &effectiveness);

            if (damage == TYPE_MULTI_STAB_DAMAGE * 2) {
                damage = TYPE_MULTI_DOUBLE_DAMAGE;
            } else if (damage == TYPE_MULTI_STAB_DAMAGE * 4) {
                damage = TYPE_MULTI_QUADRUPLE_DAMAGE;
            } else if (damage == TYPE_MULTI_STAB_DAMAGE / 2) {
                damage = TYPE_MULTI_HALF_DAMAGE;
            } else if (damage == TYPE_MULTI_STAB_DAMAGE / 4) {
                damage = TYPE_MULTI_QUARTER_DAMAGE;
            }

            if (effectiveness & MOVE_STATUS_IMMUNE) {
                damage = TYPE_MULTI_IMMUNE;
            }

            if (AI_CONTEXT.calcTemp < damage) {
                AI_CONTEXT.calcTemp = damage;
            }
        }
    }
}

static void AICmd_IfMoveEffectivenessEquals(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int expected = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u32 damage = TYPE_MULTI_BASE_DAMAGE;
    u32 effectiveness = 0;

    damage = BattleSystem_ApplyTypeChart(battleSys,
        battleCtx,
        AI_CONTEXT.move,
        TrainerAI_MoveType(battleSys, battleCtx, AI_CONTEXT.attacker, AI_CONTEXT.move),
        AI_CONTEXT.attacker,
        AI_CONTEXT.defender,
        damage,
        &effectiveness);

    if (damage == TYPE_MULTI_STAB_DAMAGE * 2) {
        damage = TYPE_MULTI_DOUBLE_DAMAGE;
    } else if (damage == TYPE_MULTI_STAB_DAMAGE * 4) {
        damage = TYPE_MULTI_QUADRUPLE_DAMAGE;
    } else if (damage == TYPE_MULTI_STAB_DAMAGE / 2) {
        damage = TYPE_MULTI_HALF_DAMAGE;
    } else if (damage == TYPE_MULTI_STAB_DAMAGE / 4) {
        damage = TYPE_MULTI_QUARTER_DAMAGE;
    }

    if (effectiveness & MOVE_STATUS_IMMUNE) {
        damage = TYPE_MULTI_IMMUNE;
    }

    if (damage == expected) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfPartyMemberStatus(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    Party *party; // this must be declared first to match
    int inBattler = AIScript_Read(battleCtx);
    u32 statusMask = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    u8 slot1, slot2;
    if (battleSys->battleType & BATTLE_TYPE_DOUBLES) {
        slot1 = battleCtx->selectedPartySlot[battler];
        slot2 = battleCtx->selectedPartySlot[BattleSystem_GetPartner(battleSys, battler)];
    } else {
        slot1 = slot2 = battleCtx->selectedPartySlot[battler];
    }

    party = BattleSystem_GetParty(battleSys, battler);
    for (int i = 0; i < BattleSystem_GetPartyCount(battleSys, battler); i++) {
        Pokemon *mon = Party_GetPokemonBySlotIndex(party, i);

        if (i != slot1 && i != slot2
            && Pokemon_GetValue(mon, MON_DATA_HP, NULL) != 0
            && Pokemon_GetValue(mon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_NONE
            && Pokemon_GetValue(mon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_EGG
            && (Pokemon_GetValue(mon, MON_DATA_STATUS, NULL) & statusMask)) {
            AIScript_Iter(battleCtx, jump);
            return;
        }
    }
}

static void AICmd_IfPartyMemberNotStatus(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    Party *party; // this must be declared first to match
    int inBattler = AIScript_Read(battleCtx);
    u32 statusMask = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    u8 slot1, slot2;
    if (battleSys->battleType & BATTLE_TYPE_DOUBLES) {
        slot1 = battleCtx->selectedPartySlot[battler];
        slot2 = battleCtx->selectedPartySlot[BattleSystem_GetPartner(battleSys, battler)];
    } else {
        slot1 = slot2 = battleCtx->selectedPartySlot[battler];
    }

    party = BattleSystem_GetParty(battleSys, battler);
    for (int i = 0; i < BattleSystem_GetPartyCount(battleSys, battler); i++) {
        Pokemon *mon = Party_GetPokemonBySlotIndex(party, i);

        if (i != slot1 && i != slot2
            && Pokemon_GetValue(mon, MON_DATA_HP, NULL) != 0
            && Pokemon_GetValue(mon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_NONE
            && Pokemon_GetValue(mon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_EGG
            && (Pokemon_GetValue(mon, MON_DATA_STATUS, NULL) & statusMask) == FALSE) {
            AIScript_Iter(battleCtx, jump);
            return;
        }
    }
}

static void AICmd_LoadCurrentWeather(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    AI_CONTEXT.calcTemp = AI_WEATHER_CLEAR;

    if (WEATHER_IS_RAIN) {
        AI_CONTEXT.calcTemp = AI_WEATHER_RAINING;
    }

    if (WEATHER_IS_SAND) {
        AI_CONTEXT.calcTemp = AI_WEATHER_SANDSTORM;
    }

    if (WEATHER_IS_SUN) {
        AI_CONTEXT.calcTemp = AI_WEATHER_SUNNY;
    }

    if (WEATHER_IS_HAIL) {
        AI_CONTEXT.calcTemp = AI_WEATHER_HAILING;
    }

    if (WEATHER_IS_FOG) {
        AI_CONTEXT.calcTemp = AI_WEATHER_DEEP_FOG;
    }
}

static void AICmd_IfCurrentMoveEffectEqualTo(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int expected = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    if (MOVE_DATA(AI_CONTEXT.move).effect == expected) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfCurrentMoveEffectNotEqualTo(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int expected = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    if (MOVE_DATA(AI_CONTEXT.move).effect != expected) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfStatStageLessThan(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int stat = AIScript_Read(battleCtx);
    int val = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    if (battleCtx->battleMons[battler].statBoosts[stat] < val) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfStatStageGreaterThan(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int stat = AIScript_Read(battleCtx);
    int val = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    if (battleCtx->battleMons[battler].statBoosts[stat] > val) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfStatStageEqualTo(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int stat = AIScript_Read(battleCtx);
    int val = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    if (battleCtx->battleMons[battler].statBoosts[stat] == val) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfStatStageNotEqualTo(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int stat = AIScript_Read(battleCtx);
    int val = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    if (battleCtx->battleMons[battler].statBoosts[stat] != val) {
        AIScript_Iter(battleCtx, jump);
    }
}

/**
 * @brief Oxide: cap a damage estimate at what the defender can take, when
 * Sturdy will leave it on 1 HP.
 *
 * Sturdy now survives any hit from full HP (the staples rulings), unless Mold
 * Breaker ignores it, so a hit the estimate says would knock out a Sturdy
 * Pokemon at full HP does not. The defender's own ability is read, as the
 * AI's other C checks read it.
 *
 * @param battleCtx
 * @param damage    The estimate
 * @return The estimate, or the defender's HP less 1
 */
static u32 AI_SturdySurvives(BattleContext *battleCtx, u32 damage)
{
    BattleMon *defender = &battleCtx->battleMons[AI_CONTEXT.defender];

    if (defender->curHP == defender->maxHP
        && damage >= defender->curHP
        && Battler_IgnorableAbility(battleCtx, AI_CONTEXT.attacker, AI_CONTEXT.defender, ABILITY_STURDY) == TRUE) {
        return defender->curHP - 1;
    }

    return damage;
}

static void AICmd_IfCurrentMoveKills(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    BOOL useDamageRoll = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    int roll;
    if (useDamageRoll == TRUE) {
        roll = AI_CONTEXT.moveDamageRolls[AI_CONTEXT.moveSlot];
    } else {
        roll = 100;
    }

    int noCalcIdx;
    for (noCalcIdx = 0; sNoDamageCalcMoveEffects[noCalcIdx] != 0xFFFF; noCalcIdx++) {
        if (MOVE_DATA(AI_CONTEXT.move).effect == sNoDamageCalcMoveEffects[noCalcIdx]) {
            break;
        }
    }

    int altPowerIdx;
    for (altPowerIdx = 0; sAltPowerMoveEffects[altPowerIdx] != 0xFFFF; altPowerIdx++) {
        if (MOVE_DATA(AI_CONTEXT.move).effect == sAltPowerMoveEffects[altPowerIdx]) {
            break;
        }
    }

    if (sAltPowerMoveEffects[altPowerIdx] != 0xFFFF
        || AI_IsComputedPowerHit(AI_CONTEXT.move) // Oxide
        || (MOVE_DATA(AI_CONTEXT.move).power > 1 && sNoDamageCalcMoveEffects[noCalcIdx] == 0xFFFF)) {
        u8 ivs[STAT_MAX];
        for (int stat = STAT_HP; stat < STAT_MAX; stat++) {
            ivs[stat] = BattleMon_Get(battleCtx, AI_CONTEXT.attacker, BATTLEMON_HP_IV + stat, NULL);
        }

        u32 damage = TrainerAI_CalcDamage(battleSys,
            battleCtx,
            AI_CONTEXT.move,
            battleCtx->battleMons[AI_CONTEXT.attacker].heldItem,
            ivs,
            AI_CONTEXT.attacker,
            Battler_Ability(battleCtx, AI_CONTEXT.attacker),
            battleCtx->battleMons[AI_CONTEXT.attacker].moveEffectsData.embargoTurns,
            roll);

        damage = AI_SturdySurvives(battleCtx, damage); // Oxide

        if (battleCtx->battleMons[AI_CONTEXT.defender].curHP <= damage) {
            AIScript_Iter(battleCtx, jump);
        }
    }
}

static void AICmd_IfCurrentMoveDoesNotKill(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    BOOL useDamageRoll = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    int roll;
    if (useDamageRoll == TRUE) {
        roll = AI_CONTEXT.moveDamageRolls[AI_CONTEXT.moveSlot];
    } else {
        roll = 100;
    }

    int noCalcIdx;
    for (noCalcIdx = 0; sNoDamageCalcMoveEffects[noCalcIdx] != 0xFFFF; noCalcIdx++) {
        if (MOVE_DATA(AI_CONTEXT.move).effect == sNoDamageCalcMoveEffects[noCalcIdx]) {
            break;
        }
    }

    int altPowerIdx;
    for (altPowerIdx = 0; sAltPowerMoveEffects[altPowerIdx] != 0xFFFF; altPowerIdx++) {
        if (MOVE_DATA(AI_CONTEXT.move).effect == sAltPowerMoveEffects[altPowerIdx]) {
            break;
        }
    }

    if (sAltPowerMoveEffects[altPowerIdx] != 0xFFFF
        || AI_IsComputedPowerHit(AI_CONTEXT.move) // Oxide
        || (MOVE_DATA(AI_CONTEXT.move).power > 1 && sNoDamageCalcMoveEffects[noCalcIdx] == 0xFFFF)) {
        u8 ivs[STAT_MAX];
        for (int stat = STAT_HP; stat < STAT_MAX; stat++) {
            ivs[stat] = BattleMon_Get(battleCtx, AI_CONTEXT.attacker, BATTLEMON_HP_IV + stat, NULL);
        }

        u32 damage = TrainerAI_CalcDamage(battleSys,
            battleCtx,
            AI_CONTEXT.move,
            battleCtx->battleMons[AI_CONTEXT.attacker].heldItem,
            ivs,
            AI_CONTEXT.attacker,
            Battler_Ability(battleCtx, AI_CONTEXT.attacker),
            battleCtx->battleMons[AI_CONTEXT.attacker].moveEffectsData.embargoTurns,
            roll);

        damage = AI_SturdySurvives(battleCtx, damage); // Oxide

        if (battleCtx->battleMons[AI_CONTEXT.defender].curHP > damage) {
            AIScript_Iter(battleCtx, jump);
        }
    }
}

static void AICmd_IfMoveKnown(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int move = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);
    int i;

    switch (inBattler) {
    case AI_BATTLER_ATTACKER:
        for (i = 0; i < LEARNED_MOVES_MAX; i++) {
            if (battleCtx->battleMons[battler].moves[i] == move) {
                break;
            }
        }

        if (i < LEARNED_MOVES_MAX) {
            AIScript_Iter(battleCtx, jump);
        }
        break;

    case AI_BATTLER_ATTACKER_PARTNER:
        if (battleCtx->battleMons[battler].curHP == 0) {
            break;
        }

        for (i = 0; i < LEARNED_MOVES_MAX; i++) {
            if (battleCtx->battleMons[battler].moves[i] == move) {
                break;
            }
        }

        if (i < LEARNED_MOVES_MAX) {
            AIScript_Iter(battleCtx, jump);
        }
        break;

    case AI_BATTLER_DEFENDER:
        for (i = 0; i < LEARNED_MOVES_MAX; i++) {
            if (AI_CONTEXT.battlerMoves[battler][i] == move) {
                break;
            }
        }

        if (i < LEARNED_MOVES_MAX) {
            AIScript_Iter(battleCtx, jump);
        }
        break;

    default:
        break;
    }
}

static void AICmd_IfMoveNotKnown(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int move = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);
    int i;

    switch (inBattler) {
    case AI_BATTLER_ATTACKER:
        for (i = 0; i < LEARNED_MOVES_MAX; i++) {
            if (battleCtx->battleMons[battler].moves[i] == move) {
                break;
            }
        }

        if (i == LEARNED_MOVES_MAX) {
            AIScript_Iter(battleCtx, jump);
        }
        break;

    case AI_BATTLER_ATTACKER_PARTNER:
        if (battleCtx->battleMons[battler].curHP == 0) {
            break;
        }

        for (i = 0; i < LEARNED_MOVES_MAX; i++) {
            if (battleCtx->battleMons[battler].moves[i] == move) {
                break;
            }
        }

        if (i == LEARNED_MOVES_MAX) {
            AIScript_Iter(battleCtx, jump);
        }
        break;

    case AI_BATTLER_DEFENDER:
        for (i = 0; i < LEARNED_MOVES_MAX; i++) {
            if (AI_CONTEXT.battlerMoves[battler][i] == move) {
                break;
            }
        }

        if (i == LEARNED_MOVES_MAX) {
            AIScript_Iter(battleCtx, jump);
        }
        break;

    default:
        break;
    }
}

static void AICmd_IfMoveEffectKnown(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int effect = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);
    int i;

    switch (inBattler) {
    case AI_BATTLER_ATTACKER:
        for (i = 0; i < LEARNED_MOVES_MAX; i++) {
            if (battleCtx->battleMons[battler].moves[i]
                && MOVE_DATA(battleCtx->battleMons[battler].moves[i]).effect == effect) {
                break;
            }
        }

        if (i < LEARNED_MOVES_MAX) {
            AIScript_Iter(battleCtx, jump);
        }
        break;

    case AI_BATTLER_DEFENDER:
        for (i = 0; i < LEARNED_MOVES_MAX; i++) {
            if (AI_CONTEXT.battlerMoves[battler][i]
                && MOVE_DATA(AI_CONTEXT.battlerMoves[battler][i]).effect == effect) {
                break;
            }
        }

        if (i < LEARNED_MOVES_MAX) {
            AIScript_Iter(battleCtx, jump);
        }
        break;

    default:
        break;
    }
}

static void AICmd_IfMoveEffectNotKnown(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int effect = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);
    int i;

    switch (inBattler) {
    case AI_BATTLER_ATTACKER:
        for (i = 0; i < LEARNED_MOVES_MAX; i++) {
            if (battleCtx->battleMons[battler].moves[i]
                && MOVE_DATA(battleCtx->battleMons[battler].moves[i]).effect == effect) {
                break;
            }
        }

        if (i == LEARNED_MOVES_MAX) {
            AIScript_Iter(battleCtx, jump);
        }
        break;

    case AI_BATTLER_DEFENDER:
        for (i = 0; i < LEARNED_MOVES_MAX; i++) {
            if (AI_CONTEXT.battlerMoves[battler][i]
                && MOVE_DATA(AI_CONTEXT.battlerMoves[battler][i]).effect == effect) {
                break;
            }
        }

        if (i == LEARNED_MOVES_MAX) {
            AIScript_Iter(battleCtx, jump);
        }
        break;

    default:
        break;
    }
}

static void AICmd_IfBattlerUnderEffect(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int check = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    switch (check) {
    case CHECK_DISABLE:
        if (battleCtx->battleMons[battler].moveEffectsData.disabledTurns) {
            AIScript_Iter(battleCtx, jump);
        }
        break;

    case CHECK_ENCORE:
        if (battleCtx->battleMons[battler].moveEffectsData.encoredTurns) {
            AIScript_Iter(battleCtx, jump);
        }
        break;

    // Oxide: for Expert_SaltCure, which gives nothing for salting a battler
    // already salted.
    case CHECK_SALT_CURE:
        if (battleCtx->battleMons[battler].oxideFlags & OXIDE_MON_FLAG_SALT_CURED) {
            AIScript_Iter(battleCtx, jump);
        }
        break;

    default:
        break;
    }
}

static void AICmd_IfCurrentMoveMatchesEffect(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int check = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    switch (check) {
    case CHECK_DISABLE:
        if (battleCtx->battleMons[AI_CONTEXT.attacker].moveEffectsData.disabledMove == AI_CONTEXT.move) {
            AIScript_Iter(battleCtx, jump);
        }
        break;

    case CHECK_ENCORE:
        if (battleCtx->battleMons[AI_CONTEXT.attacker].moveEffectsData.encoredMove == AI_CONTEXT.move) {
            AIScript_Iter(battleCtx, jump);
        }
        break;

    default:
        break;
    }
}

static void AICmd_Escape(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);
    AI_CONTEXT.stateFlags |= (AI_STATUS_FLAG_DONE | AI_STATUS_FLAG_ESCAPE | AI_STATUS_FLAG_BREAK);
}

static void AICmd_Dummy3E(BattleSystem *battleSys, BattleContext *battleCtx)
{
    return;
}

static void AICmd_Dummy3F(BattleSystem *battleSys, BattleContext *battleCtx)
{
    return;
}

static void AICmd_LoadHeldItem(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    AI_CONTEXT.calcTemp = battleCtx->battleMons[battler].heldItem;
}

static void AICmd_LoadHeldItemEffect(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    if (AI_CONTEXT.attacker != battler) {
        AI_CONTEXT.calcTemp = BattleSystem_GetItemData(battleCtx, AI_CONTEXT.battlerHeldItems[battler], ITEM_PARAM_HOLD_EFFECT);
    } else {
        AI_CONTEXT.calcTemp = BattleSystem_GetItemData(battleCtx, battleCtx->battleMons[battler].heldItem, ITEM_PARAM_HOLD_EFFECT);
    }
}

static void AICmd_IfHeldItemEqualTo(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int expected = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);
    u16 heldItem;

    if ((battler & 1) == (AI_CONTEXT.attacker & 1)) {
        heldItem = battleCtx->battleMons[battler].heldItem;
    } else {
        heldItem = AI_CONTEXT.battlerHeldItems[battler];
    }

    if (heldItem == expected) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfFieldConditionsMask(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    u32 mask = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    if (battleCtx->fieldConditionsMask & mask) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_LoadSpikesLayers(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    u32 sideCondition = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);
    u8 side = BattleSystem_GetBattlerSide(battleSys, battler);

    switch (sideCondition) {
    case SIDE_CONDITION_SPIKES:
        AI_CONTEXT.calcTemp = battleCtx->sideConditions[side].spikesLayers;
        break;

    case SIDE_CONDITION_TOXIC_SPIKES:
        AI_CONTEXT.calcTemp = battleCtx->sideConditions[side].toxicSpikesLayers;
        break;
    }
}

static void AICmd_IfAnyPartyMemberIsWounded(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    for (int i = 0; i < BattleSystem_GetPartyCount(battleSys, battler); i++) {
        Pokemon *mon = BattleSystem_GetPartyPokemon(battleSys, battler, i);

        if (i != battleCtx->selectedPartySlot[battler]
            && Pokemon_GetValue(mon, MON_DATA_HP, NULL) != Pokemon_GetValue(mon, MON_DATA_MAX_HP, NULL)) {
            AIScript_Iter(battleCtx, jump);
            break;
        }
    }
}

static void AICmd_IfAnyPartyMemberUsedPP(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);
    int moveSlot; // must be declared outside of the loop to match

    for (int partySlot = 0; partySlot < BattleSystem_GetPartyCount(battleSys, battler); partySlot++) {
        Pokemon *mon = BattleSystem_GetPartyPokemon(battleSys, battler, partySlot);

        if (partySlot != battleCtx->selectedPartySlot[battler]) {
            for (moveSlot = 0; moveSlot < LEARNED_MOVES_MAX; moveSlot++) {
                if (Pokemon_GetValue(mon, MON_DATA_MOVE1_PP + moveSlot, NULL) != Pokemon_GetValue(mon, MON_DATA_MOVE1_MAX_PP + moveSlot, NULL)) {
                    AIScript_Iter(battleCtx, jump);
                    break;
                }
            }

            if (moveSlot != LEARNED_MOVES_MAX) {
                break;
            }
        }
    }
}

static void AICmd_LoadFlingPower(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    AI_CONTEXT.calcTemp = Battler_ItemFlingPower(battleCtx, battler);
}

static void AICmd_LoadCurrentMovePP(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);
    AI_CONTEXT.calcTemp = battleCtx->battleMons[AI_CONTEXT.attacker].ppCur[AI_CONTEXT.moveSlot];
}

static void AICmd_IfCanUseLastResort(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);
    int numKnownMoves = Battler_CountMoves(battleSys, battleCtx, battler);

    if (battleCtx->battleMons[battler].moveEffectsData.lastResortCount >= (numKnownMoves - 1) && numKnownMoves > 1) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_LoadCurrentMoveClass(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);
    AI_CONTEXT.calcTemp = MOVE_DATA(AI_CONTEXT.move).class;
}

static void AICmd_LoadDefenderLastUsedMoveClass(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);
    AI_CONTEXT.calcTemp = MOVE_DATA(battleCtx->movePrevByBattler[AI_CONTEXT.defender]).class;
}

static void AICmd_LoadBattlerSpeedRank(BattleSystem *battleSys, BattleContext *battleCtx)
{
    // Must declare C89-style to match
    int i, j;
    int speedOrder[4];
    int cmp1, cmp2;
    int maxBattlers;
    int battler;
    int inBattler;

    AIScript_Iter(battleCtx, 1);

    inBattler = AIScript_Read(battleCtx);
    battler = AIScript_Battler(battleCtx, inBattler);
    maxBattlers = BattleSystem_GetMaxBattlers(battleSys);

    for (i = 0; i < maxBattlers; i++) {
        speedOrder[i] = i;
    }

    for (i = 0; i < maxBattlers - 1; i++) {
        for (j = i + 1; j < maxBattlers; j++) {
            cmp1 = speedOrder[i];
            cmp2 = speedOrder[j];

            if (BattleSystem_CompareBattlerSpeed(battleSys, battleCtx, cmp1, cmp2, TRUE)) {
                speedOrder[i] = cmp2;
                speedOrder[j] = cmp1;
            }
        }
    }

    for (i = 0; i < maxBattlers; i++) {
        if (speedOrder[i] == battler) {
            AI_CONTEXT.calcTemp = i;
            break;
        }
    }
}

static void AICmd_LoadBattlerTurnCount(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int battler = AIScript_Battler(battleCtx, inBattler);

    AI_CONTEXT.calcTemp = battleCtx->totalTurns - battleCtx->battleMons[battler].moveEffectsData.fakeOutTurnNumber;
}

static void AICmd_IfPartyMemberDealsMoreDamage(BattleSystem *battleSys, BattleContext *battleCtx)
{
    // Declare C89-style to match
    int i, j;
    BOOL varyDamage;
    int jump;
    int battler;
    s32 activeMonDamage;
    s32 partyMonDamage;
    s32 allDamageVals[LEARNED_MOVES_MAX];
    u16 partyMonMoves[LEARNED_MOVES_MAX];
    u8 ivs[STAT_MAX];
    Pokemon *partyMon;

    AIScript_Iter(battleCtx, 1);

    varyDamage = AIScript_Read(battleCtx);
    jump = AIScript_Read(battleCtx);
    battler = AI_CONTEXT.attacker;

    for (i = 0; i < 6; i++) {
        ivs[i] = BattleMon_Get(battleCtx, battler, BATTLEMON_HP_IV + i, NULL);
    }

    activeMonDamage = TrainerAI_CalcAllDamage(battleSys,
        battleCtx,
        AI_CONTEXT.attacker,
        battleCtx->battleMons[battler].moves,
        allDamageVals,
        battleCtx->battleMons[battler].heldItem,
        ivs,
        Battler_Ability(battleCtx, battler),
        battleCtx->battleMons[battler].moveEffectsData.embargoTurns,
        varyDamage);

    for (i = 0; i < BattleSystem_GetPartyCount(battleSys, battler); i++) {
        if (i != battleCtx->selectedPartySlot[battler]) {
            partyMon = BattleSystem_GetPartyPokemon(battleSys, battler, i);

            if (Pokemon_GetValue(partyMon, MON_DATA_HP, NULL) != 0
                && Pokemon_GetValue(partyMon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_NONE
                && Pokemon_GetValue(partyMon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_EGG) {
                for (j = 0; j < LEARNED_MOVES_MAX; j++) {
                    partyMonMoves[j] = Pokemon_GetValue(partyMon, MON_DATA_MOVE1 + j, NULL);
                }

                for (j = 0; j < STAT_MAX; j++) {
                    ivs[j] = Pokemon_GetValue(partyMon, MON_DATA_HP_IV + j, NULL);
                }

                partyMonDamage = TrainerAI_CalcAllDamage(battleSys,
                    battleCtx,
                    AI_CONTEXT.attacker,
                    partyMonMoves,
                    allDamageVals,
                    Pokemon_GetValue(partyMon, MON_DATA_HELD_ITEM, NULL),
                    ivs,
                    Pokemon_GetValue(partyMon, MON_DATA_ABILITY, NULL),
                    FALSE,
                    varyDamage);

                if (partyMonDamage > activeMonDamage) {
                    AIScript_Iter(battleCtx, jump);
                    break;
                }
            }
        }
    }
}

static void AICmd_IfHasSuperEffectiveMove(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int jump = AIScript_Read(battleCtx);

    if (AI_HasSuperEffectiveMove(battleSys, battleCtx, AI_CONTEXT.attacker, TRUE) == TRUE) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfBattlerDealsMoreDamage(BattleSystem *battleSys, BattleContext *battleCtx)
{
    int i;
    int inBattler;
    BOOL varyDamage;
    int jump;
    int battler;
    int roll;
    s32 aiDamage;
    s32 battlerDamage;
    s32 damageVals[LEARNED_MOVES_MAX];
    u8 ivs[STAT_MAX];

    AIScript_Iter(battleCtx, 1);

    inBattler = AIScript_Read(battleCtx);
    varyDamage = AIScript_Read(battleCtx);
    jump = AIScript_Read(battleCtx);

    for (i = 0; i < STAT_MAX; i++) {
        ivs[i] = BattleMon_Get(battleCtx, AI_CONTEXT.attacker, BATTLEMON_HP_IV + i, NULL);
    }

    aiDamage = TrainerAI_CalcAllDamage(battleSys,
        battleCtx,
        AI_CONTEXT.attacker,
        battleCtx->battleMons[AI_CONTEXT.attacker].moves,
        damageVals,
        battleCtx->battleMons[AI_CONTEXT.attacker].heldItem,
        ivs,
        Battler_Ability(battleCtx, AI_CONTEXT.attacker),
        battleCtx->battleMons[AI_CONTEXT.attacker].moveEffectsData.embargoTurns,
        varyDamage);
    battler = AIScript_Battler(battleCtx, inBattler);

    if (varyDamage == TRUE) {
        roll = AI_CONTEXT.moveDamageRolls[AI_CONTEXT.moveSlot];
    } else {
        roll = 100;
    }

    battlerDamage = TrainerAI_CalcDamage(battleSys,
        battleCtx,
        battleCtx->movePrevByBattler[battler],
        battleCtx->battleMons[battler].heldItem,
        ivs,
        battler,
        Battler_Ability(battleCtx, battler),
        battleCtx->battleMons[battler].moveEffectsData.embargoTurns,
        roll);

    if (battlerDamage > aiDamage) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_SumPositiveStatStages(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int battler = AIScript_Battler(battleCtx, inBattler);

    AI_CONTEXT.calcTemp = 0;

    for (int stat = BATTLE_STAT_HP; stat < BATTLE_STAT_MAX; stat++) {
        if (battleCtx->battleMons[battler].statBoosts[stat] > 6) {
            AI_CONTEXT.calcTemp += battleCtx->battleMons[battler].statBoosts[stat] - 6;
        }
    }
}

static void AICmd_DiffStatStages(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int stat = AIScript_Read(battleCtx);
    int battler = AIScript_Battler(battleCtx, inBattler);

    AI_CONTEXT.calcTemp = battleCtx->battleMons[battler].statBoosts[stat] - battleCtx->battleMons[AI_CONTEXT.attacker].statBoosts[stat];
}

static void AICmd_IfBattlerHasHigherStat(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int stat = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    int battler = AIScript_Battler(battleCtx, inBattler);

    int aiStat, battlerStat;
    TrainerAI_GetStats(battleCtx, battler, &aiStat, &battlerStat, stat);

    if (aiStat < battlerStat) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfBattlerHasLowerStat(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int stat = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    int battler = AIScript_Battler(battleCtx, inBattler);

    int aiStat, battlerStat;
    TrainerAI_GetStats(battleCtx, battler, &aiStat, &battlerStat, stat);

    if (aiStat > battlerStat) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfBattlerHasEqualStat(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int stat = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    int battler = AIScript_Battler(battleCtx, inBattler);

    int aiStat, battlerStat;
    TrainerAI_GetStats(battleCtx, battler, &aiStat, &battlerStat, stat);

    if (aiStat == battlerStat) {
        AIScript_Iter(battleCtx, jump);
    }
}

/**
 * @brief Get the values for a given stat for the AI battler and another given battler.
 *
 * @param battleCtx
 * @param battler   The other battler whose stats will be retrieved.
 * @param buf1      Buffer to hold the stat-value for the AI battler.
 * @param buf2      Buffer to hold the stat-value for the given other battler.
 * @param stat      Which stat value to load.
 */
static void TrainerAI_GetStats(BattleContext *battleCtx, int battler, int *buf1, int *buf2, int stat)
{
    switch (stat) {
    case BATTLE_STAT_HP:
        *buf1 = battleCtx->battleMons[AI_CONTEXT.attacker].curHP;
        *buf2 = battleCtx->battleMons[battler].curHP;
        break;

    case BATTLE_STAT_ATTACK:
        *buf1 = battleCtx->battleMons[AI_CONTEXT.attacker].attack;
        *buf2 = battleCtx->battleMons[battler].attack;
        break;

    case BATTLE_STAT_DEFENSE:
        *buf1 = battleCtx->battleMons[AI_CONTEXT.attacker].defense;
        *buf2 = battleCtx->battleMons[battler].defense;
        break;

    case BATTLE_STAT_SP_ATTACK:
        *buf1 = battleCtx->battleMons[AI_CONTEXT.attacker].spAttack;
        *buf2 = battleCtx->battleMons[battler].spAttack;
        break;

    case BATTLE_STAT_SP_DEFENSE:
        *buf1 = battleCtx->battleMons[AI_CONTEXT.attacker].spDefense;
        *buf2 = battleCtx->battleMons[battler].spDefense;
        break;

    case BATTLE_STAT_SPEED:
        *buf1 = battleCtx->battleMons[AI_CONTEXT.attacker].speed;
        *buf2 = battleCtx->battleMons[battler].speed;
        break;

    default:
        GF_ASSERT(FALSE);
        break;
    }
}

static void AICmd_CheckIfHighestDamageWithPartner(BattleSystem *battleSys, BattleContext *battleCtx)
{
    int i = 0, j, k;
    s32 moveDamage;
    s32 damageVals[LEARNED_MOVES_MAX];
    BOOL varyDamage;
    u8 ivs[STAT_MAX];
    int battler;

    AIScript_Iter(battleCtx, 1);
    varyDamage = AIScript_Read(battleCtx);

    for (j = 0; sNoDamageCalcMoveEffects[j] != 0xFFFF; j++) {
        if (MOVE_DATA(AI_CONTEXT.move).effect == sNoDamageCalcMoveEffects[j]) {
            break;
        }
    }

    for (k = 0; sAltPowerMoveEffects[k] != 0xFFFF; k++) {
        if (MOVE_DATA(AI_CONTEXT.move).effect == sAltPowerMoveEffects[k]) {
            break;
        }
    }

    if (sAltPowerMoveEffects[k] != 0xFFFF
        || AI_IsComputedPowerHit(AI_CONTEXT.move) // Oxide
        || (MOVE_DATA(AI_CONTEXT.move).power > 1 && sNoDamageCalcMoveEffects[j] == 0xFFFF)) {
        battler = AI_CONTEXT.attacker;

        for (j = 0; j < MAX_BATTLERS_PER_SIDE; j++) {
            for (i = STAT_HP; i < STAT_MAX; i++) {
                ivs[i] = BattleMon_Get(battleCtx, battler, BATTLEMON_HP_IV + i, NULL);
            }

            TrainerAI_CalcAllDamage(battleSys,
                battleCtx,
                battler,
                battleCtx->battleMons[battler].moves,
                damageVals,
                battleCtx->battleMons[battler].heldItem,
                ivs,
                Battler_Ability(battleCtx, battler),
                battleCtx->battleMons[battler].moveEffectsData.embargoTurns,
                varyDamage);

            // Update to the partner for the next iteration
            battler = BattleSystem_GetPartner(battleSys, AI_CONTEXT.attacker);

            if (j == 0) {
                moveDamage = damageVals[AI_CONTEXT.moveSlot];
            }

            for (i = 0; i < LEARNED_MOVES_MAX; i++) {
                if (damageVals[i] > moveDamage) {
                    break;
                }
            }

            if (i == LEARNED_MOVES_MAX) {
                AI_CONTEXT.calcTemp = AI_MOVE_IS_HIGHEST_DAMAGE;
            } else {
                AI_CONTEXT.calcTemp = AI_NOT_HIGHEST_DAMAGE;
                break;
            }
        }
    } else {
        AI_CONTEXT.calcTemp = AI_NO_COMPARISON_MADE;
    }
}

static void AICmd_IfBattlerFainted(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    GF_ASSERT(inBattler != AI_BATTLER_ATTACKER);
    GF_ASSERT(inBattler != AI_BATTLER_DEFENDER);

    int battler = AIScript_Battler(battleCtx, inBattler);
    if (battleCtx->battlersSwitchingMask & FlagIndex(battler)) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfBattlerNotFainted(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    GF_ASSERT(inBattler != AI_BATTLER_ATTACKER);
    GF_ASSERT(inBattler != AI_BATTLER_DEFENDER);

    int battler = AIScript_Battler(battleCtx, inBattler);
    if ((battleCtx->battlersSwitchingMask & FlagIndex(battler)) == FALSE) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_LoadGender(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    AI_CONTEXT.calcTemp = battleCtx->battleMons[battler].gender;
}

static void AICmd_LoadIsFirstTurnInBattle(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    if (battleCtx->battleMons[battler].moveEffectsData.fakeOutTurnNumber < battleCtx->totalTurns) {
        AI_CONTEXT.calcTemp = FALSE;
    } else {
        AI_CONTEXT.calcTemp = TRUE;
    }
}

static void AICmd_LoadStockpileCount(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    AI_CONTEXT.calcTemp = battleCtx->battleMons[battler].moveEffectsData.stockpileCount;
}

static void AICmd_LoadBattleType(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);
    AI_CONTEXT.calcTemp = battleSys->battleType;
}

static void AICmd_LoadRecycleItem(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    AI_CONTEXT.calcTemp = battleCtx->recycleItem[battler];
}

static void AICmd_LoadTypeOfLoadedMove(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);
    AI_CONTEXT.calcTemp = AI_ScriptMoveType(battleSys, battleCtx, AI_CONTEXT.calcTemp);
}

static void AICmd_LoadPowerOfLoadedMove(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);
    AI_CONTEXT.calcTemp = MOVE_DATA(AI_CONTEXT.calcTemp).power;
}

static void AICmd_LoadEffectOfLoadedMove(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);
    AI_CONTEXT.calcTemp = MOVE_DATA(AI_CONTEXT.calcTemp).effect;
}

static void AICmd_LoadProtectChain(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    // Oxide: the engine's own test (Move_KeepsProtectRun), so the run the AI
    // sees is the one the battle rolls against: Wide Guard, Quick Guard and
    // the protecting moves element 4 added keep it going too.
    if (Move_KeepsProtectRun(battleCtx, battleCtx->moveProtect[battler]) == FALSE) {
        AI_CONTEXT.calcTemp = 0;
    } else {
        AI_CONTEXT.calcTemp = battleCtx->battleMons[battler].moveEffectsData.protectSuccessTurns;
    }
}

static void AICmd_PushAndGoTo(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);
    int jump = AIScript_Read(battleCtx);
    AIScript_PushCursor(battleSys, battleCtx, jump);
}

static void AICmd_GoTo(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);
    int jump = AIScript_Read(battleCtx);
    AIScript_Iter(battleCtx, jump);
}

static void AICmd_PopOrEnd(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    if (AIScript_PopCursor(battleSys, battleCtx) == TRUE) {
        return;
    }

    AI_CONTEXT.stateFlags |= AI_STATUS_FLAG_DONE;
}

static void AICmd_IfLevel(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int op = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);

    switch (op) {
    case CHECK_HIGHER_THAN_TARGET:
        if (battleCtx->battleMons[AI_CONTEXT.attacker].level > battleCtx->battleMons[AI_CONTEXT.defender].level) {
            AIScript_Iter(battleCtx, jump);
        }
        break;

    case CHECK_LOWER_THAN_TARGET:
        if (battleCtx->battleMons[AI_CONTEXT.attacker].level < battleCtx->battleMons[AI_CONTEXT.defender].level) {
            AIScript_Iter(battleCtx, jump);
        }
        break;

    case CHECK_EQUAL_TO_TARGET:
        if (battleCtx->battleMons[AI_CONTEXT.attacker].level == battleCtx->battleMons[AI_CONTEXT.defender].level) {
            AIScript_Iter(battleCtx, jump);
        }
        break;

    default:
        break;
    }
}

static void AICmd_IfTargetIsTaunted(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);
    int jump = AIScript_Read(battleCtx);

    if (battleCtx->battleMons[AI_CONTEXT.defender].moveEffectsData.tauntedTurns) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfTargetIsNotTaunted(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);
    int jump = AIScript_Read(battleCtx);

    if (battleCtx->battleMons[AI_CONTEXT.defender].moveEffectsData.tauntedTurns == 0) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfTargetIsPartner(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int jump = AIScript_Read(battleCtx);

    if ((AI_CONTEXT.attacker & 1) == (AI_CONTEXT.defender & 1)) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_IfActivatedFlashFire(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    if (battleCtx->battleMons[battler].moveEffectsData.flashFire) {
        AIScript_Iter(battleCtx, jump);
    }
}

static void AICmd_LoadAbility(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    AI_CONTEXT.calcTemp = Battler_Ability(battleCtx, battler);
}

/**
 * @brief Oxide: jump if the move being scored will be used with raised
 * priority at a battler on the other side.
 *
 * Queenly Majesty stops such a move (element 5), as the controller's priority
 * block does: any priority above 0, from the move or from Prankster and the
 * like, and any move not aimed at the user's own side or the whole field.
 *
 * @param battleSys
 * @param battleCtx
 */
static void AICmd_IfMoveHasRaisedPriority(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int jump = AIScript_Read(battleCtx);

    if (Battler_MovePriority(battleCtx, AI_CONTEXT.attacker, AI_CONTEXT.move) > 0
        && (MOVE_DATA(AI_CONTEXT.move).range & (RANGE_USER | RANGE_USER_SIDE | RANGE_FIELD | RANGE_ALLY | RANGE_USER_OR_ALLY)) == FALSE) {
        AIScript_Iter(battleCtx, jump);
    }
}

/**
 * @brief Oxide: jump if Lightning Rod or Storm Drain could draw the move being
 * scored away from its target.
 *
 * The same test as BattleSystem_CheckRedirectionAbilities: a move aimed at one
 * target or a random foe, used without Normalize or Mold Breaker. A spread move
 * such as Muddy Water or Electroweb is never drawn in.
 *
 * @param battleSys
 * @param battleCtx
 */
static void AICmd_IfMoveCanBeDrawnIn(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int jump = AIScript_Read(battleCtx);
    int ability = Battler_Ability(battleCtx, AI_CONTEXT.attacker);

    // Oxide, element 7: an Ability Shield keeps Mold Breaker from ignoring its
    // holder's Lightning Rod or Storm Drain (Battler_DrawsMoveIn), so with Mold
    // Breaker the move can still be drawn in while another battler holds one.
    BOOL shieldedHolder = FALSE;
    for (int i = 0; i < BattleSystem_GetMaxBattlers(battleSys); i++) {
        if (i != AI_CONTEXT.attacker
            && battleCtx->battleMons[i].curHP
            && Battler_HasAbilityShield(battleCtx, i)) {
            shieldedHolder = TRUE;
        }
    }

    if ((MOVE_DATA(AI_CONTEXT.move).range == RANGE_SINGLE_TARGET || MOVE_DATA(AI_CONTEXT.move).range == RANGE_RANDOM_OPPONENT)
        && ability != ABILITY_NORMALIZE
        && (ability != ABILITY_MOLD_BREAKER || shieldedHolder)) {
        AIScript_Iter(battleCtx, jump);
    }
}

/**
 * @brief Oxide: jump if the move being scored is a status move that
 * Prankster raises and the target is a Dark type, which the move then does
 * not affect.
 *
 * The same test as BattleControllerPlayer_PriorityBlock's, for a move aimed
 * at the target: one that works on its user's side, on the whole field or on
 * the foe's side (Spikes and the like) is left alone.
 *
 * @param battleSys
 * @param battleCtx
 */
static void AICmd_IfPranksterBlockedByDark(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int jump = AIScript_Read(battleCtx);
    int range = MOVE_DATA(AI_CONTEXT.move).range;

    if (Battler_Ability(battleCtx, AI_CONTEXT.attacker) == ABILITY_PRANKSTER
        && MOVE_DATA(AI_CONTEXT.move).class == CLASS_STATUS
        && (range & (RANGE_USER | RANGE_USER_SIDE | RANGE_FIELD | RANGE_ALLY | RANGE_USER_OR_ALLY)) == FALSE
        && range != RANGE_OPPONENT_SIDE
        && MON_HAS_TYPE(AI_CONTEXT.defender, TYPE_DARK)) {
        AIScript_Iter(battleCtx, jump);
    }
}

/**
 * @brief Oxide: jump if the move being scored has the given effectiveness on
 * the attacker's own partner.
 *
 * IfMoveEffectivenessEquals's test with the partner in the target's place, for
 * Tag Strategy's check of a spread move that hits the partner too. The type
 * chart counts Levitate, Magnet Rise and Wonder Guard, and the user's Mold
 * Breaker getting past them; the absorbing abilities and Telepathy are left to
 * the script, as the engine leaves them to BattleSystem_TriggerImmunityAbility.
 *
 * @param battleSys
 * @param battleCtx
 */
static void AICmd_IfPartnerEffectivenessEquals(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int expected = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    int partner = BattleSystem_GetPartner(battleSys, AI_CONTEXT.attacker);
    u32 damage = TYPE_MULTI_BASE_DAMAGE;
    u32 effectiveness = 0;

    damage = BattleSystem_ApplyTypeChart(battleSys,
        battleCtx,
        AI_CONTEXT.move,
        TrainerAI_MoveType(battleSys, battleCtx, AI_CONTEXT.attacker, AI_CONTEXT.move),
        AI_CONTEXT.attacker,
        partner,
        damage,
        &effectiveness);

    if (damage == TYPE_MULTI_STAB_DAMAGE * 2) {
        damage = TYPE_MULTI_DOUBLE_DAMAGE;
    } else if (damage == TYPE_MULTI_STAB_DAMAGE * 4) {
        damage = TYPE_MULTI_QUADRUPLE_DAMAGE;
    } else if (damage == TYPE_MULTI_STAB_DAMAGE / 2) {
        damage = TYPE_MULTI_HALF_DAMAGE;
    } else if (damage == TYPE_MULTI_STAB_DAMAGE / 4) {
        damage = TYPE_MULTI_QUARTER_DAMAGE;
    }

    if (effectiveness & MOVE_STATUS_IMMUNE) {
        damage = TYPE_MULTI_IMMUNE;
    }

    if (damage == expected) {
        AIScript_Iter(battleCtx, jump);
    }
}

/**
 * @brief Oxide: jump if the move being scored is one Magic Coat and Magic
 * Bounce turn back on its user.
 *
 * The engine turns a move back when it carries MOVE_FLAG_CAN_MAGIC_COAT and is
 * aimed at the holder (BattleControllerPlayer_MoveStolen). A move that works
 * on its user or its user's side, or on the whole field, is left alone, as
 * IfPranksterBlockedByDark leaves it; one aimed at the foe's side (Spikes and
 * the like) counts, since the engine aims it at a foe.
 *
 * @param battleSys
 * @param battleCtx
 */
static void AICmd_IfMoveCanBeReflected(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int jump = AIScript_Read(battleCtx);
    int range = MOVE_DATA(AI_CONTEXT.move).range;

    if ((MOVE_DATA(AI_CONTEXT.move).flags & MOVE_FLAG_CAN_MAGIC_COAT)
        && (range & (RANGE_USER | RANGE_USER_SIDE | RANGE_FIELD | RANGE_ALLY | RANGE_USER_OR_ALLY)) == FALSE) {
        AIScript_Iter(battleCtx, jump);
    }
}

/**
 * @brief Oxide: jump if the attacker's Mold Breaker ignores the given
 * battler's ability.
 *
 * Mold Breaker ignores an ability unless its holder has an Ability Shield
 * (element 7, as Battler_IgnorableAbility has it), which the script's checks
 * of the target's or partner's ability ask for through this command rather
 * than testing the attacker's ability alone. The attacker's ability is its
 * real one, suppression included, as LoadBattlerAbility gives it.
 *
 * @param battleSys
 * @param battleCtx
 */
static void AICmd_IfMoldBreakerIgnores(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    if (Battler_Ability(battleCtx, AI_CONTEXT.attacker) == ABILITY_MOLD_BREAKER
        && Battler_HasAbilityShield(battleCtx, battler) == FALSE) {
        AIScript_Iter(battleCtx, jump);
    }
}

// Oxide: jump if the battler has a move of raised priority, as Upper Hand
// needs its target to choose one (the move reworks, Ian, 2026-10-06). The AI
// reads its own side's moves and only the moves it has seen the other side
// use, as IfMoveKnown does.
static void AICmd_IfBattlerKnowsPriorityMove(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);
    BOOL ownSide = inBattler == AI_BATTLER_ATTACKER || inBattler == AI_BATTLER_ATTACKER_PARTNER;

    for (int i = 0; i < LEARNED_MOVES_MAX; i++) {
        u16 move = ownSide ? battleCtx->battleMons[battler].moves[i] : AI_CONTEXT.battlerMoves[battler][i];

        if (move != MOVE_NONE && Battler_MovePriority(battleCtx, battler, move) > 0) {
            AIScript_Iter(battleCtx, jump);
            return;
        }
    }
}

/**
 * @brief Oxide: jump if the given battler's held item has the given hold
 * effect and works now.
 *
 * The item is read as the battle reads it (Battler_HeldItemEffect), so Klutz,
 * Embargo and Magic Room stop it, and a burst Air Balloon, which the battle
 * removes, is gone. The real item is read for either side, as LoadHeldItem
 * and the type chart read it. Ian approved two uses on 2026-11-02, both
 * cases where the engine makes a move fail or a Pokemon float: Safety
 * Goggles against powder moves, and the Air Balloon wherever the script
 * counts Levitate as lifting a Pokemon off the ground.
 *
 * @param battleSys
 * @param battleCtx
 */
static void AICmd_IfHoldEffectActive(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);

    int inBattler = AIScript_Read(battleCtx);
    int expected = AIScript_Read(battleCtx);
    int jump = AIScript_Read(battleCtx);
    u8 battler = AIScript_Battler(battleCtx, inBattler);

    if (Battler_HeldItemEffect(battleCtx, battler) == expected) {
        AIScript_Iter(battleCtx, jump);
    }
}

// Oxide: jump if the attacker's last Wish has not come true yet. The engine
// (BtlCmd_TryWish) makes a second one fail until then (Ian, 2026-12-25).
static void AICmd_IfWishIsPending(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);
    int jump = AIScript_Read(battleCtx);

    if (battleCtx->fieldConditions.wishTurns[AI_CONTEXT.attacker]) {
        AIScript_Iter(battleCtx, jump);
    }
}

// Oxide: jump if the attacker's Imprison would find no move to seal, by the
// engine's own test (Ian, 2026-12-25).
static void AICmd_IfNoFoeSharesMove(BattleSystem *battleSys, BattleContext *battleCtx)
{
    AIScript_Iter(battleCtx, 1);
    int jump = AIScript_Read(battleCtx);

    if (BattleSystem_FoeSharesMove(battleSys, battleCtx, AI_CONTEXT.attacker) == FALSE) {
        AIScript_Iter(battleCtx, jump);
    }
}

/**
 * @brief Push an address for the AI script onto the cursor stack.
 *
 * @param battleSys
 * @param battleCtx
 * @param offset    Distance to jump ahead after pushing the cursor.
 */
static void AIScript_PushCursor(BattleSystem *battleSys, BattleContext *battleCtx, int offset)
{
    AI_CONTEXT.scriptStackPointer[AI_CONTEXT.scriptStackSize++] = battleCtx->aiScriptCursor;
    AIScript_Iter(battleCtx, offset);

    GF_ASSERT(AI_CONTEXT.scriptStackSize <= AI_MAX_STACK_SIZE);
}

/**
 * @brief Pop the top element of the cursor stack into the cursor.
 *
 * @param battleSys
 * @param battleCtx
 * @return TRUE if the cursor stack had an element to be popped; FALSE
 * if it was empty.
 */
static BOOL AIScript_PopCursor(BattleSystem *battleSys, BattleContext *battleCtx)
{
    if (AI_CONTEXT.scriptStackSize) {
        AI_CONTEXT.scriptStackSize--;
        battleCtx->aiScriptCursor = AI_CONTEXT.scriptStackPointer[AI_CONTEXT.scriptStackSize];
        return TRUE;
    }

    return FALSE;
}

/**
 * @brief Record the last move used by an active battler, if it is not
 * already known.
 *
 * @param battleSys
 * @param battleCtx
 */
static void TrainerAI_RecordLastMove(BattleSystem *battleSys, BattleContext *battleCtx)
{
    for (int i = 0; i < LEARNED_MOVES_MAX; i++) {
        if (AI_CONTEXT.battlerMoves[AI_CONTEXT.defender][i] == battleCtx->movePrevByBattler[AI_CONTEXT.defender]) {
            break;
        }

        if (AI_CONTEXT.battlerMoves[AI_CONTEXT.defender][i] == MOVE_NONE) {
            AI_CONTEXT.battlerMoves[AI_CONTEXT.defender][i] = battleCtx->movePrevByBattler[AI_CONTEXT.defender];
            break;
        }
    }
}

/**
 * @brief Read a word from the AI script at the current cursor position,
 * then increment the cursor.
 *
 * @param battleCtx
 * @return Current word for the AI script under the cursor.
 */
static int AIScript_Read(BattleContext *battleCtx)
{
    int word = battleCtx->aiScriptTemp[battleCtx->aiScriptCursor];
    battleCtx->aiScriptCursor++;

    return word;
}

/**
 * @brief Read a word from the AI script at the current cursor position
 * offset by a specified value, then increment the cursor.
 *
 * @param battleCtx
 * @return Current word for the AI script under the cursor + an offset.
 */
static int AIScript_ReadOffset(BattleContext *battleCtx, int ofs)
{
    return battleCtx->aiScriptTemp[battleCtx->aiScriptCursor + ofs];
}

/**
 * @brief Increment the cursor for the AI script by a fixed amount.
 *
 * @param battleCtx
 * @param i         Amount by which to increment the script cursor.
 */
static void AIScript_Iter(BattleContext *battleCtx, int i)
{
    battleCtx->aiScriptCursor += i;
}

/**
 * @brief Determine the true battler ID for an input battler value as
 * recognized by the AI script.
 *
 * @param battleCtx
 * @param inBattler The input battler value.
 * @return True battler ID for the input battler value.
 */
static u8 AIScript_Battler(BattleContext *battleCtx, u8 inBattler)
{
    // the order of this switch statement must be maintained to match
    switch (inBattler) {
    case AI_BATTLER_ATTACKER:
        return AI_CONTEXT.attacker;

    case AI_BATTLER_DEFENDER:
    default:
        return AI_CONTEXT.defender;

    case AI_BATTLER_ATTACKER_PARTNER:
        return AI_CONTEXT.attacker ^ 2;

    case AI_BATTLER_DEFENDER_PARTNER:
        return AI_CONTEXT.defender ^ 2;
    }
}

/**
 * @brief Calculate the damage that will be done by all of an attacker's moves.
 *
 * @param battleSys
 * @param battleCtx
 * @param attacker      The attacker's battler ID.
 * @param moves         The attacker's moveset.
 * @param damageVals    Out-param for all damage values as computed by the routine.
 * @param heldItem      The attacker's held item.
 * @param ivs           The attacker's IVs. Used for calculating Hidden Power params.
 * @param ability       The attacker's ability.
 * @param embargoTurns  Number of turns that the attacker is still under Embargo.
 * @param varyDamage    If TRUE, apply random damage variance to each calculation.
 * @return              The highest damage value among all considered moves.
 */
static s32 TrainerAI_CalcAllDamage(BattleSystem *battleSys, BattleContext *battleCtx, int attacker, u16 *moves, s32 *damageVals, u16 heldItem, u8 *ivs, int ability, int embargoTurns, BOOL varyDamage)
{
    int i, noCalcIdx, altPowerIdx;
    s32 maxDamage;
    u8 damageRoll;

    maxDamage = 0;

    // Step 1: Compute the true damage of a given move.
    for (i = 0; i < LEARNED_MOVES_MAX; i++) {
        noCalcIdx = 0;
        while (sNoDamageCalcMoveEffects[noCalcIdx] != 0xFFFF) {
            if (MOVE_DATA(moves[i]).effect == sNoDamageCalcMoveEffects[noCalcIdx]) {
                break;
            }

            noCalcIdx++;
        }

        altPowerIdx = 0;
        while (sAltPowerMoveEffects[altPowerIdx] != 0xFFFF) {
            if (MOVE_DATA(moves[i]).effect == sAltPowerMoveEffects[altPowerIdx]) {
                break;
            }

            altPowerIdx++;
        }

        if (sAltPowerMoveEffects[altPowerIdx] != 0xFFFF
            || AI_IsComputedPowerHit(moves[i]) // Oxide
            || (moves[i] != MOVE_NONE && sNoDamageCalcMoveEffects[noCalcIdx] == 0xFFFF && MOVE_DATA(moves[i]).power > 1)) {
            if (varyDamage == TRUE) {
                damageRoll = AI_CONTEXT.moveDamageRolls[i];
            } else {
                damageRoll = 100;
            }

            damageVals[i] = TrainerAI_CalcDamage(battleSys, battleCtx, moves[i], heldItem, ivs, attacker, ability, embargoTurns, damageRoll);
        } else {
            damageVals[i] = 0;
        }
    }

    // Step 2: Determine the maximum-damage of all moves.
    for (i = 0; i < LEARNED_MOVES_MAX; i++) {
        if (maxDamage < damageVals[i]) {
            maxDamage = damageVals[i];
        }
    }

    return maxDamage;
}

#include "data/battle/weight_to_power.h"

/**
 * @brief Oxide: the power a move will have when the battle works it out, as
 * BattleScript_ComputedMovePower does, for the AI's damage estimate.
 *
 * The estimate is made before the turn, so each case reads the state the
 * battle will read when the move is used. Lash Out is left at its table
 * power: it doubles on a stat drop earlier in the same turn, which the AI
 * cannot know in advance.
 *
 * @param battleSys
 * @param battleCtx
 * @param move
 * @param attacker
 * @return The move's power, or 0 for its table power
 */
static int TrainerAI_ComputedMovePower(BattleSystem *battleSys, BattleContext *battleCtx, u16 move, int attacker)
{
    int i, count;

    switch (move) {
    case MOVE_ELECTRO_BALL: {
        // 40, 60, 80, 120 or 150 by how many times over the target's Speed
        // is the user's.
        static const u8 sElectroBallPower[] = { 40, 60, 80, 120, 150 };
        u32 defenderSpeed = battleCtx->monSpeedValues[AI_CONTEXT.defender];
        u32 ratio = defenderSpeed ? battleCtx->monSpeedValues[attacker] / defenderSpeed : 0;

        if (ratio >= NELEMS(sElectroBallPower)) {
            ratio = NELEMS(sElectroBallPower) - 1;
        }
        return sElectroBallPower[ratio];
    }

    case MOVE_ECHOED_VOICE: {
        // 40 more for each turn in a row it has been used, to 200. The run
        // goes on only if it was used the turn before, or already this turn.
        u32 field = battleCtx->fieldConditionsMask;
        int run = (field & FIELD_CONDITION_ECHOED_VOICE) >> FIELD_CONDITION_ECHOED_VOICE_SHIFT;

        if ((field & FIELD_CONDITION_ECHOED_VOICE_THIS_TURN) == FALSE) {
            if (field & FIELD_CONDITION_ECHOED_VOICE_LAST_TURN) {
                if (run < 4) {
                    run++;
                }
            } else {
                run = 0;
            }
        }
        return 40 * (run + 1);
    }

    case MOVE_STOMPING_TANTRUM:
    case MOVE_TEMPER_FLARE:
        if (battleCtx->battleMons[attacker].moveFailedLastTurn) {
            return MOVE_DATA(move).power * 2;
        }
        return 0;

    case MOVE_LAST_RESPECTS:
        for (i = 0, count = 0; i < BattleSystem_GetPartyCount(battleSys, attacker); i++) {
            Pokemon *mon = BattleSystem_GetPartyPokemon(battleSys, attacker, i);

            if (Pokemon_GetValue(mon, MON_DATA_SPECIES, NULL) != SPECIES_NONE
                && Pokemon_GetValue(mon, MON_DATA_IS_EGG, NULL) == FALSE
                && Pokemon_GetValue(mon, MON_DATA_HP, NULL) == 0) {
                count++;
            }
        }
        return 50 + 50 * count;

    case MOVE_HARD_PRESS: {
        int power = 100 * battleCtx->battleMons[AI_CONTEXT.defender].curHP / battleCtx->battleMons[AI_CONTEXT.defender].maxHP;
        return power > 0 ? power : 1;
    }

    case MOVE_GRAV_APPLE:
        if (battleCtx->fieldConditionsMask & FIELD_CONDITION_GRAVITY) {
            return MOVE_DATA(move).power * 15 / 10;
        }
        return 0;

    case MOVE_RETALIATE:
        if (battleCtx->sideConditions[BattleSystem_GetBattlerSide(battleSys, attacker)].faintedLastTurn) {
            return MOVE_DATA(move).power * 2;
        }
        return 0;

    case MOVE_STORED_POWER:
    case MOVE_POWER_TRIP:
        for (i = BATTLE_STAT_HP, count = 0; i < BATTLE_STAT_MAX; i++) {
            if (battleCtx->battleMons[attacker].statBoosts[i] > 6) {
                count += battleCtx->battleMons[attacker].statBoosts[i] - 6;
            }
        }
        return 20 + 20 * count;

    case MOVE_RAGE_FIST:
        return 50 + 50 * Battler_RageFistHits(battleSys, battleCtx, attacker);

    case MOVE_HEAVY_SLAM:
    case MOVE_HEAT_CRASH: {
        // Oxide (Ian, 2026-10-21): BtlCmd_CalcHeavySlamPower's figure, the
        // target's weight as a share of the user's picking 120 down to 40.
        int attackerWeight = Battler_Weight(battleCtx, attacker, attacker);
        u32 ratio = Battler_Weight(battleCtx, attacker, AI_CONTEXT.defender) * 10000 / attackerWeight;

        if (ratio <= 2000) {
            return 120;
        } else if (ratio <= 2500) {
            return 100;
        } else if (ratio <= 3334) {
            return 80;
        } else if (ratio <= 5000) {
            return 60;
        }
        return 40;
    }
    }

    return 0;
}

/**
 * @brief Damage calculation routine visible to the AI.
 *
 * @param battleSys
 * @param battleCtx
 * @param move          The move being used
 * @param heldItem      The attacker's held item.
 * @param ivs           The attacker's IVs. Used for Hidden Power calculation.
 * @param attacker      The attacker's ID.
 * @param ability       The attacker's ability.
 * @param embargoTurns  Number of turns that the attacker is still under Embargo.
 * @param variance      Variance factor applied to the damage value. This is presumed
 *                      to be a value in the range [85..100].
 * @return Calculated damage value.
 */
static s32 TrainerAI_CalcDamage(BattleSystem *battleSys, BattleContext *battleCtx, u16 move, u16 heldItem, u8 *ivs, int attacker, int ability, int embargoTurns, u8 variance)
{
    // must declare C89-style to match
    int defendingSide;
    int power;
    int type;
    int typeTmp;
    u32 effectivenessFlags;
    s32 damage;

    defendingSide = BattleSystem_GetBattlerSide(battleSys, AI_CONTEXT.defender);
    damage = 0;
    power = 0;
    type = 0;
    effectivenessFlags = 0;

    switch (move) {
    case MOVE_NATURAL_GIFT:
        if (ability != ABILITY_KLUTZ && embargoTurns == 0) {
            power = BattleSystem_GetItemData(battleCtx, heldItem, ITEM_PARAM_NATURAL_GIFT_POWER);

            if (power) {
                type = BattleSystem_GetItemData(battleCtx, heldItem, ITEM_PARAM_NATURAL_GIFT_TYPE);
            } else {
                type = TYPE_NORMAL;
            }
        }
        break;

    case MOVE_JUDGMENT:
        if (ability != ABILITY_KLUTZ && embargoTurns == 0) {
            power = 0;

            switch (BattleSystem_GetItemData(battleCtx, heldItem, ITEM_PARAM_HOLD_EFFECT)) {
            case HOLD_EFFECT_ARCEUS_FIGHTING:
                type = TYPE_FIGHTING;
                break;

            case HOLD_EFFECT_ARCEUS_FLYING:
                type = TYPE_FLYING;
                break;

            case HOLD_EFFECT_ARCEUS_POISON:
                type = TYPE_POISON;
                break;

            case HOLD_EFFECT_ARCEUS_GROUND:
                type = TYPE_GROUND;
                break;

            case HOLD_EFFECT_ARCEUS_ROCK:
                type = TYPE_ROCK;
                break;

            case HOLD_EFFECT_ARCEUS_BUG:
                type = TYPE_BUG;
                break;

            case HOLD_EFFECT_ARCEUS_GHOST:
                type = TYPE_GHOST;
                break;

            case HOLD_EFFECT_ARCEUS_STEEL:
                type = TYPE_STEEL;
                break;

            case HOLD_EFFECT_ARCEUS_FIRE:
                type = TYPE_FIRE;
                break;

            case HOLD_EFFECT_ARCEUS_WATER:
                type = TYPE_WATER;
                break;

            case HOLD_EFFECT_ARCEUS_GRASS:
                type = TYPE_GRASS;
                break;

            case HOLD_EFFECT_ARCEUS_ELECTRIC:
                type = TYPE_ELECTRIC;
                break;

            case HOLD_EFFECT_ARCEUS_PSYCHIC:
                type = TYPE_PSYCHIC;
                break;

            case HOLD_EFFECT_ARCEUS_ICE:
                type = TYPE_ICE;
                break;

            case HOLD_EFFECT_ARCEUS_DRAGON:
                type = TYPE_DRAGON;
                break;

            case HOLD_EFFECT_ARCEUS_DARK:
                type = TYPE_DARK;
                break;

            case HOLD_EFFECT_ARCEUS_FAIRY: // Oxide, element 7: the Pixie Plate
                type = TYPE_FAIRY;
                break;

            default:
                type = TYPE_NORMAL;
                break;
            }
        }
        break;

    case MOVE_HIDDEN_POWER:
        power = ((ivs[STAT_HP] & 2) >> 1)
            | ((ivs[STAT_ATTACK] & 2) >> 0)
            | ((ivs[STAT_DEFENSE] & 2) << 1)
            | ((ivs[STAT_SPEED] & 2) << 2)
            | ((ivs[STAT_SPECIAL_ATTACK] & 2) << 3)
            | ((ivs[STAT_SPECIAL_DEFENSE] & 2) << 4);
        type = ((ivs[STAT_HP] & 1) >> 0)
            | ((ivs[STAT_ATTACK] & 1) << 1)
            | ((ivs[STAT_DEFENSE] & 1) << 2)
            | ((ivs[STAT_SPEED] & 1) << 3)
            | ((ivs[STAT_SPECIAL_ATTACK] & 1) << 4)
            | ((ivs[STAT_SPECIAL_DEFENSE] & 1) << 5);

        power = power * 40 / 63 + 30;
        type = (type * 15 / 63) + 1;

        if (type >= TYPE_MYSTERY) {
            type++;
        }
        break;

    case MOVE_GYRO_BALL:
        power = 1 + 25 * battleCtx->monSpeedValues[AI_CONTEXT.defender] / battleCtx->monSpeedValues[attacker];

        if (power > 150) {
            power = 150;
        }

        type = TYPE_NORMAL; // default to the base move type
        break;

    case MOVE_DRAGON_RAGE:
        damage = 40;
        break;

    case MOVE_SEISMIC_TOSS:
    case MOVE_NIGHT_SHADE:
        damage = battleCtx->battleMons[attacker].level;
        break;

    case MOVE_PSYWAVE:
        damage = battleCtx->battleMons[attacker].level * (BattleSystem_RandNext(battleSys) % 11 + 5) / 10;
        break;

    case MOVE_RETURN:
    case MOVE_PIKA_PAPOW: // Oxide: both are Return by another name
    case MOVE_VEEVEE_VOLLEY:
        power = battleCtx->battleMons[attacker].friendship * 10 / 25;
        type = TYPE_NORMAL;
        break;

    case MOVE_FRUSTRATION:
        power = (255 - battleCtx->battleMons[attacker].friendship) * 10 / 25;
        type = TYPE_NORMAL;
        break;

    case MOVE_MAGNITUDE:
        // Simulate a Magnitude roll
        power = BattleSystem_RandNext(battleSys) % 100;

        if (power < 5) {
            power = 10;
        } else if (power < 15) {
            power = 30;
        } else if (power < 35) {
            power = 50;
        } else if (power < 65) {
            power = 70;
        } else if (power < 85) {
            power = 90;
        } else if (power < 95) {
            power = 110;
        } else {
            power = 150;
        }

        type = TYPE_NORMAL;
        break;

    case MOVE_SONIC_BOOM:
        damage = 20;
        break;
    case MOVE_WEATHER_BALL:
        // Oxide, vanilla fix (Ian, 2026-09-22): the estimate had no Weather
        // Ball case, so the AI always judged it as a 50-power Normal move.
        // This follows BtlCmd_CalcWeatherBallParams, which sets it in battle:
        // in weather, double power and the weather's type; otherwise the
        // move as listed (power 0 here means "use the listed power").
        power = 0;
        type = TYPE_NORMAL;

        if (NO_CLOUD_NINE && (battleCtx->fieldConditionsMask & FIELD_CONDITION_WEATHER)) {
            power = MOVE_DATA(move).power * 2;

            if (WEATHER_IS_RAIN) {
                type = TYPE_WATER;
            }

            if (WEATHER_IS_SAND) {
                type = TYPE_ROCK;
            }

            if (WEATHER_IS_SUN) {
                type = TYPE_FIRE;
            }

            if (WEATHER_IS_HAIL) {
                type = TYPE_ICE;
            }
        }
        break;

    case MOVE_LOW_KICK:
    case MOVE_GRASS_KNOT: {
        int i;

        for (i = 0; sWeightToPower[i][0] != 0xFFFF; i++) {
            if (sWeightToPower[i][0] >= Battler_Weight(battleCtx, AI_CONTEXT.attacker, AI_CONTEXT.defender)) { // Oxide
                break;
            }
        }

        if (sWeightToPower[i][0] != 0xFFFF) {
            power = sWeightToPower[i][1];
        } else {
            power = 120;
        }

        break;
    }

    default:
        // Oxide: the powers BattleScript_ComputedMovePower works out in
        // battle, read here without changing any of the state it keeps.
        power = TrainerAI_ComputedMovePower(battleSys, battleCtx, move, attacker);
        type = TYPE_NORMAL;
        break;
    }

    if (damage == 0) {
        damage = BattleSystem_CalcMoveDamage(battleSys,
            battleCtx,
            move,
            battleCtx->sideConditionsMask[defendingSide],
            battleCtx->fieldConditionsMask,
            power,
            type,
            attacker,
            AI_CONTEXT.defender,
            1);
    } else {
        battleCtx->battleStatusMask |= SYSCTL_IGNORE_TYPE_CHECKS;
    }

    damage = BattleSystem_ApplyTypeChart(battleSys,
        battleCtx,
        move,
        type,
        attacker,
        AI_CONTEXT.defender,
        damage,
        &effectivenessFlags);
    battleCtx->battleStatusMask &= ~SYSCTL_IGNORE_TYPE_CHECKS;

    if (effectivenessFlags & MOVE_STATUS_IMMUNE) {
        damage = 0;
    } else {
        damage = BattleSystem_Divide(damage * variance, 100);
        damage = TrainerAI_ExpectedHitsDamage(battleCtx, move, ability, damage);
    }

    return damage;
}

/**
 * @brief Oxide: a move that hits more than once, rated on all its hits rather
 * than its first (the move reworks, Ian's answer relayed on 2026-10-07).
 *
 * The damage of one hit at the move's listed power comes in, and the whole
 * move's expected damage goes out. A two to five hit move lands about 3.1
 * hits on Generation 5's spread (2 and 3 at 35% each, 4 and 5 at 15%), or
 * always 5 under Skill Link. The three rising moves are rated on their three
 * hits all landing: Triple Kick's 10, 20 and 30 and Triple Axel's 20, 40 and
 * 60, whatever the listed power, and Fury Cutter's listed power and 10 and
 * 20 more. Damage is close enough to proportional to power for the ratio to
 * stand in for three separate estimates.
 *
 * The moves of a fixed two or three hits count every hit (vanilla fix, Ian,
 * 2026-10-21): Double Kick's effect (Double Hit, Bonemerang, Dual Chop, Dual
 * Wingbeat, Dragon Darts, Twin Beam, Tachyon Cutter, Gear Grind), Twineedle's
 * and Double Iron Bash's two, and Triple Dive's and Surging Strikes' three.
 * The engine checks their accuracy once and then lands every hit unless the
 * target faints, so the count is fixed. Vanilla rated Double Kick, Twineedle
 * and their kin on their first hit alone.
 *
 * @param battleCtx
 * @param move
 * @param ability The attacker's ability
 * @param damage  One hit's damage at the listed power
 * @return The move's expected damage
 */
static s32 TrainerAI_ExpectedHitsDamage(BattleContext *battleCtx, u16 move, int ability, s32 damage)
{
    int power = MOVE_DATA(move).power;

    if (power <= 0) {
        return damage;
    }

    switch (MOVE_DATA(move).effect) {
    case BATTLE_EFFECT_MULTI_HIT:
        return ability == ABILITY_SKILL_LINK ? damage * 5 : damage * 31 / 10;

    case BATTLE_EFFECT_HIT_THREE_TIMES:
        return damage * (10 + 20 + 30) / power;

    case BATTLE_EFFECT_HIT_THREE_TIMES_INCREMENT_BASE_POWER_20:
        return damage * (20 + 40 + 60) / power;

    case BATTLE_EFFECT_HIT_THREE_TIMES_RISING_10:
        return damage * (power * 3 + 10 + 20) / power;

    // Oxide, vanilla fix (Ian, 2026-10-21): two hits, every time.
    case BATTLE_EFFECT_HIT_TWICE:
    case BATTLE_EFFECT_POISON_MULTI_HIT:
    case BATTLE_EFFECT_HIT_TWICE_AND_FLINCH:
        return damage * 2;

    // Oxide (Ian, 2026-10-21): three hits at the listed power.
    case BATTLE_EFFECT_HIT_THREE_TIMES_FIXED_POWER:
    case BATTLE_EFFECT_HIT_THREE_TIMES_ALWAYS_CRITICAL:
        return damage * 3;
    }

    return damage;
}

/**
 * @brief Compute the type of a move. Variable-type moves will have their type
 * computed according to the usual routines (i.e., Natural Gift, Judgment,
 * Hidden Power, and Weather Ball). Moves without a variable typing will be
 * returned as TYPE_NORMAL.
 *
 * @param battleSys
 * @param battleCtx
 * @param battler   The battler using the move.
 * @param move      The move being used.
 * @return The type of the move.
 */
static int TrainerAI_MoveType(BattleSystem *battleSys, BattleContext *battleCtx, int battler, int move)
{
    int result;

    switch (move) {
    case MOVE_NATURAL_GIFT:
        result = Battler_NaturalGiftType(battleCtx, battler);
        break;

    case MOVE_JUDGMENT:
        switch (Battler_HeldItemEffect(battleCtx, battler)) {
        case HOLD_EFFECT_ARCEUS_FIGHTING:
            result = TYPE_FIGHTING;
            break;

        case HOLD_EFFECT_ARCEUS_FLYING:
            result = TYPE_FLYING;
            break;

        case HOLD_EFFECT_ARCEUS_POISON:
            result = TYPE_POISON;
            break;

        case HOLD_EFFECT_ARCEUS_GROUND:
            result = TYPE_GROUND;
            break;

        case HOLD_EFFECT_ARCEUS_ROCK:
            result = TYPE_ROCK;
            break;

        case HOLD_EFFECT_ARCEUS_BUG:
            result = TYPE_BUG;
            break;

        case HOLD_EFFECT_ARCEUS_GHOST:
            result = TYPE_GHOST;
            break;

        case HOLD_EFFECT_ARCEUS_STEEL:
            result = TYPE_STEEL;
            break;

        case HOLD_EFFECT_ARCEUS_FIRE:
            result = TYPE_FIRE;
            break;

        case HOLD_EFFECT_ARCEUS_WATER:
            result = TYPE_WATER;
            break;

        case HOLD_EFFECT_ARCEUS_GRASS:
            result = TYPE_GRASS;
            break;

        case HOLD_EFFECT_ARCEUS_ELECTRIC:
            result = TYPE_ELECTRIC;
            break;

        case HOLD_EFFECT_ARCEUS_PSYCHIC:
            result = TYPE_PSYCHIC;
            break;

        case HOLD_EFFECT_ARCEUS_ICE:
            result = TYPE_ICE;
            break;

        case HOLD_EFFECT_ARCEUS_DRAGON:
            result = TYPE_DRAGON;
            break;

        case HOLD_EFFECT_ARCEUS_DARK:
            result = TYPE_DARK;
            break;

        case HOLD_EFFECT_ARCEUS_FAIRY: // Oxide, element 7: the Pixie Plate
            result = TYPE_FAIRY;
            break;

        default:
            result = TYPE_NORMAL;
            break;
        }
        break;

    case MOVE_HIDDEN_POWER:
        result = ((battleCtx->battleMons[battler].hpIV & 1) >> 0)
            | ((battleCtx->battleMons[battler].attackIV & 1) << 1)
            | ((battleCtx->battleMons[battler].defenseIV & 1) << 2)
            | ((battleCtx->battleMons[battler].speedIV & 1) << 3)
            | ((battleCtx->battleMons[battler].spAttackIV & 1) << 4)
            | ((battleCtx->battleMons[battler].spDefenseIV & 1) << 5);
        result = (result * 15 / 63) + 1;

        if (result >= TYPE_MYSTERY) {
            result++;
        }
        break;

    case MOVE_WEATHER_BALL:
        result = TYPE_NORMAL; // Oxide, vanilla fix (Ian, 2026-09-22): the type was never set in clear weather, so this returned whatever the register held

        if (NO_CLOUD_NINE && (battleCtx->fieldConditionsMask & FIELD_CONDITION_WEATHER)) {
            if (WEATHER_IS_RAIN) {
                result = TYPE_WATER;
            }

            if (WEATHER_IS_SAND) {
                result = TYPE_ROCK;
            }

            if (WEATHER_IS_SUN) {
                result = TYPE_FIRE;
            }

            if (WEATHER_IS_HAIL) {
                result = TYPE_ICE;
            }
        }
        break;

    default:
        result = TYPE_NORMAL;
        break;
    }

    return result;
}

/**
 * @brief Check if Perish Song is active on a battler and the battler should
 * faint at the end of the turn. If so, treat the next switch as post-KO switch
 * AI.
 *
 * This routine is bugged; it functionally does nothing. The Perish Song turn
 * count decrements at the end of the turn, so the AI never sees that it WILL
 * die to Perish Song.
 *
 * @param battleCtx
 * @param battler   The AI's battler.
 * @return TRUE if the AI has a switch to make, FALSE otherwise.
 */
static BOOL AI_PerishSongKO(BattleContext *battleCtx, int battler)
{
    if ((battleCtx->battleMons[battler].moveEffectsMask & MOVE_EFFECT_PERISH_SONG)
        && battleCtx->battleMons[battler].moveEffectsData.perishSongTurns == 0) {
        battleCtx->aiSwitchedPartySlot[battler] = 6;
        return TRUE;
    }

    return FALSE;
}

/**
 * @brief Check if an AI's battler cannot damage the opponent's Pokemon due to
 * Wonder Guard. If so, check for any living party member that can deal damage
 * to that Pokemon, and switch to that mon 66% of the time.
 *
 * This routine does NOT apply to double-battles.
 *
 * @param battleSys
 * @param battleCtx
 * @param battler   The AI's battler.
 * @return TRUE if the AI has a switch to make, FALSE otherwise.
 */
static BOOL AI_CannotDamageWonderGuard(BattleSystem *battleSys, BattleContext *battleCtx, int battler)
{
    int i, j;
    u16 move;
    int moveType;
    u32 effectiveness;
    Pokemon *mon;

    if (BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_DOUBLES) {
        return FALSE;
    }

    // Oxide: a Wonder Guard under Neutralizing Gas guards nothing.
    if (battleCtx->battleMons[BATTLER_OPP(battler)].ability == ABILITY_WONDER_GUARD
        && BattleSystem_NeutralizingGasSuppresses(battleCtx, ABILITY_WONDER_GUARD) == FALSE) {
        // Check if we have a super-effective move against the opponent
        for (i = 0; i < LEARNED_MOVES_MAX; i++) {
            move = battleCtx->battleMons[battler].moves[i];
            moveType = TrainerAI_MoveType(battleSys, battleCtx, battler, move);

            if (move) {
                effectiveness = 0;
                BattleSystem_ApplyTypeChart(battleSys, battleCtx, move, moveType, battler, BATTLER_OPP(battler), 0, &effectiveness);

                if (effectiveness & MOVE_STATUS_SUPER_EFFECTIVE) {
                    return FALSE;
                }
            }
        }

        // If we don't, check if any of our party members have a super-effective move
        for (i = 0; i < BattleSystem_GetPartyCount(battleSys, battler); i++) {
            mon = BattleSystem_GetPartyPokemon(battleSys, battler, i);

            if (Pokemon_GetValue(mon, MON_DATA_HP, NULL) != 0
                && Pokemon_GetValue(mon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_NONE
                && Pokemon_GetValue(mon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_EGG
                && i != battleCtx->selectedPartySlot[battler]) {
                for (j = 0; j < LEARNED_MOVES_MAX; j++) {
                    move = Pokemon_GetValue(mon, MON_DATA_MOVE1 + j, NULL);
                    moveType = Move_CalcVariableType(battleSys, battleCtx, mon, move);

                    if (move) {
                        effectiveness = 0;
                        BattleSystem_CalcEffectiveness(battleCtx,
                            move,
                            moveType,
                            Pokemon_GetValue(mon, MON_DATA_ABILITY, NULL),
                            Battler_Ability(battleCtx, BATTLER_OPP(battler)),
                            Battler_HeldItemEffect(battleCtx, BATTLER_OPP(battler)),
                            BattleMon_Get(battleCtx, BATTLER_OPP(battler), BATTLEMON_TYPE_1, NULL),
                            BattleMon_Get(battleCtx, BATTLER_OPP(battler), BATTLEMON_TYPE_2, NULL),
                            BATTLER_OPP(battler),
                            &effectiveness);

                        // If this party member has a super-effective move, switch 2/3 of the time
                        if ((effectiveness & MOVE_STATUS_SUPER_EFFECTIVE) && BattleSystem_RandNext(battleSys) % 3 < 2) {
                            battleCtx->aiSwitchedPartySlot[battler] = i;
                            return TRUE;
                        }
                    }
                }
            }
        }
    }

    return FALSE;
}

/**
 * @brief Check if an AI's battler only has moves which do not deal damage to either
 * of the opponent's Pokemon.
 *
 * @param battleSys
 * @param battleCtx
 * @param battler   The AI's battler.
 * @return TRUE if the AI has a switch to make, FALSE otherwise.
 */
static BOOL AI_OnlyIneffectiveMoves(BattleSystem *battleSys, BattleContext *battleCtx, int battler)
{
    int i, j;
    u8 defender1, defender2;
    u8 aiSlot1, aiSlot2;
    u16 move;
    int type;
    u32 effectiveness;
    int start, end;
    int numMoves;
    Pokemon *mon;

    // "Player" consts here refer to the AI's perspective.
    if (BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_DOUBLES) {
        defender1 = BATTLER_PLAYER_1;
        defender2 = BATTLER_PLAYER_2;
    } else {
        defender1 = BATTLER_PLAYER_1;
        defender2 = BATTLER_PLAYER_1;
    }

    // Check all of this mon's attacking moves for immunities. If any of our moves can deal damage to
    // either of the opponents' battlers, do not switch.
    numMoves = 0;
    for (i = 0; i < LEARNED_MOVES_MAX; i++) {
        move = battleCtx->battleMons[battler].moves[i];
        type = TrainerAI_MoveType(battleSys, battleCtx, battler, move);

        if (move && MOVE_DATA(move).power) {
            numMoves++;

            effectiveness = 0;
            if (battleCtx->battleMons[defender1].curHP) {
                BattleSystem_ApplyTypeChart(battleSys, battleCtx, move, type, battler, defender1, 0, &effectiveness);
            }

            if ((effectiveness & MOVE_STATUS_INEFFECTIVE) == FALSE) {
                return FALSE;
            }

            effectiveness = 0;
            if (battleCtx->battleMons[defender2].curHP) {
                BattleSystem_ApplyTypeChart(battleSys, battleCtx, move, type, battler, defender2, 0, &effectiveness);
            }

            if ((effectiveness & MOVE_STATUS_INEFFECTIVE) == FALSE) {
                return FALSE;
            }
        }
    }

    // If we have more than 1 attacking move, do not switch.
    if (numMoves < 2) {
        return FALSE;
    }

    aiSlot1 = battler;
    if ((BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_TAG) || (BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_2vs2)) {
        aiSlot2 = aiSlot1;
    } else {
        aiSlot2 = BattleSystem_GetPartner(battleSys, battler);
    }

    start = 0;
    end = BattleSystem_GetPartyCount(battleSys, battler);

    // For each of the AI's active party Pokemon on the bench, check if any of them have a
    // damaging move which is super-effective against either of the player's active Pokemon
    // on the battlefield. If any such Pokemon on the bench exists, switch to it 66% of
    // the time.
    for (i = start; i < end; i++) {
        mon = BattleSystem_GetPartyPokemon(battleSys, battler, i);

        if (Pokemon_GetValue(mon, MON_DATA_HP, NULL) != 0
            && Pokemon_GetValue(mon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_NONE
            && Pokemon_GetValue(mon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_EGG
            && i != battleCtx->selectedPartySlot[aiSlot1]
            && i != battleCtx->selectedPartySlot[aiSlot2]
            && i != battleCtx->aiSwitchedPartySlot[aiSlot1]
            && i != battleCtx->aiSwitchedPartySlot[aiSlot2]) {
            for (j = 0; j < LEARNED_MOVES_MAX; j++) {
                move = Pokemon_GetValue(mon, MON_DATA_MOVE1 + j, NULL);
                type = Move_CalcVariableType(battleSys, battleCtx, mon, move);

                if (move && MOVE_DATA(move).power) {
                    effectiveness = 0;
                    if (battleCtx->battleMons[defender1].curHP) {
                        BattleSystem_CalcEffectiveness(battleCtx,
                            move,
                            type,
                            Pokemon_GetValue(mon, MON_DATA_ABILITY, NULL),
                            Battler_Ability(battleCtx, defender1),
                            Battler_HeldItemEffect(battleCtx, defender1),
                            BattleMon_Get(battleCtx, defender1, BATTLEMON_TYPE_1, NULL),
                            BattleMon_Get(battleCtx, defender1, BATTLEMON_TYPE_2, NULL),
                            defender1,
                            &effectiveness);
                    }

                    if ((effectiveness & MOVE_STATUS_SUPER_EFFECTIVE) && BattleSystem_RandNext(battleSys) % 3 < 2) {
                        battleCtx->aiSwitchedPartySlot[battler] = i;
                        return TRUE;
                    }

                    effectiveness = 0;
                    if (battleCtx->battleMons[defender2].curHP) {
                        BattleSystem_CalcEffectiveness(battleCtx,
                            move,
                            type,
                            Pokemon_GetValue(mon, MON_DATA_ABILITY, NULL),
                            Battler_Ability(battleCtx, defender2),
                            Battler_HeldItemEffect(battleCtx, defender2),
                            BattleMon_Get(battleCtx, defender2, BATTLEMON_TYPE_1, NULL),
                            BattleMon_Get(battleCtx, defender2, BATTLEMON_TYPE_2, NULL),
                            defender2,
                            &effectiveness);
                    }

                    if ((effectiveness & MOVE_STATUS_SUPER_EFFECTIVE) && BattleSystem_RandNext(battleSys) % 3 < 2) {
                        battleCtx->aiSwitchedPartySlot[battler] = i;
                        return TRUE;
                    }
                }
            }
        }
    }

    // For each of the AI's active party Pokemon on the bench, check if any of them have a
    // damaging move which is normally-effective against either of the player's active
    // Pokemon on the battlefield. If any such Pokemon on the bench exists, switch to it
    // 50% of the time.
    for (i = start; i < end; i++) {
        mon = BattleSystem_GetPartyPokemon(battleSys, battler, i);

        if (Pokemon_GetValue(mon, MON_DATA_HP, NULL) != 0
            && Pokemon_GetValue(mon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_NONE
            && Pokemon_GetValue(mon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_EGG
            && i != battleCtx->selectedPartySlot[aiSlot1]
            && i != battleCtx->selectedPartySlot[aiSlot2]
            && i != battleCtx->aiSwitchedPartySlot[aiSlot1]
            && i != battleCtx->aiSwitchedPartySlot[aiSlot2]) {
            for (j = 0; j < LEARNED_MOVES_MAX; j++) {
                move = Pokemon_GetValue(mon, MON_DATA_MOVE1 + j, NULL);
                type = Move_CalcVariableType(battleSys, battleCtx, mon, move);

                if (move && MOVE_DATA(move).power) {
                    effectiveness = 0;
                    if (battleCtx->battleMons[defender1].curHP) {
                        BattleSystem_CalcEffectiveness(battleCtx,
                            move,
                            type,
                            Pokemon_GetValue(mon, MON_DATA_ABILITY, NULL),
                            Battler_Ability(battleCtx, defender1),
                            Battler_HeldItemEffect(battleCtx, defender1),
                            BattleMon_Get(battleCtx, defender1, BATTLEMON_TYPE_1, NULL),
                            BattleMon_Get(battleCtx, defender1, BATTLEMON_TYPE_2, NULL),
                            defender1,
                            &effectiveness);
                    }

                    if (effectiveness == 0 && BattleSystem_RandNext(battleSys) % 2 == 0) {
                        battleCtx->aiSwitchedPartySlot[battler] = i;
                        return TRUE;
                    }

                    effectiveness = 0;
                    if (battleCtx->battleMons[defender2].curHP) {
                        BattleSystem_CalcEffectiveness(battleCtx,
                            move,
                            type,
                            Pokemon_GetValue(mon, MON_DATA_ABILITY, NULL),
                            Battler_Ability(battleCtx, defender2),
                            Battler_HeldItemEffect(battleCtx, defender2),
                            BattleMon_Get(battleCtx, defender2, BATTLEMON_TYPE_1, NULL),
                            BattleMon_Get(battleCtx, defender2, BATTLEMON_TYPE_2, NULL),
                            defender2,
                            &effectiveness);
                    }

                    if (effectiveness == 0 && BattleSystem_RandNext(battleSys) % 2 == 0) {
                        battleCtx->aiSwitchedPartySlot[battler] = i;
                        return TRUE;
                    }
                }
            }
        }
    }

    return FALSE;
}

/**
 * @brief Check if an AI's battler has a super-effective move against either of the
 * opponent's Pokemon.
 *
 * @param battleSys
 * @param battleCtx
 * @param battler   The AI's battler.
 * @param flag      If TRUE, will always return TRUE if the AI's battler has a super-
 *                  effective move. If FALSE, returns TRUE 90% of the time for either
 *                  target against which the battler has a super-effective move.
 * @return TRUE if the AI's battler has a super-effective move.
 */
static BOOL AI_HasSuperEffectiveMove(BattleSystem *battleSys, BattleContext *battleCtx, int battler, BOOL flag)
{
    int i;
    u32 effectiveness;
    u8 defender;
    u8 oppositeSlot;
    u16 move;
    int type;

    // Look at the slot directly across from us on the opposite side. i.e.,
    // AI slot 1 looks at player slot 1, AI slot 2 looks at player slot 2
    oppositeSlot = BattleSystem_GetBattlerType(battleSys, battler) ^ 1;
    defender = BattleSystem_GetBattlerOfType(battleSys, oppositeSlot);

    if ((battleCtx->battlersSwitchingMask & FlagIndex(defender)) == FALSE) {
        // Check if the player's battler is weak to any of our moves
        for (i = 0; i < LEARNED_MOVES_MAX; i++) {
            move = battleCtx->battleMons[battler].moves[i];
            type = TrainerAI_MoveType(battleSys, battleCtx, battler, move);

            if (move) {
                effectiveness = 0;
                BattleSystem_ApplyTypeChart(battleSys, battleCtx, move, type, battler, defender, 0, &effectiveness);

                // If the defending mon is weak to our move, return TRUE 90-100% of the time.
                if (effectiveness & MOVE_STATUS_SUPER_EFFECTIVE) {
                    if (flag) {
                        return TRUE;
                    } else if (BattleSystem_RandNext(battleSys) % 10 != 0) {
                        return TRUE;
                    }
                }
            }
        }
    }

    // Check the defender's partner the same way as above.
    if ((BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_DOUBLES) == FALSE) {
        return FALSE;
    }
    defender = BattleSystem_GetPartner(battleSys, defender);

    if ((battleCtx->battlersSwitchingMask & FlagIndex(defender)) == FALSE) {
        for (i = 0; i < LEARNED_MOVES_MAX; i++) {
            move = battleCtx->battleMons[battler].moves[i];
            type = TrainerAI_MoveType(battleSys, battleCtx, battler, move);

            if (move) {
                effectiveness = 0;
                BattleSystem_ApplyTypeChart(battleSys, battleCtx, move, type, battler, defender, 0, &effectiveness);

                // If the defending mon is weak to our move, return TRUE 90-100% of the time.
                if (effectiveness & MOVE_STATUS_SUPER_EFFECTIVE) {
                    if (flag) {
                        return TRUE;
                    } else if (BattleSystem_RandNext(battleSys) % 10 != 0) {
                        return TRUE;
                    }
                }
            }
        }
    }

    return FALSE;
}

/**
 * @brief Oxide: whether an ability takes moves of a given type, for the
 * switch to an absorber below.
 *
 * Vanilla named one ability per type: Flash Fire, Water Absorb and Volt
 * Absorb. Oxide's Lightning Rod and Storm Drain now take the moves they draw
 * (the staples rulings) and Sap Sipper takes Grass moves (element 5), so they
 * join (Ian, 2026-09-27). Motor Drive and Dry Skin, which Platinum's engine
 * already had taking Electric and Water moves, were left out of vanilla's
 * list (Oxide, vanilla fix, Ian, 2026-09-27).
 *
 * @param ability
 * @param moveType
 * @return TRUE if the ability takes moves of that type
 */
static BOOL AI_AbilityAbsorbsType(u16 ability, u8 moveType)
{
    switch (moveType) {
    case TYPE_FIRE:
        return ability == ABILITY_FLASH_FIRE;

    case TYPE_WATER:
        return ability == ABILITY_WATER_ABSORB || ability == ABILITY_STORM_DRAIN || ability == ABILITY_DRY_SKIN;

    case TYPE_ELECTRIC:
        return ability == ABILITY_VOLT_ABSORB || ability == ABILITY_LIGHTNING_ROD || ability == ABILITY_MOTOR_DRIVE;

    case TYPE_GRASS:
        return ability == ABILITY_SAP_SIPPER;
    }

    return FALSE;
}

/**
 * @brief Check if the AI's party has a Pokemon on the bench which has an "absorbing"
 * ability for the move which was last used on it (in vanilla, Volt Absorb, Water
 * Absorb, and Flash Fire; Oxide's list is AI_AbilityAbsorbsType).
 *
 * This routine will skip its checks roughly 33% of the time if the AI's battler has
 * a super-effective move. It will also skip its checks if the AI's active battler
 * is the one with the absorbing ability.
 *
 * @param battleSys
 * @param battleCtx
 * @param battler   The AI's battler.
 * @return BOOL
 */
static BOOL AI_HasAbsorbAbilityInParty(BattleSystem *battleSys, BattleContext *battleCtx, int battler)
{
    int i;
    u8 aiSlot1, aiSlot2;
    u8 moveType;
    u16 ability; // Platinum Oxide: u16, ability ids run past 255
    int start, end;
    Pokemon *mon;

    // If we have a super-effective move against either opponent, do not switch ~33% of the time.
    if (AI_HasSuperEffectiveMove(battleSys, battleCtx, battler, TRUE) && BattleSystem_RandNext(battleSys) % 3 != 0) {
        return FALSE;
    }

    // If we have not been hit by a move by this battler, do not switch.
    if (battleCtx->moveHit[battler] == MOVE_NONE) {
        return FALSE;
    }

    // If the last move that hit us does not deal damage, do not switch.
    if (MOVE_DATA(battleCtx->moveHit[battler]).power == 0) {
        return FALSE;
    }

    moveType = MOVE_DATA(battleCtx->moveHit[battler]).type;

    // Oxide, vanilla fix (Ian, 2026-09-22): a Weather Ball that hit us had the
    // type its weather gave it, which the battle recorded; its listed type is
    // Normal, so a rain Weather Ball never looked like a reason to bring in a
    // Water Absorb Pokemon.
    if (battleCtx->moveHit[battler] == MOVE_WEATHER_BALL) {
        moveType = battleCtx->moveHitType[battler];
    }

    // If our ability absorbs the type of the last move that hit us, do not switch.
    if (AI_AbilityAbsorbsType(Battler_Ability(battleCtx, battler), moveType)) {
        return FALSE;
    }

    aiSlot1 = battler;
    if ((BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_TAG) || (BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_2vs2)) {
        aiSlot2 = aiSlot1;
    } else {
        aiSlot2 = BattleSystem_GetPartner(battleSys, battler);
    }

    start = 0;
    end = BattleSystem_GetPartyCount(battleSys, battler);

    // Check each Pokemon on the bench for one which has an ability that absorbs
    // the last move that was used.
    for (i = start; i < end; i++) {
        mon = BattleSystem_GetPartyPokemon(battleSys, battler, i);

        if (Pokemon_GetValue(mon, MON_DATA_HP, NULL) != 0
            && Pokemon_GetValue(mon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_NONE
            && Pokemon_GetValue(mon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_EGG
            && i != battleCtx->selectedPartySlot[aiSlot1]
            && i != battleCtx->selectedPartySlot[aiSlot2]
            && i != battleCtx->aiSwitchedPartySlot[aiSlot1]
            && i != battleCtx->aiSwitchedPartySlot[aiSlot2]) {
            ability = Pokemon_GetValue(mon, MON_DATA_ABILITY, NULL);

            // Switch to a matching Pokemon 50% of the time.
            if (AI_AbilityAbsorbsType(ability, moveType) && (BattleSystem_RandNext(battleSys) & 1)) {
                battleCtx->aiSwitchedPartySlot[battler] = i;
                return TRUE;
            }
        }
    }

    return FALSE;
}

/**
 * @brief Check if the AI has a party member with a super-effective move, constrained
 * to mons with a certain effectiveness matchup against the move that last hit us.
 *
 * @param battleSys
 * @param battleCtx
 * @param battler               The AI's battler.
 * @param checkEffectiveness    The desired effectiveness mask against the last move.
 * @param rand                  Random odds to switch, if conditions are met.
 * @return TRUE if the AI should switch, FALSE if not.
 */
static BOOL AI_HasPartyMemberWithSuperEffectiveMove(BattleSystem *battleSys, BattleContext *battleCtx, int battler, u32 checkEffectiveness, u8 rand)
{
    int i, j;
    u8 aiSlot1, aiSlot2;
    u16 move;
    int moveType;
    u32 effectiveness;
    int start, end;
    Pokemon *mon;

    if (battleCtx->moveHit[battler] == MOVE_NONE || battleCtx->moveHitBattler[battler] == BATTLER_NONE) {
        return FALSE;
    }

    // If the last move that hit us is a status move, do not switch.
    if (MOVE_DATA(battleCtx->moveHit[battler]).power == 0) {
        return FALSE;
    }

    // Oxide, vanilla fix (Ian, 2026-12-24). In doubles the last hit can come from our own
    // partner (Discharge, Earthquake), and vanilla then brought in a counter to that partner.
    if (BattleSystem_GetBattlerSide(battleSys, battleCtx->moveHitBattler[battler]) == BattleSystem_GetBattlerSide(battleSys, battler)) {
        return FALSE;
    }

    aiSlot1 = battler;
    if ((BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_TAG) || (BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_2vs2)) {
        aiSlot2 = aiSlot1;
    } else {
        aiSlot2 = BattleSystem_GetPartner(battleSys, battler);
    }

    start = 0;
    end = BattleSystem_GetPartyCount(battleSys, battler);

    for (i = start; i < end; i++) {
        mon = BattleSystem_GetPartyPokemon(battleSys, battler, i);

        if (Pokemon_GetValue(mon, MON_DATA_HP, NULL) != 0
            && Pokemon_GetValue(mon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_NONE
            && Pokemon_GetValue(mon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_EGG
            && i != battleCtx->selectedPartySlot[aiSlot1]
            && i != battleCtx->selectedPartySlot[aiSlot2]
            && i != battleCtx->aiSwitchedPartySlot[aiSlot1]
            && i != battleCtx->aiSwitchedPartySlot[aiSlot2]) {
            effectiveness = 0;
            moveType = TrainerAI_MoveType(battleSys, battleCtx, battleCtx->moveHitBattler[battler], battleCtx->moveHit[battler]);

            BattleSystem_CalcEffectiveness(battleCtx,
                battleCtx->moveHit[battler],
                moveType,
                Battler_Ability(battleCtx, battleCtx->moveHitBattler[battler]),
                Pokemon_GetValue(mon, MON_DATA_ABILITY, NULL),
                BattleSystem_GetItemData(battleCtx, Pokemon_GetValue(mon, MON_DATA_HELD_ITEM, NULL), ITEM_PARAM_HOLD_EFFECT),
                Pokemon_GetValue(mon, MON_DATA_TYPE_1, NULL),
                Pokemon_GetValue(mon, MON_DATA_TYPE_2, NULL),
                BATTLER_NONE,
                &effectiveness);

            if (effectiveness & checkEffectiveness) {
                for (j = 0; j < LEARNED_MOVES_MAX; j++) {
                    move = Pokemon_GetValue(mon, MON_DATA_MOVE1 + j, NULL);
                    moveType = Move_CalcVariableType(battleSys, battleCtx, mon, move);

                    if (move) {
                        effectiveness = 0;
                        BattleSystem_CalcEffectiveness(battleCtx,
                            move,
                            moveType,
                            Pokemon_GetValue(mon, MON_DATA_ABILITY, NULL),
                            Battler_Ability(battleCtx, battleCtx->moveHitBattler[battler]),
                            Battler_HeldItemEffect(battleCtx, battleCtx->moveHitBattler[battler]),
                            BattleMon_Get(battleCtx, battleCtx->moveHitBattler[battler], BATTLEMON_TYPE_1, NULL),
                            BattleMon_Get(battleCtx, battleCtx->moveHitBattler[battler], BATTLEMON_TYPE_2, NULL),
                            battleCtx->moveHitBattler[battler],
                            &effectiveness);

                        if ((effectiveness & MOVE_STATUS_SUPER_EFFECTIVE) && BattleSystem_RandNext(battleSys) % rand == 0) {
                            battleCtx->aiSwitchedPartySlot[battler] = i;
                            return TRUE;
                        }
                    }
                }
            }
        }
    }

    return FALSE;
}

/**
 * @brief Check if the AI's battler is asleep and has Natural Cure + an eligible switch.
 *
 * @param battleSys
 * @param battleCtx
 * @param battler   The AI's battler.
 * @return TRUE if the AI should switch, FALSE otherwise.
 */
static BOOL AI_IsAsleepWithNaturalCure(BattleSystem *battleSys, BattleContext *battleCtx, int battler)
{
    // Don't switch if we aren't asleep, don't have Natural Cure, or are below 50% HP.
    if ((battleCtx->battleMons[battler].status & MON_CONDITION_SLEEP) == FALSE
        || Battler_Ability(battleCtx, battler) != ABILITY_NATURAL_CURE
        || battleCtx->battleMons[battler].curHP < (battleCtx->battleMons[battler].maxHP / 2)) {
        return FALSE;
    }

    // Check for the move that last hit you; i.e., don't switch on your first turn.
    // Switch 50% of the time, and use post-KO switch logic.
    if (battleCtx->moveHit[battler] == MOVE_NONE && (BattleSystem_RandNext(battleSys) & 1)) {
        battleCtx->aiSwitchedPartySlot[battler] = 6;
        return TRUE;
    }

    // If the last move that hit you is a status move, switch 50% of the time, following
    // post-KO switch logic.
    if (MOVE_DATA(battleCtx->moveHit[battler]).power == 0 && (BattleSystem_RandNext(battleSys) & 1)) {
        battleCtx->aiSwitchedPartySlot[battler] = 6;
        return TRUE;
    }

    // If we have a party member with an immunity to the last move that also has a super-effective
    // move, switch 50% of the time.
    if (AI_HasPartyMemberWithSuperEffectiveMove(battleSys, battleCtx, battler, MOVE_STATUS_INEFFECTIVE, 1)) {
        return TRUE;
    }

    // If we have a party member with a resistance to the last move that also has a super-effective
    // move, switch 50% of the time.
    if (AI_HasPartyMemberWithSuperEffectiveMove(battleSys, battleCtx, battler, MOVE_STATUS_NOT_VERY_EFFECTIVE, 1)) {
        return TRUE;
    }

    // Randomly switch 50% of the time, following post-KO switch logic.
    if (BattleSystem_RandNext(battleSys) & 1) {
        battleCtx->aiSwitchedPartySlot[battler] = 6;
        return TRUE;
    }

    return FALSE;
}

/**
 * @brief Check if the AI's current battler is heavily stat-boosted (that is,
 * if the sum of its total positive stat stage changes is greater than or
 * equal to 4.)
 *
 * @param battleSys
 * @param battleCtx
 * @param battler   The AI's current battler.
 * @return          TRUE if the AI has a high number of positive stat stages;
 *                  FALSE otherwise.
 */
static BOOL AI_IsHeavilyStatBoosted(BattleSystem *battleSys, BattleContext *battleCtx, int battler)
{
    int stat;
    u8 numBoosts = 0;

    for (stat = BATTLE_STAT_HP; stat < BATTLE_STAT_MAX; stat++) {
        if (battleCtx->battleMons[battler].statBoosts[stat] > 6) {
            numBoosts += battleCtx->battleMons[battler].statBoosts[stat] - 6;
        }
    }

    return numBoosts >= 4;
}

/**
 * @brief Check if the AI should switch for turn.
 *
 * @param battleSys
 * @param battleCtx
 * @param battler   TRUE if the battler
 * @return BOOL
 */
static BOOL TrainerAI_ShouldSwitch(BattleSystem *battleSys, BattleContext *battleCtx, int battler)
{
    int i;
    int alivePartyMons;
    u8 aiSlot1, aiSlot2;
    int start, end;
    Pokemon *mon;

    // Don't try to make illegal switches
    // This definition is naive: the AI does not consider itself immune to Magnet Pull from an ally,
    // Shadow Tag if it also has Shadow Tag, Arena Trap if it is a Flying-type, or always able to switch
    // if it is holding a Shed Shell.
    // Oxide: a battler held in the air by Sky Drop cannot switch, whatever its type, as
    // Battler_IsTrapped has it.
    if (Battler_SkyDropHeld(battleCtx, battler)) {
        return FALSE;
    }

    // Oxide: nothing traps a Ghost type (Generation 6), as Battler_IsTrapped has it.
    if (MON_IS_NOT_TYPE(battler, TYPE_GHOST)
        && ((battleCtx->battleMons[battler].statusVolatile & VOLATILE_CONDITION_TRAPPED)
            || (battleCtx->battleMons[battler].moveEffectsMask & MOVE_EFFECT_INGRAIN)
            || BattleSystem_CountAbility(battleSys, battleCtx, COUNT_ALL_BATTLERS_THEIR_SIDE, battler, ABILITY_SHADOW_TAG)
            || BattleSystem_CountAbility(battleSys, battleCtx, COUNT_ALL_BATTLERS_THEIR_SIDE, battler, ABILITY_ARENA_TRAP)
            || (BattleSystem_CountAbility(battleSys, battleCtx, COUNT_ALL_BATTLERS_EXCEPT_ME, battler, ABILITY_MAGNET_PULL)
                && MON_HAS_TYPE(battler, TYPE_STEEL)))) {
        return FALSE;
    }

    alivePartyMons = 0;
    aiSlot1 = battler;
    if ((BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_TAG) || (BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_2vs2)) {
        aiSlot2 = aiSlot1;
    } else {
        aiSlot2 = BattleSystem_GetPartner(battleSys, battler);
    }

    // Check for living party members (obviously, do not try to switch if there are none).
    start = 0;
    end = BattleSystem_GetPartyCount(battleSys, battler);
    for (i = start; i < end; i++) {
        mon = BattleSystem_GetPartyPokemon(battleSys, battler, i);

        if (Pokemon_GetValue(mon, MON_DATA_HP, NULL) != 0
            && Pokemon_GetValue(mon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_NONE
            && Pokemon_GetValue(mon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_EGG
            && i != battleCtx->selectedPartySlot[aiSlot1]
            && i != battleCtx->selectedPartySlot[aiSlot2]
            && i != battleCtx->aiSwitchedPartySlot[aiSlot1]
            && i != battleCtx->aiSwitchedPartySlot[aiSlot2]) {
            alivePartyMons++;
        }
    }

    if (alivePartyMons) {
        if (AI_PerishSongKO(battleCtx, battler)) {
            return TRUE;
        }

        if (AI_CannotDamageWonderGuard(battleSys, battleCtx, battler)) {
            return TRUE;
        }

        if (AI_OnlyIneffectiveMoves(battleSys, battleCtx, battler)) {
            return TRUE;
        }

        if (AI_HasAbsorbAbilityInParty(battleSys, battleCtx, battler)) {
            return TRUE;
        }

        if (AI_IsAsleepWithNaturalCure(battleSys, battleCtx, battler)) {
            return TRUE;
        }

        // Do not switch if we have a super-effective move.
        // Note that this has a 10% chance of returning FALSE for each of our
        // moves that are super-effective against either opponent.
        if (AI_HasSuperEffectiveMove(battleSys, battleCtx, battler, FALSE)) {
            return FALSE;
        }

        // Never switch if the active battler has 4+ positive stat stages.
        if (AI_IsHeavilyStatBoosted(battleSys, battleCtx, battler)) {
            return FALSE;
        }

        // 33% of the time, switch to a party member with an immunity to the last move that hit
        // this battler which also has a super-effective move against an opposing Pokemon.
        if (AI_HasPartyMemberWithSuperEffectiveMove(battleSys, battleCtx, battler, 0x8, 2)) {
            return TRUE;
        }

        // 25% of the time, switch to a party member with an immunity to the last move that hit
        // this battler which also has a super-effective move against an opposing Pokemon.
        if (AI_HasPartyMemberWithSuperEffectiveMove(battleSys, battleCtx, battler, 0x4, 3)) {
            return TRUE;
        }
    }

    return FALSE;
}

int TrainerAI_PickCommand(BattleSystem *battleSys, int battler)
{
    // must declare C89-style to match
    int i;
    u8 battler1, battler2;
    u32 battleType;
    int end;
    Pokemon *mon;
    BattleContext *battleCtx = battleSys->battleCtx;
    battleType = BattleSystem_GetBattleType(battleSys);

    if ((battleType & BATTLE_TYPE_TRAINER) || BattleSystem_GetBattlerSide(battleSys, battler) == BATTLE_SIDE_PLAYER) {
        if (TrainerAI_ShouldSwitch(battleSys, battleCtx, battler)) {
            // If this is a switch which should use the post-KO switch logic, then do so.
            // If there is no valid battler, pick the first one in party order.
            if (battleCtx->aiSwitchedPartySlot[battler] == 6) {
                if ((i = BattleAI_PostKOSwitchIn(battleSys, battler)) == 6) {
                    battler1 = battler;
                    if ((battleType & BATTLE_TYPE_TAG) || (battleType & BATTLE_TYPE_2vs2)) {
                        battler2 = battler1;
                    } else {
                        battler2 = BattleSystem_GetPartner(battleSys, battler);
                    }

                    end = BattleSystem_GetPartyCount(battleSys, battler);
                    for (i = 0; i < end; i++) {
                        mon = BattleSystem_GetPartyPokemon(battleSys, battler, i);

                        if (Pokemon_GetValue(mon, MON_DATA_HP, NULL) != 0
                            && i != battleCtx->selectedPartySlot[battler1]
                            && i != battleCtx->selectedPartySlot[battler2]
                            && i != battleCtx->aiSwitchedPartySlot[battler1]
                            && i != battleCtx->aiSwitchedPartySlot[battler2]) {
                            break;
                        }
                    }
                }

                battleCtx->aiSwitchedPartySlot[battler] = i;
            }

            return PLAYER_INPUT_PARTY;
        }

        // Check if the AI determines that it should use an item
        if (TrainerAI_ShouldUseItem(battleSys, battler)) {
            return PLAYER_INPUT_ITEM;
        }
    }

    return PLAYER_INPUT_FIGHT;
}

/**
 * @brief Determine if the AI should use an item on its active battler.
 *
 * Several buffers will be filled, if an item should be used:
 * 1. The item type (e.g., Full Restore, Potion, etc.)
 * 2. Any parameters for the item, e.g. what status condition it heals
 * 3. What item number is used
 *
 * The trainer's pocket of items will also be updated appropriately.
 *
 * @param battleSys
 * @param battler   The AI's battler.
 * @return          TRUE if an item should be used, FALSE if not.
 */
static BOOL TrainerAI_ShouldUseItem(BattleSystem *battleSys, int battler)
{
    int i;
    u8 aliveMons = 0;
    u16 item;
    u8 hpRestore;
    BOOL result;
    Party *party;
    Pokemon *mon;
    BattleContext *battleCtx = battleSys->battleCtx;
    AI_CONTEXT.usedItemCondition[battler >> 1] = 0;
    result = FALSE;

    // Don't let the AI partners ever use items in battle against trainers.
    if ((battleSys->battleType & BATTLE_TYPE_TRAINER_WITH_AI_PARTNER) == BATTLE_TYPE_TRAINER_WITH_AI_PARTNER
        && BattleSystem_GetBattlerType(battleSys, battler) == BATTLER_TYPE_PLAYER_SIDE_SLOT_2) {
        return result;
    }

    // Don't try to use items if it's illegal to do so.
    if (battleCtx->battleMons[battler].moveEffectsMask & MOVE_EFFECT_EMBARGO) {
        return result;
    }

    party = BattleSystem_GetParty(battleSys, battler);
    for (i = 0; i < Party_GetCurrentCount(party); i++) {
        mon = Party_GetPokemonBySlotIndex(party, i);

        if (Pokemon_GetValue(mon, MON_DATA_HP, NULL) != 0
            && Pokemon_GetValue(mon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_NONE
            && Pokemon_GetValue(mon, MON_DATA_SPECIES_OR_EGG, NULL) != SPECIES_EGG) {
            aliveMons++;
        }
    }

    for (i = 0; i < MAX_TRAINER_ITEMS; i++) {
        if (i == 0 || aliveMons <= AI_CONTEXT.trainerItemCounts[battler >> 1] - i + 1) {
            item = AI_CONTEXT.trainerItems[battler >> 1][i];

            if (item == ITEM_NONE) {
                continue;
            }

            if (item == ITEM_FULL_RESTORE) {
                if (battleCtx->battleMons[battler].curHP < (battleCtx->battleMons[battler].maxHP / 4)
                    && battleCtx->battleMons[battler].curHP) {
                    AI_CONTEXT.usedItemType[battler >> 1] = ITEM_AI_CATEGORY_FULL_RESTORE;
                    result = TRUE;
                }
            } else if (BattleSystem_GetItemData(battleCtx, item, ITEM_PARAM_HP_RESTORE)) {
                hpRestore = BattleSystem_GetItemData(battleCtx, item, ITEM_PARAM_HP_RESTORED);

                // Use an HP restore item if the battler is at less than 1/4 HP or if the full HP restore
                // value of the item would be used.
                if (hpRestore) {
                    if (battleCtx->battleMons[battler].curHP
                        && (battleCtx->battleMons[battler].curHP < (battleCtx->battleMons[battler].maxHP / 4)
                            || (battleCtx->battleMons[battler].maxHP - battleCtx->battleMons[battler].curHP) > hpRestore)) {
                        AI_CONTEXT.usedItemType[battler >> 1] = ITEM_AI_CATEGORY_RECOVER_HP;
                        result = TRUE;
                    }
                }
            } else if (BattleSystem_GetItemData(battleCtx, item, ITEM_PARAM_HEAL_SLEEP)) {
                if (battleCtx->battleMons[battler].status & MON_CONDITION_SLEEP) {
                    AI_CONTEXT.usedItemCondition[battler >> 1] |= FlagIndex(5);
                    AI_CONTEXT.usedItemType[battler >> 1] = ITEM_AI_CATEGORY_RECOVER_STATUS;
                    result = TRUE;
                }
            } else if (BattleSystem_GetItemData(battleCtx, item, ITEM_PARAM_HEAL_POISON)) {
                if ((battleCtx->battleMons[battler].status & MON_CONDITION_POISON)
                    || (battleCtx->battleMons[battler].status & MON_CONDITION_TOXIC)) {
                    AI_CONTEXT.usedItemCondition[battler >> 1] |= FlagIndex(4);
                    AI_CONTEXT.usedItemType[battler >> 1] = ITEM_AI_CATEGORY_RECOVER_STATUS;
                    result = TRUE;
                }
            } else if (BattleSystem_GetItemData(battleCtx, item, ITEM_PARAM_HEAL_BURN)) {
                if (battleCtx->battleMons[battler].status & MON_CONDITION_BURN) {
                    AI_CONTEXT.usedItemCondition[battler >> 1] |= FlagIndex(3);
                    AI_CONTEXT.usedItemType[battler >> 1] = ITEM_AI_CATEGORY_RECOVER_STATUS;
                    result = TRUE;
                }
            } else if (BattleSystem_GetItemData(battleCtx, item, ITEM_PARAM_HEAL_FREEZE)) {
                if (battleCtx->battleMons[battler].status & MON_CONDITION_FREEZE) {
                    AI_CONTEXT.usedItemCondition[battler >> 1] |= FlagIndex(2);
                    AI_CONTEXT.usedItemType[battler >> 1] = ITEM_AI_CATEGORY_RECOVER_STATUS;
                    result = TRUE;
                }
            } else if (BattleSystem_GetItemData(battleCtx, item, ITEM_PARAM_HEAL_PARALYSIS)) {
                if (battleCtx->battleMons[battler].status & MON_CONDITION_PARALYSIS) {
                    AI_CONTEXT.usedItemCondition[battler >> 1] |= FlagIndex(1);
                    AI_CONTEXT.usedItemType[battler >> 1] = ITEM_AI_CATEGORY_RECOVER_STATUS;
                    result = TRUE;
                }
            } else if (BattleSystem_GetItemData(battleCtx, item, ITEM_PARAM_HEAL_CONFUSION)) {
                if (battleCtx->battleMons[battler].statusVolatile & VOLATILE_CONDITION_CONFUSION) {
                    AI_CONTEXT.usedItemCondition[battler >> 1] |= FlagIndex(0);
                    AI_CONTEXT.usedItemType[battler >> 1] = ITEM_AI_CATEGORY_RECOVER_STATUS;
                    result = TRUE;
                }
                // Don't try to use any of these until after the first turn that a mon is in play.
            } else if ((battleCtx->battleMons[battler].moveEffectsData.fakeOutTurnNumber - battleCtx->totalTurns) >= 0) {
                if (BattleSystem_GetItemData(battleCtx, item, ITEM_PARAM_ATK_STAGES)) {
                    AI_CONTEXT.usedItemCondition[battler >> 1] = BATTLE_STAT_ATTACK;
                    AI_CONTEXT.usedItemType[battler >> 1] = ITEM_AI_CATEGORY_STAT_BOOSTER;
                    result = TRUE;
                } else if (BattleSystem_GetItemData(battleCtx, item, ITEM_PARAM_DEF_STAGES)) {
                    AI_CONTEXT.usedItemCondition[battler >> 1] = BATTLE_STAT_DEFENSE;
                    AI_CONTEXT.usedItemType[battler >> 1] = ITEM_AI_CATEGORY_STAT_BOOSTER;
                    result = TRUE;
                } else if (BattleSystem_GetItemData(battleCtx, item, ITEM_PARAM_SPATK_STAGES)) {
                    AI_CONTEXT.usedItemCondition[battler >> 1] = BATTLE_STAT_SP_ATTACK;
                    AI_CONTEXT.usedItemType[battler >> 1] = ITEM_AI_CATEGORY_STAT_BOOSTER;
                    result = TRUE;
                } else if (BattleSystem_GetItemData(battleCtx, item, ITEM_PARAM_SPDEF_STAGES)) {
                    AI_CONTEXT.usedItemCondition[battler >> 1] = BATTLE_STAT_SP_DEFENSE;
                    AI_CONTEXT.usedItemType[battler >> 1] = ITEM_AI_CATEGORY_STAT_BOOSTER;
                    result = TRUE;
                } else if (BattleSystem_GetItemData(battleCtx, item, ITEM_PARAM_SPEED_STAGES)) {
                    AI_CONTEXT.usedItemCondition[battler >> 1] = BATTLE_STAT_SPEED;
                    AI_CONTEXT.usedItemType[battler >> 1] = ITEM_AI_CATEGORY_STAT_BOOSTER;
                    result = TRUE;
                } else if (BattleSystem_GetItemData(battleCtx, item, ITEM_PARAM_ACC_STAGES)) {
                    AI_CONTEXT.usedItemCondition[battler >> 1] = BATTLE_STAT_ACCURACY;
                    AI_CONTEXT.usedItemType[battler >> 1] = ITEM_AI_CATEGORY_STAT_BOOSTER;
                    result = TRUE;
                } else if (BattleSystem_GetItemData(battleCtx, item, ITEM_PARAM_GUARD_SPEC)
                    && (battleCtx->sideConditionsMask[1] & SIDE_CONDITION_MIST) == FALSE) {
                    AI_CONTEXT.usedItemType[battler >> 1] = ITEM_AI_CATEGORY_GUARD_SPEC;
                    result = TRUE;
                }
            } else {
                // Unrecognized item type
                AI_CONTEXT.usedItemType[battler >> 1] = ITEM_AI_CATEGORY_MAX;
            }

            if (result == TRUE) {
                AI_CONTEXT.usedItem[battler >> 1] = item;
                AI_CONTEXT.trainerItems[battler >> 1][i] = 0;
            }
        }
    }

    return result;
}
