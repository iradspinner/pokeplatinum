"""Write the nuzlocke tables the game reads, from the encounter tool's data.

The game marks a place as used, lists the places in a Poketch app and shows
the level cap in force (src/nuzlocke.c). The comeback spin rolls a wild Pokemon of
a place (src/nuzlocke_spin.c). What counts as a place, which split
it belongs to and what the mini-bosses' honour caps are is already decided in
the encounter and balance tools, so this writes include/constants/nuzlocke_places.h,
include/data/nuzlocke_tables.h and include/data/nuzlocke_spin_tables.h from
them rather than keeping a second copy by hand.

A place's number is stored in the save (a bit per place, and a byte on each
Pokemon), so it can never change: tools/oxide/nuzlocke_places.tsv is the
record of the numbers given out, and a new place takes the next one.

    python3 tools/oxide/nuzlocke_tables.py           # write the files
    python3 tools/oxide/nuzlocke_tables.py --check   # fail if they are stale
"""
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from tools.oxide.encounters import dex, locations, model, progression, scripted  # noqa: E402

PLACES_HEADER = os.path.join(ROOT, "include", "constants", "nuzlocke_places.h")
SPIN_HEADER = os.path.join(ROOT, "include", "data", "nuzlocke_spin_tables.h")
HEADER = os.path.join(ROOT, "include", "data", "nuzlocke_tables.h")
NUMBERS = os.path.join(ROOT, "tools", "oxide", "nuzlocke_places.tsv")
FIGHTS = os.path.join(ROOT, "tools", "oxide", "balance", "fights.json")
SPECIES = os.path.join(ROOT, "res", "pokemon")

# The bits the game sets aside: NUZLOCKE_PLACE_VARS variables of 16 each.
PLACE_VARS = 6

# The last number is the starter's, which has a place of its own
# (NUZLOCKE_PLACE_STARTER in include/nuzlocke.h).
STARTER_NUMBER = PLACE_VARS * 16 - 1

# The starter has a place of its own that is never open or used, the
# Distortion World's Giratina is not a legal catch, and Valor Cavern is empty
# (tools/oxide/encounters/scripted_sources.json).
NOT_PLACES = {"Rowan's Briefcase", "Distortion World", "Valor Cavern"}

# Ian's split names as the engine's constants spell them.
SPLIT_CONSTANTS = {"Post": "NONE"}


def constant(name):
    """"Mt. Coronet B1F" as MT_CORONET_B1F."""
    name = name.replace("é", "e")
    return re.sub(r"[^A-Z0-9]+", "_", name.upper()).strip("_")


def places():
    """[(name, split, order)] of every capture area, in the order the player
    reaches them: by split, then by the encounter tool's route order."""
    sidecar = model.load_sidecar()
    split_of = progression.split_of(sidecar)
    areas = sidecar["areas"]
    found = {}

    def add(name, split, order):
        key = (progression.SPLITS.index(split), order)
        if name not in found or key < found[name]:
            found[name] = key

    for name, stems in locations.by_location().items():
        for stem in stems:
            if stem in split_of:
                add(name, split_of[stem], areas[stem].get("order") or 999)
    for source in scripted.load():
        name = source["capture_area"]
        if name and name not in NOT_PLACES and name not in found:
            add(name, source["split"], source["order"] or 999)
    return [(name, progression.SPLITS[split], order)
            for name, (split, order) in sorted(found.items(), key=lambda kv: (kv[1], kv[0]))]


def numbers(names):
    """{place: its number}: the recorded ones, then the next free ones."""
    out = {}
    if os.path.exists(NUMBERS):
        with open(NUMBERS, encoding="utf-8") as f:
            for line in f:
                if line.strip() and not line.startswith("#"):
                    number, name = line.rstrip("\n").split("\t")
                    out[name] = int(number)
    for name in names:
        if name not in out:
            out[name] = max(out.values(), default=0) + 1
    return out


def header_places(by_label):
    """[(map header, place)] for every map whose place is not the one its
    location name says: Mt. Coronet's five areas and the three Regi ruins."""
    names = locations.label_names()
    out = []
    for stem, uses in locations.header_uses().items():
        place = locations.location(stem)
        for header, label in uses:
            if by_label.get(label) != place:
                out.append((header, place))
    with open(os.path.join(ROOT, locations.HEADERS), encoding="utf-8") as f:
        labels = {h: names.get(m.group(1)) for h, body in locations._ENTRY.findall(f.read())
                  if (m := locations._LABEL.search(body))}
    for source in scripted.load():
        if source.get("met_as"):
            out += [(h, source["capture_area"]) for h, name in labels.items() if name == source["met_as"]]
    return sorted(set(out))


def family_roots():
    """[(species, the species its family is known by)] where the game's own
    table of base species splits a family the dupes rule counts as one."""
    base = {}
    for species in dex.lines(ROOT):
        path = os.path.join(SPECIES, species[len("SPECIES_"):].lower(), "data.json")
        with open(path, encoding="utf-8") as f:
            base[species] = json.load(f)["offspring"]
    out = {}
    for line in sorted(set(dex.lines(ROOT).values())):
        roots = sorted({base[s] for s in dex.members_of_line(ROOT, line)})
        if len(roots) > 1:
            keep = [r for r in roots if r in dex.line_base(ROOT, line)]
            keep = [r for r in keep if not r.startswith(dex.REGIONAL)] or keep
            if len(keep) != 1:
                raise SystemExit(f"{line}: no single base species among {roots}")
            out.update({r: keep[0] for r in roots if r != keep[0]})
    return sorted(out.items())


def honour_caps():
    """[(key, split, cap, beaten)] of the mini-bosses, in play order."""
    with open(FIGHTS, encoding="utf-8") as f:
        fights = json.load(f)["fights"]
    return [(x["key"], x["split"], x["honour_cap"], x["beaten"]) for x in fights if x.get("honour_cap")]


def split_constant(split):
    return f"LEVEL_CAP_SPLIT_{SPLIT_CONSTANTS.get(split, split.upper())}"


def check_wild_lines(stems):
    """Stop if a wild table holds a line that some gift, trade or static
    always gives: the comeback spin promises never to give one (Ian,
    2026-12-23), and it leaves nothing out by itself but the Ghosts."""
    sure = {}
    for source in scripted.load():
        if source["pick"] == "choice" or len(source["pool"]) == 1:
            sure.update({dex.line_of(ROOT, s): source["label"] for s in source["pool"]})
    for stem in stems:
        area = model.load_area(stem)
        for kind in area.kinds_present():
            for species, _low, _high in area.kind_slots(kind):
                if dex.line_of(ROOT, species) in sure:
                    raise SystemExit(f"{stem}: {species} is also {sure[dex.line_of(ROOT, species)]}, "
                                     "so src/nuzlocke_spin.c needs a rule that leaves it out")


def spin_tables(live):
    """[(encounter file, place, its split, its water's split)] of every wild
    table in the game, by place."""
    sidecar = model.load_sidecar()
    split_of = progression.split_of(sidecar)
    number = numbers([])
    out = []
    for name, stems in locations.by_location().items():
        for stem in stems:
            if name in live and stem in split_of and stem in locations.header_uses():
                out.append((stem, name, split_of[stem], sidecar["areas"][stem].get("water_split") or split_of[stem]))
    check_wild_lines([row[0] for row in out])
    return sorted(out, key=lambda row: (number[row[1]], row[0]))


def render_places(number):
    out = [
        "#ifndef POKEPLATINUM_CONSTANTS_NUZLOCKE_PLACES_H",
        "#define POKEPLATINUM_CONSTANTS_NUZLOCKE_PLACES_H",
        "",
        "// Written by tools/oxide/nuzlocke_tables.py from the encounter tool's data.",
        "// Change the data and run it again rather than editing this.",
        "",
        "// The number the save keeps for each place. A number is never reused or moved.",
        "enum {",
    ]
    out += [f"    PLACE_{constant(name)} = {n}," for name, n in sorted(number.items(), key=lambda kv: kv[1])]
    return "\n".join(out + ["};", "", "#endif // POKEPLATINUM_CONSTANTS_NUZLOCKE_PLACES_H", ""])


def render_spin(live):
    sidecar = model.load_sidecar()
    out = [
        "#ifndef POKEPLATINUM_DATA_NUZLOCKE_SPIN_TABLES_H",
        "#define POKEPLATINUM_DATA_NUZLOCKE_SPIN_TABLES_H",
        "",
        "// Written by tools/oxide/nuzlocke_tables.py from the encounter tool's data.",
        "// Change the data and run it again rather than editing this.",
        "",
        "// The split each way of catching in water opens in.",
    ]
    out += [f"#define {f'SPIN_{kind.upper()}_SPLIT':<20} {split_constant(progression.rod_split(sidecar, kind))}"
            for kind in ("old_rod", "good_rod", "super_rod", "surf")]
    out += ["", "// Every wild table: its place, and the splits its grass and its water are",
            "// first reached in.",
            "static const NuzlockeWildTable sWildTables[] = {"]
    out += [f"    {{ {stem}, PLACE_{constant(place)}, {split_constant(split)}, {split_constant(water)} }},"
            for stem, place, split, water in spin_tables(live)]
    return "\n".join(out + ["};", "", "#endif // POKEPLATINUM_DATA_NUZLOCKE_SPIN_TABLES_H", ""])


def render():
    rows = places()
    number = numbers([name for name, _, _ in rows])
    if max(number.values()) >= STARTER_NUMBER:
        raise SystemExit(f"{max(number.values())} places do not fit in {PLACE_VARS} variables beside the starter's")
    names = {}
    for label, text in locations.label_names().items():
        names.setdefault(text, label)
    live = {name for name, _, _ in rows}
    by_label = {label: text for label, text in locations.label_names().items() if text in live}

    out = [
        "#ifndef POKEPLATINUM_DATA_NUZLOCKE_TABLES_H",
        "#define POKEPLATINUM_DATA_NUZLOCKE_TABLES_H",
        "",
        "// Written by tools/oxide/nuzlocke_tables.py from the encounter and balance",
        "// tools' data. Change the data and run it again rather than editing this.",
        "",
        "// Every place, in the order the player reaches them. One whose name the game",
        "// does not have (Mt. Coronet's five areas) has an entry in the app's own text.",
        "static const NuzlockePlace sPlaces[] = {",
    ]
    for name, split, _ in rows:
        text = (f"FALSE, {names[name]}" if name in names
                else f"TRUE, PoketchNuzlocke_Text_{constant(name)}")
        out.append(f"    {{ PLACE_{constant(name)}, "
                   f"LEVEL_CAP_SPLIT_{SPLIT_CONSTANTS.get(split, split.upper())}, {text} }},")
    out += ["};", "", "// Maps whose place is not the one their location name says.",
            "static const NuzlockeMapPlace sMapPlaces[] = {"]
    out += [f"    {{ {header}, PLACE_{constant(place)} }}," for header, place in header_places(by_label)]
    out += ["};", "", "// Base species that count as another family for the dupes rule.",
            "static const u16 sFamilyRoots[][2] = {"]
    out += [f"    {{ {a}, {b} }}," for a, b in family_roots()]
    out += ["};", "", "// The mini-bosses' honour caps, in play order (tools/oxide/balance/fights.json).",
            "static const NuzlockeHonourCap sHonourCaps[] = {"]
    for key, split, cap, beaten in honour_caps():
        marker = beaten.get("var") or beaten["flag"]
        out.append(f"    {{ LEVEL_CAP_SPLIT_{split.upper()}, {cap}, {marker}, "
                   f"{beaten.get('at_least', 0)}, PoketchNuzlocke_Text_Fight_{key} }},")
    out += ["};", "", "#endif // POKEPLATINUM_DATA_NUZLOCKE_TABLES_H", ""]

    tsv = ["# The number the save keeps for each nuzlocke place (nuzlocke_tables.py). Never edit a number."]
    tsv += [f"{n}\t{name}" for name, n in sorted(number.items(), key=lambda kv: kv[1])]
    return {PLACES_HEADER: render_places(number), HEADER: "\n".join(out), SPIN_HEADER: render_spin(live), NUMBERS: "\n".join(tsv) + "\n"}


def main():
    stale = []
    for path, text in render().items():
        old = open(path, encoding="utf-8").read() if os.path.exists(path) else None
        if old == text:
            continue
        stale.append(os.path.relpath(path, ROOT))
        if "--check" not in sys.argv:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
    if "--check" in sys.argv:
        if stale:
            print("stale, run python3 tools/oxide/nuzlocke_tables.py: " + ", ".join(stale))
            return 1
        print("the nuzlocke tables match the encounter and balance data")
        return 0
    print("wrote " + ", ".join(stale) if stale else "nothing to change")
    return 0


if __name__ == "__main__":
    sys.exit(main())
