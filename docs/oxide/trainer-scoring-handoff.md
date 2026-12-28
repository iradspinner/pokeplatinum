# Trainer scoring: the handoff from the three-gym run

> **Reference since 2026-10-13.** Open work for the fight scorer lives in the tracker's first page and its open work (`docs/oxide/tracker.md`; Ian made it the one home of open work). This doc keeps how the fight scorer works and its history; its own lists of next steps are no longer kept up to date.

> **Retired on 2026-10-13** with the first scoring system (Ian approved retiring the dead experiments): the September line search `plines.py`, `plkaizo.py` and `kaizoteams.py`, `plrescore.py` with `test_pline.py` and `perfectline.json`, `ppairs.py`, `plgoal2.py`, `plpolicy.py` and `plspeed.py`. `plscore.py` keeps the fight preparation, `plstep3.py` the three-gym fixtures and `plstudy.py` the blind and section readings; their runners went with the line search. The calculator runner moved from `pressure.py` to `calc.py`. The balance plan's banner names the last commit that has them all.

> **Cut to what still explains a tool on 2026-12-21** (the cleanup Ian approved). The full page, with every dated reading, finished step and answer, is [`archive/trainer-scoring-handoff-2026-12-21.md`](archive/trainer-scoring-handoff-2026-12-21.md).

## The brief

This is the brief for the agent that takes over training Oxide's trainer
scorer. On 2026-09-30 Ian and the Oxide Overseer played Roark, Mars 1 and
Gardenia by hand on the fight simulator, as a fresh three-gym run optimised
toward Fantina's cap of 33, to learn what a scorer must know before it can be
trusted. Every mistake along the way was a rule the simulator or the planner
did not have. This document collects those rules, the lines that won, the
simulator's state, and Ian's answers on how the work is to be run.

## The job

The scorer's direction was first set in the balance plan
(`docs/oxide/balance-plan.md`); the standing rulings hold it today. A
fight's lines are ranked by win rate first and average faints second, with
the clean rate reported beside them (Ian, 2026-10-02, replacing the
clean-win rate of the first brief). Bosses are read with a planned team, and
since 2026-12-27 ordinary trainers too (random sixes before). The boss targets were set on 2026-10-04, once the
scorer read Roark sensibly (the standing rulings). These three fights are
the first bosses with hand-checked answers.

Make the scorer find lines at least as good as the hand-played ones, on the
same box, by planning in the simulator rather than by rules written for these
fights (Ian, 2026-10-01). The nine planning ideas below are its exam: it must
rediscover each without being told. Then use it on the bosses.

The first acceptance check is the three fights below. A line is judged on
three numbers together, never the clean rate alone (Ian, 2026-10-01): the
clean rate (won with no Pokemon fainting), the win rate (won at all) and the
death count (the mean number of the player's Pokemon that faint per fight,
over every fight played). The death count is what separates the gnarliest
fights. The bar is our hand-played lines rerun on the corrected AI at real
odds (Ian, 2026-10-02), 2,000 runs each on seeds from the harness's own
start; the scorer's line must match or beat ours on the whole of the three,
and every report to Ian shows all three side by side, with the very unlucky
fight beside them.

| Fight | Our line | Dice | Clean | Won | Deaths per fight |
|---|---|---|---|---|---|
| Roark | S12 | real odds | 1970/2000 | 2000/2000 | 0.015 |
| Roark | S12 | very unlucky | 1928/2000 | 1999/2000 | 0.043 |
| Roark | S12 | old budget | 1979/2000 | 2000/2000 | 0.011 |
| Mars 1 | S1, the PP stall | real odds | 1927/2000 | 2000/2000 | 0.037 |
| Mars 1 | S1, the PP stall | very unlucky | 1825/2000 | 2000/2000 | 0.089 |
| Mars 1 | S1, the PP stall | old budget | 1929/2000 | 2000/2000 | 0.036 |
| Gardenia | L1 | real odds | 301/2000 | 1197/2000 | 3.212 |
| Gardenia | L1 | very unlucky | 96/2000 | 602/2000 | 4.680 |
| Gardenia | L1 | old budget | 296/2000 | 1188/2000 | 3.284 |

Each figure comes from the harness script's own `run()` (`compare3.py`,
`mars2.py` and `gardenia4.py` in `~/oxide-trials/three-gym-run/`), which plays
every fight to its end and returns whether it was won and how many of the
player's Pokemon fainted, with the variant each script's `main()` uses, on
seeds counting up from its own start (2000, 7000, 9000). The tally script
beside them, `three_numbers.py`, takes the run count and the dice. Two
thousand runs, rather than the 200 of the first bar, because a rare wipe of
about 2% shows only about four times in 200 runs, with a standard error near
one percentage point, and about forty times in 2,000. The old-budget rows
match the first bar of 200 runs (199, 191 and 29 clean) on their first 200
seeds. The figures before the audit (Roark 199, Mars 1 198, Gardenia 57
clean) were measured on an AI that got many picks wrong, and no longer
count.

Beating our Gardenia line is welcome. Our planning there was not optimal: the
run that lost Vikavolt had a better play at turn 12 than our rules found
(Popplio takes the Rock Tomb and Icy Winds Shiftry out).

## The ground truth

The box was rolled area by area, as the run would meet it:

- **Encounter rules:** dupes re-rolled, one capture per location name, and
  honey trees counted (Ian).
- **Trades:** Charap's Popplio was taken for Finneon, and Kazza's Vullaby
  (nicknamed Kazza) for Blipbug.
- **Items:** only those the item census places before each fight. TMs are left
  out until the TM pass.
- **Evolutions:** held where a level-up move came earlier in the line:
  - Charmander to 25 for Fire Fang
  - Mareep to 28 for Discharge
  - Popplio to 31 for Scald
  - Grubbin one level, to 21, for Spark

The full box is in the harness README.

| Fight | Cap | Team | Line in brief | Clean wins | Played |
|---|---|---|---|---|---|
| Roark | 16 | Barboach, Steenee, Nidorino, Onix, Geodude (Quick Claw), Prinplup | Barboach Mud Bombs Nosepass. Steenee takes Lileep's Mega Drain and Play Nices it, and Nidorino finishes it. Barboach comes in on Geodude's Thunder Punch and Onix finishes Geodude. Onix Screeches and Rock Throws Cranidos | 199/200 | seed 30, clean |
| Mars 1 | 22 (soft) | Geodude (Quick Claw), Kazza, Starly (level 6), Onix, Charjabug, Nidorino | Geodude knocks out Meowth, so Bronzor comes in on it. Kazza and Starly trade places until Bronzor has no Confusion left. Bronzor struggles and Pluck finishes it. Pluck takes Zubat, and Onix takes Purugly | 198/200 | seed 31, clean |
| Gardenia | 26 | Charmeleon, Popplio, Vikavolt, Kazza, Golbat (Quick Claw), Tsareena | Charmeleon takes Cherrim. Popplio Sings Lumineon, and Vikavolt Sparks it out after the sun. Kazza's Pluck takes Shiftry's Occa Berry, so it charges Solar Beam, and Golbat walks in on the charge. Golbat outspeeds Breloom and Roserade out of sun | 57/200 | seed 32, won losing Vikavolt |

Gardenia is the hard one. The finale (Golbat at full HP against Roserade, out
of sun) wins 94%. Everything before it has to keep Golbat untouched and outlast
the sun. The losses split between the Lumineon stage (Swagger, Silver Wind and
Natural Gift wearing down the Singer) and the Shiftry stage (a pivot that takes
one Solar Beam falls into Rock Tomb's knockout range, so Shiftry picks Rock Tomb
over the charge). Ian reads the 28% as mostly the box's (2026-09-30): the
player's move pools look sparse in interesting options and lack many of the
more interesting modern moves, so they are the first thing to change, not
Gardenia's team.

## What a scorer must model

### The trainer AI, exactly

Read every rule from `docs/oxide/battle-ai/` and the decomp
(`src/battle/trainer_ai/`), not from memory or a general guide. Each of these
decided a fight:

- A speed tie counts as not slower in the speed-lowering routines. So Lileep's
  Rock Tomb scores -3 against a Pokemon at its speed, and it uses Ingrain
  instead. That gave free turns at Roark.
- Evaluate Attack costs moves at their listed power (Rollout at 30), and its
  knockout check uses Pursuit's undoubled damage.
- A knockout bonus makes the AI pick whatever move knocks out the target. That
  is why Breloom picks Rock Tomb against anything in its range, and why Shiftry
  picks Rock Tomb over Solar Beam against a weakened pivot.
- Basic's checks change picks in four ways:
  - Status moves skip the type-immunity check, so Hypnosis is aimed at a Dark
    type.
  - Powder moves score -10 against Grass types (Oxide).
  - Swagger scores -5 into a target that is already confused.
  - Natural Gift fails without a berry.
- `BattleAI_PostKOSwitchIn` picks the next Pokemon against whoever made the
  knockout, so knockout ownership is the player's main lever. The harness
  prints the full map for each fight.
- `TrainerAI_ShouldSwitch`, as the decomp has it, with its randomness. Three
  points differ from pokemow's page:
  - The super-effective gate holds only nine times in ten per move.
  - The party checks are 50% (immune) and 33% (resisting) per move.
  - In singles, each move is rolled twice in the all-immune check.
- The AI types variable moves the way the battle does. Weather Ball takes the
  weather's type. Natural Gift takes its berry's type (from
  `res/items/data/<berry>.json`), so Lumineon's Watmel gift counts as Fire.

### Mechanics that decided turns

- **Oxide forces the Set battle style.** A switch always costs the incoming
  Pokemon a hit, except after one of the player's own faints, when the
  replacement comes in free.
- **Weather is a clock.** Sunny Day has 1 PP, and a Heat Rock gives 8 turns.
  Chlorophyll doubles speed only while the sun lasts. Solar Beam needs a charge
  turn outside the sun.
- **PP is a resource.** Calm Mind has 3 PP in Oxide. With every move empty, a
  Pokemon struggles and loses a quarter of its HP each time.
- **Items:**
  - Berries matter: Sitrus, Apicot, Occa, Watmel.
  - Pluck and Bug Bite eat a berry, and Knock Off removes any item.
  - Big Root makes Ingrain and Mega Drain heal more.
  - Quick Claw moves its holder first one time in five.
- **Abilities in play:**
  - Flash Fire absorbs Weather Ball in sun.
  - Simple doubles Swagger's boost to +4, which doubles the self-hit too.
  - Leaf Guard blocks status in sun. The engine knows this; the AI does not.
  - Natural Cure makes a sleeping holder switch out often.
  - Also in play: Technician, Sturdy, Solid Rock and Battery.
- **Critical hits** are 1 in 24 at 1.5 times. They ignore attack drops and
  screens, but not burn. A second Play Nice is only safe after the fight's crit
  has landed.
- **Confusion** hits its holder half the time (`RandNext & 1`), using its
  boosted Attack.

### Luck: real odds, and a very unlucky fight (Ian, 2026-10-02)

Ian retired the luck budget from measurement on 2026-10-02. Every fight is
simulated at the game's real odds: a secondary status against the player
lands at its chance, crits land 1 in 24 with no cap on how many, and ties
between equal AI picks break at random as before. The three numbers are then
true frequencies with bad luck already inside them. His reason: under the
budget every run assumed Sludge Bomb poisons, which never happens, while two
crits, which land in about one long fight in five, were ruled out, so Wake
and Cynthia would read easier than they play. The planner's caution comes
from its position value: a faint costs heavily, so it avoids a play with a
real chance of a chain into a faint, at that play's true odds, with each
chance in its look-ahead weighed exactly where it can be.

Beside the real-odds numbers, each line is replayed as a very unlucky fight,
the stress test. Every status check and every crit check, the trainer's and
the player's alike, rolls twice and keeps the result worse for the player:
the trainer's crit lands about 1 in 12, a 10% secondary status on the player
about 19%, and the player's own crits and secondary effects need both rolls.
The player's full-paralysis and confusion self-hit checks also take the
worse roll. Damage rolls and accuracy stay at the game's odds. Ian suspects
disadvantage on both sides may be too harsh: if the stress readings stop
telling lines apart (most lines near zero clean, or their order collapsing),
the numbers go to him first, with the same lines under disadvantage on the
trainer's checks only, so he can choose. His first targets for an ordinary
trainer and a gauntlet were set under the budget, so they are provisional
until his first run's ratings recalibrate them.

The old budget, for the record (2026-09-30 to 2026-10-01): every secondary
status against the player landed, at most one crit landed on the player,
and plans were built to survive that crit at its worst moment, which is why
our Steenee hands over after one Play Nice. `perfectline.LUCK` keeps all
three settings ("real", the default; "unlucky"; "budget"), so the old bar
can be re-measured.

### The planning ideas that won fights

These are the scorer's exam (Ian, 2026-10-01). A planner that simulates its
options forward and values the position it reaches must rediscover each one
in the three fights without being told. When it misses one, the fix goes into
the general machinery (how far it looks, what the position's value counts),
never into a behaviour named for the idea. A one-turn heuristic does not find
them.

1. **Bait by knockout ownership.** Choose who makes each knockout so the
   trainer's next Pokemon meets an answer. This decided Roark and the Gardenia
   line.
2. **Free switch on a predictable pick.** Bring a Pokemon in on a turn whose
   move is known to be harmless to it:
   - Ingrain on a speed tie (Roark)
   - Mega Drain at a four-times-weak target, taken by a resister
   - a berry-less Shiftry's Solar Beam charge (Gardenia)
   - Bronzor's moves into a Dark type (Mars)
3. **PP stall.** An immune pivot and a fodder in knockout range trade places,
   so every damaging move is spent on the immune one (Mars, Ian's trick).
4. **Run out a timed effect.** Spend the sun's turns on a foe that cannot hurt
   much, or on one asleep.
5. **Remove a key item.** Take Shiftry's Occa Berry with Pluck so Natural Gift
   fails and its pick becomes predictable.
6. **Control speed and status.** Play Nice never misses. Also used: Screech,
   Sing, Rock Tomb and Will-O-Wisp.
7. **Exploit coverage holes.** Bronzor's only attack is Psychic, so a Dark type
   stops it (Ian's hint for Mars).
8. **Sacrifice for tempo.** Lose the box member that scales worst (here
   Bibarel, never a super-wanted line) to get a free entry where it matters
   most (Ian's idea for Gardenia). In our runs it added wins but no clean ones.
9. **Build the box for the fight and beyond.** Hold an evolution for a move.
   Keep a deliberately low-level fodder (Starly at 6). Take a trade for a
   missing type (Kazza's Vullaby).

## What did not work

Generic rules make player mistakes. Examples from the traces:

- leaving a sleeping, half-dead foe because the attacker was confused
- switching a Pokemon to itself
- sending a Flying type into Rock Tomb's knockout range
- a sleeping Pokemon switching out, which gives the foe free turns while the
  sleep counter does not tick

A look-ahead player that tries every option and rolls the fight forward with
fresh dice did no better than the plan it rolled forward with. Its estimates
were too noisy, with clean wins as the only reward. It even left a certain
Fire Fang line at Cherrim.

Walls that soak Lumineon through the sun bled out under Swagger. Ian's
Dubwool and Charmeleon pivot lost Charmeleon to Aqua Tail in about a
third of runs. When Dubwool made the knockout, the order also changed to Breloom
before Shiftry, which our later stages were not built for.

The lesson first drawn here was that the scorer needs the planning ideas as
moves in its search. Ian ruled against that on 2026-10-01 ("Ian's ruling on
step 3", below). The look-ahead failed for two reasons a planner can avoid:
it scored only clean wins, so nearly every rollout said the same thing, and
it looked one decision ahead.

## The simulator

This section keeps the fixes of 2026-09-30 and 2026-10-01; every fix since
2026-10-14 is recorded in `docs/oxide/simulator-gaps.md`, batch by batch.
The fixes from this work are on `oxide` since 153d11de2, with tests in
`tools/oxide/balance/test_plfixes.py` (24 of 24) and `test_fightsim.py`
(17 of 17). The last five were:

| Commit | Fix |
|---|---|
| 0501036640 | Only Thunder Wave among status moves meets the type chart, in the engine and the AI |
| 435f72e6ce | Struggle when no move has PP |
| bbbe4b72a9 | The player's Quick Claw fires (it never did) |
| 095fe2f58c | Powder immunity for Grass types and Overcoat, in the engine and the AI; Leaf Guard in the engine |
| 48ed15ab6b | The switching rules as `TrainerAI_ShouldSwitch` has them, and real types for Weather Ball and Natural Gift |

Earlier fixes:

- Magnitude rolls its power.
- Rollout's power is fixed.
- The AI's speed-lowering, Pursuit and Defense Curl routines are corrected.
- Block's trap and Ingrain are tracked.
- Pinch berries fire.
- `BattleAI_PostKOSwitchIn`'s second stage is fixed.

The known gaps of 2026-09-30 are closed on `scoring-fightai-audit`
(2026-10-01):

- **Fixed-damage moves** take their scripts' figures, untouched by stages,
  screens or critical hits, and do nothing to an immune type; one-hit KO
  moves fail into Sturdy. Ian's ruling that Charmander has no Dragon Rage in
  Roark's split is still held for the next learnset revision.
- **The move that last hit** is recorded as the engine records it: any move
  aimed at the Pokemon, status moves and misses included.
- **Oxide's Phase 4 AI catch-up rules** are all in, through the audit below.
- **Sleep length** matches the engine (a counter of 2 to 5, one off per move
  attempt); Early Bird, which was missing, takes two off.

## Wins first, then faints (Ian, 2026-10-02)

Ian ruled that a fight ranks by its win rate first and its average faints
second, the clean rate reported but not optimised: "a fight with 0% clean,
100% win, and 1.00 average faints means that a single sac wins the fight
every time, and I would take that every time over a 90% clean, 90% win
chance with 0.60 average deaths". The old value's loss weight of ten let a
point of win rate trade for a tenth of a faint, which his order forbids. The
same order judges a line against a bar.

The planner now ranks its options that way (`plplan.choose`). Each option's
chance of losing and faints expected come from its play-outs' ends, or with
a network from its loss and faints heads (which the labels already trained,
from the parts they keep). Options within 0.05 of the lowest chance of
losing count as tied on it, since on positions they never trained on the
networks' estimate of that chance errs by 0.051 at Gardenia and 0.080 at
Mars 1 (labels' own error about 0.016); among those, options within 0.1 of
the fewest faints count as tied on faints, and the old value, which carries
the survivors' HP, decides the rest. `--rank value` restores the old ranking.
The network planner (d1b+d2+d3), 500 fights at real odds each:

| Fight | Ranking | Clean | Won | Faints |
|---|---|---|---|---|
| Gardenia | the old value | 11 | 423 | 3.254 |
| Gardenia | Ian's order | 1 | 429 | 2.880 |
| Gardenia, very unlucky (200) | the old value | 0 | 125 | 4.205 |
| Gardenia, very unlucky (200) | Ian's order | 1 | 120 | 3.910 |
| Roark | the old value | 491 | 500 | 0.020 |
| Roark | Ian's order | 492 | 500 | 0.016 |
| Mars 1 | the old value | 490 | 498 | 0.044 |
| Mars 1 | Ian's order | 492 | 500 | 0.020 |

Ian's order wins as often or a little more (the Gardenia differences are
within the noise of 500 fights) and loses fewer Pokemon at all three. The
readings before this section used the old value.

## The harness

The working scripts are in `~/oxide-trials/three-gym-run/`, with a README:

- the rolled box
- each fight's damage table, replacement map and AI-pick probes
- each plan as rules
- the look-ahead player

They are notes for one box and one fight each, not tools. They show how each
answer above was found and give a way to re-check it. Run them from a checkout
of `oxide` at 153d11de2 or later.

