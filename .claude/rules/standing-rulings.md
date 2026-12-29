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

Each ruling is stated as it holds today, with why it exists and what would end
it. Where no end is given, only Ian's word ends it. When a reason no longer
holds, tell him in the project chat, and follow the rule until he answers.

Rulings about one subject load on their own when a matching file is opened with
the Read tool. Reading a file with `cat` or `sed`, or designing before any file
is open, does not load them, so read the right one first:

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
  the one home of open work, and no session owns files. Why: open work was once
  spread over several docs.
- **Landings run on Ian's PC**, in `~/pokeplatinum` inside WSL, one at a time,
  as do the full gate, the base-ROM checks and the scorer's readings. Why: the
  ROMs they compare against are only there. Ends if a cloud thread is given
  them.
- **One yes from Ian lands a piece of work** once the checks pass, wherever in
  the project he gave it (Ian, 2026-12-24). His PC no longer asks, so never land
  without that yes, except as the next two rules say. For a landing that removes
  content, ask him at once to type "land it once the checks pass" in the landing
  thread, since his PC refused one. Why: every thread builds on `oxide`, and he
  plays what is on it.
- **A landing that leaves the ROM unchanged needs no card** (Ian, 2026-12-27). It
  goes in once the checks pass and the ROM comes out byte for byte the same, and
  the next morning report lists it. The game, rule files and his saves still ask.
  Why: he took the first option on all seven such cards
  in two days. Ends if one goes in that he wishes he had been asked about.
- **A commit that only writes down Ian's ruling needs no second yes** and goes in
  with that day's next landing (Ian, 2026-12-26). His own words are the yes, so
  the commit cites them, and one that also changes the game or a tool still asks.
  Why: the rule files trailed his rulings by two days, and new threads read both
  versions.
- **Threads run on Opus 5.6 at high effort** (Ian, 2026-12-24). Medium is only
  for plainly menial work, such as a landing, a count or a lookup. Any QA, any
  tidying of code and any judgement of whether something matters runs at xhigh,
  as does work where high has failed. Why: medium threads drifted into design
  work. Ends with the next model, when he picks again.
- **A limit passed from one thread to another carries Ian's own words and his
  reason** (Ian, 2026-12-29). Why: the rule about hiding forecasts grew because
  its reason was dropped on the way.
- **Helpers run as one of the types in `.claude/agents`**, never the
  general-purpose one: `big-review` (xhigh) for a docs pass, a QA pass or a
  risky merge, `worker` for the engine, the AI, the simulator and game data,
  `routine` for mechanical, fully specified jobs, `lookup` for read-only
  lookups. Any other effort for a helper needs Ian's yes for that job. Why:
  general-purpose helpers had grown to 82 percent of all usage. Look at the types
  again with the next model.
- **`/code-review ultra`** runs only when Ian asks for it. Why: it costs extra.
- **Ian's user settings** (`~/.claude/settings.json`) are his to edit. Hand him
  the exact change. Why: they decide what may run without asking him.
- **When a permission check refuses something, stop that step**, not the whole
  task. Ask the project chat for Ian's own words on it, finish what does not
  need it, and if it is still refused, tell him what was refused and why it was
  needed. Never work around it. Why: the refusal protects his machine, but
  stopping everything once left him to run a file copy by hand at 1:46 am.
- **In the cloud, play a battle change yourself** with the self-playing test kit
  (`docs/oxide/self-test.md`), and a story, event or item change from a made save
  (`docs/oxide/save-maker.md`), and run no other emulator. **On Ian's PC, never
  start one at all**: he runs melonDS, and a thread may attach to it
  (`debug-live`). What neither can show
  goes into `docs/oxide/ingame-checklist.md`. Why: ROMs had shipped with battles
  that could not be trusted, and a session once spent its whole budget trying to
  run its own melonDS.
- **No GitHub Actions**, in any of Ian's repos. Every ROM is built locally and
  goes to Ian as soon as the local gate passes; one that looks wrong is rebuilt
  clean. Why: the free minutes ran out, and his PC builds in about a minute.
- **An instruction to act later** (on a day, or once something happens) lives
  only in the tracker's Scheduled list, with why it exists and what would make
  it unneeded. Check that reason against today's state before acting, and ask
  Ian if it no longer holds. A change to a premise updates every entry resting
  on it in the same commit. `deferred_check.py` enforces the form. Why: a bare
  date once had two builds switched back on after their reason had gone.
- **A fix to a bug that vanilla Platinum has** is its own commit, with "VANILLA
  FIX" in the subject. Why: Ian wants to hear of them apart from Oxide's own.
- **A change that moves what the save stores** costs Ian a fresh start, never a
  save converter. Tell him before the landing which ROM starts the new game,
  and keep the OxiDex's save reader in step (`save-change`). Why: he chose it
  over building a converter.

## Working with Ian

- **Claim nothing as done, fixed or passing without the output in hand**, and run
  the cheap checks first. Why: he acts on what a thread says.
- **Reports are artifact pages, as long as they need to be** (Ian, 2026-12-24),
  easy to take in and graphical where that helps. A report opens with the
  outcome and what Ian decides or does. A choice goes on a card directly under
  it. A simulated number says how its six was picked (`fights.md`). Why: he
  reads them on his phone.
- **A doc Ian is pointed at gets a clickable link** that opens it rendered,
  never a bare path (`doc-links`). Why: he reads it beside the chat.
- **A question carries its own context**: the work it comes from, the numbers,
  and what each answer causes, with no shorthand. Offer two to four options,
  the recommended one first. Link the thing itself whenever Ian is to look at
  something, and give a new ROM its own short message. Why: the card may be all
  he reads.
- **A question about how something works is answered with the real thing** (Ian,
  2026-12-28): a fight from the game and its latest reading, on whatever made-up
  box that reading used. Invent a fight, a team or a trainer only when he asks
  for one, and then call it invented in the first line. When a rule seems to
  forbid the simple answer, name the rule and ask him, before building a way
  round it. Why: he asked for one example of how the scorer looks at a fight,
  and got a made-up trainer that broke the rules for teams.
- **Only predictions about his own run are kept from him** (Ian, 2026-12-28):
  the sealed forecast of the alpha run, and what is worked out from his own box
  before a fight, each until he has beaten that split. The OxiDex's scores stay
  folded the same way, with their button. Teams, AI flags and readings on
  made-up boxes are open to him at any time, but how a single boss reads (the
  Pokemon lost, the odds of winning) is told only when he asks about that boss,
  until he has beaten its split; reports leave it out (Ian, on a card,
  2026-12-29: "Only when I ask"). Why: the forecast is a test, and
  seeing it could change how he plays. He knows every trainer already, and a
  made-up box is never the one he will have. Ends with the run.
- **Judge each case; make no hard rules.** Each Pokemon, team and fight is
  judged on its own. A question to Ian never offers a count or a cap as an
  option, and a problem he reports is fixed as data with common sense. It
  becomes a standing rule, a generator rule or a gate check only if he asks for
  one. Why: fixed rules flatten the differences between them.

## Every change to the game

- **Judge each change for its effect on difficulty, by judgement** (Ian: "this
  should dictate every single decision on every single agent"). A commit that
  changes the game says, in one line, "Difficulty: not material" or "Difficulty:
  material, <fights>". Material means a change to a boss's core, or to the
  player's core counterpiece to it (`docs/oxide/boss-shapes.md`); a change to a
  one-off Pokemon, a starter's level 5 moves or a TM's location is not. A
  change that is not material stales nothing and sets off no re-read. A
  material one marks only the fights it names. Scores never block a landing.
  Why: Roark's split was re-read more than 65 times over changes that did not
  matter.
- **The game ends at the Hall of Fame** (Ian, 2026-12-25). Whatever can only be
  reached after it is out of scope, and a leftover of that kind is removed
  without asking him about it. Why: once the League is beaten, the only way to
  play again is to start over.
- **During Ian's alpha run the ROM is fixed.** A crash, a softlock or a damaged
  save is fixed at once, on a ROM that still loads his save. Balance and design
  notes wait for one patch after the run (tracker, "The first full run"). The
  scorer changes over a wrong forecast only once the run has ended, and only if
  its total deaths fall outside the forecast's range (Ian, 2026-12-26). Why: a
  run measures one game. Ends with the run.
- **Until that run ends, no simulator reading starts by itself on Ian's PC**
  (Ian, 2026-12-27), once one reading has checked the scorer fixes he approved
  that day. After that one runs there only when he asks. Why: the game can't
  change during the run, and his PC is free to sleep. Ends with the run.
- **The Battle Frontier is out of scope** (Ian, 2026-12-22), with every currency
  tied to it, such as Battle Points. Nobody changes it, and whatever it gives
  counts as unobtainable: no item, TM or Pokemon is placed, priced, scored or
  called available because the Frontier has it. The Frontier Brains Ian placed
  elsewhere as optional bosses are not part of this. Why: a run never reaches
  it.
- **Teams are designed by judgement with cheap checks**, and the playtest is
  the real measure of difficulty. The scorer reads every boss after a landing
  that can change one, and other fights when Ian names them or they look clearly
  off. The simulator, its AI and the scorer change only with Ian's approval of
  each fix (`fights.md` has what is already approved). Why: a reading took hours,
  and each fix to the scorer put the last one in doubt. Look again once the alpha
  run has tested its forecast.
- **A loss of any kind ends the run**, so every fight is designed as a first
  and only attempt. The one exception is the first battle with Barry on Route
  201. Why: it is Ian's rule for the whole game.
