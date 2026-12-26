#!/usr/bin/env python3
"""Plays every move, every ability and every held item once, in a single and in
a double battle.

    python3 tools/oxide/selftest/everything.py [move|ability|item] [part of a name ...] [-j 4] [--part 1/3]

A sweep for what nothing should ever do, not a check of what each one does: it
fails on a battle that never ends, an assertion, damaged memory or a message
with nothing or an unknown letter in it. Moves are played four to a battle, so
a fault names all four. A move that failed every time it was used is listed for
a person to judge, since many wait for something this battle never brings.
The first such sweep, on 2026-12-23, found a frozen move tutor and three moves
with no message (docs/oxide/findings-log.md); it was not kept, so this one is.
"""
import argparse
import collections
import json
import multiprocessing
import os
import re
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

import engine  # noqa: E402
from engine import DOUBLES, TRAINER, mon  # noqa: E402

# Four who live long enough to see a thing happen, and between them have no immunity in common.
BODIES = ("mew", "snorlax", "milotic", "tangrowth", "metagross", "salamence")
# What an ability or an item may answer: contact, each kind of strike, a status, a stat drop, weather, a heal, a switch.
SCRIPTS = (("body slam", "flamethrower", "thunder wave", "surf"), ("earthquake", "ice beam", "growl", "thunderbolt"),
           ("sunny day", "energy ball", "toxic", "shadow ball"), ("superpower", "recover", "rain dance", "bug buzz"))
SKIP = {"MOVE_NONE", "MOVE_STRUGGLE", "ABILITY_NONE", "ITEM_NONE"}


def subjects(kind):
    """The names a battle takes at once: four moves, or one ability or item."""
    if kind == "move":
        real = [m for m in engine.MOVES if m not in SKIP and (ROOT / f"res/moves/{m[5:].lower()}/data.json").exists()]
        return [tuple(real[i:i + 4]) for i in range(0, len(real), 4)]
    if kind == "ability":
        return [(a,) for a, n in engine.ABILITIES.items() if a not in SKIP and n < len(engine.ABILITIES) and "COUNT" not in a and "MAX" not in a]
    out = []
    for path in sorted((ROOT / "res/items/data").glob("*.json")):
        name = "ITEM_" + path.stem.upper()
        if name in engine.ITEMS and json.loads(path.read_text()).get("holdEffect", "HOLD_EFFECT_NONE") != "HOLD_EFFECT_NONE":
            out.append((name,))
    return out


def battles(kind, names):
    """[(player's party, foe's party, player's turns, foe's turns, battle type)]"""
    out = []
    for doubles in (0, DOUBLES):
        if kind == "move":
            sets = [[n[5:].replace("_", " ").lower() for n in names]] * 6
            more = {}
            ours, theirs = [1, 2, 3, 4, 1, 2, 3, 4], [3, 4, 1, 2, 3, 4, 1, 2]
        else:
            sets = [SCRIPTS[i % len(SCRIPTS)] for i in range(6)]
            more = {kind: engine.ABILITIES[names[0]] if kind == "ability" else engine.ITEMS[names[0]]}
            ours, theirs = [1, 2, 3, 4, ("switch", 3), 1, 2, 3], [2, 3, 4, 1, 2, 3, ("switch", 3), 4]
        sides = [[mon(body, moves, level=60, **more) for body, moves in zip(order, sets)] for order in (BODIES, BODIES[::-1])]
        out.append((*sides, ours, theirs, TRAINER | doubles))
    return out


RUNNER, HEAP = None, 0


def _start():
    global RUNNER, HEAP
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)        # the emulator prints as it starts
    RUNNER = engine.Runner()
    HEAP = int(re.search(r"^\s*([0-9A-Fa-f]{8})\s.*\bsHeapInfo\b", (engine.BUILD / "main.nef.xMAP").read_text(errors="replace"), re.M)[1], 16)


def _run(job):
    from tools.oxide.savemaker import heap
    kind, names = job
    began, found, used, logs = time.time(), [], collections.defaultdict(lambda: [0, 0]), []
    try:
        for ours, theirs, script, foe_script, how in battles(kind, names):
            hurt, before = {}, set()

            def look(runner):
                nonlocal before
                if hurt or runner._u32(4) != engine.RUNNING:
                    return
                faults = {f.split(":")[0]: f for f in heap.damage(runner.ram(), HEAP)}
                hurt.update({at: faults[at] for at in before & set(faults)})     # twice running, or it was a block being handed out
                before = set(faults)
            others = dict(ally_script=script[::-1], foe2_script=foe_script[::-1]) if how & DOUBLES else {}
            others = {k: [c for c in v if isinstance(c, int)] for k, v in others.items()}
            result = RUNNER.play(ours, theirs, script, foe_script, seed=len(logs) + 1, battle_type=how, trainers=(0, engine.TRAINERS["TRAINER_LEADER_ROARK"], 0, 0),
                                 max_frames=60000, look=look, press_on=True, **others)
            where = "in doubles: " if how & DOUBLES else "in singles: "
            if result.timed_out:
                found.append(where + f"still going after {len(result.turns)} turns; last: {' / '.join(result.messages[-3:])}")
            found += [where + f"an assertion failed at {a:#x}" for a in sorted(set(result.asserts))]
            found += [where + f"the game's memory is damaged: {f}" for f in hurt.values()]
            last = None
            for i, text in enumerate(result.messages):
                if not text or re.search(r"<[0-9A-F]{4}>|\?\?\?|\bNone\b|--+", text):
                    found.append(where + f"an odd message: {text!r}, after {result.messages[i - 1]!r}")
                if m := re.search(r" used (.+?)!", text):
                    last = m[1]
                    used[last][0] += 1
                elif last and text.startswith("But it failed"):
                    used[last][1] += 1
            logs.append(result.transcript())
    except Exception:
        found.append(traceback.format_exc())
    notes = [f"{move} failed all {a} times" for move, (a, b) in used.items() if kind == "move" and a and a == b]
    return job, list(dict.fromkeys(found)), notes, logs, time.time() - began


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("names", nargs="*", help="move, ability or item, and parts of names")
    ap.add_argument("-j", type=int, default=os.cpu_count())
    ap.add_argument("--part", default="1/1", help="2/3 plays the second third, to split the sweep between machines")
    ap.add_argument("--out", default="/tmp/everything")
    args = ap.parse_args()
    kinds = [k for k in ("move", "ability", "item") if k in args.names] or ["move", "ability", "item"]
    words = [w.upper().replace(" ", "_") for w in args.names if w not in ("move", "ability", "item")]
    jobs = [(k, names) for k in kinds for names in subjects(k) if not words or any(w in n for w in words for n in names)]
    part, of = map(int, args.part.split("/"))
    jobs = jobs[part - 1::of]
    os.makedirs(args.out, exist_ok=True)
    sys.stdout.reconfigure(line_buffering=True)
    began, bad = time.time(), 0
    with multiprocessing.get_context("spawn").Pool(min(args.j, len(jobs) or 1), _start) as pool:
        for (kind, names), found, notes, logs, _ in pool.imap_unordered(_run, jobs, 1):
            title = ", ".join(n.partition("_")[2].replace("_", " ").lower() for n in names)
            (Path(args.out) / f"{names[0].lower()}.txt").write_text("\n\n=== in doubles\n".join(logs))
            bad += bool(found)
            if found or notes:
                print(f"{'FAIL' if found else 'pass'}  {kind}: {title}")
                for line in found:
                    print("        " + line.strip().replace("\n", "\n        "))
                for line in notes:
                    print("        look: " + line)
    print(f"{len(jobs) - bad} of {len(jobs)} battles' worth passed, {sum(len(n) for _, n in jobs)} things, in {time.time() - began:.0f} seconds")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
