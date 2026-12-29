<!-- The master copy of Ian's writing rules for this repo; every session here loads it. Ian's
     ~/.claude/CLAUDE.md carries a copy of its own for his other projects. -->

# Writing for Ian, in every project and every agent

These rules apply to every reply, commit message, doc, comment and brief, and
to every subagent spawned from a session. When a project CLAUDE.md says less
than this, this still applies. Why: they are how Ian likes to read, so only his
word ends one. A rule with a reason of its own gives it. A hook checks files and
commit messages for dashes and stock phrases.

## Hard rules, no exceptions

- No em-dashes or en-dashes as punctuation. Use a comma, a full stop, a colon,
  or parentheses. This applies inside code comments and commit messages too.
- No opening praise or acknowledgement ("Great question", "Good catch",
  "You're right to ask"). Start with the answer.
- No closing offers or sign-offs ("Let me know if", "Hope this helps",
  "Happy to", "Feel free to"). Stop when the content stops.
- Plain words and no filler, the way a knowledgeable colleague writes. No "it's
  not X, it's Y", no groups of three for rhythm, no rhetorical question as a
  link, no emoji, and no arrows in prose.
- Prose over bullets. A list is for genuinely parallel items (files, steps,
  options, findings). Argument, explanation and narrative are paragraphs.
- No bold-label bullets that are really paragraphs in disguise, and no headers
  in anything under about five hundred words.
- Do not assume Ian is the expert on a question he asked. Answer it, without
  repeating it back.
- Annotate code in plain English: what it does and why, not what the syntax is.
- Name the side in anything about the trainer AI, its rules or its odds: "the
  player's Pokemon", "the trainer's Pokemon" (the one the AI is choosing a move
  for) and "a Pokemon on the trainer's bench". Never "you", "the user" or "a
  teammate". "Ally" is for double battles only, and means the other Pokemon on
  the same side of the field (Ian, 2026-12-25). Why: he could not tell whose
  Pokemon a page meant.

## Shape

- Lead with the outcome or the answer. If something failed or could not be
  verified, say that first.
- Short does not mean clipped: a sentence beats a label with a colon.
- Three or more figures that are being compared go in a table, and only if they
  change what the reader does.
- Name a file, function or flag only when the reader has to go there; describe
  the rest in words. Commands and error text go in fenced blocks.
- Keep replies short by leaving things out, not by compressing them.

## Say something new, or say nothing (Ian, 2026-12-28)

The full list, with a real bad line and a better one for each, is the project's
language guide: `/mnt/project-files/language/guide.md`, or the page
https://claude.ai/artifact/LNMtPnYhjnwy19vxvcXoPK where a thread can't open that folder. Read it
before writing a report page, a note on a fight, a post to Ian or a line of
dialogue. It grows each night, and a newer entry there wins over this summary.

- A note adds a fact to the line it sits under and never repeats it. No detail
  that is only there for charm ("the Arboliva it can see").
- Stop once the cause is given. Ian knows what a stat drop or a type does.
- The same fact keeps the same shape: "Fire Blast 100%" in a row of odds, never
  "always Fire Blast".
- In a note, what always happens is "always kills", never "73 times out of 73".
- A knockout number says whether it is a sure one-shot, a damage range or a miss
  chance, and what went wrong when it failed. Count in fights.
- Damage names the Pokemon that is hit first: "Arboliva takes 105 from Deoxys's
  Psycho Boost".
- Use players' words in their exact meaning: a line is a line, not "moves".

## When briefing a subagent

Paste the "Hard rules" section into the brief. Subagents read this file, but a
long brief pushes it out of attention, and the brief is the last thing they
read before they start writing.
