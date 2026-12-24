#ifndef POKEPLATINUM_CONSTANTS_NUZLOCKE_SPIN_H
#define POKEPLATINUM_CONSTANTS_NUZLOCKE_SPIN_H

// Platinum Oxide: what the comeback spin's counters find (src/nuzlocke_spin.c).
#define NUZLOCKE_SPIN_OFF      0 // the nuzlocke rules are off
#define NUZLOCKE_SPIN_CLEAN    1 // nobody has fallen
#define NUZLOCKE_SPIN_COUNTING 2 // some have, but too few for the next spin
#define NUZLOCKE_SPIN_READY    3
#define NUZLOCKE_SPIN_SPENT    4 // all of the run's spins are used

#define NUZLOCKE_SPIN_REELS 3

#endif // POKEPLATINUM_CONSTANTS_NUZLOCKE_SPIN_H
