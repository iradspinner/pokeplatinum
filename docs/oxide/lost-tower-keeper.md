# The keeper of the Lost Tower

On the Lost Tower's first floor an old man reads out the Pokemon this run has
lost (Ian, 2026-12-24: "absolute yes, slam dunk"). Built on
`claude/project-thread-uq01ox`; not landed until Ian says so.

He stands at (7,5), under the back wall, straight ahead from the door. He says
how many of the player's own rest there and offers to read their names. For
each he gives its cry, its nickname and species, its level, where it was met
and, when the save knows, what it fell to: "It fell to the PRIMEAPE of PKMN
Trainer Barry." After every six he asks whether to go on. With nobody lost he
says so. He gives nothing and never changes anything.

## What he goes by

Nothing is stored for him, so the save layout is unchanged and a run already
in progress has its names.

- **Who has fallen**: the Pokemon marked as fallen by the nuzlocke rules
  ([nuzlocke-rules.md](nuzlocke-rules.md)), in the party first and then in box
  order. A Pokemon that was released, or lost with the rules off, is not read.
- **How each fell**: the oldest battle in the battle log
  ([battle-log.md](battle-log.md)) in which that Pokemon was knocked out. A
  knock-out by poison, recoil and the like names only the trainer. The log
  holds the last 60 trainer battles and no wild ones, so for an older or a wild
  loss he gives the name, level and place alone.
- The log knows a Pokemon by species and one byte of its personality, so two
  fallen of one species can share a story, about once in 256 such pairs.

The code is `src/scrcmd_nuzlocke_memorial.c` and the scene is
`Route209LostTower1F_Keeper`. Three checks play it from made saves with nobody,
one and seven lost: `python3 -m tools.oxide.savemaker.checks keeper`.
