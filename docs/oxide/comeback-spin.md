# The comeback spin

Ian, 2026-12-23: in a hardcore nuzlocke, early deaths and bad encounter luck
snowball, so a hurt run gets reset. The spin gives a reason to play it out: the
fallen buy a new Pokemon, drawn from the places the fallen came from. Ian wants
it tested in the alpha, so its numbers are first guesses.

## How it plays

1. Every Pokemon that falls in battle counts, whatever its worth. A second
   catch does not count, since the rules never let it fight.
2. The first spin costs 3 deaths, the second 5 more and the third 7 more. There
   are three in a run.
3. **Felicity at Jubilife TV's lottery corner** has the spin from the first
   split, and so does **an old machine in Veilstone's Game Corner**, by the
   slot machines and before Dahlia. Both stay open for the whole run. A run
   with no deaths finds the machine dark and hears nothing of it from Felicity.
4. Each fallen Pokemon sets one reel, which holds the wild Pokemon of the place
   it was caught, at that place's own odds and levels.
5. Used at once, a spin turns one reel. Each Gym Badge won while holding it
   lights another, up to three. The player keeps one result.
6. The prize takes over the fallen one's place, so a place has one living
   Pokemon and stays used. If the prize falls too, it can set a reel again.
7. A fallen starter's reel holds Route 201's Pokemon, and its prize takes the
   starter's own slot, not Route 201's.

A reel never holds a family the player owns, has lost or has ever caught, and
never a Ghost (Ian, 2026-12-23: any guaranteed Ghost is dangerous). No wild
table has a legendary, or a line that a gift or a trade always gives, and
`nuzlocke_tables.py` stops if one gets in. A place with nothing left to give is
passed over for the next fallen Pokemon.

Losing a weak Pokemon on purpose buys only another draw from the place it came
from, minus everything already seen there. That is what answers Ian's worry
about players giving up their duds for a better prize.

The spin belongs to the nuzlocke rules
([nuzlocke-rules.md](nuzlocke-rules.md)): with the rules off, nobody offers it.
Deaths still count, so turning them on later shows a true number.

## Details that decide a case

- **Resets change nothing.** The order of the reels and each result, its nature
  and gender included, come from the trainer's ID, the spin and the place. What
  does change a result is the box (a family now owned), the split reached, and
  the time of day, as in the grass itself.
- **Which parts of a place count.** Only the wild tables whose split the player
  has reached. A place with no grass uses the rods and Surf, each from the split
  that gives it.
- **Deaths while a spin is held** count towards the next one.
- **A full party** keeps the spin until there is room.
- **A released Pokemon** still counts, and its place can still set a reel once
  the fallen in the party and boxes have set theirs. The Day Care is not
  looked at, so a place whose living catch is there while a released one is
  being replaced can be offered by mistake.
- **An older save** is owed for the Pokemon it already has marked as fallen.

## Where it lives

`src/nuzlocke_spin.c` has the rules and the prices, `src/scrcmd_nuzlocke_spin.c`
the four script commands, and `Common_NuzlockeSpin` in `scripts_common.s` the
scene both counters share. Its words are in `res/text/poketch_nuzlocke.json`,
with each counter's own lines in its map's text. The table of wild tables by
place and split, `include/data/nuzlocke_spin_tables.h`, is written by
`tools/oxide/nuzlocke_tables.py`: run it again after changing the encounter
tool's places or splits. `tools/oxide/test_nuzlocke.py` runs the real C code
against the rules above. The save keeps one variable
([save-layout.md](save-layout.md)). The prize's met location is the place it
took over, so the OxiDex lists it there with no change of its own.
