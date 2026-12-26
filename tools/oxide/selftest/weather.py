#!/usr/bin/env python3
"""Opens every fight of the game and compares its weather with the list's.

    python3 tools/oxide/selftest/weather.py [part of a trainer's name ...] [-j 4]

tools/oxide/encounters/fightweather.py reads each fight's weather or room out of
the game's files. This plays the same fights in the ROM: the trainer's own team,
the player's partner where the story gives one, and the weather of the map it
stands on. Each fight runs one turn in which nobody uses a move that changes the
weather, and then the battle's own field bits are read.

What it can't show is the step from the map to the battle, which happens in the
overworld: the map's weather is handed to the battle here. The save maker walks
into that one (docs/oxide/save-maker.md).
"""
import argparse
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
from teams import TWO_FOES, WITH_PARTNER, data  # noqa: E402

# The permanent bits of the field (include/constants/battle/condition.h), with
# the ones that run out after them, so a weather that would end is told apart.
FIELD = {1 << 1: "Rain", 1 << 3: "Sand", 1 << 5: "Sun", 1 << 7: "Hail", 1 << 15: "Fog",
         1 << 19: "Trick Room", 1 << 29: "Wonder Room",
         1 << 0: "Rain that ends", 1 << 2: "Sand that ends", 1 << 4: "Sun that ends", 1 << 6: "Hail that ends",
         7 << 16: "Trick Room that ends", 7 << 26: "Wonder Room that ends", 7 << 12: "Gravity"}
# Moves that bring another Pokemon in before the turn ends, and its ability with it.
LEAVES = {"U-turn", "Volt Switch", "Flip Turn", "Parting Shot", "Baton Pass", "Teleport", "Chilly Reception"}


def up(field):
    """What stands on the field. A room that never ends keeps its counter's bits too."""
    names = {name for bits, name in FIELD.items() if field & bits}
    return {n for n in names if n.removesuffix(" that ends") not in names - {n}}


def _weather_ids():
    text = (ROOT / "include/constants/overworld_weather.h").read_text()
    return {name: int(value) for name, value in re.findall(r"#define (OVERWORLD_WEATHER_\w+)\s+(\d+)", text)}


def ground(maps):
    """The weather number the overworld hands to a battle on these maps."""
    from tools.oxide.balance import splits
    from tools.oxide.encounters import fightweather
    ids = _weather_ids()
    for header in maps:
        if place := fightweather.place(header):
            name = splits.headers()[header]["weather"]
            if name in ids and place["kind"] != "Sun":
                return ids[name]
            # A calendar's column, or Flint's room: the overworld has it worked out by then.
            return {"Rain": 2, "Hail": 5, "Sun": ids["OVERWORLD_WEATHER_HARSH_SUN"], None: 0}[place["kind"]]
    return 0


def quiet_slot(stem, member):
    """The slot of a move that leaves the weather and the lead alone."""
    from tools.oxide.encounters import fightweather
    root = str(ROOT)
    moves = fightweather._members(root, stem)[member]["moves"]
    barred = LEAVES | set(fightweather.weather_moves(root))
    return next((n for n, move in enumerate(moves, 1) if move not in barred), 1)


RUNNER = None


def _start():
    global RUNNER
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)        # the emulator prints as it starts
    RUNNER = engine.Runner()


def open_fight(runner, stems, partner, weather, turns=1):
    """Fights `turns` turns against these trainers, on ground with this weather."""
    ids = [0] + [engine.TRAINERS["TRAINER_" + s.upper()] if s else 0 for s in (stems[0], partner, stems[-1])]
    kinds, foe2, ally = TRAINER, None, None
    if partner:
        kinds, foe2, ally = WITH_PARTNER, (stems[-1], 0), (partner, 0)
    elif len(stems) == 2:
        kinds, foe2 = TWO_FOES, (stems[1], 0)
    elif data("TRAINER_" + stems[0].upper())["double_battle"]:
        kinds, foe2 = TRAINER | DOUBLES, (stems[0], 1)
    else:
        ids[3] = 0
    wall = mon("blissey", ["splash"], level=100, ability="battle armor")

    def script(who):
        return [quiet_slot(*who)] * (turns + 1) if who else None
    return runner.play([wall] * 2, [], [1] * turns, script((stems[0], 0)), battle_type=kinds, trainers=tuple(ids), weather=weather,
                       ally_script=script(ally) if ally else [1] * turns if foe2 else None, foe2_script=script(foe2), press_on=True)


def _run(row):
    try:
        got = open_fight(RUNNER, row["stems"], row["partner"], row["ground"])
        if not got.turns:
            return row, None, "no turn was played: " + " / ".join(got.messages[-4:]), []
        return row, up(got.turns[0].field), "an assertion failed" if got.asserts else "", got.messages
    except Exception:
        return row, None, traceback.format_exc(), []


def rows(names=()):
    from tools.oxide.encounters import fightweather
    out = []
    for r in fightweather.table(str(ROOT)):
        if names and not any(n.lower() in " ".join(r["stems"]) for n in names):
            continue
        r["ground"] = ground(r["maps"])
        out.append(r)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("names", nargs="*")
    ap.add_argument("-j", type=int, default=os.cpu_count())
    ap.add_argument("-v", action="store_true", help="show every fight that opens in something")
    args = ap.parse_args()
    began, bad, some = time.time(), 0, 0
    jobs = rows(args.names)
    sys.stdout.reconfigure(line_buffering=True)
    with multiprocessing.get_context("spawn").Pool(min(args.j, len(jobs) or 1), _start) as pool:
        for row, seen, trouble, said in pool.imap_unordered(_run, jobs, 4):
            want = {o["kind"] for o in row["weather"]["opens"]}
            some += bool(want)
            wrong = seen != want or trouble
            bad += bool(wrong)
            title = " and ".join(row["stems"]) + (f", beside {row['partner']}" if row["partner"] else "")
            if wrong or args.v and want:
                print(f"{'FAIL' if wrong else 'pass'}  {title}: {' and '.join(sorted(seen or ())) or 'nothing'}"
                      + (f", and the list says {' and '.join(sorted(want)) or 'nothing'}" if seen != want else ""))
            if wrong:
                print("        " + (trouble or " / ".join(said[:8])).strip().replace("\n", "\n        "))
    print(f"{len(jobs) - bad} of {len(jobs)} fights open as the list says, {some} of them in a weather or a room, in {time.time() - began:.0f} seconds")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
