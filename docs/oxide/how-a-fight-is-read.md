# How the scorer reads a fight (2026-10-03)

This is the scoring track's plain account of what a reading is, for anyone
who uses the numbers without the machinery: the Kaizo study, the balance
passes, Ian. The detail and the measurements behind each choice are in
[the scoring handoff](trainer-scoring-handoff.md).

**The battle.** Each fight is played out in a simulator of Oxide's battle
engine. The trainer's side is played by a port of the game's own battle AI,
routine by routine from the decomp, with a test for each; where the AI's
scores tie, it picks at random, as the game does. Damage comes from the
damage calculator with Oxide's move numbers. Every chance (a crit, a
secondary status, a miss, a full paralysis) is rolled at the game's real
odds. The player uses no items in battle. Held items come from what the run
can have by then: a type booster for a member's main attack, then Leftovers
or a Sitrus Berry while copies last.

**The player.** Each turn the scorer looks at every option it has (each
move, each switch). For each, it plays the turn against every pick the
trainer's AI could make, weighted by how likely the AI is to make it, and
against the turn's dice. Then it plays each resulting position on to the
end many times with a simple stand-in player (knock out what it can, switch
once into a matchup it wins, otherwise attack with its strongest move), 64
play-outs per option and trainer pick, and counts how those end. It chooses
the option with the lowest chance of losing the fight, counting chances
within five points as equal; among those, the fewest Pokemon fainting;
among those, the best position. Nothing tells it to stall, bait or pivot;
those plays come out of this look-ahead on their own, and the three-gym
run's planning ideas are the test of whether they do.

**The six.** An ordinary trainer is read blind: each of its simulated fights
draws its own six at random from the stronger half of a realistic box,
never a member held below the cap (Ian, 2026-10-04). The stronger half is
judged without the trainer in view, by how each member fares on paper
against the split's other ordinary trainers with its own moves, so the
player brings the Pokemon it relies on that split, not a six chosen for
this fight. For a
boss the scorer picks its own six and moves from the box. It first scores
every possible six on paper (who knocks out whom, in how many hits, who
moves first), choosing each member's four moves for this fight. A fast,
rough learned judge then races the promising sixes against each other. The
best three are read properly by the scorer above, and the best of those is
improved: the enemies that made it lose Pokemon point to the box members
that answer them, and sixes built with those are read too. The best six by
wins, then faints, is the boss's six.

**Safe switch-ins, moves and leads** (Ian, 2026-12-23, after his own sixes were
set beside the scorer's). The scoring on paper now asks two questions of each
member against each enemy: who wins starting level, and who still wins after
switching into the enemy's best hit. Half a six's paper score is each answer.
In a permanent Trick Room it lets the slower side move first. The best two
sixes can then be tuned by playing (`plgoal3 --tune`, off unless asked for). Each member leads a few fights, and another lead
takes over only if it does clearly better. At positions from real fights, every
useful move a member could know is tried beside its four. A new move has to be
worth more on fights that had no say in choosing it, and then win more on fresh
ones. No rule says to heal or to lead with anything.

**The planning count.** For each of a boss's Pokemon, it is the share of a
box that can switch into its best hit and still beat it one on one,
healing allowed. A few percent means the player has to plan the fight around
that Pokemon. It plays no fight, so it is a guide to where the planning is, not
to how often the fight is won. The boxes are ones the scorer rolls for itself,
never the player's save. It is for rating bosses, so nothing a player opens
shows it (Ian, 2026-12-24): `plplanning.py --rank` in `tools/oxide/balance/`
lists the bosses, hardest to plan first.

**The box.** Since 2026-10-15 each box is one run through the game, each
capture area rolled once at the run's first visit. A boss's box also offers
each pre-evolution held back wherever holding it reaches a move sooner than
its evolution does, or one its evolution never gets, and a catch's versions
share one place in a six. Since 2026-10-21 each finalist is also played with
every held version of its members, keeping whichever wins more. Since
2026-12-22 a line also evolves by the stones and held items the run can have by
the fight's split, and its moves include the TMs, HMs and tutors in reach
(Ian). An item that only a wild Pokemon might hold does not count, since it is
luck (Ian, 2026-12-24): a Metal Coat, a Moon Stone or a Dragon Scale is
Byron's. Most TMs exist once, so a six never uses more copies than there are: a
member that would need a TM another has taken plays a version without it. Each
fight is read as though the run had saved its stones and TMs for it. The rules are
in the standing rulings, and the machinery in `plgoal3.py` and `plteam.py`.

**The reading.** A fight is read on 100 simulated fights: 75 at real odds and
25 very unlucky, where every crit and status check rolls twice and keeps
the result worse for the player. It gives three numbers: the win rate (won
at all), the average number of the player's Pokemon that faint, and the
clean rate (won with none fainting). Fights are ranked by the win rate
first and faints second; the clean rate is reported, not ranked on. One
fight in 25 moves a rate by four points, so differences of a few points
between readings are noise.

**What the numbers look like.** Readings on the simulator of 2026-10-03,
real odds, with the six the scorer chose (before the Roark and Gardenia
redesigns and every simulator fix since, so they show the scale of the
numbers, not today's fights):

| Fight | Won | Faints |
|---|---|---|
| Barry 2, cap 11 | 100% | 0.00 |
| Roark, cap 16 | 100% | 0.05 |
| Mars 1, cap 19 | 100% | 0.16 |
| Gardenia, cap 26 | 97% | 1.07 |
| Jupiter 1, cap 27 | 100% | 0.19 |
| Lucas and Dawn 2, cap 30 | 100% | 0.00 |
| Fantina, cap 33 | 91% | 3.04 |

Kaizo's own bosses of the same splits, read on the same boxes, are won 0 to
81% of the time (Barry 2 0%, Roark 81%, Gardenia 24%, Jupiter 80%,
Fantina 40%).

**The fast search, built beside it and switched off.** Ian approved it on
2026-12-24, and nothing uses it until he has seen about ten bosses read both
ways. `plgoal3 --fast` turns it on for a run; its numbers are on their own
scale, so the difficulty store refuses them. The battle, the boxes and the
100 fights are the same. What changes is the player and how the six is chosen:

- The player looks 16 times ahead at each decision, one or more turns deep,
  and asks a small network how good each position is instead of playing it to
  the end. It remembers every position it has met, so later fights on the same
  six start from what earlier ones found. A fight takes a few hundredths of a
  second of one core, against one to five minutes.
- One network, taught on fifteen other bosses, can play any six at once. It
  sorts candidates. Before a number is written, the player practises the
  chosen six for about 500 fights, some 20 seconds of one core, and learns
  that fight's own network.
- The race starts from the same paper screen, then breeds the winning sixes by
  swapping one member at a time.
- Moves, held items and the lead are chosen by play. At positions the six
  really reaches, each move a member could know is tried for a turn, and the
  promising sets play whole fights against the set as it stands. A change
  stays only if it wins more on dice that had no say in choosing it.
- Each single-use TM the six spends gets a price: how much worse the fight
  goes without it.
- The trained player is saved with its six, so after a change to the game the
  same six is read again in seconds, by the same player on the same dice.

`plreread` does that for the whole game: `--was` names the run to set against,
`--run` the new one. It builds each box as the game now stands, finds the same
six in it and has the same player play the same dice. A boss whose 100 fights
all come out as they did was not reached by the change, and keeps its number.
A boss with even one fight different practises again before its number is
written, because a player trained on the old fight makes any change look
harder than it is. The table gives each boss before and after, and says
whether the move is more than chance. It keeps the six, so it names any that
lost a member, a move or an item, which want a new pick.

It plays in C. Each run writes the simulator, the trainer AI and the search as
C from the scorer's own Python (`tools/oxide/balance/simc`), compiles them the
first time they come out different, in about a minute, and plays every fight
there. The Python stays the one source: a change to the engine or the AI is
made in `fightsim.py` or `fightai.py` as ever, and the next run picks it up.
`test_plengine` plays random sides, with abilities, items and moves from the
whole game, turn by turn in both and compares the whole state and the dice. If
a change uses something of Python's the writer does not know, the run stops
and names the line; `--python` plays it in Python meanwhile, about fifteen
times slower, as does a machine without `gcc`.

Two things to know when reading its numbers. Practice comes out a few points
better or worse each time, so each finalist practises twice and the better run
counts. And practice learns slightly differently on different processors, so
both halves of a before-and-after comparison run on the same machine.

**What it does not yet model.** Double and tag battles, which no reading
reads until a doubles planner is built. Every other gap `simulator-gaps.md`
listed is fixed, or left as it is by Ian's choice. The learned judge misreads
hard fights badly, so it only shortlists; every number above comes from the
full scorer.
