# The nuzlocke rules inside the game

Ian, 2026-12-23: a newcomer should be able to follow the rule set from the
game alone. The game shows the rules' state and enforces nothing ("Show
only"): no catch is blocked, nothing is added to battles, and a player who
says no sees none of it.

## What the player sees

- **On Route 202**, whoever gives the first Poke Balls explains the rules and
  asks whether to follow them. The PC's Misc. menu can turn them on or off
  later, and has the rules to read again.
- **The place banner** says "open" or "used" after the name ("Route 202: open"), on every map that
  has a catch.
- **A fallen Pokemon** says FNT in the party and the summary even once healed,
  its memo says "Fallen: can't battle", and in the boxes it is see-through with
  its name in red.
- **A second catch** says so on the last line of its memo. A shiny one says
  "Trophy: can't battle".
- **The Nuzlocke app** on the Poketch: the first page has the encounter where
  the player stands, the level cap now and the next one, each with its fight,
  and the counts of the fallen and of second catches. The pages after it list
  the places reached so far, each with its catch. "+1" after a name is one
  second catch from that place. Touch the right half for the next page, the
  left half for the one before.

## The rules, as the game counts them

1. Counting starts when the first Poke Balls are given on Route 202. It runs
   whether or not the rules are shown, so turning them on later shows a true
   record.
2. A place is a location name, with two exceptions: Mt. Coronet is five places,
   and the ruins of the three Regis belong to the place the encounter tool
   gives them. There are 84. Shaymin, who joins on Route 224, counts for
   Flower Paradise, so it doesn't use up the route's catch (2026-12-25).
3. Any catch, gift, fossil or trade uses the place where the player gets it. If
   the place was used already, the Pokemon is a second catch.
4. A wild battle that ends without a catch uses the place, if any Pokemon in it
   was of a family the player does not own. The party and the boxes count, the
   dead included; eggs do not.
5. An egg uses the place where it hatches, except Manaphy's, which is always the
   Pokemon Mansion's catch (Ian, 2026-10-31).
6. A Pokemon at 0 HP when a battle ends has fallen. The first battle with Barry,
   link battles and the Battle Frontier do not count.
7. A shiny can always be caught and kept. It is a trophy, and can't battle,
   unless it was the place's encounter (Ian, 2026-12-23).
8. The caps are each split's cap and the mini-bosses' honour caps
   (`tools/oxide/balance/fights.json`), and count at the start of the fight.

9. Three deaths buy the first comeback spin, whose prize takes over the place of
   a fallen Pokemon ([comeback-spin.md](comeback-spin.md)).

Rules 1, 4 and 6 are Claude's reading of the usual rule set, on the page Ian
answered; he has not ruled on them one by one.

## What it cannot see

- A Pokemon that faints and is revived in the same battle is not marked.
- A Pokemon released is gone from the counts.
- A save from before this change has no record of deaths. When the rules are
  turned on, its Pokemon use the places they were met in, except in Mt.
  Coronet, whose five places share a name. None of them is called a second
  catch, since nobody can say which of two came first.
- The banner and the app judge a place by its first new Pokemon only through
  rule 4. If the player catches a duplicate on purpose, it uses the place.

## Where it lives

`src/nuzlocke.c` has the rules and `include/nuzlocke.h` what the rest of the
game asks it. The places, their numbers, the family fix-ups and the honour caps
are `include/data/nuzlocke_tables.h`, written by
`tools/oxide/nuzlocke_tables.py`: run it again after changing the encounter
tool's places or an honour cap. `tools/oxide/test_nuzlocke.py` runs
`src/nuzlocke.c` against the rules above, and the gate runs both. The app is
`src/applications/poketch/nuzlocke/`, in the overlay of the first unused vanilla
app. All its words are in `res/text/poketch_nuzlocke.json`. What the save keeps
is in [save-layout.md](save-layout.md).
