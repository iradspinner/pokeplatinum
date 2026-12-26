# Platinum Oxide: species pick-list

Resolved 2026-09-15 with Ian. This closes the "species pick-list" open item in
the design doc and the tracker. Generated on the chat surface from
`New Pokedex.xlsx` in the working folder; the machine-readable companion is
`docs/oxide/species-pick-list.csv` beside this file. The generating scripts are
not in this repo (see "Files" at the end).

## The decision

The 360-entry curated dex is an **availability list, not a deletion list**.
All 493 Platinum natives stay in the source tree. The pick-list governs what the
regional dex shows and in what order, what appears in encounter tables, and what
the player can obtain. Nothing gets deleted, because 488 base-ROM trainer records
are being carried over in Phase 3 and many of them use species the curated dex
omits: Cynthia's Gastrodon, Roark's Geodude, Fantina's Mismagius, the entire
Chimchar line. Leaving a species present but unobtainable costs one personal
record you already have; deleting it costs trainer rewrites, script edits and a
dex renumber.

**Superseded, 2026-09-20:** this file originally said National Dex IDs would
stay as the internal species IDs, so Snivy would be 495. Ian settled the scheme
the other way: ids are dense and appended after Arceus, 494 to 652, in this
file's `dex_pos` order. See `docs/oxide/species-id-scheme.md` and
`species-id-map.csv`. The donor's index-equals-dex-plus-50 rule still holds on
the donor side; it is now a lookup rather than an identity. The 360 ordering is
a dex presentation layer either way, not a renumbering.

## Counts

| | |
|---|---|
| Curated dex entries | 360 |
| Already in Platinum (no work) | 199 |
| **New slots to add** | **159** |
| ...new base species | 147 |
| ...regional/alternate forms | 10 |
| ...Ian's alt-evolution megas | 2 |
| Cut from the earlier list | 2 (Toxel, Toxtricity) |
| Total species in the finished ROM | 652 |

Toxel and Toxtricity were dropped because Toxtricity's Amped/Low Key split needs
nature-conditional evolution, which Gen 4 has no method for, and Toxel is useless
without it.

**Added later, 2026-09-27:** Meloetta, one of Ian's super-wanted lines, is a
160th new species (id 653, `dex_pos` 503, gate tier), with Pirouette as a form
record rather than a species of its own. It is not in the curated 360 and not
in the in-game Sinnoh dex. The finished ROM has 653 species.

## Donor slots for the forms and alt-evolutions

Base stats are not randomized in Hardlove, so each of these was identified by a
six-stat fingerprint rather than by guesswork. Script: `tools/find_form_slots.py`.

**Note, 2026-09-20:** this paragraph is right and a correction made against it
earlier the same day was wrong. Hardlove does change types: measured against the
donor ROM, 28 of 493 natives carry a different type pair from vanilla, and it
changes 317 natives' abilities as well. The mistaken check had been run against
the DSPRE extraction folder, which does not match the ROM (242 of 1476 records
differ). See `docs/oxide/donor-tables.md`.

| Entry | Base species | Hardlove personal index |
|---|---|---|
| Gyarados M | #130 | 1087 |
| Lopunny M | #428 | 1117 |
| Alolan Ninetales | #38 | 1132 |
| Galarian Rapidash | #78 | 1158 |
| Galarian Weezing | #110 | 1162 |
| Galarian Mr. Mime | #122 | 1163 |
| Galarian Articuno | #144 | 1164 |
| Galarian Zapdos | #145 | 1165 |
| Galarian Moltres | #146 | 1166 |
| Zygarde 10% | #718 | 1269 |
| Hisuian Sliggoo | #705 | 1338 |
| Hisuian Goodra | #706 | 1339 |

Hardlove carries genuine Mega Gyarados (1087) and Mega Lopunny (1117), so Ian's
alt-evolution versions inherit sprites, palettes, icons and cries at no cost. Only
the stat block and typing differ, and those come from `New Pokedex.xlsx`.

Zygarde is ambiguous: slots 1269 and 1270 carry identical base stats. Pick one and
check its ability and egg-group bytes before committing.

Every other new species is at `National Dex number + 50` in the donor. All 147
were checked and all 147 exist.

## Evolution methods

No trade methods anywhere; this is a single-player run. The base ROM already
established the convention: a trade-with-item evolution becomes level-up-holding-
that-item, entered twice as method 18 (day) and method 19 (night) so it fires at
any hour. New held-item evolutions below follow the same shape. All items named
already exist in Platinum; no new evolution stones are introduced.

| Species | Method |
|---|---|
| Alomomola | Luvdisc, level 30 (method 4); was high friendship until Oxide dropped friendship evolutions (Ian, 2026-09-27) |
| Annihilape | Primeape, level 50 (method 4) |
| Armarouge | Charcadet + Sun Stone (method 7) |
| Ceruledge | Charcadet + Dusk Stone (method 7) |
| Clodsire | Wooper, level up holding Poison Barb (methods 18/19) |
| Cofagrigus | Yamask, level 34 (method 4) - the non-branch half |
| Frosmoth | Snom, level up at the Ice Rock (method 26); the donor's friendship at night went with Oxide's friendship evolutions (Ian, 2026-09-27) |
| Grapploct | Clobbopus, level up knowing Taunt (method 20) - direct port |
| Gyarados M | alt evolution of Gyarados, Water/Dark; level up holding Dragon Scale (methods 18/19), `phase4-engine-change-answers.md` Q4 |
| Hisuian Goodra | Hisuian Sliggoo, level 50 (method 4) |
| Hisuian Sliggoo | Goomy, level up holding Metal Coat (methods 18/19) |
| Kleavor | Scyther, level up holding Hard Stone (methods 18/19); mirrors Scizor's Metal Coat route |
| Lopunny M | alt evolution of Lopunny, Normal/Fighting offensive; level up holding Fist Plate (methods 18/19), `phase4-engine-change-answers.md` Q4 |
| Lurantis | Fomantis, level 34 (method 4); the donor's daytime condition (hg-engine method 27) has no Gen 4 equivalent, as Goodra's rain has none |
| Mr. Rime | Galarian Mr. Mime, level 42 (method 4) |
| Naganadel | Poipole, level up knowing Dragon Pulse (method 20) - direct port |
| Pawmot | Pawmo + Thunder Stone (method 7) |
| Polteageist | Sinistea + Dusk Stone (method 7) |
| Runerigus | Yamask, level up holding Reaper Cloth (methods 18/19) |
| Salazzle | Salandit, level 30, either gender, as the game has it (Ian, 2026-10-21, keeping the build over the plan of level 33 and female only) |
| Sinistcha | Sinistea + Leaf Stone (method 7), a split with Polteageist's Dusk Stone (Ian, 2026-09-27) |
| Sylveon | Eevee, level up knowing a Fairy move (method 20) |
| Tsareena | Steenee, level up knowing Stomp (method 20) - direct port |
| Vikavolt | Charjabug, magnetic field (method 24) - direct port |
| Zygarde 50% | Zygarde 10%, level up (method 4) - cells assembling |

Direct ports need no decision: Salazzle, Vikavolt, Grapploct, Tsareena and
Naganadel all use methods Gen 4 already has (level-up-female, magnetic field and
level-up-knowing-move, the last being how Piloswine becomes Mamoswine).

Three rows differ from what the game does (`res/pokemon/`, unchanged since
element 3 imported them): Salandit evolves at level 30 with no gender
condition, Charjabug also evolves by a Thunder Stone, and the Fairy move
Sylveon's Eevee must know is Charm.

No evolution is by friendship in Oxide (Ian, 2026-09-27): the sixteen that were,
natives included, evolve by level, at a place or by a stone, as
`docs/oxide/encounters/friendship-evolutions.md` sets out, with Crobat at 40.

Branch points worth noting: Yamask splits into Cofagrigus (level 34) or Runerigus
(holding Reaper Cloth); Wooper splits into Quagsire (level 20) or Clodsire
(holding Poison Barb); Goomy splits into Sliggoo (level) or Hisuian Sliggoo
(holding Metal Coat); Charcadet splits on Sun Stone or Dusk Stone; Scyther now
has two routes, Scizor by Metal Coat and Kleavor by Hard Stone.

## Leftover trade entries

The base ROM did not remove its trade evolutions, it added non-trade routes
beside them. Element 8 stripped the seventeen dead trade entries, so no
species in `res/pokemon/` has a trade method left, and a record holds nine
evolutions since element 3.

## Open, needs Ian

**1. Twenty-one native species where `New Pokedex.xlsx` and the base ROM disagree.**
The base ROM's values are what Phase 3 already imported into `res/`. The sheet
looks like a later balance pass, but not uniformly: Swinub's sheet row is vanilla
while the base ROM's is buffed, so the sheet is stale in at least one place. Rule
on which source wins, per row or wholesale.

| Species | Dex | Sheet (HP/Atk/Def/SpA/SpD/Spe) | Base ROM | Sheet minus base |
|---|---|---|---|---|
| Tentacruel | 73 | 80/80/65/90/120/100 | 80/70/65/80/120/100 | Atk +10, SpA +10 |
| Weezing | 110 | 65/90/120/90/85/60 | 65/90/120/85/70/60 | SpA +5, SpD +15 |
| Electabuzz | 125 | 65/87/57/95/85/105 | 65/83/57/95/85/105 | Atk +4 |
| Gyarados | 130 | 95/125/79/75/100/81 | 95/125/79/60/100/81 | SpA +15 |
| Articuno | 144 | 90/85/100/125/115/85 | 90/85/100/95/125/85 | SpA +30, SpD -10 |
| Zapdos | 145 | 90/90/85/125/110/100 | 90/90/85/125/90/100 | SpD +20 |
| Moltres | 146 | 90/100/90/125/105/90 | 90/100/90/125/85/90 | SpD +20 |
| Swinub | 220 | 50/50/40/30/30/50 | 65/70/60/30/40/50 | HP -15, Atk -20, Def -20, SpD -10 |
| Skarmory | 227 | 85/85/140/40/80/70 | 85/80/140/40/70/70 | Atk +5, SpD +10 |
| Houndoom | 229 | 75/90/50/120/80/105 | 75/90/50/110/80/95 | SpA +10, Spe +10 |
| Suicune | 245 | 120/75/115/90/115/85 | 100/75/115/90/115/85 | HP +20 |
| Tyranitar | 248 | 100/134/110/100/100/61 | 100/134/110/95/100/61 | SpA +5 |
| Blaziken | 257 | 80/120/70/115/70/80 | 80/120/70/110/70/80 | SpA +5 |
| Mudkip | 258 | 50/55/50/50/50/40 | 50/70/50/50/50/40 | Atk -15 |
| Castform | 351 | 70/70/75/110/75/100 | 70/70/75/120/75/100 | SpA -10 |
| Duskull | 355 | 40/40/90/40/90/25 | 40/40/90/30/90/25 | SpA +10 |
| Absol | 359 | 65/120/60/85/60/75 | 70/130/60/115/60/95 | HP -5, Atk -10, SpA -30, Spe -20 |
| Roserade | 407 | 60/70/65/125/105/90 | 60/70/55/125/105/90 | Def +10 |
| Bastiodon | 411 | 80/92/168/7/138/30 | 80/95/168/4/138/30 | Atk -3, SpA +3 |
| Mamoswine | 473 | 110/135/80/70/80/80 | 110/135/80/70/85/80 | SpD -5 |
| Cresselia | 488 | 120/70/110/75/120/85 | 120/70/120/75/130/85 | Def -10, SpD -10 |

For the 159 new species there is no conflict: the sheet is the only intentional
source and its buffs (Alolan Ninetales, Galarian Rapidash, Liepard, Gothitelle,
Tsareena and the two megas) are taken as wanted.

## Files

- `docs/oxide/species-pick-list.csv` - 504 rows: dex position, name, status, national
  dex number, kind, donor index, verification result, types, evolution note, and the
  `tier` column the encounter tool's `cli tier-init` added (2026-09-20). Rows 1 to 360
  are the curated dex above; rows 361 to 392 (Charcadet's two evolutions and fourteen
  native lines) were in the file when it landed on 2026-09-20; the encounter track
  appended rows 393 to 502 on 2026-09-26 (the seventeen water lines and scarcity step
  2's 34 lines, whose regional order is proposed in
  `docs/oxide/archive/regional-dex-proposal.md`); Meloetta is 503; and 504 to 508
  are Grimer, Muk, Dratini, Dragonair and Dragonite, which Ian added on 2026-12-25
  for Fuego Ironworks' and Sendoff Spring's water. Five
  rows are `cut` (the Magikarp line, Toxel, Toxtricity). `dex_pos` is also the row of
  `New Pokedex.xlsx` that `species_import.py` reads, so a new regional order goes in a
  column of its own rather than renumbering it. The type columns are the sheet's and
  are read by nothing; the game's types are in `res/pokemon/`. The national dex
  column is blank for 21 natives, and three wrong values were corrected on
  2026-09-30 (Rotom 479, Manaphy 490, Shaymin 492)

Three scripts produced this and live on the chat surface, in the working folder's
`tools\`, not in this repo: `build_pick_list.py` (regenerates both files from
`New Pokedex.xlsx`), `find_form_slots.py` (stat-fingerprint search for form slots in
the donor) and `compare_sheet_vs_base.py` (the conflict table above). Bring them into
`tools/oxide/` if the list needs regenerating from here.
