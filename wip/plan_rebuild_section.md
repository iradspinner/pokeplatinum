## The scoring rebuild (design of 2026-09-27, under way)

The headline score is a damage race that cannot see status or setup, so it
read the Galactic HQ B2F grunt above Officer Somnu's sleep team. Ian
approved a rebuild on 2026-09-27 that plays each fight out, turn by turn
and many times, and scores it by what the player loses. It replaces the
headline only when it agrees with his judgements
(`docs/oxide/pairwise-candidates.md`).

The simulator is `fightsim.py`, with the trainer's AI in `fightai.py`.
Damage comes from the calculator the scores already use, run once per fight
for every attacker, target and move, in each weather the fight can have.
Stat stages, burn, screens, critical hits, the roll and accuracy are then
applied as Generation 4 does, and so is status. The trainer chooses its
move the way the game's AI does, from its own flags, with the switch rules
and the post-faint pick (condensed from `docs/oxide/battle-ai/`). The
trainer's side is as the data has it, items included.

The player's side follows Ian's rules of 2026-09-27. It never holds a Life
Orb or a Choice item. Its best offensive item is a type booster, one per
type and only where the census finds one by the split; Leftovers and
Sitrus Berries go as the census counts them. Its moves are what each
Pokemon can have by the split (the capture rule, TMs and tutors), ranked
by their worth in play, and its status slot takes only a move the policy
uses. Each caught Pokemon has one of its regular abilities at random.

The player plays as Ian does (the Overseer's rules, 2026-09-27). The best
answer leads, and the move that finishes the foe soonest is used. It sets
up while the foe needs three or more hits to faint it, to +2 against a last
Pokemon and +4 with more to come. When the active Pokemon loses its
exchange, a bench member that wins it comes in, judged on the move the foe
aimed at the one it replaces. If none can take that move, it goes in
through a pivot that takes the move for a quarter of its HP or less. It
stalls out the foe's screens, Tailwind, a move's Trick Room or weather, and
a threat with four or fewer PP left, by trading places between Pokemon that
each take a fifth of their HP or less. It does this for up to 12 turns a
battle.

The player plans for the fight (Ian, 2026-09-27). The pool is the strongest
third of the split's side at the cap, plus what every run has by the split:
the starter, the gifts and eggs every run is handed, the trades that ask for
nothing, and the static battles, each as far as it evolves. A team holds
one Pokemon of each family and one starter. Candidate sixes are tried in a
pre-pass, and the best becomes the team; three candidates in four are drawn
at random, and the fourth leans toward the Pokemon that beat most of the
trainer's one on one:

| Pre-pass step | Sixes | Battles each |
|---|---|---|
| All candidates | 80 | 10 |
| The best eight | 8 | 40 more |
| The reading, on the one kept | 1 | 200 |

A single stage of ten battles picked lucky teams. On Somnu the true losses
of its pick swung from 0.16 to 0.63 a battle with the random seed.

The League split is played in two sections (Ian, 2026-09-27). Every fight
up to the Elite Four is at the Barry split's cap of 71. Each Elite Four
fight is at its own ace's level, since Ian levels only to the next fight's
ace:

| Aaron | Bertha | Flint | Lucian | Cynthia |
|---|---|---|---|---|
| 72 | 73 | 74 | 75 | 78 |

Double battles play as doubles: two slots a side, each filled from its own
trainer's party, spread moves at three quarters, and Barry beside the
player in the tag fights, driven by his own flags. Ian judged his pairs as
singles, so the fit plays them as singles.

A fight's reading is the mean number of the player's Pokemon lost, the
chance of losing three or more, the chance of a wipe, the share of battles
won, and the share of the team's HP spent. The last one separates the easy
fights, where nothing faints. The headline weights these onto Ian's 1-to-10
scale, fitted to 25 of his pairs and tested on the 15 held out. Ian's
grades are noisy by his own account, so the fit is kept simple and the
pairs it misses are read by hand.

FIT_HERE
