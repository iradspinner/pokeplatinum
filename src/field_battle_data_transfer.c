#include "field_battle_data_transfer.h"

#include <nitro.h>
#include <string.h>

#include "constants/battle.h"
#include "constants/heap.h"
#include "constants/narc.h"
#include "constants/overworld_weather.h"
#include "constants/pokemon.h"
#include "constants/string.h"
#include "generated/items.h"
#include "generated/species.h"

#include "struct_defs/chatot_cry.h"
#include "struct_defs/player_data.h"
#include "struct_defs/trainer.h"

#include "applications/pokemon_summary_screen/main.h"
#include "field/field_system.h"
#include "savedata/save_table.h"

#include "appearance.h"
#include "bag.h"
#include "battle_regulation.h"
#include "charcode_util.h"
#include "chatot_cry.h"
#include "comm_manager.h"
#include "communication_system.h"
#include "field_overworld_state.h"
#include "game_options.h"
#include "game_records.h"
#include "heap.h"
#include "journal.h"
#include "map_header.h"
#include "map_tile_behavior.h"
#include "message.h"
#include "pal_pad.h"
#include "party.h"
#include "player_avatar.h"
#include "pokedex.h"
#include "pokemon.h"
#include "poketch.h"
#include "rtc.h"
#include "save_player.h"
#include "savedata.h"
#include "string_gf.h"
#include "system.h"
#include "system_data.h"
#include "system_flags.h"
#include "system_vars.h"
#include "terrain_collision_manager.h"
#include "trainer_info.h"
#include "tv_segment.h"
#include "unk_0203266C.h"
#include "unk_020559DC.h"
#include "vars_flags.h"

#include "res/text/bank/location_names.h"

static int CalcTerrain(const FieldSystem *fieldSystem, enum BattleBackground background);
static void SetBackgroundAndTerrain(FieldBattleDTO *dto, const FieldSystem *fieldSystem);

FieldBattleDTO *FieldBattleDTO_New(enum HeapID heapID, u32 battleType)
{
    int i;
    FieldBattleDTO *dto = Heap_Alloc(heapID, sizeof(FieldBattleDTO));
    MI_CpuClear8(dto, sizeof(FieldBattleDTO));

    dto->battleType = battleType;
    dto->battleStatusMask = 0;
    dto->resultMask = 0;

    for (i = 0; i < MAX_BATTLERS; i++) {
        dto->trainerIDs[i] = 0;
        MI_CpuClear32(&dto->trainer[i], sizeof(Trainer));
    }

    dto->background = BACKGROUND_PLAIN;
    dto->terrain = TERRAIN_MAX;
    dto->mapLabelTextID = LocationNames_Text_MysteryZone;
    dto->timeOfDay = TIMEOFDAY_MORNING;
    dto->mapEvolutionMethod = 0;
    dto->visitedContestHall = TRUE;
    dto->metBebe = TRUE;
    dto->fieldWeather = OVERWORLD_WEATHER_CLEAR;

    for (i = 0; i < MAX_BATTLERS; i++) {
        dto->parties[i] = Party_New(heapID);
    }

    for (i = 0; i < MAX_BATTLERS; i++) {
        dto->trainerInfo[i] = TrainerInfo_New(heapID);
    }

    for (i = 0; i < MAX_BATTLERS; i++) {
        dto->chatotCries[i] = ChatotCry_New(heapID);
    }

    dto->bag = Bag_New(heapID);
    dto->pokedex = Pokedex_New(heapID);
    dto->options = Options_New(heapID);
    dto->captureAttempt = CaptureAttempt_New(heapID);
    dto->bagCursor = NULL;
    dto->subscreenCursorOn = NULL;
    dto->countSafariBalls = 0;
    dto->wiFiHistory = NULL;
    dto->records = NULL;
    dto->journalEntry = NULL;
    dto->rulesetMask = 0;

    RTCDate date;
    RTCTime time;
    GetCurrentDateTime(&date, &time);
    dto->seed = date.year
        + date.month * 0x100 * date.day * 0x10000
        + time.hour * 0x10000
        + (time.minute + time.second) * 0x1000000
        + gSystem.vblankCounter;

    if (CommSys_IsInitialized() == TRUE) {
        for (i = 0; i < CommSys_ConnectedCount(); i++) {
            dto->linkPlayerPositions[i] = sub_020362F4(i);
        }
        dto->networkID = CommSys_CurNetId();
    }

    MI_CpuClear8(&(dto->battleRecords), sizeof(BattleRecords));
    return dto;
}

FieldBattleDTO *FieldBattleDTO_NewSafari(enum HeapID heapID, int countSafariBalls)
{
    FieldBattleDTO *dto = FieldBattleDTO_New(heapID, BATTLE_TYPE_SAFARI);
    dto->countSafariBalls = countSafariBalls;
    return dto;
}

FieldBattleDTO *FieldBattleDTO_NewPalPark(enum HeapID heapID, int countParkBalls)
{
    FieldBattleDTO *dto = FieldBattleDTO_New(heapID, BATTLE_TYPE_PAL_PARK);
    dto->countSafariBalls = countParkBalls;
    return dto;
}

FieldBattleDTO *FieldBattleDTO_NewCatchingTutorial(enum HeapID heapID, const FieldSystem *fieldSystem)
{
    TrainerInfo *trainerInfo = SaveData_GetTrainerInfo(fieldSystem->saveData);
    Options *options = SaveData_GetOptions(fieldSystem->saveData);
    FieldBattleDTO *dto = FieldBattleDTO_New(heapID, BATTLE_TYPE_CATCH_TUTORIAL);
    MessageLoader *msgLoader = MessageLoader_Init(MSG_LOADER_LOAD_ON_DEMAND, NARC_INDEX_MSGDATA__PL_MSG, TEXT_BANK_COUNTERPART_NAMES, heapID);
    String *string = String_Init(TRAINER_NAME_LEN + 1, heapID);
    Pokemon *mon;

    MessageLoader_GetString(msgLoader, TrainerInfo_Gender(trainerInfo) ^ 1, string);
    TrainerInfo_SetName(dto->trainerInfo[BATTLER_PLAYER_1], String_GetData(string));
    String_Free(string);
    MessageLoader_Free(msgLoader);

    TrainerInfo_SetGender(dto->trainerInfo[BATTLER_PLAYER_1], TrainerInfo_Gender(trainerInfo) ^ 1);
    SetBackgroundAndTerrain(dto, fieldSystem);
    Options_Copy(options, dto->options);
    dto->timeOfDay = FieldSystem_GetTimeOfDay(fieldSystem);
    Bag_TryAddItem(dto->bag, ITEM_POKE_BALL, 20, heapID);

    mon = Pokemon_New(heapID);
    Pokemon_InitWith(mon, SystemVars_GetPlayerCounterpartStarter(SaveData_GetVarsFlags(fieldSystem->saveData)), 5, INIT_IVS_RANDOM, FALSE, 0, OTID_NOT_SHINY, 0);
    Party_AddPokemon(dto->parties[BATTLER_PLAYER_1], mon);
    Pokemon_InitWith(mon, SPECIES_BIDOOF, 2, INIT_IVS_RANDOM, FALSE, 0, OTID_NOT_SHINY, 0);
    Party_AddPokemon(dto->parties[BATTLER_ENEMY_1], mon);
    Heap_Free(mon);

    dto->pcBoxes = SaveData_GetPCBoxes(fieldSystem->saveData);
    dto->bagCursor = fieldSystem->bagCursor;
    dto->subscreenCursorOn = NULL;
    dto->records = SaveData_GetGameRecords(fieldSystem->saveData);
    dto->journalEntry = fieldSystem->journalEntry;
    dto->mapHeaderID = fieldSystem->location->mapHeaderID;

    FieldBattleDTO_CopyPlayerInfoToTrainerData(dto);

    return dto;
}

void FieldBattleDTO_Free(FieldBattleDTO *dto)
{
    int i;
    for (i = 0; i < 4; i++) {
        GF_ASSERT(dto->parties[i] != NULL);
        Heap_Free(dto->parties[i]);
    }

    for (i = 0; i < 4; i++) {
        GF_ASSERT(dto->trainerInfo[i] != NULL);
        Heap_Free(dto->trainerInfo[i]);
    }

    for (i = 0; i < 4; i++) {
        GF_ASSERT(dto->chatotCries[i] != NULL);
        Heap_Free(dto->chatotCries[i]);
    }

    Heap_Free(dto->bag);
    Heap_Free(dto->pokedex);
    Heap_Free(dto->options);
    CaptureAttempt_Free(dto->captureAttempt);
    Heap_Free(dto);
}

void FieldBattleDTO_AddPokemonToBattler(FieldBattleDTO *dto, Pokemon *src, int battler)
{
    GF_ASSERT(battler < MAX_BATTLERS);
    BOOL success = Party_AddPokemon(dto->parties[battler], src);
    GF_ASSERT(success);
}

void FieldBattleDTO_CopyPartyToBattler(FieldBattleDTO *dto, const Party *src, int battler)
{
    GF_ASSERT(battler < MAX_BATTLERS);
    Party_Copy(src, dto->parties[battler]);
}

void FieldBattleDTO_CopyTrainerInfoToBattler(FieldBattleDTO *dto, const TrainerInfo *src, int battler)
{
    GF_ASSERT(battler < MAX_BATTLERS);
    TrainerInfo_Copy(src, dto->trainerInfo[battler]);
}

void FieldBattleDTO_CopyChatotCryToBattler(FieldBattleDTO *dto, const ChatotCry *src, int battler)
{
    ChatotCry_Copy(dto->chatotCries[battler], src);
}

void FieldBattleDTO_InitFromGameState(FieldBattleDTO *dto, const FieldSystem *fieldSystem, SaveData *saveData, enum MapHeaderID mapHeaderID, JournalEntry *journalEntry, BagCursor *bagCursor, u8 *subscreenCursorOn)
{
    TrainerInfo *trainerInfo = SaveData_GetTrainerInfo(saveData);
    Party *party = SaveData_GetParty(saveData);
    Bag *bag = SaveData_GetBag(saveData);
    Pokedex *pokedex = SaveData_GetPokedex(saveData);
    ChatotCry *chatotCry = SaveData_GetChatotCry(saveData);
    Options *options = SaveData_GetOptions(saveData);
    FieldOverworldState *fieldOverworldState = SaveData_GetFieldOverworldState(saveData);

    if (fieldSystem != NULL) {
        SetBackgroundAndTerrain(dto, fieldSystem);
        dto->timeOfDay = FieldSystem_GetTimeOfDay(fieldSystem);
    } else {
        dto->background = MapHeader_GetBattleBG(mapHeaderID);
        dto->terrain = TERRAIN_BUILDING;

        GameTime *gameTime = SaveData_GetGameTime(saveData);
        dto->timeOfDay = TimeOfDayForHour(gameTime->time.hour);
    }

    FieldBattleDTO_CopyTrainerInfoToBattler(dto, trainerInfo, BATTLER_PLAYER_1);
    FieldBattleDTO_CopyPartyToBattler(dto, party, BATTLER_PLAYER_1);
    Bag_Copy(bag, dto->bag);
    Pokedex_Copy(pokedex, dto->pokedex);
    Options_Copy(options, dto->options);
    FieldBattleDTO_CopyChatotCryToBattler(dto, chatotCry, BATTLER_PLAYER_1);

    dto->pcBoxes = SaveData_GetPCBoxes(saveData);
    dto->mapLabelTextID = MapHeader_GetMapLabelTextID(mapHeaderID);
    dto->mapEvolutionMethod = MapHeader_GetMapEvolutionMethod(mapHeaderID);
    dto->visitedContestHall = PokemonSummaryScreen_ShowContestData(saveData);
    dto->metBebe = SystemFlag_CheckMetBebe(SaveData_GetVarsFlags(saveData));
    dto->fieldWeather = FieldOverworldState_GetWeather(fieldOverworldState);

    // Oxide: battles in Flint's room start in harsh sun that never runs out,
    // as Bertha's start in a sandstorm (Ian, 2026-12-25). No map weather
    // means harsh sun, so the room keeps its falling ash on the field and
    // only the battle is told otherwise.
    if (mapHeaderID == MAP_HEADER_POKEMON_LEAGUE_FLINT_ROOM) {
        dto->fieldWeather = OVERWORLD_WEATHER_HARSH_SUN;
    }

    dto->bagCursor = bagCursor;
    dto->subscreenCursorOn = subscreenCursorOn;
    dto->poketch = SaveData_GetPoketch(saveData);
    dto->wiFiHistory = SaveData_WiFiHistory(saveData);
    dto->records = SaveData_GetGameRecords(saveData);
    dto->journalEntry = journalEntry;
    dto->palPad = SaveData_GetPalPad(saveData);
    dto->mapHeaderID = mapHeaderID;
    dto->saveData = saveData;
}

void FieldBattleDTO_Init(FieldBattleDTO *dto, const FieldSystem *fieldSystem)
{
    FieldBattleDTO_InitFromGameState(dto, fieldSystem, fieldSystem->saveData, fieldSystem->location->mapHeaderID, fieldSystem->journalEntry, fieldSystem->bagCursor, fieldSystem->battleSubscreenCursorOn);
    FieldBattleDTO_CopyPlayerInfoToTrainerData(dto);
}

void FieldBattleDTO_InitWithNormalizedMonLevels(FieldBattleDTO *dto, const FieldSystem *fieldSystem, int level)
{
    int i;
    u32 levelBaseExp;
    TrainerInfo *trainerInfo = SaveData_GetTrainerInfo(fieldSystem->saveData);
    Party *party = SaveData_GetParty(fieldSystem->saveData);
    Bag *bag = SaveData_GetBag(fieldSystem->saveData);
    Pokedex *pokedex = SaveData_GetPokedex(fieldSystem->saveData);
    ChatotCry *chatotCry = SaveData_GetChatotCry(fieldSystem->saveData);
    Options *options = SaveData_GetOptions(fieldSystem->saveData);

    dto->background = BACKGROUND_INDOORS_1;
    dto->terrain = TERRAIN_BUILDING;

    FieldBattleDTO_CopyTrainerInfoToBattler(dto, trainerInfo, BATTLER_PLAYER_1);

    Pokemon *mon = Pokemon_New(HEAP_ID_FIELD2);
    Party_InitWithCapacity(dto->parties[BATTLER_PLAYER_1], Party_GetCurrentCount(party));
    for (i = 0; i < Party_GetCurrentCount(party); i++) {
        Pokemon_Copy(Party_GetPokemonBySlotIndex(party, i), mon);

        if (Pokemon_GetValue(mon, MON_DATA_LEVEL, NULL) != level && level != 0) {
            levelBaseExp = Pokemon_GetSpeciesBaseExpAt(Pokemon_GetValue(mon, MON_DATA_SPECIES, NULL), level);
            Pokemon_SetValue(mon, MON_DATA_EXPERIENCE, &levelBaseExp);
            Pokemon_CalcLevelAndStats(mon);
        }

        FieldBattleDTO_AddPokemonToBattler(dto, mon, BATTLER_PLAYER_1);
    }
    Heap_Free(mon);

    Bag_Copy(bag, dto->bag);
    Pokedex_Copy(pokedex, dto->pokedex);
    Options_Copy(options, dto->options);
    FieldBattleDTO_CopyChatotCryToBattler(dto, chatotCry, BATTLER_PLAYER_1);

    dto->pcBoxes = SaveData_GetPCBoxes(fieldSystem->saveData);
    dto->timeOfDay = FieldSystem_GetTimeOfDay(fieldSystem);
    dto->bagCursor = fieldSystem->bagCursor;
    dto->subscreenCursorOn = fieldSystem->battleSubscreenCursorOn;
    dto->poketch = SaveData_GetPoketch(fieldSystem->saveData);
    dto->wiFiHistory = SaveData_WiFiHistory(fieldSystem->saveData);
    dto->records = SaveData_GetGameRecords(fieldSystem->saveData);
    dto->journalEntry = fieldSystem->journalEntry;
    dto->palPad = SaveData_GetPalPad(fieldSystem->saveData);
    dto->mapHeaderID = fieldSystem->location->mapHeaderID;
    dto->saveData = fieldSystem->saveData;

    FieldBattleDTO_CopyPlayerInfoToTrainerData(dto);
}

void FieldBattleDTO_InitWithPartyOrder(FieldBattleDTO *dto, const FieldSystem *fieldSystem, const Party *party, const u8 *partyOrder)
{
    TrainerInfo *trainerInfo = SaveData_GetTrainerInfo(fieldSystem->saveData);
    Bag *bag = SaveData_GetBag(fieldSystem->saveData);
    Pokedex *pokedex = SaveData_GetPokedex(fieldSystem->saveData);
    ChatotCry *chatotCry = SaveData_GetChatotCry(fieldSystem->saveData);
    Options *options = SaveData_GetOptions(fieldSystem->saveData);
    const BattleRegulation *regulation = fieldSystem->battleRegulation;
    int i;
    Pokemon *mon;

    dto->background = BACKGROUND_INDOORS_1;
    dto->terrain = TERRAIN_BUILDING;

    FieldBattleDTO_CopyTrainerInfoToBattler(dto, trainerInfo, BATTLER_PLAYER_1);

    if (partyOrder == NULL) {
        FieldBattleDTO_CopyPartyToBattler(dto, party, BATTLER_PLAYER_1);
    } else {
        int numToCopy = 0;
        for (i = 0; i < MAX_PARTY_SIZE; i++) {
            if (partyOrder[i] != 0) {
                numToCopy++;
            }
        }

        if (numToCopy == 0) {
            FieldBattleDTO_CopyPartyToBattler(dto, party, BATTLER_PLAYER_1);
        } else {
            mon = Pokemon_New(HEAP_ID_FIELD2);
            Party_InitWithCapacity(dto->parties[BATTLER_PLAYER_1], numToCopy);
            for (i = 0; i < numToCopy; i++) {
                Pokemon_Copy(Party_GetPokemonBySlotIndex(party, partyOrder[i] - 1), mon);
                FieldBattleDTO_AddPokemonToBattler(dto, mon, BATTLER_PLAYER_1);
            }

            Heap_Free(mon);
        }
    }

    if (regulation) {
        if (BattleRegulation_GetRuleValue(regulation, BATTLE_REGULATION_RULE_MOVE_RESTRICTIONS)) {
            dto->rulesetMask = 1;
        }
    }

    Bag_Copy(bag, dto->bag);
    Pokedex_Copy(pokedex, dto->pokedex);
    Options_Copy(options, dto->options);
    FieldBattleDTO_CopyChatotCryToBattler(dto, chatotCry, BATTLER_PLAYER_1);

    dto->pcBoxes = SaveData_GetPCBoxes(fieldSystem->saveData);
    dto->timeOfDay = FieldSystem_GetTimeOfDay(fieldSystem);
    dto->bagCursor = fieldSystem->bagCursor;
    dto->subscreenCursorOn = fieldSystem->battleSubscreenCursorOn;
    dto->wiFiHistory = SaveData_WiFiHistory(fieldSystem->saveData);
    dto->records = SaveData_GetGameRecords(fieldSystem->saveData);
    dto->journalEntry = fieldSystem->journalEntry;
    dto->mapHeaderID = fieldSystem->location->mapHeaderID;
    dto->palPad = SaveData_GetPalPad(fieldSystem->saveData);
    dto->saveData = fieldSystem->saveData;

    if (sub_020326C4(CommManager_GetCommType())) {
        int unionAppearance = TrainerInfo_Appearance(trainerInfo);
        int unionGender = TrainerInfo_Gender(trainerInfo);

        dto->trainer[BATTLER_PLAYER_1].header.trainerType = Appearance_GetData(unionGender, unionAppearance, APPEARANCE_DATA_TRAINER_CLASS_2);
        CharCode_Copy(dto->trainer[BATTLER_PLAYER_1].name, TrainerInfo_Name(dto->trainerInfo[BATTLER_PLAYER_1]));
        dto->trainer[BATTLER_PLAYER_2] = dto->trainer[BATTLER_PLAYER_1];
    } else {
        FieldBattleDTO_CopyPlayerInfoToTrainerData(dto);
    }
}

void FieldBattleDTO_InitWithPartyOrderFromSave(FieldBattleDTO *dto, const FieldSystem *fieldSystem, const u8 *partyOrder)
{
    FieldBattleDTO_InitWithPartyOrder(dto, fieldSystem, SaveData_GetParty(fieldSystem->saveData), partyOrder);
}

// Platinum Oxide: held items restored after every battle (Ian, 2026-09-20).
// The save's party still holds each Pokemon as it went into battle until
// the battle's party is copied over it, so the items are read from there
// first. A Pokemon that comes out of battle holding nothing, having gone in
// with an item, gets that item back: a Berry it ate, a Focus Sash, a Weakness
// Policy or a seed it spent, and an item it lost to Knock Off, Thief, Covet,
// Bug Bite, Pluck, Fling or a Trick onto a foe holding nothing. A Pokemon that
// comes out holding a different item (a Trick or Switcheroo swap with a wild
// Pokemon, Thief into an empty hand from one, Pickup) keeps what it has, as
// before; a trainer's item cannot be taken (BattleSystem_IsTrainersItem). Each Pokemon is matched
// by its personality, not its slot.
typedef struct HeldItemsBeforeBattle {
    int count;
    u32 personality[MAX_PARTY_SIZE];
    u16 heldItem[MAX_PARTY_SIZE];
} HeldItemsBeforeBattle;

static void RememberHeldItems(Party *party, HeldItemsBeforeBattle *before)
{
    before->count = Party_GetCurrentCount(party);

    for (int i = 0; i < before->count; i++) {
        Pokemon *mon = Party_GetPokemonBySlotIndex(party, i);

        before->personality[i] = Pokemon_GetValue(mon, MON_DATA_PERSONALITY, NULL);
        before->heldItem[i] = Pokemon_GetValue(mon, MON_DATA_HELD_ITEM, NULL);
    }
}

// Whether the Pokemon with this personality is in the party, holding nothing.
static BOOL IsEmptyHanded(Party *party, u32 personality)
{
    for (int i = 0; i < Party_GetCurrentCount(party); i++) {
        Pokemon *mon = Party_GetPokemonBySlotIndex(party, i);

        if (Pokemon_GetValue(mon, MON_DATA_PERSONALITY, NULL) == personality) {
            return Pokemon_GetValue(mon, MON_DATA_HELD_ITEM, NULL) == ITEM_NONE;
        }
    }

    return FALSE;
}

// An item one of the player's Pokemon passed to its partner in a double battle
// is about to go back to its owner, so the partner goes back to what it held
// itself; otherwise there would be two of the item. A caught Pokemon is dealt
// with in the battle (BattleSystem_TakeBackLentItem).
static void TakeBackPassedItems(Party *party, const HeldItemsBeforeBattle *before)
{
    for (int i = 0; i < Party_GetCurrentCount(party); i++) {
        Pokemon *mon = Party_GetPokemonBySlotIndex(party, i);
        u16 held = Pokemon_GetValue(mon, MON_DATA_HELD_ITEM, NULL);
        u32 personality = Pokemon_GetValue(mon, MON_DATA_PERSONALITY, NULL);

        for (int j = 0; j < before->count; j++) {
            if (held == ITEM_NONE || before->personality[j] != personality || before->heldItem[j] == held) {
                continue;
            }

            for (int k = 0; k < before->count; k++) {
                if (before->heldItem[k] == held && IsEmptyHanded(party, before->personality[k])) {
                    u16 own = before->heldItem[j];
                    Pokemon_SetValue(mon, MON_DATA_HELD_ITEM, &own);
                    break;
                }
            }

            break;
        }
    }
}

static void RestoreSpentHeldItems(Party *party, const HeldItemsBeforeBattle *before)
{
    int count = Party_GetCurrentCount(party);

    TakeBackPassedItems(party, before);

    for (int i = 0; i < count; i++) {
        Pokemon *mon = Party_GetPokemonBySlotIndex(party, i);

        if (Pokemon_GetValue(mon, MON_DATA_HELD_ITEM, NULL) != ITEM_NONE) {
            continue;
        }

        u32 personality = Pokemon_GetValue(mon, MON_DATA_PERSONALITY, NULL);

        for (int j = 0; j < before->count; j++) {
            if (before->personality[j] == personality) {
                if (before->heldItem[j] != ITEM_NONE) {
                    u16 item = before->heldItem[j];
                    Pokemon_SetValue(mon, MON_DATA_HELD_ITEM, &item);
                }

                break;
            }
        }
    }
}

// Platinum Oxide: leaves the player only the Pokemon picked for this battle, in the
// order they were picked. Each hex digit of picks is a party slot counted from 1,
// the first pick lowest, as ScrCmd_GetPickedPokemon packs them. The rest of the party
// stays in the save, out of the battle's reach.
void FieldBattleDTO_KeepPickedPokemon(FieldBattleDTO *dto, const FieldSystem *fieldSystem, u16 picks)
{
    Party *party = SaveData_GetParty(fieldSystem->saveData);

    Party_InitWithCapacity(dto->parties[BATTLER_PLAYER_1], MAX_PARTY_SIZE);
    dto->countPicked = 0;

    for (; picks != 0 && dto->countPicked < MAX_PICKED_POKEMON; picks >>= 4) {
        u8 slot = (picks & 0xF) - 1;

        GF_ASSERT(slot < Party_GetCurrentCount(party));
        FieldBattleDTO_AddPokemonToBattler(dto, Party_GetPokemonBySlotIndex(party, slot), BATTLER_PLAYER_1);
        dto->pickedSlots[dto->countPicked++] = slot;
    }

    GF_ASSERT(dto->countPicked != 0);
}

// Puts the player's Pokemon back in the save's party after a battle. Picked ones go back
// to the slots they came from, and the ones that stayed out are as they were.
static void ReturnParty(const FieldBattleDTO *dto, Party *party)
{
    if (dto->countPicked == 0) {
        Party_Copy(dto->parties[BATTLER_PLAYER_1], party);
        return;
    }

    for (int i = 0; i < dto->countPicked; i++) {
        Pokemon_Copy(Party_GetPokemonBySlotIndex(dto->parties[BATTLER_PLAYER_1], i), Party_GetPokemonBySlotIndex(party, dto->pickedSlots[i]));
    }
}

void FieldBattleDTO_UpdateFieldSystem(const FieldBattleDTO *dto, FieldSystem *fieldSystem)
{
    TrainerInfo *trainerInfo = SaveData_GetTrainerInfo(fieldSystem->saveData);
    Party *party = SaveData_GetParty(fieldSystem->saveData);
    Bag *bag = SaveData_GetBag(fieldSystem->saveData);
    Pokedex *pokedex = SaveData_GetPokedex(fieldSystem->saveData);
    u16 *fieldSysSafariBalls = FieldOverworldState_GetSafariBallCount(SaveData_GetFieldOverworldState(fieldSystem->saveData));
    HeldItemsBeforeBattle heldItemsBefore;

    RememberHeldItems(party, &heldItemsBefore);

    TrainerInfo_Copy(dto->trainerInfo[BATTLER_PLAYER_1], trainerInfo);
    ReturnParty(dto, party);
    RestoreSpentHeldItems(party, &heldItemsBefore);
    Bag_Copy(dto->bag, bag);
    Pokedex_Copy(dto->pokedex, pokedex);

    *fieldSysSafariBalls = dto->countSafariBalls;
}

void FieldBattleDTO_UpdatePokedex(const FieldBattleDTO *dto, FieldSystem *fieldSystem)
{
    TrainerInfo *trainerInfo = SaveData_GetTrainerInfo(fieldSystem->saveData);
    Party *party = SaveData_GetParty(fieldSystem->saveData);
    Bag *bag = SaveData_GetBag(fieldSystem->saveData);
    Pokedex *pokedex = SaveData_GetPokedex(fieldSystem->saveData);

    Pokedex_Copy(dto->pokedex, pokedex);
}

static const enum BattleTerrain sTerrainForBackground[] = {
    [BACKGROUND_PLAIN] = TERRAIN_PLAIN,
    [BACKGROUND_WATER] = TERRAIN_WATER,
    [BACKGROUND_CITY] = TERRAIN_BUILDING,
    [BACKGROUND_FOREST] = TERRAIN_GRASS,
    [BACKGROUND_MOUNTAIN] = TERRAIN_MOUNTAIN,
    [BACKGROUND_SNOW] = TERRAIN_SNOW,
    [BACKGROUND_INDOORS_1] = TERRAIN_BUILDING,
    [BACKGROUND_INDOORS_2] = TERRAIN_BUILDING,
    [BACKGROUND_INDOORS_3] = TERRAIN_BUILDING,
    [BACKGROUND_CAVE_1] = TERRAIN_CAVE,
    [BACKGROUND_CAVE_2] = TERRAIN_CAVE,
    [BACKGROUND_CAVE_3] = TERRAIN_CAVE,
    [BACKGROUND_AARON] = TERRAIN_AARON,
    [BACKGROUND_BERTHA] = TERRAIN_BERTHA,
    [BACKGROUND_FLINT] = TERRAIN_FLINT,
    [BACKGROUND_LUCIAN] = TERRAIN_LUCIAN,
    [BACKGROUND_CYNTHIA] = TERRAIN_CYNTHIA,
    [BACKGROUND_DISTORTION_WORLD] = TERRAIN_DISTORTION_WORLD,
    [BACKGROUND_BATTLE_TOWER] = TERRAIN_BATTLE_TOWER,
    [BACKGROUND_BATTLE_FACTORY] = TERRAIN_BATTLE_FACTORY,
    [BACKGROUND_BATTLE_ARCADE] = TERRAIN_BATTLE_ARCADE,
    [BACKGROUND_BATTLE_CASTLE] = TERRAIN_BATTLE_CASTLE,
    [BACKGROUND_BATTLE_HALL] = TERRAIN_BATTLE_HALL,
};

static int CalcTerrain(const FieldSystem *fieldSystem, enum BattleBackground background)
{
    u8 behavior = TerrainCollisionManager_GetTileBehavior(fieldSystem, fieldSystem->location->x, fieldSystem->location->z);
    if (TileBehavior_IsIce(behavior)) {
        return TERRAIN_ICE;
    } else if (TileBehavior_IsTallGrass(behavior) || TileBehavior_IsVeryTallGrass(behavior)) {
        return TERRAIN_GRASS;
    } else if (TileBehavior_IsSand(behavior)) {
        return TERRAIN_SAND;
    } else if (TileBehavior_IsSnow(behavior)) {
        return TERRAIN_SNOW;
    } else if (TileBehavior_IsMud(behavior) || TileBehavior_IsMudWithGrass(behavior)) {
        return TERRAIN_GREAT_MARSH;
    } else if (TileBehavior_IsCaveFloor(behavior)) {
        return TERRAIN_CAVE;
    }

    if (TileBehavior_IsSurfable(behavior)) {
        return TERRAIN_WATER;
    }

    if (background < NELEMS(sTerrainForBackground)) {
        return sTerrainForBackground[background];
    }

    GF_ASSERT(FALSE);
    return TERRAIN_MAX;
}

static void SetBackgroundAndTerrain(FieldBattleDTO *dto, const FieldSystem *fieldSystem)
{
    PlayerData *player = FieldOverworldState_GetPlayerData(SaveData_GetFieldOverworldState(fieldSystem->saveData));
    dto->background = MapHeader_GetBattleBG(fieldSystem->location->mapHeaderID);
    if (player->playerState == PLAYER_AVATAR_SURFING) {
        dto->background = BACKGROUND_WATER;
    }

    dto->terrain = CalcTerrain(fieldSystem, dto->background);

    // Oxide: a town's backdrop is the paved arena, which vanilla never shows over tall grass,
    // since no vanilla town has any. A town's grass patch takes a route's backdrop instead.
    // Sunyshore's beach is sand with a cave floor's behaviour, because sand itself never
    // rolls for a wild Pokemon. No backdrop shows a beach, so it takes a route's,
    // as Route 222's beach next door does, and the ground is sand: Dusk Balls and Nature
    // Power must not read it as a cave.
    if (dto->background == BACKGROUND_CITY) {
        if (dto->terrain == TERRAIN_GRASS) {
            dto->background = BACKGROUND_PLAIN;
        } else if (dto->terrain == TERRAIN_CAVE) {
            dto->background = BACKGROUND_PLAIN;
            dto->terrain = TERRAIN_SAND;
        }
    }
}

void FieldBattleDTO_SetWaterTerrain(FieldBattleDTO *dto)
{
    dto->terrain = TERRAIN_WATER;
}

BOOL CheckPlayerWonBattle(u32 battleResult)
{
    switch (battleResult) {
    case BATTLE_RESULT_LOSE:
    case BATTLE_RESULT_DRAW:
        return FALSE;
    default:
        return TRUE;
    }
}

BOOL CheckPlayerLostBattle(u32 battleResult)
{
    switch (battleResult) {
    case BATTLE_RESULT_WIN:
    case BATTLE_RESULT_CAPTURED_MON:
        return FALSE;
    default:
        return TRUE;
    }
}

BOOL CheckPlayerDidNotCaptureWildMon(u32 battleResult)
{
    switch (battleResult) {
    case BATTLE_RESULT_CAPTURED_MON:
        return FALSE;
    default:
        return TRUE;
    }
}

void FieldBattleDTO_CopyPlayerInfoToTrainerData(FieldBattleDTO *dto)
{
    dto->trainer[BATTLER_PLAYER_1].header.trainerType = TrainerInfo_Gender(dto->trainerInfo[BATTLER_PLAYER_1]);
    CharCode_Copy(dto->trainer[BATTLER_PLAYER_1].name, TrainerInfo_Name(dto->trainerInfo[BATTLER_PLAYER_1]));
    dto->trainer[BATTLER_PLAYER_2] = dto->trainer[BATTLER_PLAYER_1];
}
