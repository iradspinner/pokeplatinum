# The difficulty score of every fight

The Trainers tab gives each fight up to the end of the League a score from 0 to 100 (Ian, 2026-12-26). It says what the fight costs a good player who walks in without having looked it up. It orders fights, and it does not forecast what one will cost Ian, who looks teams up and rehearses bosses.

**To be redone with picked sixes** (Ian, 2026-12-27), after the patch that follows his alpha run; the tracker's Scheduled list has it. He plans every fight, so a score made with random sixes misleads him: a late fight still scores above an early one, but the order inside a split can be wrong, bosses most of all. What follows describes the scores as they are now.

`tools/oxide/balance/plrate.py` makes the scores and its opening text has the method: the scorer's three boxes at that point of the walk, 24 sixes on each drawn at random from the box's stronger half, two fights a six, played by the fast search at the game's own odds. The score comes from Ian's difficulty number, average faints plus 40 times the losing rate. Zero never costs a Pokemon, 100 is never won, and ten points more is a fight about twice as costly. On a straight scale the bosses took all the room and most trainers read 0. The scores are kept in `tools/oxide/balance/ratings.json`.

A boss's older reading, the best six after practice, is another scale. It stays on the boss's card as a second line and is not what the list sorts by.

The search looks 40 moves ahead of a decision where the boss readings look 160. Thirty singles read again at 160 kept their order (rank correlation 0.98) and came out about 7 points lower, 20 at most, so a score is a little hard on a player who thinks longer and two fights within a few points of each other are level. The three boxes agree with each other at 0.89 to 0.91.

**Doubles are estimates**, marked with a "~". The search plays singles only, so fightsim's simple player plays them, and its number is brought to the search's scale by what both did in the singles. Tried on singles left out of the fit, that lands within 4 points half the time and within 11 nine times in ten. A double can be further out, since the simulator's double battles still have the gaps listed in [simulator-gaps.md](simulator-gaps.md) (batch 15), which Ian left on 2026-10-21 until doubles are read in earnest.

**Hidden until the split is beaten** (Ian, 2026-12-26). The page reads the split from the watched save. A save on an older layout doesn't say, so everything stays hidden. "Show scores" opens them all and "Show this one" opens one, until the page is loaded again.

**Never on a box of Ian's own** (Ian, 2026-12-24), since that would tell him how hard a boss is for his run.

## Keeping them current

A score whose team has changed since is struck through. To read those again, on a machine that has a C compiler:

    PYTHONPATH=. python3 -m tools.oxide.balance.plrate --read
    PYTHONPATH=. python3 -m tools.oxide.balance.plrate --store

`--read` keeps its readings in `~/oxide-trials/ratings` and reads only what is missing or out of date. A new machine starts from nothing, which took a four-core cloud machine 40 minutes. A change to the encounters, a learnset or the simulator moves every score a little and strikes nothing through, so read everything again after a big one.
