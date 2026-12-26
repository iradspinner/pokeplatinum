# Charon's build: a team behind a six-digit code

Charon closes the Battle Zone. The player fights him in Stark Mountain's last room, after Mars and Jupiter, where he used to be arrested without a battle. Each of his six places holds one of two Pokemon, so a save file meets one team out of 64. Six optional fights of the zone, five Ace Trainers and a pair, each hand over one digit of his code, and the digit is a number found in the Pokemon that waits in that place. The idea is Ian's, and so is the final pick of the twelve (both 2026-12-24). Nobody has fought him in a real run yet.

A save's team is fixed when the save is started. A reset, or a lost battle, meets the same team again.

## The twelve

His class is Scientist, whose sprite he borrows, and his AI flags are Basic, Evaluate Attack and Expert.

| Place | Digit | Pokemon | Level | Ability | Item | Nature | Moves |
|---:|---:|---|---:|---|---|---|---|
| 1 | 0 | Nihilego (its name is "nothing") | 61 | Beast Boost | Focus Sash | Timid | Power Gem, Sludge Bomb, Thunderbolt, Stealth Rock |
| 1 | 3 | Ferrothorn (hangs from three thorned feelers) | 61 | Iron Barbs | Rocky Helmet | Relaxed | Stealth Rock, Gyro Ball, Seed Bomb, Thunder Wave |
| 2 | 1 | Galarian Articuno (Artic-uno) | 61 | Competitive | Sitrus Berry | Bold | Freezing Glare, Air Slash, Calm Mind, Recover |
| 2 | 2 | Porygon2 (the 2 in its name) | 61 | Analytic | Eviolite | Sassy | Tri Attack, Ice Beam, Thunder Wave, Recover |
| 3 | 5 | Starmie (five arms on each star) | 61 | Magic Guard | Expert Belt | Hasty | Surf, Psychic, Ice Beam, Thunderbolt |
| 3 | 9 | Ninetales (nine tails) | 61 | Magic Guard | Life Orb | Rash | Fire Blast, Dazzling Gleam, Energy Ball, Nasty Plot |
| 4 | 4 | Machamp (four arms) | 62 | No Guard | Muscle Band | Naughty | Dynamic Punch, Stone Edge, Throat Chop, Bulk Up |
| 4 | 8 | Grapploct (eight arms) | 62 | Limber | Black Belt | Brave | Close Combat, Ice Punch, Sucker Punch, Liquidation |
| 5 | 6 | Volcarona (six wings) | 62 | Flame Body | Charti Berry | Modest | Quiver Dance, Fiery Dance, Bug Buzz, Giga Drain |
| 5 | 7 | Regirock (seven dots on its face) | 62 | Solid Rock | Leftovers | Impish | Curse, Stone Edge, Earthquake, Body Press |
| 6 | 4 | Metagross (four brains and four legs) | 63 | Clear Body | Occa Berry | Adamant | Meteor Mash, Zen Headbutt, Earthquake, Bullet Punch |
| 6 | 3 | Galarian Moltres (Mol-tres) | 63 | Berserk | BlackGlasses | Mild | Nasty Plot, Fiery Wrath, Air Slash, Heat Wave |

No team repeats an item or a nature. Four of the 64 teams hold four legendaries or Ultra Beasts (Nihilego, Galarian Articuno, Regirock and Galarian Moltres together); the other 60 hold three at most.

Tried and left out: Dugtrio, Dodrio and Octillery, which Ian replaced as too weak this late or less interesting; Dusknoir, who leads Cyrus 3; Galarian Weezing, who is on Jupiter's team in the same cave; Electrode and Jirachi, which made their places easier.

## Who gives the digits

| Digit | Trainer | Route |
|---:|---|---|
| 1 | Nima and Blaise, who took Deanna's place on 2026-12-25 and leave once Cyrus is beaten in the Distortion World ([expiring-fights.md](expiring-fights.md)) | 225 |
| 2 | Quinn | 225 |
| 3 | Saul | 227 |
| 4 | Mikayla | 227 |
| 5 | Jose | 228 |
| 6 | Sandra | 229 |

Each hands over a slip after losing, reading for example "My code, number 3 of 6: 5. It opens place 3 in my team." Talking to the trainer again reads it out again. All six are optional, so a player may arrive knowing none, some or all of the code.

## How hard it is

Two simple simulated players fought all 64 teams, 168 fights a team, on boxes 1 and 2 at level 65. They play much worse than a person, so the figures only compare rows. In an earlier round the same players won 78 percent against Mars 3, 68 against Jupiter 2 and 12 against Cyrus 3's Blades. The scorer has not read this fight.

| Teams | Won by the simple players |
|---|---:|
| All 64, average | 40% |
| The hardest | 12% |
| The easiest | 68% |

| Place | With the first Pokemon | With the second |
|---:|---:|---:|
| 1 | 41% | 39% |
| 2 | 40% | 41% |
| 3 | 47% | 33% |
| 4 | 45% | 36% |
| 5 | 44% | 36% |
| 6 | 45% | 36% |

Softening dials, untested: Ninetales' Life Orb, then Galarian Moltres' Nasty Plot.

## How it works

- Two trainer slots hold the twelve: `TRAINER_SCIENTIST_CHARON_STARK_MOUNTAIN` and `..._SECOND`, vanilla's unused slots 815 and 816. The script only ever starts the first. `TrainerData_BuildParty` then swaps in the second's Pokemon place by place.
- The picks are bits 1 to 6 of the half of the player's ID that the game never shows. Bit 0 is Cyrus 3's. The save layout is unchanged, and saves already in progress work.
- The digits themselves are `sCharonDigits` in `src/trainer_data.c`. A change to a Pokemon there needs its digit changed with it.
- The script command `GetCharonDigit` gives the digit of a place. `Battles_CharonsCode` in `scripts_battles.s` calls it for the five Ace Trainers, after the win and whenever they are talked to, and Route 225's own script for Nima and Blaise.
- Losing to Charon puts him back in his room, by the Magma Stone, for the next try.
- `fights.json` keeps both halves under `charon` with `mixed` set. The OxiDex and its Live page show all twelve, and never say which half a save has.

## Moves off their lists

By the egg-list rule (Ian, 2026-10-29) these went on the first stage's egg list and into `learnrewrite.IAN_EGG_MOVES`; the player never reaches an egg list.

| Line | Move added |
|---|---|
| Vulpix | Dazzling Gleam |
| Clobbopus | Liquidation |
| Larvesta | Fiery Dance (Volcarona learns it at 63, one level above Charon's) |
| Regirock | Body Press |
| Galarian Moltres | Heat Wave |

## Checks

| Check | Result |
|---|---|
| Made saves, `Charon with the code ...` | five codes, 015464, 329873, 025863, 319474 and 025473: the right six come out and none of the other six, he is beaten, and his arrest plays on |
| Made saves, `... gives a digit of Charon's code` | all six Ace Trainers name the right place and digit |
| Self-playing test kit, `charon/second` and `charon/drawn` | both halves bring their own Pokemon and never both of a place; the AI used every setup and status move at least once in ten fights |
| Self-playing test kit, `charon/recover` | Porygon2 and Galarian Articuno heal once hurt. The AI heals only while it is the slower one, so Porygon2 stops healing against a target its Thunder Wave has paralysed |
| test_companion, test_alpha, test_trainers | 61 of 61, 29 of 29, 46 of 46 |
| test_rulings, test_level_caps | 16 of 16, 27 of 27 |
| The gate, `integrate.sh --verify-only`, with `oxide` at b433ea721d merged in | 44 passed, none failed |
| test_b1, test_plfixes, the base-ROM checks | need the PC's reference files; they run at the landing |
