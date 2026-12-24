// The rules of docs/oxide/nuzlocke-rules.md and comeback-spin.md, one check for
// each, run against the game's own src/nuzlocke.c and nuzlocke_spin.c. Built and run by tools/oxide/test_nuzlocke.py.
#include <stdio.h>
#include <string.h>

#include "../../../src/nuzlocke.c"
#include "../../../src/nuzlocke_spin.c"

#include "test_data.h" // sTestLevelCaps and sTestMapLabels, read from the game's own tables

static SaveData sSave;
static int sFailed, sPassed;

SaveData *SaveData_Ptr(void)
{
    return &sSave;
}

u32 BoxPokemon_GetValue(BoxPokemon *boxMon, int param, void *dest)
{
    switch (param) {
    case MON_DATA_SPECIES:
        return boxMon->species;
    case MON_DATA_IS_EGG:
        return boxMon->isEgg;
    case MON_DATA_NUZLOCKE_PLACE:
        return boxMon->place;
    case MON_DATA_FALLEN:
        return boxMon->fallen;
    case MON_DATA_MET_LOCATION:
        return boxMon->metLocation;
    }
    abort();
}

void BoxPokemon_SetValue(BoxPokemon *boxMon, int param, const void *value)
{
    if (param == MON_DATA_NUZLOCKE_PLACE) {
        boxMon->place = *(const u8 *)value;
    } else if (param == MON_DATA_FALLEN) {
        boxMon->fallen = *(const u8 *)value;
    } else {
        abort();
    }
}

u32 Pokemon_GetValue(Pokemon *mon, int param, void *dest)
{
    return param == MON_DATA_HP ? mon->hp : BoxPokemon_GetValue(&mon->box, param, dest);
}

void Pokemon_LoadBaseSpeciesTable(u16 *dest)
{
    FILE *file = fopen(TEST_BASE_SPECIES_FILE, "rb");

    if (file == NULL || fread(dest, sizeof(u16), NATIONAL_DEX_COUNT + 1, file) != NATIONAL_DEX_COUNT + 1) {
        abort();
    }
    fclose(file);
}

u32 MapHeader_GetMapLabelTextID(enum MapHeaderID mapHeaderID)
{
    return sTestMapLabels[mapHeaderID];
}

u16 SystemVars_GetLevelCapSplit(VarsFlags *varsFlags)
{
    return *VarsFlags_GetVarAddress(varsFlags, VAR_LEVEL_CAP_SPLIT);
}

u8 SystemVars_GetLevelCapOfSplit(u16 split)
{
    return sTestLevelCaps[split];
}

static void Check(BOOL passed, const char *what)
{
    if (passed) {
        sPassed++;
    } else {
        sFailed++;
        printf("FAILED: %s\n", what);
    }
}

// A new game past the first Poke Balls with a Scorbunny, the rules on.
static void NewGame(void)
{
    memset(&sSave, 0, sizeof(sSave));
    sSave.varsFlags.starter = SPECIES_SCORBUNNY;
    sSave.party.count = 1;
    sSave.party.mons[0] = (Pokemon) { { .species = SPECIES_SCORBUNNY, .metLocation = LocationNames_Text_Route201 }, .hp = 20 };
    *VarsFlags_GetVarAddress(&sSave.varsFlags, VAR_ROUTE_202_STATE) = 1;
    Nuzlocke_SetOn(&sSave, TRUE);
}

static void Battle(enum MapHeaderID map, u16 species, u32 type, int result, u32 status)
{
    static Party foe, none;
    foe.count = 1;
    foe.mons[0].box.species = species;
    FieldBattleDTO dto = { type, status, result, map, { &sSave.party, &foe, &none, &none } };
    Nuzlocke_OnBattleEnd(&sSave, &dto);
}

static Pokemon *Catch(enum MapHeaderID map, u16 species)
{
    Pokemon *mon = &sSave.party.mons[sSave.party.count++];
    *mon = (Pokemon) { { .species = species }, .hp = 10 };
    Nuzlocke_OnObtained(&sSave, &mon->box, map);
    Battle(map, species, 0, BATTLE_RESULT_CAPTURED_MON, 0);
    return mon;
}

#include "spin.h"

int main(void)
{
    CheckSpin();

    NewGame();
    Check(!Nuzlocke_IsPlaceUsed(&sSave, PLACE_ROUTE_201), "the starter does not use Route 201 up");
    Check(!Nuzlocke_IsPlaceUsed(&sSave, PLACE_ROUTE_202), "a place starts open");

    Pokemon *first = Catch(MAP_HEADER_ROUTE_202, SPECIES_STARLY);
    Check(Nuzlocke_IsPlaceUsed(&sSave, PLACE_ROUTE_202), "a catch uses its place");
    Check(!Nuzlocke_IsPlaceUsed(&sSave, PLACE_ROUTE_203), "and no other");
    Check(!Nuzlocke_IsSecondCatch(&first->box) && Nuzlocke_GetPlaceOfMon(&first->box) == PLACE_ROUTE_202, "the first catch is the encounter");
    Pokemon *second = Catch(MAP_HEADER_ROUTE_202, SPECIES_SHINX);
    Check(Nuzlocke_IsSecondCatch(&second->box) && Nuzlocke_GetPlaceOfMon(&second->box) == PLACE_ROUTE_202, "a second catch is marked, and keeps its place");
    Check(!Nuzlocke_IsSecondCatch(&first->box), "and the first is not");

    Battle(MAP_HEADER_ROUTE_203, SPECIES_STARAPTOR, 0, BATTLE_RESULT_WIN, 0);
    Check(!Nuzlocke_IsPlaceUsed(&sSave, PLACE_ROUTE_203), "a duplicate's family does not use the place");
    sSave.boxes.mons[29][29].species = SPECIES_ABRA;
    Battle(MAP_HEADER_ROUTE_203, SPECIES_KADABRA, 0, BATTLE_RESULT_WIN, 0);
    Check(!Nuzlocke_IsPlaceUsed(&sSave, PLACE_ROUTE_203), "a duplicate in the last box counts");
    sSave.boxes.mons[0][0] = (BoxPokemon) { .species = SPECIES_BIDOOF, .isEgg = TRUE };
    Battle(MAP_HEADER_ROUTE_203, SPECIES_BIDOOF, BATTLE_TYPE_TRAINER, BATTLE_RESULT_WIN, 0);
    Check(!Nuzlocke_IsPlaceUsed(&sSave, PLACE_ROUTE_203), "a Trainer's Pokemon uses nothing");
    Battle(MAP_HEADER_ROUTE_203, SPECIES_BIDOOF, 0, BATTLE_RESULT_PLAYER_FLED, 0);
    Check(Nuzlocke_IsPlaceUsed(&sSave, PLACE_ROUTE_203), "running from a new Pokemon uses the place, its egg in the box or not");

    Catch(MAP_HEADER_ROUTE_204_SOUTH, SPECIES_VULPIX);
    Battle(MAP_HEADER_ROUTE_207, SPECIES_ALOLAN_NINETALES, 0, BATTLE_RESULT_WIN, 0);
    Check(!Nuzlocke_IsPlaceUsed(&sSave, PLACE_ROUTE_207), "a regional form is the same family");

    first->hp = 0;
    Battle(MAP_HEADER_ROUTE_202, SPECIES_BIDOOF, 0, BATTLE_RESULT_WIN, 0);
    Check(Nuzlocke_IsFallen(&first->box) && !Nuzlocke_IsFallen(&second->box), "only the fainted is fallen");
    first->hp = 30;
    Battle(MAP_HEADER_ROUTE_202, SPECIES_BIDOOF, 0, BATTLE_RESULT_WIN, 0);
    Check(Nuzlocke_IsFallen(&first->box), "and stays so once healed");
    second->hp = 0;
    Battle(MAP_HEADER_ROUTE_202, SPECIES_BIDOOF, BATTLE_TYPE_TRAINER, BATTLE_RESULT_LOSE, 0);
    Check(Nuzlocke_IsFallen(&second->box), "a Trainer's battle counts, lost too");
    Nuzlocke_SetOn(&sSave, FALSE);
    Check(!Nuzlocke_IsFallen(&second->box) && !Nuzlocke_IsSecondCatch(&second->box), "nothing shows with the rules off");
    Nuzlocke_SetOn(&sSave, TRUE);
    Check(Nuzlocke_IsFallen(&second->box) && Nuzlocke_IsSecondCatch(&second->box), "and it comes back with them");

    NewGame();
    sSave.party.mons[0].hp = 0;
    Battle(MAP_HEADER_ROUTE_201, SPECIES_PIPLUP, BATTLE_TYPE_TRAINER, BATTLE_RESULT_LOSE, BATTLE_STATUS_FIRST_BATTLE);
    Check(!Nuzlocke_IsFallen(&sSave.party.mons[0].box), "Barry's first battle kills nobody");
    Battle(MAP_HEADER_ROUTE_202, SPECIES_BIDOOF, BATTLE_TYPE_LINK, BATTLE_RESULT_LOSE, 0);
    Check(!Nuzlocke_IsFallen(&sSave.party.mons[0].box), "nor does a link battle");

    NewGame();
    *VarsFlags_GetVarAddress(&sSave.varsFlags, VAR_ROUTE_202_STATE) = 0;
    Battle(MAP_HEADER_ROUTE_201, SPECIES_STARLY, 0, BATTLE_RESULT_WIN, 0);
    Check(!Nuzlocke_IsPlaceUsed(&sSave, PLACE_ROUTE_201), "nothing counts before the first Poke Balls");
    Pokemon hatched = { { .species = SPECIES_MANAPHY } };
    *VarsFlags_GetVarAddress(&sSave.varsFlags, VAR_ROUTE_202_STATE) = 1;
    Nuzlocke_OnHatched(&sSave, &hatched, MAP_HEADER_ROUTE_209);
    Check(Nuzlocke_IsPlaceUsed(&sSave, PLACE_POKEMON_MANSION) && !Nuzlocke_IsPlaceUsed(&sSave, PLACE_ROUTE_209), "Manaphy is the Mansion's");
    hatched.box = (BoxPokemon) { .species = SPECIES_RIOLU };
    Nuzlocke_OnHatched(&sSave, &hatched, MAP_HEADER_ROUTE_209);
    Check(Nuzlocke_IsPlaceUsed(&sSave, PLACE_ROUTE_209), "another egg uses the place it hatches in");

    Check(Nuzlocke_GetPlaceOfMap(MAP_HEADER_MT_CORONET_1F_SOUTH) == PLACE_MT_CORONET_SOUTH && Nuzlocke_GetPlaceOfMap(MAP_HEADER_MT_CORONET_4F_ROOM_3) == PLACE_MT_CORONET_PEAK, "Mt. Coronet is five places");
    Check(Nuzlocke_GetPlaceOfMap(MAP_HEADER_ROUTE_205_NORTH) == PLACE_ROUTE_205 && Nuzlocke_GetPlaceOfMap(MAP_HEADER_ROUTE_205_SOUTH) == PLACE_ROUTE_205, "Route 205 is one");

    // An older save, the rules first turned on now.
    NewGame();
    Nuzlocke_SetOn(&sSave, FALSE);
    sSave.party.count = 3;
    sSave.party.mons[1].box = (BoxPokemon) { .species = SPECIES_STARLY, .metLocation = LocationNames_Text_Route202 };
    sSave.party.mons[2].box = (BoxPokemon) { .species = SPECIES_SHINX, .metLocation = LocationNames_Text_Route202 };
    sSave.boxes.mons[3][4] = (BoxPokemon) { .species = SPECIES_CLEFFA, .metLocation = LocationNames_Text_MtCoronet };
    sSave.poketch.enabled = TRUE;
    Nuzlocke_SetOn(&sSave, TRUE);
    Check(Nuzlocke_IsPlaceUsed(&sSave, PLACE_ROUTE_202) && !Nuzlocke_IsPlaceUsed(&sSave, PLACE_ROUTE_201), "an old save's catches use their places, its starter none");
    Check(!Nuzlocke_IsSecondCatch(&sSave.party.mons[2].box) && Nuzlocke_GetPlaceOfMon(&sSave.boxes.mons[3][4]) == NUZLOCKE_PLACE_NONE, "and nobody is accused on a guess");
    Check(sSave.poketch.hasNuzlockeApp, "the app comes with the rules");

    // The caps, played from start to end: they never go down, and each
    // mini-boss's own cap ends once it is beaten.
    NewGame();
    NuzlockeCap now, next;
    Check(Nuzlocke_GetCaps(&sSave, &now, &next) && now.level == 11 && now.honourFightNameID == PoketchNuzlocke_Text_Fight_barry_2 && next.level == 16 && next.honourFightNameID == 0, "Barry's 11 comes before Roark's 16");
    *VarsFlags_GetVarAddress(&sSave.varsFlags, VAR_ROUTE_203_RIVAL_STATE) = 1;
    Check(Nuzlocke_GetCaps(&sSave, &now, &next) && now.level == 16 && next.level == 20 && next.honourFightNameID == PoketchNuzlocke_Text_Fight_mars_1, "then Roark's 16, then Mars's 20");

    u8 last = 0;
    BOOL rises = TRUE;

    for (int split = 0; split < LEVEL_CAP_SPLIT_NONE; split++) {
        *VarsFlags_GetVarAddress(&sSave.varsFlags, VAR_LEVEL_CAP_SPLIT) = split;
        rises &= Nuzlocke_GetCaps(&sSave, &now, &next) && now.level >= last;
        rises &= next.level == 0 ? split == LEVEL_CAP_SPLIT_LEAGUE : next.level > now.level;
        last = now.level;
    }

    Check(rises, "the caps only go up, and the League's is the last");
    *VarsFlags_GetVarAddress(&sSave.varsFlags, VAR_LEVEL_CAP_SPLIT) = LEVEL_CAP_SPLIT_NONE;
    Check(!Nuzlocke_GetCaps(&sSave, &now, &next), "there is no cap after the Champion");

    printf("%d passed, %d failed\n", sPassed, sFailed);
    return sFailed != 0;
}
