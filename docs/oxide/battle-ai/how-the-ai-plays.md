# How Oxide's trainer AI plays

[Look up any move, or load a trainer's flags](https://claude.ai/artifact/KM2MR8rvD2U2soDNqU8JVn): the page writes out every rule the AI runs on a move, straight from the game's AI script. In the repo, `python3 tools/oxide/ai_lookup.py show "Will-O-Wisp"` prints the same. This file is the background to those rules: how a score is used, what the AI knows, exactly when it switches, and what Oxide changed. It describes the game as of 2026-12-25.

## Whose Pokemon is meant

Every rule names the side. **The trainer's Pokemon** is the one on the field that the AI is choosing a move for. **The player's Pokemon** is the one it faces, and in a double battle the one the move is aimed at. A Pokemon **on the trainer's bench** belongs to the trainer and is not on the field.

**Ally** is used only for double battles, and means the other Pokemon on the same side of the field: the trainer's ally Pokemon stands beside the trainer's Pokemon, and the player's ally Pokemon stands beside the player's Pokemon.

## How a turn is decided

The AI first asks whether to switch. Only if it stays does it score its moves.

Every move that can be used starts at 100. A move that cannot be used (no PP, Disabled, Taunted, locked by a Choice item) starts at 0. Each flag the trainer has then runs its own rules on each move and adds or takes points. The flags do not see each other's results, and "stop" ends only the flag it is written in. A score cannot fall below 0. The highest total is used, and a tie is broken at random. A lead of 1 decides it as surely as a lead of 10.

The AI never sees the move or switch the player picks this turn. It never weighs accuracy.

In a double battle each of the trainer's Pokemon scores every move against each other living Pokemon on its own, its ally included. It takes the best move for each target, then the best target. It aims at its ally only if that score is 100 or more. The trainer's two Pokemon choose alone, so both can aim at the same target. Tag Strategy is always on in a double battle, whatever flags the trainer carries.

## What it knows

| Thing | What it knows |
|---|---|
| HP, status, stat stages and types of the player's Pokemon | Always, exactly |
| Which Pokemon moves first | Always, from the real stats, items, stages, status, Tailwind and Trick Room. On a Speed tie, "faster" and "tie" each come up half the time, and "slower" never does. A Quick Claw makes the AI guess wrong 1 time in 5, whether or not the claw goes off |
| Item held by the player's Pokemon | Always |
| Moves of the player's Pokemon | Only the ones the AI has seen since that Pokemon came in |
| Ability of the player's Pokemon | Once it has shown. Until then the AI picks one of the species' two normal abilities at random, again for each rule. A species with one ability is known. A hidden ability is never guessed. Shadow Tag, Arena Trap and Magnet Pull are known from the start |
| The trainer's own side | Everything, the moves and ability of its ally included |

A rule that says "certainly has" does not guess: the ability must have shown, or be the only one the species can have. When the player's Pokemon leaves the field, the AI forgets its moves and ability.

## The damage estimate

Rules that say "the AI's damage estimate" use the game's own damage formula at the top roll. Stats, stages, screens, weather, abilities, Choice items, type-boosting items, Expert Belt and Eviolite all count, and so does the real ability of the player's Pokemon, even one the AI has not seen. Sturdy counts at full HP. A two to five hit move counts as 3.1 hits, or 5 with Skill Link. Two and three hit moves count every hit.

| Left out | What it means in play |
|---|---|
| Critical hits | A critical knockout was luck, never the plan |
| Focus Sash and resist Berries | The AI goes for the knockout anyway |
| Life Orb and Metronome held by the trainer's Pokemon | The trainer's Pokemon hits harder than the AI planned |
| Power that doubles in the right case | Facade with a status, Hex, Venoshock, Barb Barrage, Infernal Parade, Acrobatics, Brine, Assurance, SmellingSalt, Wake-Up Slap, Fickle Beam, and hits on a target using Fly, Dig or Dive are seen at their listed power |
| Reckless on the trainer's Pokemon | Its recoil moves hit a fifth harder than the AI planned |

Some moves are never estimated, so they never count as a knockout and never as the weaker move. The lookup marks them. They are Explosion, Self-Destruct, Misty Explosion, Focus Punch, Sucker Punch, Thunderclap, Superpower, Solar Beam, Solar Blade, Razor Wind, Dream Eater, Eruption, Water Spout, Dragon Energy, Eternabeam, Meteor Assault, Prismatic Laser and Spit Up, and the moves with no fixed power, such as Counter, Flail, Fling, Super Fang and the one-hit KO moves.

## Effectiveness

Rules that say "the move is 2x" or "4x" use the type chart with the real types of the player's Pokemon, Levitate, Air Balloon, Magnet Rise, Gravity, Scrappy, Mold Breaker and Wonder Guard. Status moves are read by their type too, so Thunder Wave is 4x into a Water and Flying type.

The same-type bonus is taken back out, but nothing else is, and that skews a few cases. An Expert Belt holder's super-effective moves match neither "2x" nor "4x". Into Filter or Solid Rock, 4x reads as 2x and 2x reads as neither. With Adaptability, a same-type 2x move reads as 4x.

Water Absorb, Flash Fire, Volt Absorb and the like are not part of this check. The rules ask about them separately, by the ability the AI knows or guesses.

## When it switches

All trainers share these rules, whatever their flags. The AI checks them in this order at the start of each turn, and the first that says yes decides. "For each move" means each such move on the trainer's bench gets its own roll, going through the party in order.

In this table, "a benched Pokemon" is always one on the trainer's bench. "The last hit" is the last attack the player's Pokemon, or in a double battle either of them, used on the trainer's Pokemon.

| # | Reason | Chance | Who comes in |
|---|---|---|---|
| 1 | Perish Song will take the trainer's Pokemon at the end of this turn | Certain | The best replacement, as after a knockout |
| 2 | The player's Pokemon has Wonder Guard, and the trainer's Pokemon has no super-effective move. Single battles only | 2 in 3 for each super-effective move on the bench | The benched Pokemon with that move |
| 3 | The trainer's Pokemon has two or more attacks, and the type chart makes the player's Pokemon immune to all of them | Single: 8 in 9 for each super-effective attack on the bench, then 3 in 4 for each neutral one. Double: 2 in 3, then 1 in 2, for each of the player's Pokemon the attack works on | The benched Pokemon with that attack |
| 4 | The last hit was a Fire, Water, Electric or Grass attack | 1 in 2 for each benched Pokemon whose ability absorbs it. If the trainer's Pokemon has a super-effective move on the player's Pokemon, the AI skips this rule 2 times in 3 | The benched Pokemon that absorbs it |
| 5 | The trainer's Pokemon is asleep with Natural Cure and has at least half its HP | See the next table | See the next table |
| stop | The trainer's Pokemon has a super-effective attack on the player's Pokemon | It stays, 9 times in 10 for each such attack | |
| stop | The raised stat stages of the trainer's Pokemon add up to 4 or more | It always stays | |
| 6 | A benched Pokemon is immune to the last hit and has a super-effective move on the player's Pokemon | 1 in 2 for each such move | That benched Pokemon |
| 7 | A benched Pokemon resists the last hit and has a super-effective move on the player's Pokemon | 1 in 3 for each such move | That benched Pokemon |

| Natural Cure: what last hit the trainer's Pokemon | Chance | Who comes in |
|---|---|---|
| Nothing since it last acted | 7 in 8 | The best replacement |
| A status move | 3 in 4 | The best replacement |
| An attack that a benched Pokemon is immune to or resists, if that benched Pokemon has a super-effective move on the player's Pokemon | Certain | That benched Pokemon |
| Any other attack | 1 in 2 | The best replacement |

The AI cannot switch while it believes the trainer's Pokemon is trapped: by a binding move, by Mean Look, by its own Ingrain, by Shadow Tag or Arena Trap on the player's Pokemon, or by Magnet Pull if it is a Steel type. The AI ignores the ways out, so a trainer's Pokemon with Shed Shell, a Flying type or Levitate still counts as trapped. A Ghost type is never trapped, except while Sky Drop holds it.

The AI has no switching rule for low HP, lowered stats, Toxic, Encore, a bad matchup, or a Choice item locked into a weak move.

## Baiting a switch

Rules 4, 6 and 7 are the ones a player can use, and all three turn on the last hit.

"The last hit" means an attack by the player's Pokemon that landed after the trainer's Pokemon last acted. So it comes from a player's Pokemon that moves second, or from an attack that meets the trainer's Pokemon as it switches in. When the player's Pokemon moves first, the trainer's Pokemon acts afterwards and the hit is forgotten, so a trainer's Pokemon that is slower than the player's almost never switches.

The attack does not have to do anything. One that the trainer's Pokemon is immune to still counts, and so does one that misses. A status move does not. Hidden Power and Judgment count for rule 4 as Normal, whatever their real type.

These are the odds that a benched Pokemon comes in under rules 6 and 7:

| Super-effective moves the benched Pokemon has on the player's Pokemon | It is immune to the last hit | It resists the last hit |
|---|---:|---:|
| 1 | 50% | 33% |
| 2 | 75% | 56% |
| 3 | 88% | 70% |

If the trainer's Pokemon on the field has a super-effective attack on the player's Pokemon, those odds fall to a tenth, and with two such attacks to a hundredth. So a player baits best with a Pokemon that the trainer's Pokemon on the field cannot hit super-effectively.

On the bench a status move counts as super-effective by its type. A benched Pokemon whose only answer is Will-O-Wisp into the player's Grass type can still be called in. The AI also misreads a few immune types as weak: Electric into Gligar and Gliscor, Ground into Skarmory, Corviknight, Celesteela and Aerodactyl, Ghost into Girafarig and Meloetta, and Poison into Mawile, Klefki and Magearna all count as super-effective.

## Who comes in after a knockout

The same choice follows a knockout, U-turn and its kin, and the "best replacement" rows above. In a double battle the AI first picks one of the player's two Pokemon on the field at random and compares against that one.

First the AI scores the types of each Pokemon on the trainer's bench against the types of the player's Pokemon. Each of its two types earns points, and a single type counts twice. Ties go to party order.

| Type of the benched Pokemon into the player's Pokemon | 4x | 2x | 1x | 1/2x | 1/4x | 0x |
|---|---:|---:|---:|---:|---:|---:|
| Points | 160 | 80 | 40 | 20 | 10 | 0 |

Going down from the best score, the first benched Pokemon with a super-effective move comes in. Status moves count here too. A benched Pokemon that would score 320 (4x on both types) wraps round to 64, so it ranks below a neutral one.

If no benched Pokemon has a super-effective move, the AI picks the one whose move does the most damage. This sum is faulty in two ways. It uses the stats, ability and item of the trainer's Pokemon that just fainted, so only the benched Pokemon's move list matters. And it counts to 255 and starts again at 0, so a hit of 260 ranks as 4.

The AI does not look at Speed, HP, or what the player's Pokemon would do to the newcomer.

## The flags

| Flag | What it does |
|---|---|
| Basic | Rules out moves that would fail or do nothing, by taking 8 to 12 points |
| Evaluate Attack | Adds 4 to a knockout (6 for the common priority moves), and takes 1 from any attack that is not its strongest |
| Expert | Has rules for most kinds of move: when to heal, set up, use status, use Protect, by HP, Speed and the last move of the player's Pokemon |
| Setup First Turn | Adds 2, 69 percent of the time, to setup, status and hazard moves on the battle's first turn |
| Risky | Adds 2, half the time, to gambles: Explosion, one-hit KO moves, high-critical moves, Destiny Bond |
| Prioritize Extremes | Adds 2, 61 percent of the time, to status moves and to moves it cannot estimate |
| Baton Pass | Boosts while healthy, then passes. It works without the move Baton Pass |
| Tag Strategy | In double battles, plays around the trainer's ally Pokemon, and is always on. In a single battle the ally's place is empty, so most of what is left is a preference for strong and super-effective attacks |
| Check HP | Takes 2, 80 percent of the time, from setup, healing or exploding at the wrong HP |
| Weather | Adds 5 to a weather move on the battle's first turn |
| Harassment | Adds 2, half the time, to status, stat drops, hazards, Encore and Knock Off |

## Looks like a bug, but is not

- **A trainer's Pokemon that is faster sits at low HP and never heals.** Expert wants to heal only when the trainer's Pokemon is slower than the player's.
- **The AI uses status moves on a Substitute.** It never checks for one.
- **The AI uses Earthquake into Levitate, then stops.** It guessed the other ability until Levitate showed.
- **The AI uses Thunder Wave on a Pokemon it could have knocked out.** Into a Water and Flying type that move can reach 105, one more than a knockout.
- **The AI sends in something odd after a knockout.** Its damage sum for the bench uses the stats of the trainer's Pokemon that fainted.
- **The trainer's Pokemon hits its own ally.** The ally's ability wanted the hit.
- **The AI chose a 70 percent move over a sure one.** It never weighs accuracy.

## Where Oxide differs from the pages written for Platinum

[pokemow's move page](https://pokemow.com/Gen4/TrainerAI/), its [switching page](https://pokemow.com/Gen4/TrainerAI/switching.html) and [lhearachel's flag list](https://gist.github.com/lhearachel/ff61af1f58c84c96592b0b8184dba096) describe vanilla Platinum. Each claim about switching and damage was read against Oxide's code. These are the ones that do not hold here:

| The pages say | In Oxide |
|---|---|
| Fire, Water and Electric hits call Flash Fire, Water Absorb and Volt Absorb | Also Dry Skin, Storm Drain, Motor Drive and Lightning Rod, and Sap Sipper for Grass |
| Rules 6 and 7 answer whichever Pokemon hit the trainer's Pokemon last | A hit from its own ally is ignored |
| A Pokemon can be trapped whatever its type | A Ghost type cannot |
| Weather Ball is judged as a 50-power Normal move | It is judged at its weather's type and power |
| A multi-hit move is judged on one hit | On all its expected hits |
| Head Smash is never estimated | It is, as an ordinary attack |

And these do not hold in vanilla either, from reading both versions of the code:

| The pages say | The code |
|---|---|
| The switch odds are for each Pokemon on the trainer's bench | They are for each super-effective move, so a benched Pokemon with two has two chances |
| Natural Cure with no hit switches half the time | 7 times in 8, because a second and third roll follow |
| A move that missed or failed does not count as the last hit | It counts. In the game, an attack that missed brought in the immune Pokemon from the bench in 5 of 13 fights, and one that did nothing in 4 of 8 |
| A Speed tie is a coin flip between faster and slower | "Faster" half the time and "tie" the other half. Rules that ask for "slower" never fire on a tie |

## Every change from vanilla

Three kinds. A **fix** repairs what vanilla plainly meant to do. **In step** teaches the AI a rule Oxide's engine changed or added. A **change** makes the AI play differently because Ian chose it.

| Date (2026) | Kind | What is different in play |
|---|---|---|
| 09-22 | Fix | The Weather flag raises only a weather move, where vanilla raised every move alike |
| 09-22 | Fix | 52 damaging moves go through the immunity checks: no more Water Spout into Water Absorb or Explosion into a Ghost |
| 09-22 | Fix | Weather Ball is read with its real type and power |
| 09-22 | Fix | Punishment gains at most 4, not up to 10 |
| 09-22 | Fix | It no longer uses Trick or Gastro Acid on its own ally without reason |
| 09-22 | Fix | Doubles: Earthquake and Surf see that the trainer's ally Pokemon is a Steel or Rock type weak to them, Mold Breaker is counted, and a lone Pokemon stops minding an ally that has fainted |
| 09-22 | Fix | Water into Dry Skin, Sunny Day with Leaf Guard, Foresight and Odor Sleuth, charge moves, Facade, Water Spout and Eruption, Thunder, and Discharge beside a Ground-type ally are scored as intended |
| 09-22 | In step | It remembers abilities added since Platinum as themselves |
| 09-22 | Change | Doubles: Explosion beside an ally loses 10 |
| 09-26 | In step | Computed powers (Electro Ball, Stored Power, Rage Fist and more), Neutralizing Gas, Sturdy, Magic Guard, Simple, Lightning Rod, Storm Drain, Sap Sipper, Bulletproof, Queenly Majesty, powder moves, Electric types immune to paralysis, Ghosts never trapped, and the new abilities that block status or stat drops |
| 09-27 | Fix | It switches to Motor Drive and Dry Skin as absorbers, sees when Rest would fail, and keeps Hyper Voice off Soundproof |
| 09-27 | Change | It switches to Lightning Rod, Storm Drain and Sap Sipper, and in doubles may feed those abilities on its ally |
| 09-27 | Change | It keeps single-target Electric and Water moves away from Lightning Rod or Storm Drain on the player's ally Pokemon, in doubles |
| 09-27 | Change | Moves newer than Platinum are scored like their nearest Platinum relative: Quiver Dance as Dragon Dance, Strength Sap as Recover, Bulldoze as Icy Wind, Volt Switch as U-turn |
| 09-27 | Change | Rapid Spin and Defog are valued for clearing its own side |
| 09-27 | Change | It keeps Taunt off Oblivious, and Prankster status moves off Dark types |
| 09-27 | In step | Every Protect move loses reliability in a row, and the AI knows it |
| 09-30 | In step | Infiltrator passes Safeguard, Magic Bounce turns moves back, Ability Shield holds against Mold Breaker, Damp stops Mind Blown, and a Pokemon held by Sky Drop cannot switch |
| 10-07 | Change | Hyper Beam, Outrage, Dig, Sky Attack and the other reworked moves are weighed as ordinary attacks, and two to five hit moves at their expected hits |
| 10-07 | Change | The other flags know the newer moves too |
| 10-21 | Change | Two-hit moves such as Double Kick count both hits, and more of the newer moves are scored like their nearest relative |
| 10-30 | In step | A Corrosion holder poisons Steel and Poison types |
| 10-30 | Change | Knock Off gains 1, two times in three, while the player's Pokemon holds an item |
| 11-02 | In step | It sees Safety Goggles against powder, and an Air Balloon against Ground moves |
| 12-24 | Fix | **Taunt** is never used on a Pokemon already taunted. Before, half of all trainers' Taunts were wasted |
| 12-24 | Fix | **Doubles:** it no longer pulls a Pokemon out because its own ally's move hit it |
| 12-24 | Change | **Venom Drench** is used only on a poisoned Pokemon, since it fails on any other |
| 12-25 | Fix | **Wish, Yawn, Teeter Dance and Imprison** are no longer repeated when they must fail: Wish while one is on its way, Yawn on a drowsy Pokemon, Teeter Dance on a confused one, Imprison when the player's Pokemon shares no move. Before, a third of these were wasted |
| 12-25 | Change | It does not repeat **Burn Up** or **Double Shock** once the type is spent |
| 12-25 | Change | A trainer's **Trick** and **Switcheroo** work, where they always failed before. The player's Pokemon gets its own item back after the battle |
| 12-25 | Change | Skull Bash hits in one turn now, so it is weighed as an ordinary attack |

Trainers also carry more flags than in vanilla, so more of them play with Evaluate Attack and Expert. And they no longer use bag items, which vanilla's gym leaders did.

## Where this comes from

`tools/oxide/ai_lookup.py` walks the AI's own script, `src/battle/trainer_ai/script.s`, for every move, flag and kind of target, and writes out what is left for the battle to decide. Its `check` command reads the written rules back and compares them with the script. The kit's `guide/lookup` check compares them with the scores the running game gives. Switching, the damage estimate and the send-in rules are read from `trainer_ai.c` and `battle_lib.c`, and [switching-and-items.md](switching-and-items.md) has them line by line.

To rebuild the page after any change to the AI: `python3 tools/oxide/ai_lookup.py page <folder>`, then publish the folder to the same address.
