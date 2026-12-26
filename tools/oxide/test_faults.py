#!/usr/bin/env python3
"""Test the game's data for faults that show without playing it.

Platinum Oxide project. The gate runs this on every landing that touches the
game's data (Ian, 2026-12-26: "Let's add 1, 3, and 4"). Each rule is a fault
that once stood in the game for weeks and that a script could have named on
the first day:

  - a held item that does nothing for the Pokemon holding it;
  - a trainer who names a Pokemon that is not on the team;
  - a TM whose text is not its move's;
  - two species with one picture;
  - a picture's palette shorter than the 16 colours the game reads;
  - a line of dialogue wider than its box.

A scene that would freeze because its movement data starts at an odd address is
the build's to stop (tools/scripts/make_script_bin.sh).

What already stood when this was written, or is meant, is in faults_known.tsv
with its reason, and is counted, not failed. A new one fails. A known TM or a
known wide line carries a mark of its text, so a later edit to it is looked at
again.

    python3 tools/oxide/test_faults.py            # the check, exit 1 on a new fault
    python3 tools/oxide/test_faults.py --known    # also print the listed ones
    python3 tools/oxide/test_faults.py --prune    # drop the listed ones now fixed
    python3 tools/oxide/test_faults.py --root DIR # check another checkout's res/

To add a rule, write a function that yields (subject, what is wrong), list it
in RULES, and plant a break for it in plant(). Reads the tree only, in about
three seconds. The pictures need numpy and pillow, and are skipped with a
warning without them.
"""
import argparse
import copy
import functools
import glob
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import textfit  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
KNOWN = os.path.join(HERE, "faults_known.tsv")
TEXT_WIDTH = 27 * 8         # the message box
SAME_PICTURE = 0.97         # share of two outlines in common; the closest two species that differ share 0.91

# Moves whose type is not settled by their file, and abilities that change a move's type.
ANY_TYPE = {"MOVE_" + m for m in ("WEATHER_BALL HIDDEN_POWER JUDGMENT NATURAL_GIFT TECHNO_BLAST TERRAIN_PULSE NATURE_POWER "
                                  "METRONOME REVELATION_DANCE IVY_CUDGEL RAGING_BULL COPYCAT MIRROR_MOVE SLEEP_TALK").split()}
RETYPE = {"ABILITY_" + a for a in "PIXILATE REFRIGERATE AERILATE GALVANIZE LIQUID_VOICE NORMALIZE PROTEAN".split()}
SCREENS = {"MOVE_REFLECT", "MOVE_LIGHT_SCREEN", "MOVE_AURORA_VEIL"}
DRAINS = {"MOVE_" + m for m in ("GIGA_DRAIN MEGA_DRAIN ABSORB LEECH_LIFE HORN_LEECH DRAINING_KISS DRAIN_PUNCH OBLIVION_WING "
                                "PARABOLIC_CHARGE LEECH_SEED BITTER_BLADE DREAM_EATER STRENGTH_SAP INGRAIN AQUA_RING").split()}
ROCKS = {"ITEM_DAMP_ROCK": "MOVE_RAIN_DANCE", "ITEM_HEAT_ROCK": "MOVE_SUNNY_DAY",
         "ITEM_SMOOTH_ROCK": "MOVE_SANDSTORM", "ITEM_ICY_ROCK": "MOVE_HAIL"}
CHARGING = re.compile(r"CHARGE_TURN|CHARGE_|SOLAR|_FLY|BOUNCE|DIVE|_DIG|SKY_ATTACK|RAZOR_WIND|SKULL_BASH")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def flat(text):
    """A message as one line, without its control codes."""
    text = "".join(text) if isinstance(text, list) else text or ""
    return re.sub(r"\s+", " ", re.sub(r"\{[^}]*\}", " ", text)).strip()


def mark(*texts):
    return hashlib.sha1("|".join(texts).encode()).hexdigest()[:8]


class Tree:
    """One checkout's data, by constant."""

    def __init__(self, root):
        self.root = root
        res = os.path.join(root, "res")
        self.species = {os.path.relpath(os.path.dirname(p), os.path.join(res, "pokemon")): load(p)
                        for p in glob.glob(os.path.join(res, "pokemon", "**", "data.json"), recursive=True)}
        self.moves = {"MOVE_" + os.path.basename(os.path.dirname(p)).upper(): load(p)
                      for p in glob.glob(os.path.join(res, "moves", "*", "data.json"))}
        self.items = {"ITEM_" + os.path.basename(p)[:-5].upper(): load(p)
                      for p in glob.glob(os.path.join(res, "items", "data", "*.json"))}
        self.trainers = {"TRAINER_" + os.path.basename(p)[:-5].upper(): load(p)
                         for p in glob.glob(os.path.join(res, "trainers", "data", "*.json"))}
        self.text = {os.path.basename(p)[:-5]: load(p).get("messages", [])
                     for p in glob.glob(os.path.join(res, "text", "*.json"))}
        self.palettes = {}
        for p in glob.glob(os.path.join(res, "pokemon", "**", "*.pal"), recursive=True):
            with open(p, encoding="utf-8") as f:
                self.palettes[os.path.relpath(p, os.path.join(res, "pokemon"))] = int(f.read().split()[2])
        self.pictures = _outlines(os.path.join(res, "pokemon"))

    @functools.cached_property
    def lines(self):
        """{species: every species of its line}."""
        near = {k: set() for k in self.species}
        for k, s in self.species.items():
            for e in s.get("evolutions") or []:
                to = str(e[-1])[8:].lower()
                near[k].add(to)
                near.setdefault(to, set()).add(k)
        out = {}
        for k in near:
            seen, todo = {k}, [k]
            while todo:
                for n in near[todo.pop()] - seen:
                    seen.add(n)
                    todo.append(n)
            out[k] = seen
        return out


def _outlines(folder):
    """{side: ([species], one row of 80 x 80 filled or not each)}, or None
    without the libraries."""
    try:
        import numpy as np
        from PIL import Image
    except ImportError:
        return None
    out = {}
    for side in ("front", "back"):
        names, rows = [], []
        for p in sorted(glob.glob(os.path.join(folder, "*", f"*_{side}.png"))):
            picture = np.asarray(Image.open(p))[:80, :80]
            if picture.shape == (80, 80) and picture.any():
                names.append(os.path.basename(os.path.dirname(p)))
                rows.append((picture > 0).reshape(-1))
        out[side] = names, np.stack(rows).astype(np.float32) if rows else np.zeros((0, 6400), np.float32)
    return out


# -- the rules ---------------------------------------------------------------------------

def _useless(tree, mon):
    """Why this Pokemon's held item does nothing for it, or None."""
    item = mon.get("item")
    moves = {m for m in mon.get("moves") or [] if m and m != "MOVE_NONE"}
    species = tree.species.get(mon["species"][8:].lower())
    if not item or not moves or species is None or mon.get("form"):
        return None
    files = [tree.moves[m] for m in moves if m in tree.moves]
    types = {f["type"][5:] for f in files if f["class"] != "CLASS_STATUS"}
    # The items that strengthen one type, plates and incenses with them.
    boost = re.fullmatch(r"HOLD_EFFECT_(?:STRENGTHEN|ARCEUS)_(\w+)", tree.items.get(item, {}).get("holdEffect", ""))
    if boost:
        kind = boost[1].replace("FIGHTING", "FIGHT").replace("FIGHT", "FIGHTING")
        if kind not in types and not ANY_TYPE & moves and not RETYPE & set(species.get("abilities") or ()):
            return f"no {kind.title()} attack"
    if item == "ITEM_EVIOLITE" and not species.get("evolutions"):
        return "it cannot evolve"
    if item == "ITEM_LIGHT_CLAY" and not SCREENS & moves:
        return "no screen"
    if item == "ITEM_BIG_ROOT" and not DRAINS & moves:
        return "no draining move"
    if item in ROCKS and ROCKS[item] not in moves:
        return f"no {ROCKS[item][5:].replace('_', ' ').title()}, and the weather abilities last anyway"
    if item == "ITEM_ASSAULT_VEST" and any(f["class"] == "CLASS_STATUS" for f in files):
        return "a status move the vest forbids"
    if item == "ITEM_POWER_HERB" and not any(CHARGING.search(f.get("effect", {}).get("type", "")) for f in files):
        return "no move that charges"
    return None


def useless_items(tree):
    for name, t in tree.trainers.items():
        for mon in t["party"]:
            why = _useless(tree, mon)
            if why:
                yield f"{name} {mon['species'][8:]} {mon['item'][5:]}", why


def names_missing(tree):
    said = {k.upper().replace("_", " "): k for k in tree.species if "/" not in k}
    for name, t in tree.trainers.items():
        have = set().union(*(tree.lines.get(m["species"][8:].lower(), set()) for m in t["party"]))
        for msg in t.get("messages") or []:
            for word in sorted(set(re.findall(r"[A-Z][A-Z\u00c9'.-]{2,}", flat(msg.get("en_US"))))):
                word = word.strip(".'-")
                if said.get(word) and said[word] not in have:
                    yield f"{name} {word}", f"says it in {msg['type']}, and has none"


def tm_text(tree):
    words = lambda t: re.findall(r"[a-z0-9]+", flat(t).lower())
    for name, i in tree.items.items():
        move = tree.moves.get(i.get("teachesMove"))
        if move:
            tm, own = words(i["description"]), words(move["description"])
            if tm != own:
                yield f"{name} {mark(*tm, '|', *own)}", f"its text is not {i['teachesMove'][5:]}'s"


def shared_pictures(tree):
    if tree.pictures is None:
        return
    import numpy as np
    for side, (names, rows) in tree.pictures.items():
        both, size, done = rows @ rows.T, rows.sum(1), set()
        share = both / (size[:, None] + size[None] - both)
        for i, j in zip(*np.where(np.triu(share, 1) > SAME_PICTURE)):
            pair = tuple(sorted((names[i], names[j])))
            if pair[0] != pair[1] and pair not in done:
                done.add(pair)
                yield f"{side} {pair[0]} {pair[1]}", "one picture for two species"


def short_palettes(tree):
    for path, colours in tree.palettes.items():
        if colours < 16:
            yield path, f"{colours} colours, and the game reads 16"


def _width(line):
    total = 0
    for c in line:
        code = textfit.CMAP.get(c)
        total += textfit.WIDTHS[code - 1] if code and code <= len(textfit.WIDTHS) else 0
    return total


def wide_lines(tree):
    said = [(f"{name} {m['type']}", m.get("en_US")) for name, t in tree.trainers.items() for m in t.get("messages") or []]
    said += [(f"{bank} {m.get('id')}", m.get("en_US")) for bank, messages in tree.text.items() for m in messages]
    for where, text in said:
        text = "".join(text) if isinstance(text, list) else text or ""
        for line in re.split(r"[\n\r\f]", text):
            line = re.sub(r"\{[^}]*\}", "", line)
            if _width(line) > TEXT_WIDTH:
                yield f"{where} {mark(line)}", f"{_width(line)} pixels, over {TEXT_WIDTH}: {line[:50]}"


RULES = [
    ("useless-item", "every trainer's held item does something for its holder", useless_items),
    ("names-missing", "no trainer names a Pokemon that is not on the team", names_missing),
    ("tm-text", "each TM's text is its move's", tm_text),
    ("shared-picture", "no two species share a picture", shared_pictures),
    ("short-palette", "every Pokemon palette has its 16 colours", short_palettes),
    ("wide-line", "every line of dialogue fits its box", wide_lines),
]


def plant(tree):
    """A copy of the data with one break for each rule, and its subject: a
    rule that cannot see its own break has gone blind."""
    t = copy.copy(tree)
    t.trainers = dict(tree.trainers, TRAINER_PLANTED={
        "party": [{"species": "SPECIES_CHARIZARD", "item": "ITEM_EVIOLITE", "moves": ["MOVE_FLAMETHROWER"]}],
        "messages": [{"type": "TRMSG_PRE_BATTLE", "en_US": "Go, PIKACHU! " + "W" * 60}]})
    t.items = dict(tree.items, ITEM_PLANTED={"teachesMove": "MOVE_SURF", "description": "Not what Surf does."})
    t.palettes = dict(tree.palettes, planted=11)
    starts = {"useless-item": "TRAINER_PLANTED", "names-missing": "TRAINER_PLANTED PIKACHU", "tm-text": "ITEM_PLANTED",
              "short-palette": "planted", "wide-line": "TRAINER_PLANTED"}
    if tree.pictures is not None:
        import numpy as np
        t.pictures = {side: (names + ["planted"], np.vstack([rows, rows[:1]])) for side, (names, rows) in tree.pictures.items()}
        first = sorted((tree.pictures["back"][0][0], "planted"))
        starts["shared-picture"] = f"back {first[0]} {first[1]}"
    return t, starts


def read_known(path=KNOWN):
    """{(rule, subject): why it stands}"""
    with open(path, encoding="utf-8") as f:
        rows = [ln.rstrip("\n").split("\t") for ln in f if ln.strip() and not ln.startswith("#")]
    return {(rule, subject): why for rule, subject, why in rows}


def prune(fixed, path=KNOWN):
    with open(path, encoding="utf-8") as f:
        lines = f.readlines()
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.writelines(ln for ln in lines if tuple(ln.split("\t")[:2]) not in fixed)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Test the game's data for faults that show without playing it.")
    ap.add_argument("--known", action="store_true", help="print the known faults too")
    ap.add_argument("--prune", action="store_true", help="drop known faults that are fixed")
    ap.add_argument("--root", default=ROOT, help="the checkout to test")
    args = ap.parse_args(argv)
    tree, known = Tree(os.path.abspath(args.root)), read_known()
    broken, starts = plant(tree)
    failed, seen = 0, set()
    if tree.pictures is None:
        print("gate warning: numpy or pillow is missing, so shared pictures were not looked for")
    for rule, says, find in RULES:
        found = list(find(tree))
        new = [(s, w) for s, w in found if (rule, s) not in known]
        old = [(s, w) for s, w in found if (rule, s) in known]
        seen |= {(rule, s) for s, _ in found}
        blind = rule in starts and not any(s.startswith(starts[rule]) for s, _ in find(broken))
        failed += bool(new or blind)
        if blind:
            print(f"  FAIL  the rule \"{rule}\" no longer sees a break planted for it: fix the rule")
        print(f"  {'FAIL' if new else 'ok  '}  {says}" + (f" ({len(old)} known)" if old else ""))
        for s, w in new:
            print(f"          NEW  {s}: {w}")
        if args.known:
            for s, w in old:
                print(f"          known  {s}: {w} [{known[rule, s]}]")
    fixed = {k for k in set(known) - seen if tree.pictures is not None or k[0] != "shared-picture"}
    if fixed and args.prune:
        prune(fixed)
        print(f"dropped {len(fixed)} fixed lines from {os.path.relpath(KNOWN, ROOT)}")
    elif fixed:
        print(f"gate warning: {len(fixed)} known faults are fixed or were edited, so run "
              f"tools/oxide/test_faults.py --prune: {', '.join(sorted(s for _, s in fixed)[:5])}")
    if failed:
        print("Fix the data. One that is meant, or that waits, goes into faults_known.tsv with its reason.")
    print(f"\n{len(RULES) - failed}/{len(RULES)} rules " + ("passed" if not failed else "hold"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
