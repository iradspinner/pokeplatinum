// The comeback spin's half of main.c: the rules of docs/oxide/comeback-spin.md.
// Included by main.c, whose save, battles and Check it uses.

static int sTimeOfDay = TIMEOFDAY_MORNING;
static u8 sWild[256][TEST_WILD_SIZE];
static u8 sTypes[2048][2];

static void LoadFile(const char *path, void *dest, size_t size)
{
    FILE *file = fopen(path, "rb");

    if (file == NULL || fread(dest, 1, size, file) == 0) {
        abort();
    }
    fclose(file);
}

int GetTimeOfDay(void)
{
    return sTimeOfDay;
}

void NARC_ReadWholeMemberByIndexPair(void *dest, int narcID, int member)
{
    memcpy(dest, sWild[member], TEST_WILD_SIZE);
}

u32 SpeciesData_GetSpeciesValue(int species, int param)
{
    return sTypes[species][param == SPECIES_DATA_TYPE_2];
}

Pokemon *Pokemon_New(int heapID)
{
    return calloc(1, sizeof(Pokemon));
}

void Pokemon_InitWith(Pokemon *mon, u32 species, u32 level, u32 ivs, BOOL hasPersonality, u32 personality, u32 otIDSource, u32 otID)
{
    mon->box.species = species;
    mon->box.level = level;
    mon->hp = 10;
}

void Pokemon_SetCatchData(Pokemon *mon, TrainerInfo *trainerInfo, int ball, int metLocation, int metTerrain, int heapID)
{
    mon->box.metLocation = metLocation;
}

BOOL Party_AddPokemon(Party *party, Pokemon *mon)
{
    if (party->count == TEST_PARTY_SIZE) {
        return FALSE;
    }

    party->mons[party->count++] = *mon;
    return TRUE;
}

static int sNextBoxSlot;

// A Pokemon caught at a place, left in the PC, alive.
static BoxPokemon *Box(u32 place, u16 species)
{
    BoxPokemon *boxMon = &sSave.boxes.mons[sNextBoxSlot / MAX_MONS_PER_BOX][sNextBoxSlot % MAX_MONS_PER_BOX];
    sNextBoxSlot++;
    *boxMon = (BoxPokemon) { .species = species };
    TakeFromPlace(&sSave, boxMon, place);
    return boxMon;
}

// One that fell in a battle and was put back in the PC.
static BoxPokemon *Lose(u32 place, u16 species)
{
    BoxPokemon *boxMon = Box(place, species);
    Pokemon *mon = &sSave.party.mons[sSave.party.count++];

    *mon = (Pokemon) { *boxMon, .hp = 0 };
    Battle(MAP_HEADER_ROUTE_202, SPECIES_STARLY, BATTLE_TYPE_TRAINER, BATTLE_RESULT_WIN, 0);
    *boxMon = mon->box;
    sSave.party.count--;
    return boxMon;
}

static void NewSpinGame(u32 trainerID)
{
    NewGame();
    sNextBoxSlot = 0;
    sSave.trainerInfo.id = trainerID;
    sSave.party.mons[0].box.metLocation = LocationNames_Text_RowansBriefcase;
}

static BOOL IsState(u32 state, u32 number)
{
    u32 found;
    return NuzlockeSpin_GetState(&sSave, &found) == state && found == number;
}

static void SetSplit(int split)
{
    *VarsFlags_GetVarAddress(&sSave.varsFlags, VAR_LEVEL_CAP_SPLIT) = split;
}

static BOOL IsInGrass(int archiveID, u16 species)
{
    const WildEncounters *wild = (const WildEncounters *)sWild[archiveID];

    for (int i = 0; i < MAX_GRASS_ENCOUNTERS; i++) {
        if (wild->grassEncounters.encounters[i].species == species) {
            return TRUE;
        }
    }

    return FALSE;
}

static void CheckCount(void)
{
    NewSpinGame(1);
    Check(IsState(NUZLOCKE_SPIN_CLEAN, 0), "a clean run finds the machine dark");

    Lose(PLACE_ROUTE_202, SPECIES_BIDOOF);
    Check(IsState(NUZLOCKE_SPIN_COUNTING, 2), "one death leaves two to go");
    Box(PLACE_ROUTE_203, SPECIES_SHINX);
    Lose(PLACE_ROUTE_203, SPECIES_ABRA);
    Check(IsState(NUZLOCKE_SPIN_COUNTING, 2), "a second catch's death buys nothing");

    Pokemon *mon = &sSave.party.mons[0];
    mon->hp = 0;
    Battle(MAP_HEADER_ROUTE_202, SPECIES_STARLY, BATTLE_TYPE_TRAINER, BATTLE_RESULT_WIN, 0);
    Battle(MAP_HEADER_ROUTE_202, SPECIES_STARLY, BATTLE_TYPE_TRAINER, BATTLE_RESULT_WIN, 0);
    Check(IsState(NUZLOCKE_SPIN_COUNTING, 1), "a Pokemon counts once, however long it lies there");

    sSave.trainerInfo.badgeCount = 2;
    Lose(PLACE_ROUTE_204, SPECIES_BUDEW);
    Check(IsState(NUZLOCKE_SPIN_READY, 1), "the third death buys a spin with one reel, whatever Badges came before");
    sSave.trainerInfo.badgeCount = 3;
    Check(IsState(NUZLOCKE_SPIN_READY, 2), "a Badge lights another");
    sSave.trainerInfo.badgeCount = 8;
    Check(IsState(NUZLOCKE_SPIN_READY, 3), "up to three");
    sSave.trainerInfo.badgeCount = 2;
    Lose(PLACE_ROUTE_207, SPECIES_MACHOP);
    Check(IsState(NUZLOCKE_SPIN_READY, 1), "a death lights none");

    Nuzlocke_SetOn(&sSave, FALSE);
    Check(IsState(NUZLOCKE_SPIN_OFF, 0) && NuzlockeSpin_Turn(&sSave) == 0, "there is no spin with the rules off");
    Nuzlocke_SetOn(&sSave, TRUE);

    NuzlockeSpin_Turn(&sSave);
    NuzlockeSpin_GivePrize(&sSave, 0);
    Check(IsState(NUZLOCKE_SPIN_COUNTING, 4), "the next spin costs five, and a death while holding the last counts to it");

    for (int i = 0; i < 4; i++) {
        Lose(PLACE_OREBURGH_GATE + 4 + i, SPECIES_ZUBAT);
    }
    Check(IsState(NUZLOCKE_SPIN_READY, 1), "the second comes after eight");

    for (int i = 0; i < 7; i++) {
        Lose(PLACE_MT_CORONET_NORTH + i, SPECIES_ZUBAT);
    }
    sSave.trainerInfo.badgeCount = 5;
    NuzlockeSpin_Turn(&sSave);
    NuzlockeSpin_GivePrize(&sSave, 0);
    Check(IsState(NUZLOCKE_SPIN_READY, 1), "a third already paid for is held from then, with one reel");
    sSave.party.count = 1;
    NuzlockeSpin_Turn(&sSave);
    NuzlockeSpin_GivePrize(&sSave, 0);
    Check(IsState(NUZLOCKE_SPIN_SPENT, 0), "and there is no fourth");

    NewSpinGame(1);
    Box(PLACE_ROUTE_202, SPECIES_BIDOOF)->fallen = TRUE;
    Box(PLACE_ROUTE_203, SPECIES_SHINX)->fallen = TRUE;
    Box(PLACE_ROUTE_204, SPECIES_BUDEW)->fallen = TRUE;
    Check(IsState(NUZLOCKE_SPIN_READY, 1), "a save whose Pokemon fell before the spin existed has its spin");
}

static void CheckPrize(void)
{
    NewSpinGame(77);
    Lose(PLACE_ROUTE_202, SPECIES_BIDOOF);
    Lose(PLACE_ROUTE_203, SPECIES_SHINX);
    Lose(PLACE_ROUTE_207, SPECIES_MACHOP);
    sSave.trainerInfo.badgeCount = 2;
    Check(NuzlockeSpin_Turn(&sSave) == 3, "three reels turn");

    NuzlockeReel first[NUZLOCKE_SPIN_REELS];
    memcpy(first, sReels, sizeof(first));
    Check(first[0].place != first[1].place && first[1].place != first[2].place && first[0].place != first[2].place, "each reel is another fallen Pokemon's");
    memset(sReels, 0, sizeof(sReels));
    BoxPokemon moved = sSave.boxes.mons[0][0];
    sSave.boxes.mons[0][0] = sSave.boxes.mons[0][2];
    sSave.boxes.mons[0][2] = moved;
    NuzlockeSpin_Turn(&sSave);
    Check(memcmp(first, sReels, sizeof(first)) == 0, "a reset or a tidied box changes nothing");

    sSave.party.count = TEST_PARTY_SIZE;
    Check(!NuzlockeSpin_GivePrize(&sSave, 1) && IsState(NUZLOCKE_SPIN_READY, 3), "a full party keeps the spin");
    sSave.party.count = 1;
    Check(NuzlockeSpin_GivePrize(&sSave, 1), "the prize joins the party");

    BoxPokemon *prize = &sSave.party.mons[1].box;
    Check(prize->species == first[1].species && prize->level == first[1].level, "and is what the reel showed");
    Check(Nuzlocke_GetPlaceOfMon(prize) == first[1].place && !Nuzlocke_IsSecondCatch(prize) && Nuzlocke_IsPlaceUsed(&sSave, first[1].place), "it is its place's living catch, and the place stays used");
    Check(prize->metLocation == Nuzlocke_FindPlace(first[1].place)->nameID, "it says it was met there");

    // The replaced one is spoken for. Once the prize falls too, it sets a reel.
    static const u8 gifts[] = { PLACE_OREBURGH_CITY, PLACE_MINING_MUSEUM, PLACE_HEARTHOME_CITY, PLACE_POKEMON_DAY_CARE, PLACE_POKEMON_MANSION };
    for (int i = 0; i < NELEMS(gifts); i++) {
        Lose(gifts[i], SPECIES_VULLABY);
    }
    sSave.trainerInfo.badgeCount = 4;
    u32 turned = NuzlockeSpin_Turn(&sSave);
    BOOL again = FALSE;
    for (int i = 0; i < turned; i++) {
        again |= sReels[i].place == first[1].place;
    }
    Check(turned == 2 && !again, "a place whose prize lives sets no reel, nor does one with nothing wild");
    prize->fallen = TRUE;
    turned = NuzlockeSpin_Turn(&sSave);
    for (int i = 0; i < turned; i++) {
        again |= sReels[i].place == first[1].place;
    }
    Check(turned == 3 && again, "a fallen prize sets one like any other");

    // The starter.
    NewSpinGame(5);
    sSave.party.mons[0].hp = 0;
    Battle(MAP_HEADER_ROUTE_202, SPECIES_STARLY, BATTLE_TYPE_TRAINER, BATTLE_RESULT_WIN, 0);
    Lose(PLACE_OREBURGH_CITY, SPECIES_VULLABY);
    Box(PLACE_ROUTE_201, SPECIES_BIDOOF);
    *VarsFlags_GetVarAddress(&sSave.varsFlags, VAR_NUZLOCKE_SPIN) = 3;
    Check(NuzlockeSpin_Turn(&sSave) == 1 && sReels[0].place == NUZLOCKE_PLACE_STARTER && IsInGrass(encounters_route_201, sReels[0].species), "a fallen starter's reel holds Route 201's grass, its catch alive or not");
    NuzlockeSpin_GivePrize(&sSave, 0);
    prize = &sSave.party.mons[1].box;
    Check(prize->metLocation == LocationNames_Text_RowansBriefcase && Nuzlocke_GetPlaceOfMon(prize) == NUZLOCKE_PLACE_STARTER && !Nuzlocke_IsSecondCatch(prize), "and its prize takes the starter's own place");

    // Released.
    NewSpinGame(9);
    *Lose(PLACE_ROUTE_202, SPECIES_BIDOOF) = (BoxPokemon) { 0 };
    *Lose(PLACE_ROUTE_203, SPECIES_SHINX) = (BoxPokemon) { 0 };
    Lose(PLACE_ROUTE_207, SPECIES_MACHOP);
    sSave.trainerInfo.badgeCount = 2;
    Check(IsState(NUZLOCKE_SPIN_READY, 3) && NuzlockeSpin_Turn(&sSave) == 3 && sReels[0].place == PLACE_ROUTE_207, "the released still count, and their places come after those of the fallen in the PC");
}

// Many saves, to see what the reels hold and how often.
static void CheckReels(void)
{
    enum { SAVES = 20000 };
    static int seen[NATIONAL_DEX_COUNT + 1];
    const WildEncounters *route = (const WildEncounters *)sWild[encounters_route_207];
    BOOL onlyThere = TRUE, levels = TRUE;
    int total = 0;

    for (int id = 0; id < SAVES; id++) {
        NewSpinGame(id * 65537 + 11);
        Lose(PLACE_ROUTE_207, SPECIES_MANAPHY);
        *VarsFlags_GetVarAddress(&sSave.varsFlags, VAR_NUZLOCKE_SPIN) = 3;
        NuzlockeSpin_Turn(&sSave);
        seen[sReels[0].species]++;
        onlyThere &= IsInGrass(encounters_route_207, sReels[0].species);
    }
    Check(onlyThere, "a reel holds only its place's wild Pokemon");

    int odds[NATIONAL_DEX_COUNT + 1] = { 0 };
    BOOL close = TRUE;
    for (int i = 0; i < MAX_GRASS_ENCOUNTERS; i++) {
        u16 species = route->grassEncounters.encounters[i].species;
        if (sTypes[species][0] != TYPE_GHOST && sTypes[species][1] != TYPE_GHOST) {
            odds[species] += sGrassOdds[i];
            total += sGrassOdds[i];
        }
    }
    for (int species = 1; species <= NATIONAL_DEX_COUNT; species++) {
        double off = (double)seen[species] / SAVES - (double)odds[species] / total;
        close &= off < 0.015 && off > -0.015;
    }
    Check(close, "each as often as in its grass");

    // Every place, in every split, by day and by night: never a Ghost, never
    // a family the player had, and never a level or a table out of reach.
    BOOL noGhost = TRUE, noOwned = TRUE, inReach = TRUE;
    int empty = 0;
    for (int number = 1; number <= PLACE_SNOWPOINT_TEMPLE; number++) {
        for (int split = 0; split <= LEVEL_CAP_SPLIT_NONE; split++) {
            for (int id = 0; id < 40; id++) {
                NewSpinGame(id * 7919 + number);
                SetSplit(split);
                sTimeOfDay = id % 2 ? TIMEOFDAY_NIGHT : TIMEOFDAY_DAY;
                Lose(number, SPECIES_MANAPHY);
                *VarsFlags_GetVarAddress(&sSave.varsFlags, VAR_NUZLOCKE_SPIN) = 3;
                if (NuzlockeSpin_Turn(&sSave) == 0) {
                    empty++;
                    continue;
                }
                u16 won = sReels[0].species;
                noGhost &= sTypes[won][0] != TYPE_GHOST && sTypes[won][1] != TYPE_GHOST;
                levels &= sReels[0].level >= 2 && (split >= LEVEL_CAP_SPLIT_LEAGUE || sReels[0].level <= sTestLevelCaps[split]);
                sSave.pokedex.caught[won] = TRUE;
                if (NuzlockeSpin_Turn(&sSave) != 0) {
                    noOwned &= sReels[0].species != won;
                }
            }
        }
    }
    sTimeOfDay = TIMEOFDAY_MORNING;
    Check(noGhost, "never a Ghost, anywhere");
    Check(noOwned, "never one the player has had, released or not");
    Check(levels, "never above the level cap");
    printf("(%d of %d place, split and save trials had nothing to give)\n", empty, PLACE_SNOWPOINT_TEMPLE * (LEVEL_CAP_SPLIT_NONE + 1) * 40);

    for (int id = 0; id < 2000; id++) {
        NewSpinGame(id);
        Lose(PLACE_ROUTE_204, SPECIES_MANAPHY);
        *VarsFlags_GetVarAddress(&sSave.varsFlags, VAR_NUZLOCKE_SPIN) = 3;
        NuzlockeSpin_Turn(&sSave);
        inReach &= IsInGrass(encounters_route_204_south, sReels[0].species);
    }
    Check(inReach, "never from a part of the place the player has not reached");

    NewSpinGame(3);
    Lose(PLACE_TWINLEAF_TOWN, SPECIES_MANAPHY);
    *VarsFlags_GetVarAddress(&sSave.varsFlags, VAR_NUZLOCKE_SPIN) = 3;
    Check(NuzlockeSpin_Turn(&sSave) == 1 && sReels[0].level <= 9, "a place with no grass gives what the Old Rod does there");
}

static void CheckSpin(void)
{
    LoadFile(TEST_WILD_FILE, sWild, sizeof(sWild));
    LoadFile(TEST_TYPES_FILE, sTypes, sizeof(sTypes));
    _Static_assert(sizeof(WildEncounters) == TEST_WILD_SIZE, "the wild tables' size");

    CheckCount();
    CheckPrize();
    CheckReels();
}
