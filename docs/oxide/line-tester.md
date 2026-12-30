# The line tester

All six checks pass: Ian passed checks 1 and 4 by eye on 2026-11-02, the calculator's Fight button opening a battle and his Gardenia box 3 line showing Solrock's Stealth Rock 75 and Zen Headbutt 25 percent on turn 1.

A Battle tab for the OxiDex, planned on 2026-10-14; version 1 landed at 5b14152df on 2026-10-21. Ian sets up a party, presses Fight against a trainer's team, and plays his hand-made line turn by turn on the same simulator and trainer AI the readings use, seeing the AI's odds for every move and every way each turn can go. Checks 1 and 4 wait on Ian (the tracker's line tester item).

A boss with hidden teams (Cyrus 3) is listed once for each team, since the save file picks the team and the starter does not. The box stands at the scorer's level for the fight, which is the boss's own ace, or the split's cap for a boss that closes a split or is marked `no_own_cap` in `fights.json` (Mars 3, Jupiter 2 and the four officers on Mt. Coronet, Ian, 2026-12-22).

## Summary

Ian asked for it on 2026-10-14, the day after the Gardenia testing, when each question about his box 3 line needed a script of its own:

> I want to try to set up a tool in Oxidex for when we're testing lines for fights similar to when I build my Ian-line when we were doing the Gardenia testing yesterday. My idea for this too would be that I use the party funcitonality in the calc tab to set up my party of 6 going into the fight (or you can import a specific box's team to the tool that I can then play with) then click a button to fight a specific trainer's team, where we then play it out turn by turn with full in game AI logic (or the sim equivalent) so I can verify the integrity of hand-made lines. I'd also like to see their likelihood of each move each turn.

His answers the same day to the Overseer's four questions:

| Question | Answer |
|---|---|
| How each turn's luck is settled | A branch tree: after his choice, every way the turn can go with its exact chance; he follows one or rolls at real odds, and every turn stays a point he can return to |
| Whether a reading's box holds him to the scorer's rules | Warn, don't block |
| How much of the scorer the tool shows | Battle only, for now: no planner advice and no line win rate |
| When it is built | After the simulator fixes (the tracker's Scheduled list) |

Later the same day a side agent noted that the planner's turn outcomes carry each damage band on from one roll inside it, so a close call could look safer than it is, and Ian added: "It should have an option that I can toggle a crit or pick an option along with the random chance play-by-play." So every chance check in a turn can be pinned or left to chance, and play always continues from an exact roll (the section "How a turn is settled").

The tool reads the simulator and never changes it. Nothing in `fightsim.py`, `fightai.py`, `perfectline.py`, `plplan.py` or the other `pl*.py` modules is edited, so the simulator's freeze does not apply and no reading moves. It runs the simulator's copy of the trainer AI, written from the game's AI scripts, which is the AI the scorer trusts; the game's own code could run only in an emulator, and sessions never launch one. Version 1 is singles only, since the turn enumeration and the planner are singles only, and the readings leave tag battles out for the same reason.

Version 1 is done when these checks pass:

1. The calc's Fight button opens a battle of its party against the trainer on the calc's right side (a headless browser test, then Ian once).
2. The page's AI odds equal `plplan.ai_distribution`'s in every position of a test line, mixed over the turn's Quick Claw rolls (a test).
3. The page's overview of a turn's outcomes equals the simulator's own enumeration, and following one continues from an exact roll inside its band (the one Ian picks, the band's worst for him, or one drawn at its odds), never from the band's stand-in (a test).
4. Ian's Gardenia box 3 line, built by the snippet at the end (from the catches of 2026-10-13, since box 3 lost Bounsweet and Seedot when each box became one run on 2026-10-15), shows the speeds, damage ranges and AI odds the snippet prints on the same tree (the helper checks, then Ian looks).
5. The diff touches only the OxiDex, one new module and one new calc patch, and the simulator, AI and scorer files are unchanged (`git diff --stat`).
6. A pinned check plays exactly as pinned and the rest are drawn at real odds: over many plays of one turn with nothing pinned, each check's outcomes come up at their odds, and with a crit, a roll or the AI's move pinned, that check never varies while the others still do (a test).

## What a turn shows

Each position shows both active Pokemon (HP, status, stat stages, item, ability), both benches, and the field: weather and its turns left, screens, hazards, Tailwind and Trick Room. With it:

- Both Speeds after every modifier, and the turn order, with priority and the Quick Claw's chance.
- The trainer AI's odds for every move and switch, from `plplan.ai_distribution` mixed over `plplan.quick_outcomes`, since the AI reads the turn's Quick Claw rolls.
- Each move's AI score, so Ian can see how close the AI is to changing its pick. `plplan._build` reads each slot's score odds through `fightai.score_slot` and `plplan.outcomes`, and the page reads them the same way.
- The damage rows both ways, from the simulator's own numbers (`Battle.rolls` and `Battle.damage`): every roll as HP and percent, the crit, and the chance to knock out from the current HP. They match the calc, since both use the same damage code. A power the battle's state doubles is shown doubled (Infernal Parade and Hex on a statused target, Venoshock on a poisoned one, Facade, Brine, Wake-Up Slap), as `perfectline.attack` doubles it, and one that hangs on the turn itself (Payback, Assurance, Avalanche, Pursuit, Lash Out) gets a second line saying when it doubles. A held Metronome shows what the move's next use would deal. Set damage, Beat Up, Magnitude, Present, Spit Up, Fling and Natural Gift read the rows the turn reads (all since 2026-12-27).
- A warning on any move or ability in the fight that `simulator-gaps.md` still lists as open. A move is matched through its effect in `res/moves`, since the list's rows name effects and shorten long move lists.

The menu is every move the game would let Ian choose (with PP, and not barred by Taunt, Disable, Encore, Torment or a Choice lock) and every living bench member. `plplan.options` drops the moves that would do nothing, so it is not the menu.

When he picks his action, the page shows the turn two ways: an overview of its outcomes, most likely first, and the list of the chance checks the turn makes, any of which he can pin (the next section). For the overview, `plplan.turn_outcomes` gives, for each of the AI's choices weighted by its odds, the positions the turn can reach with their chances. Each line says what happened (the AI's move, hits, crits, effects, a sleep's length), both sides' HP after as a range, and any faint. After a faint he picks his replacement, and the trainer's replacement is a check like any other, drawn at its odds or pinned.

He can also set a position by hand (HP, status, stages, weather, field) and read the odds there, as the Gardenia scripts did for Golbat at two-thirds HP.

## How a turn is settled

The planner's enumeration is built for the scorer's averages, and it blurs exactly what a hand line turns on. Of a hit's 16 damage rolls it groups those that knock out, splits the rest into at most three bands (`ROLL_BANDS`), and plays each group on from its middle roll (`EnumDice.roll_grouped`); it then merges positions whose HP agree within a sixteenth of each Pokemon's maximum, keeping the likelier one (`turn_outcomes`, `HP_BUCKETS`). A line where Tsareena survives the next hit at 44% but never at 38% would look safe if the band's stand-in sat at 44%. So the tester never continues from a stand-in: every position it reaches comes from exact rolls.

After Ian picks his action, the page lists every chance check the turn will make, in order, each with its odds: the Quick Claw rolls, the AI's choice (its odds from `ai_distribution`), a speed tie, each move's accuracy, its crit (for a multi-hit move, how many hits crit), its damage roll (all 16, each with the damage and the HP it leaves; since 2026-10-21 a move of several hits rolls each hit as a check of its own, as the game does), each secondary effect, full paralysis, a confusion self-hit and its roll, a thaw, and the lengths of sleep, confusion, Taunt and binding. Each check is left to chance unless he pins it: he can toggle a crit on or off, pick the AI's move, pick a roll, or make an effect land or miss. Play runs the turn with the pinned checks as set and every other check drawn at its real odds, and Roll is Play with nothing pinned. A pin can change which checks come after it (a move that misses has no crit check), so the list is rebuilt after every change, and a pin that no longer matches its check is dropped with a note.

The tester's own dice give this without touching the simulator. They answer the same calls as the planner's `EnumDice` (`bad`, `good`, `lands_on_player`, `roll`, `roll_grouped`, `pick_weighted`, `crit_count`, `sleep`, `confusion`, `taunt`, `bind`, `outrage`, `thaws`, `tie_player_first`, `choice` and `confusion_roll`), recording each as a check with its odds and returning the pinned outcome or a drawn one. Where `perfectline` asks for a hit's roll through `roll_grouped` it passes the damage of every roll, so the 16 values on the page are the simulator's own; where it asks through `roll` alone, the page works each roll's damage out with `Battle.damage`. Either way the dice return one exact roll, pinned or drawn evenly from the 16. The AI's choice and the Quick Claw rolls are settled before the turn runs (`b.quick`, then the action handed to `perfectline._turn`), pinned or drawn the same way. Each check is labelled with the Pokemon and move it belongs to. Where a call does not carry enough to say, the tester may wrap the simulator's move function in its own process with a pass-through that records the current user and move and changes nothing else, and a test checks every label.

The overview's outcomes are shortcuts into the same pins. Following one pins the checks that define it and opens its band's rolls, each with the HP it leaves, so Ian picks the roll, or takes the band's worst for him (his own hits at their lowest, the trainer's at their highest), or draws one within the band at its odds. For a move of several hits, following a band plays every hit at the band's roll.

## How the turn screen is laid out

Ian's review of 2026-12-23 found the turn screen the worst page in the tool: the tree lost its text past about 20 turns, the text was the smallest in the OxiDex, and a faint asked its question over the position from before the turn. He approved the rework from four pictures the same day. Its rules:

- The left column is the turn list. The first line played from a position carries on at the same depth, and another way tried from that position is listed straight after the turn it replaces, one step in. Depth counts the times a line turned off an earlier one, never the turns played, so row 60 is as wide as row 1. Each row gives Ian's action, the trainer's, the turn's chance, and both active Pokemon after it; a row may take two lines.
- Text is 16px with nothing under 14, the Trainers tab's sizes, and the three columns grow with the window.
- "Last turn" sits above the position and tells the turn in plain words: what each side did, each Pokemon whose HP moved as a bar with the part lost marked, who fainted and who came in. The worker builds it from the positions before and after (`turn_account`), so it needs no log from the simulator. The turn's chance checks fold under it.
- The move menu is always the first card on the right, with Play under it, so neither moves from turn to turn. 1 to 4 pick a move and Enter plays; no key sends in a Pokemon, since that cannot be taken back in a blind trial.
- A turn that stops for a replacement sends the position as it stands with it (`needs.now`). The page shows the hit that made the hole, holds back the old position's tables, and asks who comes in where the move menu was.

## The tree

Every position is a node, kept with `plplan.clone`. A node records Ian's action, every check of its turn with its outcome and whether he pinned it or it was drawn, and the exact rolls played; any node can be reopened to choose differently. Its chance is the product, along its path, of the chances of the overview outcomes its turns fell into, so a band played at one roll counts as the whole band, and the node names the roll it played. The tree's summary gives the share of the chance its played branches cover, and the share of that ending in a win, from the played leaves alone; by Ian's answer no planner fills in the rest.

A line saves as a file under `~/oxide-lines/` that reloads to the same tree: the party, the trainer and its branch, and each node's action with the outcome of every check in its turn, so that a replay reproduces every position exactly. It exports as a plain transcript too, and the Overseer can open the file in Python to check a position.

A button for "the game did something else here" saves the node, the path to it and Ian's note under `~/oxide-lines/mismatches/`. The Overseer turns each into a gap row; a fix to a behaviour outside the approved list still needs Ian's yes.

## The party

From the calc, a Fight button under its party (a new patch in `calc/VENDORED.md`, checked by `test_m8`) sends the six species of `currentParty`, each with its "My Box" set from `customsets` (level, nature, ability, item, moves, IVs, EVs), and the trainer on the calc's right side. A set becomes a simulator record through `plteam.record`, keeping its own IVs and EVs. The held items go in `st["held"]`, which `perfectline.make_battle` uses in place of the scorer's own item rule. Since 2026-12-27 the damage counts them too: an item only a calculator row can count (Eviolite, a resist Berry, Expert Belt and the like) is in the Pokemon's own rows (`fightsim.player_row_item`).

From a reading, Ian picks the fight and box 1, 2 or 3, and the tester loads that box as `plgoal3` reads it (`roll`, `cut`, `met`, `level`, `records`): at the reading's level, with each member's legal pool, and with the scorer's six and movesets as the starting party where a reading has chosen them. The calc's own box follows the live save and is left alone; Open box in Calc lends the reading's box to a second calculator that keeps it in memory (`calc/VENDORED.md`, patch 23), and Use this party in Battle brings that calculator's party back.

Choosing a team fills the whole tab since 2026-12-22 (the design pass: Ian had very little room to see the box, its moves or the team he would meet). The trainer's six sit across the top with stats, item and moves, and buttons for each branch that has a different version of the team. The whole box is below as tiles, found by name, type, ability, area or move and sorted by catch order, name or a stat. The six and the chosen Pokemon's full move list are on the right, with the warnings as they arise. The picks are kept in the browser for each fight, box and blind setting. The scorer's six is never filled in by itself; a button takes it, with the Capsules it spent, and a blind trial has no such button.

The chosen Pokemon's card shows its two regular abilities as a pick between the one its catch rolled and the one an Ability Capsule gives, with how many of the run's Capsules the six uses (one from Wake's split, two from HQ's, three from Barry's; 2026-12-29). A swap past them is warned about and never blocked, and a search for an ability also finds the Pokemon a Capsule would give it to. Each fight here has all the Capsules the run has by its split: the tab does not know what an earlier fight spent. The hidden ability is not offered, since the run's one Ability Patch is not counted. Open box in Calc and Use this party in Battle carry the ability both ways.

With "Give out held items by the scorer's rule" unticked, each of the six picks from every held item the player can have by the end of the split, with the copies there are (`helditems.py`, 2026-12-29): balls, hidden items, gifts, prizes, shops, Berry trees and what a traded Pokemon comes holding. Until then the list was the scorer's own (`fightsim.player_items`: a type booster of each type, Leftovers, Sitrus Berries and the Macho Brace), which at Gardenia is three kinds of nineteen. The scorer's rule and every reading still use the short one. Left out are items that do nothing in a trainer battle (Soothe Bell, Everstone, Exp. Share and the like), Berries given at random each day, and what wild Pokemon hold. The simulator leaves out what Destiny Knot, Leppa Berry, Mental Herb and Ring Target do for their holder, and has damage for Fling and Natural Gift only with the items the scorer hands out and, for Natural Gift, the resist Berries; the tab warns about each.

The warnings flag, without blocking, a nature other than the reading's (Hardy), IVs other than 15, an ability other than the reading's slot or its swap, more Ability Capsules than the run has by then, a move outside the member's pool at that level, an item the player can't have by the split or more copies than there are (`helditems.stock`), and a level above the reading's. A calc party gets the level and item warnings against the fight's split, and the move warning against its line's pool from the line's earliest catch in that split.

## A blind trial

Ian chose this on 2026-12-22, to compare his own play of Cyrus 2 with the reading before that fight lands. Blind trial, a tick box in the New battle card, starts a line that shows what a player would know and nothing of the scorer's. The box opens with no six ticked and each Pokemon's last four level-up moves. The position still shows the speeds, damage and field, but the AI's odds and scores, the chance checks, the overview, the hand-set position and the tree's chances are gone. Each turn is rolled at real odds from the newest position, with no going back, and the only thing it asks is who comes in after a faint. The worker leaves the odds out of what it sends and refuses the rest, so the page cannot show them by mistake. The transcript opens once the fight is over.

The box shows more ways to raise each catch than the reading's (Ian, 2026-12-22, who found box 2 full of unevolved Pokemon and short move lists; since that day the reading's box has the stones, TMs and tutors too, `how-a-fight-is-read.md`). The blind box keeps the reading's catches, genders, level, natures and IVs, and lists the evolutions whose item can be had by the end of the fight's split, the TMs, HMs and tutors in reach by then, and each stage's level-up moves for as long as it could be held back. A catch that can become several Pokemon is listed as each, and a party takes one. Each move says where it comes from. A party that asks for more stones or TM copies than there are is warned, not blocked, as with the tester's other rules. What the box does not check: that two moves of different stages could both be learned in order, that the same stone was not spent on another catch, and what a tutor costs. The relearner is left out.

A trade that asks for a named Pokemon is in both kinds of box since 2026-12-25 (Ian, who looked for Meloetta against Cynthia): box 1 has Suicune for its Snover, boxes 2 and 3 Meloetta for their Finneon. Its tile says what it costs, and adding it takes that Pokemon, and the place's own catch, out of the six.

The line's file records `blind` in its setup beside every turn's action and checks, so each choice can be graded afterwards by loading the line and weighing its options with the planner. Fight again makes a new line, so the first attempt stays on file. The team shown beside the box is the named branch's, the one the battle plays. A blind trial can open the calculator, whose own AI hints are upstream's and not the scorer's odds.

## The trainer

Any trainer the readings can parse (`plscore.parse_fight`), with the variant that follows the player's starter. The trainer's file may come from any branch, read with `git show`, so a draft such as the Galactic study branch's can be tested before it lands; everything else comes from the current tree.

### The Test Trainer

The first row of the Trainers tab is a trainer who is not in the game (Ian, 2026-12-26), whose team is there to try an idea on. Its page is any trainer's sheet without a Save: every edit is kept at once unless it has an error. It takes the place of a trainer of the game, picked by name, and that gives it a split, a cap, weather and a box. Any other trainer's page has a button that copies its team there, and one press brings back the team a copy replaced.

The calculator lists it as "Test Trainer", an open calculator follows each edit, and its Fight button works against it. The Battle tab has a Test Trainer button beside "As the game is now", for the boss or Ace Trainer on the screen. A battle keeps the team it began with, so a saved line replays after the team has changed; Fight again with "Test Trainer" takes the team as it is now. A double battle is not played.

The team is in `test-trainer.json` beside the OxiDex's settings on Ian's PC (`~/.config/oxidex/`), never in the tree. When Ian says to look at it, run

```
python3 -m tools.oxide.encounters.testtrainer
```

which prints the team, its place, cap and AI flags, or its file with `--json`. In the cloud it reads the branch `claude/test-trainer`, where Ian's own copy of the OxiDex sends the team once it has been left alone for a minute.

## The Calc tab's View %

Since 2026-12-27 (calc patch 25) the calculator's View % shows this tool's odds too. Ian had asked whether those odds were right, since they did not seem to update. They were not: upstream's evaluator is a sketch of three AI flags, it never read the trainer's Pokemon's HP or either side's Speed, and any click closed the panel.

The panel now sends what the page shows to the line tester's worker (`/api/battle`, op "odds", `calcodds.py`), which sets up the same position and reads `ai_odds`. It stays open, and asks again after every change. A matchup's first answer takes up to a second, or about five just after the server starts, and a change to HP, a stage or the field a tenth of a second.

The AI reads things the calculator has no field for. The panel asks for four of them: the turn (the battle's first, the one a Pokemon comes in on, or a later one), Trick Room, moves with no PP left, and whether a side is down to its last Pokemon. It cannot know the rest: Toxic Spikes and Sticky Web, Taunt, Encore, Disable and a Substitute, which move either side used last, and the HP of the Pokemon on the bench, which it takes as full. The Battle tab knows all of it. Double battles are refused, as here.

Both were held against the real AI's logged scores over 160 random single battles in the test kit, 1,048 turns:

| | Upstream's View % | The new one |
|---|---|---|
| Its favourite was one of the AI's best scored moves | 72% | 94% |
| Turns where it gave 0% to a best scored move | 104 | 27 |

The 27 are all later turns. Giving the simulator more of the logged state (the last move used, Toxic Spikes, Sticky Web and the like) cut them to 19, and the rest are not traced. Of the 158 opening turns, 156 have every score as the real AI logged it. The other two were faults here, both fixed on 2026-12-27 (findings log): the player's Eviolite was left out of Worker Conrad's Torkoal's damage, and the simulator's AI judged Psychic Maxwell's Xatu's Future Sight by the damage it lands, where the game's AI judges it by more.

## Not in version 1

- The planner's advice and a line win rate. Ian chose battle only on 2026-10-14; ask him before adding either. The pieces exist: `Planner.decide` took 5.5 seconds in the measurement below, and its `last_parts` holds each option's chance of losing and expected faints.
- Double and tag battles. There is no doubles turn enumeration yet, and the readings leave tag battles out until a doubles planner exists.
- Gauntlet chains, carrying HP, PP and status from one fight to the next (`plplan.CARRY` holds a section's carried state).

## Measured on 2026-10-14

Gardenia box 3 with Ian's six, at bf04a3fea, in one process:

| Step | Time |
|---|---|
| `ai_distribution`, the AI's odds on turn 1 (Solrock: Stealth Rock 75%, Zen Headbutt 25%) | 4 ms |
| `turn_outcomes` for Razor Leaf against Stealth Rock (3 merged positions) | 1 ms |
| `Planner.decide`, not used in version 1 | 5.5 s |

This snippet builds Ian's six at the readings' rules (level 26, Hardy, IVs of 15, the first ability) through the tester's own `build`, as `test_linetester` does, and is the base of check 4. It printed the 75 and 25 percent above on 2026-10-21. The snippet of 2026-10-14 rolled box 3 from the encounter tables instead, and has failed since each box became one run (2026-10-15), as box 3 no longer holds a Tsareena.

```python
from tools.oxide.balance import fightsim as fs, plplan, plteam
from tools.oxide.encounters import linetester as lt

SIX = [("SPECIES_TSAREENA", ["Razor Leaf", "Rapid Spin", "Double Kick", "Taunt"]),
       ("SPECIES_CARBINK", ["Reflect", "Ancient Power", "Draining Kiss", "Rock Throw"]),
       ("SPECIES_NUZLEAF", ["Fake Out", "Silver Wind", "Snarl", "Bullet Seed"]),
       ("SPECIES_GOLBAT", ["Dual Wingbeat", "Leech Life", "Bite", "Poison Sting"]),
       ("SPECIES_BRELOOM", ["Bullet Seed", "Mach Punch", "Headbutt", "Leech Seed"]),
       ("SPECIES_CORVISQUIRE", ["Dual Wingbeat", "Drill Peck", "Steel Wing", "Taunt"])]
blob = fs.calc.blob()["poks"]
recs = [plteam.record(c, 26, "Hardy", blob[plteam.species_name(c)]["abilities"]["0"], 15, mv) for c, mv in SIX]
setup = {"fight": "gardenia", "variant": 0, "records": recs, "moves": [mv for _c, mv in SIX], "held": None, "lead": 0}
st, team, boss_keys, flags, b, split = lt.build(setup)
b.quick = {}
print(plplan.ai_distribution(b))
```

The two scripts of 2026-10-13 that the tester replaces asked what Ian's line raised: the speeds in the sun, each hit's range as a share of HP with its crit, and the AI's odds at positions set by hand (Golbat in on Natural Gift at two-thirds HP, Exeggutor at three quarters, Nuzleaf confused by Swagger at +2 Attack). The tester answers those questions without a script.
