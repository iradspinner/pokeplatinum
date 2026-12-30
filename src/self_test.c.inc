/* Platinum Oxide: the self-playing test build (include/self_test.h). It is
   included by main.c, so that the ROM's memory layout and linker script need no
   entry of their own. */

SelfTest gSelfTest;

extern const ApplicationManagerTemplate gBattleApplicationTemplate;

static u8 sSelfTestInputKind;
static u8 sSelfTestSubscreenCursorOn;
static FieldBattleDTO *sSelfTestDTO;
static ApplicationManager *sSelfTestBattle;

static void SelfTest_Put8(u32 value)
{
    if (gSelfTest.logSize < SELF_TEST_LOG_SIZE) {
        gSelfTest.log[gSelfTest.logSize++] = value;
    }
}

static void SelfTest_Put16(u32 value)
{
    SelfTest_Put8(value & 0xFF);
    SelfTest_Put8((value >> 8) & 0xFF);
}

static void SelfTest_Put32(u32 value)
{
    SelfTest_Put16(value & 0xFFFF);
    SelfTest_Put16(value >> 16);
}

BOOL SelfTest_IsScripted(int battler)
{
    return gSelfTest.scripted[battler];
}

void SelfTest_SetInputKind(int kind)
{
    sSelfTestInputKind = kind;
}

// Reads a battler's next choice and moves its place in the list on.
static u8 SelfTest_Advance(int battler)
{
    int cursor = gSelfTest.cursor[battler];

    if (cursor >= SELF_TEST_MAX_INPUTS || gSelfTest.inputs[battler][cursor].action == 0) {
        gSelfTest.state = SELF_TEST_SCRIPT_DONE;
        return 0;
    }

    gSelfTest.current[battler] = cursor;
    gSelfTest.cursor[battler]++;
    gSelfTest.moveAsked[battler] = FALSE;
    return gSelfTest.inputs[battler][cursor].action;
}

u8 SelfTest_NextInput(BattleSystem *battleSys, int battler)
{
    SelfTestInput *input = &gSelfTest.inputs[battler][gSelfTest.current[battler]];
    BattleContext *battleCtx = BattleSystem_GetBattleContext(battleSys);
    u8 action;

    SelfTest_Put8(SELF_TEST_EVENT_ASKED);
    SelfTest_Put8(battler);
    SelfTest_Put8(sSelfTestInputKind);

    switch (sSelfTestInputKind) {
    case SELF_TEST_INPUT_COMMAND:
        action = SelfTest_Advance(battler);
        // 1 is Fight and 3 is Pokemon in the battle menu.
        return action >= 5 ? 3 : 1;

    case SELF_TEST_INPUT_MOVE:
        // Asked twice for one choice, the game refused the move, so the next
        // choice in the list answers.
        if (gSelfTest.moveAsked[battler]) {
            SelfTest_Advance(battler);
            input = &gSelfTest.inputs[battler][gSelfTest.current[battler]];
        }

        gSelfTest.moveAsked[battler] = TRUE;
        return input->action >= 1 && input->action <= LEARNED_MOVES_MAX ? input->action : 1;

    case SELF_TEST_INPUT_TARGET:
        if (input->target) {
            return input->target;
        }

        return (battler ^ 1) + 1;

    case SELF_TEST_INPUT_PARTY: {
        Party *party = BattleSystem_GetParty(battleSys, battler);
        int partner = BattleSystem_GetPartner(battleSys, battler);

        // A switch chosen from the menu. A battler sent in for one that
        // fainted or was moved out by a move is the first that can fight.
        if (battleCtx->command == BATTLE_CONTROL_COMMAND_SELECTION_INPUT && input->action >= 5) {
            return input->action - 4;
        }

        for (int i = 0; i < Party_GetCurrentCount(party); i++) {
            if (i != battleCtx->selectedPartySlot[battler]
                && (partner == battler || i != battleCtx->selectedPartySlot[partner])
                && Pokemon_GetValue(Party_GetPokemonBySlotIndex(party, i), MON_DATA_HP, NULL) != 0) {
                return i + 1;
            }
        }

        return 1;
    }

    default:
        return 1;
    }
}

void SelfTest_LogMessage(BattleSystem *battleSys, const charcode_t *chars)
{
    BattleContext *battleCtx = BattleSystem_GetBattleContext(battleSys);

    SelfTest_Put8(SELF_TEST_EVENT_MESSAGE);

    for (int i = 0; i < MAX_BATTLERS; i++) {
        SelfTest_Put16(battleCtx->battleMons[i].curHP);
    }

    while (*chars != CHAR_EOS) {
        SelfTest_Put16(*chars++);
    }

    SelfTest_Put16(CHAR_EOS);
}

void SelfTest_LogHP(BattleSystem *battleSys, int battler, int change)
{
    BattleContext *battleCtx = BattleSystem_GetBattleContext(battleSys);

    SelfTest_Put8(SELF_TEST_EVENT_HP);
    SelfTest_Put8(battler);
    SelfTest_Put16(battleCtx->battleMons[battler].curHP);
    SelfTest_Put16(change);
}

void SelfTest_LogTurn(BattleSystem *battleSys)
{
    BattleContext *battleCtx = BattleSystem_GetBattleContext(battleSys);
    int maxBattlers = BattleSystem_GetMaxBattlers(battleSys);

    SelfTest_Put8(SELF_TEST_EVENT_TURN);
    SelfTest_Put8(battleCtx->totalTurns);
    SelfTest_Put8(maxBattlers);
    SelfTest_Put32(battleCtx->fieldConditionsMask);
    SelfTest_Put32(battleCtx->sideConditionsMask[0]);
    SelfTest_Put32(battleCtx->sideConditionsMask[1]);

    for (int i = 0; i < maxBattlers; i++) {
        BattleMon *mon = &battleCtx->battleMons[i];

        SelfTest_Put8(battleCtx->selectedPartySlot[i]);
        SelfTest_Put8(mon->level);
        SelfTest_Put16(mon->species);
        SelfTest_Put16(mon->ability);
        SelfTest_Put16(mon->heldItem);
        SelfTest_Put16(mon->curHP);
        SelfTest_Put16(mon->maxHP);
        SelfTest_Put16(mon->attack);
        SelfTest_Put16(mon->defense);
        SelfTest_Put16(mon->speed);
        SelfTest_Put16(mon->spAttack);
        SelfTest_Put16(mon->spDefense);
        SelfTest_Put32(mon->status);
        SelfTest_Put32(mon->statusVolatile);
        SelfTest_Put32(mon->moveEffectsMask);
        SelfTest_Put8(mon->type1);
        SelfTest_Put8(mon->type2);
        SelfTest_Put8(mon->formNum);

        for (int j = 0; j < NUM_BOOSTABLE_STATS; j++) {
            SelfTest_Put8(mon->statBoosts[j]);
        }

        for (int j = 0; j < LEARNED_MOVES_MAX; j++) {
            SelfTest_Put16(mon->moves[j]);
            SelfTest_Put8(mon->ppCur[j]);
        }
    }
}

void SelfTest_LogAIScores(int battler, const s8 *scores)
{
    SelfTest_Put8(SELF_TEST_EVENT_AI_SCORES);
    SelfTest_Put8(battler);

    for (int i = 0; i < LEARNED_MOVES_MAX; i++) {
        SelfTest_Put8(scores[i]);
    }
}

void SelfTest_LogAssert(u32 returnAddress)
{
    SelfTest_Put8(SELF_TEST_EVENT_ASSERT);
    SelfTest_Put32(returnAddress);
}

static void SelfTest_LogPartyMon(int battler, int slot, Pokemon *mon)
{
    SelfTest_Put8(SELF_TEST_EVENT_PARTY_MON);
    SelfTest_Put8(battler);
    SelfTest_Put8(slot);
    SelfTest_Put8(Pokemon_GetValue(mon, MON_DATA_LEVEL, NULL));
    SelfTest_Put8(Pokemon_GetValue(mon, MON_DATA_FORM, NULL));
    SelfTest_Put16(Pokemon_GetValue(mon, MON_DATA_SPECIES, NULL));
    SelfTest_Put16(Pokemon_GetValue(mon, MON_DATA_ABILITY, NULL));
    SelfTest_Put16(Pokemon_GetValue(mon, MON_DATA_HELD_ITEM, NULL));
    SelfTest_Put16(Pokemon_GetValue(mon, MON_DATA_HP, NULL));

    for (int i = 0; i < LEARNED_MOVES_MAX; i++) {
        SelfTest_Put16(Pokemon_GetValue(mon, MON_DATA_MOVE1 + i, NULL));
    }
}

static void SelfTest_AddMon(Party *party, const SelfTestMon *def)
{
    Pokemon *mon = Pokemon_New(HEAP_ID_FIELD2);
    u32 personality = def->nature;

    // A personality's remainder by 25 is its nature, so stepping by 25 looks
    // for the gender without losing it.
    if (def->gender != 0xFF) {
        for (int i = 0; i < 256 && Pokemon_GetGenderOf(def->species, personality) != def->gender; i++) {
            personality += 25;
        }
    }

    // A trainer ID equal to the personality's halves combined makes it shiny.
    Pokemon_InitWith(mon, def->species, def->level, def->ivs, TRUE, personality,
        def->shiny ? OTID_SET : OTID_NOT_SHINY, (personality >> 16) ^ (personality & 0xFFFF));

    if (def->form) {
        u8 form = def->form;
        Pokemon_SetValue(mon, MON_DATA_FORM, &form);
        Pokemon_CalcAbility(mon);
        Pokemon_CalcLevelAndStats(mon);
    }

    if (def->ability) {
        Pokemon_SetValue(mon, MON_DATA_ABILITY, &def->ability);
    }

    if (def->moves[0]) {
        for (int i = 0; i < LEARNED_MOVES_MAX; i++) {
            Pokemon_ResetMoveSlot(mon, def->moves[i], i);
        }
    }

    Pokemon_SetValue(mon, MON_DATA_HELD_ITEM, &def->item);

    if (def->hp) {
        Pokemon_SetValue(mon, MON_DATA_HP, &def->hp);
    }

    if (def->status) {
        Pokemon_SetValue(mon, MON_DATA_STATUS, &def->status);
    }

    Party_AddPokemon(party, mon);
    Heap_Free(mon);
}

static void SelfTest_StartBattle(SaveData *saveData)
{
    BOOL hasTrainer = FALSE;
    FieldBattleDTO *dto = FieldBattleDTO_New(HEAP_ID_FIELD2, gSelfTest.battleType);

    FieldBattleDTO_InitFromGameState(dto, NULL, saveData, MAP_HEADER_JUBILIFE_CITY, SaveData_GetJournal(saveData), BagCursor_New(HEAP_ID_FIELD2), &sSelfTestSubscreenCursorOn);
    Options_SetTextSpeed(dto->options, OPTIONS_TEXT_SPEED_FAST);
    Options_SetBattleScene(dto->options, OPTIONS_BATTLE_SCENE_OFF);
    Options_SetBattleStyle(dto->options, OPTIONS_BATTLE_STYLE_SET);
    dto->background = BACKGROUND_PLAIN;
    dto->terrain = TERRAIN_PLAIN;
    dto->fieldWeather = gSelfTest.fieldWeather;
    dto->battleStatusMask |= gSelfTest.battleStatusMask;

    for (int i = 0; i < MAX_BATTLERS; i++) {
        dto->trainerIDs[i] = gSelfTest.trainerIDs[i];
        hasTrainer |= dto->trainerIDs[i] != 0;
    }

    // The save is empty, so the player has no name. The copy below runs until it
    // finds the end of the name, and overwrites the battle's setup without one.
    static const charcode_t sPlayerName[TRAINER_NAME_LEN + 1] = { CHAR_A, CHAR_A, CHAR_EOS };
    TrainerInfo_SetName(dto->trainerInfo[BATTLER_PLAYER_1], sPlayerName);

    // It writes over the partner's trainer data too, so it comes before the
    // trainers are loaded, as in a real battle. After them, a partner fought
    // without its AI flags.
    FieldBattleDTO_CopyPlayerInfoToTrainerData(dto);

    if (hasTrainer) {
        Trainer_Encounter(dto, saveData, HEAP_ID_FIELD2);
    }

    for (int i = 0; i < MAX_BATTLERS; i++) {
        if (gSelfTest.partyCount[i] == 0) {
            continue;
        }

        Party_InitWithCapacity(dto->parties[i], MAX_PARTY_SIZE);

        for (int j = 0; j < gSelfTest.partyCount[i]; j++) {
            SelfTest_AddMon(dto->parties[i], &gSelfTest.mons[i][j]);
        }

        if ((i & 1) && gSelfTest.aiMask) {
            dto->trainer[i].header.aiMask = gSelfTest.aiMask;
        }
    }

    dto->seed = gSelfTest.seed;

    sSelfTestDTO = dto;
    sSelfTestBattle = ApplicationManager_New(&gBattleApplicationTemplate, dto, HEAP_ID_FIELD2);
}

static BOOL SelfTestApp_Init(ApplicationManager *appMan, int *state)
{
    Heap_Create(HEAP_ID_APPLICATION, HEAP_ID_FIELD2, HEAP_SIZE_FIELD2);
    gSelfTest.magic = 0x5453584F; // "OXST"
    gSelfTest.state = SELF_TEST_IDLE;
    return TRUE;
}

static BOOL SelfTestApp_Main(ApplicationManager *appMan, int *state)
{
    SaveData *saveData = ((ApplicationArgs *)ApplicationManager_Args(appMan))->saveData;

    if (sSelfTestBattle != NULL) {
        if (ApplicationManager_Exec(sSelfTestBattle)) {
            ApplicationManager_Free(sSelfTestBattle);
            sSelfTestBattle = NULL;

            for (int i = 0; i < MAX_BATTLERS; i++) {
                for (int j = 0; j < Party_GetCurrentCount(sSelfTestDTO->parties[i]); j++) {
                    SelfTest_LogPartyMon(i, j, Party_GetPokemonBySlotIndex(sSelfTestDTO->parties[i], j));
                }
            }

            gSelfTest.state = SELF_TEST_BATTLE_OVER;
        }
    } else if (gSelfTest.state == SELF_TEST_GO) {
        gSelfTest.state = SELF_TEST_RUNNING;
        SelfTest_StartBattle(saveData);
    }

    return FALSE;
}

static BOOL SelfTestApp_Exit(ApplicationManager *appMan, int *state)
{
    return TRUE;
}

static const ApplicationManagerTemplate sSelfTestAppTemplate = {
    .init = SelfTestApp_Init,
    .main = SelfTestApp_Main,
    .exit = SelfTestApp_Exit,
    .overlayID = FS_OVERLAY_ID_NONE,
};
