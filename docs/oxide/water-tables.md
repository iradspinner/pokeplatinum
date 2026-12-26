# The water tables and the town patches

Ian, 2026-12-25: "we've got too many water Pokemon in the game", with 20 water
slots to a place and early water catches steering the later ones. He took both
as one problem, and nothing was off limits but the nuzlocke rules. He picked
this draft from its page (<https://claude.ai/artifact/LqVHgqtJFhTHbvaAsNGggQ>).

## What changed

- **Fifty-one waters have new casts.** Every wild water Pokemon used to be of
  the Water type. Now a sixth of what is met there lives in or beside the water
  and is not, and so do four in five of the rare slots (4% and 1%). A player who
  removes the common lines is led out of Water, where they used to be led to
  Froakie. Rods bring up what comes off the bank, the bottom or the junk; Surf
  meets what flies or drifts. Twinleaf's and Celestic's ponds keep the common
  fish that Roark's answers and Feebas rest on.
- **Four towns that had only water have a patch**, with day and night tables:
  Pastoria (the marsh's edge, levels 29 to 32), the Resort Area (pets and show
  Pokemon, 43 to 46), Sunyshore (Electric types on the beach, 40 to 43) and the
  Pokemon League (46 to 49).
- **Canalave is all paving, so it has a trade.** A sailor on the west quay gives
  a Chatot, Murmur, for a Tentacool. It repeats what Sailor Eldritch's boy says
  in his sleep. Like any trade it spends the city's catch. The game has no
  overworld Chatot, so the bird is heard and not seen. Chatot left the grass on
  Routes 218, 222 and 227 and in Solaceon, by the rule that a traded line stays
  out of the wild.
- **Grimer, Muk and the Dratini line joined the availability list**: Grimer and
  Muk in Fuego Ironworks' water, Dragonair in Sendoff Spring's, a rare catch.

## What it does

3,000 simulated runs each, 83 catches by the League, Water Pokemon among them:

| Player | Before | After |
|---|---:|---:|
| Never steers | 17.8 | 12.4 |
| Steers half the time | 21.4 | 15.4 |
| Always steers | 23.6 | 17.2 |

The box is as strong as before. What bosses rest on held: Barboach by Roark 20%
of runs (22 before), Bibarel 32% (32), Gastrodon by Candice's split 45% (49), Feebas 91%
(97). Froakie fell from 82% of runs to 15%. A half-steering player has a
Dratini line in 3% of runs and one who always steers in 12%.

With best play, over 200 runs, three strong lines come more often now that the
water competes less for their places: Metagross in 30% of boxes (none before,
from Iron Island's grass), Tyranitar in 28% (18) and Mamoswine in 40% (34).
All stay under Ian's bar of even odds for the strongest lines.

## To know before changing a water

- The visitors allowed in each kind of water are the `visitors` in
  `encounters/water-biomes.json`; lint's R19 reads them, and R23 lets them hold
  up to 40% of a table.
- A visitor must know an attack at the lowest level its slot gives. Tangela has
  none before level 19, so it is in no rod slot below that. The check is
  `test_learnrewrite`, which runs only on the PC.
- Pastoria's, the Resort Area's and the League's patches have drawn tall grass
  (Ian, 2026-12-25), Pastoria's cut back the same evening to
  the lawn below the walkway: three rows in sight and a fourth behind the trees. Sunyshore's has none: the grass picture has a lawn behind
  it. To move a drawn patch, see the head of `tools/oxide/mapgrass.py`.
- Sunyshore's beach has a cave floor's tile behaviour, because sand never rolls
  for a wild Pokemon. `SetBackgroundAndTerrain` turns it back into sand for the
  battle. No battle backdrop shows a beach, so it has a route's.
- With a Repel up, Surf can still be made to meet only its 1% slot, which has
  the highest levels, by a lead of the right level. That was so before, and the
  slot is now rarely a Water Pokemon. Rods ignore Repels.
