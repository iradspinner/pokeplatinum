# The graves of the Lost Tower

Each gravestone in the Lost Tower carries one of the Pokemon this run has lost
(Ian, 2026-12-24: the idea "absolute yes, slam dunk", then one Pokemon to a
stone). Built on `claude/project-thread-uq01ox`; not landed until Ian says so.

Facing a stone and pressing A plays the Pokemon's cry and gives its nickname
and species, its level, where it was met and, when the save knows, what it
fell to: "Fell to the PRIMEAPE of PKMN Trainer Barry." A stone nobody lies
under says that nothing is carved on it.

The old man at (7,5) on the first floor, straight ahead from the door, tends
the stones. He says how many of the player's own rest there and which floor
the last one is on. Neither he nor the stones give or change anything.

## Which stone is whose

There are 57 gravestones: 5, 17, 16, 17 and 2 from the first floor to the
fifth. They fill in that order, and on each floor from the stairs the player
arrives by. Past 57, the 29 big tombs on floors 2 to 4 fill the same way. With
more than 86 lost, the highest levels go without a stone.

The order is by level, lowest first, because the save does not keep the order
of the deaths. A fallen Pokemon never levels again, so this is close to it. A
new loss at a lower level moves the later stones along by one. Moving a Pokemon
between boxes moves nothing.

The second floor's stone at (10,13) also hides an item, as it did before: the
first press finds the item, and later ones read the stone.

## What they go by

Nothing is stored for them, so the save layout is unchanged and a run already
in progress has its stones.

- **Who has fallen**: the Pokemon marked as fallen by the nuzlocke rules
  ([nuzlocke-rules.md](nuzlocke-rules.md)), in the party and the boxes. A
  Pokemon that was released, or lost with the rules off, has no stone.
- **How each fell**: the oldest battle in the battle log
  ([battle-log.md](battle-log.md)) in which that Pokemon was knocked out. A
  knock-out by poison, recoil and the like names only the trainer. The log
  holds the last 60 trainer battles and no wild ones, so for an older or a wild
  loss the stone gives the name, level and place alone.
- The log knows a Pokemon by species and one byte of its personality, so two
  fallen of one species can share a story, about once in 256 such pairs.

The code is `src/scrcmd_nuzlocke_memorial.c`. Every stone is a background event
in its floor's events file that runs `Common_NuzlockeGrave` (script 2060), and
the order of those events is the order they fill in, so the counts in the
code's `sFloors` must match the files. Eight checks play the old man and the
stones from made saves: `python3 -m tools.oxide.savemaker.checks "Lost Tower"`.
