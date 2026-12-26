# Standing rulings from Ian

Not everything Ian says is a ruling, and the rule files mark the difference
(Ian, 2026-12-26):

- **A ruling** is followed. Anything without a mark is taken as one, but ask him
  about an unmarked number that reads like a guess.
- **An estimate**, marked "(estimate)", is his feel for a number, often picked
  from the options on a card, and it may move once he plays. Use it to get the
  size right. Nothing is failed, blocked or changed only for missing it, and
  nobody quotes it to him as a limit he set.
- **Player reasoning**, marked "(player reasoning)", explains how a player
  thinks. Use it to understand a choice or a reading. It forbids nothing.

When recording something new he says, decide which of the three it is, and ask
him if it could be a ruling or an estimate.

Each ruling is a standing instruction, stated as it holds today. Rulings about one
subject load on their own when a matching file is opened with the Read tool.
Reading a file with `cat` or `sed`, or designing before any file is open, does
not load them, so read the right one first:

| Before work on | Read |
|---|---|
| a trainer team, a boss, a gauntlet, level caps, the scorer or simulator | `.claude/rules/fights.md` |
| a move, a learnset, an ability | `.claude/rules/moves-and-learnsets.md` |
| an encounter table, an item, a TM, a shop, a reward | `.claude/rules/encounters-and-items.md` |

`docs/oxide/rulings-detail.md` holds the longest four in full. The older
wording, with dates and reasons, is in `docs/oxide/archive/`.

## How work is run

- **Ian runs the project from its project chat**, which plans and keeps track.
  Each piece of work has its own thread and branch. `docs/oxide/tracker.md` is
  the one home of open work, and no session owns files; a commit says what
  changed and why. If Ian starts several long tracks in parallel, ask him
  whether file ownership comes back.
- **Landings run on Ian's PC**, in `~/pokeplatinum` inside WSL, one at a time,
  as do the full gate, the base-ROM checks and the scorer's readings. A cloud
  thread pushes its branch and a thread on the PC lands it. One yes from Ian for
  a piece of work, given anywhere in the project, lands it once the checks pass
  (Ian, 2026-12-24). His PC no longer asks, so never land without that yes. Its
  permission check still refused one landing that removes content, so for a
  removal ask him at once to type "land it once the checks pass" in the landing
  thread (2026-12-25).
- **Threads run on Opus 5.6 at high effort** (Ian, 2026-12-24). Medium is only
  for plainly menial work, such as a landing, a count or a lookup. Any QA, any
  tidying of code and any judgement of whether something matters runs at xhigh,
  as does work where high has failed.
- **Helpers run as one of the types in `.claude/agents`**, never the
  general-purpose one: `big-review` (xhigh) for a docs pass, a QA pass or a
  risky merge, `worker` for the engine, the AI, the simulator and game data,
  `routine` for mechanical, fully specified jobs, `lookup` for read-only
  lookups. Any other effort for a helper needs Ian's yes for that job.
- **`/code-review ultra`** runs only when Ian asks for it.
- **Ian's user settings** (`~/.claude/settings.json`) are his to edit. Hand him
  the exact change.
- **When the permission check refuses an action a task needs**, stop the task
  and tell Ian what was refused and why it was needed. Never work around it. A
  cloud session he started by hand says so in its branch's last commit.
- **Never launch an emulator, with one exception.** Ian runs melonDS and drives
  it. A thread on the PC may attach over the GDB stub (`debug-live`). The
  exception: a cloud thread may run the server-side emulator, for battles with
  the self-playing test kit (Ian, 2026-12-22; `docs/oxide/self-test.md`), and
  for story, event and item checks from made saves (Ian, 2026-12-24;
  `docs/oxide/save-maker.md`). What neither can show goes into
  `docs/oxide/ingame-checklist.md`.
- **No GitHub Actions, for good**, in any of Ian's repos. Every ROM is built
  locally and goes to Ian as soon as the local gate passes. A build that looks
  wrong is rebuilt clean.
- **An instruction to act later** (on a day, or once something happens) lives
  only in the tracker's Scheduled list, with why it exists and what would make
  it unneeded. Check that reason against today's state before acting, and ask
  Ian if it no longer holds. A change to a premise updates every entry resting
  on it in the same commit. `deferred_check.py` enforces the form.
- **A fix to a bug that vanilla Platinum has** is its own commit, with "VANILLA
  FIX" in the subject, and is reported to Ian apart from Oxide's own bugs.
- **A change that moves what the save stores** costs Ian a fresh start, never a
  save converter. Tell him before the landing which ROM starts the new game,
  and keep the OxiDex's save reader in step (`save-change`).

## Working with Ian

- **Frame work as checks.** Before an open-ended request, restate it as a short
  list of pass/fail checks: how each is verified, which pass today, and what he
  must decide. Prompt him to reword the request into that form. Run the cheap
  checks first, and claim nothing as done, fixed or passing without the output
  in hand.
- **Reports are artifact pages, as long as they need to be** (Ian, 2026-12-24,
  ending the one-page limit), easy to take in and graphical where that helps. A
  report opens with the outcome and what Ian decides or does. A choice goes on a
  card directly under it.
- **A doc Ian is pointed at gets a clickable link** that opens it rendered,
  never a bare path (`doc-links`).
- **A question carries its own context**: the work it comes from, the numbers,
  and what each answer causes, with no shorthand. Offer two to four options,
  the recommended one first. Link the thing itself whenever Ian is to look at
  something, and give a new ROM its own short message.
- **Judge each case; make no hard rules.** Each Pokemon, team and fight is
  judged on its own, because fixed rules flatten the differences between them.
  A question to Ian never offers a count or a cap as an option, and a problem
  he reports is fixed as data with common sense. It becomes a standing rule, a
  generator rule or a gate check only if he asks for one.

## Every change to the game

- **Judge each change for its effect on difficulty, by judgement** (Ian: "this
  should dictate every single decision on every single agent"). Every landing
  commit says, in one line, "Difficulty: not material" or "Difficulty:
  material, <fights>". Material means a change to a boss's core, or to the
  player's core counterpiece to it (`docs/oxide/boss-shapes.md`); a change to a
  one-off Pokemon, a starter's level 5 moves or a TM's location is not. A
  change that is not material stales nothing and sets off no re-read. A
  material one marks only the fights it names. Scores never block a landing.
  The rule exists because Roark's split was re-read more than 65 times.
- **The game ends at the Hall of Fame** (Ian, 2026-12-25). Once the player has
  beaten the League, the only way to play again is to start over, so whatever
  can only be reached after it is out of scope. A leftover of that kind is
  removed without asking him about it.
- **During Ian's alpha run the ROM is fixed.** A crash, a softlock or a damaged
  save is fixed at once, on a ROM that still loads his save. Balance and design
  notes wait for one patch after the run (tracker, "The first full run"). The
  scorer changes over a wrong forecast only once the run has ended, and only if
  its total deaths fall outside the forecast's range (Ian, 2026-12-26).
- **The Battle Frontier is out of scope** (Ian, 2026-12-22), with every currency
  tied to it, such as Battle Points. Nobody changes it, and whatever it gives
  counts as unobtainable: no item, TM or Pokemon is placed, priced, scored or
  called available because the Frontier has it. The Frontier Brains Ian placed
  elsewhere as optional bosses are not part of this.
- **Teams are designed by judgement with cheap checks**, and the playtest is
  the real measure of difficulty. The scorer reads every boss after a landing
  that can change one, and other fights when Ian names them or they look clearly
  off. The simulator, its AI and the scorer change only with Ian's approval of
  each fix (`fights.md` has what is already approved).
- **A loss of any kind ends the run**, so every fight is designed as a first
  and only attempt. The one exception is the first battle with Barry on Route
  201.
- **Every Pokemon should have an important niche** at the point the player has
  it, while some lines stay stronger than others.
- **Kaizo data is translated twice**: into the modern moves, abilities and
  items Kaizo would have used, and down to Oxide's easier difficulty. A brief
  that hands over Kaizo data names both, with a check for the first, which is
  the one tools have skipped.
