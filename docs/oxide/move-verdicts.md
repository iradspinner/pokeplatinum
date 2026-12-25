# Is an unused move bad, or overlooked?

A quick reference for anyone building a team, a learnset or a moveset. On
2026-12-25 the player could have 597 moves. 102 of them were on no boss, no
ordinary trainer and no simulated player six, and 69 more were on ordinary
trainers only. Ian asked whether that was the box's doing, a real problem, or
fine. This page and `move-verdicts.tsv` beside it hold the answer for all 171.

## How to use it

Look the move up before you add it, skip it or cut it:

```
grep -i '^sing' docs/oxide/move-verdicts.tsv
grep -i 'magnezone' docs/oxide/move-verdicts.tsv | cut -f1,8,9,16
```

- **worth using**: pick it for a team or a trainer when an owner is there.
- **fine**: leave it alone. The `reason` column says why nobody picked it.
- **problem**: a dud where it is learned. Do not add it to another list, and
  take its slot first when a list needs room.

A move missing from the table was already on a boss or in a chosen six. This
is a guide and not a rule: judge each Pokemon on its own.

## What the numbers mean

- `chosen_sixes`: how many of the 132 boss readings (44 fights, three boxes
  each) chose a Pokemon that could have used the move. Zero means "nobody uses
  it" says nothing: 75 of the 171 are like that, and 53 never had an owner
  in a box at all. That is the box's bias.
- `best_share`, `best_gain`: the move was offered to its best owners against
  Candice, Cyrus 2, Cyrus 3, Aaron or Bertha. The share is how often it was the
  best thing to do, and the gain is points per 100 for the six, in its best
  fight. A useless move reaches about 0.16 by luck.
- `trial_passed`: a share of 0.15 or more and a gain of 0.5 or more.

The verdict is a judgement read against those numbers. It is weak on three
points: the trial used late bosses only, support moves are under-used by the
simulator, and no double battle was played. Level-up levels are as of the date
above, so read `res/pokemon/<name>/data.json` before relying on one.

## Worth using

Accelerock, Aqua Step, Bitter Malice, Lumina Crash, Mystical Power, Snipe Shot, Tachyon Cutter, Thunderclap, Copycat, Dragon Rush, Lovely Kiss, Luster Purge, Metal Burst, Mystical Fire, Octazooka, Psyshield Bash, Sing, Sky Uppercut, Stone Axe, Wake-Up Slap.

5 more passed the trial but arrive late or need a plan: Origin Pulse, Sappy Seed, Wave Crash, Stockpile, Teeter Dance.

## Problems

Skull Bash was one until it hit in one turn; it now sits in "fine".

Camouflage, Crafty Shield, Embargo, Frustration, Heal Block, Magic Room, Miracle Eye, Mirror Move, Mist, Power Swap, Power Trick, Role Play, Trump Card, Mimic, Recycle, Refresh, Rolling Kick, Spit Up, Swallow.

These are the places where a dud took a level that mattered. Ian approved all
of them on 2026-12-25 ("All 18") and they are built, earlier stages included, so
`learned_at` in the table is after the change.

| Where | Before | Now | Why |
|---|---|---|---|
| Blastoise 39, Seaking 35, Sharpedo 50 | Skull Bash takes two turns | One turn, 95 power, still +1 Defense | Sky Attack was fixed the same way. One edit helps three lines. |
| Drifblim 27 and 28 | Swallow, Spit Up | Drop both, add Air Cutter at 28 | It has no Flying attack between Gust at 11 and Oblivion Wing at 46. |
| Carnivine 30 and 32 | Spit Up, Swallow | Drop both, add Sleep Powder at 32 | It learns Spit Up before Stockpile, when it can only fail. |
| Pelipper 37 and 39 | Swallow, Spit Up | Drop both, add Air Slash at 39 | It has no special Flying attack until Hurricane at 58. |
| Cradily 67 and 68 | Spit Up, Swallow | Drop both, add Recover at 67 | A slow wall that learns no healing by level until Giga Drain at 69. |
| Mawile 50 and 52 | Swallow, Spit Up | Drop both, add Swords Dance at 52 | Swords Dance has 1 PP here, so it stays a one-time plan. |
| Qwilfish 24 | Spit Up | Barb Barrage | It doubles on a poisoned target, right after Toxic Spikes at 21. |
| Lanturn 28 and 29 | Swallow, Spit Up | Drop both, add Icy Wind at 28 | Slowing the target suits a slow, bulky Pokemon. |
| Mandibuzz 50 | Embargo | Roost | A bulky bird with no healing move and no way to get one. |
| Klefki 44 | Magic Room | Dazzling Gleam | Its first strong special Fairy attack is Moonblast at 66, unless a TM is spent on it. |
| Gothitelle 61 | Magic Room | Moonblast | It reads the stars, and nothing it learns is strong against Dark types. |
| Mr. Mime 43 | Role Play | Dazzling Gleam | It has no Fairy attack until Moonblast at 63, unless a TM is spent on it. |
| Meloetta 71 | Role Play | Aura Sphere | A special Fighting attack that fits its better stat. |
| Altaria 46 | Refresh | Cotton Guard | Its whole body is cotton. It has 1 PP here. |
| Lickilicky 41 | Refresh | Wish | A slow, heavy Pokemon that can heal a partner. |
| Electivire 72 | Rolling Kick | Close Combat | It is a Fighting type here and stops at Brick Break. |
| Slowking 53 | Trump Card | Slack Off | Slowpoke learns it at 39 and Slowbro at 41. Slowking alone misses it. |
| TM21, Ace Trainer Deanna on Route 225 | Frustration | Aura Sphere | Return is won on the same route and does its job. |

The other duds cost little where they are: Mirror Move (Blaziken 64 and Mandibuzz 70. A better attack follows within three levels); Lock-On (The Regi trio at 73, after their real moves); Power Swap (Espeon 78, after everything it needs); Miracle Eye, Camouflage, Crafty Shield (Early levels, one line or a few each. A dud there costs little); Mist, Heal Block, Embargo, Recycle (Filler on lists that have a good move within a few levels. Mandibuzz is the exception above); Mimic, Power Trick (Early, and a little personality for Sudowoodo and Medicham).

The verdicts are written by hand and nothing regenerates them. Correct a row in
the table when a list or a move changes. The trial's data and scripts are in
the project files under `reports/unused-moves/`.
