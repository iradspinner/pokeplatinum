# OxiDex usability review, 2026-12-23

Ian asked for a slow, systematic look at the OxiDex's tabs. His own verdicts: Tables, Dex and Trainers are in a good spot, Moves and Calc are not perfect, Battle is bad, and he doubts Box sim and Alpha still earn a tab. This is the review, written before anything was changed. The page he read, with the four choices, is <https://claude.ai/artifact/1ZGuK55v826nRJ6GLB6Vcz>; the screenshots are in the project files under `reports/oxidex-usability/`.

Run on `oxide` at 0e5f164f, in a headless browser, Dim theme, at 2547 by 1287 (his window) and 1536 by 800. Six fights were played in the Battle tab, two of them blind, the longest 25 turns (Wake, box 1). A cloud thread has no save file, so the calculator's Box, Fragsheet and Battle Log, the Live page and the Alpha tab's ticks were not exercised.

## What Ian chose, and what was built (2026-12-24)

He took the recommended option on all four on 2026-12-23, and approved the Battle drawing as drawn, which leaves the team screen's small text as it is. It landed on his word on 2026-12-24, `oxide` at 359dc8ad7, and runs in his OxiDex. The findings further down are as written before the work, so they describe the tool as it was.

| Choice | Built | Left |
|---|---|---|
| Battle | The turn list is flat and keeps its text at any length; text is 16 px with nothing under 14; a faint shows the turn so far and puts the question where the move menu was; the last turn is told in words; 1 to 4 pick a move and Enter plays (`line-tester.md`) | The team screen's 12 px move list |
| Calc | Patch 24: upstream's romhack browser, Discord link, phone switches and dead settings hidden; the ability and item lists cut to the game's own; a start hint in place of the level 100 Bug type | The 1350 px column; the three AI switches, which still drive Switch Preview; a trial of each remaining setting |
| Moves | Sorting by any column, a search that takes several words, moves with a learner shown first, each TM's source, split and copies, and the effect in sentences | A line's stages are still listed one by one, and a level-up learner is tagged by the split it is first met |
| Box sim | The tab's button is hidden; the page opens at `#sim` | Nothing |
| Alpha | Live lists the place's checks and takes a rating, a note and a death for the last fight, its gauntlet section and the place, in the Alpha tab's notes file, with the export | The tab stays until Live passes its checks on a real run (the tracker's Scheduled list); New run is still only on the tab |

Two corrections to the findings below. "Enable Analytics is dead" was wrong: with a save read, the calculator posted each viewed trainer, the party and the whole box to upstream's Supabase server (four posts of about 770 bytes in a short session, counted with outbound requests blocked). Patch 24 removes the send, and `test_m8` fails if it comes back. And "SETDEX_BW is not defined" is not harmless to fix: declaring the name made the borrowed calculator come up with an empty trainer side, because the page depends on upstream's ready handler stopping at that error. It is left alone and recorded in `calc/VENDORED.md`.

Checked in a headless browser at both sizes with made-up runs. Not checked: Live against a running game, and Ian's installed copy.

## The four choices put to Ian

| Choice | Recommended | Other options |
|---|---|---|
| Battle tab | Rework the turn screen, a mock-up first | Fix the four faults in place |
| Calc and Moves | Tidy both, as listed below | Only take out the More button and the Discord link |
| Box sim | Hide the tab, keep the code | Keep it; or rebuild its worth from the scorer first |
| Alpha | Move its checks, ratings and notes into Live, then hide it once Live has a real run behind it | Keep both; or hide it now |

His answer goes in the tracker's entry for this review. A tab or feature leaves only on his word.

## Battle tab (`ui/index.html`, the section "the battle")

1. **The tree loses its text.** `btTreeCard` indents each node by `4 + depth * 12` px, and `#btmain` gives the left column 370 px, 315 for a row. A straight line of play adds one level a turn, so a row has 71 px at turn 20 and reads "T." at turn 25. The rows are too long from the start (575 px at turn 4), so the HP summary at the end is cut off by turn 2. Indent only where a node has two children, and let a row take two lines.
2. **The text is small.** Share of visible characters at 16 px or larger, and under 14 px: Trainers 63% and 11%, Tables 41% and 14%, Moves 37% and 20%, a Battle turn 2% and 40%, the team screen 3% and 38%. `#btmid` has over half its text at 13 px. The team screen's move list (`table.btpool`) is at 12 to 12.5 px.
3. **A faint asks over a stale screen.** `btAfterPlay` with `out.needs` redraws the right column only. The middle still shows the position before the turn (the fainted Pokemon at full HP) and "Your move" stays under "Send in a Pokemon". Nothing says which hit landed.
4. **The last turn is told as dice.** "The turn that led here" lists the chance checks. No line says who used what for how much, and a move with no check leaves no line.
5. **The space is in the wrong columns.** At his size the columns are 370, 1707 and 470 px. The middle is about half empty, and the right one is 2400 px tall in a 1243 px window in an open trial. The last turn's checks sit above the move menu, so the menu's height changes each turn. At 1536 wide the benches stack and the AI's choice and the damage tables fall below the fold.
6. Smaller: the tree's summary reads "cover 0.00% of the chance" on a straight playthrough; a turn is mouse only, two clicks, and the Play button moves with the bench.

The team screen (the design pass of 2026-12-22) holds up at both sizes.

## Calc tab (`calc/`, the vendored calculator)

- The More button opens upstream's "Browse Romhacks": 8 box art pictures are 404 (`img/boxart/` was never vendored), and its 62 links load other hacks' calculators in the frame. The hidden `More Romhacks` select holds the same list.
- A Discord link to upstream's server under the left panel, and a Shortcuts footer.
- The settings menu has 26 switches. Enable Analytics is dead (patch 4 took the analytics out). Three are for phones. Switch AI Info, Move AI Preview, Hide Current AI Mon and Dex Overlay Mode belong to panels patch 2 hides. Each needs a check before it goes: they were not tried one by one.
- The ability list offers 367 and the game has 319; the item list offers 679 and the game has 495.
- With no save read, both sides show a level 100 Bug type at base 100 and "possibly the worst move ever", and the AI flag chips are about 9 px and cut off.
- `img/desmume.png` is a 404 on every load, and "SETDEX_BW is not defined" is thrown once when a battle's party opens in the calculator (the borrowed box). The page worked after it; the cause was not traced.
- Three bars stack above the page (about 165 px), and the calculator is a 1350 px column, 1713 px tall, in a 2547 px window.
- Its Box, Fragsheet and Battle Log tabs exist on Live too.

Hiding with the skin is cheap and survives an update from upstream. Each real removal is one more patch in `VENDORED.md`.

## Moves tab

- The list cannot be sorted: 922 rows in id order, and the column heads do nothing.
- 239 of the 922 have no learner and show by default.
- The search matches one string against the name, the type or the effect, so "ground physical" finds nothing.
- A TM move shows "TM26" and not where the TM comes from, its split or its copies, which `reward-placements.tsv` holds.
- "What it does in Oxide" prints the effect's constant and the engine flags.
- "Who learns it" by machine repeats the TM number on every tile, lists each stage of a line, and tags the split a species is first met wild, not when it can have the move.

Compare with the tracker's open item on the move lists reading only today's TMs.

## Box sim and Alpha

| | Box sim | Alpha |
|---|---|---|
| Who uses the code | `balance/pboxes.py` (the scorer's boxes), and through it the Battle tab | `companion.py`, `areaitems.py`, `trainers.py`, `saves.py` and `balance/plgoal3.py` |
| What only the tab gives | The best-catch route with its delays, locks and "How sure is it?" | The whole game ahead by zone, the in-game checks by zone, ratings, notes and death records (`alphanotes.py`), and their export |
| State | The worth is base stats plus `values.json`, a first draft of 2026-09-26 from other games' tier lists that Ian never corrected; the scorer-based worth waits in the tracker. About 9 seconds to open | Works. Live records fights and faints but has no checks, ratings or notes, and waits on its check against a real run |

So `simulate.py` and `alpha.py` stay whatever Ian picks. Only the two tabs' markup and script in `ui/index.html`, and `alphanotes.py`, belong to the tabs alone.
