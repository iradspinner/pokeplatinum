# Balance plan

> **Reference since 2026-10-13.** Open work for the balance track lives in the tracker's first page and its open work (`docs/oxide/tracker.md`; Ian made it the one home of open work). This doc keeps how the balance track works and its history; its own lists of next steps are no longer kept up to date.

> **The first scoring system's code was retired on 2026-10-13** (Ian's decision that day). B2's structural metrics, B3's pressure scores and B3b's reference seats, B4's level curve and split shape, B5's calibration, B6's audit with its levers and pairs, the team builder's estimate, the rescore and their stored results left `tools/oxide/balance/`, with the dead experiments (the learnset study's `learngen.py`, `learnwild.py`, `kaizoteams.py` and `kaizo_docs.py` among them), and the OxiDex lost the estimate and the old fight scale. The perfect-line scorer (`plgoal3.py` and the modules it runs, with Ian's difficulty number in `pldifficulty.py`) is the one measure of a fight. The calculator runner the scorer uses moved to `calc.py`, the census's trainer placement to `required.py`, and what the player can own and the wild slots to `pool.py`. The sections below describe the retired tools as they were; the last commit that has all of them, the OxiDex's estimate included, is `af6c3f6f64` (`git show af6c3f6f64:tools/oxide/balance/<file>`).

This was the balance track's status home until 2026-10-13. Ian put this session in charge of
balance on 2026-09-22, once element 4 had put most moves and species in the
tree. The file covers what "balanced" means for Oxide, how it gets measured,
the data behind it, and the order of work. Ian answered the scoping questions
the same day, and his answers are recorded below as decisions.

> **Cut to what still explains a tool on 2026-12-21** (the cleanup Ian approved). The full page, with every dated reading, finished step and answer, is [`archive/balance-plan-2026-12-21.md`](archive/balance-plan-2026-12-21.md).

## The target

Ian's scale runs from 1 to 10:

| Rating | Game |
|---|---|
| 1 | FireRed |
| 3 | vanilla Platinum |
| 6 | **Oxide's target**: a Drayano hack made very slightly easier |
| 7 | Renegade Platinum (Drayano) |
| 8 | Platinum Redux, normal mode |
| 8.5 | Platinum Redux, hardcore mode |
| 9.5 | Hardlove Gold |
| 10 | Platinum Kaizo, Run & Bun, Pokemon Null 1.2 |

**Ian's goals for reaching it** (2026-09-26). Oxide's peak fights are about
right: he is happy with the hardest fights B5 ranks, except perhaps Flint
and Byron. So the 6 is not reached by lowering the peak. The goals are:

1. curb the hyper-offense;
2. more fights in the middle of his fight scale (3 to 6 or 7) and fewer at
   the bottom (0 to 2);
3. bring in the added Pokemon, moves and abilities;
4. a balance pass over everything, so that nothing is comically untuned
   or unfun.

His fight scale is a second scale, separate from the one above: how hard
he can make a fight when he designs one. His ratings of sixteen fights
("What Ian's ratings showed") are on it.

**These goals gate two legendary encounters** (Ian, 2026-09-27). Valor
Cavern and Stark Mountain hold no legendary until the difficulty has risen
enough that more legendary-tier encounters would not inflate the quality
of the player's box. The tracker holds when the question goes back to him.

Ian named three more comparison points without a number: **Pokemon Odyssey**
as a good match for the target, though it is all double battles with many
type and move changes, and **Pokemon Unbound** and **Pokemon Insurgence** as
very slightly on the easy side. Ian confirmed the numbers this file had put on
them: Odyssey about 6, and Unbound (difficult mode, as he remembers it) and
Insurgence about 5 to 5.5.

Ian's rulings, 2026-09-22:

- **The 6 is judged as a nuzlocke under Oxide's rules**: hard level caps, no
  bag items in trainer battles, no EVs from battling, and captures by location
  name.
- **The curve ramps up slightly through the first two splits, then holds.**
  Roark's party goes to five Pokemon and Gardenia's to six (Ian confirmed
  that the five is a party size, not a rating). So Roark's fight sits a
  little under 6, Gardenia's reaches it, and every fight after is scored
  against 6.
- **Balance is the whole game, not only the opposition.** It covers trainers
  and AI, level caps, species stats, abilities, learnsets, TMs and tutors,
  item access by split (held items, marts, field items), and weather on
  routes and in gyms. The tracker's Phase 5 level-cap split design, TM pass
  and ability pass are therefore this track's work.
- **Maylene's cap is 39**, as the Level Caps sheet says. The caps are unevenly
  spread, and changing them is in this track's scope. The encounter tables stay
  at 38 until the cap redesign lands, and the encounter track then re-runs
  `cli evolve` once against the approved caps. The approved caps go to the
  Overseer, who hands them over.
- **More ordinary trainers should be required** (Ian, 2026-09-22). In the
  base ROM most route trainers can be walked around, and Ian wants that
  changed. It is a design pass of its own (trainer placement and sight
  lines), and B1e measures which trainers are avoidable today so the pass
  has a list to work from and a way to check its result.

Ian's rulings, 2026-09-23, after reading B3a:

- **A Choice item is weaker in play than its score, and Choice items should
  be rare in Oxide.** A Choice item locks its holder into one move, so the
  player can bait the lock, switch in something that walls that move, and
  win from there. B3a's finding that Choice Scarf bosses have almost no
  answers overstates them for that reason. The scores are not expected to
  model switching in full, but every table and report marks the Choice
  holders so the reader can discount them, and says that a Choice-locked
  boss plays weaker than its score. B3b, parked on `wip-balance-b3b`, adds
  one cheap adjustment (answers counting the lock). For the item pass and
  the trainer pass: Choice items are to be quite rare in Oxide, on both
  sides.
- **The rest of B3a's analysis stands.** Ian's next change to the base
  ROM's content was already going to be a slight nerf to Gardenia's
  Roserade. It is recorded here for the trainer design pass, and is not made
  in the balance tooling.

Ian's ruling, 2026-09-25 (`docs/oxide/battle-zone-plan.md` has the detail).
**Superseded** by the two Galactic splits below, HQ at 60 and then Galactic
at 65; the single Galactic split at 64 is kept here as the record.

- **A new split, Galactic, between Candice and Volkner.** It opens straight
  after Lake Acuity and holds the whole Battle Zone (the Fight Area,
  Routes 225 to 230, the Survival and Resort Areas, Stark Mountain) and
  the Galactic fights up to the Distortion World (Veilstone HQ, the Mt.
  Coronet climb, Spear Pillar). The caps are Candice 56, **Galactic 64**,
  **Volkner 68** (up from 62) and League 78. Heatran becomes a draw from the
  legendary pool; the Battleground's rematches are skipped for now and stay
  after the League. The balance tool now keeps Ian's caps itself
  (`fights.json`), since Galactic's and Volkner's run ahead of their bosses
  until the trainer pass.

Ian's answers, 2026-09-25, to the three open questions:

- **The Battle Zone comes down 18 levels**, not 14, to 55 to 60. It sits
  just before what is meant to be **the hardest stretch outside the Elite
  Four: the Galactic fights and the Mt. Coronet climb**, so the zone may
  run a little low. That also answers the curve's shape past Gardenia: it
  holds at the target, with a deliberate peak at the end of the Galactic
  split. By "the Galactic fights" Ian means everything from the Galactic
  Warehouse in Veilstone through the last fight with Cyrus: the warehouse,
  the HQ, the Mt. Coronet climb, Spear Pillar and the Distortion World.
- **IVs and natures matter, but they do not separate the ratings.** They
  make every number harder, and they come close to optimised even in games
  Ian rates 5 or 6. So B5 treats them as a floor Oxide must meet (it does:
  IVs near the ceiling, natures read as picked) rather than as a measure
  that moves a fight up the scale. Priority, speed control and recovery are
  weighted low, as B2 found.
- **B1e reads the routes as Ian played them**: Route 202's three trainers
  cannot be walked around, and Route 203's five, Route 206's nine and
  Route 218's four all can. He found the base ROM had far too few ordinary
  fights outside the gyms and bosses, and wants that addressed; the
  trainer placement pass is where it happens.

Ian's rulings, 2026-09-25, on the Galactic stretch and the base ROM:

- **Two Galactic splits: HQ at 60, then Galactic (the Battle Zone, the
  climb, Spear Pillar, the Distortion World) at 65**, with Volkner at 68.
  The tool knows both (2026-09-25, branch `balance-two-galactic-splits-v2`):
  the Warehouse and the HQ are the HQ split, closing on Cyrus 2; the Battle
  Zone, the climb, Spear Pillar and the Distortion World are Galactic,
  closing on Cyrus 3. The encounter design's split table still has one
  Galactic split at 64, which is the encounter track's to change.
- **The "[TESTING CHANGES]" teams in Ian's Boss Documentation sheet are
  Oxide's baseline.**
- **Test.nds is the base ROM.** The ROM Phase 3 carried over from was
  exported on 2026-08-11; Ian's work from 14 to 31 August (37 trainers, nine
  maps' events, six scripts, seven learnsets, Beautifly's record, the
  trainer names) was only in his DSPRE folder and in Test.nds, exported
  2026-08-31. The switch was carried over on branch
  `base-rom-2026-08-31`. Cyrus 2 and Cyrus 3's testing teams are in no ROM
  and were entered from the sheet. The six gift-house scripts Test.nds
  changed keep Oxide's versions, since Test.nds only reordered their gifts
  or made Sandgem roll, which Oxide already does. Two former dummy slots
  are now real trainers on the map (Officer Argo, Krystal), and the moved
  trainers make four more of them required (40, from 36).

Ian's rulings, 2026-09-27, on the Pocket PC:

- **Attrition lives in gauntlets.** The Pocket PC heals the party and works
  everywhere except in gauntlets: one-way areas the player must clear,
  beating a set number of trainers in a row, before leaving to heal. So
  outside a gauntlet every fight is scored from a healed party, as the
  scores already are, and any proposal that relies on attrition goes in a
  gauntlet. **This track proposes which areas become gauntlets and how
  many trainers each holds**, for Ian (the tracker's Phase 5 "Gauntlets"):
  proposed under design pass 5, "The gauntlet proposal".
- **Every PC loses its extras**: the free Move Reminder, the Online Shop,
  the Teleport System, Happiness Up, the PC move tutors (the shard tutors,
  Blast Burn and its kin and Draco Meteor from five badges) and the
  post-game resets. The tutors out in the world stay as in vanilla, and
  the TM and tutor pass works from them. The player's side reads the three
  shard-tutor houses (38 moves) but not the world's Draco Meteor or
  starter-move tutors, a gap that the tutor pass closes.
- Friendship evolutions move to methods that cannot be ground as easily;
  the encounter track proposes one per line.

Ian's rulings, 2026-09-27, on the Kaizo comparison (`docs/oxide/kaizo-comparison.md`,
"Ian's answers"):

- **Moves**: of Kaizo's numbers, only the report's short list comes in,
  as exceptions to the modern scale; the very large buffs stay out. So
  every setup move goes to 1 to 3 PP (Bulk Up, Cosmic Power, Stockpile,
  Focus Energy, Defend Order, and the new moves' Quiver Dance, Coil, Shell
  Smash, Hone Claws, Work Up, Shift Gear and the rest); the stat-lowering
  status moves take Kaizo's low PP (Screech, Metal Sound, Fake Tears,
  Charm, Feather Dance, Tickle and Captivate at 3 to 6, Sweet Scent at 2);
  every Generation 4 move whose priority changed later takes the modern
  value (Fake Out +3, Extreme Speed +2); Drill Peck, Megahorn, Dragon
  Claw, X-Scissor and Power Whip get the high critical ratio; six weak
  signature attacks (Octazooka, Mirror Shot, Magnet Bomb, Needle Arm,
  Poison Tail, Crush Claw) rise to about 80 to 90; and six mid attacks
  (Hyper Fang, Octazooka, Rock Climb, Sky Uppercut, Double Hit, Dragon
  Rush) go to 100 accuracy. Sleep moves and powders keep their accuracy.
  A cloud job writes the data. For the scores: PP changes nothing (the
  calculator carries none) and nor does the critical ratio (the scores
  leave critical hits out); the power, accuracy and priority changes
  stale only the fights where those moves appear, for an incremental
  rescore.
- **Learnsets** (answer 6 as Ian corrected it the same day): Kaizo's
  level-up lists are studied for when and why each move is given, and the
  rules become a generator that proposes lists inside Oxide's caps; the
  lists are not copied (design pass 3, "The learnset study").
  Strong moves may sit at level 1 on evolved stages, as Kaizo has them,
  which makes each worth a Heart Scale at the Move Relearner. No split has
  a ceiling on coverage power; the rescore judges each move. The move
  pool's first cut (below, design pass 3) goes into the same pass.

Ian's ruling, 2026-09-27: **the five Frontier Brains become optional
bosses**, Dahlia at the Veilstone Game Corner (Maylene's split), Darach at
the Pokemon Mansion (Wake's), Thorton at Fuego Ironworks (Byron's), and
tentatively Argenta at Pal Park (Byron's) and Palmer at the Resort Area's
entrance (Galactic's). Ian builds the teams, and this track scores each
draft as it comes, so he sees where it lands on his fight scale
(`b6.py --draft`, `--trick-room` for Thorton).

The first drafts (2026-09-27, `docs/oxide/frontier-brains.md`) name
species only, so each member is scored at the split's cap with the game's
own default moves for that level, no item and IVs of 30. That reads
softer than a finished team will, so these are a floor:

| Brain | Split (cap) | Safe switch-ins | On Ian's fight scale |
|---|---|---|---|
| Dahlia | Maylene (39) | 0.56 | about 5.3 |
| Darach | Wake (44) | 0.64 | about 4.7 |
| Thorton, under Trick Room | Byron (53) | 0.58 | about 5.1 |
| Argenta | Byron (53) | 0.54 | about 5.4 |
| Palmer | Galactic (65) | 0.21 | about 7.9 |

Dahlia's Wonder Room is not modelled, and Darach's double battle is scored
as singles, as every double is.

## What gets measured

Every metric is computed the same way for every hack, from that hack's own
data, per boss fight. The bosses are the gym leaders, rival fights, Galactic
admins and bosses, and the Elite Four and Champion. Filler trainers get the
same metrics, summed per split and weighted lower. In a nuzlocke a filler
trainer can still end a run, though, so the worst filler fight in each split
is reported on its own.

The first group of metrics is structural, cheap, and carries across every
game:

- party size;
- the ace's level against the split's cap, and against the previous boss;
- IVs and EVs;
- whether natures are chosen;
- the share of the party holding an item, and which items;
- the share that is fully evolved;
- base stat totals as a percentile of what the player can own by then;
- the AI flags;
- whether the fight is a double battle, and any weather it starts in;
- a move-quality count: setup, hazards, priority, speed control, recovery,
  and the number of types the party hits super effectively.

The second group scores pressure, which is what decides how hard a fight
plays. The damage calculator already runs on Oxide's data (encounter tool
M8 D5), and its engine also runs on each reference hack's data. It measures a
boss against the **player's side at that split**: every species obtainable
by then, at the cap, with average IVs and a neutral nature. Each one gets the
moves it can know by then (level-up at the cap, plus the TMs and tutors
reachable in that split) and the best held item it can have by then. For each
boss Pokemon, the tool reports:

- the share of the player's side it knocks out in one or two hits while
  moving first;
- the share of the player's side that does the same to it.

Rolled up, the first reads as "how much of what you could bring does this
fight threaten", and the second as "how many answers you have".

The yardstick is shared. Every hack's bosses are scored against **Oxide's**
player side at the matching split, so every score answers the same question:
"if this fight were in Oxide, how hard would it be?" That keeps a trainer's
difficulty separate from differences in each hack's wild encounters, which
is what tuning needs.

The third group is the level curve, for the cap design. For each split, the
tool works out the **natural level**: where a team of a nuzlocke's usual size
ends up after beating every trainer in the split, without grinding, using
Generation 4's experience formula. The cap and the natural level should sit
close together. A cap far above the natural level means grinding; one far
below means experience is wasted and the next split starts under-levelled.
The same curve is computed for Renegade, whose levels Oxide's caps came from.

Player-side levers are scored by what they change in the pressure scores. A
species' stat change, a TM moved one split earlier, an item made available
sooner, or route weather each move the share of the player's side that
answers a fight. That is how the player's side and the trainers' side get
balanced against the same target.

## Reference data

The calculator Oxide vendored (hzla's `Dynamic-Calc-Decomps`, MIT) has a
`backups/` folder, left out when it was vendored. It holds each supported
hack's species, moves and full trainer sets: level, IVs, nature, item,
ability, moves, AI flags and location. The rated hacks' files are pinned at
`~/roms/balance-refs/`, beside the other outside-the-repo copies, with
SHA-256 sums and provenance in `MANIFEST.txt`. They are parsed as JSON and
never run.

| File | Hack | Rating | Trainer sets |
|---|---|---|---|
| `pt.js` | vanilla Platinum | 3 | 1,873 |
| `rp.js` | Renegade Platinum | 7 | 2,823 |
| `platredux.js`, `platreduxhc.js` | Platinum Redux, normal and hardcore | 8 and 8.5 | 2,829 each |
| `hardlove.js` | Hardlove Gold | 9.5 | 1,871 |
| `pkv5h.js` | Platinum Kaizo | 10 | 3,077 |
| `null12.js` | Pokemon Null 1.2 | 10 | 2,282 |
| `run-and-bun-trainer-battles.xlsx` | Run & Bun | 10 | Ian's sheet |
| `unbound.js` | Pokemon Unbound, bosses only; difficult mode is the rated one | about 5 to 5.5 | 357 in difficult mode |
| `odyssey-4.1.1.gba` and `.hma.toml` | Pokemon Odyssey 4.1.1 | about 6 | 350 trainers, in the ROM |

Run & Bun comes from Ian's own sheet, not the calculator. It has one tab per
split, from Brawly to the League, with a block per trainer giving level, held
item, ability, nature and moves. So it is scored structurally, with pressure
where its species exist in Oxide's data. Sacred Gold and Blaze Black 2 Redux
are unrated and left out. FireRed is the scale's floor and needs no data.

Unbound's calculator file holds only bosses, about 95 trainers in each of its
three modes (difficult, expert, insane), so it calibrates the boss scores but
not filler. Odyssey is not in the calculator's data. It is a FireRed-based
ROM, and Ian's HexManiacAdvance metadata beside it gives the addresses and
layouts of its trainer table (350 trainers), species stats, level-up moves,
names and type chart, so B1 reads it straight from the ROM. Its move table is
not among the named anchors and has to be located. Because Odyssey is all
double battles, it needs the doubles version of the pressure score (spread
moves, two attackers at once). Oxide needs that anyway for its 34 double
trainer battles (wild doubles are dropped, Ian, 2026-09-29). Until the doubles score is checked,
Odyssey's weight in the fit is kept low. Insurgence is an RPG Maker game with
no data here, and Ian last played it long ago, so it is left out unless a
trainer list turns up.

Hacks built on other games (Hardlove, Null, Run & Bun) do not share
Platinum's bosses. They line up by milestone: badge number, then rivals and
villain bosses by the badge they fall between, then the Elite Four and
Champion.

## Calibration

The ratings set the weights: the composite score is fitted so that each
reference lands at Ian's rating, and "6" becomes a band of scores per
milestone.

Below Renegade's 7, the fit rests on vanilla at 3, Unbound at about 5 to 5.5
and Odyssey at about 6. Each of those is weaker than a Platinum hack would be:
Unbound has bosses only, and Odyssey is doubles only, on another game. So a
direct reading is still needed. After the Roark and Gardenia splits are tuned,
Ian's playtest of them reads the bottom of the ramp directly, and the band is
corrected to it before the later splits are tuned.

## Tooling

A new tool, `tools/oxide/balance/`, is built in the same way as the encounter
tool:

- a data layer that reads Oxide (trainers, species, learnsets, TMs, items,
  the split map) and each reference into one schema;
- a metrics engine;
- a report per split, with each boss's metrics beside the same fight in the
  references.

Damage comes from the vendored calculator's own engine, run headless in Node
from the vendored copy, so the tool and the calculator Ian uses give the same
numbers. The split map (which map, trainer, item ball, mart and TM falls in
which split) starts from the encounter tool's area and split data. The trainer
side comes from the field scripts that start each battle. Each milestone has
tests and a count anyone can rerun.

The tool does not simulate the AI choosing moves. Platinum's AI is not
Showdown's, and element 6 has documented how it actually picks. So the
pressure scores assume the boss's best move, which is a ceiling, and the
report says so. Ian's playtests remain the final gate. The scores aim the
changes and catch outliers, and they are recalibrated when Ian's feel
disagrees with them.

## The scoring rebuild (design of 2026-09-27)

The rebuild became the perfect-line scorer, whose reference is
`trainer-scoring-handoff.md` and `how-a-fight-is-read.md`; this section is
its first design. The two questions for Ian at its end are answered: the
player uses no items in battle, and an ordinary trainer is read with a six
picked for it (Ian, 2026-12-27; with random sixes until then).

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
uses. Each caught Pokemon has one of its regular abilities at random, never
one that sets or cancels weather (Ian, 2026-09-26: the player never
controls weather); a species whose regular slots hold only such abilities
(Tyranitar's Sand Stream, Hippowdon's, Abomasnow's Snow Warning) takes a
stand-in with no effect until the ability pass gives it one.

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
nothing, and the static battles (not Rotom, since a ghost caught first uses up
the Old Chateau's one capture; Ian, 2026-12-25), each as far as it evolves. A
team holds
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

Reading the traces of the fights the fit misses found two faults in the
player, both fixed. A Pokemon attacked with recoil or a crashing move that
would faint it: 26 of the player's 181 faints against Lucian were its own
Ceruledge's Flare Blitz, and 33 of 214 against Saturn 1 were Brave Bird,
Flare Blitz and a missed High Jump Kick. The player now takes another
attack when one does damage. And the player's Tyranitar set sand with Sand
Stream, against the weather ruling.

**Where the fit stands** (2026-09-27, all of the above in). It puts its
whole weight on the share of HP spent:

| Pairs agreeing with Ian | Count |
|---|---|
| Held out (the bar is 13) | 9 of 15 |
| All forty, by the headline | 26 of 40 |
| All forty, by Pokemon lost then HP | 24 of 40 |

Across the last four changes to the player it moved between 7 and 9 held
out and between 24 and 28 of the forty, so it is kept simple and not tuned
to the pairs; Ian judges some of his own as misjudged. The fourteen it
misses, read by hand:

| Pairs | Ian | The simulator | Why |
|---|---|---|---|
| 2, 4, 7, 11, 15, 17, 30, 31, 38, 39 | one ordinary trainer harder | both cost the planned six at most 0.12 Pokemon a battle and under a sixth of its HP | a six prepared from the strongest third has nothing at stake against these; Ian's grades come from a team that did not prepare for them |
| 16, Byron and Cyrus 1 | Byron a bit | Cyrus 1 by HP, Byron by Pokemon lost (0.69 to 0.54) | the weighting, not the reading |
| 37, Aaron and Flint | Aaron a bit | Flint, by a fifth of a point | within the noise |
| 22, Saturn 1 and Hesperid at Lake Valor | Hesperid, very close | Saturn 1 far harder (2.02 lost to 0.12) | half of Saturn 1's kills are Azelf's; Hesperid's danger is two Explosions, which Generation 4's AI rarely uses at high HP, and his levels of 49 to 52 meet a six at 56 |
| 36, Lucian and Bertha | Lucian a lot | Bertha (2.62 lost to 0.99) | a quarter of Bertha's kills are the permanent sandstorm finishing Pokemon the player never heals, and Lucian's three Choice items let the player bait a lock, the weakness Ian's own ruling names |

Two limits of the model bear on the last two rows: the player uses no
items in battle, and it plans a six for each fight. For Ian: whether his
grades of ordinary trainers assume a prepared team, which decides whether
they are read from a realistic box (the box mode) or from the planned six;
and whether the player heals with items in a boss fight.

