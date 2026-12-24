# How Oxide's trainer AI plays

[Look up any move, or load a trainer's flags](https://claude.ai/artifact/KM2MR8rvD2U2soDNqU8JVn): the page writes out every rule the AI runs on a move, straight from the game's AI script. In the repo, `python3 tools/oxide/ai_lookup.py show "Will-O-Wisp"` prints the same. This file is the background to those rules: how a score is used, what the AI knows, exactly when it switches, and what Oxide changed. It describes the game as of 2026-12-24.

## How a turn is decided

The AI first asks whether to switch. Only if it stays does it score its moves.

Every move that can be used starts at 100. A move that cannot be used (no PP, Disabled, Taunted, locked by a Choice item) starts at 0. Each flag the trainer has then runs its own rules on each move and adds or takes points. The flags do not see each other's results, and "stop" ends only the flag it is written in. A score cannot fall below 0. The highest total is used, and a tie is broken at random. A lead of 1 decides it as surely as a lead of 10.

The AI never sees the move or switch you pick this turn. It never weighs accuracy.

In a double battle each AI Pokemon scores every move against each other living Pokemon on its own, its partner included. It takes the best move for each target, then the best target. It aims at its own partner only if that score is 100 or more. The two Pokemon choose alone, so both can aim at the same target. Tag Strategy is always on in a double battle, whatever flags the trainer carries.

## What it knows

| Thing | What it knows |
|---|---|
| Your HP, status, stat stages and types | Always, exactly |
| Who moves first | Always, from the real stats, items, stages, status, Tailwind and Trick Room. On a Speed tie, "faster" and "tie" each come up half the time, and "slower" never does. A Quick Claw makes it guess wrong 1 time in 5, whether or not the claw goes off |
| Your held item | Always |
| Your moves | Only the ones it has seen since you came in |
| Your ability | Once it has shown. Until then it picks one of the species' two normal abilities at random, again for each rule. A species with one ability is known. A hidden ability is never guessed. Shadow Tag, Arena Trap and Magnet Pull are known from the start |
| Its own side | Everything, its partner's moves and ability included |

A rule that says "certainly has" does not guess: the ability must have shown, or be the only one the species can have. When your Pokemon leaves the field, the AI forgets its moves and ability.

## The damage estimate

Rules that say "the AI's damage estimate" use the game's own damage formula at the top roll. Stats, stages, screens, weather, abilities, Choice items, type-boosting items, Expert Belt and Eviolite all count, and so does your real ability, even one it has not seen. Sturdy counts at full HP. A two to five hit move counts as 3.1 hits, or 5 with Skill Link. Two and three hit moves count every hit.

| Left out | What it means for you |
|---|---|
| Critical hits | A critical knockout was luck, never the plan |
| Focus Sash and resist Berries | It goes for the knockout anyway |
| Its own Life Orb and Metronome | It hits harder than it planned |
| Power that doubles in the right case | Facade with a status, Hex, Venoshock, Barb Barrage, Infernal Parade, Acrobatics, Brine, Assurance, SmellingSalt, Wake-Up Slap, Fickle Beam, and hits on a target using Fly, Dig or Dive are seen at their listed power |
| Reckless | Its recoil moves hit a fifth harder than it planned |

Some moves are never estimated, so they never count as a knockout and never as the weaker move. The lookup marks them. They are Explosion, Self-Destruct, Misty Explosion, Focus Punch, Sucker Punch, Thunderclap, Superpower, Solar Beam, Solar Blade, Skull Bash, Razor Wind, Dream Eater, Eruption, Water Spout, Dragon Energy, Eternabeam, Meteor Assault, Prismatic Laser and Spit Up, and the moves with no fixed power, such as Counter, Flail, Fling, Super Fang and the one-hit KO moves.

## Effectiveness

Rules that say "the move is 2x" or "4x" use the type chart with your real types, Levitate, Air Balloon, Magnet Rise, Gravity, Scrappy, Mold Breaker and Wonder Guard. Status moves are read by their type too, so Thunder Wave is 4x into a Water and Flying type.

The same-type bonus is taken back out, but nothing else is, and that skews a few cases. An Expert Belt holder's super-effective moves match neither "2x" nor "4x". Into Filter or Solid Rock, 4x reads as 2x and 2x reads as neither. With Adaptability, a same-type 2x move reads as 4x.

Water Absorb, Flash Fire, Volt Absorb and the like are not part of this check. The rules ask about them separately, by the ability it knows or guesses.

## When it switches

All trainers share these rules, whatever their flags. It checks them in this order at the start of each turn, and the first that says yes decides. "For each move" means each such move on the teammate gets its own roll, going through the party in order.

| # | Reason | Chance | Who comes in |
|---|---|---|---|
| 1 | Perish Song will take it at the end of this turn | Certain | The best replacement, as after a knockout |
| 2 | You have Wonder Guard and it has no super-effective move. Single battles only | 2 in 3 for each super-effective move | That teammate |
| 3 | It has two or more attacks, and the type chart makes you immune to all of them | Single: 8 in 9 for each super-effective attack, then 3 in 4 for each neutral one. Double: 2 in 3, then 1 in 2, for each foe the attack works on | That teammate |
| 4 | Your last hit was a Fire, Water, Electric or Grass attack | 1 in 2 for each teammate whose ability absorbs it. If it has a super-effective move on you, it skips this rule 2 times in 3 | That teammate |
| 5 | It is asleep with Natural Cure and has at least half its HP | See the next table | See the next table |
| stop | It has a super-effective attack on you | It stays, 9 times in 10 for each such attack | |
| stop | Its raised stat stages add up to 4 or more | It always stays | |
| 6 | A teammate is immune to your last hit and has a super-effective move on you | 1 in 2 for each such move | That teammate |
| 7 | A teammate resists your last hit and has a super-effective move on you | 1 in 3 for each such move | That teammate |

| Natural Cure: what last hit it | Chance | Who comes in |
|---|---|---|
| Nothing since it last acted | 7 in 8 | The best replacement |
| A status move | 3 in 4 | The best replacement |
| An attack that a teammate is immune to or resists, if that teammate has a super-effective move on you | Certain | That teammate |
| Any other attack | 1 in 2 | The best replacement |

It cannot switch while it believes it is trapped: by a binding move, Mean Look, its own Ingrain, your Shadow Tag or Arena Trap, or Magnet Pull on a Steel type. It ignores the ways out, so Shed Shell, Flying types and Levitate still count as trapped. A Ghost type is never trapped, except while Sky Drop holds it.

It has no rule for low HP, lowered stats, Toxic, Encore, a bad matchup, or a Choice item locked into a weak move.

## Baiting a switch

Rules 4, 6 and 7 are the ones you can use, and all three turn on your last hit.

"Last hit" means an attack of yours that landed after the AI's Pokemon last acted. So you get one from a Pokemon that moves after it, or by hitting it as it comes in. When your Pokemon moves first, the AI's Pokemon acts afterwards and the hit is forgotten, so a Pokemon slower than yours almost never switches.

The attack does not have to do anything. One the target is immune to still counts, and so does one that misses. A status move does not. Hidden Power and Judgment count for rule 4 as Normal, whatever their real type.

These are the odds that a teammate comes in under rules 6 and 7:

| Super-effective moves the teammate has on you | It is immune to your hit | It resists your hit |
|---|---:|---:|
| 1 | 50% | 33% |
| 2 | 75% | 56% |
| 3 | 88% | 70% |

A super-effective attack on the active Pokemon cuts those odds to a tenth, and two cut them to a hundredth. So bait from a Pokemon whose weakness the active Pokemon does not carry.

On the bench a status move counts as super-effective by its type. A teammate whose only answer is Will-O-Wisp into your Grass type can still be called in. It also misreads a few immune types as weak: Electric into Gligar and Gliscor, Ground into Skarmory, Corviknight, Celesteela and Aerodactyl, Ghost into Girafarig and Meloetta, and Poison into Mawile, Klefki and Magearna all count as super-effective.

## Who comes in after a knockout

The same choice follows a knockout, U-turn and its kin, and the "best replacement" rows above. In a double battle it first picks one of your Pokemon at random and compares against that one.

First it scores each teammate's own types against yours. Each of its two types earns points, and a single type counts twice. Ties go to party order.

| Its type into yours | 4x | 2x | 1x | 1/2x | 1/4x | 0x |
|---|---:|---:|---:|---:|---:|---:|
| Points | 160 | 80 | 40 | 20 | 10 | 0 |

Going down from the best score, the first teammate with a super-effective move comes in. Status moves count here too. A teammate that would score 320 (4x on both types) wraps round to 64, so it ranks below a neutral one.

If no teammate has a super-effective move, it picks the one whose move does the most damage. This sum is faulty in two ways. It uses the stats, ability and item of the Pokemon that just fainted, so only the teammate's move list matters. And it counts to 255 and starts again at 0, so a hit of 260 ranks as 4.

It does not look at Speed, HP, or what you would do to the newcomer.

## The flags

| Flag | What it does |
|---|---|
| Basic | Rules out moves that would fail or do nothing, by taking 8 to 12 points |
| Evaluate Attack | Adds 4 to a knockout (6 for the common priority moves), and takes 1 from any attack that is not its strongest |
| Expert | Has rules for most kinds of move: when to heal, set up, use status, use Protect, by HP, Speed and what you did last |
| Setup First Turn | Adds 2, 69 percent of the time, to setup, status and hazard moves on the battle's first turn |
| Risky | Adds 2, half the time, to gambles: Explosion, one-hit KO moves, high-critical moves, Destiny Bond |
| Prioritize Extremes | Adds 2, 61 percent of the time, to status moves and to moves it cannot estimate |
| Baton Pass | Boosts while healthy, then passes. It works without the move Baton Pass |
| Tag Strategy | Plays around a partner. Always on in double battles |
| Check HP | Takes 2, 80 percent of the time, from setup, healing or exploding at the wrong HP |
| Weather | Adds 5 to a weather move on the battle's first turn |
| Harassment | Adds 2, half the time, to status, stat drops, hazards, Encore and Knock Off |

## Looks like a bug, but is not

- **A faster Pokemon sits at low HP and never heals.** Expert wants to heal only when slower.
- **It uses status moves on a Substitute.** It never checks for one.
- **It uses Earthquake into Levitate, then stops.** It guessed the other ability until yours showed.
- **It uses Thunder Wave on a Pokemon it could have knocked out.** Into a Water and Flying type that move can reach 105, one more than a knockout.
- **It sends in something odd after a knockout.** Its damage sum for the bench uses the fainted Pokemon's stats.
- **It hits its own partner.** The partner's ability wanted the hit.
- **It chose a 70 percent move over a sure one.** It never weighs accuracy.

## Where Oxide differs from the pages written for Platinum

[pokemow's move page](https://pokemow.com/Gen4/TrainerAI/), its [switching page](https://pokemow.com/Gen4/TrainerAI/switching.html) and [lhearachel's flag list](https://gist.github.com/lhearachel/ff61af1f58c84c96592b0b8184dba096) describe vanilla Platinum. Each claim about switching and damage was read against Oxide's code. These are the ones that do not hold here:

| The pages say | In Oxide |
|---|---|
| Fire, Water and Electric hits call Flash Fire, Water Absorb and Volt Absorb | Also Dry Skin, Storm Drain, Motor Drive and Lightning Rod, and Sap Sipper for Grass |
| Rules 6 and 7 answer whoever hit it last | A hit from its own partner is ignored |
| A Pokemon can be trapped whatever its type | A Ghost type cannot |
| Weather Ball is judged as a 50-power Normal move | It is judged at its weather's type and power |
| A multi-hit move is judged on one hit | On all its expected hits |
| Head Smash is never estimated | It is, as an ordinary attack |

And these do not hold in vanilla either, from reading both versions of the code:

| The pages say | The code |
|---|---|
| The switch odds are for each teammate | They are for each super-effective move, so a teammate with two has two chances |
| Natural Cure with no hit switches half the time | 7 times in 8, because a second and third roll follow |
| A move that missed or failed does not count as the last hit | It counts. In the game, an attack that missed brought in the immune teammate in 5 of 13 fights, and one that did nothing in 4 of 8 |
| A Speed tie is a coin flip between faster and slower | "Faster" half the time and "tie" the other half. Rules that ask for "slower" never fire on a tie |

## Every change from vanilla

Three kinds. A **fix** repairs what vanilla plainly meant to do. **In step** teaches the AI a rule Oxide's engine changed or added. A **change** makes the AI play differently because Ian chose it.

| Date (2026) | Kind | What is different in play |
|---|---|---|
| 09-22 | Fix | The Weather flag raises only a weather move, where vanilla raised every move alike |
| 09-22 | Fix | 52 damaging moves go through the immunity checks: no more Water Spout into Water Absorb or Explosion into a Ghost |
| 09-22 | Fix | Weather Ball is read with its real type and power |
| 09-22 | Fix | Punishment gains at most 4, not up to 10 |
| 09-22 | Fix | It no longer uses Trick or Gastro Acid on its own partner without reason |
| 09-22 | Fix | Doubles: Earthquake and Surf see a partner's Steel or Rock weakness, Mold Breaker is counted, and a lone Pokemon stops minding a partner that has fainted |
| 09-22 | Fix | Water into Dry Skin, Sunny Day with Leaf Guard, Foresight and Odor Sleuth, charge moves, Facade, Water Spout and Eruption, Thunder, and Discharge beside a Ground partner are scored as intended |
| 09-22 | In step | It remembers abilities added since Platinum as themselves |
| 09-22 | Change | Explosion beside a partner loses 10 |
| 09-26 | In step | Computed powers (Electro Ball, Stored Power, Rage Fist and more), Neutralizing Gas, Sturdy, Magic Guard, Simple, Lightning Rod, Storm Drain, Sap Sipper, Bulletproof, Queenly Majesty, powder moves, Electric types immune to paralysis, Ghosts never trapped, and the new abilities that block status or stat drops |
| 09-27 | Fix | It switches to Motor Drive and Dry Skin as absorbers, sees when Rest would fail, and keeps Hyper Voice off Soundproof |
| 09-27 | Change | It switches to Lightning Rod, Storm Drain and Sap Sipper, and may feed those abilities on its partner |
| 09-27 | Change | It keeps single-target Electric and Water moves away from your partner's Lightning Rod or Storm Drain |
| 09-27 | Change | Moves newer than Platinum are scored like their nearest Platinum relative: Quiver Dance as Dragon Dance, Strength Sap as Recover, Bulldoze as Icy Wind, Volt Switch as U-turn |
| 09-27 | Change | Rapid Spin and Defog are valued for clearing its own side |
| 09-27 | Change | It keeps Taunt off Oblivious, and Prankster status moves off Dark types |
| 09-27 | In step | Every Protect move loses reliability in a row, and the AI knows it |
| 09-30 | In step | Infiltrator passes Safeguard, Magic Bounce turns moves back, Ability Shield holds against Mold Breaker, Damp stops Mind Blown, and a Pokemon held by Sky Drop cannot switch |
| 10-07 | Change | Hyper Beam, Outrage, Dig, Sky Attack and the other reworked moves are weighed as ordinary attacks, and two to five hit moves at their expected hits |
| 10-07 | Change | The other flags know the newer moves too |
| 10-21 | Change | Two-hit moves such as Double Kick count both hits, and more of the newer moves are scored like their nearest relative |
| 10-30 | In step | A Corrosion holder poisons Steel and Poison types |
| 10-30 | Change | Knock Off gains 1, two times in three, while you hold an item |
| 11-02 | In step | It sees Safety Goggles against powder, and an Air Balloon against Ground moves |
| 12-24 | Fix | **Taunt** is never used on a Pokemon already taunted. Before, half of all trainers' Taunts were wasted |
| 12-24 | Fix | **Doubles:** it no longer pulls a Pokemon out because its own partner's move hit it |

Trainers also carry more flags than in vanilla, so more of them play with Evaluate Attack and Expert. And they no longer use bag items, which vanilla's gym leaders did.

## Where this comes from

`tools/oxide/ai_lookup.py` walks the AI's own script, `src/battle/trainer_ai/script.s`, for every move, flag and kind of target, and writes out what is left for the battle to decide. Its `check` command reads the written rules back and compares them with the script. The kit's `guide/lookup` check compares them with the scores the running game gives. Switching, the damage estimate and the send-in rules are read from `trainer_ai.c` and `battle_lib.c`, and [switching-and-items.md](switching-and-items.md) has them line by line.

To rebuild the page after any change to the AI: `python3 tools/oxide/ai_lookup.py page <folder>`, then publish the folder to the same address.
