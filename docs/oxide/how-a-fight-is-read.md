# How the scorer reads a fight (2026-12-24)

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
odds. The player uses no items in battle. Its Pokemon hold what the run can have
by then. A six starts with a type booster for a member's main attack, then
Leftovers or a Sitrus Berry while copies last, and the tuning tries every other
held item and Berry on it (Ian, 2026-12-29: "All held items and Berries"). One that
is used up comes back after the battle, as in the game. The Destiny Knot, Leppa
Berry, Mental Herb and Ring Target are left out, because the simulator plays none
of them.

**The player.** Since 2026-12-24 a boss is read by the fast search (Ian:
"switch over and land it", after ten bosses read both ways: 96.9% won against
the old search's 95.3 on average, the same two hardest, in a small part of the
time). At each decision its player looks 16 times ahead while it picks and
practises, and 160 times for the number itself, one or more turns deep each. It
asks a small network how good each position is instead of playing it to the
end. On the 132 boss readings of 2026-12-24, looking 160 times cut the lost
fights from 1.1% to 0.4%, and 400 cut no more. It remembers every position it
has met, so later fights on the same six start from what earlier ones found. A
win is worth most, less a little for each faint, and a loss next to nothing.
Nothing tells it to stall, bait or pivot; those plays come out of the look-
ahead on their own.

One network, taught on fifteen other bosses, can play any six at once, and it
sorts the candidates. It rates closely matched sixes about level, so the last
word on a six comes from practice: up to 24 sixes practise once, the best six of
them twice and the best three eight times, about 580 fights at a time. Each
practice learns that fight's own network. Since the change of 2026-12-30 (Ian;
[the study](https://claude.ai/artifact/B7kSD1sX487YpsW43b9knZ)) the ready-made
player plays the first 96 of those fights and the new network learns from them.
Until then a practice began from nothing: on a hard Saturn 2 box one practice
won 34 to 96 percent of its fights by luck, and with the head start 83 to 97.
The best four of the eight are joined into one player, which judges a position
by the average of their answers: it plays better than most of the four, and
comes out nearly the same each time.

Which sixes practise on is decided by 192 quick fights after each practice, and
there a lost fight counts as ten Pokemon lost, where the finished player's
counts as forty. Most of the fights a player loses after one practice are its
own mistakes, and they hide what the six costs in the fights it wins. On a box
of Gardenia's the win-first count after one practice foretold the finished
player 0.1 of 1, and this one 0.4 to 0.7. The finished players are told apart by
wins first.

**The six.** Every fight is to be read with a six picked for it, ordinary
trainers included, because Ian plans each one (Ian, 2026-12-27). The tool does
that for bosses only so far. For an ordinary trainer it still draws a random
six for each simulated fight from the stronger half of the box, the rule from
2026-10-04 until then, so don't read one until that is changed (tracker,
Scheduled). For a boss the scorer picks its own six and moves from the box:

- It first scores every possible six on paper: who knocks out whom, in how
  many hits, who moves first, and who still wins after switching into the
  enemy's best hit (Ian, 2026-12-23, after his own sixes were set beside the
  scorer's). In a permanent Trick Room the slower side moves first.
- The best twenty on paper race: they play a few fights each and the weak half
  drops out. Ten rounds of new sixes follow. What every six so
  far won says what each Pokemon adds to a six, so half of a round's sixes are
  those that look best together, and half are a strong six with one member
  swapped.
- The last whole reading's six stands beside the new ones with the player that
  practised it, and only a player that does better takes its place. Nothing
  short of practice shows how good a six is, so a good one is kept once found.
- A six binds its catches for the bosses after it: a Pokemon it evolved stays
  evolved. So a box offers nothing that would cost a later boss the six the last
  reading has for it, and offers that six even where no rule above brings one of
  its members. The price is that a better six is passed over where it would take
  from a later one.
- Moves, held items and the lead are chosen by play, for all eight sixes the
  race ends with. Until 2026-12-30 only the best two were tuned, but tuning adds
  more than what set the eight apart, so better sixes were left behind. A tuned
  six goes on only if it beats the one it came from on 96 new fights, since a
  tuning harms a good six about as often as it helps. At positions the six
  really reaches, each move a member could know is tried for a turn, and the
  promising sets play whole fights against the set as it stands. A change stays
  only if it wins more on dice that had no say in choosing it. No rule says to
  heal or to lead with anything.
- Held items are weighed all at once, since a run has up to 130 kinds. In 24 of
  the six's own fights, each turn is played once more for every item the Pokemon
  out could hold, and the position it leaves is compared with the same turn holding
  nothing. Those worths add up over the fight, and the six take the items that come
  to the most together, one of each unless the run has more. The new items stay
  unless 48 whole fights say they cost more than the turns promise. On five of six
  bosses tried this ordered the items about as well as 48 fights with each one do;
  in the sixth, an easy fight, no item mattered.
- The eight tuned sixes practise once each. Where the best of them still loses
  more than 0.4 Pokemon a fight, every other catch in the box is tried in every
  seat of the best two, the other five keeping the moves and items that worked.
  Each member also tries the moves that another tuned six gave it, because one
  tuning finds a good set that the next one misses. The best eight of all these
  practise once as well, two of them tuned first, and this runs twice.
- Where the practised player still loses more than a quarter of a Pokemon, its
  six goes back to the tuning (Ian's idea, 2026-12-30). This time the practised
  player plays the fights that choose the moves, items and lead, and the new six
  is practised and stays only if it does better.
- Each single-use TM the six spends gets a price: how much worse the fight goes
  without it.

**The planning count.** For each of a boss's Pokemon, it is the share of a
box that can switch into its best hit and still beat it one on one,
healing allowed. A few percent means the player has to plan the fight around
that Pokemon. It plays no fight, so it is a guide to where the planning is, not
to how often the fight is won. The boxes are ones the scorer rolls for itself,
never the player's save. It is for rating bosses, so nothing a player opens
shows it (Ian, 2026-12-24): `plplanning.py --rank` in `tools/oxide/balance/`
lists the bosses, hardest to plan first.

**The box.** Each box is one run through the game, each capture area rolled
once, as soon as anything there can be caught (Ian, 2026-10-15). `plrun.py`
rolls the runs (Ian, 2026-12-25; [the study](https://claude.ai/artifact/FSzCneGsv4QuFydZgWshKv)):

- Each place has its own dice, so a change to one table moves the catches
  there and little else.
- At half the places the player takes what comes, the grass before a rod. At
  the other half it plans: it takes the table, hour or repel that adds most to
  its answers for this split's bosses and the next two. Each run also has
  tastes of its own.
- Pokemon die, 47 by the League, near Ian's target of 50 by the credits, a
  set number a split. Since 2026-12-29 (Ian;
  [the study](https://claude.ai/artifact/6teiXmykgp9yhvkm7vSND7)) half of a
  split's deaths take a Pokemon the player would bring to its bosses, by how
  often each is in a good six on paper, and half take anyone alive. Each death
  happens in one of the split's required fights, a boss taking ten times what
  another trainer does, and the Pokemon is gone from the next fight on.
- The third, the eighth and the fifteenth death each buy a comeback spin
  (`comeback-spin.md`), whose Pokemon comes from the place of one that fell and
  goes by that place's name, "Route 205, comeback spin 2".
- Every catch has a nature and six IVs of its own, rolled as the game rolls them
  and kept for the run (Ian, 2026-12-30: "Yes, roll them";
  [the study](https://claude.ai/artifact/2tJSe1LccRW7gjjEdvqtaB)). The starter,
  the eggs, the fossils and the plain gifts roll too, because the game rolls them.
  The five trades and the day care's Floette have what the game sets. Mints and
  Bottle Caps are not counted. Until then every one was neutral with IVs of 15.
- The three runs read are picked out of 5,000 to sit together as close to the
  average run as three can, at every boss. Each run's natures and IVs are picked
  the same way, out of 300 sets.

`run_plan.json` keeps the picked runs, their rolls and what the player knows of the bosses,
so both stay put when a team or a table changes and a before and after are on
the same boxes. After a big change to the encounters or the teams,
`python3 -m tools.oxide.balance.plrun --check` says how far the three have
drifted, and `--survey --pick` starts again (half an hour, most of it the
natures and IVs), which puts every reading on a new scale. `--count 5` picks five. The scale moved on 2026-12-25,
with these runs, on 2026-12-29, with who falls and when, and on 2026-12-30, with the
natures and IVs: no reading from before any of them can be set beside a later one.
`OXIDE_NO_DEATHS=1` in front of a command reads with every catch alive and no
spins, `OXIDE_NO_ROLLS=1` with every Pokemon neutral and its IVs 15.

A boss's box also offers
each pre-evolution held back wherever holding it reaches a move sooner than
its evolution does, or one its evolution never gets, and a catch's versions
share one place in a six. Since
2026-12-22 a line also evolves by the stones and held items the run can have by
the fight's split, and its moves include the TMs, HMs and tutors in reach
(Ian). An item that only a wild Pokemon might hold does not count, since it is
luck (Ian, 2026-12-24): a Metal Coat or a Dragon Scale is Byron's, and the
Moon Stone Fantina's. Most TMs exist once, so a six never uses more copies than there are: a
member that would need a TM another has taken plays a version without it. A
tutor teaches each of its moves once a run, so since 2026-12-28 (Ian, on a
card) a tutor's move belongs to the first catch a boss's six taught it to, and
no other catch has it in that run. Stones and TMs are still counted within one
fight, as though the run had saved them for it, and so are moves: any level-up
move learned since the catch is free, as though the player had kept the right
ones. Ian left it so on 2026-12-29 ("Leave moves free"), after it was measured:
with each Pokemon keeping the moves of its last fight and paying a Heart Scale
for an older one, a player who plans the run loses about 0.06 more Pokemon a
fight, so a reading is that much too easy on average, and one boss can be
further off (findings log, 2026-12-28). One move is left out:
Shift Gear on Metagross, which Ian doesn't teach in his alpha run (his card of
2026-12-29) and which the first patch after it takes away (`NOT_TAUGHT` in
`plgoal3.py`).

Since 2026-12-25 each catch has one of its two regular abilities at random,
rolled once a run and kept as it evolves, as in the game (Ian). A run has one
Ability Capsule from Wake's split, two from Galactic HQ and three from Barry 6
on, and each swaps one Pokemon's ability for good. They are counted over the
whole run since 2026-12-28: a Pokemon swapped for one boss keeps the new ability
for the later ones, and its Capsule is gone. Before that every fight had the
whole number again. When a reading starts from an earlier one, it keeps the
Capsules and the tutors' moves that the later bosses' sixes need. The tuning
tries each member with its other ability in play, since what most abilities are
worth does not show in a damage table. The one Ability Patch is not counted, so
a hidden ability is never in a box. Numbers from before that day are on boxes
where every Pokemon had its first ability; `OXIDE_FIRST_ABILITIES=1` in front of
a command reads on those. The rules are
in the standing rulings, and the machinery in `plgoal3.py` and `plteam.py`.

**The reading.** A fight is read on 100 simulated fights: 75 at real odds and
25 very unlucky, where every crit and status check rolls twice and keeps
the result worse for the player. It gives three numbers: the win rate (won
at all), the average number of the player's Pokemon that faint, and the
clean rate (won with none fainting). Fights are ranked by the win rate
first and faints second; the clean rate is reported, not ranked on. One
fight in 25 moves a rate by four points, so differences of a few points
between readings are noise.

**The League.** The Elite Four and Cynthia are one fight with one six (Ian,
2026-12-24), which `plleague.py` reads. Between two doors the living are healed
whole and the fallen stay down. PP comes back only from the run's 18 Ethers and
Elixirs. Held items and the lead may change, and a single-use TM may be written
over a move, which is then gone. A member may walk in already poisoned or burned,
which the picker tries for Guts, Poison Heal and the like and for anyone with
Facade. Held items come back after each fight, Berries too, and the Leppa Berry is
left as it is until it is looked at.

Winning a door is worth the odds of finishing with whoever is left standing, so
the player spends a Pokemon on Aaron only where that costs Cynthia little. Those
odds are found backwards: Cynthia is practised first, sometimes with members
already down, then Lucian against what his survivors are worth to her, and so on
to the first door. The six is picked by players that have practised all five
fights with it, starting from the sixes each trainer's own reading picked and
changing a member at a time: which change to try next goes by how each member has
done in the sixes tried so far. A box plays 300 whole runs at real odds and 100
very unlucky ones, and besides the runs won it says how many of the five a run
beats on average (`doors`), the better number while few runs are won.

A door is practised with 144 fights a round, three times a single boss's 48: the
members already down make it harder to learn. With 48, the same six won from 2 to
24 percent of runs by the luck of its practice; with 144 it won 45 to 47.

The baseline for the new Elite Four teams is league-try7 (2026-12-25, on the
teams of 00eecfa3a): 39, 74 and 68 percent of runs won on boxes 1 to 3, 60 on
average, about 80 minutes a box on Ian's PC. The readings of 2026-12-24 (18 and
20 percent) used 48 and are too low. Its boxes are the old ones, with first
abilities and no trades. To set the new teams beside it, read them with
`OXIDE_FIRST_ABILITIES=1 OXIDE_NO_TRADES=1` in front, or read the old teams again
on today's boxes.
Start each reading from the sixes of the ones before (`--start RUN,RUN`), since
one search does not always find a box's best. Until it is shown to hold still,
the timed readings leave the League out (`LEAGUE` in `plwatch.py`), and the five
are read one at a time with the other bosses, which shows a change to one of
them but not how hard the League is.

**What the numbers look like.** Readings on the simulator of 2026-10-03,
real odds, with the six the scorer chose (before the Roark and Gardenia
redesigns, every simulator fix since and the new search, so they show the kind
of numbers, not today's fights):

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

**Reading again after a change.** The trained player is saved with its six, so
after a change to the game the same six is read again in seconds, by the same
player on the same dice. `plreread` does that for the whole game: `--was` names
the run to set against, `--run` the new one. It builds each box as the game now stands, finds the same
six in it and has the same player play the same dice. A boss whose 100 fights
all come out as they did was not reached by the change, and keeps its number.
A boss with even one fight different practises again before its number is
written, because a player trained on the old fight makes any change look
harder than it is. The table gives each boss before and after, and says
whether the move is more than chance. It keeps the six, so it names any that
lost a member, a move or an item, which want a new pick.

Both kinds follow the landings by themselves (Ian, 2026-12-24; `plwatch.py`). Once
a landing that can change a fight is pushed, `merge-branch.sh` starts the quick
one, and the landing's report says which bosses moved. The night after, at half
past two by the PC's clock, a timer searches every box again, starting from the
last whole reading's sixes (`plgoal3 --start`), and leaves the numbers on a
branch for the next landing. Beside each boss's share won and Pokemon lost, the table
has its swing (the standard deviation of the Pokemon lost, a lost fight counting
as six) and its bad day (the average of the worst tenth of fights), so a change
that makes a fight less predictable shows even where the average stays put (Ian,
2026-12-27). A boss's number then moves only if the fight
changed or a better six turned up. A landing that cannot
reach a fight sets off neither, and a reading that prints nothing for 90 minutes
is taken for stuck and stopped.

Both are paused until Ian's alpha run ends (Ian, 2026-12-27), once one whole
reading has checked the scorer fixes he approved that day. On his PC the pause is
the timer switched off (`systemctl --user disable --now oxide-reading.timer`) and
a file, `~/oxide-trials/goal3/paused`, whose first line says why and which
`merge-branch.sh` looks for. The tracker's Scheduled list says when to end it.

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

Practice learns slightly differently on different processors, so both halves of
a before-and-after comparison run on the same machine.

**The old search** stays behind `plgoal3 --old`, to compare with. Its player
weighed each option by playing the rest of the fight out 64 times with a
simple stand-in, for one to five minutes of a core a fight, so a boss took one
to two hours a box. Its numbers are on another scale: a run holds one search's
readings only, and the difficulty store takes none of the old one's. An
ordinary trainer's reading with random sixes still uses that player.

**What it does not yet model.** Double and tag battles, which no reading
reads until a doubles planner is built. Every other gap `simulator-gaps.md`
listed is fixed, or left as it is by Ian's choice.
