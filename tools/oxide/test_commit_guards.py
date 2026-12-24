#!/usr/bin/env python3
"""Checks that git itself refuses a commit that breaks the commit guards.

Builds a scratch repository with this checkout's .githooks and .claude/hooks,
makes real commits in it, and looks at which ones git refuses.
Run from the repo: python3 tools/oxide/test_commit_guards.py
Prints "N passed", or the first failure and a non-zero exit.
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EM = "\u2014"
MARKER = "do not " "commit"


def main():
    passed = 0
    # A test run from inside a hook would inherit git's own variables.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    # Nor may the machine's own git settings reach the scratch repository: a
    # cloud session turns the hooks on in /etc/gitconfig, which refused the
    # old doc below before the guards were meant to be on.
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    with tempfile.TemporaryDirectory() as repo:
        def git(*args):
            return subprocess.run(
                ["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                capture_output=True, text=True, env=env)

        def write(name, text):
            with open(os.path.join(repo, name), "w", encoding="utf-8") as f:
                f.write(text)
            git("add", name)

        def expect(name, args, refused):
            nonlocal passed
            r = git(*args)
            if (r.returncode != 0) != refused:
                print("FAIL %s: exit %d\n%s%s" % (name, r.returncode, r.stdout, r.stderr))
                sys.exit(1)
            if refused and "commit refused" not in r.stderr:
                print("FAIL %s: refused for another reason\n%s" % (name, r.stderr))
                sys.exit(1)
            passed += 1

        git("init", "-q", "-b", "work")
        for d in (".githooks", os.path.join(".claude", "hooks")):
            shutil.copytree(os.path.join(ROOT, d), os.path.join(repo, d))
        # An old doc with a dash in it, committed before the guards are on.
        body = "".join("Line %d of an old page.\n" % i for i in range(20))
        write("old.md", body + "One %s two.\n" % EM)
        git("commit", "-qm", "Start")
        git("config", "core.hooksPath", ".githooks")

        write("a.md", "Plain words.\n")
        expect("a clean commit passes", ["commit", "-m", "Add a page"], False)
        write("a.md", "Plain words %s and more.\n" % EM)
        expect("a new dash in Markdown is refused", ["commit", "-m", "Edit"], True)
        write("a.md", "This is robust.\n")
        expect("a banned word in Markdown is refused", ["commit", "-m", "Edit"], True)
        write("a.md", "The option is `robust %s mode`.\n" % EM)
        expect("a code span is not checked", ["commit", "-m", "Edit"], False)
        write("old.md", body + "One %s two.\nThree.\n" % EM)
        expect("an old dash left in place passes", ["commit", "-m", "Edit"], False)
        git("mv", "old.md", "moved.md")
        expect("moving a doc with an old dash passes", ["commit", "-m", "Move"], False)
        write("b.txt", "temporary, %s\n" % MARKER)
        expect("the scratch marker is refused", ["commit", "-m", "Edit"], True)
        git("rm", "-q", "--cached", "b.txt")
        write("c.txt", "text\n")
        expect("a dash in the message is refused", ["commit", "-m", "Add c %s a file" % EM], True)
        expect("the same commit passes once reworded", ["commit", "-m", "Add c, a file"], False)

        # A merge carries lines that were judged on their own branch.
        git("switch", "-qc", "side", "HEAD~1")
        write("d.md", "One %s two.\n" % EM)
        git("commit", "-q", "--no-verify", "-m", "Side")
        git("switch", "-q", "work")
        expect("a merge is left alone", ["merge", "--no-ff", "-m", "Merge side", "side"], False)
    print("%d passed" % passed)


if __name__ == "__main__":
    main()
