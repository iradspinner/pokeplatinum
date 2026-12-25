# How Platinum's trainer AI chooses a move

To see every rule the AI runs on a move, use the lookup: `python3 tools/oxide/ai_lookup.py show "Will-O-Wisp"`, or [its web page](https://claude.ai/artifact/KM2MR8rvD2U2soDNqU8JVn), which also loads a trainer's flags and shows Platinum's rule beside Oxide's (Ian, 2026-12-24). [how-the-ai-plays.md](how-the-ai-plays.md) is its background: scoring, what the AI knows, switching, and every change from vanilla. This folder is the technical write-up behind both.

Phase 4 element 6, first step: understand the AI well enough to predict a change before it is made (tracker, element 6). This file is the engine and the map; the flag routines and the switching logic each have their own file, listed at the end. Everything here was read from the code before element 6's fixes, when `script.s` and the AI's C were still vanilla, so **every line number in these files is vanilla's, on `main`**. The fixes and changes since have shifted lines by about a thousand in `script.s` and by hundreds in `trainer_ai.c`; find a routine by its label, not its number, and read the README's later sections for what each routine now does. The code is the ground truth; where Ian's two references (pokemow.com's Gen 4 Trainer AI pages and lhearachel's gist) disagree with it, the part files say so.

The AI lives in two files. `src/battle/trainer_ai/trainer_ai.c` is the interpreter: it sets up the scores, runs the script, picks the move, and holds the switching and item logic, which are plain C. `src/battle/trainer_ai/script.s` is the script itself, about 9,300 lines (8,100 in vanilla) of commands such as "if the target is asleep, add minus 10", one routine per AI flag. The commands are the `AICmd_*` functions in the C file. The game asks for a move from `src/battle/battle_display.c` line 3590, through `TrainerAI_Main`, but only for a trainer's Pokemon, a roaming legendary, the tutorial battle, or a partner on the player's side (lines 3586 to 3589). **Every other wild Pokemon picks a usable move at random** (lines 3600 to 3612) and never reaches anything described here. That would include both Pokemon in a wild double battle, but Oxide has none: Ian dropped wild double battles on 2026-09-29.

A trainer's turn is decided in the order switch, then item, then move (`TrainerAI_PickCommand`, `trainer_ai.c` lines 3989 to 4040, in `switching-and-items.md`), and the move scoring below never runs on a turn the AI switches. Oxide's trainers never use items: 40 trainer files still list some, but Phase 3 made `BattleControllerPlayer_InitAI` stop loading them (`battle_controller_player.c`), so in practice it is switch or move.

## The scoring engine

Every decision is a score per move slot, and the move with the highest score is used.

1. **The scores start at 100.** `TrainerAI_Init` (lines 211 to 256) gives every move slot 100, then sets any move that `BattleSystem_CheckInvalidMoves` rules out for this turn to 0 (called with `CHECK_INVALID_ALL`, line 234; the part files say what that covers where it matters).
2. **Each move draws a damage roll, which is never used.** `TrainerAI_Init` gives each slot a random roll from 85 to 100 (`moveDamageRolls`, line 240), and the C honours it wherever a command asks for it. No command in the script ever does: all eighteen damage checks pass `USE_MAX_DAMAGE` (which is 0, meaning "use 100%"), in vanilla as in Oxide. So every damage figure the AI works with is the top of the damage range, and its view of which move hits hardest does not vary from turn to turn.
3. **The trainer's flags decide which routines run.** The flags are a bitmask in the trainer file (`ai_flags`). A roaming Pokemon gets the roaming flag instead, and in any double battle the Tag Strategy flag is added on top (lines 245 to 255), whatever the trainer file says.
4. **Each flag's routine runs over every move, lowest flag first.** `TrainerAI_MainSingles` (lines 286 to 309) walks the mask one bit at a time. For each set bit, `TrainerAI_EvalMoves` (lines 483 to 526) runs that flag's routine once for each of the four move slots, and the routine adds to or takes from that slot's score. A move with no PP, or an empty slot, is scored 0 and skipped. So Basic has scored every move before Evaluate Attack sees any, and so on in the order below.
5. **The highest score wins, and ties are broken at random.** Lines 316 to 338. Only occupied slots take part. A routine can also end the turn early with an escape (wild Pokemon, roamers) or a Safari action.

The order the routines run in, which is the order of the flag table at the top of `script.s` (lines 18 to 51):

| Bit | Flag | Routine |
|---|---|---|
| 0 | Basic | `Basic_Main` |
| 1 | Evaluate Attack | `EvalAttack_Main` |
| 2 | Expert | `Expert_Main` |
| 3 | Setup First Turn | `SetupFirstTurn_Main` |
| 4 | Risky | `Risky_Main` |
| 5 | Prioritize Extremes | `PrioritizeExtremes_Main` |
| 6 | Baton Pass | `BatonPass_Main` |
| 7 | Tag Strategy | `TagStrategy_Main` (forced on in doubles) |
| 8 | Check HP | `CheckHP_Main` |
| 9 | Weather | `Weather_Main` |
| 10 | Harassment | `Harrassment_Main` |
| 11 to 28 | unused | `Terminate` |
| 29 | Roaming Pokemon | `RoamingPokemon_Main` |
| 30 | Safari | `Safari_Main` |
| 31 | Catch Tutorial | `CatchTutorial_Main` |

**One quirk of the engine that every part file has to keep in mind.** A move's score is stored in a signed byte (`s8 moveScore[4]`, `include/battle/ai_context.h` line 14). `AICmd_AddToMoveScore` (lines 576 to 586) adds the script's value and then raises anything below 0 to 0. Nothing caps it at the top, so a score pushed past 127 wraps round to a large negative number, which that same check then turns into 0: the move the AI likes best would become the one it never picks. This is present in vanilla Platinum (`main` has the same type and the same line). Whether any real combination of routines can push a score that far is for the part files to say, since it depends on how many bonuses can stack on one move.

### Double battles

`TrainerAI_MainDoubles` (lines 352 to 472) runs the whole pass above once for every other battler on the field, the partner included, each time with that battler as the target. For each target it keeps the best-scoring move (ties random). A move aimed at the partner is thrown out unless its score is at least 100 (lines 431 to 436), which is how helping moves and spread moves that hit the partner are allowed or refused. Then the target whose best move scored highest is chosen, ties random again, and two moves have their target overridden: a move that can target the user or its ally goes to the user when the chosen target is on the other side, and a non-Ghost Curse always targets the user.

## What Oxide's trainers actually use

The flags matter only as far as trainers carry them. Counted over the 747 trainers with a party, leaving out the dummies (the trainer files at HEAD on 2026-09-27; the balance track's trainer pass moves these):

| Flag | Oxide | Vanilla |
|---|---|---|
| Basic | 747 | 747 |
| Expert | 560 | 289 |
| Evaluate Attack | 519 | 239 |
| Prioritize Extremes | 78 | 53 |
| Setup First Turn | 37 | 6 |
| Check HP | 19 | 0 |
| Weather | 16 | 0 |
| Risky | 13 | 4 |
| Tag Strategy | 9 | 0 |
| Harassment | 6 | 0 |
| Baton Pass | 5 | 0 |

Oxide's flags differ from vanilla's for 346 trainers, 343 of which only gained flags: the commonest set is now Basic, Evaluate Attack and Expert together (414 trainers, against 226 in vanilla), and only 170 trainers are left on Basic alone (400 in vanilla). Two consequences follow. The Expert routine, the largest part of the script, now drives most battles, so its behaviour is the game's behaviour. And four routines that no vanilla trainer uses (Weather, Check HP, Baton Pass, Harassment) now run for 42 trainers, so any fault in them, which vanilla never exercised, will be seen. Tag Strategy is forced on in every trainer double battle and for a partner on the player's side, not for wild Pokemon, as the first section says. The doubles review of 2026-09-22 counted 37 such battles: 17 trainers who fight a double battle alone, 11 pairs of trainers a script sets against the player, 4 tag battles and 5 AI partners, plus any two trainers who spot the player at once. Five of the nine trainer files that list Tag Strategy fight in one of those (Twins Emma and Lil, the two Spear Pillar grunts, Mars and Jupiter at Spear Pillar). The other four (Beauty Devon, Collector Douglas and the third and fourth Lake Verity grunts) fight single battles, where the routine still runs its checks for a move aimed at the foe.

## What the write-up found

About 70 distinct bugs, all but one present in vanilla Platinum. Each part lists its own with the vanilla line on `main`; `script.s` was byte-identical to `main` when they were written, so every script bug is vanilla at the line given. The headline items, the ones that change what Oxide's trainers actually do:

| Finding | Origin | Where | What it does in play |
|---|---|---|---|
| Revealed abilities above 255 are remembered as another ability | Oxide | `ai_context.h` line 28 | Quark Drive reads as Levitate and Protosynthesis as Wonder Guard, Hospitality as Soundproof. Element 2 widened abilities to u16 and missed this one byte |
| The Weather flag does nothing | vanilla | `other-flags.md` O1 | Every move falls into the Sunny Day branch, so on the first turn every move gets the same +5 (or, with the sun already up, nothing). 16 Oxide trainers carry the flag, gym leaders and Elite Four among them |
| A faster Pokemon almost never heals | vanilla | `expert-1.md` bug 4 | Under Expert (560 trainers), Recover, Roost, Synthesis and the rest get -8 whenever the user is not slower |
| Some moves skip every immunity check | vanilla | `basic.md` B6 | Moves whose power is worked out elsewhere (Solar Beam, Eruption, Sucker Punch and others) keep a full score into an immune target; Oxide's Dragon Energy into a Fairy is one |
| Punishment adds every rung of its ladder | vanilla | `expert-2.md` bug 2 | Up to +10 where one rung was meant |
| The AI will Trick or Gastro Acid its own partner | vanilla | `other-flags.md` O11 | Several partner cases leave the move at 100, which passes the doubles filter |
| The bench damage check uses the active Pokemon's stats and types | vanilla | `expert-2.md` bug 10, `switching-and-items.md` | Skews U-turn, Healing Wish and switching |
| Status moves count as super-effective in the bench checks | vanilla | `switching-and-items.md` | Skews when and to what the AI switches |

A vanilla oddity with no effect in play, noted here and at both sites in `script.s` (found 2026-09-27): Basic and Expert pair battle effects 63 and 64, Evasion down 2 and Accuracy down 2, with the opposite stat's checks, as vanilla does. No move in Platinum or in Oxide uses either effect, so nothing is scored wrongly; left as it is.

The table describes the code as the write-up found it. Five of the eight are fixed (next section); the faster heal, the bench damage check and the status moves in the bench checks were put to Ian and kept as vanilla has them.

The eleven battle_edits fixes Ian approved on 2026-09-15 are all vanilla bugs. Nine are in the script (Basic, both Expert halves and Tag Strategy); Fire Fang against Wonder Guard lives in `battle_lib.c` and Rage in `battle_controller_player.c` line 846. All eleven are now applied (below). Each was checked against the guide's own byte edits for Platinum: every offset holds the vanilla byte the guide expects, and the source edits, assembled, give exactly the guide's bytes. The guide's "Sunny Day check" is `basic.md` B2 (Hydration becomes Leaf Guard, and the status test is inverted) and its "charge-turn scoring fix" is `expert-2.md` bug 3.

What Oxide's new content met at the write-up, beyond the bug above: none of the new effects (277 and up) had an Expert routine, so the 452 new moves were scored only by Basic's generic checks and the damage comparison; the 51 new status moves on new effects got no Basic check at all; the seven new Protect-type moves never took the repeat penalty and the seven new Speed-lowering attacks got nothing, because those checks keyed on move ids; and Fairy made the switching checks see Poison as super-effective on a Poison-immune Steel/Fairy. The Phase 4 catch-up below took the part of this that is a fix, the changes of play of 2026-09-27 most of the rest (the Protect run and the Speed-lowering attacks among them), and the routing of the same day gave every learnable new move its nearest Platinum routine or none. The Poison reading on Steel and Fairy Pokemon is still open (`switching-and-items.md` bug 10).

## Fixes applied, 2026-09-22

One Oxide fix, twenty-four vanilla fixes and one change Ian asked for, each its own commit so any can be reverted alone. **Every vanilla fix changes how the game plays and was approved by Ian**; each is marked with an "Oxide, vanilla fix" comment where it lives: in `script.s` for the script fixes, and in `trainer_ai.c`, `battle_lib.c` or `trainer_data.c` for the C ones. The Oxide fix is marked "Oxide:" in `ai_context.h`.

| Fix | Kind | What changes in play |
|---|---|---|
| The AI's remembered ability is u16 (`ai_context.h`) | Oxide | Quark Drive, Protosynthesis, Hospitality and the rest are remembered as themselves |
| Weather flag (O1) | vanilla | Only a weather move that would set new weather gets the +5 on the first turn |
| Immunity checks for damaging moves outside the damage comparison (B6) | vanilla | 52 moves now go through the checks (every damaging move the comparison leaves out: the recharge moves, Explosion, Dream Eater, Focus Punch, Solar Beam, and the power-1 moves such as Counter, Flail and Fling among them), so Water Spout into Water Absorb, Dragon Energy into a Fairy, Explosion or Counter into a Ghost are now refused |
| Punishment's ladder (expert-2 bug 2) | vanilla | 50% +4, 25% +3, 12.5% +2, 6.25% +1 against +7 boosts or more, as its comment says, instead of summing up to +10 |
| Trick, Switcheroo and Gastro Acid on the partner (O11) | vanilla | Refused (-30), except Gastro Acid on a partner with Truant or Slow Start (+5, as before) |
| Weather Ball's type in clear weather (switching bug 1) | vanilla | All three type helpers start from Normal. Read from the compiled code, they had returned a pointer: the engine's redirection check was right by luck, but the AI's effectiveness check took the low byte of the battle system's address as the type. `Heap_Alloc` aligns to 4, so that read as Normal, Ground, Steel, Grass or Dragon for a byte of 00 to 10, and as neutral against everything above. The fix also changes AI switching, through `Move_CalcVariableType`'s callers in the switching checks and the post-knockout pick |
| Weather Ball in the AI's damage estimate (found after the write-up, from Ian's pokemow reference) | vanilla | In weather the AI now estimates the doubled power and the weather's type, as the battle sets them, instead of always a 50-power Normal move |
| Weather Ball's weather type where the AI read the listed type (QA pass before the integration) | vanilla | Basic's absorb and Levitate checks, Tag Strategy's type dispatch and the absorb-ability switch now see a rain Weather Ball as Water and a sun one as Fire. Hidden Power, Natural Gift and Judgment still read their listed type |
| Weather Ball in the post-knockout pick (same QA pass) | vanilla | A bench Weather Ball in weather is costed at double power and the weather's type, not as a 50-power Normal move |
| Trainer form Pokemon use their form's stats (pret's `docs/bugs_and_glitches.md`; a party-building fix in `trainer_data.c`, not an AI one) | vanilla | The party builder set the form after the stats were worked out, so a trainer's form Pokemon had its base form's stats. Six in Oxide change: Volkner's Rotom-Mow in both battles, Fantina's rematch Rotom-Wash, Beauty Devon's two Wormadam and Worker Jackson's |
| A lone Pokemon's spread moves read its fainted partner (doubles review 1) | vanilla | Earthquake, Magnitude, Surf, Discharge and Lava Plume make no partner check once the partner's slot is empty for the rest of the battle, instead of -3, or -10 after a partner weak to them |
| Steel missing from Earthquake's partner check, Rock from Surf's (doubles review 2, O7) | vanilla | -10 beside a partner weak to the move, except where a second type cancels the weakness (Bug or Grass for Earthquake, Water, Grass or Dragon for Surf) |
| Mold Breaker ignored beside an ability that protects the partner (doubles review 3) | vanilla | With Mold Breaker, a partner's Levitate, Volt Absorb, Motor Drive, Water Absorb, Dry Skin or Flash Fire no longer earns the spread move a bonus |
| Follow Me with no partner (doubles review 6, O9) | vanilla | -10 once the partner's slot is empty, instead of up to +3 |
| Explosion and Self-Destruct beside a partner (doubles review 4) | change | -10 beside a partner, -3 beside a Rock or Steel one, nothing beside a Ghost or an empty slot |

The doubles review (2026-09-22) weighed each double-battle fault against the parties Oxide's double battles field; its applied findings are the five rows above, and it also made Poison Gas hit only the foes (a data change, which `verify_narcs.py` records as a deliberate difference from the base ROM). What it left as vanilla has them is in `other-flags.md`'s bug list. Put to Ian and kept as vanilla has them: the faster Pokemon that almost never heals (expert-1 bug 4), the bench damage check that uses the active Pokemon's stats (expert-2 bug 10), and status moves counting as super-effective in the switching checks. The eleven battle_edits fixes (approved by Ian on 2026-09-15) are applied as eleven more commits, each titled "VANILLA FIX (battle_edits)":

| battle_edits fix | Where | In Ian's base ROM | What changes in play |
|---|---|---|---|
| Water immunity vs Dry Skin | `basic.md` B1 | yes | A Water move into a known Dry Skin Pokemon takes -12 |
| Sunny Day check | `basic.md` B2 | yes | Sunny Day takes -10 against a target with Leaf Guard and no status, not one with Hydration and a status |
| Foresight and Odor Sleuth Ghost check | `expert-1.md` bug 2 | yes | They are rewarded against a Ghost target, not for a Ghost user |
| Leaf Guard Sunny Day logic | `expert-1.md` bug 3 | yes | Sunny Day is rewarded for a Leaf Guard user without a status, not with one |
| Charge-turn scoring | `expert-2.md` bug 3 | yes | Fly, Dig, Dive, Bounce and Shadow Force take -1, not +1, into a target that resists or is immune |
| Facade status check | `expert-2.md` bug 7 | yes | Facade's +1 follows the user's status |
| Water Spout and Eruption HP check | `expert-2.md` bug 8 | yes | Both follow the user's HP, not the target's |
| Thunder scoring | `expert-1.md` bug 1 | no | Thunder reaches its weather routine |
| Discharge in doubles | `other-flags.md` O6 | no | A Ground partner is checked first, so a Swampert or Gliscor partner no longer stops Discharge |
| Fire Fang vs Wonder Guard | battle engine | no | Fire Fang no longer hits a Wonder Guard Pokemon regardless of type |
| Rage glitch | battle engine | no | Choosing another move after Rage clears only Rage, not every other volatile status |

The first seven are the ones Ian played with: the base ROM's overlay 14 carries exactly their thirteen bytes, and the source edits assembled reproduce that overlay with no byte different. Phase 3 rebuilt the game from source, so they had been missing from Oxide until now. The last four are new behaviour.

## The Phase 4 catch-up, 2026-09-26

Phase 4 changed rules the AI had its own copies of, so the AI went stale: it estimated computed powers at table power, ignored Neutralizing Gas, and still believed Platinum's Simple, trapping, Magic Guard and Lightning Rod. The catch-up (`cloud/element6-catch-up`) taught it what elements 4 and 5 and the staples rulings changed, one commit per rule. Every one of these is an Oxide fix: each makes an existing check agree with the engine as Oxide now has it, and none is a vanilla fix. Only one trainer carries a move from past Platinum's 467 (Saturn 2's Foul Play, 2026-09-27), so the move fixes change almost nothing in play until the trainer pass hands those moves out; the ability fixes act now, mostly against the player's Pokemon.

| Commit | What the AI now knows | Where |
|---|---|---|
| 1766ae164, f215db7b2 | Computed powers: Electro Ball, Stored Power, Power Trip, Retaliate, Echoed Voice, Stomping Tantrum, Temper Flare, Last Respects, Hard Press, Grav Apple, Rage Fist, Pika Papow and Veevee Volley. Electro Ball and Hard Press (power 1) now reach the damage comparison, the kill checks and the partner check. Lash Out stays at table power, since its trigger falls in the same turn | `TrainerAI_ComputedMovePower` |
| 218376d2d | Neutralizing Gas suppresses the abilities it reads, as Gastro Acid does | both ability readers, the Wonder Guard switch test |
| 993ff0a23 | Nothing traps a Ghost: it may switch, Mean Look and its kin fail on it, a Ghost roamer always escapes | `TrainerAI_ShouldSwitch`, `Basic_CheckMeanLook`, `RoamingPokemon_Main` |
| 9eb05c721 | Simple's stages are real, so only +6 stops a boost | Basic's raising checks, Tag Strategy's Acupressure |
| 57d4737ef | Keen Eye and Illuminate ignore evasion; Illuminate stops accuracy drops | Basic's accuracy and evasion checks |
| 1fafc84fa | Electric types cannot be paralysed | `Basic_CheckCannotParalyze` |
| 9dfac258a | Magic Guard no longer makes paralysis pointless | `Basic_CheckCannotParalyze` |
| dca45c8f6, 3d7cb5923 | Grass types and Overcoat are immune to powder moves (Rage Powder aside, which targets its user) | `Basic_CheckPowderImmunity` |
| 90b18098b | Lightning Rod and Storm Drain absorb; a partner with either takes a spread move whole | Basic's immunity check, Thunder Wave, Tag Strategy's Discharge and Surf |
| 500c188ca | Sap Sipper absorbs Grass attacks and Grass status moves | Basic's immunity check, `Basic_CheckSapSipper` |
| a27c8dea6, 4d050750c | Purifying Salt stops every status; Sweet Veil sleep and Pastel Veil poison, on the target or its partner; Water Bubble burns | Basic's four status checks |
| 1a6e129b1, aa0b13b1f, 7f10550c0 | Big Pecks, Flower Veil (on a Grass target or beside one) and Mirror Armor stop stat drops | Basic's stat drop checks |
| af7beb0e8 | Sturdy survives any hit from full HP | `AI_SturdySurvives`, in both kill checks |
| e022dfd46, 9264b9cc1 | Bulletproof stops the ball and bomb moves; the new sound moves meet Soundproof | `Basic_CheckBulletproof`, Basic's Soundproof list |
| c0cc01208 | Queenly Majesty stops a raised-priority move at its holder or partner, through a new command, `IfMoveHasRaisedPriority` | `Basic_CheckQueenlyMajesty` |
| 888c89759 | The new stat raisers (Shell Smash, Quiver Dance, Coil and eight more) are refused at +6, as Dragon Dance is | Basic's effect dispatch |
| 96130d20a | Status moves whose effect is not written yet do nothing, so they score -10 | Basic's effect dispatch |

Each ability check honours Mold Breaker exactly where the engine does. Most use the script's ability guess, as vanilla's do; the Sturdy cap is in C and reads the target's real ability, as the AI's other C checks do.

Checked and found already right, with nothing to change:

- **Saturn 2's permanent Trick Room.** Every "who moves first" test in the script goes through `BattleSystem_CompareBattlerSpeed`, which reads Trick Room, and Basic already scores Speed raises, Speed drops, Tailwind and Dragon Dance -10 while the room is up, so all of them hold for the whole fight. The Trick Room move itself already scores -10 under the permanent room (7657103c9). The only raw Speed reader, `TrainerAI_GetStats` behind `IfBattlerHasHigherStat` and its two siblings, is used nowhere in the script.
- **Critical hits at 1.5x.** No score reads the multiplier. The damage estimates leave critical hits out, and Expert's high-critical and Focus Energy bonuses are flat.
- **The stat and type choosers** (`cloud/element4-stat-choice`). Foul Play, Body Press, Psyshock and the rest live in `BattleSystem_CalcMoveDamage`, which the estimate calls, and Freeze-Dry and Flying Press go through the two type chart walks the AI's effectiveness checks call.
- **The held items** on the list (Eviolite, Assault Vest, Air Balloon, Rocky Helmet, Weakness Policy, the seeds) do not exist until element 7, so there is nothing to teach yet.
- **The new Protect moves** kept the AI's repeat penalty at 0, which was what the engine did then, but only by accident: `BtlCmd_TryProtection` reset the run for any move but Protect, Detect, Endure, Wide Guard and Quick Guard, so King's Shield and the rest never lost reliability. The engine and the AI were fixed together on 2026-09-27 (next section).

### Changes of play, for Ian

The catch-up listed eight ways the AI could play the new rules better. Ian wanted all eight (2026-09-27), and they are made; the next section has them.

## Changes of play and fixes, 2026-09-27

`cloud/element6-changes` made Ian's eight changes of play, one commit per rule, and two fixes. `cloud/element6-followups` made three more that Ian approved the same day: Rapid Spin's clearing, the partner check for the new spread moves, and a vanilla fix to the own-partner Lightning Rod and Storm Drain check. Every change is marked in the code with "Oxide, change (Ian, 2026-09-27)", each vanilla fix with "Oxide, vanilla fix (Ian, 2026-09-27)" and a "VANILLA FIX" commit subject. As with the catch-up, most of the move changes act only once the trainer pass gives trainers the new moves; the ability changes act now wherever a Pokemon on either side has the ability.

Four vanilla fixes are among them. They change how Platinum's own AI plays, so they are listed for Ian apart from the rest: the absorber switch now knows Motor Drive and Dry Skin (8b06bb2b5), Basic checks that the AI's own Rest can work (260718b36), Hyper Voice joins Basic's Soundproof list (d5bc49486), and Tag Strategy no longer refuses a spread move beside its own Lightning Rod or Storm Drain partner (81f6d887).

| Commit | Change | Kind |
|---|---|---|
| b42430802 | Tag Strategy: -10 for a move the foe's Lightning Rod or Storm Drain partner would draw in | change 1 |
| 2c500dd1a | Tag Strategy: aim Electric and Water moves at its own Lightning Rod or Storm Drain partner, Grass moves at a Sap Sipper one | change 2 |
| a55af5a76 | The absorber switch knows Lightning Rod, Storm Drain and Sap Sipper | change 3 |
| 8b06bb2b5 | The absorber switch knows Motor Drive and Dry Skin | change 3, VANILLA FIX |
| 4c7e307fd | The new Speed raisers take -10 under Trick Room | change 4 |
| 7516f40e6 | Expert: the new setup moves | change 5 |
| 938a08d44 | Expert: Parting Shot; Basic: when it fails | change 5 |
| b76f89126 | Expert: Strength Sap and Life Dew; Basic: when they fail | change 5 |
| e038640a4 | Expert: the new Speed-lowering attacks | change 5 |
| 8683308bf | Expert: Hex, Venoshock, Acrobatics and Bolt Beak and their kin when their power doubles | change 5 |
| 3c2f329e6 | Sticky Web and Aurora Veil, Basic and Expert | change 5 |
| 1ea62f51f | Expert: Hurricane, the Hisuian storms, the new draining, self-lowering and always-critical attacks | change 5 |
| cf2a08ed3 | First Impression and Poltergeist, Basic and Expert | change 5 |
| d2ec8fb9c | Expert: Flame Charge and the other attacks that raise Speed | change 5 |
| 8ac764a21 | Expert: Freeze Shock and Ice Burn | change 5 |
| 1c86dd3cd | Defog clearing the hazards on the AI's own side | change 6 |
| 75fbc76b6 | Rapid Spin's Speed raise | change 6 |
| 260718b36 | Basic checks the AI's own Rest (vanilla failures) | change 7, VANILLA FIX |
| 7a6143667 | Basic checks the AI's own Rest (Oxide's failures) | change 7 |
| be01afea7 | Basic refuses Taunt into Oblivious | change 7 |
| 69798bb36 | Basic refuses a Prankster status move into a Dark type | change 8 |
| fb3b0f1e3 | Tag Strategy: a Telepathy partner is safe from spread moves | change 8 |
| d5bc49486 | Hyper Voice in Basic's Soundproof list | fix, VANILLA FIX |
| a11da24d1 | The engine: the new Protect moves lose reliability in a row | fix, Oxide (element 4) |
| 1be560b12 | The AI reads the Protect run with the engine's test | fix, follows the engine |
| 895ff303 | Expert: what Rapid Spin clears on its own side | follow-up to change 6 |
| 81cf6509 | Tag Strategy: the partner check for the new spread moves | follow-up to change 8 |
| 81f6d887 | Tag Strategy: the own-partner Lightning Rod and Storm Drain check skips spread moves | VANILLA FIX |

Three new AI commands came with them, each making the engine's own test so the AI and the battle cannot disagree. `IfMoveCanBeDrawnIn` jumps when Lightning Rod or Storm Drain could draw the move being scored away from its target: aimed at one target or a random foe, used without Normalize or Mold Breaker (`BattleSystem_CheckRedirectionAbilities`). `IfPranksterBlockedByDark` jumps when the user has Prankster, the move is a status move aimed at the target (not at the user's side, the whole field or the foe's side), and the target is a Dark type (`BattleControllerPlayer_PriorityBlock`). `IfPartnerEffectivenessEquals` is `IfMoveEffectivenessEquals` with the AI's own partner in the target's place: the engine's type chart, which counts Levitate, Magnet Rise and Wonder Guard and lets Mold Breaker past them.

### How each changed check now decides

**Tag Strategy, a single-target Electric or Water move at a foe** (`TagStrategy_CheckElectricMove`, `TagStrategy_CheckWaterMove`). Discharge and Parabolic Charge, and Surf and Sparkling Aria, go to their spread checks. For any other Electric move, the AI first asks whether the move can be drawn in; if it cannot, neither check applies and the move is left alone. If it can, the foe's partner is standing, and the AI knows or guesses that partner has Lightning Rod, the move takes -10 and scoring stops; otherwise, if the AI's own partner has Lightning Rod, -10. Water moves do the same with Storm Drain. Vanilla gave the first case -1, and -8 more beside a Ground holder, and gave both cases to spread moves such as Muddy Water too, which are never drawn in; those now take nothing. The first was a change of play; the second, beside the AI's own partner, is the VANILLA FIX (81f6d887).

**Tag Strategy, a move aimed at the AI's own partner** (`TagStrategy_Partner`). A damaging Electric move at a partner with Lightning Rod, a damaging Water move at a partner with Storm Drain, a damaging Grass move at a partner with Sap Sipper, Thunder Wave at a Lightning Rod partner and a Grass status move at a Sap Sipper partner are all scored as vanilla scores Motor Drive: 62.5% of the time no change, otherwise -30 if the stat the ability raises (Sp. Atk, or Attack for Sap Sipper) is already at +6 and +3 if not. A partner without the ability still takes -30. The doubles driver keeps a move aimed at the partner only if it scores 100 or more, as before.

**The switch to an absorber** (`AI_HasAbsorbAbilityInParty`, before any move is scored). When the last attack that hit the AI's Pokemon was of a type some ability takes, and the Pokemon does not have such an ability itself, the AI looks through its bench and switches to the first Pokemon with one, half the time. The abilities are now, by type: Fire, Flash Fire; Water, Water Absorb, Storm Drain and Dry Skin; Electric, Volt Absorb, Lightning Rod and Motor Drive; Grass, Sap Sipper (`AI_AbilityAbsorbsType`). Vanilla had one per type, and never switched for a Grass hit. The other conditions are vanilla's: the hit had to be an attack, and a Pokemon with a super-effective move stays in two times in three.

**Speed raisers under Trick Room** (Basic). Quiver Dance, Shift Gear, Shell Smash, Fillet Away, Geomancy, Victory Dance and Autotomize now take -10 while Trick Room is up, the five-turn room or Saturn 2's permanent one, as Dragon Dance and Agility already did. Clangorous Soul, which raises all five stats, does not.

**Expert, the new setup moves.** Each goes to the routine vanilla uses for its nearest Platinum move. Quiver Dance, Shift Gear, Shell Smash, Fillet Away, Geomancy, Victory Dance and Clangorous Soul go to Dragon Dance's: 50% chance of +1 when slower than the target, otherwise a 72.7% chance of -1 at half HP or less. Coil and Cotton Guard go to the Defense raise, as Bulk Up does; Hone Claws and Work Up to the Attack raise; Take Heart to the Sp. Def raise, as Calm Mind does; Autotomize to the Speed raise, as Agility does. Those routines are in `expert-1.md`. Basic checks Autotomize as a Speed raise and Take Heart as Calm Mind, unless Take Heart has a status to cure.

**Expert, the switching moves.** Volt Switch and Flip Turn share U-turn's effect and have always gone to its routine. Parting Shot now does too, leaving out U-turn's check that the target resists, since it is a status move; with no Pokemon left to switch to it is scored as Growl. Basic gives Parting Shot -10 when the target's Attack and Sp. Atk are both at -6, where it fails and its user stays in.

**Expert, the new recovery.** Strength Sap and Life Dew go to the recovery routine, as Recover does (-3 at full HP, -8 when faster, otherwise a likely +2 below 70% HP). Basic gives Life Dew -8 at full HP, as Recover, and Strength Sap -10 when the target's Attack is at -6, where it fails.

**Expert, the Speed-lowering attacks.** The routine for attacks that may lower Speed names the ones that always do, by move id. Low Sweep, Bulldoze, Electroweb, Glaciate, Drum Beating and Pounce join Icy Wind, Rock Tomb and Mud Shot: into a target that does not resist, a 72.7% chance of +2 when slower, -3 when already faster.

**Expert, attacks whose power doubles in their effect script**, which the damage estimate does not see. Each now has a routine in Wake-Up Slap's shape, -1 into a target that resists or is immune and +1 when the power doubles: Hex and Infernal Parade against a target with a status or Comatose, Venoshock and Barb Barrage against a poisoned target, Acrobatics when the user holds no item, Bolt Beak and Fishious Rend when the user is faster.

**Sticky Web and Aurora Veil.** Basic gives Sticky Web -10 when the target's side already has one or the target is its side's last Pokemon, as Spikes; Expert scores it as Spikes. Basic gives Aurora Veil -8 while it is up, as Reflect, and -10 outside hail, where it fails. Expert scores it in Reflect's shape: -2 below half HP, a 50% chance of +1 at 90% or more, and a 75% chance of +1 when the target's last move was an attack of either class.

**Expert, attacks that work as a Platinum move does.** Hurricane goes to Thunder's routine (80.5% chance of -3 into a resisting target or in sun, +1 in rain). The three Hisuian storms go to a copy without the sun part, since the engine keeps their accuracy in sun. Draining Kiss, Oblivion Wing, Bouncy Bubble and Matcha Gotcha go to Giga Drain's; V-create, Clanging Scales and Hyperspace Fury to Close Combat's; Spin Out to Hammer Arm's; Storm Throw, Frost Breath, Wicked Blow, Flower Trick and Surging Strikes to the high critical routine; Freeze Shock and Ice Burn to Skull Bash's. Flame Charge, Aqua Step, Trailblaze and Esper Wing share Rapid Spin's new routine (below).

**First Impression and Poltergeist.** Basic gives First Impression -10 after its user's first turn out, through Fake Out's check, and Expert gives it Fake Out's +2. Basic gives Poltergeist -10 into a target holding no item.

**Defog** (Basic and Expert). Defog now clears the hazards on both sides and the target's Aurora Veil. Basic's "useless" test (-10) no longer fires when the AI's own side has Spikes, Toxic Spikes, Stealth Rock or Sticky Web, or the target's side has Aurora Veil or Sticky Web. Expert adds +2 when the AI's side has a hazard and the AI has a benched Pokemon, and then scores the target's side as vanilla does: its screens and Aurora Veil favour Defog, its hazards, which the AI would rather keep, count against it.

**Rapid Spin and the attacks that raise Speed** (Expert, `Expert_RapidSpin`, then `Expert_SpeedUpOnHit`). Rapid Spin first: into an immune target it clears nothing and takes -1, and scoring stops. Otherwise it takes +2, once, when its user is bound or seeded, or when its side has Spikes, Toxic Spikes, Stealth Rock or Sticky Web and a party member is left to switch in, as Defog's own-side bonus. Then Rapid Spin, Flame Charge and its kin are scored alike: -1 into a target that resists; otherwise a 50% chance of +1 when the user is not already faster, unless Trick Room is up or its Speed is at +6. Vanilla valued none of Rapid Spin's clearing; the first job valued only its Speed raise, and Ian approved the clearing as a follow-up.

**Rest** (Basic, new). -8 at full HP; -10 with Insomnia or Vital Spirit; -10 during an Uproar unless the user has Soundproof. Those three are vanilla's failures, the VANILLA FIX. Oxide's add -10 with Purifying Salt, with Leaf Guard in sun, and with Sweet Veil on the user or its standing partner in a double battle. Expert's Rest routine is unchanged and still applies after.

**Taunt** (Basic, new). -10 into a target the AI knows or guesses has Oblivious, unless the user has Mold Breaker.

**Prankster** (Basic). A status move the user's Prankster raises takes -10 into a Dark-type target, through `IfPranksterBlockedByDark`.

**The new spread moves beside the AI's partner** (Tag Strategy). Each of element 4's spread moves that hits the partner too now has a partner check. Bulldoze is scored as Earthquake; Parabolic Charge as Discharge; Searing Shot and Mind Blown as Lava Plume; Sparkling Aria as Surf, after +2 beside a Soundproof partner. Brutal Swing, Boomburst, Sludge Wave, Petal Blizzard, Synchronoise and Misty Explosion go to `TagStrategy_SpreadMove`, which reads the type chart against the partner: +2 when the partner takes no damage (immune by type, Levitate or Wonder Guard, Telepathy, or Soundproof against Boomburst), +3 for a Sap Sipper partner against Petal Blizzard, -10 when the partner is weak to the move, and -3 otherwise. Misty Explosion follows Explosion: no change beside an unharmed partner, -3 beside one that resists, -10 beside any other. An empty partner slot changes nothing, and the user's Mold Breaker gets past every ability named here.

**Telepathy** (Tag Strategy's spread moves). A partner with Telepathy takes no damage from its partner's moves, unless the user has Mold Breaker. Beside one, Earthquake and Magnitude take +2 (as beside Levitate), Discharge +3 (as beside a Ground type), Surf and Lava Plume +2, and Explosion and Self-Destruct no change (as beside a Ghost), in place of the penalties for a partner the move would hurt.

**Soundproof** (Basic). Hyper Voice takes -10 into a Soundproof target, as the other sound moves do. Vanilla's list lacked it though the engine's has it.

**The Protect run** (the engine and the AI). The engine now keeps the run of Protect successes going after any move on Protect's effect, Endure, Wide Guard or Quick Guard (`Move_KeepsProtectRun`), where it named Protect, Detect and Endure (and Oxide's two guards). So King's Shield, Spiky Shield, Baneful Bunker, Obstruct, Silk Trap, Burning Bulwark and Max Guard fall to one in two, one in four and one in eight when used in a row, as Protect does. `AICmd_LoadProtectChain` calls the same test, so Expert's Protect routine sees the run too.

What stays open for element 6 is in the tracker's element 6 entry; the routing below took what the changes left. No trainer yet fields a new spread move (2026-09-27), and the follow-up job found no double battle with a spread Water or Electric move beside a Storm Drain or Lightning Rod partner, so neither follow-up for spread moves acts until the trainer pass changes the parties.

## The new moves' routines, 2026-09-27

Ian's ruling: the moves added since Platinum follow Platinum's own Expert pattern. Each learnable new move takes the Expert routine of its nearest Platinum effect, judged by what its effect script does, where that effect has one, and none where Platinum gives its equivalents none; Platinum's own moves without a routine stay as they are ([expert-gaps.md](expert-gaps.md)). It is a change of play, marked in the code "Oxide, change (Ian, 2026-09-27)". Of 156 learnable new moves, 65 are now scored by a routine and 91 are not; [expert-new-moves.md](expert-new-moves.md) has every move and the reasons. Eleven of the 91 were judgment calls, where a near routine would misjudge the move; Ian ruled on 2026-09-27 that they get no routine ("None, as left"). Two routines are trimmed copies, `Expert_ClearSmog` (Haze's, the target's half) and `Expert_MortalSpin` (Rapid Spin's clearing, without the Speed raise), and Shore Up is scored as Recover, since the engine heals it by its own rule rather than Synthesis's. On 2026-10-12 Ian gave Salt Cure, one of the eleven, a routine of its own (`Expert_SaltCure`), since without one the AI never used it; the AI's battler check `IfBattlerUnderEffect` gained `CHECK_SALT_CURE` for it.

## Oxide fixes, 2026-09-30

`main-element6` made the AI agree with the engine where elements 4, 5, 7 and 8 had moved it on, one commit per rule. Every one is an Oxide fix (none is a vanilla fix and none a change of play), except the routing of Lunar Blessing and Jungle Healing, which follows Ian's ruling of 2026-09-27 on the new moves and is marked as a change. Each is marked "Oxide" where it lives.

| Commit | What the AI now knows | Where |
|---|---|---|
| 443023c845 | Wonder Room fails under a permanent Wonder Room, so -10, as Trick Room under its own | `Basic_CheckWonderRoom` |
| b794944f34 | An Infiltrator attacker's move passes Safeguard, so the five Safeguard refusals (sleep, poison, confusion, paralysis, burn) hold only without it | the `Basic_Safeguard*` helpers |
| aa1a7d402f | Magic Bounce turns back any move Magic Coat would, so -10 into a known or guessed holder, unless Mold Breaker; a new command, `IfMoveCanBeReflected` | `Basic_CheckMagicBounce` |
| c30774fcad | The Pixie Plate makes Judgment Fairy; the Roseli Berry is a Natural Gift Berry and a resist Berry worth stealing | both Judgment switches in `trainer_ai.c`, `Basic_NaturalGiftBerries`, `Expert_Thief_EncouragedItemEffects` |
| 46fbcb66ee | Lunar Blessing and Jungle Healing (effect 415) go to Recover's routine; Basic gives -8 at full HP with no status, where they fail (change, Ian's routing ruling) | Basic's and Expert's dispatch |
| c4b1f6bdae | An Ability Shield holds against Mold Breaker: a new command, `IfMoldBreakerIgnores BATTLER`, replaces the "attacker has Mold Breaker" shortcut at all 28 sites, naming the battler each check reads; the draw-in command counts a shielded holder | Basic and Tag Strategy, `AICmd_IfMoveCanBeDrawnIn` |
| b5bf52aa93 | A battler held by Sky Drop cannot switch | `TrainerAI_ShouldSwitch` |
| 9d8b5a6f1b | Damp stops Mind Blown as it stops Explosion, so -10 | `Basic_CheckMindBlown` |

Left for want of a command: Octolock into an already octolocked target, whose state is in `BattleMon.oxideFlags`, which no command reads, and Teatime with no Berry held on the field. Left because it would change how the AI plays, and so is Ian's: the items in the tracker's element 6 entry under "for Ian".

## The move reworks, 2026-10-07

`cloud/main-move-reworks` changed the moves Ian reworked on 2026-10-06 (the standing rulings' move numbers paragraph), one commit per move or family. Most of them moved to an effect the AI already scores, so its routine came with the effect; this table says where each one now goes and what changed in the AI itself.

| Moves | Effect now | What the AI does |
|---|---|---|
| Hyper Beam, Giga Impact, Rock Wrecker, Roar of Time | half recoil (269, Head Smash's) | Expert's recoil routine (+1 with Rock Head or Magic Guard), where the recharge routine scored them. Half recoil is no longer in `sNoDamageCalcMoveEffects`, so these four, Head Smash and Light of Ruin are costed as ordinary attacks: they can be the strongest move, count as a kill, and take Evaluate Attack's -1 when they are neither. Kaizo marks its half-recoil versions of these moves "fixed AI"; this is that fix, and a change of play for Head Smash and Light of Ruin |
| Blast Burn, Frenzy Plant, Hydro Cannon | Flare Blitz's recoil and burn (253), Volt Tackle's recoil and paralysis (262), half recoil (269) | Expert's recoil routine, and Basic's and Evaluate Attack's ordinary handling of a damaging move, where the recharge routine and the no-damage-calculation list had them. No AI change was needed. Blast Burn also thaws a frozen user, as Flare Blitz does, since the engine keys the thaw on the effect |
| Sky Attack | Volt Tackle's recoil and paralysis (262) | Expert's recoil routine and the ordinary damage estimate, where the charge turn routine and the no-damage-calculation list had it. No AI change was needed |
| Skull Bash (Ian, 2026-12-25) | hit that raises Defense (138) | the ordinary handling of a damaging move, where the charge turn routine and the no-damage-calculation list had it. No AI change was needed |
| Dig, Dive | plain hit (0) | the ordinary handling of a damaging move, where the charge turn routine with a turn out of reach had them. The AI's checks of a target out of reach (Earthquake and Surf into a battler underground or underwater) never fire for them now, since no one is ever out of reach by Dig or Dive. No AI change was needed |
| The two to five hit moves (Arm Thrust, Barrage, Comet Punch, Double Slap, Fury Attack, Fury Swipes, Spike Cannon, Water Shuriken raised to 25 a hit) | multi-hit (29), unchanged | rated on their expected hits since Ian's answer (relayed 2026-10-07): `TrainerAI_ExpectedHitsDamage` multiplies one hit's estimate by 3.1, or by 5 under Skill Link, so every damage comparison, kill check and switching estimate that goes through `TrainerAI_CalcDamage` sees the whole move. Before, the estimate was one hit, as in vanilla. The Loaded Dice is not counted, with the other held items the AI does not see (the tracker's element 6, for Ian) |
| Fury Cutter | three hits rising by 10 (416, new) | no routine, as before. Its old effect was on Check HP's list of effects to avoid against a target at low HP, which suited a move that grows with use; the new effect is on no list, which suits three hits in one turn. Rated on all three hits landing (listed power, 10 more, 20 more), as Triple Axel (20, 40, 60) now is too (`TrainerAI_ExpectedHitsDamage`). Since 2026-10-12 (Ian) Fury Cutter is 10, 20, 30 and Triple Kick takes the same effect at 20, 30, 40 |
| Spite | unchanged (100), 5 PP | no change; the AI does not weigh its own PP |
| Thrash, Outrage | Volt Tackle's recoil and paralysis (262), half recoil (269) | Expert's recoil routine and the ordinary damage estimate. The rampage effect (27) had no routine, so these gain one. No AI change was needed |
| Petal Dance, Uproar | a 20% confusion (76, Psybeam's) | the ordinary handling of a damaging move, as Psybeam. Uproar keeps its place on Basic's Soundproof list, since it is still a sound move. No AI change was needed |
| Raging Fury | recoil and confusion (417, new) | a new line in Expert's dispatch sends it to the recoil routine, as Volt Tackle's effect is sent |
| Upper Hand | fails unless the target chose a priority move, then flinches it (418, new) | Basic gives -10 while the target has shown no move of raised priority, through a new command, `IfBattlerKnowsPriorityMove` (Prankster and Gale Wings counted), since the move cannot work then. When the target has shown one, the move is scored as an ordinary attack. This agrees the AI with the engine rather than changing how it plays |
| Shell Trap | strikes only after a physical hit this turn (419, new) | a new Expert routine, `Expert_ShellTrap`: -1 into a resisting or immune target, and -2 when the target's last move was not physical, since then it is likely to fail. It is costed in full as a 150 power attack otherwise. A new routine for a move that only now works, so it is listed for Ian with the other judgment calls |
| Burning Jealousy | burns a target whose stats rose this turn (420, new) | the ordinary handling of a damaging move. The AI does not foresee the burn, which needs the target to raise a stat before it moves; where Burning Jealousy burned every target, the effect was Ember's, which no routine reads either. No AI change. The engine's new `statRaised` turn flag (TurnFlags' padding) is set wherever a stage rises: the stat change command, Belly Drum and the absorbing abilities' direct rises, ability rises, Defiant and Competitive, Psych Up, Rage, Sticky Web under Contrary, the X items and the Mirror Herb |

The three new effects that carry a secondary effect (417, 418, 420) are on the engine's Sheer Force list, so Sheer Force strips Raging Fury's confusion (keeping its recoil), Upper Hand's flinch and Burning Jealousy's burn, and strengthens each, as it does Volt Tackle, Fake Out and Ember. The reworked moves that moved onto effects already on that list (Blast Burn, Frenzy Plant, Sky Attack, Thrash, Petal Dance, Uproar) came with it.

## The other flags' routing, 2026-10-07

Ian's ruling (alpha readiness, step 18): the nine flags beyond Basic and Expert route each learnable new move as its nearest Platinum effect is routed there, judged by its effect script, as Expert's pass did. Routing only, with no new test or score, marked in the code "Oxide, change (Ian, 2026-10-07, the other flags' routing)". Of 165 learnable new moves, 21 are newly routed: in Evaluate Attack, Setup First Turn, Risky, Baton Pass, Check HP and Harassment, one commit per flag on `cloud/main-ai-flags`. Prioritize Extremes, Tag Strategy and Weather needed nothing, since the first reads only the shared damage tables, the second already had the new spread moves, and no learnable new move sets weather. Three of Ian's eleven Expert judgment calls (Final Gambit, Guard Split, Power Split) are routed in flags that do not read what made Expert misjudge them, and eight moves are left out of a list their match is on; each is Ian's to reverse. What would need new behaviour (the partner moves in Tag Strategy, Rage Powder, the Guard moves, Snowscape, two Prioritize Extremes mismatches in `trainer_ai.c`) is listed for him. [other-flags-new-moves.md](other-flags-new-moves.md) has every flag's table and the mapping for all 165 moves.

## Eerie Spell's drain and Burning Bulwark's burn, 2026-10-14

Eerie Spell moved from the plain hit to its own effect (421), which takes 3 PP from the target's last used move after the hit (`overseer-eerie-spell`, Ian's ruling of 2026-10-14). No routine reads the new effect, so the AI scores the move as an ordinary attack, as it did on the plain hit, and does not foresee the drain. Basic's Soundproof list names the move itself, so it still holds. No AI change.

Burning Bulwark now burns an attacker that makes contact with it, as Baneful Bunker poisons one (`overseer-eerie-spell`, Ian's addition of 2026-10-14). It keeps Protect's effect, so the AI scores it as Protect and does not foresee the burn, as it foresees neither Spiky Shield's damage nor Baneful Bunker's poison. No AI change.

## The catch-up re-read, 2026-10-21

Ian asked on 2026-10-21 for the catch-up list to be read again before the readings resume (`overseer-ai-catchup-reread`). On 2026-10-07, 163 moves past Platinum's 467 were on some species' level-up, TM or tutor list. On 2026-10-21 there are 223, read from `res/pokemon` at `1eb8eb71bd`, and 230 with the egg lists. The tracker's 222 was counted before Torch Song's home that morning (`05a7a8872e`). Of the 230, 61 are named by neither the Expert pass of 2026-09-27 nor the other flags' pass of 2026-10-07, and every move the second pass's appendix lists has the same battle effect today as then. Each of the 61 was read against Basic's entry checks and effect dispatch, Expert's dispatch, the nine other flags' tables and the moves they name, and the damage estimate in `trainer_ai.c`, and then against its effect script and any engine code keyed on its id. This was a review: nothing in the AI, the engine, the game data or the simulator changed.

44 of the 61 route correctly, by a Platinum effect or by a line element 6 or the move reworks already wrote. 12 are scored against something other than what Oxide's engine does, and 5 are judgment calls, where the nearest Platinum routine would misjudge the move. Each is Ian's decision, in the table below by how far it reaches the fights the readings will read. [expert-new-moves.md](expert-new-moves.md) gives all 61 their Expert routine or none, and [other-flags-new-moves.md](other-flags-new-moves.md) their effect, the Platinum move each follows, and what each other flag does with them.

No trainer sets any of the 61 by hand. Default moves give 18 of them to 41 party members in 35 trainer files, all rematches but two, and the two on the main path are routed right (Black Belt Sean's Meditite with Heart Stamp, Ranger Taylor's Carnivine with Leaf Tornado). So only decision 1, which is made by battle effect and reaches Platinum's own two-hit moves too, changes fights the readings will read today. Decision 12 could too, through the 39 trainer files on the main path whose parties carry Brick Break, but only on a turn the player has Aurora Veil up in a trainer's hail. The rest act once the trainer pass gives these moves out.

The fight simulator's trainer AI (`tools/oxide/balance/fightai.py`) reads Expert's dispatch, the flags' tables and Baton Pass's named moves out of `script.s` itself, so it reads every routing gap below exactly as the game does, and a fix that sends a move to a routine that exists reaches the simulator with no edit. Two kinds of fix need a simulator change first, which is Ian's to approve: a new routine label, since `fightai.expert` looks every label up in its own table and stops on one it lacks; and the damage estimate (decisions 1 and 7), which `fightai.figure`, `fightsim.row_hits` and `fightai.has_comparison` mirror by hand. A third kind turned up while the fixes were made: a routine whose list the simulator keeps by hand rather than reading it from the script, as `fightai.x_brick_break` and `fightai.HEAL_BLOCK_SEEN` do (decisions 12 and 13), which got their matching lines under Ian's approval of the decisions.

| # | Moves | Who has them | What the AI does now | What the fix would do | Recommendation |
|---|---|---|---|---|---|
| 1 | Dragon Darts, Twin Beam and Tachyon Cutter (Double Kick's effect), Triple Dive (three fixed hits); by effect, also Double Kick, Double Hit, Bonemerang, Dual Chop, Dual Wingbeat and Twineedle | The four new ones: Flygon at 54, Girafarig at 34, Lunatone at 35, Magnemite and Magneton at 35, Dialga at 50, Floatzel and Sharpedo at 54, and rematch parties by default. The old ones: 23 trainer files on the main path with Evaluate Attack, 14 of them Barry 2 to 6 (Double Hit and Double Kick on Route 203, Ambipom's Double Hit from Route 209 to the League) | Rates each on one hit, as vanilla rates Double Kick, so it seldom takes one for the strongest move or a knock-out, and Evaluate Attack takes a point off it whenever another move looks stronger | `TrainerAI_ExpectedHitsDamage` counts two hits for the effects of Double Kick, Twineedle and Double Iron Bash and three for Triple Dive's (and Surging Strikes', which nothing learns), as it has counted 3.1 for the two to five hit moves since 2026-10-07. The engine checks accuracy once for these and then lands every hit, unless the target faints first | Yes: Ian's expected-hits answer applied to the moves whose count is fixed. A VANILLA FIX for Platinum's own moves, and material for Barry 2 to 6 and nine other trainers. Applied 2026-10-21 (`c967e9e042`, Ian's yes): two hits for the three two-hit effects, three for the two three-hit effects, mirrored in `fightai.expected_hits` |
| 2 | Victory Dance | Mienshao at 52, Poliwrath at 50 | Basic and Expert as Dragon Dance, which is right; Baton Pass and Check HP leave it out | Named in Baton Pass's boosts, and its effect in Check HP's four Dragon Dance tables, as the pass of 2026-10-07 did for Quiver Dance and its kin | Yes, routing only. Applied 2026-10-21 (`0fa9c56b30`, Ian's yes) |
| 3 | Fillet Away | Lumineon at 45, Seaking at 46; three Basic-only rematch Seaking by default | As Victory Dance | As Victory Dance. Belly Drum is the other reading (into Risky, out of Baton Pass), as it was for Clangorous Soul | Yes, following Expert's Dragon Dance. Applied 2026-10-21 (`0fa9c56b30`, Ian's yes), as Dragon Dance |
| 4 | Take Heart | Cresselia at 54, Manaphy at 72 | Basic and Expert as Calm Mind, which is right; Setup First Turn, Baton Pass (which names Calm Mind) and Check HP's four Calm Mind tables leave it out | Added to all three, as Calm Mind | Yes, routing only. Applied 2026-10-21 (`932ace78df`, Ian's yes) |
| 5 | Lunar Blessing | Cresselia at 72 | Basic and Expert as Recover, which is right; Check HP's table for a healthy user has Recover, Strength Sap and Life Dew but not it | Its effect added there | Yes, routing only. Applied 2026-10-21 (`d33c33831b`, Ian's yes); Jungle Healing, on the same effect, comes with it |
| 6 | Jaw Lock | Mawile at 44, Mightyena at 46 | No Expert routine | Mean Look's (`Expert_BindingMove`, +1 at 50% into a target under Toxic, Curse, Perish Song or infatuation), as Thousand Waves, Spirit Shackle and Anchor Shot, the other hits that trap | Yes, one dispatch line. Applied 2026-10-21 (`b971c34e8d`, Ian's yes) |
| 7 | Heat Crash, and Heavy Slam on the same effect | Snorlax at 58, Turtonator at 50; Heavy Slam: Nacli's line from 35, Guzzlord at 50, Dhelmise at 55, Celesteela at 60, Ferrothorn at 65, and Crustle's level-1 list | Listed at power 1 on an effect no table names, so it has no damage estimate: never a knock-out or the strongest move, never Evaluate Attack's point off, a full score that ties the best attack, and Prioritize Extremes' +2 (the mismatch [other-flags-new-moves.md](other-flags-new-moves.md) lists for Heavy Slam) | Costed by the two Pokemon's weights, as the engine's `BtlCmd_CalcHeavySlamPower` does and as the AI already costs Low Kick | Yes, an Oxide fix; it settles the Prioritize Extremes item too. Applied 2026-10-21 (`0666c8d4be`, Ian's yes): in `sAltPowerMoveEffects`, its power in `TrainerAI_ComputedMovePower` |
| 8 | Stone Axe | Kleavor, as it evolves | No Expert routine; nothing values the rocks | Either (a) Stealth Rock's routine as it is (+1 at 50%, and +1 more at 75% with Roar or Whirlwind), which never asks whether rocks are up, since Basic asks that for the status move; or (b) a trimmed copy that adds nothing once rocks are up or the target is its side's last Pokemon | (b). Applied 2026-10-21 (`979a5f94b0`, Ian's yes): (b), `Expert_StoneAxe` |
| 9 | Ceaseless Edge | Corphish's egg list only, so trainers alone | As Stone Axe, and Harassment, which gives Spikes +2 at 50%, gives it nothing | As Stone Axe with Spikes' routine, stopping at three layers, and Harassment's +2 | (b), with Harassment. Applied 2026-10-21 (`408a8aa2db`, Ian's yes): (b), `Expert_CeaselessEdge`, and Harassment's +2 |
| 10 | Freezy Frost | Glaceon at 70 | No routine | Haze's two halves (-3 when the reset would cost the AI its own boosts, +3 when it would take the target's) without Haze's -1 when nothing would change, as `Expert_ClearSmog` leaves that out for a hit | Yes, a trimmed copy. Applied 2026-10-21 (`c1b65ce40e`, Ian's yes): `Expert_FreezyFrost` |
| 11 | Sappy Seed, Glitzy Glow, Baddy Bad, Sparkly Swirl | Leafeon, Espeon, Umbreon and Sylveon at 70 | No routine | Leech Seed's, Light Screen's, Reflect's and Heal Bell's routines, each of which would mark down a strong attack: -3 with either side at half HP, -2 below half HP, -5 with no status in the party | None, as Ian ruled for the judgment calls of 2026-09-27. Ian's answer, 2026-10-21: none, as recommended; the four keep their routing |
| 12 | Psychic Fangs and Raging Bull, through Brick Break's routine | Psychic Fangs: Metang and Metagross at 42, Granbull at 54, Luxray at 58, four rematch Luxray by default; Raging Bull: Dubwool at 42, one rematch Tauros | +1 when the target's side has Reflect or Light Screen | Also when it has Aurora Veil, which the engine's `BtlCmd_TryBreakScreens` clears as well | Yes, an Oxide fix; it reaches Brick Break too, and only a player's Aurora Veil in a trainer's hail meets it. Applied 2026-10-21 (`28642b38fe`, Ian's yes) |
| 13 | Lunar Blessing and the other new heals, as a target's moves | The player's Strength Sap, Life Dew, Lunar Blessing and the new draining moves | Heal Block's routine (Heal Block, Psychic Noise) gives its likelier +1 against a target that has shown a heal, and names none of the new heal effects | The new heal effects added to its list | Yes, an Oxide fix, small. Applied 2026-10-21 (`7d40e088a1`, Ian's yes): six effects (Strength Sap, Life Dew, Lunar Blessing's, and the three new draining effects) |

Ian approved the twelve fixes as recommended on 2026-10-21, kept decision 11's four moves as they are, and ruled Mighty Cleave no stub. `overseer-ai-fixes` applied them, one commit per fix (the VANILLA FIX is decision 1's), each with a check in `test_fightai` that fails on the code before it, and the simulator's AI mirrors every one. Decision 1 reaches one more hand-set boss than the count above names: Lucas and Dawn 2's Jolteon knows Double Kick.

Three notes beyond the game's AI, the first and third settled on 2026-10-21. The move pool survey and the OxiDex mark Mighty Cleave a stub, but its plain-hit script is right: the engine lets it through Protect because it lacks the CAN_PROTECT flag, so `EFFECTS_DONE_IN_C` in `tools/oxide/encounters/pokedex.py` should name IGNORE_PROTECT beside ALWAYS_CRITICAL (Ian: not a stub; done at `0b8c8ff1a2`). Take Heart's range is hg-engine's ALLY, where the later games aim it at the user; its script works on the user, so singles are right, but in a double battle the engine aims it at the partner, and whether it then fails beside a fainted partner was not checked. And the simulator's own mirror rates Twineedle on its calculator row's two hits where the game rates one, since `fightsim.row_hits` names HIT_TWICE alone where `TWO_HITS` names all three two-hit effects; its one carrier is Bug Catcher Jack's Beedrill, whose flags had no Evaluate Attack until 2026-12-24. That is a simulator fix, Ian's to approve with decision 1; it came with decision 1 (`c967e9e042`), since the AI's new count of two hits would otherwise have rated Twineedle on four.

## Changes of play, 2026-10-30

Ian's changes of play of 2026-10-29 (`overseer-protect-ai`): "Fix the Corrosion AI scoring, fix king's shield and burning bulwark to let through status moves, leave silk trap and obstruct ai". Each is marked "Oxide, change (Ian, 2026-10-29)" in `script.s`, and the simulator's AI mirrors each.

Corrosion. The engine has let a Corrosion holder's poison reach Poison and Steel types since element 5 (`subscript_poison` and `subscript_badly_poison`, for a status move, a hit's effect, a flung Toxic Orb or Poison Barb, and the poison Psycho Shift passes on), but Basic still scored such a move -10 into those types, so a Corrosion holder never used Toxic on the Steel types its design counts on. Three routines made that type assumption, and each now loads the attacker's ability first and skips the type test when it is Corrosion (none under Gastro Acid or Neutralizing Gas): `Basic_CheckCannotPoison` (Toxic, Poison Powder, Poison Gas and the rest), `Basic_FlingPoison` (the target's types only; the half that asks whether the AI's own Pokemon would be poisoned by its orb is unchanged, since the engine does not apply Corrosion to an orb's poison of its holder) and `Basic_PsychoShift_Poison`. The target's abilities, its status and Safeguard still count. Nothing else assumes it. Toxic Spikes' scoring (Basic and Expert) has no type test, and the engine's Toxic Spikes poison ignores Corrosion. Trick's Toxic Orb tests are about the orb's own holder, which Corrosion does not change. The Harassment table, Tag Strategy's partner poisoning and Expert's poison routines test no type. On 2026-10-30 the only trainers' Corrosion holders are two Galactic grunts' Salandit, with Smog and Venom Drench and no move these routines score, so the change acts once a team gives one Toxic, Fling or Psycho Shift.

King's Shield and Burning Bulwark now let status moves through in the engine, as Silk Trap and Obstruct have since 2026-10-30 (`BattleControllerPlayer_CheckMoveHitOverrides`). The AI scores all four as Protect and reads no target's Protect when it scores a status move, so nothing in the AI changes. Silk Trap's and Obstruct's AI is left as it is, by Ian's ruling.

Knock Off. Ian, the same day: "Drop the first-turn rule and make it a chance to fire with an item (66%, completely arbitrarily; makes it less than 50% chance of knock off if another move does more)". `Expert_KnockOff` still gives nothing into a target below 30% HP, no longer skips the attacker's first turn in battle, gives nothing into a target that holds no item (Basic's `Basic_CheckCanRemoveItem` already scores that -10; the test is made here too so the routine reads true on its own), and gives its +1 at 169 in 256, about 66%, where vanilla gave it at 76 in 256 (29.7%). Where another move does more, Evaluate Attack takes a point off Knock Off; the +1 then brings it level two times in three, and a tie is broken at random, so other things equal Knock Off is chosen about a third of the time there, under half, as Ian meant. `fightai.x_knock_off` mirrors it. 87 party members of trainers with the Expert flag know Knock Off on 2026-10-30.

## Safety Goggles and the Air Balloon, 2026-11-02

Ian's answer to the old question of the AI's held-item blind spots: "Only moves that fail". The AI learns two of element 7's items, and the rest (Rocky Helmet, Weakness Policy, the absorbing items, Covert Cloak, Clear Amulet and the others) stay unseen. Both rules read the item through a new command, `IfHoldEffectActive BATTLER, HOLD_EFFECT, JUMP` (`AICmd_IfHoldEffectActive`, appended to the command table so no opcode moves). It asks `Battler_HeldItemEffect`, as the engine's own checks do, so Klutz, Embargo and Magic Room stop the item, and a burst balloon, which the battle removes, is gone. It reads the real item on either side, as `LoadHeldItem` and the type chart do. Each line is marked "Ian, 2026-11-02" in `script.s`, and the simulator's AI mirrors both (`fightai.item_works`), each with a check in `test_fightai` that fails on the code before it.

Safety Goggles. `Basic_CheckPowderImmunity` scores -10 when the target's Safety Goggles work, after the Grass test and before Overcoat's. The test sits outside the Mold Breaker gate, since Mold Breaker does not get past an item. The moves are the powders Basic already lists (Cotton Spore, Poison Powder, Sleep Powder, Stun Spore, Spore, Powder and Magic Powder), which are the engine's `sPowderMoves` less Rage Powder, aimed at its user. The engine refuses the same moves in `BattleControllerPlayer_CheckMoveHitOverrides` (`subscript_safety_goggles`).

The Air Balloon. Every check that goes through the type chart already saw it: `IfMoveEffectivenessEquals` and `IfPartnerEffectivenessEquals` run `BattleSystem_ApplyTypeChart`, whose balloon branch marks a Ground move "no effect" (a flag inside `MOVE_STATUS_IMMUNE`), so Basic's -10 for a Ground attack into a balloon, and every other immunity test, was already in place before this change. What ignored the item were the four routines that test Levitate by name, and each now counts a working balloon beside it:

| Routine | What a balloon now does |
|---|---|
| `Basic_CheckMagnetRise` | the AI's own balloon holder takes -10 for Magnet Rise, as a Levitate user does |
| `Expert_Gravity` (Gravity, Smack Down, Thousand Arrows) | a target on a balloon counts as in the air: +1 at 75% |
| `TagStrategy_Gravity` | each of the four battlers on a balloon counts as Levitate does (-5 for the AI's side, +3 at 75% for the foes) |
| `TagStrategy_Earthquake` (Earthquake, Magnitude, Bulldoze) | a partner on a balloon is safe: +2, Mold Breaker or not |

The simulator does not run `TagStrategy_Gravity` at all, so that row has no mirror there. Two Levitate tests are left: Skill Swap's in Tag Strategy, which is about swapping the ability itself, and the roaming Pokemon's escape test, which no trainer reaches. On 2026-11-02 seven trainers hold an Air Balloon (Leader Wake, Ace Trainer Ernest, Cyclist Kayla, Worker Noel, Picnicker Summer, Ninja Boy Brennan and Scientist Shaun), all in single battles, and Ninja Boy Matthew's Shedinja holds Safety Goggles.

## Taunt into a taunted target, 2026-12-24

Ian, on the Volkner drafts: "you can never put taunt on an enemy Pokemon because they're just going to taunt over and over and over again". The engine fails Taunt into a target already taunted, and Basic never looked, in vanilla or in Oxide, so an AI with nothing better to do chose it again every turn until the first one ran out, 3 to 5 turns later. `Basic_CheckTaunt` now scores it -10, as `Basic_CheckTorment` does for Torment: a VANILLA FIX, ahead of the Oblivious check and outside its Mold Breaker gate. Expert has no Taunt routine and no other flag asks. Two AI Pokemon in a double can still both choose Taunt for the same target on one turn, since each chooses before either moves. `fightai._basic_effect` mirrors it, and the self-playing kit's check `taunt` holds it.

## Moves that could only fail, 2026-12-25

Ian picked "Fix the moves that always fail" on the findings of the odd-movesets search. Every trainer Pokemon carrying one of these moves (145 of them) fought the kit's test pair once on each build: before, 57 of 164 uses failed; after, none of 112.

| Move | Basic now | Kind |
|---|---|---|
| Wish | -10 while the attacker's own Wish is on its way (`IfWishIsPending`) | VANILLA FIX |
| Yawn | -10 into a target already drowsy, then the sleep checks as before | VANILLA FIX |
| Teeter Dance | Confuse Ray's checks: -5 into a confused target, -10 into Own Tempo or Safeguard | VANILLA FIX |
| Imprison | -10 when no foe on the field knows one of the attacker's moves (`IfNoFoeSharesMove`, the engine's own test on the real moves) | VANILLA FIX |
| Burn Up, Double Shock | -10 when the attacker is not, or is no longer, of the type the move spends | Oxide |

Trick and Switcheroo were an engine rule, not a score: a trainer's always failed. They now swap (`BtlCmd_TrySwapItems`), and the player's Pokemon gets its item back when the battle ends, before Pickup, win or lose (`BattleSystem_ReturnSwappedItems`). A wild Pokemon's still fails, and so does the player's on a trainer's Pokemon.

Two findings of the same search stay as they are, by Ian's choice. Knock Off's -10 against a Pokemon that holds nothing is **on purpose**: a player may leave the item off to turn a matchup round. The overflow that sends a 4x single-type counter in last (`switching-and-items.md`, bug 13) also stays for now. `fightai._basic_effect` and `fightsim` mirror the changes, and the kit's checks `waste` and `trick` hold them.

## A hit from its own partner, 2026-12-24

In doubles the AI judged whether to switch by the last move that hit its Pokemon, whoever used it, and then brought in a teammate that resisted that move and could hurt its user. When the user was its own partner (Discharge, Earthquake, Surf), it pulled out a Pokemon that was in no danger, to bring in a counter to its own side. `AI_HasPartyMemberWithSuperEffectiveMove` now answers no to a hit from its own side: a VANILLA FIX (Ian: "Fix it"), switching bug 11, held by the kit's check `ownhit`. The switch to an absorber is a separate rule and unchanged. The simulator's copy of the rule still reads a partner's hit; that matters only in a double battle, which no reading reads yet, so it waits with the other doubles gaps in the tracker's Scheduled list.

## Venom Drench into a target that is not poisoned, 2026-12-24

Ian, on a card, while building Bertha: "Yes, fix the AI". Venom Drench fails unless its target is poisoned or badly poisoned, and the AI scored it as Growl and never looked: ten of ten failed against healthy targets. `Basic_CheckVenomDrench` now scores it -10 there. The move is Oxide's own, so this is no vanilla fix. Bertha's Toxapex and two early Galactic Grunts know it. `fightai._basic_effect` mirrors the rule, and the self-playing kit's check `drench` holds it.

## The parts

| File | Covers |
|---|---|
| `how-the-ai-plays.md` | **the player's guide**, shown on the lookup page: scoring, what the AI knows, switching and baiting, and every change from vanilla. Any change to the AI updates it in the same commit, and the page is rebuilt with `ai_lookup.py page` |
| `basic.md` | the Basic flag: refusing moves that cannot work |
| `expert-1.md` | the Expert flag, its dispatch and its first half |
| `expert-2.md` | the Expert flag, second half |
| `other-flags.md` | every other flag, the double-battle driver, and which double-battle faults Oxide's own battles reach |
| `switching-and-items.md` | the damage the AI calculates, switching, replacements and item use |
| `expert-gaps.md` | Platinum's own moves with no Expert routine, grouped by effect, with what else scores them |
| `expert-new-moves.md` | every learnable new move and the Expert routine it takes, or why none |
| `other-flags-new-moves.md` | every learnable new move in the nine other flags: what each flag now does with it, or why nothing |
| `flags-guide.md` | Check HP, Weather, Harassment and Risky against the moves they act on, with the chances, and the rule for which teams carry each (2026-10-31) |

Each of the first five parts ends with its apparent bugs, every one labelled as present in vanilla Platinum or introduced by Oxide and headed by a line saying which are fixed, then a pointer to the battle_edits fixes that fall in it, then what Oxide's new moves, abilities and types do there. Fixing a bug that is present in vanilla is Ian's call and is always called out as such.
