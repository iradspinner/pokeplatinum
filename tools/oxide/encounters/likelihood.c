/* The Likelihood tab's engine: plays many nuzlocke runs to the League and
   counts who ends up with what. likelihood.py writes the world file it reads,
   builds it and reads its output; the rules are the box simulator's
   (simulate.py), written in C because a stable pair count needs hundreds of
   thousands of runs.

     likelihood WORLD style RUNS SEED STEER NOISE OUT
         a player who steers at the share STEER of the places, with a personal
         taste of spread NOISE on top of values.json
     likelihood WORLD hunt RUNS SEED FROM TO OUT
         a player set on one family, for each family FROM to TO-1

   One catch per place, and a family once caught never counts again. */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAX_PLACES 120
#define MAX_OPTIONS 100
#define MAX_SHARES 16
#define MAX_SPECIES 800
#define MAX_FAMILIES 400
#define SPLITS 12
#define REPEL_SPLITS 2
#define MARKS 4 /* the splits the pair counts are read at */

/* TABLE_LAND is a grass table a steering player compares, with or without a
   repel. WALK is the same grass with its three hours kept apart, for the player
   who takes what comes. PICK lets the player choose the member. */
enum { TABLE_LAND, OTHER, PICK, WALK };

typedef struct {
    int kind, split, repel, needs, n;
    int species[MAX_SHARES];
    double share[MAX_SHARES];
} Option;

typedef struct {
    int split, n;
    Option option[MAX_OPTIONS];
} Place;

static int nSpecies, nFamilies, nPlaces, nStarters;
static int familyOf[MAX_SPECIES], starters[8], marks[MARKS];
static double value[MAX_SPECIES], taste[MAX_SPECIES];
static Place places[MAX_PLACES];

/* Repels in hand by the end of Roark's split and of Gardenia's, simulate.py's
   EARLY_REPELS. After them the player has the switch, which never runs out. */
static const int earlyRepels[REPEL_SPLITS] = { 1, 3 };

/* One run's state. */
static char owned[MAX_FAMILIES];
static double bestSix[6], helps[MAX_FAMILIES];
static int hunted = -1, repelsUsed, nCaught;
static int caught[MAX_PLACES + 1], caughtSplit[MAX_PLACES + 1], caughtPlace[MAX_PLACES + 1], caughtOption[MAX_PLACES + 1];

static uint64_t rngA, rngB;

static double rnd(void)
{
    uint64_t a = rngA, b = rngB;
    rngA = b;
    a ^= a << 23;
    rngB = a ^ b ^ (a >> 17) ^ (b >> 26);
    return ((rngB + b) >> 11) * (1.0 / 9007199254740992.0);
}

static double gauss(void)
{
    return sqrt(-2 * log(1 - rnd())) * cos(6.283185307179586 * rnd());
}

/* What an option is worth to this player now: the expected gain to the box,
   as simulate.py counts it, or, on a hunt, the odds of the hunted family first
   and then how far the catch clears that family's own tables. */
static double score(const Option *o)
{
    double weight = 0, sum = 0, best = 0, target = 0;

    if (o->kind == WALK || (o->needs >= 0 && !owned[o->needs])) {
        return 0;
    }
    for (int i = 0; i < o->n; i++) {
        int species = o->species[i], family = familyOf[species];
        double gain;

        if (owned[family]) {
            continue;
        }
        if (hunted >= 0) {
            gain = 1 + helps[family];
            if (family == hunted) {
                gain = 0;
                target += o->share[i];
            }
        } else {
            gain = taste[species];
            if (gain > bestSix[5]) {
                gain += 0.25 * (gain - bestSix[5]);
            }
        }
        if (gain > best) {
            best = gain;
        }
        weight += o->share[i];
        sum += gain * o->share[i];
    }
    if (weight <= 0) {
        return 0;
    }
    if (hunted >= 0 && target > 0) {
        return 1e6 * (o->kind == PICK ? 1 : target / weight) + sum / weight;
    }
    return o->kind == PICK ? best : sum / weight;
}

/* The Pokemon the option gives, or -1. A player who steers picks the member of
   a choice they like best; one who takes what comes picks any. */
static int roll(const Option *o, int steering)
{
    double weight = 0, r;
    int last = -1;

    if (o->kind == PICK && steering) {
        for (int i = 0; i < o->n; i++) {
            int species = o->species[i];
            if (familyOf[species] == hunted) {
                return species;
            }
            if (!owned[familyOf[species]] && (last < 0 || taste[species] > taste[last])) {
                last = species;
            }
        }
        return last;
    }
    for (int i = 0; i < o->n; i++) {
        if (!owned[familyOf[o->species[i]]]) {
            weight += o->share[i];
        }
    }
    r = rnd() * weight;
    for (int i = 0; i < o->n; i++) {
        if (!owned[familyOf[o->species[i]]]) {
            last = o->species[i];
            r -= o->share[i];
            if (r <= 0) {
                break;
            }
        }
    }
    return last;
}

static void take(int species, int split, int place, int option)
{
    double v = taste[species];

    if (species < 0) {
        return;
    }
    owned[familyOf[species]] = 1;
    caught[nCaught] = familyOf[species];
    caughtSplit[nCaught] = split;
    caughtPlace[nCaught] = place;
    caughtOption[nCaught++] = option;
    for (int i = 0; i < 6; i++) {
        if (v > bestSix[i]) {
            double x = bestSix[i];
            bestSix[i] = v;
            v = x;
        }
    }
}

/* The best option open by `now`, or with `later` the best that opens after it.
   A repel needs repelAllowed, and one that opens while Repels are counted is
   never waited for. */
static double bestOption(const Place *p, int now, int repelAllowed, int later, int *which)
{
    double best = 0;

    *which = -1;
    for (int i = 0; i < p->n; i++) {
        const Option *o = &p->option[i];
        double s;

        if (o->kind == WALK || (o->split > now) != later) {
            continue;
        }
        if (o->repel && (later ? o->split < REPEL_SPLITS : !repelAllowed)) {
            continue;
        }
        s = score(o);
        if (s > best) {
            best = s;
            *which = i;
        }
    }
    return best;
}

/* What an early repel would add at this place. */
static double repelGain(const Place *p, int now)
{
    double plain = 0, repel = 0;

    for (int i = 0; i < p->n; i++) {
        const Option *o = &p->option[i];
        double s;

        if (o->kind == WALK || o->split > now) {
            continue;
        }
        s = score(o);
        if (o->repel) {
            repel = s > repel ? s : repel;
        } else {
            plain = s > plain ? s : plain;
        }
    }
    return repel - plain;
}

static int givesNew(const Option *o)
{
    if (o->needs >= 0 && !owned[o->needs]) {
        return 0;
    }
    for (int i = 0; i < o->n; i++) {
        if (!owned[familyOf[o->species[i]]]) {
            return 1;
        }
    }
    return 0;
}

/* The player who takes what comes: any open grass at a random hour, and only
   where there is none a rod, a tree, a gift or a trade. */
static int walkInto(const Place *p, int now)
{
    for (int grass = 1; grass >= 0; grass--) {
        int open[MAX_OPTIONS], n = 0;

        for (int i = 0; i < p->n; i++) {
            int kind = p->option[i].kind;
            if (p->option[i].split <= now && (grass ? kind == WALK : kind == OTHER || kind == PICK)) {
                open[n++] = i;
            }
        }
        while (n) {
            int j = (int)(rnd() * n);
            if (givesNew(&p->option[open[j]])) {
                return open[j];
            }
            open[j] = open[--n];
        }
    }
    return -1;
}

static void run(double steer, double noise)
{
    char steers[MAX_PLACES];
    int due[MAX_PLACES], starter;
    double personal[MAX_FAMILIES];

    memset(owned, 0, sizeof(owned));
    memset(bestSix, 0, sizeof(bestSix));
    nCaught = repelsUsed = 0;
    for (int i = 0; i < nFamilies; i++) {
        personal[i] = noise > 0 ? noise * gauss() : 0;
    }
    for (int i = 0; i < nSpecies; i++) {
        taste[i] = value[i] + personal[familyOf[i]];
        taste[i] = taste[i] < 1 ? 1 : taste[i];
    }
    starter = starters[(int)(rnd() * nStarters)];
    for (int i = 0; i < nStarters; i++) {
        starter = familyOf[starters[i]] == hunted ? starters[i] : starter;
    }
    take(starter, 0, nPlaces, 0);
    for (int i = 0; i < nPlaces; i++) {
        steers[i] = rnd() < steer;
        due[i] = places[i].split;
    }

    /* Each split's new places in play order, then the places waited on. */
    for (int now = 0; now < SPLITS; now++) {
        for (int again = 0; again < 2; again++) {
            for (int i = 0; i < nPlaces; i++) {
                const Place *p = &places[i];
                int option, later, repelAllowed = 1;
                double best, bestLater;

                if (due[i] != now || again != (p->split != now)) {
                    continue;
                }
                if (hunted >= 0 && owned[hunted]) {
                    return;
                }
                if (!steers[i]) {
                    option = walkInto(p, now);
                    if (option >= 0) {
                        take(roll(&p->option[option], 0), now, i, option);
                        continue;
                    }
                    due[i] = SPLITS;
                    for (int k = 0; k < p->n; k++) {
                        if (p->option[k].split > now && p->option[k].split < due[i]) {
                            due[i] = p->option[k].split;
                        }
                    }
                    continue;
                }
                /* Counted Repels go where they add most among the split's
                   places still to come: its own, then those waited on. */
                if (now < REPEL_SPLITS) {
                    int left = earlyRepels[now] - repelsUsed;
                    double here = left > 0 ? repelGain(p, now) : 0;

                    for (int j = 0; here > 0 && left > 0 && j < nPlaces; j++) {
                        int waited = places[j].split != now;

                        if (due[j] == now && steers[j] && (waited > again || (waited == again && j > i)) && repelGain(&places[j], now) > here) {
                            left--;
                        }
                    }
                    repelAllowed = here > 0 && left > 0;
                }
                best = bestOption(p, now, repelAllowed, 0, &option);
                bestLater = bestOption(p, now, 0, 1, &later);
                /* simulate.py's DEFER_MARGIN; a hunt waits for any better odds. */
                if (later >= 0 && bestLater > best * (hunted >= 0 ? 1.0001 : 1.05)) {
                    due[i] = p->option[later].split;
                    continue;
                }
                if (option < 0) {
                    continue;
                }
                if (p->option[option].repel && now < REPEL_SPLITS) {
                    repelsUsed++;
                }
                take(roll(&p->option[option], 1), now, i, option);
            }
        }
    }
}

/* For a hunt: how much owning each other family lifts the hunted one's odds in
   its own tables, so earlier places can be spent clearing the way. */
static void planHunt(void)
{
    memset(helps, 0, sizeof(helps));
    for (int i = 0; i < nPlaces; i++) {
        double most[MAX_FAMILIES] = { 0 };

        for (int j = 0; j < places[i].n; j++) {
            const Option *o = &places[i].option[j];
            double target = 0, all = 0;

            if (o->kind == WALK) {
                continue;
            }
            for (int k = 0; k < o->n; k++) {
                all += o->share[k];
                target += familyOf[o->species[k]] == hunted ? o->share[k] : 0;
            }
            for (int k = 0; target > 0 && k < o->n; k++) {
                int family = familyOf[o->species[k]];
                double same = 0, lift;

                if (family == hunted) {
                    continue;
                }
                for (int m = 0; m < o->n; m++) {
                    same += familyOf[o->species[m]] == family ? o->share[m] : 0;
                }
                lift = target / (all - same) - target / all;
                lift *= target / all > 0.05 ? 1 : 0.3;
                most[family] = lift > most[family] ? lift : most[family];
            }
        }
        for (int f = 0; f < nFamilies; f++) {
            helps[f] += 100 * most[f];
        }
    }
}

static int readWorld(const char *path)
{
    FILE *f = fopen(path, "r");
    int ok;

    if (!f) {
        return 0;
    }
    ok = fscanf(f, "%d %d %d %d", &nSpecies, &nFamilies, &nPlaces, &nStarters) == 4
        && nSpecies <= MAX_SPECIES && nFamilies <= MAX_FAMILIES && nPlaces <= MAX_PLACES && nStarters <= 8;
    for (int i = 0; ok && i < MARKS; i++) {
        ok = fscanf(f, "%d", &marks[i]) == 1;
    }
    for (int i = 0; ok && i < nSpecies; i++) {
        ok = fscanf(f, "%d %lf", &familyOf[i], &value[i]) == 2;
    }
    for (int i = 0; ok && i < nStarters; i++) {
        ok = fscanf(f, "%d", &starters[i]) == 1;
    }
    for (int i = 0; ok && i < nPlaces; i++) {
        Place *p = &places[i];
        ok = fscanf(f, "%d %d", &p->split, &p->n) == 2 && p->n <= MAX_OPTIONS;
        for (int j = 0; ok && j < p->n; j++) {
            Option *o = &p->option[j];
            ok = fscanf(f, "%d %d %d %d %d", &o->kind, &o->split, &o->repel, &o->needs, &o->n) == 5 && o->n <= MAX_SHARES;
            for (int k = 0; ok && k < o->n; k++) {
                ok = fscanf(f, "%d %lf", &o->species[k], &o->share[k]) == 2;
            }
        }
    }
    fclose(f);
    return ok;
}

static void hunt(long runs, int from, int to, FILE *out)
{
    for (hunted = from; hunted < to && hunted < nFamilies; hunted++) {
        double best = 0;

        /* Two plans, with and without clearing the way; the better one counts. */
        for (int plan = 0; plan < 2; plan++) {
            long hits = 0;

            memset(helps, 0, sizeof(helps));
            if (plan) {
                planHunt();
            }
            for (long r = 0; r < runs; r++) {
                run(1, 0);
                hits += owned[hunted];
            }
            best = (double)hits / runs > best ? (double)hits / runs : best;
        }
        fprintf(out, "%d %.5f\n", hunted, best);
    }
}

static void style(long runs, double steer, double noise, FILE *out)
{
    static uint32_t bySplit[MAX_FAMILIES][SPLITS], source[MAX_FAMILIES][MAX_PLACES + 1][MAX_OPTIONS];
    /* both[m][a][b]: runs whose later catch of the two falls at or before mark
       m and after the mark before it; first[m][a][b]: b came before a. */
    static uint32_t both[MARKS][MAX_FAMILIES][MAX_FAMILIES], first[MARKS][MAX_FAMILIES][MAX_FAMILIES];

    for (long r = 0; r < runs; r++) {
        run(steer, noise);
        for (int i = 0; i < nCaught; i++) {
            int a = caught[i], mark = 0;

            bySplit[a][caughtSplit[i]]++;
            source[a][caughtPlace[i]][caughtOption[i]]++;
            while (mark < MARKS - 1 && caughtSplit[i] > marks[mark]) {
                mark++;
            }
            both[mark][a][a]++;
            for (int j = 0; j < i; j++) {
                both[mark][a][caught[j]]++;
                both[mark][caught[j]][a]++;
                first[mark][a][caught[j]]++;
            }
        }
    }
    for (int a = 0; a < nFamilies; a++) {
        fwrite(bySplit[a], 4, SPLITS, out);
    }
    for (int m = 0; m < MARKS; m++) {
        for (int a = 0; a < nFamilies; a++) {
            fwrite(both[m][a], 4, nFamilies, out);
        }
        for (int a = 0; a < nFamilies; a++) {
            fwrite(first[m][a], 4, nFamilies, out);
        }
    }
    for (int a = 0; a < nFamilies; a++) {
        for (int p = 0; p <= nPlaces; p++) {
            fwrite(source[a][p], 4, MAX_OPTIONS, out);
        }
    }
}

int main(int argc, char **argv)
{
    FILE *out;

    if (argc != 8 || !readWorld(argv[1])) {
        fprintf(stderr, "likelihood: bad arguments or world file\n");
        return 1;
    }
    out = fopen(argv[7], "wb");
    if (!out) {
        perror(argv[7]);
        return 1;
    }
    rngA = strtoull(argv[4], NULL, 10) * 0x9E3779B97F4A7C15ull + 1;
    rngB = ~rngA * 0xBF58476D1CE4E5B9ull;
    for (int i = 0; i < 20; i++) {
        rnd();
    }
    if (!strcmp(argv[2], "hunt")) {
        hunt(atol(argv[3]), atoi(argv[5]), atoi(argv[6]), out);
    } else {
        style(atol(argv[3]), atof(argv[5]), atof(argv[6]), out);
    }
    return fclose(out) ? 1 : 0;
}
