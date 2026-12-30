---
paths:
  - "res/moves/**"
  - "res/pokemon/**"
  - "res/battle/scripts/**"
  - "docs/oxide/learnset-*.md"
  - "docs/oxide/kaizo-comparison.md"
  - "docs/oxide/signature-moves.md"
  - "docs/oxide/stranded-moves.md"
  - "docs/oxide/status-move-tiers.md"
  - "docs/oxide/move-verdicts.*"
  - "tools/oxide/balance/learn*.py"
---
# Rulings on moves, learnsets and abilities

Ian's standing rulings, as they hold today. `docs/oxide/rulings-detail.md`
lists every move rework ("Move numbers and the move reworks") and the learnset
rulings ("Level-up lists") in full: read the one that applies before changing a
move or a list. `docs/oxide/move-verdicts.tsv` says whether an unused move is
overlooked, fine or a dud.

## Moves

- Move numbers follow the later games, priority included, and the base ROM's
  own values stay. Kaizo's changes come in only as
  `docs/oxide/kaizo-comparison.md` lists.
- Setup stays expensive, for moves added later too: every stat-raising setup
  move at 1 to 3 PP, the stat-lowering status moves at 3 to 6.
- **Ask Ian by name before giving a Pokemon the player can have a move that
  raises offense and Speed together, or gives +3 or more** (Ian, 2026-12-29), or
  before giving it one earlier: Shift Gear, Shell Smash, Dragon Dance, Quiver
  Dance, Victory Dance, Fillet Away, Clangorous Soul, Tidy Up, Belly Drum,
  Geomancy, and any like them. Name the Pokemon, the level and the split, never
  as one line in a longer list. Why: they "kind of break the game" on the wrong
  Pokemon, even at 1 PP, and Shift Gear reached Metagross as one of 117 moves
  approved at once. He chose this over a landing check, so nothing else stops
  one. Who has them now: [the report](https://claude.ai/artifact/7LRYCN5DB9B3QH2wsfgbhy).
- Sleep moves, powders, Thunder Wave, Dark Void and Swagger keep their
  Generation 4 accuracy.
- The reworks of 2026-10-06 stand: the rampage moves last one turn with recoil,
  the recharge moves have no recharge, each type has one two-to-five-hit move
  at 25 a hit, and the rest as the detail page lists.

## The player never controls weather

The player cannot set, change or end weather at any point in the game. No
weather move is in any player learnset, TM, tutor or egg list, and no
weather-setting or weather-cancelling ability is in an obtainable Pokemon's
regular slots. The two exceptions are the game's two Ability Patches, which
may give a weather ability as a hidden ability, and Defog, which still clears
fog. A weather ability found in an obtainable line's regular slot moves to its
hidden slot, so trainers keep their weather teams.

## Abilities

Where each line comes from is in `docs/oxide/rulings-detail.md`, "Abilities".

- **The hidden slot is for trainers' Pokemon.** It holds what an opponent may
  have and the player may not: Drizzle on Pelipper, Drought on Torkoal, Protean
  on Greninja. No gift, egg, trade, static or wild Pokemon gives the player a
  hidden ability, whatever the ability is.
- **The one way through is an Ability Patch.** The game has two, from
  Scientist Janus and from Palmer (Ian, 2026-12-25). The player may spend one on
  any Pokemon, a starter's Libero or a weather ability included.
  An Ability Capsule only swaps the two regular abilities.
- **A hidden ability becomes a regular one only when Ian approves it for that
  Pokemon by name**, as he did for Sylveon's Pixilate and Talonflame's Gale
  Wings. "It is strong and the player never sees it" is no reason to propose
  one: that is what the slot is for.
- **A boss idea may give a species a new hidden ability** (Solrock's Drought for
  Gardenia), since a trainer can only use an ability its species has.
- **Regular slots are what the player rolls.** Keep a useful vanilla ability
  beside a new one, and leave no ability there that never does anything.
  Weather and double battle abilities do something: the player cannot set
  weather but fights in it often, so judge them by those fights.
- A species with one regular ability keeps one unless Ian approves a second.

## Learnsets

- **What a move is worth** (player reasoning) is what the Pokemon knows at capture
  (the last four moves its list gives by its level, which can include moves
  below the catch level) plus what it learns by level-up afterwards.
  Relearner-only moves, an evolved form's level-1 moves among them, count for
  almost nothing: the relearner is in Pastoria, each move costs a scarce Heart
  Scale, and each use competes with the whole box. Level-1 lists matter as the
  relearner's menu and the legal palette for trainer teams.
- **A level-up list may take any working move that fits the line.** Later
  games' lists are inspiration, never pick lists. Kaizo's are translated twice:
  into the modern moves Kaizo would have used, and down to Oxide's easier
  difficulty.
- A move meant only for trainers never lands in a wild catch's four. A strong
  move below a line's catch level moves to or after it. Two branches of one
  line are close in worth where the player chooses between them. Eevee's
  evolutions each learn a full moveset from 20.
- **Fill a gap from the type's move ladder** (every working move of the type,
  by power and effect), at the rung that fits the point in the game and the
  Pokemon, climbing a rung or two a split. Never take the strongest move a
  ceiling allows: Giga Drain is far too strong for Roark's split.
- **Holding a Pokemon back is a real choice** (player reasoning; Ian,
  2026-12-23): until its stone or item turns up, as with Gallade, or past its
  evolution level. Never call a move lost, or move it, before checking every such route, and keep an earlier
  stage's better or sooner move as the reward for waiting. Gabite's Earthquake
  is at 66 on purpose: Garchomp for the Galactic split (cap 65), or a wait.
- **Judge each learn level against the caps** (Ian, 2026-12-23), the honour caps
  in `fights.json` included. A move learned early in a split serves all of it;
  one learned at the cap barely serves it, since each fight's experience pushes
  the Pokemon over. One level either side of a cap matters most for a line a gym
  tempts the player to use, such as Staraptor or Talonflame at 39 for Maylene.
- Pivoting moves (Flip Turn, U-turn, Volt Switch) are high rungs, never early
  first moves. A line's ability can set its side of the ladder: Huge Power
  makes Marill a physical attacker.
- **Judge each Pokemon over global rules** (Ian: "keeping it to hard rules
  destroys the variability between pokemon"). A rule that flattens the
  differences between lines is a defect.
- Egg lists serve only as the trainers' palette, since a nuzlocke has no
  breeding.
- Every Pokemon should have an important niche when the player has it, while some
  lines stay stronger than others. Garchomp outvalues Furret, but only one of them can carry Gardenia's split; Mamoswine
  outvalues Aggron late, yet Aggron is one of the best physical walls.
- No Dragon Rage on Charmander in Roark's split. Koffing and Ponyta branch by
  Moon Stone, and each Galarian form learns a Fairy move on evolving.

## Changing a species

Avoid power creep: keep a species' real weaknesses, and move its points around
before adding any. Ian leaves Ditto, Unown and Smeargle alone because he
dislikes them, and Gyarados, Snorlax, Dragonite, Ampharos, Blaziken and
Typhlosion because he is lukewarm on them. He would like the split between
Plusle and Minun extended to other twins.
