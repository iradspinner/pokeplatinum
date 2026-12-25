# Mira's rescue in Wayward Cave

Ian's design (2026-12-25). Saving Mira used to give nothing, since the
scientist's nine free stones went in September. Now it is an optional run of
fights for one evolution stone, and it closes when Fantina is beaten. A box
that wants a stone and can carry the fights does it, and any other walks past.

## What happens

1. The scientist on Route 207 asks the player to look for Mira, and offers any
   one of eleven evolution stones for bringing her out.
2. Mira fights first, with four Pokemon. Then she says that eight people stand
   between her and the exit, and asks whether to go now. A no costs nothing.
3. On a yes she heals the party and follows. She heals it after every battle,
   as vanilla does. Four pairs of Team Galactic appear on the way out, each
   across a passage four tiles wide, so none can be walked round.
4. At the exit she leaves, and the scientist pays: one stone, once. He pays
   after Fantina too, if Mira was saved before.
5. With the Relic Badge, Mira is gone from the cave, and he says she got out
   by herself.

The stones are Fire, Water, Thunder, Leaf, Moon, Sun, Shiny, Dusk, Dawn, Ice
and Oval.

## The fights

| Fight | Where | Who | Trainer slots |
|---|---|---|---|
| Mira | (72,13), wandering | Unown, Ledian, Togetic, Kadabra, levels 27 to 29, with moves that do little | 612 |
| 1 | x 86 to 89, z 18 | two grunts, three each | 411, 424 |
| 2 | x 78 to 81, z 46 | two grunts, three each | 413, 429 |
| 3 | x 52 to 55, z 23 | two grunts, three and four | 511, 198 |
| 4 | x 39 to 42, z 47 | Officers Boreas and Laverna, four each | 199, 200 |

Unevolved Pokemon have strong moves to make up for their stats (Ian). Mira
leads with an Unown, which does little beside the player. Her four were 23 to
25 in the first build, and Ian raised them to about the grunts' levels. No team
has Trick or Switcheroo, which always failed for a trainer when these were
written (they work since 2026-12-25).

This is the first of Boreas and Laverna's three fights. On Iron Island they
have other lines for a player who met them here.

## How hard they are

The scorer's simple player, blind, with a likely box at the cap of 33 and Mira
beside it at levels 27 to 29 (`fightsim`, box mode, 2026-12-25, not the boss
search):

| Fight | Faints a fight | Won | Fights read |
|---|---:|---:|---:|
| Mira's own battle | 0 | 100% | 16 |
| 1 | 0.1 | 100% | 16 |
| 2 | 0.1 | 100% | 16 |
| 3 | 0.6 | 100% | 16 |
| 4 | 1.3 | 100% | 64 |
| Fantina, for comparison | 1.8 | 81% | |

The officers were drafted at levels 29 to 31, where their fight cost 3.3 faints
with 84% won, so they came down two levels. With Mira at 23 to 25 it then cost
2.0 with 97% won. Dropping Boreas's Tailwind or Kecleon's Fake Out made no
difference that the reading could show. The 16-fight rows are rough.

Each fight is read alone, with a full team. Mira heals between them, but a
Pokemon that fell stays lost under the nuzlocke rules.

## How it is built

`scripts_wayward_cave_1f.s` hides the eight on every arrival and brings them
out when Mira joins. The stone menu is in `scripts_route_207.s`. The counts of
what a box can have (`stones.py`, `splits.gifts`) leave the stone out, because
they would count all eleven.

The checks are in `tools/oxide/savemaker`: `Mira`, `scientist` and `Boreas and
Laverna` name them.
