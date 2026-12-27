---
name: doc-links
description: How to point Ian at a document in Platinum Oxide so he can open it rendered with one click, on his PC or his phone. Covers artifact links, GitHub links and which branch to link, and the encounter tool's doc viewer, which opens only on his PC. Use this whenever a reply, a relayed report or a question for Ian names a doc he should read (a report, a plan, the tracker, a proposal, a skill), even if the reply only mentions it in passing.
---

# Linking a document for Ian

Ian reads reports beside the conversation, on a second monitor or on his phone.
A bare repo path makes him go and find the file, so every doc a reply points him
at gets a clickable link that opens it rendered (Ian, 2026-09-27). Code files
that a session edits keep the plain `path:line` form; this skill is for documents
he reads.

## 1. The link, in order of preference

**An artifact**, for a report or a page made for him: its claude.ai link opens
anywhere, and each later version keeps the same link.

**GitHub**, for a doc in the repo:

```
https://github.com/iradspinner/pokeplatinum/blob/<branch>/<repo path>
```

The repo is public and GitHub renders Markdown. The branch must be pushed;
link the branch the doc is on, not `oxide`, until it merges.

**The encounter tool's doc viewer**, last, because it opens only on Ian's PC
while the OxiDex runs. Use it when he asks for the tool's own style or is
already in the OxiDex:

```
http://localhost:8765/doc/<repo path>
http://localhost:8765/doc/<repo path>?ref=<branch or commit>
```

The first form reads the file in the main checkout (`/home/ian/pokeplatinum`)
as it is on disk, so a doc that exists only on an unmerged branch needs
`?ref=<branch>`; without it the page is a 404. The viewer reads that version
through `git show`, trying `origin/<branch>` when there is no local branch.
Relative links keep the ref, and a link to a code file opens on GitHub at the
same branch. `http://localhost:8765/doc` lists every doc. It serves only `docs/`
and `.claude/skills/`.

## 2. Writing it into a reply

Give the link as Markdown with a short name:

```
The per-line report is in [learnset-pass.md](https://github.com/iradspinner/pokeplatinum/blob/oxide/docs/oxide/learnset-pass.md).
```

One link per doc, where the reply first names it. A section of a long doc can
be named in words after the link ("its 'Ian's answers' section"). A helper that
reports to a thread can name the path; the thread turns it into a link when it
relays.

## 3. When the viewer is down

Since 2026-10-06 a session-start hook (`.claude/hooks/oxidex_autostart.sh`)
starts the server whenever a session opens on the PC and nothing listens on
8765. Check with `ss -ltn | grep 8765`. If nothing listens, start it the same
way:

```
bash tools/oxide/encounters/restart_server.sh
```

If it still will not start, use the GitHub form.

The server on 8765 runs from `.claude/worktrees/ian-tool` (branch
`ian-saves`), so after a landing that changes `server.py` it keeps the old
code until it is restarted with that same command (the `land-branch` skill,
"After it lands").
