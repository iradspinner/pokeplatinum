"""Copies of the save at each step of a run, made while the OxiDex watches it.

Ian's run plan asks for a backup at each badge, outside the repo, so that a bug
report comes with a save that shows the bug (docs/oxide/tracker.md, before the
run; approved 2026-12-25). The copies serve the balance forecast too: the game
keeps its last 60 trainer battles only, and the run has over 200.

The save watcher (savewatch.py) hands over every save it reads. A step is a
split with a badge count, so there is one after each badge and one after each
of the splits that end without a badge. Each step keeps two files, beside the
save in save-copies/<trainer id>-<secret id>/:

    03-Maylene-3-badges-first.sav     the first save of the step
    03-Maylene-3-badges-latest.sav    the last one so far, so the save before
                                      the boss, once the boss has fallen

Every other save is kept as well, packed, in every/ beside those, named by
when it was written. It is what is left of the box before a fight when the
running game could not be read (fightcopies.py), if he saved before the fight.

A copy is a new file or a "latest" of its own. The save itself is only read.
"""
import datetime
import gzip
import os
import re

FOLDER = "save-copies"
EVERY = "every"


def step(save):
    """This save's step as a file name's start, or None where the save does
    not say (one on an older layout)."""
    split = save["progress"].get("split") or {}
    if not split.get("name"):
        return None
    badges = save["progress"]["badges"]
    return f"{split['index']:02d}-{re.sub(r'[^A-Za-z0-9]+', '', split['name'])}-{badges}-badge{'s' * (badges != 1)}"


def keep(data, save, path):
    """Copies this save into its step. Returns the files written."""
    at = step(save)
    if at is None:
        return []
    folder = os.path.join(os.path.dirname(os.path.abspath(path)), FOLDER, f"{save['trainer_id']}-{save['secret_id']}")
    os.makedirs(folder, exist_ok=True)
    first, latest = (os.path.join(folder, f"{at}-{which}.sav") for which in ("first", "latest"))
    out = [p for p in (first, latest) if p == latest or not os.path.exists(p)]
    for p in out:
        with open(p + ".part", "wb") as f:
            f.write(data)
        os.replace(p + ".part", p)
    written = datetime.datetime.fromtimestamp(os.path.getmtime(path))
    one = os.path.join(folder, EVERY, f"{written:%Y%m%d-%H%M%S}-{at}.sav.gz")
    if not os.path.exists(one):
        os.makedirs(os.path.dirname(one), exist_ok=True)
        with open(one + ".part", "wb") as f:
            f.write(gzip.compress(data, 6))
        os.replace(one + ".part", one)
        out.append(one)
    return out
