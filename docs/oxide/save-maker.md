# The save maker

Makes a save that stands at a chosen point of the story, on a chosen tile, with
a chosen party, so a story, event or item check does not need hours of play to
reach. A cloud thread may play such a save in an emulator with no window (Ian,
2026-12-24). It needs a tree that `make rom` has built.

```
python3 -m tools.oxide.savemaker.make --after "saturn 2" --map snowpoint_city --at 356,246 --face down out.sav
python3 -m tools.oxide.savemaker.test_savemaker             # reads made saves back, about 10 seconds
pip install py-desmume==0.0.9
python3 -m tools.oxide.savemaker.checks --sheets /tmp/seen [part of a name ...]  # about 250 checks, 25 minutes
python3 -m tools.oxide.savemaker.roads --jobs 3             # walks the mandatory fights, 42 map crossings, about half an hour
python3 -m tools.oxide.savemaker.places --jobs 4 --log /tmp/places [place ...]   # every place entered, everybody met, every door used
python3 -m tools.oxide.savemaker.journey --saves /tmp/journey   # one save from a new game to the Hall of Fame
python3 -m tools.oxide.savemaker.walls                      # trainers who could seal the road, no emulator
python3 -m tools.oxide.savemaker.pictures /tmp/pics [name]  # the screens a person should look at
python3 -m tools.oxide.savemaker.smooth [name]              # the smoothed overworld against the plain one, 1 minute
python3 -m tools.oxide.savemaker.speed [--work] [name]      # how much of its time each place uses; two builds are compared with OXIDE_BUILD
```

Name the checks a change can reach instead of playing them all. A run reads the
code as it goes, so do not edit these files during one. `OXIDE_BUILD=build-testkit`
points every command at the test kit's ROM, and `OXIDE_SMOOTH=1` plays any of them
with UNLOCK FPS on SMOOTH.

## How it works

Nobody lists the flags by hand. `story.py` visits the maps in story order and
runs the game's own field scripts, so a made save has whatever flags, badges,
items and level cap those scripts give. Change a script and the saves follow.
`save.py` writes the result in the layout of this build, asked of the game's
own compiler. The save tells the game to rebuild the map on loading, so the
people standing on it come from the flags too.

A made save fits only the ROM of the same tree. The stops are the names in
`story.PATH`, from Roark to the Hall of Fame.

To add a check, write one line in `scenes.py`: the save, a line of moves, and
what must be said, given or fought. Its first lines list the moves. A check that
needs more is a function in `checks.py`. `road.py` walks: it finds the way on
the game's own collision map, takes ledges, stairs, lifts and warps, uses field
moves, pushes boulders, and beats who stops it. With a partner following it
does not Surf or climb, as the game refuses both. Every check also watches the
game's memory, and a crash or a damaged heap is a failure.

## The two long walks

Both are for the audit before an alpha (Ian, 2026-12-25). `places.py` enters
every place a run can enter, at the end of the split that opens it and again
before the League for whoever was missing. It speaks to everybody, reads every
sign and leaves by every door. `--part 1/3` shares the places between machines,
and a place with a file in the `--log` folder is not played twice.

`journey.py` starts from a cartridge nobody has played and walks the story on
one save that only the game has written. It saves and loads at every stop of
`story.PATH`, keeps each stop's save, and `--from wake` goes on from one. The
story replay only tells it whom to see next. Where it cannot find the way, it is
carried there and says so, and those places need a look by other means. A gym's
leader behind a puzzle is reached the same way.

`corks.py` plays nothing: it reads the maps for a trainer who walks up to the
player, battles, and is then left standing in a path one tile wide. The way is
shut until the map is entered again.

## What to know before trusting a result

- An ordinary trainer beaten on the way still stands ready to fight, and the
  balls on the ground are still there.
- `--at` is not checked against walls. Look at the first screen.
- The party is at the level cap in force, with plain stats, unless the check
  names its own. A battle here shows the script around it, not its difficulty.
- Battle luck can fail a check that asks for one exact line. Play it again
  before calling it a fault.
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

The same day it played Volkner's gym script, now a double battle: he turns
away a player with one Pokemon, and against six he sends out Lanturn and
Vikavolt together and gives the badge after the win.

The same day the whole in-game checklist was played: 107 of its 136 open checks
passed, 22 were about how something looks and passed on
Ian's look at their pictures, 4 are his alone, and 3 were
no longer checks (`ingame-checklist.md` has each, with what was not looked at).
It found two faults in the game. A battle froze or damaged memory when Pikipek or
Litten came out, because their palettes were stored uncompressed, and the
Poketch's move tester did not offer Fairy. It also showed that Drake and Jarrett
are mandatory: they stand on the only way through Stark Mountain with Buck.

## The pictures

They are on the page [Oxide save maker](https://claude.ai/artifact/CS286jLMsYv13eDNQRFZYU),
one row for each check that asks how something looks.
