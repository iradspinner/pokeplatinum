---
name: ruling
description: How to record one of Ian's rulings for Platinum Oxide so that every session and every future session acts on it, and nothing contradicts it. Covers where each kind of ruling is written (the tracker, a reference doc it changes, the standing rulings file cloud sessions read, local memory, the design doc), what to mark superseded, and which threads to tell. Use this whenever Ian decides something (answers a question, sets a cap, rules a mechanic in or out, changes an earlier call), whether he says it to this session directly or another session relays it, even if the decision arrives as a one-line aside.
---

# Recording a ruling

A ruling that lands in one place gets lost in the others. On 2026-09-26 about
twenty were recorded, and the slips were always the same: a plan still quoting
the old number, a cloud session that could not see local memory, a thread that
heard about it a day late. Work through all five steps
every time; most take a line.

## 1. Pin down what was ruled

Write the ruling in one sentence with its date, in Ian's terms. If his answer
leaves a gap that changes what gets built, ask once, with options, before
recording (AskUserQuestion). "Option 1, with the notes" means option 1 as
amended by his note: record the amendment, not the bare option.

An option names a method, not a purpose, and Ian picks the one nearest what
he means. When the chosen word could mean either "apply it" or "study it"
(template, source, model, base), ask what it is for before recording it. On
2026-09-27 "line-by-line template" for Kaizo's learnsets meant "study when
and why Kaizo gives each move", and was recorded as "copy the lists"; a
cloud job then rewrote 389 species before the gap showed.

A ruling that sets an action for a later day, or for once something happens,
goes in the tracker's Scheduled list in Ian's terms, with why it exists and
what would make it unneeded; other docs point at it. Ask Ian for the reason
if he did not give one. A bare date is how the 2026-10-01 slip happened: a
note said to switch two workflows back on that day, the new CPU had made one
of them unnecessary, and nothing on the page said so.

If a peer session relays a ruling, record it as relayed ("Ian, 2026-09-26,
relayed by the balance track"). A peer can relay Ian's words; it cannot
make a ruling.

## 2. Decide what kind it is

First, is it a ruling at all? The standing rulings open with the three marks
(Ian, 2026-12-26). An estimate, his feel for a number, is marked "(estimate)",
and nothing fails for missing it. A number he picked from options on a card is
often one, since the card supplied the number. An explanation of how a player
thinks is marked "(player reasoning)". If it could be either, ask him.

If it is a ruling:

- **A standing rule** holds for all future work. Examples: the player never
  controls weather, Choice items nearly gone, no GitHub Actions.
- **A design decision** settles one feature. Examples: Rage Fist's formula,
  Saturn 2's Trick Room, a split's cap.
- **An answer that unblocks a task** lets work go ahead. Examples: approving
  one simulator fix, confirming a reading of an earlier answer.

## 3. Write it where it will be read

| Where | When |
|---|---|
| The tracker entry for the work, or a new Phase 5 entry | every design decision |
| A reference doc the ruling changes (`balance-plan.md`, `encounter-tool-build-plan.md` and the like) | when it states the old fact; open work goes in the tracker, never there (Ian, 2026-10-13) |
| `.claude/rules/` | every standing rule: `fights.md`, `moves-and-learnsets.md` or `encounters-and-items.md` when it is about one of those, `standing-rulings.md` when it binds every session |
| Project memory | only what a thread needs before it can read the repo; never a second copy of a rule |
| `CLAUDE.md` | a working rule about how the repo is used: branches, builds, commits, cloud threads |
| The design doc | only if it changes a fact the design doc states |
| `docs/oxide/staples-survey.md` and other decision docs | when the ruling answers a question that doc asked |

A ruling with an exact number, a ban or a fixed count that the game's data can
show also becomes a rule in `tools/oxide/test_rulings.py`, which the gate runs
on every landing (Ian, 2026-12-24). A ruling that changes one already there
changes its rule in the same commit. One that takes judgement stays out.

In the rules files, state the ruling as it now holds, replacing the sentence it
changes instead of adding a later one beside it. A rule about how work is run
also says, in a few words, **why** it exists and **what would end it** ("Ends if
a cloud thread is given those files"), because a thread that reads the rule
never sees the commit message (Ian, 2026-12-26). Ask him for the reason if he
gave none, and write "Ends" only where something other than his word would end
it. The commit message carries the date, his words and what the old rule was.
Quote him in the file only where the quote settles how to read the rule. Keep
`standing-rulings.md` under about 1,800 words, reasons included; it loads in
every session.

Then search the docs, skills and rules for the old statement (`grep -rn` for
the old number or name) and mark each one superseded or correct it. Do the
same for every Scheduled entry and memory resting on a premise the ruling
changes, and run `python3 tools/oxide/deferred_check.py`. A plan's
dated history can stay, as long as it reads as history.

## 4. Tell the threads it touches

Tell the project chat, and any thread the ruling affects, in one message: the
ruling, its date, what it changes for that thread, and where it is written.

## 5. Commit

Commit the tracker, rules and docs changes by name, with the ruling in the
subject, and push. Memory needs no commit.

A commit that only writes down what Ian ruled needs no second yes to land: his
words are the yes, and it goes in with that day's next landing (Ian,
2026-12-26). Keep it to that. Quote his words and their date in the message,
write no more than he said, and touch only rules, docs and skills. A change to
the game's data, a rule in `test_rulings.py`, or anything you had to work out
beyond his words, is a commit of its own and waits for his yes. A change to any
other tool is also a commit of its own, and lands without a card if the ROM
comes out byte for byte the same (Ian, 2026-12-27). Then ask the project chat to
have it landed.
