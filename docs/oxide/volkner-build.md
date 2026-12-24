# Volkner's team, built

Built on 2026-12-24 from the final draft Ian agreed that night ("Go ahead and call that good for the final draft", then "Yeah, let's go ahead and build that"). The ROM builds, the gym battle starts as a double against Volkner alone, and the self-playing kit fought the team as the ROM holds it 48 times with no fault. Nobody has played it in the game. It lands on Ian's word.

## The team

A double battle, cap 68. Lanturn and Vikavolt lead. The tags are Basic, Evaluate Attack and Expert.

| Pokemon | Level | Item | Ability | Nature | Moves |
|---|---|---|---|---|---|
| Lanturn | 66 | Leftovers | Volt Absorb | Calm | Scald, Discharge, Icy Wind, Dazzling Gleam |
| Vikavolt | 65 | Metronome | Levitate | Modest | Agility, Discharge, Bug Buzz, Flash Cannon |
| Rotom (Mow) | 64 | White Herb | Levitate | Bold | Leaf Storm, Parabolic Charge, Will-O-Wisp, Hex |
| Emolga | 67 | Red Card | Motor Drive (hidden) | Timid | Discharge, Air Slash, Taunt, Encore |
| Raichu | 66 | Focus Sash | Lightning Rod | Hasty | Fake Out, Thunderbolt, Grass Knot, Reflect |
| Electivire | 68 | Life Orb | Adaptability | Jolly | Thunder Punch, Brick Break, Ice Punch, Earthquake |

The idea is spread Electric moves beside partners that take them for nothing or for gain: Discharge heals Lanturn, speeds up Emolga and is drawn off by Raichu, and misses nobody on the other side. The levels are a balancing lever, as Ian asked: the ace at the cap, the strongest stat line after it lowest, as Wake's Goodra and Byron's Magearna are.

## What Ian decided

He took the Fable draft as the base over the Opus one, chose the Red Card for Emolga on a card, and left Sticky Web out, to come back to if a way turns up to make the AI lay it beside a receiver. He liked the White Herb with Leaf Storm.

## What the build changed beyond the team

- The gym script names Volkner in both foe slots, which is what makes the game start a double against one trainer. The trainer file's double battle mark alone does not.
- Volkner turns away a player with fewer than two Pokemon able to fight, as the twins do, with one new line: "...One Pokémon? I send out two at a time. One against two is no battle at all. Come back with two that can fight." The line is mine, for Ian to reword.
- Leaf Storm is on Rotom's egg list, the trainers' palette. The other 23 moves are on each line's own lists by its level.

## What was checked

| Check | Result |
|---|---|
| The gym script from a made save, one Pokemon | He says the new line, no battle starts |
| The gym script from a made save, six Pokemon | Lanturn and Vikavolt come out together |
| 12 fights, the player choosing moves at random, today's AI | No fault. Volkner lost 3.0 Pokemon a fight and won 11 |
| The same 12 with the two AI fixes merged | No fault. Volkner lost 2.75 a fight and won 11 |
| 12 fights with a planned opening (two Fire types, two Rock types, two Earthquake users), each AI | No fault. The openings play as they did for the draft |
| Every move used at least once | 23 of 24. Emolga never used Encore |
| Items and abilities seen working | Leftovers, White Herb, Red Card, Focus Sash, Volt Absorb, Motor Drive, Lightning Rod, Levitate |

The random player shows that the team works, and says nothing useful about how hard it is. The two AI fixes are the Taunt fix and the own-partner switch fix of `claude/project-thread-b50bpw`, which had not landed when this was built. With them Volkner withdrew a Pokemon 10 times in 24 fights where today's AI did 16 times, never Raichu where it had been pulled 3 times, and none of Emolga's 6 Taunts failed where 6 of 11 had.

## Open, for Ian

- Emolga's Encore did not come out in 48 fights. The AI uses Encore only after a move on its own list, mostly status and setup moves, and these players only attacked. Taunt already stops a setup turn, so Encore mostly repeats it. Follow Me, his idea for that slot, was played over the same 24 fights on today's AI: Emolga used it 11 times, in 9 of the 19 fights it entered, and the Red Card went off 8 times where it had 3. Volkner won 11 of the 12 random fights either way, and 7 of the 12 planned openings where he had won 10, too few fights to call a difference. The branch holds Encore until he chooses.
- Electivire is four attacks of four types, the shape he called out the same night as repeated across late teams. It is the ace and his approved sheet, so it stays unless he says otherwise.
- The Fight Area tag's Volkner half brings Raichu, Rotom and Electivire again. It was built before this team and may want other Pokemon now.
- Rich Boy Trey on Route 222 has had five Pokemon since the League build, so nothing is left to do there.
- The player's best opening is two Earthquake users, which drop Lanturn on turn 1. An Air Balloon on Lanturn in place of Leftovers is the lever if that proves too easy.
