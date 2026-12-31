# The self-playing test kit

Ian kept it on 2026-12-22, after a trial: a cloud thread may run it whenever a
battle change needs checking. The save maker
(`save-maker.md`) is the only other use of an emulator a thread may make.

`make selftest` builds a separate ROM that boots into an empty screen, waits
for a battle to be described to it, and fights it. A Python script describes
the battles, plays them in an emulator with no window, and reads back every
message, every hit, the trainer AI's move scores and the party at the end. The
ordinary ROM has none of this: it is all behind `OXIDE_SELFTEST`.

It answers what a battle does. It does not look at the screen, so graphics,
menus, maps and saves stay with Ian or with other tools.

## Running it

```
pip install py-desmume==0.0.9
make selftest
python3 tools/oxide/selftest/run.py            # everything, about 5 minutes on 4 cores
python3 tools/oxide/selftest/run.py 29 80      # some checks
python3 tools/oxide/selftest/run.py -v 80      # with what the game said
```

`--failed` prints the transcript of the failures alone. `SELFTEST_JIT=0` turns
off the emulator's faster mode, which gives the same transcripts.

A check's number is its place among the open entries of `ingame-checklist.md`
at a2708c02. A named check, such as `party moves`, holds a fault the kit found.

## The three sweeps

They play the whole game's data instead of asking one question, for the audit
before an alpha (Ian, 2026-12-25). Each takes parts of names, `-j` for the cores
and `--part 1/3` to share the work between machines, and ends with a count.

```
python3 tools/oxide/selftest/teams.py [name ...]         # every enemy team by its own AI, about an hour on 4 cores
python3 tools/oxide/selftest/species.py [name ...]       # every Pokemon and form, both sides, both genders, plain and shiny, 15 minutes
python3 tools/oxide/selftest/everything.py [move|ability|item] [name ...]   # each once in singles and doubles, 25 minutes
```

A fourth, `tools/oxide/selftest/weather.py`, opens every fight for one turn and
holds the weather or room on the field against the list
`tools/oxide/encounters/fightweather.py` reads out of the game's files (four
minutes, `-v` shows each). Run it after a change to weather in the engine, to a
map's weather, or to that list.

A fifth, `tools/oxide/selftest/doubles_ai.py`, holds the simulator's double
battle AI against the game's own (2026-12-30). It opens Mars and Jupiter at
Spear Pillar beside Barry with each of their Pokemon in front in turn, reads the
score the game's AI gave every move against every battler, and lists each one the
simulator can't give. `--worn` starts the four with lowered HP and statuses.
48 openings on six seeds each take about seven minutes on 4 cores. Run it after a
change to the double battle AI in the game or in `fightai.py`. `--run 2` and
`--run 3` have the other two starters' Barry. Over the three, 6,043 of 6,048
scores match, and the rest are one point off from rounding. It covers the
first turn only, so it says nothing of the switch rules. `--fight volkner` opens
a true double instead, the player's two against two of his (2026-12-30): 1,917 of
1,920 scores match. One of the other three is a point off, and two are the Life
Orb's rounding (`simulator-gaps.md`).
Both checks keep the made-up box neutral with IVs of 15, since the kit takes one IV
for all six stats.

A sixth, `tools/oxide/selftest/doubles_switches.py`, does that for switching
(2026-12-30). It plays the first turn of the same fight, the player making the
same choices in the game and in the simulator, and counts who switches on the
second turn and who comes in. On 40 openings drawn at random the three trainers
switched 22 times in 320 battles, where the simulator expected 24. On 41 more,
kept because the simulator has a trainer switch there at least 15 percent of the
time (`--often 0.15`), it was 116 times in 328 battles against 112 expected, and
every Pokemon that came in is one the simulator sends in there too. Barry was the
furthest off, 46 against 38, which luck explains (1.5 standard errors). Beside
the other two starters' Barry (`--run 2` and `--run 3`) it was 74 times in 258
battles against 84 expected. 40 openings take about ten minutes on 2 cores.
With `--fight volkner` his two switched 92 times in 814 choices against 94
expected (2026-12-30, 41 openings kept with `--often 0.03`). A first run of it
found that the simulator let him answer a move that was only charging.

The first three fail on a battle that never ends, a failed assertion, damaged memory
or a broken message. `teams.py` also holds each Pokemon that comes out against
its file, and `species.py` holds the colours on the screen against the picture in
`res/pokemon`; `--sheets` keeps its pictures. Lines that begin "look" are for a
person to judge and fail nothing.

## Writing a check

`tools/oxide/selftest/harness.py` has the pieces and `checks/` has examples:

```python
@check("80", "A trainer's hidden ability: the Eterna building's Snover")
def hidden_ability(t):
    r = t.fight(mew("splash", level=60), [], [1], ai_foe=True,
                trainer="TRAINER_GALACTIC_GRUNT_TEAM_GALACTIC_ETERNA_BUILDING_3F")
    t.said(r, "whipped up a snowstorm!")
```

The third argument is the player's turns, by move slot. The foe repeats its
first move, or plays its own AI with `ai_foe`. An empty foe party takes the
named trainer's real team. Every fight starts from the same point with a fixed
seed, so a failure repeats. A check fails by itself if one of the game's own
assertions fails.

## What to know before trusting a result

- Read the transcript of a failure before calling it a bug. Most first
  failures were mistakes in the check: a foe that fainted, a message worded
  differently, a poison that landed first.
- A Pokemon's own move clears the engine's record of what last hit it. To see
  the AI switch to an absorber, the player must be the slower one.
- An effect with a chance is measured over many hits, and its limits are wide.
- The emulator is DeSmuME, not Ian's melonDS.
- The battles use the plain background, an empty bag and no badges.

`tools/oxide/check_battle_scripts.py` is a separate check that needs no
emulator: it fails when a battle script is too long for its buffer. The gate
runs it at every landing (Ian, 2026-12-25).
