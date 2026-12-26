# The Seven Stars Restaurant

Built 2026-12-22 on `claude/project-thread-np29nh`, approved by Ian the same day, and not yet seen in game. The simulator's simple player beats each meal in about half its fights and the chef's special in about a quarter.

## What Ian decided

All on 2026-12-22.

- The restaurant, whose door is on Valor Lakefront, stays closed until the Galactic story is over. It then offers a one-time meal fight for a Mint, and a chef's special: a very hard double at about level 66 to 67, hard even right before the Elite Four. His later word that day set it at 68 to 69, with no honour cap.
- One meal for the whole run. There are five dishes, one a flavor, each with its own team. The Mint is random within its flavor: the player knows which stat goes up, not which goes down.
- The chef's special is "Slow food", and its prize is the Leftovers. The ball that held them in Victory Road is gone.
- Mints and Bottle Caps come from optional bosses only: one random Mint from Dahlia, one from the meal, and three Bottle Caps from Argenta (and since 2026-12-25 one that raises Speed from Marley). Every other one left the game, because they make every run's Pokemon the same.

## How it works

Since 2026-12-25 the five meals end when Volkner is beaten, and the chef's special stays (`expiring-fights.md`).

It opens when Rowan hears the report after the Distortion World (`FLAG_HIDE_VALOR_LAKEFRONT_COLLECTOR`), the moment the road to Sunyshore opens, and keeps no hours. Before that the waiter turns the player out. The waiter takes the order for the meal, says which stat the dish raises and how high its team's levels go, and asks before the fight. Once one dish is won the other four are gone. The diners at each table hint at how their dish fights. Basil, at the corner table, offers the special. A full Bag costs nothing: the prize waits.

Both Mints are drawn once, when the save starts (`VAR_UNUSED_0x40AF`, 1 to 80), so a reset does not change them. Dahlia takes one of all twenty, the restaurant one of its flavor's four. The spare flags are `FLAG_UNUSED_0x03CF` (Dahlia's Mint), `0x03D4` (a meal won), `0x03D5` (its Mint given) and `0x03D6` (the Leftovers given). The chef and his waitress are in free trainer slots 363 and 364. The scripts are `scripts_restaurant.s` and `scripts_game_corner.s`.

## The chef's special: Slow food

Slowking sets Trick Room while Hariyama flinches one Pokemon with Fake Out. Clefable holds an Iron Ball, draws attacks with Follow Me and sets the room again when it runs out. Snorlax can use Belly Drum behind it.

| Trainer | Pokemon | Lv. | Item | Ability | Nature | Moves |
|---|---|---|---|---|---|---|
| Basil | Slowking | 68 | Macho Brace | Regenerator | Quiet | Trick Room, Psychic, Scald, Fire Blast |
| Basil | Dhelmise | 68 | Miracle Seed | Steelworker | Relaxed | Power Whip, Poltergeist, Heavy Slam, Shadow Sneak |
| Basil | Snorlax | 69 | Sitrus Berry | Thick Fat | Brave | Belly Drum, Double-Edge, High Horsepower, Crunch |
| Rosemary | Hariyama | 68 | Flame Orb | Guts | Brave | Fake Out, Close Combat, Facade, Knock Off |
| Rosemary | Clefable | 68 | Iron Ball | Magic Guard | Quiet | Follow Me, Moonblast, Trick Room, Fire Blast |
| Rosemary | Garganacl | 68 | Leftovers | Purifying Salt | Relaxed | Salt Cure, Rock Slide, High Horsepower, Recover |

The team was pitched with Crawdaunt and Arboliva. The checks found it far too easy that way (70 percent won), so Dhelmise and Hariyama took their seats.

## The five meals

**Spicy** (Attack): Cherrim sets the sun, then helps its partner hit harder.

| Trainer | Pokemon | Lv. | Item | Ability | Nature | Moves |
|---|---|---|---|---|---|---|
| Emanuel | Infernape | 64 | Charcoal | Iron Fist | Naive | Fake Out, Mach Punch, Flamethrower, U-turn |
| Emanuel | Arcanine | 65 | Rocky Helmet | Intimidate | Impish | Flare Blitz, Extreme Speed, Will-O-Wisp, Close Combat |
| Emanuel | Machamp | 66 | Muscle Band | No Guard | Adamant | Close Combat, Knock Off, Bulk Up, Ice Punch |
| Blythe | Cherrim | 64 | Heat Rock | Flower Gift | Bold | Sunny Day, Helping Hand, Energy Ball, Dazzling Gleam |
| Blythe | Victreebel | 65 | Miracle Seed | Chlorophyll | Lonely | Sleep Powder, Power Whip, Poison Jab, Sucker Punch |
| Blythe | Torkoal | 65 | Leftovers | Drought | Relaxed | Fire Blast, Body Press, Yawn, Solar Beam |

**Dry** (Sp. Atk): Sinistcha draws the attacks while a partner sets up.

| Trainer | Pokemon | Lv. | Item | Ability | Nature | Moves |
|---|---|---|---|---|---|---|
| Leonardo | Polteageist | 66 | White Herb | Cursed Body | Modest | Shell Smash, Shadow Ball, Stored Power, Giga Drain |
| Leonardo | Houndoom | 65 | Charcoal | Flash Fire | Timid | Nasty Plot, Heat Wave, Dark Pulse, Sludge Bomb |
| Leonardo | Porygon-Z | 65 | Silk Scarf | Download | Mild | Tri Attack, Ice Beam, Thunderbolt, Nasty Plot |
| Rebecca | Sinistcha | 64 | Big Root | Hospitality | Bold | Rage Powder, Matcha Gotcha, Shadow Ball, Strength Sap |
| Rebecca | Milotic | 65 | Leftovers | Marvel Scale | Calm | Scald, Ice Beam, Recover, Hypnosis |
| Rebecca | Gardevoir | 65 | Twisted Spoon | Telepathy | Quiet | Psychic, Moonblast, Calm Mind, Will-O-Wisp |

**Sweet** (Speed): Tailwind and Fake Out on the first turn.

| Trainer | Pokemon | Lv. | Item | Ability | Nature | Moves |
|---|---|---|---|---|---|---|
| Roman | Togekiss | 64 | King's Rock | Serene Grace | Calm | Tailwind, Follow Me, Air Slash, Dazzling Gleam |
| Roman | Miltank | 65 | Leftovers | Scrappy | Impish | Body Slam, High Horsepower, Milk Drink, Thunder Wave |
| Roman | Vespiquen | 65 | Sharp Beak | Tinted Lens | Hasty | Attack Order, Air Slash, Tailwind, Heal Order |
| Kylie | Ambipom | 64 | Silk Scarf | Technician | Jolly | Fake Out, Double Hit, Low Kick, Knock Off |
| Kylie | Florges | 65 | Sitrus Berry | Magic Guard | Modest | Calm Mind, Moonblast, Energy Ball, Synthesis |
| Kylie | Tsareena | 66 | Wide Lens | Sweet Veil | Adamant | Power Whip, Triple Axel, Close Combat, Swords Dance |

**Bitter** (Sp. Def): thick special walls in a sandstorm.

| Trainer | Pokemon | Lv. | Item | Ability | Nature | Moves |
|---|---|---|---|---|---|---|
| Eugene | Tyranitar | 66 | Leftovers | Sand Stream | Careful | Rock Slide, Crunch, High Horsepower, Dragon Dance |
| Eugene | Goodra | 66 | Assault Vest | Sap Sipper | Modest | Draco Meteor, Flamethrower, Sludge Bomb, Thunderbolt |
| Eugene | Umbreon | 65 | Sitrus Berry | Synchronize | Calm | Yawn, Foul Play, Moonlight, Snarl |
| Alison | Shiftry | 65 | Black Glasses | Chlorophyll | Naive | Fake Out, Knock Off, Leaf Blade, Heat Wave |
| Alison | Ferrothorn | 65 | Rocky Helmet | Iron Barbs | Relaxed | Leech Seed, Power Whip, Gyro Ball, Knock Off |
| Alison | Venusaur | 66 | Miracle Seed | Chlorophyll | Modest | Sleep Powder, Giga Drain, Sludge Bomb, Earth Power |

**Sour** (Defense): poison, burns and the moves that punish them.

| Trainer | Pokemon | Lv. | Item | Ability | Nature | Moves |
|---|---|---|---|---|---|---|
| Emilio | Salazzle | 65 | Wide Lens | Corrosion | Timid | Toxic, Venoshock, Fire Blast, Fake Out |
| Emilio | Weezing | 65 | Rocky Helmet | Levitate | Bold | Sludge Bomb, Flamethrower, Will-O-Wisp, Pain Split |
| Emilio | Muk | 66 | Black Sludge | Poison Touch | Adamant | Gunk Shot, Knock Off, High Horsepower, Shadow Sneak |
| Kaylee | Drapion | 66 | Scope Lens | Battle Armor | Careful | Night Slash, Cross Poison, Toxic, High Horsepower |
| Kaylee | Drifblim | 65 | Spell Tag | Unburden | Modest | Hex, Strength Sap, Air Slash, Will-O-Wisp |
| Kaylee | Gliscor | 65 | Toxic Orb | Poison Heal | Impish | High Horsepower, Knock Off, Toxic, Swords Dance |

## What was checked

Forty random sixes drawn from twenty strong Pokemon, ten fights each, played by a simple player that does not plan ahead. The sixes are at the level cap after Volkner, 68, except where the table says otherwise. A player who plans does much better: the best six won 90 to 100 percent of its fights in nearly every reading. These figures rank the fights beside each other and are not scorer readings.

| Fight | Won | Pokemon lost |
|---|---|---|
| Chef's special, box at 68 | 26% | 5.6 |
| Chef's special, box at 71 | 40% | 5.2 |
| Spicy | 60% | 4.7 |
| Sweet | 57% | 4.8 |
| Bitter | 54% | 4.9 |
| Sour | 54% | 4.9 |
| Dry | 49% | 5.0 |

The cap is 68 when the restaurant opens and 71 from Volkner's badge until the player enters the Elite Four, so 71 is the highest box the chef should meet. At 66 to 67 the simple player won 36 percent at 68 and 55 percent at 71.

The self-playing kit fought each pair six times with the real teams and the game's own AI. Trick Room came out on the first turn in all six of the chef's fights, and Follow Me nine times over the six. Belly Drum came out in 5 of 12 fights set up for it. Six of the 36 fights stopped at a level-up's stat window, which waits for a button the kit does not press; that is the kit's limit, not a hang in the game.
