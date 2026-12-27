---
name: weekly-check
description: The weekly check of the Platinum Oxide project itself, which ends in one page for Ian on what slipped, what is due and what wasted time. Use when the weekly scheduled task fires, or when Ian asks whether anything was left behind or overwritten, whether the project is tidy, or which rules and processes cost more than they give.
---

# The weekly check

Ian picked it on 2026-12-24 ("Every landing, plus a weekly page"). The landing
half is `tools/oxide/test_rulings.py`, which the gate runs. This is the other
half: the things no script can judge. It holds up nothing and lands nothing.
Aim for half an hour of work and one page of reading.

## Gather

1. A fresh checkout of `oxide` with its whole history: `git fetch --unshallow
   origin` in a cloud clone.
2. `python3 tools/oxide/weekly_check.py --since <the last check's day>` lists
   the open items that left the tracker with little trace, the values under
   `res/` that went back to an earlier one, the Scheduled entries, the
   branches that never landed, how long the landings took, how many rulings the
   data still breaks, and every working rule with its reason and its end.
3. The project's memory (`project-check.md` says what the last check found and
   what Ian chose), and the project's threads since the last check: which
   stopped, waited or did work twice, and on what.

## Judge

Most of what the script prints is fine. An item can be finished under other
words, and a value can go back because Ian said so. For each line, find the
commit or the message that explains it, and keep only what nothing explains.

- **Slipped**: a dropped item, a value nobody agreed to put back, a branch with
  finished work, a choice Ian made that no file shows.
- **Due**: a Scheduled entry whose condition now holds, or whose reason no
  longer does. Mark it DUE in the tracker.
- **Known breaks** (`tools/oxide/rulings_known.tsv`): fewer than last week or
  not, and any that this week's work should have fixed.
- **Wasted time**: what held up work more than once this week, with the
  minutes where a thread, a gate log or the landing times give them. Name the rule or the
  process behind it and what would replace it. An early rule that costs more
  than it gives goes to Ian as a choice; it is never dropped quietly.
- **Rules that have run their course** (Ian, 2026-12-26): hold each working
  rule's "Why" and "Ends" against today's state. The page names any whose end has
  come or whose reason no longer holds, with a choice to drop it, and says so in
  three words when there is none.
- **New rulings**: each ruling of the week with an exact number, a ban or a
  fixed count becomes a rule in `test_rulings.py`. One that takes judgement
  does not.

## Report

One page, the same link each week, so earlier weeks stay in its history: the
source and the link are in `/mnt/project-files/reports/weekly-check/`. It
opens with the one line that matters, then what slipped, what is due and what
wasted time, each with what you suggest. An empty section says so in three
words. Then a short post in the thread with the page attached, and a card for
each choice. A quiet week is a two-line post, with no choice made up to fill
it.

Tidying the tracker is a tools-and-docs branch. It lands without a card if the
ROM comes out byte for byte the same and no rule file is touched (Ian,
2026-12-27). Record in `project-check.md` the day, what was found and what he
chose.
