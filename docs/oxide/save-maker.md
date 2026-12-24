# The save maker

Makes a save that stands at a chosen point of the story, on a chosen tile, with
a chosen party, so a story, event or item check does not need hours of play to
reach. A cloud thread may play such a save in an emulator with no window (Ian,
2026-12-24). It needs a tree that `make rom` has built.

```
python3 -m tools.oxide.savemaker.make --after "saturn 2" --map snowpoint_city --at 356,246 --face down out.sav
python3 -m tools.oxide.savemaker.test_savemaker             # reads made saves back, about 10 seconds
pip install py-desmume==0.0.9
python3 -m tools.oxide.savemaker.checks --sheets /tmp/seen  # plays the checks written so far
```

## How it works

Nobody lists the flags by hand. `story.py` visits the maps in story order and
runs the game's own field scripts, so a made save has whatever flags, badges,
items and level cap those scripts give. Change a script and the saves follow.
`save.py` writes the result in the layout of this build, asked of the game's
own compiler. The save tells the game to rebuild the map on loading, so the
people standing on it come from the flags too.

A made save fits only the ROM of the same tree. The stops are the names in
`story.PATH`, from Roark to Spear Pillar. To add a check, copy one in
`checks.py`: it names the save, presses the buttons and says what must hold.

## What to know before trusting a result

- The road ends at Spear Pillar. The Distortion World, Volkner, the League and
  everything after them need the path written further.
- An ordinary trainer beaten on the way still stands ready to fight, and the
  balls on the ground are still there.
- `--at` is not checked against walls. Look at the first screen.
- The party is at the level cap in force, with plain stats, unless the check
  names its own. A battle here shows the script around it, not its difficulty.
- The emulator is DeSmuME, not Ian's melonDS.

## What it has shown

On 2026-12-24, on the ROM of 0e5f164f: the Snowpoint ferry refuses before
Galactic HQ and sails after it, with Cynthia's scene; Route 214's gate stops
the player on each column before Maylene's badge and on none after it; Psychic
Abigail stops the player on the straight way down, and the way opens once she
is beaten; and Snowpoint's move tutor froze the game, the fault the code check
of the same day had found by reading.

Later that day it played the Lost Tower's keeper and graves with up
to 58 Pokemon lost. `make()` takes an `edit` that can add boxed Pokemon, fallen marks,
nicknames and a battle log, and `Game.said` reads the text of the message on
screen.

The same day it played Volkner's gym script from a save standing in his room
at the Spear Pillar stop: he turns away a player with one Pokemon, and sends
out Lanturn and Vikavolt together against six. A check that presses A through
a whole boss battle gets stuck when a Pokemon faints, so it stops at the start.
