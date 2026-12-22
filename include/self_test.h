#ifndef POKEPLATINUM_SELF_TEST_H
#define POKEPLATINUM_SELF_TEST_H

/* Platinum Oxide: the self-playing test build (make selftest,
   docs/oxide/self-test.md). The ROM boots straight into battles that a program
   on the computer describes in gSelfTest, plays them from the choices given
   there, and logs what happened for that program to read. Nothing here is
   compiled into any other build. */

#ifdef OXIDE_SELFTEST

#include "constants/battle.h"
#include "constants/moves.h"
#include "constants/pokemon.h"

#define SELF_TEST_MAX_INPUTS 24
#define SELF_TEST_LOG_SIZE   0x5000

enum SelfTestState {
    SELF_TEST_IDLE = 0, // waiting for a test
    SELF_TEST_GO, // set from outside once the test is written
    SELF_TEST_RUNNING,
    SELF_TEST_SCRIPT_DONE, // a scripted battler was asked for a choice past its last one
    SELF_TEST_BATTLE_OVER,
};

enum SelfTestInputKind {
    SELF_TEST_INPUT_COMMAND = 0,
    SELF_TEST_INPUT_MOVE,
    SELF_TEST_INPUT_TARGET,
    SELF_TEST_INPUT_PARTY,
    SELF_TEST_INPUT_YES_NO,
};

enum SelfTestEvent {
    SELF_TEST_EVENT_MESSAGE = 1,
    SELF_TEST_EVENT_HP,
    SELF_TEST_EVENT_TURN,
    SELF_TEST_EVENT_AI_SCORES,
    SELF_TEST_EVENT_PARTY_MON,
    SELF_TEST_EVENT_ASSERT,
    SELF_TEST_EVENT_ASKED,
};

typedef struct SelfTestMon {
    u16 species;
    u8 level;
    u8 form;
    u16 ability; // 0 keeps the species' own
    u16 item;
    u16 moves[LEARNED_MOVES_MAX]; // the first 0 keeps the level-up moves
    u8 ivs;
    u8 nature;
    u8 gender; // 0xFF for any
    u8 unused;
    u16 hp; // 0 for full
    u16 unused2;
    u32 status;
} SelfTestMon;

typedef struct SelfTestInput {
    u8 action; // 1 to 4 a move, 5 to 10 a switch to party slot 0 to 5, 0 the end
    u8 target; // the battler plus 1, 0 for the one opposite
} SelfTestInput;

typedef struct SelfTest {
    u32 magic;
    u32 state;
    u32 battleType;
    u32 seed;
    u32 aiMask;
    u32 battleStatusMask;
    u32 fieldWeather;
    u32 logSize;
    u16 trainerIDs[MAX_BATTLERS]; // a trainer from res/, instead of the party below
    u8 partyCount[MAX_BATTLERS];
    u8 scripted[MAX_BATTLERS]; // 0 leaves the battler to the game's own AI
    u8 cursor[MAX_BATTLERS];
    u8 current[MAX_BATTLERS];
    u8 moveAsked[MAX_BATTLERS];
    SelfTestMon mons[MAX_BATTLERS][MAX_PARTY_SIZE];
    SelfTestInput inputs[MAX_BATTLERS][SELF_TEST_MAX_INPUTS];
    u8 log[SELF_TEST_LOG_SIZE];
} SelfTest;

struct BattleSystem;

extern SelfTest gSelfTest;

BOOL SelfTest_IsScripted(int battler);
void SelfTest_SetInputKind(int kind);
u8 SelfTest_NextInput(struct BattleSystem *battleSys, int battler);
void SelfTest_LogMessage(struct BattleSystem *battleSys, const u16 *chars);
void SelfTest_LogHP(struct BattleSystem *battleSys, int battler, int change);
void SelfTest_LogTurn(struct BattleSystem *battleSys);
void SelfTest_LogAIScores(int battler, const s8 *scores);
void SelfTest_LogAssert(u32 returnAddress);

#endif // OXIDE_SELFTEST

#endif // POKEPLATINUM_SELF_TEST_H
