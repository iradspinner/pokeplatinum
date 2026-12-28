---
name: balance-rules
description: Ian's rulebook for Platinum Oxide's balance passes, in one place that cloud sessions can read: learnsets, later-generation moves, trainer teams, fights and how they are scored, gauntlets, items and their placement, with the pitfalls already met. Use this before proposing or writing any learnset, trainer team, item placement, TM, ability or level-cap change, before scoring or simulating a fight, and before showing Ian any balance proposal, even if the user only says "the learnset pass" or "rebalance this trainer".
---

# The balance rulebook

The rulings themselves live in `.claude/rules/`: read `fights.md` before
trainer, gauntlet, level or scorer work, `moves-and-learnsets.md` before a move
or a list, and `encounters-and-items.md` before an item, a TM or a table.
`docs/oxide/rulings-detail.md` has the longest four in full. This skill holds
what a balance pass needs beyond them: how to run one, the finer rules, and the
pitfalls already met. `docs/oxide/balance-plan.md` is reference for the
methods. If two of these disagree, the later dated ruling wins; say which in
the report, and correct the other.

## Before any pass

- Judge the change for its effect on difficulty, by judgement (the standing
  rulings). A material change names the fights it moves.
- A job that rewrites game data at scale (learnsets, trainers, tables, move
  data) starts with its outcome put to Ian in one plain sentence, and a yes.
  An option word such as template, source, model or base can mean "study it"
  rather than "copy it": Kaizo's lists are a source of patterns, never copied
  line by line (2026-09-27, after a cloud job rewrote 389 species).
- Read every proposal as a player before Ian sees it: what the Pokemon has,
  when, against that split. Compare each strong move with Kaizo's placement
  for that species, and reject anything that makes a strong line stronger
  early. Ian caught Houndoom's Dark Pulse at 30 and a Flare Blitz Fletchinder
  at 33 at a glance; the proposal had not.
- Check the proposal against every ruling below, point by point, and say in
  the report that you did.

## The goal

The standing rulings hold it: an important niche for every Pokemon when the
player has it, with some lines stronger than others. The encounter tool's tiers
(starter-adjacent, gate, preferred, filler) are availability labels, not
intended power, so "filler" never means "may stay weak".

## Levels and splits

The caps are Roark 16, Gardenia 26, Fantina 33, Maylene 39, Wake 44, Byron
53, Candice 56, HQ 60, Galactic 65 (the Battle Zone's split), Volkner 68,
Barry 71 and League 78. Inside the Elite Four each fight's cap is its ace:
Aaron 72, Bertha 73, Flint 74, Lucian 75, Cynthia 78. The Fight Area tag
battle keeps its Beacon Badge gate, so it sits in Barry's split. Nothing is
placed past 78; a Kaizo level past its League keeps its translated place and
is listed for Ian.

The caps are soft: `fights.md` has the ruling, with mini-bosses' honour caps
and how ordinary trainers climb through a split.

## Learnsets

- **What a move is worth** is what the Pokemon knows at capture (the last four
  moves its list gives by its level, which can include moves below the catch
  level) plus what it learns afterwards. Relearner-only moves, an evolved
  form's level-1 moves among them, count for almost nothing. Level-1 lists
  still matter as the relearner's menu and as the legal palette for trainer
  teams.
- **Kaizo's placements are per species, translated by split**: find the Kaizo
  split a level falls in and carry it to the same point of the matching Oxide
  split. A Kaizo placement the player cannot reach (below the stage's
  evolution level or first catch) means the move is unavailable, not early.
  A strong move is never earlier than Kaizo's own level, but never later than
  the end of the Oxide split that level translates to.
- **Power flags**: base Speed over 100, or base Attack or Special Attack over
  100 with a move of 100 or more power of that kind the stage can have.
  Before Byron's split look closely, before Wake's very closely, and before
  Maylene's bring the line to Ian by name. A flagged stage, or one over the
  power bar (Ian's Talonflame test; its thresholds are provisional and barely
  separate anything in the first two splits), gets no strong move earlier
  than now on its own list and no new coverage ahead of its first good move
  of that type.
- **Delays** count only when waiting is a real choice. A pre-evolution kept
  back five or more levels past its evolution may reach a strong move sooner;
  that is a delay, and it stays (Houndour's Dark Pulse). Within four levels
  it counts as no wait.
- **An attack of its own type**: no stage goes more than one split without
  one of 50 effective power or more (Bonemerang counts). A stage the player
  can evolve by the end of Gardenia's split, by level or by a stone reachable
  by then, is exempt, since only a player who delays it pays. Where a
  proposal breaks the rule, the nearest such move stays at its current
  level; where that would reach a flagged stage, list it for Ian instead.
- **Status moves** are rated by `docs/oxide/status-move-tiers.md`, adjusted
  for Oxide's own values, apart from instant-death moves and the entry
  hazards other than Toxic Spikes and Sticky Web.
- **Moves nobody uses**: look a move up in `docs/oxide/move-verdicts.tsv`
  before adding, skipping or cutting it. It says which of 171 unused moves are
  worth using, fine as they are, or duds (`move-verdicts.md` explains it).
- **Downsides count**: lock-in (Uproar is the worst), a recharge turn, heavy
  recoil and self-drops all make a move weaker in play than its power.
- **Weak attacks** never move later and none is added. Dead weight goes:
  Absorb, Wrap, Constrict, Barrage, Snore, Rage, Razor Wind, Bide,
  Comeuppance, vanilla Octazooka and Submission are the named ones.
- No two moves on one level. Nothing that ends a wild encounter moves into
  the levels the species is met wild at. Fletchling keeps Will-O-Wisp at 25.
- **Later-generation moves**: a level-up list draws on Oxide's whole pool of
  working moves, scored by fit to the line (its types, attacking stats,
  abilities and role). Later games' learnsets, by any method (hg-engine's
  per-game lists in `~/hg-engine`, a sparse clone read with `git show
  HEAD:data/learnsets/base/<species>.json`, or looked up), are inspiration
  that weighs in a move's favour, never the list to pick from (Ian,
  2026-10-06, relayed by the balance track; it replaces the rule that moves
  later games give only by TM, tutor or egg wait for the TM pass). Place only
  moves whose effect the engine has been checked to run: Upper Hand, Shell
  Trap and Burning Jealousy ran as plain hits or always burned (found
  2026-10-06); the move rework gave each its own effect, and each stays off
  player lists until its in-game check passes (test-kit sets 81 to 83; Ian,
  2026-10-20). Judge a move by
  what Oxide's engine does with it (the move-pool survey's `engine_status`),
  not by whether the survey lists it. A move missing only a doubles effect
  (Flame Burst) may be placed. Synchronoise and the other broken ones stay
  out.
- Move numbers, setup PP and the no-weather rule for the player are in
  `moves-and-learnsets.md`; they bind every learnset too.
- **Every line learns something late** (2026-09-28): each final stage the
  player can own gets at least one real level-up move at about 61 or later
  (estimate).
- **Stone and item evolutions** (2026-09-28) get their own sparser list after
  evolving, never a copy of the pre-evolution's later moves, so evolving early
  still costs something. Evolution moves (a level-0 entry, learned on
  evolving) are used sparingly, each listed for Ian; Alolan Ninetales, reached
  from Vulpix with an Ice Stone, learns Aurora Beam that way.

## Fights and trainers

- **How a fight is judged**: a boss, which includes every named Galactic
  fight (Mars, Jupiter, Saturn, Cyrus, and officers such as Somnu or
  Hesperid), is faced with a team planned for it, and so is an ordinary trainer
  or an unnamed grunt (Ian, 2026-12-27), from a realistic box the run would
  have. Every number says how its six was picked (`fights.md`). The player
  uses no items during a battle (healing between fights is fine), never has a
  Life Orb or a Choice item, uses realistic movesets with their downsides, and
  plays with stalling, PP stalling, pivoting and safe setup.
- **A loss of any kind ends the run** (2026-09-28), so every fight is a
  first and only attempt; nothing may assume a retry.
- **How a fight is scored**: `fights.md` has the numbers and targets, and
  `docs/oxide/rulings-detail.md` the whole method. Beyond them: a gauntlet
  section is meant to be won about 60 percent of the time or more (estimate),
  and a no-healing reading underrates one, because one team has to answer several fights. A
  faster-finish tie-break was built and left off (Ian, 2026-10-02): the network
  never sees exact ties. When a fight reads too hard, change the player's move
  pools first, since they are sparse in interesting options.
- **Trainer design and gauntlets**: `fights.md`. No overlevelled optional
  trainers, and some double battles. Long gauntlet areas split into sections.
  `learnrewrite.IAN_EGG_MOVES` records each egg move added for a team.
- A trainer's nature is set through the chosen-nature field, never
  `NATURE_COUNT`, which the packer accepts and which hangs the game.

## Items

- `encounters-and-items.md` has the rulings on held items and stones.
- Bottle Caps work at any level; where they and Mints come from is ruled in
  `encounters-and-items.md`. Two Ability Patches exist, Janus's and Palmer's. Prices are set when shops are stocked.

## TMs, tutors and egg lists

`encounters-and-items.md` holds the TM rules. Beyond them: strong TMs come no
earlier than each flagged line's first good move of that type. Egg lists are
the trainers' palette only.

## Running a pass on this machine

- There is no job limit; heavy or parallel jobs run under
  `tools/oxide/capped`.
- A fight is read by the perfect-line scorer, goal 3's driver
  (`tools/oxide/balance/plgoal3.py`), and its difficulty number is
  `pldifficulty.py`'s. The first scoring system (B2 to B6, the rescore and
  the team builder's estimate) was retired on 2026-10-13; the balance plan's
  banner names the last commit that has it.
- Every reading's damage comes from the vendored calculator's engine, run
  headless through `tools/oxide/balance/calc.py` (`calc_headless.js`, the
  calculator page's `./calc/` scripts and the two functions lifted from
  `initialize.js`). An edit to any of them changes every fight's numbers;
  `test_b3` checks the runner against the page's damage.
