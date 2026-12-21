#!/usr/bin/env python3
"""The commit guards, run by git itself (Ian, 2026-12-21).

Project threads in the cloud do not run the hooks in .claude/settings.json, so
the two rules that guard a commit live here as well, where git runs them for
every session. The rules themselves stay in one place each: the wording rules
in .claude/hooks/style_check.py, the scratch marker in
.claude/hooks/oxide_guard.py.

  commit_checks.py staged          the staged changes: no line that adds the
                                   scratch marker, no Markdown that adds a
                                   dash or a banned phrase
  commit_checks.py message FILE    the commit message: no dash, no banned
                                   phrase

Exits 1 with the reason on stderr when a rule is broken.
"""
import os
import re
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), ".claude", "hooks"))
import oxide_guard  # noqa: E402
import style_check  # noqa: E402

FIX = ("Use a comma, full stop, colon or parentheses for a dash, and plain "
       "words for a banned phrase. Text in code spans is not checked.")


def git(*args):
    r = subprocess.run(["git", *args], capture_output=True)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def staged_problems():
    problems = []
    marked = sorted({f for f, line in oxide_guard.added_lines(".", False)
                     if oxide_guard.MARKER in line.lower()})
    if marked:
        problems.append('a staged line carries the scratch marker "%s" in: %s'
                        % (oxide_guard.MARKER, ", ".join(marked)))
    # A renamed file is compared with the text it had under its old name, so
    # moving an old doc does not count its old dashes as new ones.
    _, out = git("diff", "--cached", "--name-status", "-z", "-M", "--diff-filter=AMR")
    parts = out.split("\0")
    i = 0
    while i + 1 < len(parts):
        renamed = parts[i].startswith("R")
        old_path = parts[i + 1]
        path = parts[i + 2] if renamed else old_path
        i += 3 if renamed else 2
        if not path.lower().endswith(style_check.PROSE_EXT):
            continue
        rc, old = git("show", "HEAD:" + old_path)
        _, new = git("show", ":" + path)
        bad = style_check.added(new, old if rc == 0 else "")
        if bad:
            problems.append("%s adds %s. %s" % (path, ", ".join(sorted(bad)), FIX))
    return problems


def message_problems(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    # Drop what git strips itself: the diff shown by `commit -v`, and comments.
    text = re.split(r"(?m)^# -+ >8 -+$", text)[0]
    text = "\n".join(l for l in text.split("\n") if not l.startswith("#"))
    bad = style_check.findings(text)
    return ["the commit message has %s. %s" % (", ".join(sorted(bad)), FIX)] if bad else []


def main(argv):
    if argv[:1] == ["staged"]:
        problems = staged_problems()
    elif argv[:1] == ["message"] and len(argv) == 2:
        problems = message_problems(argv[1])
    else:
        print(__doc__, file=sys.stderr)
        return 2
    for p in problems:
        print("commit refused: " + p, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
