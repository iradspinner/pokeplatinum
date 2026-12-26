"""How much of its time the overworld uses, place by place.

    python3 -m tools.oxide.savemaker.speed [--work] [--json file] [part of a map's name ...]

Walks the same buttons in each place with UNLOCK FPS OFF and on SMOOTH, in the
emulator's slower timing model, which is the closer of its two to a real DS.
The game takes one step every two refreshes, 526 screen lines, and `busy` is
how many of them it worked for before waiting, on average and at the 95th
percentile. `late` counts the steps that ran over, each a hitch.

--work times the emulator itself instead: milliseconds of this machine's time
for each refresh with the picture left out, which is what fast-forward feels.
It is this emulator and this machine, so only compare two builds run one after
the other on a quiet machine. OXIDE_BUILD names the build to play.

--json keeps the results and skips the places it already holds, so a survey of
the whole game can be stopped and gone on with.
"""
import argparse
import json
import os
import re
import time

import numpy as np

os.environ.setdefault("SELFTEST_JIT", "0")              # before the emulator loads

from tools.oxide.savemaker import layout, places        # noqa: E402
from tools.oxide.savemaker import save as writer        # noqa: E402
from tools.oxide.savemaker.make import make             # noqa: E402
from tools.oxide.savemaker.play import Game, each, symbol       # noqa: E402
from tools.oxide.savemaker.smooth import OFF, SMOOTH, WALK      # noqa: E402

LINES, SHOWN = 263, 192                 # screen lines in a refresh, and those with a picture
STEP = 2 * LINES
REFRESHES, WORK_REFRESHES, REPEATS = 320, 160, 4
VCOUNT = 0x04000006
# Indoors nothing comes near the limit, so a survey leaves houses out.
WIDE = re.compile("coronet|cave|victory|iron_island|forest|marsh|ruins|tunnel|path|gate|distortion|temple|stark|gym|meadow|lake")


def drive(game, refresh, held):
    """One refresh of the walk, its picture left out."""
    from desmume.controls import Keys, keymask
    mask = 0
    for key in WALK[refresh // held % len(WALK)]:
        mask |= keymask(getattr(Keys, "KEY_" + key))
    game.emu.input.keypad_update(mask)
    game.emu.skip_next_frame()
    game.emu.cycle(False)


def choose(game, mode):
    read, at = game.emu.memory.unsigned, game._at(writer.PLAYER, layout.offsets()["PlayerSave.options"])
    for i, byte in enumerate((writer.OPTIONS | mode << 8).to_bytes(2, "little")):
        read[at + i] = byte


def busy(game):
    """[(lines worked, lines lasted)] for each step of the walk."""
    memory, seen, refresh = game.emu.memory, [], 0

    def note(kind):
        def hook(address, size):
            seen.append((kind, refresh * LINES + memory.unsigned.read_short(VCOUNT)))
            return True
        return hook
    # The main loop sets the brightness first in every step, and sleeps in OS_WaitIrq.
    memory.register_exec(symbol("BrightnessController_Update", r"\.text"), note("begin"))
    memory.register_exec(symbol("OS_WaitIrq", r"\.text"), note("wait"))
    for refresh in range(REFRESHES):
        drive(game, refresh, REFRESHES // len(WALK))
    out, began = [], None
    for kind, now in seen:
        if kind == "begin":
            if began is not None:
                out.append((worked, now - began))
            worked, began, woke = 0, now, now
        elif began is not None:
            worked += now - woke
            woke = (now - SHOWN) // LINES * LINES + LINES + SHOWN       # the next vertical blank
    return out[2:]


def work(game, moment):
    """Milliseconds for each refresh, the best of a few goes at the same walk."""
    best = np.full(WORK_REFRESHES, np.inf)
    mode = game.emu.memory.unsigned.read_short(game._at(writer.PLAYER, layout.offsets()["PlayerSave.options"]))
    for _ in range(REPEATS):
        game.emu.savestate.load_file(moment)
        choose(game, mode >> 8 & 3)
        for refresh in range(WORK_REFRESHES):
            start = time.thread_time()
            drive(game, refresh, 40)
            best[refresh] = min(best[refresh], 1000 * (time.thread_time() - start))
    return best[6:]


def play(name, split, stop, timed):
    _, starts = places.Visit(name, split, stop).starts()
    tile, way = starts[len(starts) // 2]
    data = make(stop, name, *tile, face=way, party="strong", undo=places.PAST.get(name, ()))[0]
    found = {}
    with Game(data) as game:
        game.boot()
        if not game.free() or game.header() != name:
            return name, {"skipped": "a scene starts there"}
        game.repel()
        moment = os.path.join(game.folder, "moment.dst")
        game.emu.savestate.save_file(moment)
        for word, mode in (("off", OFF), ("smooth", SMOOTH)):
            game.emu.savestate.load_file(moment)
            choose(game, mode)
            if timed:
                ms = work(game, moment)
                found[word] = {"ms": round(float(ms.mean()), 2), "ms95": round(float(np.percentile(ms, 95)), 2)}
            else:
                steps = busy(game)
                lines = [worked for worked, _ in steps]
                found[word] = {"busy": round(float(np.mean(lines))), "busy95": round(float(np.percentile(lines, 95))),
                               "late": sum(lasted > STEP + 4 for _, lasted in steps)}
    return name, found


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("names", nargs="*", help="part of a map's name; none takes every place out of doors, every cave and gym")
    ap.add_argument("--work", action="store_true")
    ap.add_argument("--json")
    ap.add_argument("--jobs", type=int)
    args = ap.parse_args()
    kept = {}
    if args.json and os.path.exists(args.json):
        with open(args.json, encoding="utf-8") as f:
            kept = json.load(f)
    rows = [(name, split, stop, args.work) for name, (split, stop) in places.places().items() if name not in kept
            and (any(n in name for n in args.names) if args.names else places.OPEN_AIR.search(name) or WIDE.search(name))]
    # Two games timed at once slow each other down.
    for name, found in each(play, rows, args.jobs or (1 if args.work else os.cpu_count()), 300):
        kept[name] = found if isinstance(found, dict) else {"skipped": str(found)}
        print(f"{name:36}", "  ".join(f"{k} {v}" for k, v in kept[name].items()), flush=True)
        if args.json:
            with open(args.json, "w", encoding="utf-8") as f:
                json.dump(kept, f, indent=1)


if __name__ == "__main__":
    main()
