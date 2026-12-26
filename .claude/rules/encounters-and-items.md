---
paths:
  - "res/field/encounters/**"
  - "res/items/**"
  - "docs/oxide/encounters/**"
  - "docs/oxide/encounter-*.md"
  - "docs/oxide/tm-list.tsv"
  - "docs/oxide/reward-placements.tsv"
  - "tools/oxide/encounters/**"
  - "tools/oxide/place_rewards.py"
  - "tools/oxide/tm_items.py"
  - "tools/oxide/balance/rewards.py"
---
# Rulings on encounters, items and TMs

Ian's standing rulings, as they hold today.

## Wild encounters

- Tables follow the `author-table` skill: nuzlocke capture areas by location
  name, gym splits with Ian's level caps, a top share of about a third (estimate), and a
  question to Ian before padding a thin table.
- Swarm, Poke Radar and GBA dual-slot encounters are turned off and never go in
  a table.
- Ian's super-wanted lines (the `wanted` list in
  `docs/oxide/encounters/values.json`) are never trimmed, and a majority of
  them should be obtainable in a best-play run. They sit marginally above
  average, a personal bias.
  Articuno means the Kanto form only; for Vulpix, Ponyta and Koffing he prefers
  the regional forms.
- Vulpix, Koffing and Ponyta each count as one family with their regional form
  for the dupes clause.
- Each Regi spends the catch of the area its ruin's door is in: Regice Mt.
  Coronet B1F, Registeel Iron Island, Regirock Route 228 (Ian, 2026-12-22).
- **Rotom waits for Maylene** (Ian, 2026-12-25): the Old Chateau's TV wakes with
  the Cobble Badge, at night only, at level 35, and a delivery man in
  Veilstone's store tells of it. Its forms stay behind the Secret Key in
  Galactic HQ, since Frost and Wash are too strong for Wake and Byron.
- A line guaranteed by a gift, a trade or an egg stays out of the wild tables.
- **Water tables hold visitors** (Ian, 2026-12-25): the 4% and 1% slots, and
  about a fifth of the rest (estimate), are lines that are not Water Pokemon and suit the
  place, so early water catches do not steer a run into more Water. A place with
  only water gets a patch or a trade. `docs/oxide/water-tables.md` has the
  tables' rules; `water-biomes.json` lists who may visit which water.
- The encounter tool's tiers are availability labels, not intended power.

- **Repels are a counted supply until Jupiter is beaten** (Ian, 2026-12-26):
  three, one of them in Roark's split (Route 203, Route 205 and Eterna City),
  and no shop sells one. After her, Rowan's assistant in the gate south of
  Eterna City hands over the Repel switch, and L turns a free Repel on and off
  for the rest of the game. So a Repel, Super Repel or Max Repel is never
  added before Jupiter without Ian's word.

## Items

- **No Life Orb and no Choice item is ever obtainable by the player.** The best
  offensive items the player gets are the type-boosting ones, such as Charcoal
  and Mystic Water.
- **Trainers cannot be stolen from.** Thief, Covet, Magician, Pickpocket, Trick
  and Switcheroo take items only from wild Pokemon. A trainer's own Trick and
  Switcheroo do work, and the player's Pokemon gets its item back after the
  battle (Ian, 2026-12-25).
- **Evolution stones are deliberately scarce.** Two lines competing for one
  stone is intended, because it makes the player choose. Do not add a stone to
  settle a contest; the balance track's stone census sets the counts. The one
  stone the player chooses, any of the eleven, is Route 207's scientist's pay
  for leading Mira out of Wayward Cave (Ian, 2026-12-25;
  `docs/oxide/mira-rescue.md`). Counts of what a box can have leave it out.
- **No wild Pokemon holds an evolution item** (Ian, 2026-12-24): whether a line
  can evolve is never luck. Each comes from a fixed place. The Dragon Scale,
  DeepSeaTooth and DeepSeaScale are the prizes of Swimmers Evan, Sheltin and
  Mary on Route 213 (Byron's split). Delcatty is an early Pokemon, so Skitty
  evolves by levelling up knowing Charm and not by a Moon Stone.
- **New held items go behind optional challenges, never in shops.** Each of
  element 7's (Eviolite, Assault Vest, Rocky Helmet and the rest), and the Game
  Corner's vanilla four (Silk Scarf, Wide Lens, Zoom Lens, Metronome), is the
  reward for an optional trainer, a spinner the player can choose to walk into,
  or another optional fight. The balance census counts each from its fight's
  split.
- **Mints and Bottle Caps come from optional bosses only**, because they make
  every run's Pokemon the same: one random Mint from Dahlia, one from the
  restaurant's meal, one that raises Speed from Marley (Ian, 2026-12-25), and
  three Bottle Caps from Argenta. No Gold Bottle Cap is
  obtainable. Placing another needs Ian's word.
- **An optional fight with a strong prize leaves with its split's Leader** (Ian,
  2026-12-25) where he has named it: Dahlia, Darach and the maids at Wake,
  Thorton and Argenta at Byron, the restaurant's meals at Volkner, Mira at
  Fantina. Seven prizes sit with travelling trainers for the same reason:
  Eviolite until Gardenia; Assault Vest, the Ability Patch and Aura Sphere with
  Outrage until Cyrus falls in the Distortion World; Weakness Policy, Eject
  Button and Red Card until Volkner. Each says so in advance, and a prize the
  Bag refused can still be fetched (`docs/oxide/expiring-fights.md`).
- A trainer's reward, held item or TM, is given automatically straight after
  the win, not on talking to the trainer again.
- The Game Corner sells its gated TMs and what else it sold before, with no
  Heart Scales or PP Ups. Its gift for ten straight slot bonus rounds becomes
  the reward for beating an optional trainer there.

## TMs

- TMs are single-use, about 100 of them, each the reward for beating one
  optional trainer of weak-to-medium strength near its split. Each placement
  gives a set number of copies: strong TMs one, utility ones two or three.
- Weak TMs are not sold. Those the Veilstone Department Store and the Game
  Corner do sell unlock by badge count in order of usefulness, and each can be
  bought once.
- Removed: Protect, Double Team, the four weather moves, Thief, Snatch, Skill
  Swap, Focus Punch, Substitute, Dream Eater, Swords Dance and Embargo. Toxic,
  Will-O-Wisp and status as reliable as Thunder Wave may be TMs only as single
  copies.
- Field moves work on the badge alone, except that Surf also waits on Cyrus
  beaten at Celestic Town, so the water cannot skip Celestic's story. The HMs
  are therefore single-use TMs too, less Cut and Rock Smash, and Fly, Strength,
  Defog and Rock Climb need buffs to earn a place.

## Move tutors

- **Each of the three tutors teaches three moves, each once a run** (Ian,
  2026-12-24), so a tutor move is like a strong TM in power and access: Route
  212 (Wake) Icy Wind, Vacuum Wave and Sucker Punch, Snowpoint (Candice)
  Synthesis, Magnet Rise and Helping Hand, the Survival Area (Galactic)
  Superpower, Iron Head and Aqua Tail. Each costs two shards of every color.
  Trainers may still use all 38 moves on the species' tutor lists.
