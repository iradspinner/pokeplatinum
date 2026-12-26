#!/usr/bin/env python3
"""Sends out every Pokemon and every form, from both sides, and looks at it.

    python3 tools/oxide/selftest/species.py [name ...] [-j 4] [--part 1/3] [--sheets folder]

One battle for each species and form, for each gender it can have, plain and
shiny: the same Pokemon stands on both sides, so its back and its front are
seen together. The battle runs to the first choice of a move. It fails when
that never comes, when an assertion fails, when the game's memory is damaged
(Pikipek once froze the game so), or when the colours on the screen are not
those of the picture in res/pokemon. `--sheets` keeps every picture, for a
person to look over.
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

FRONT, BACK = (128, 0, 256, 112), (0, 40, 128, 144)     # where each side's Pokemon stands
ENOUGH = {"front": 0.8, "back": 0.5}                     # the message box covers the feet of a back
FOLDERS = {"sand": "sandy", "sunshine": "sunny", "east": "east_sea"}      # forms whose folder has another name
# Arceus's form is its type, which its plate sets as it comes out.
PLATES = dict(fighting="fist", flying="sky", poison="toxic", ground="earth", rock="stone", bug="insect", ghost="spooky", steel="iron", fire="flame",
              water="splash", grass="meadow", electric="zap", psychic="mind", ice="icicle", dragon="draco", dark="dread", fairy="pixie")
# Forms the weather brings out, by the weather of the map (constants/overworld_weather.h).
WEATHER = {("cherrim", 1): "HARSH_SUN", ("castform", 1): "HARSH_SUN", ("castform", 2): "RAINING", ("castform", 3): "SNOWING"}
FORMS = re.compile(r"#define (\w+?)_FORM_(\w+)\s+(\d+)$", re.M)


def forms():
    """{species name: [form's folder name or None, by form number]}"""
    out = {}
    for name, form, number in FORMS.findall((ROOT / "include/constants/forms.h").read_text()):
        if form != "COUNT" and name not in ("MOVESET", "ARCEUS"):
            out.setdefault(name.lower(), {})[int(number)] = FOLDERS.get(form.lower(), form.lower())
    out["arceus"] = {0: "base", **{engine.TYPES["TYPE_" + kind.upper()]: kind for kind in PLATES}}
    return out


def weather(name, form):
    text = (ROOT / "include/constants/overworld_weather.h").read_text()
    kind = WEATHER.get((name, form))
    return int(re.search(rf"OVERWORLD_WEATHER_{kind}\s+(\d+)", text)[1]) if kind else 0


def jobs(names):
    """[(species, form number, gender, shiny)]"""
    extra, out = forms(), []
    for key in engine.SPECIES:
        name = key[8:].lower()
        folder = ROOT / "res/pokemon" / name
        if name in ("none", "egg", "bad_egg") or not (folder / "data.json").exists() or names and name not in names:
            continue
        ratio = json.loads((folder / "data.json").read_text())["gender_ratio"]
        genders = {"GENDER_RATIO_NO_GENDER": (2,), "GENDER_RATIO_FEMALE_ONLY": (1,), "GENDER_RATIO_MALE_ONLY": (0,)}.get(ratio, (0, 1))
        for form in extra.get(name, {0: None}):
            out += [(name, form, gender, shiny) for gender in genders for shiny in (0, 1)]
    return out


def picture(name, form, gender, shiny, side):
    """{colour: pixels} of each frame the file has, or None when it has no file of that name."""
    from PIL import Image
    folder, label = ROOT / "res/pokemon" / name, forms().get(name, {}).get(form)
    options = [folder / "forms" / (label or "-") / f"{side}.png", folder / "forms/base" / f"{side}.png",
               folder / f"{'female' if gender == 1 else 'male'}_{side}.png", folder / f"{'male' if gender == 1 else 'female'}_{side}.png"]
    if form and not options[0].exists():
        return None
    path = next((p for p in options if p.exists()), None)
    if path is None:
        return None
    pal = next(p for p in (d / ("shiny.pal" if shiny else "normal.pal") for d in (path.parent, folder / "forms/base", folder / "forms", folder)) if p.exists())
    colours = [tuple(int(c) >> 3 for c in line.split()) for line in pal.read_text().split("\n")[3:19]]
    image = Image.open(path)
    out = []
    for left in range(0, image.width, 80):
        frame = collections.Counter(image.crop((left, 0, left + 80, 80)).tobytes())
        out.append(collections.Counter())
        for index, count in frame.items():
            if index & 15:                      # colour 0 is see-through
                out[-1][colours[index & 15]] += count
    return [f for f in out if f]


def share(frames, screen, box):
    """How much of the picture's own pixels, by colour, the box of the screen holds: the better of its frames."""
    seen = collections.Counter(tuple(c >> 3 for c in p) for p in screen.crop(box).getdata())
    return max(sum(min(n, seen[c]) for c, n in f.items()) / sum(f.values()) for f in frames)


RUNNER = None


def _start():
    global RUNNER, INFO
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)        # the emulator prints as it starts
    RUNNER = engine.Runner()
    INFO = int(re.search(r"^\s*([0-9A-Fa-f]{8})\s.*\bsHeapInfo\b", (engine.BUILD / "main.nef.xMAP").read_text(errors="replace"), re.M)[1], 16)


def _run(job):
    from tools.oxide.savemaker import heap
    name, form, gender, shiny = job
    found, shares, screen = [], {}, None
    try:
        me = engine.mon(name, ("splash",), form=form, gender=gender if gender < 2 else 0xFF, shiny=shiny,
                        item=PLATES[forms()[name][form]] + " plate" if name == "arceus" and form else
                        "griseous orb" if name == "giratina" and form else 0)
        result = RUNNER.play([me], [me], [], [1], max_frames=6000, weather=weather(name, form))
        RUNNER.emu.cycle(False)
        RUNNER.emu.cycle(False)
        screen = RUNNER.emu.screenshot().convert("RGB").crop((0, 0, 256, 192))
        if result.timed_out:
            found.append("the battle never asks for a move")
        found += [f"an assertion failed at {a:#x}" for a in sorted(set(result.asserts))]
        first = heap.damage(RUNNER.ram(), INFO)
        if first:                               # a block being handed out as the frame ends looks the same
            for _ in range(15):
                RUNNER.emu.cycle(False)
            again = {f.split(":")[0] for f in heap.damage(RUNNER.ram(), INFO)}
            found += [f"the game's memory is damaged: {f}" for f in first if f.split(":")[0] in again]
        for side, box in (("front", FRONT), ("back", BACK)):
            frames = picture(name, form, gender, shiny, side)
            if frames is None:
                found.append(f"no {side} picture was found to compare with")
                continue
            shares[side] = share(frames, screen, box)
            if shares[side] < ENOUGH[side]:
                found.append(f"the {side} shows {shares[side]:.0%} of its picture's colours")
        screen = screen.tobytes()
    except Exception:
        found.append(traceback.format_exc())
        screen = None
    return job, found, shares, screen


def sheets(folder, pictures):
    """Contact sheets of the top screen, 12 by 10, half size, in Pokedex order."""
    from PIL import Image, ImageDraw
    os.makedirs(folder, exist_ok=True)
    pictures.sort(key=lambda p: p[0])
    for page in range(0, len(pictures), 120):
        sheet = Image.new("RGB", (12 * 128, 10 * 84))
        for i, (_, title, raw) in enumerate(pictures[page:page + 120]):
            small = Image.frombytes("RGB", (256, 192), raw).crop((0, 0, 256, 144)).resize((128, 72))
            sheet.paste(small, (i % 12 * 128, i // 12 * 84))
            ImageDraw.Draw(sheet).text((i % 12 * 128 + 2, i // 12 * 84 + 72), title, fill="white")
        sheet.save(os.path.join(folder, f"sheet-{page // 120 + 1:02}.png"))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("names", nargs="*")
    ap.add_argument("-j", type=int, default=os.cpu_count())
    ap.add_argument("--part", default="1/1", help="2/3 plays the second third, to split the sweep between machines")
    ap.add_argument("--sheets")
    args = ap.parse_args()
    todo = jobs([n.lower() for n in args.names])
    part, of = map(int, args.part.split("/"))
    todo = todo[part - 1::of]
    place = {job: i for i, job in enumerate(todo)}
    sys.stdout.reconfigure(line_buffering=True)
    began, bad, pictures, low = time.time(), 0, [], []
    with multiprocessing.get_context("spawn").Pool(min(args.j, len(todo) or 1), _start) as pool:
        for job, found, shares, raw in pool.imap_unordered(_run, todo, 4):
            name, form, gender, shiny = job
            title = name + (f" {forms()[name][form]}" if name in forms() else "") + {0: " m", 1: " f", 2: ""}[gender] + " shiny" * shiny
            bad += bool(found)
            low += [(v, title, side) for side, v in shares.items()]
            if raw:
                pictures.append((place[job], title, raw))
            for line in found:
                print(f"FAIL  {title}: " + line.strip().replace("\n", "\n        "))
    if args.sheets:
        sheets(args.sheets, pictures)
    print("the least like their pictures: " + ", ".join(f"{t} {s} {v:.0%}" for v, t, s in sorted(low)[:12]))
    print(f"{len(todo) - bad} of {len(todo)} came out cleanly in {time.time() - began:.0f} seconds")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
