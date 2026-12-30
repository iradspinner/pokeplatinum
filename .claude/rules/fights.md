---
paths:
  - "res/trainers/**"
  - "tools/oxide/balance/**"
  - "docs/oxide/battle-ai/**"
  - "docs/oxide/boss-*.md"
  - "docs/oxide/*-redesign.md"
  - "docs/oxide/*-build.md"
  - "docs/oxide/*-check.md"
  - "docs/oxide/*-split*.md"
  - "docs/oxide/gauntlets.md"
  - "docs/oxide/mandatory-fights.md"
  - "docs/oxide/trainer-scoring-handoff.md"
  - "docs/oxide/simulator-gaps.md"
---
# Rulings on fights, trainers and the scorer

Ian's standing rulings, as they hold today. The full trainer, level-cap and
scorer rulings are in `docs/oxide/rulings-detail.md`: read its "Trainer design"
before designing a team, and "How the fight scorer reads a fight" before
running or changing the scorer.

## Kinds of fight

- **Bosses**: the Frontier Brains, the rivals (Lucas or Dawn, and Barry), the
  Galactic commanders, Cyrus, the gym leaders, the Elite Four and the Champion.
- **Mini-bosses**, where difficulty may spike: Ace Trainers, solo or in a pair,
  the named Galactic officers, and the gauntlet sections.
- **Everything else is an ordinary trainer.** The partner fights of Riley,
  Mira and Buck are not yet placed in a kind. Marley's fight in Victory Road
  and the battle against Riley and Buck at Route 224's tablet are optional
  bosses (Ian, 2026-12-25, `docs/oxide/marley-build.md`). Mira's own four are
  about level with the grunts, 27 to 29, but lead with a Pokemon that does
  little, so that the player does the work on the way out of Wayward Cave
  (Ian, 2026-12-25). The Battle Zone's fights
  are not classed either: map the zone for Ian when its split is worked.

## Designing a team

- Buck's Torkoal, the partner's lead in Stark Mountain's second room, puts every
  fight there in harsh sun, over Ace Trainer Stefan's sandstorm. Leave it as it
  is (Ian, 2026-12-26). Why: Buck's sun is part of his own team, and Stefan's
  fight is optional.
- Difficulty sits at about 6/10 of Platinum Kaizo (estimate). Bosses keep Kaizo's
  structure at reduced lethality. An ordinary trainer carries one idea, is
  genuinely dangerous, and has 3 to 5 Pokemon (estimate), sizes varying: up to 6
  from Gardenia's split on, fewer on Route 202.
- Every team in the finished ROM is set by hand. No trainer keeps default
  moves, so default movesets carry no weight in any argument.
- Every enemy Pokemon holds its own item and has its own nature, with no
  repeats in a team. Ordinary trainers favour variety over the optimal: less
  common natures, items that are not the textbook pick.
- No one-hit KO move goes on any trainer. Evasion and trapping are rare, except
  that Candice's hail team may stack evasion freely.
- Trade moves (Explosion, Self-Destruct, Destiny Bond): a boss carries at most
  one, and none before Fantina. An ordinary trainer carries none before Wake's
  split, one (or a trap) now and then from Wake's, and from Byron's split on more
  freely, other gimmicks included. Ian does not call these forced trades, since a KO
  from outside Custap range, status, Counter and Mirror Coat all play around
  them (player reasoning).
- Choice items are nearly gone from trainers. A Choice-locked boss is weaker in
  play than its score, because the player chooses the lock and switches to
  something immune. Trainers keep their weather.
- Trainers may use TM and tutor moves freely, and late teams any move at all
  (Ian: "basically no holds barred"). Claude drew the line for "late" at Cyrus
  3's split. A move Ian puts on a team that its species cannot have at that level
  goes on the egg list of the line's first stage without asking him. A level-up
  list never moves for it.
- AI flags are chosen on purpose for each team, from what they do
  (`docs/oxide/battle-ai/flags-guide.md`): Check HP against Explosion and
  Self-Destruct, Weather against a lead's weather move, Harassment against a
  status-heavy team, Risky against high-critical-hit moves.
- The AI's mark against Knock Off into a Pokemon that holds nothing is an
  intentional gap (Ian, 2026-12-25): a player may bring no item on purpose to
  turn a matchup round. Never fix it.
- Any boss may carry two or three legendaries (estimate), Ultra Beasts and
  mythicals counted with them. Each is weighed by its base stat total and role like any
  other member.
- The named Galactic fights are mostly anything goes, so long as each is fun
  and thematic.
- (Player reasoning) Ian plans a boss by baiting matchups in the order he wants. A lead may be
  wholly countered by one Pokemon or type when that answer draws in a member
  that beats it with a setup move, since the player's switch hands it a free
  turn.
- A team's mix of types and covers is judged member by member, with no hard
  rules unless Ian asks for one.

- **A boss starts from its crux** (Ian, 2026-12-25): the one to three problems
  the player has to solve, with the six built backwards from them and not from a
  theme. Bring Ian two or three directions to pick from before any full team.
- **On a boss team with a type, a Pokemon of another type carries a move of the
  boss's type** (Ian, 2026-12-25). Tell him if that is unworkable.
- **The ace stands in the sixth slot on every boss team** (Ian, 2026-12-25, a
  rule of thumb so the docs line up). It is the boss's iconic Pokemon, need not
  be the crux, and need not come out last. In the League each member has a cap of
  their own, 72 for Aaron, 73 for Bertha, 74 for Flint, 75 for Lucian and 78 for
  Cynthia, and only the ace is at it. Vary the other levels on purpose, and never
  default to all of them one below the ace.
- A boss is redesigned in stages, each shown to Ian before the next: the
  evidence, the diagnosis, candidates from the whole Pokedex, the sets, the
  checks. From Candice on, build it too hard and soften it after the playtest.
- A team Ian designed or has seen changes only through a question to him.
- **Kaizo data is translated twice**: into the modern moves, abilities and items
  Kaizo would have used, and down to Oxide's easier difficulty. A brief that
  hands over Kaizo data names both, with a check for the first. Why: copied teams
  were once scaled down and kept Generation 4's moves.
- A team report shows every Pokemon's level, item, ability, nature and four
  moves. A check page lists each box's catches and the six that played.
- The restaurant holds six late optional doubles, the five meals (of which a run
  gets one) and the chef's special (`docs/oxide/restaurant.md`).

## Counting and placing fights

- A split carries 10 to 15 (estimate) mandatory fights that are not bosses, mini-bosses
  included and gym trainers left out (Byron's long split about 20, and Gardenia's
  16 with Ian's yes of 2026-12-24, `docs/oxide/unused-pokemon.md`). A majority
  of the game's trainers should be mandatory.
- Two trainers fought together in one double count as one fight. A trainer who
  turns, spins or walks counts as optional and may be harder than normal. Lake
  Verity's grunts 3 and 4 count as mandatory by Ian's honour rule, though Surf
  can pass them.
- An optional trainer who holds a reward is never made mandatory. After moving
  a trainer, check that no new pair has formed.
- Two trainers the player fights alone together field six Pokemon between them
  at most, barring Ian's explicit permission.
- **Attrition lives in gauntlets.** The Pocket PC heals and works everywhere
  else, so a proposal that rests on route attrition belongs in a gauntlet. A
  gauntlet is 2 to 5 mandatory trainers (estimate) on the easier side of average,
  counted without optional ones. Bag items may heal between its fights; the danger is
  deaths snowballing. Bosses and the named Galactic officers stay outside, with
  gauntlets leading up to them. The one exception is the League (Ian,
  2026-12-22): one six for the Elite Four and Cynthia, fixed at Aaron's door,
  healed only from the player's bag, so its teams are softer than they would
  be with the box open.
- Only the way back out of a gauntlet is blocked, by a one-way ledge at the
  entrance where the map allows, so the player cannot retreat to heal but may
  push on past a trainer. While a section is open the Pocket PC, the Escape
  Rope and Dig refuse.

## Levels

- Level caps are soft. Experience and Rare Candies pass the cap, and the
  player's honour keeps an over-cap Pokemon out of fights: it may finish the
  fight it went over in, then is boxed until a later cap covers it, and inside
  a gauntlet section it sits out the rest. The OxiDex flags over-cap party
  members, the game shows nothing, and the Day Care is not considered.
- Leaders, rivals, Cyrus and the League keep their aces at the cap, and each
  League member's cap is their own (above). Officers and other mini-bosses sit a
  few levels under it, about 2 to 4 (estimate), unless they have an honour cap of
  their own, in which case the ace sits at that.
- Ordinary trainers climb in level through a split, never reaching the cap and
  very rarely one under it (estimate), with harder sets at lower levels, split by split as
  each is worked. Once Ian approves the scorer's method, the box for a
  mid-split ordinary fight rides the line of the cap less the split's
  experience still to come.

## What a whole run should cost

- (Estimate) A good first run loses about 50 Pokemon by the credits, about 40 to
  bosses and 10 to ordinary trainers, and a careful player's run reaches the
  credits about one time in four (Ian, 2026-12-23). Losses rise toward the
  Galactic fights. These are his feel before the alpha, not final answers (Ian,
  2026-12-26). How the run feels to him settles them.
- (Player reasoning) A death in the League costs a player nothing that matters
  if the League is won, since the game ends there. So a League fight is judged by
  whether it is won, and its deaths stay out of the count above (Ian, 2026-12-24
  and 26).

## Checking a fight

- Check a team change by the speed tiers against the boxes' likely answers, the
  matchup screen, and the probe that the trainer AI uses each move. Ian's
  judgement decides. These checks underrate status and stall teams in long
  fights, so give those a margin, or a spot check when a box looks thin.
- The fast search of 2026-12-24 reads a boss in about a minute on his PC, and
  the whole game in about 39 minutes. So each landing that can change a fight gets a
  quick re-read of every boss with the same sixes, and the night after one the
  whole game is read with new ones (Ian, 2026-12-24; both paused until his alpha
  run ends, standing rulings). Any other fight is read
  only when he names it, or when it looks clearly off or trivial (under about one
  faint a fight). A reading is also a backup when a fight feels too hard in his
  testing, to show a line he is missing, and after a fight to show what the line
  could have been.
- The scorer's job is to order every fight by difficulty, and close enough is
  good enough while the order is broadly right. A fight is judged on win rate,
  average faints and clean rate together, win rate first. Its one difficulty
  number is average faints plus 40 times its losing rate.
- Fights are played at the game's real odds, beside a very unlucky stress test.
  A boss gets a six the scorer chooses over a spread of goal 3's boxes.
- **A number meant to show how a fight goes for Ian uses a six picked for that
  fight**, ordinary trainers included, never a random one (Ian, 2026-12-27).
  Why: "I play nothing here blind." He knows every team, item, move and AI flag
  and plans each fight, so a random six reads far harder than the fight will be
  for him. Older readings of ordinary trainers, the drafts of the double
  battles, and the OxiDex's difficulty scores until they are redone (tracker,
  Scheduled) rest on random sixes. A random six stays only for a player who
  isn't Ian, as in the teaching fights.
- **Every simulated number says how its six was picked** (random, picked, or
  picked and practised) and what the player knew, wherever it is written (Ian,
  2026-12-27). The nightly ruling check looks for it. Why: random sixes were
  copied for three months because no number said how it was made.
- (Estimate) For a perfect player: an ordinary trainer won cleanly 80 to 85
  percent of the time (his later figure of 10 deaths a run is easier, about one
  Pokemon lost in twelve such fights); no boss above 95 percent won, the hardest
  near 80. The Galactic officers may near 100 while their death rate is not
  trivial, and none reads harder than its commander, Hesperid likely excepted. These no
  longer gate a fight: the scorer knows the AI exactly and plays the best six,
  so it is a ceiling. A boss need only be clearly harder than before, and the
  playtest decides.
- The three boxes are runs picked to stand for the average one, and they lose
  Pokemon as the run goes on, 47 by the League (Ian, 2026-12-25). Half of a
  split's deaths come from its best sixes for the bosses and half from anyone
  alive, each in one of the split's fights, with the comeback spins (Ian,
  2026-12-29). Look again at who falls once his alpha run shows who did. Pick
  the runs again only on purpose, since it moves every number to a new scale.
- Rank fights by the average over all three boxes, never by one box. Never call
  a member the weakest by its knockouts alone: laying hazards, trading itself
  and making the player miss are jobs too.
- A gauntlet section is read with one six. HP and status are restored between
  its fights and PP is not, a fainted member stays out, and a faint weighs
  double.
- **The League is scored as one thing** (Ian, 2026-12-24): the odds of beating
  the Elite Four and Cynthia with the same six, never one of the five alone.
  Between the fights the player may heal, restore PP from the run's limited
  Ethers and Elixirs, spend a TM to write over a move, change who leads and
  change held items. Nothing comes out of the PC, and a fainted Pokemon stays
  fainted. A Pokemon may walk in already poisoned or burned on purpose, for Guts
  and the like, and a six for the League is looked for with that in mind. One
  member's reading may well look easy, since an early death is a near-certain
  loss later (player reasoning): never hold it against a fight like Cyrus 3. Leppa Berries wait for
  the later look at berries.
- When Ian corrects a fact a tool gets wrong, fix the tool, with a test that
  fails first, and log it in the findings log.
- The scorer's good play must arise from search over the real simulator, never
  from named rules.

## Changing the simulator, its AI or the scorer

`fightsim.py`, `fightai.py`, `perfectline.py` and the `pl*.py` modules change
only with Ian's approval of each fix, and a scorer gap is fixed only when it
would change a decision. Ian has approved every fix the verified gaps list
(`docs/oxide/simulator-gaps.md`) names, except the Z-moves and Max moves, which
were added by accident: they are not fixed, no player or trainer gets them, and
they are to be removed. Each fix matches Oxide's engine, gets a test that fails
before it, and lands with `merge-branch.sh`.
