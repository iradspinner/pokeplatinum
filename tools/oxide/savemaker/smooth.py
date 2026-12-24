"""Whether the smoothed overworld is the same game with more pictures.

    python3 -m tools.oxide.savemaker.smooth [--sheets folder] [part of a map's name ...]

Plays each place twice from one saved moment, with the same buttons at the same
steps of the game, once with UNLOCK FPS on BATTLE and once on ALWAYS, and looks at the top screen
after every refresh. The second run must end on the same tile, take no longer,
and show every picture of the first in the same order. What ALWAYS adds is the
pictures in between (src/field_smooth.c). A few pictures may be missing where a
wild battle's opening wipe slides the screen apart, since its stripes fall
differently each time; --sheets shows them, plain on the left.
"""
import argparse
import os
import re

import numpy as np

from tools.oxide import save_budget
from tools.oxide.savemaker import layout
from tools.oxide.savemaker import save as writer
from tools.oxide.savemaker.make import make
from tools.oxide.savemaker.play import Game, each

BATTLE, ALWAYS = 1, 2
HALFWAY, LATE, PASSES = 0x40, 0x44, 0x48       # FieldSmooth's fields (src/field_smooth.c)
WALK = [("LEFT",), ("RIGHT", "B"), ("UP",), ("DOWN", "B"), ("RIGHT",), ("LEFT", "B"), ("DOWN",), ("UP", "B")]
HOLD = 20                                               # steps of the game a button is held, a few tiles

# name: (stop, map, x, z), then what to press before the walk
PLACES = {
    "Jubilife": (("roark", "jubilife_city", 169, 763), ()),
    "Sandgem": (("roark", "sandgem_town", 177, 847), ()),
    "Floaroma": (("gardenia", "floaroma_town", 172, 642), ()),
    "Solaceon": (("maylene", "solaceon_town", 554, 658), ()),
    "Amity Square": (("maylene", "amity_square", 38, 27), ()),
    "Verity Lakefront": (("roark", "verity_lakefront", 88, 847), ()),
    "Snowpoint": (("saturn 2", "snowpoint_city", 356, 246), ()),
    "Great Marsh": (("byron", "great_marsh_1", 57, 35), ()),
    "the Distortion World": (("cyrus 3@distortion_world_b7f#5", "distortion_world_b7f", 85, 78), ()),
}


def data(name):
    """Where this build keeps an initialised variable."""
    with open(os.path.join(save_budget.BUILD, "main.nef.xMAP"), encoding="latin-1") as f:
        return int(re.search(rf"^\s*([0-9A-F]{{8}}) \S+ \.data\s+{name}\b", f.read(), re.M).group(1), 16)


def watch(game, mode):
    """The top screen of every refresh, steps that got a halfway picture, late steps, the tile, damage."""
    from desmume.controls import Keys, keymask
    read, at = game.emu.memory.unsigned, data("sFieldSmooth")
    option = game._at(writer.PLAYER, layout.offsets()["PlayerSave.options"])
    for i, byte in enumerate((writer.OPTIONS | mode << 8).to_bytes(2, "little")):
        read[option + i] = byte

    def counts():
        return [read.read_long(at + n) for n in (HALFWAY, LATE, PASSES)]
    first, shots = counts(), []
    for i, keys in enumerate(WALK):
        mask = 0
        for key in keys:
            mask |= keymask(getattr(Keys, "KEY_" + key))
        game.emu.input.keypad_add_key(mask)
        while read.read_long(at + PASSES) < first[2] + HOLD * (i + 1) and len(shots) < 5000:
            game.emu.cycle(False)
            shots.append(game.emu.screenshot().convert("RGB").crop((0, 0, 256, 192)).tobytes())
        game.emu.input.keypad_rm_key(mask)
    tile, last = game.where(), counts()
    game.watch()
    return shots, last[0] - first[0], last[1] - first[1], tile, game.hurt


def play(name, sheets=None):
    place, before = PLACES[name]
    with Game(make(*place)[0]) as game:
        game.boot()
        for key in before:
            game.press(key, after=90)
        moment = os.path.join(game.folder, "moment.dst")
        game.emu.savestate.save_file(moment)
        plain = watch(game, BATTLE)
        game.emu.savestate.load_file(moment)
        return name, compare(name, plain, watch(game, ALWAYS), sheets)


def changes(shots):
    """The pictures in order, each once."""
    return [b for a, b in zip([None] + shots, shots) if a != b]


def close(a, b):
    """Whether two pictures differ in a line or two of the screen at most. The stripes
    of a battle's opening wipe can start a line apart between any two runs."""
    a, b = (np.frombuffer(p, np.uint8).reshape(192, 256, 3) for p in (a, b))
    return (a != b).any(axis=2).sum() <= 2 * 256


def compare(name, plain, smooth, sheets=None):
    want, got = changes(plain[0]), changes(smooth[0])
    # The last picture or two of a run are cut off by where it ends.
    want, at, nearly, missing = want[:-2], 0, 0, []
    for picture in want:
        try:
            at = got.index(picture, at) + 1
        except ValueError:
            near = [i for i in range(at, min(at + 6, len(got))) if close(got[i], picture)]
            if near:
                at, nearly = near[0] + 1, nearly + 1
                continue
            missing.append((picture, got[min(at, len(got) - 1)]))
    if sheets and missing:
        from PIL import Image
        out = Image.new("RGB", (512, 192 * min(len(missing), 4)))
        for row, pair in enumerate(missing[:4]):
            for col, picture in enumerate(pair):
                out.paste(Image.frombytes("RGB", (256, 192), picture), (256 * col, 192 * row))
        out.save(os.path.join(sheets, name.replace(" ", "-") + ".png"))
    return [
        (f"ends at {plain[3]}, and {smooth[3]} smoothed", plain[3] == smooth[3]),
        (f"{len(plain[0])} refreshes, and {len(smooth[0])} smoothed; {plain[2]} late steps, and {smooth[2]}", len(smooth[0]) <= len(plain[0]) + 2),
        (f"{len(want) - len(missing)} of {len(want)} pictures shown, {nearly} of them a line or two off", len(missing) <= len(want) // 20),
        (f"{len(got)} pictures instead of {len(want)}, {smooth[1]} of {HOLD * len(WALK)} steps smoothed", True),
        (f"memory: {smooth[4] or 'sound'}", not smooth[4]),
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*")
    ap.add_argument("--sheets")
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    args = ap.parse_args()
    names = [n for n in PLACES if not args.names or any(a.lower() in n.lower() for a in args.names)]
    failed = 0
    for name, results in each(play, [(n, args.sheets) for n in names], args.jobs):
        failed += not all(ok for _, ok in results)
        print(name)
        for what, ok in results:
            print("   ", "ok  " if ok else "FAIL", what)
    print(f"{len(names) - failed} of {len(names)} places the same game")
    return failed > 0


if __name__ == "__main__":
    raise SystemExit(main())
