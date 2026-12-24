# How Oxide's trainer AI plays

This is the player's guide to the trainer AI in Platinum Oxide: what it does, with its odds, what it knows about you, and every way it differs from vanilla Platinum. It describes the game as of 2026-12-24. If a trainer does something this page says it cannot do, that is a bug: report it.

The technical write-up behind it is the rest of `docs/oxide/battle-ai/`. A change to the AI changes this page in the same commit, and the self-playing kit's `guide` checks play its main claims in the real game.

## The rules to plan around

1. **It never sees the move you pick this turn.** It chooses from what is on the field and what you have already shown.
2. **If it can knock you out, assume it will.** A trainer with the Evaluate Attack flag takes a knockout it can see 99 percent of the time.
3. **It judges a knockout at the top damage roll, without a critical hit.** It clicks a move that only sometimes knocks you out as if it always did.
4. **It ignores accuracy.** Hydro Pump is simply a stronger Surf to it.
5. **It attacks the Pokemon in front of it now.** It never predicts a switch.
6. **It never switches because of low HP or a bad matchup.** It switches for the short list of reasons below, and most need your last hit to be one a teammate shrugs off.
7. **A slower Pokemon heals, a faster one does not.** Below 70 percent HP a slower user heals about 19 times in 20.
8. **It forgets.** When your Pokemon leaves the field, the AI loses the moves, item and ability it had seen on it.
9. **It guesses abilities.** Until yours has shown, it picks one of the species' two normal abilities at random, again at each check. A species with only one is known from the start.
10. **Trainers never use items from a bag.** Healing in battle comes from moves, abilities and held items.

## How it picks a move

Each turn the AI decides whether to switch, and only if it stays does it pick a move. Every usable move starts at 100 points. Each AI flag the trainer carries adds or takes points, the highest total is used, and ties are broken at random. There is no floor: if all four moves are bad, it uses the least bad one.

A one-point lead decides it as surely as a ten-point lead. So "+2, half the time" below means the move wins about half the time against moves that gained nothing.

The usual trainer carries three flags: Basic, Evaluate Attack and Expert. They are 441 of the 927 trainer files, rematches and unused files included. Another 280 carry Basic alone, mostly ordinary trainers, and those pick at random among the moves that would work.

| Flag | Trainer files | What it does |
|---|---:|---|
| Basic | 927 | Rules out moves that would fail |
| Expert | 632 | Knows when each kind of move is worth using, by HP, Speed and what you did last |
| Evaluate Attack | 594 | Takes knockouts and prefers the strongest attack |
| Prioritize Extremes | 77 | +2, 61 percent of the time, to status moves and moves whose damage it cannot estimate |
| Check HP | 47 | Holds back setup, healing and exploding at the wrong HP |
| Setup First Turn | 43 | +2, 69 percent of the time, to setup, status and hazard moves on the battle's first turn |
| Harassment | 36 | +2, half the time, to status, stat drops, hazards, Encore and Knock Off |
| Tag Strategy | 23 | Plays around a partner. Every double battle turns it on by itself |
| Risky | 21 | +2, half the time, to gambles: Explosion, one-hit KO moves, high-critical moves, Destiny Bond |
| Weather | 10 | +5 to a weather move on the battle's first turn |
| Baton Pass | 4 | Boosts while healthy, then passes |

[What each mix does in practice](https://claude.ai/artifact/XDfj9KDTvCcJvWdnrew5w1) was measured in the real game, and [flags-guide.md](flags-guide.md) covers four of the flags in depth.

### Knockouts and damage (Evaluate Attack)

A move that knocks you out at its top roll gains 4. The common +1 priority attacks gain 6 for a knockout: Quick Attack, Extreme Speed, Mach Punch, Bullet Punch, Ice Shard, Aqua Jet, Jet Punch, Shadow Sneak, Vacuum Wave and Accelerock. If several moves knock you out and none has priority, it picks among them at random, so it can choose the weaker or less accurate one.

With no knockout in sight, the strongest attack keeps its 100 and every weaker one loses 1. That single point is why it repeats its best attack. A move that hits you for four times damage gains 2, 69 percent of the time.

A few things beat a knockout: Trick with a Choice item (+5), a weather move under the Weather flag (+5), and now and then two bonuses landing together on one status move, such as Thunder Wave from a slower Pokemon into a Water and Flying type.

The estimate is the real damage formula with stats, stages, weather, screens, abilities, Choice items, type-boosting items, Expert Belt, Eviolite and Assault Vest. It counts Sturdy at full HP. A two to five hit move counts as 3.1 hits, or 5 with Skill Link. It leaves out these:

| Not in the estimate | What that means for you |
|---|---|
| Critical hits | A critical knockout was luck, never the plan |
| Focus Sash and resist Berries | It goes for the knockout anyway, so both work on it |
| Its own Life Orb | It hits 30 percent harder than it planned, so it can knock you out with a move it did not expect to |
| Moves it never estimates | They never count as a knockout, and never lose the point for being weaker |

The moves it never estimates are Explosion, Self-Destruct, Misty Explosion, Focus Punch, Sucker Punch, Thunderclap, Superpower, Solar Beam, Solar Blade, Skull Bash, Razor Wind, Dream Eater, Eruption, Water Spout, Dragon Energy, Eternabeam, Meteor Assault, Prismatic Laser, Spit Up, and the moves with no fixed power such as Counter, Mirror Coat, Metal Burst, Flail, Reversal, Endeavor, Super Fang, Fling and the one-hit KO moves. Future Sight takes its knockout bonus only one time in three.

### Moves it refuses (Basic)

Basic takes 8 to 12 points from a move that would do nothing, which rules it out unless every other move is as bad:

- an attack or Thunder Wave into a type that is immune, or into an ability it knows or guesses would absorb it, Lightning Rod, Storm Drain and Sap Sipper included
- sound moves into Soundproof, ball and bomb moves into Bulletproof, powder into a Grass type, Overcoat or Safety Goggles, a Prankster status move into a Dark type, a reflectable move into Magic Bounce
- a status on a Pokemon that has one or cannot get it, or behind Safeguard (Infiltrator passes it)
- Taunt on a Pokemon already taunted, or with Oblivious
- a stat already at its limit, a screen or weather already up, hazards already at their maximum or against your last Pokemon
- healing at full HP, a second Substitute, or one at a quarter HP or less
- Fake Out and First Impression after the first turn out
- Knock Off, Trick and Poltergeist into a Pokemon with no item (it reads your real item here)
- Speed boosts and Tailwind under Trick Room, and Trick Room when it is already the faster side
- Upper Hand until you have shown a priority move

One exception catches people out: **it does not check for your Substitute.** It keeps throwing Thunder Wave and Toxic at one.

## What it does with each kind of move (Expert)

The number is the chance the move is picked over the trainer's best attack, for the usual three flags, in a single battle, when no knockout is in sight and nothing hits for four times damage. "Slower" and "faster" compare the AI's Pokemon with yours now, Trick Room counted. A Speed tie counts as not slower.

| Move | When | Chance |
|---|---|---:|
| Recover, Roost, Soft-Boiled, Slack Off, Strength Sap, Life Dew | slower, below 70% HP | 96% |
| | slower, 70 to 99% | 11% |
| | not slower, or at full HP | 0% |
| Rest | slower and below 60%, or not slower and below 40% | 98% |
| | not slower, 41 to 50% | 27% |
| | not slower and above 50%, or slower and above 70% | 0% |
| Swords Dance, Howl | full HP | 75% |
| | 71 to 99% | 50% |
| | 40 to 70% | 8% |
| | below 40% | 0% |
| Nasty Plot | as Swords Dance, but 40 to 70% | 14% |
| Dragon Dance, Quiver Dance, Shell Smash, Shift Gear | slower | 75% |
| | not slower, above 50% | 50% |
| | not slower, 50% or below | 14% |
| Agility, Rock Polish, Autotomize | slower | 86% |
| | not slower | 0% |
| Thunder Wave, Stun Spore, Glare | slower | 96% |
| | not slower, above 70% HP | 50% |
| | not slower, 70% or below | 0% |
| Toxic, Leech Seed | both Pokemon above 50% HP | 50% |
| | the same, and it also knows Protect | 88% |
| | either at 50% or below | 10% or less |
| Will-O-Wisp, Yawn, Taunt, Torment, sleep moves | any time they would work | 50% |
| Confuse Ray | you above 70% | 50% |
| | you at 50% or below | 0% |
| Stealth Rock, Spikes, Toxic Spikes, Sticky Web | while a layer can still go down | 75% |
| Reflect, Light Screen | 90% HP or more, your last move of the class it halves | 94% |
| | 90% or more otherwise | 75% |
| | below 50% | 0% |
| Substitute | above 90% HP | 50% |
| | 71 to 90% | 20% |
| | 70% or below | 8% or less |
| Protect, first use | nothing special | 50% |
| | you are badly poisoned, seeded, cursed or drowsy from Yawn | 100% |
| | it is badly poisoned, seeded, cursed or drowsy itself | 0% |
| Protect again, straight after one that worked | nothing special | 17%, then 0% a third time |
| Encore | faster, and your last move was a status move it lists | 94% |
| | slower, or your last move was an attack | 0% |
| Roar, Whirlwind | you have been in more than 3 turns | 94% |
| | hazards lie on your side, or you are at +3 in a stat other than Speed | 75% |
| | otherwise | 0% |
| Trick Room | slower | 88% |
| | not slower | 0% |
| Trick, Switcheroo | it holds a Choice item, Toxic Orb or the like, and you do not | 100% |
| Destiny Bond | not slower, 30% HP or below | 80% |
| | not slower, 31 to 50% | 50% |
| | slower, or above 70% | 0% |
| Explosion | above 50% HP | 2% |
| | 31 to 50% | 15% |
| | 30% or below | 35% |

Attacks move by a point or two, enough to change which attack it picks:

| Attack | What changes |
|---|---|
| Icy Wind, Rock Tomb, Mud Shot, Bulldoze, Low Sweep, Electroweb, Pounce, Drum Beating | Slower: +2, 73 percent of the time, so it often opens with these. Already faster: -3 |
| Fake Out, First Impression | +2 on the first turn out, so nearly certain unless another move knocks you out |
| Sucker Punch | +1 three times in four, but Evaluate Attack takes 2 four times in five |
| U-turn, Volt Switch, Flip Turn, Parting Shot | +1 to +3 when a teammate would hit you harder. -2 three times in four when no teammate would, and again when it already has a super-effective move. Resisted attacks -1 |
| Close Combat, Overheat, Draco Meteor, Leaf Storm and kin | -1 when resisted, when slower at 80% HP or below, or when faster at 60% or below |
| Giga Drain and kin, Thunder, Hurricane, Blizzard | -3 four times in five when resisted. Thunder and Hurricane +1 in rain and the same -3 in sun, Blizzard +1 in hail |
| Moves with a high critical rate | +1 half the time when super-effective, a quarter of the time when neutral |
| Hex, Venoshock, Acrobatics, Bolt Beak and kin | +1 when their power doubles, -1 when resisted |
| Knock Off | +1 two times in three while you hold an item and have 30% HP or more |
| Rapid Spin | +2 when it is seeded, bound, or its side has hazards and a teammate is left |
| Salt Cure | +2, 73 percent of the time, while both Pokemon are above half HP |
| Counter, Mirror Coat | Knowing both: +4, 61 percent of the time. Knowing one: -1 unless your last move was the class it returns |

## What it knows about you

| It always knows | It learns by seeing, and forgets when you switch | It never knows |
|---|---|---|
| Your exact HP, status and stat stages | Your moves, once used | The move or switch you are choosing |
| Who moves first, by the real stats | Your ability, once shown. Before that it guesses | Your other Pokemon |
| Your typing | Your last move, and its class | Your hidden ability, until it shows |
| Your real item, where a move or its damage depends on it | | Your Substitute |

Shadow Tag, Arena Trap and Magnet Pull are known from the start. The guess is between the species' two normal ability slots, made fresh at each check, so it can use Earthquake into Levitate one turn and avoid it the next. The damage estimate and Sturdy use your real ability, so a guess never changes how hard it thinks it hits.

## When it switches

The AI switches only for one of these reasons, checked in this order each turn. The chances are for single battles; the third row is 2 in 3, then 1 in 2, in doubles. It cannot switch while it believes it is trapped. Ghost types are never trapped.

| Reason | Who comes in | Chance |
|---|---|---|
| Perish Song is about to take it | The best replacement (next section) | Certain |
| You have Wonder Guard and nothing it has gets through | A teammate with a super-effective move | 2 in 3 for each such move |
| It has two or more attacks and you are immune to all of them | A teammate with a super-effective move, then one with a neutral move | 8 in 9, then 3 in 4, for each such move |
| Your last hit was Fire, Water, Electric or Grass | A teammate whose ability absorbs it | 1 in 2 for each. If it has a super-effective move on you, it skips this 2 times in 3 |
| It is asleep with Natural Cure, at half HP or more | The best replacement | At least 1 in 2 |
| Your last hit does nothing to a teammate, and that teammate has a super-effective move on you | That teammate | 1 in 2 for each such move |
| Your last hit is resisted by a teammate, and that teammate has a super-effective move on you | That teammate | 1 in 3 for each such move |

Two things stop the last two reasons. A super-effective move on you keeps it in, 9 times in 10 for each. Four or more stat boosts in total keep it in always.

"Your last hit" counts only if it landed after the AI's Pokemon last acted. So these switches come from a Pokemon that moved before you, or one you hit as it came in. **A Pokemon that always moves after you almost never switches.**

It does not switch because of low HP, lowered stats, Toxic, Encore, or a Choice item locked into a bad move, unless one of the reasons above also holds. You can use that: a resisted or absorbed hit is what invites a switch, so hit with a type its bench does not want.

## Who comes in after a knockout

It looks first for a teammate that has a super-effective move on you, and among those takes the one whose own types match up best against yours. If no teammate has one, it takes the one it thinks hits hardest. Party order breaks a tie.

It does not look at Speed, HP, or what you would do to the newcomer, so it will send a frail Pokemon into a boosted sweeper. The same choice follows U-turn and its kin.

## Double battles

Each AI Pokemon scores every move against every other Pokemon on the field, its own partner included, and uses the best score it finds. The two choose alone, so both may aim at the same Pokemon, or both may use Taunt.

It prefers the move that hits hardest, counting its partner's moves too, and a super-effective one. Protect gains 2 on its first use, so a Pokemon that has it protects often.

| Move | Beside its partner |
|---|---|
| Earthquake, Magnitude, Bulldoze | +2 if the partner is immune, -10 if it is weak, -3 otherwise |
| Discharge, Parabolic Charge, Surf, Lava Plume and kin | +2 or +3 beside a partner that takes no damage, -10 beside a weak one, -3 otherwise |
| Explosion, Self-Destruct | -10, but -3 beside a Rock or Steel type and nothing beside a Ghost |
| A single-target Electric or Water move | -10 while your other Pokemon is known or guessed to have Lightning Rod or Storm Drain |
| Trick Room | +5 three times in four when its side is the slow one, ruled out otherwise |

It will also attack its own partner on purpose, when the partner's ability turns the hit into healing or a boost: Volt Absorb and Water Absorb when hurt, Motor Drive, Lightning Rod, Storm Drain and Sap Sipper.

## Looks like a bug, but is not

Each of these is the AI working as written, and nearly all of it is vanilla's.

- **A faster Pokemon sits at low HP and never heals.** Expert wants to heal only when slower.
- **It uses status moves on a Substitute.** It never checks for one.
- **It uses Earthquake into Levitate, then stops.** It guessed the other ability until yours showed.
- **It uses Thunder Wave on a Pokemon it could have knocked out.** Into a Gyarados or Pelipper, Thunder Wave can gain 3 for its user being slower and 2 for a type weak four times over, one more than a knockout.
- **It swaps in a Pokemon whose only answer is Will-O-Wisp or Thunder Wave.** On the bench, status moves count as super-effective by type.
- **It swaps in an Electric type against Gligar.** On the bench, an immunity followed by a weakness reads as a weakness: Electric into Ground and Flying, Ground into Steel and Flying, Poison into Steel and Fairy.
- **It sends in something odd after a knockout.** Its damage guess for the bench uses the fainted Pokemon's stats.
- **It hits its own partner.** The partner's ability wanted the hit.
- **It chose a 70 percent move over a sure one.** It never weighs accuracy.
- **It stayed in on a hopeless matchup.** It has no rule for leaving one.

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

## Where the numbers come from

The odds are worked out from the AI's own script, `src/battle/trainer_ai/script.s`, and the switching rules from `trainer_ai.c`, as they stood on 2026-12-24. The kit's `guide`, `taunt` and `ownhit` checks play these in the real game: knockout scores, accuracy, Focus Sash and Sturdy, Substitute, healing by Speed, staying in at low HP, the immune switch, the replacement after a knockout, the ability guess, Thunder Wave over a knockout, and both fixes of that day.

[basic.md](basic.md), [expert-1.md](expert-1.md), [expert-2.md](expert-2.md), [other-flags.md](other-flags.md) and [switching-and-items.md](switching-and-items.md) have every rule in full.
