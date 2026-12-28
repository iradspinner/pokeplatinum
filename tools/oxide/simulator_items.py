#!/usr/bin/env python3
"""Name the held items a trainer has that nobody has checked in the simulator.

    python3 tools/oxide/simulator_items.py

Every item a trainer held was checked against the game's code on 2026-10-13.
Later teams brought 52 more kinds, and 15 of those did nothing, or the wrong
thing, in the simulator until 2026-12-27. Ian chose that day to have the
nightly play (nightly.py) name each new kind; no landing runs this.

simulator_items.tsv lists the kinds that have been checked. For a new one, read
what the item does in src/battle and res/battle/scripts, compare fightsim.py,
perfectline.py and the calculator with it, and only then add its line.
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CHECKED = os.path.join(HERE, "simulator_items.tsv")


def held(root=ROOT):
    """{item: the trainers whose Pokemon hold it}"""
    found = {}
    for path in sorted(glob.glob(os.path.join(root, "res/trainers/data/*.json"))):
        with open(path, encoding="utf-8") as f:
            party = json.load(f).get("party") or []
        for mon in party:
            if mon.get("item") not in (None, "ITEM_NONE"):
                names = found.setdefault(mon["item"], [])
                if os.path.basename(path)[:-5] not in names:
                    names.append(os.path.basename(path)[:-5])
    return found


def checked(path=CHECKED):
    with open(path, encoding="utf-8") as f:
        return {line.split("\t")[0] for line in f if line.startswith("ITEM_")}


def unchecked(items, known):
    # No count of trainers in the line: nightly.py tells an old fault from a new one by its words.
    return [f"{item} (held by {items[item][0]}) was never checked in the simulator" for item in sorted(set(items) - known)]


def main():
    items = held()
    new = unchecked(items, checked())
    for line in new:
        print(f"FAIL  {line}")
    print(f"{len(items) - len(new)} of {len(items)} kinds of held item checked")
    return 1 if new else 0


if __name__ == "__main__":
    sys.exit(main())
