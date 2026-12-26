#!/usr/bin/env python3
"""Fights every enemy team of the game to the end, each playing by its own AI.

    python3 tools/oxide/selftest/teams.py [part of a name ...] [-j 4] [--out folder]

A sweep, not a check with one right answer: it looks for what no team should
ever show. Each team meets two parties. The first is stronger and plays any of
its moves to the battle's end, so that every Pokemon of the team comes out. The
second only endures for 23 turns, so that the team has time to use what it has. Pairs who fight
together are also played together, with the player's partner where the story
gives one.

It fails a team for a battle that never ends, a failed assertion, a damaged
heap, a message with nothing or an unknown letter in it, or a Pokemon that
comes out with another species, level, ability or move than its file says. It
lists, for a person to judge, the moves that failed every time they were used
and the Pokemon that never came out.
"""
import argparse
import collections
import json
import multiprocessing
import os
import random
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

TWO_FOES, WITH_PARTNER = 1 << 4 | DOUBLES | TRAINER, 1 << 3 | 1 << 6 | DOUBLES | TRAINER
FRAMES = 60000          # over a quarter of an hour of the game's own time; most fights take a third of it
# Between them these strike with every type and carry a few of each kind of
# status move, so that a team's abilities and items have something to answer.
STRONG = [("garchomp", "earthquake,dragon claw,stone edge,swords dance"), ("lucario", "close combat,flash cannon,extreme speed,shadow ball"),
          ("gyarados", "waterfall,ice fang,crunch,dragon dance"), ("magnezone", "thunderbolt,flash cannon,thunder wave,tri attack"),
          ("roserade", "leaf storm,sludge bomb,toxic,hidden power"), ("togekiss", "air slash,dazzling gleam,flamethrower,encore"),
          ("heatran", "magma storm,earth power,taunt,will-o-wisp"), ("gengar", "shadow ball,sludge bomb,hypnosis,focus blast"),
          ("scizor", "bullet punch,u-turn,knock off,superpower"), ("starmie", "hydro pump,psychic,ice beam,rapid spin"),
          ("staraptor", "brave bird,double-edge,close combat,roost"), ("weavile", "ice punch,night slash,fake out,brick break")]
PATIENT = [("blissey", "soft-boiled,seismic toss,aromatherapy,growl"), ("cresselia", "moonlight,moonblast,reflect,light screen"),
           ("skarmory", "roost,spikes,whirlwind,iron head"), ("milotic", "recover,scald,haze,refresh"),
           ("snorlax", "rest,sleep talk,body slam,curse"), ("umbreon", "moonlight,wish,protect,snarl")]


def data(name):
    return json.loads((ROOT / f"res/trainers/data/{name[8:].lower()}.json").read_text())


def fights():
    """[(names of the foes, name of the player's partner or None)]"""
    from tools.oxide.encounters import alpha, gameorder
    by_id = {v: k for k, v in engine.TRAINERS.items()}
    named = lambda text: by_id[int(text)] if text.strip().isdigit() else text.strip()  # noqa: E731
    out = [((v["constant"],), None) for _, place in gameorder.places(str(ROOT))
           for t in gameorder._trainers_in(place) for v in t["teams"]]
    for path in sorted((ROOT / "res/field/scripts").glob("*.s")):
        text = path.read_text()
        for a, b in re.findall(r"^\s*StartTrainerBattle (TRAINER_\w+), (TRAINER_\w+)", text, re.M):
            out.append(((a, b), None))
        for who, a, b in re.findall(r"^\s*StartTagBattle (\w+), (\w+), (\w+)", text, re.M):
            # The rest of the variable's uses are not trainers but numbers that look like them.
            partners = [who] if who.startswith("TRAINER_") else [
                n for n in map(named, re.findall(r"SetVar\w* (?:VAR_0x8004|32772), (\d{2,3}|TRAINER_\w+)", text))
                if re.match(r"TRAINER_(RIVAL|DAWN|LUCAS)_", n)]
            out += [((named(a), named(b)), p) for p in dict.fromkeys(partners)]
    return list(dict.fromkeys(out))


RUNNER = None


def _start():
    global RUNNER
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)        # the emulator prints as it starts
    RUNNER = engine.Runner()


def party(kind, level, dice):
    return [mon(name, moves.split(","), level=level) for name, moves in dice.sample(kind, 6)]


def wrong(result, foes):
    """What a team should never show, one line each, in a finished battle."""
    out = []
    if result.timed_out:
        out.append(f"still going after {len(result.turns)} turns; last: {' / '.join(m for m in result.messages[-3:])}")
    out += [f"an assertion failed at {a:#x}" for a in sorted(set(result.asserts))]
    texts = result.messages
    for i, text in enumerate(texts):
        if not text or re.search(r"<[0-9A-F]{4}>|\?\?\?|\bNone\b|--+", text):
            out.append(f"an odd message: {text!r}, after {texts[i - 1]!r}")
    # The first time each of the foe's Pokemon is seen, against its file.
    members, seen = {}, set()
    for n, name in enumerate(foes):
        members[n] = data(name)["party"]
    for turn in result.turns:
        for battler in range(1, len(turn.mons), 2):
            side = battler // 2 if len(foes) == 2 else 0
            now = turn.mons[battler]
            key = side, now["slot"]
            if key in seen or now["slot"] >= len(members[side]):
                continue
            seen.add(key)
            want = members[side][now["slot"]]
            species, form = engine.SPECIES[want["species"]], want.get("form", 0)
            if want["species"] in ("SPECIES_CHERRIM", "SPECIES_CASTFORM"):      # their form follows the weather
                now = dict(now, form=form)
            if now["level"] != want["level"] or now["species"] != species or now["form"] != form:
                if now["species"] != 0 and not (now["volatile"] & 1 << 21):       # Transform copies the other side
                    out.append(f"slot {now['slot']} came out as species {now['species']} form {now['form']} level {now['level']}, "
                               f"its file says {want['species']} form {form} level {want['level']}")
            moves = [engine.MOVES[m] for m in want.get("moves") or [] if m != "MOVE_NONE"]
            if moves and [m for m in now["moves"] if m] != moves and not now["volatile"] & 1 << 21:
                out.append(f"slot {now['slot']}, {want['species']}, has moves {now['moves']}, its file says {moves}")
    return out, seen, sum(len(m) for m in members.values())


def uses(result):
    """{(who, move): [times used, times it failed]} for the foe's side."""
    out, last = collections.defaultdict(lambda: [0, 0]), None
    for text in result.messages:
        if m := re.match(r"(?:The )?foe's (.+?) used (.+?)!", text):
            last = m[1], m[2]
            out[last][0] += 1
        elif " used " in text:
            last = None
        elif last and text.startswith("But it failed"):
            out[last][1] += 1
    return out


def _run(job):
    foes, partner = job
    began, found, seen, count, used = time.time(), [], set(), 0, collections.defaultdict(lambda: [0, 0])
    logs = []
    try:
        from tools.oxide.savemaker import heap
        info = int(re.search(r"^\s*([0-9A-Fa-f]{8})\s.*\bsHeapInfo\b", (engine.BUILD / "main.nef.xMAP").read_text(errors="replace"), re.M)[1], 16)
        level = max(m["level"] for name in foes for m in data(name)["party"])
        hurt = {}

        def look(runner):
            if hurt or runner._u32(4) != engine.RUNNING:
                return
            faults = {f.split(":")[0]: f for f in heap.damage(runner.ram(), info)}
            for at in [k for k in look.before if k in faults]:      # twice running, or it was a block being handed out
                hurt[at] = faults[at]
            look.before = set(faults)
        look.before = set()

        for n, (kind, up, to_the_end) in enumerate(((STRONG, 20, True), (PATIENT, 5, False))):
            dice = random.Random(f"{foes}{n}")
            kinds = TRAINER
            ids = [0, engine.TRAINERS[foes[0]], 0, 0]
            if partner:
                kinds, ids[2], ids[3] = WITH_PARTNER, engine.TRAINERS[partner], engine.TRAINERS[foes[1]]
            elif len(foes) == 2:
                kinds, ids[3] = TWO_FOES, engine.TRAINERS[foes[1]]
            elif data(foes[0])["double_battle"]:
                kinds, ids[3] = TRAINER | DOUBLES, ids[1]
            script = [dice.choice((1, 1, 2, 3, 4)) for _ in range(23)]
            other = [dice.choice((1, 2, 3, 4)) for _ in range(23)] if kinds & DOUBLES and not partner else None
            result = RUNNER.play(party(kind, min(100, level + up), dice), [], script, None, seed=dice.getrandbits(16), battle_type=kinds,
                                 ally_script=other, trainers=tuple(ids), max_frames=FRAMES, to_the_end=to_the_end, look=look, press_on=True)
            lines, here, count = wrong(result, foes)
            seen |= here
            found += [f"fight {n + 1}: {line}" for line in dict.fromkeys(lines)]
            for key, (a, b) in uses(result).items():
                used[key][0] += a
                used[key][1] += b
            logs.append(result.transcript())
        found += [f"the game's memory is damaged: {f}" for f in hurt.values()]
    except Exception:
        found.append(traceback.format_exc())
    notes = [f"{who}'s {move} failed all {a} times" for (who, move), (a, b) in used.items() if a == b and a > 1]
    if len(seen) < count:
        notes.append(f"{count - len(seen)} of {count} never came out")
    return job, found, notes, logs, time.time() - began


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("names", nargs="*")
    ap.add_argument("-j", type=int, default=os.cpu_count())
    ap.add_argument("--part", default="1/1", help="2/3 plays the second third, to split the sweep between machines")
    ap.add_argument("--out", default="/tmp/teams")
    args = ap.parse_args()
    jobs = [j for j in fights() if not args.names or any(n.upper() in " ".join(j[0]) for n in args.names)]
    part, of = map(int, args.part.split("/"))
    jobs = jobs[part - 1::of]
    os.makedirs(args.out, exist_ok=True)
    sys.stdout.reconfigure(line_buffering=True)
    began, bad = time.time(), 0
    with multiprocessing.get_context("spawn").Pool(min(args.j, len(jobs) or 1), _start) as pool:
        for (foes, partner), found, notes, logs, seconds in pool.imap_unordered(_run, jobs, 1):
            title = " and ".join(n[8:].lower() for n in foes) + (f", beside {partner[8:].lower()}" if partner else "")
            (Path(args.out) / (title.replace(" ", "_").replace(",", "") + ".txt")).write_text("\n\n=== fight 2\n".join(logs))
            bad += bool(found)
            print(f"{'FAIL' if found else 'pass'} {seconds:5.1f}s  {title}")
            for line in found:
                print("        " + line.strip().replace("\n", "\n        "))
            for line in notes:
                print("        look: " + line)
    print(f"{len(jobs) - bad} of {len(jobs)} teams passed in {time.time() - began:.0f} seconds")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
