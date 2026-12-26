# The final audit before alpha 1

Run on the evening of 2026-12-25 on the frozen game (`oxide` 0f4d2ad5e), by three
cloud threads and Ian's PC, on his pick of the full audit. The plan is
[on its page](https://claude.ai/artifact/VgUkMht8mcWJ4b4izYz1a2). This file keeps what was
found, what was done about it, and what was left alone and why.

## Fixed on the audit's branch

| What the player met | Where the fix is |
|---|---|
| HMs called reusable, when a taught HM is used up as a TM is | Oreburgh's Battle Girl, the Solaceon Ruins Hiker |
| Scorbunny's ball read "Chimp Pokemon CHIMCHAR" | `unk_0360.json` |
| "Use another?" gave a Super Repel's successor 150 steps, not 200 | `scripts_common.s` |
| TM15, TM28, TM68 and TM70 described the original move | their item files |
| The tutor of the last moves on Route 228 turned Cinderace away | its list in the house's script |
| Lightning Rod, Storm Drain, Illuminate, Oblivious, Own Tempo and Inner Focus told only the original's half | their descriptions |
| Officer Argo stayed on Mt. Coronet after Team Galactic had gone | the flag the grunts have |
| Charon stood beside Saturn, who had just said Charon was at Stark Mountain | the control room's script |
| The fourth floor of the store sold Underground goods for real money | its two clerks only show them now |
| A prize for ten bonus rounds the Game Corner no longer gives, and Oak's "after the Hall of Fame" | their texts |
| The closed Underground, still taught by about 20 people and signs | their texts |
| The original's obedience rule in six mouths, two trade evolutions, the Strength HM on Iron Island, the Vs. Seeker, false goods on the store's third floor | their texts |
| Flint and Volkner introduced themselves in the original's order | lines that fit whichever town comes first |
| Five trainers named a Pokemon they no longer have | their lines |
| Ten finds on Route 224 and four in Victory Road that the sweep of 2026-12-22 had left, both dragon orbs, and four weather rocks | removed; the rocks are Star Pieces |
| Fourteen ordinary trainers' Pokemon with a held item that did nothing | an item that works, never two alike on a team |
| Naclstack wore Bulbasaur's picture in battle, and its box icon was orange | its own pictures, sent by Ian; the icon takes Nacli's colours |
| Spiritomb came out of Route 209's Hallowed Tower as soon as the Odd Keystone was in it, before Maylene | the tower's script: the stone still restores it, and nobody comes out (Ian's pick, 2026-12-26) |

## Left alone, by Ian's earlier word

- Carlos on Route 214 and the first grunt at the drained Lake Valor fill the
  only way on until the player leaves the map (Ian, 2026-12-24). The unbroken run
  met the grunt, left, came back and went on.

## Left for after alpha 1

- Whether, when and at what level Spiritomb comes out of the Hallowed Tower. Its
  battle is still in Route 209's script, at `Route209_0220`, and
  `test_step0.py`, `test_step2.py` and `availability-plan.json` hold it as shut.
- Mr. Goods in Hearthome City still gives Underground goods, which nobody can use.
- Praise for things that left: vitamins on the TV show Rate That Name Change, the
  Battle Tower and the Frontier (Black Belt Gregory, Ace Trainer Natasha), Focus
  Sash and Choice items (the Fight Area's Item Expert).
- People who look at the National Pokedex, which Oxide switches on at the lab:
  the counterpart's father talks from the first day as if the Pokedex were
  finished, and the PC lists Professor Oak's.
- Some visitors to the Resort Area's villa talk as if the League were over, and
  Cynthia, Flint and Barry can come before it. Read, not played.
- Byron stands in Iron Island's house before his gym is beaten, so there are two
  of him for a while.
- The reporter in Canalave's west house asks for a favourite type without Fairy.
- MegaLauncher and WaterCompaction are written without a space, as four other
  late abilities are.
- Poke Kid Janet on Route 222 has two Pokemon, where the rule is three to five.
- Meloetta's Pirouette form learns Role Play at 71, where the ordinary form
  learns Aura Sphere.
- Tools: the OxiDex's gift list lacks Mira's stone on Route 207, four of the
  Restaurant's five Mints and the daily prize in Route 221's house; the scorer's
  boxes give the Togepi egg in Gardenia's split and the game in Fantina's;
  `learncheck.py` counts four fossils nothing gives and leaves out Amity Square.
- Amity Square lets in the lines of Turtwig, Chimchar and Piplup, and not
  Scorbunny's: it has no picture for walking behind the player. Any of ten other
  Pokemon opens the square, so nothing in it is lost.
- The shiny forms of Charcadet, Armarouge, Ceruledge and Flabebe have the
  ordinary colours (the sprite pass has them).
- The trainer AI uses Encore on a Pokemon that has not moved yet, where it always
  fails, as in the original: Ace Trainer Krystal's Jumpluff lost four turns to it.
  51 trainers carry the move, and the scorer's copy of the AI would change too.

## What ran

| Check | What ran | Result |
|---|---|---|
| 1 | The full gate on Ian's PC, and a build from a clean clone | 70 of 70; the same ROM |
| 2 | Every change since 100defc80, read | no fault |
| 3 | The battle kit's 277 checks, all 384 made-save checks, 45 road crossings | no fault in the game |
| 4 | Every move, ability and held item, in single and double battles | no fault in the game |
| 5 | Every enemy team on its own AI | no fault in the game |
| 6 | Every species and form sent out, and the pictures of the 160 new ones looked at | Naclstack wore Bulbasaur's picture |
| 7 | Every place a run can enter: its people, signs, finds and doors | no fault in the game |
| 8 | One save from a new game to the Hall of Fame | the Hall of Fame, every story fight won; it was set down past two puzzles, Galactic HQ's pads and doors and the ice out of Candice's gym, and both were then walked from the same save |
| 9 | Every ruling held against the data | the finds and the held items above |
| 10 | All the dialogue read beside its scripts, and the OxiDex against the ROM | the lines above; the OxiDex agrees |
| 11 | The overnight reading of every boss, on Ian's PC, 2:30 am on 2026-12-26 | all 46 read and none far off, on `oxide` 016fbdbec, which has the same game as the audit's landing (`last-reading.md`). The least won is Candice, at 93%; her worst box, read again, went from 84% to 99% |
| 12 | Ian's 15 minutes on melonDS, from the ROM of the fixed commit | his |

The players that ran it stay in `tools/oxide/selftest/` (`everything.py`, `teams.py`,
`species.py`) and `tools/oxide/savemaker/` (`places.py`, `journey.py`, `road.py`), and
`self-test.md` and `save-maker.md` say how to use them. Every failure was looked at
and played again, and all but the ones above were the test player's own.
