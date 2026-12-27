# The Pokemon no trainer used

Ian asked on 2026-12-24 which Pokemon no trainer, or only one, uses. Of the 300 that can still evolve, 109 were on nobody's team before the credits. He chose to place all 109, on trainers the player has to fight. The teams are in `res/trainers/data/`; this page keeps the reasons, the places and the checks.

He approved the plan and then every team on a card the same day ("Build and land all of it"). The page he approved: <https://claude.ai/artifact/TzHR3wQ2M5WTLK3PDCiLw6>.

**22 of them have no trainer again** since the nine teaching fights (`teaching-fights.md`), and Ian let them go for now (2026-12-27). The tracker's Scheduled entry for the review of the regular trainers names them.

## What changed

Nineteen new trainers stand at necks of the story road, and 39 Pokemon joined 32 teams that were already required. The new ones use vanilla's free trainer slots, so no trainer id moves and no save changes. Each is the last object of its map, so no local id moves either.

| Split | Trainer | Slot | Where, and facing | Pokemon |
|---|---|---|---|---|
| Roark | Bug Catcher Joey | 238 | Route 202 (171,824) south | Caterpie, Wurmple, Blipbug |
| Roark | School Kid Milo | 484 | Route 202 (181,808) north | the Kanto starters |
| Roark | Youngster Rory | 495 | Route 203 (195,757) south | Spearow, Taillow, Seedot |
| Roark | Bug Catcher Silas | 252 | Route 203 (213,755) south | the four cocoons |
| Roark | Breeder Mabel | 375 | Route 203 (226,753) south | five babies |
| Roark | School Kid Odette | 485 | Oreburgh Mine B1F (11,6) east | the Johto starters |
| Roark | Worker Gus | 502 | Oreburgh Mine B2F (13,4) east | Whismur, Bidoof, Rattata |
| Gardenia | School Kid Bram | 253 | Ravaged Path (24,42) south | the Hoenn starters, Wynaut, Slakoth |
| Gardenia | School Kid Nani | 321 | Route 204 North (179,687) east | the Alola starters, Fennekin, Sprigatito |
| Gardenia | Aroma Lady Fern | 239 | Route 205 South (204,659) south | Sunkern, Oddish, Combee, Shroomish |
| Fantina | Fisherman Barney | 241 | Route 206 (299,697) east | Seel, Carvanha, Feebas, Mantyke, Poliwhirl |
| Fantina | Dragon Tamer Kieran | 254 | Mt. Coronet 1F South (6,11) west | Dratini, Bagon, Swablu, Horsea |
| Fantina | Hiker Bertram | 255 | Mt. Coronet 1F South (9,24) north | Swinub, Slugma, Loudred, Teddiursa, Snom |
| Fantina | School Kid Odette | 449 | Route 208 (421,717) east | her three, evolved once |
| Fantina | Pokefan Doris | 385 | Route 208 (444,725) south | Eevee, Jigglypuff, Skitty, Aipom, Lickitung |
| Maylene | School Kid Milo | 467 | Route 209 (535,723) north | his three, evolved once |
| Maylene | School Kid Bram | 468 | Route 215 (607,600) north | his three starters, evolved once |
| Wake | Ruin Maniac Ambrose | 169 | Route 214 (722,660) south | Gabite, Pupitar, Lairon, Hisuian Sliggoo |
| Wake | Dragon Tamer Kieran | 402 | Route 213 (687,832) east | Dragonair, Shelgon, Seadra, Sliggoo |

The four School Kids are on one class trip, and three of them come back later. Every Pokemon is below the level it evolves at.

Required fights that are not bosses or gym trainers go from 8 to 15 in Roark's split, 13 to 16 in Gardenia's, 9 to 14 in Fantina's, 11 to 13 in Maylene's and 10 to 12 in Wake's. Gardenia's 16 is one over the 10 to 15 of `.claude/rules/fights.md`, with Ian's yes.

## Six places moved from the approved plan

Fern stands one tile east of the plan, because the planned tile was the only way to reach the second berry patch on Route 205 South. Bertram stands beside Mt. Coronet's corridor and not in it, because Cyrus walks down that corridor when he leaves. Milo on Route 202, Odette in the mine, Nani and Doris each moved, Odette to the foot of the first stairs, because a tree or the mine's conveyor hid them. All six are still required.

## Checks

The field model reads all nineteen as required, and nobody shuts a road (`test_b1e`, `savemaker.walls`). In the cloud emulator the fifteen crossings of these maps were walked from end to end (`savemaker.roads`): every new trainer was met and beaten, and the scenes with Barry, Dawn, Roark, the girl on Route 205 and Cyrus still played.

## How hard they are

The scorer's simple player, blind, with sixes from a likely box, over 30 fights each (`fightsim`, not the boss search):

| Split | Faints a fight, required trainers before | The new trainers |
|---|---:|---:|
| Roark | 0.2 | 0.4 |
| Gardenia | 0.5 | 0.5 |
| Fantina | 1.0 | 0.9 |
| Maylene | 1.2 | 0.8 |
| Wake | 2.5 | 1.0 |

The nineteen cost that player about 12 Pokemon a run. Ian's aim for ordinary trainers is about 10 in all, and they were over it already, so watch this in the playtest. Hiker Bertram is the hardest for his place, and his Slugma does most of it.
