#!/usr/bin/env python3
"""The in-game names this project sets itself, kept in one place: the twelve
form species, and the six whose donor names were cut to 10 letters.

The form species (Alolan Ninetales, the Galarian forms, the two megas and the
rest) are species of their own, with their own entries in the species name
bank, and nothing at runtime turns one back into its base. Hardlove's name
bank has "-----" in those slots, so a wild catch, a trainer's Pokemon and an
evolution into one were all named "-----". They had short prefixed names from
2026-09-28 (A-NINETALS). Ian dropped the region prefix on 2026-12-24: a
regional form goes by its species' plain name, as in the official games, and
its Pokedex entry says which region it is from.

To change a spelling, edit the tables and run this script: it writes the name
into every language of the species' pokedex_data, where the build reads it.
`--check` reports any file that disagrees with the tables and exits 1.
species_import.py takes these names from here too, so a re-import cannot bring
the dashes or the cut names back.

A name may be 11 characters (SPECIES_NAME_LEN), one more than a nickname: a
Pokemon with no nickname reads its species' name from the text, so the stored
field does not limit it (src/pokemon.c, UsesSpeciesName). Every capital, digit
and the hyphen are 6 pixels wide in the game's main fonts, so 11 come to 66.
The same Latin name goes in all six languages, as the new species do.
"""
import os
import sys

import jsonstyle

FORM_NAMES = {
    "SPECIES_ALOLAN_NINETALES": "NINETALES",
    "SPECIES_GALARIAN_WEEZING": "WEEZING",
    "SPECIES_GALARIAN_RAPIDASH": "RAPIDASH",
    "SPECIES_GALARIAN_MR_MIME": "MR. MIME",
    "SPECIES_GALARIAN_ARTICUNO": "ARTICUNO",
    "SPECIES_GALARIAN_ZAPDOS": "ZAPDOS",
    "SPECIES_GALARIAN_MOLTRES": "MOLTRES",
    "SPECIES_GYARADOS_M": "M-GYARADOS",
    "SPECIES_LOPUNNY_M": "M-LOPUNNY",
    "SPECIES_HISUIAN_SLIGGOO": "SLIGGOO",
    "SPECIES_HISUIAN_GOODRA": "GOODRA",
    "SPECIES_ZYGARDE_10": "ZYGARDE-10",
}

# Names of 11 letters, which the donor cuts to 10 (CORVIKNITE, FLECHINDER).
LONG_NAMES = {
    "SPECIES_BLACEPHALON": "BLACEPHALON",
    "SPECIES_CORVIKNIGHT": "CORVIKNIGHT",
    "SPECIES_CORVISQUIRE": "CORVISQUIRE",
    "SPECIES_FLETCHINDER": "FLETCHINDER",
    "SPECIES_MEOWSCARADA": "MEOWSCARADA",
    "SPECIES_POLTEAGEIST": "POLTEAGEIST",
}

SET_NAMES = {**FORM_NAMES, **LONG_NAMES}

LANGUAGES = ("en", "fr", "de", "it", "es", "jp")
SPECIES_NAME_LEN = 11
# Characters every one of these names may use; each is in the text encoder's
# charmap and already appears in a vanilla species name.
ALLOWED = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-. ")

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))


def data_path(constant):
    folder = constant[len("SPECIES_"):].lower()
    return os.path.join(ROOT, "res", "pokemon", folder, "data.json")


def problems_with_names():
    """Names that would not fit the slot or the font."""
    out = []
    for constant, name in SET_NAMES.items():
        if len(name) > SPECIES_NAME_LEN:
            out.append("%s: %r is %d characters, over %d" % (constant, name, len(name), SPECIES_NAME_LEN))
        bad = sorted(set(name) - ALLOWED)
        if bad:
            out.append("%s: %r uses %s" % (constant, name, "".join(bad)))
    return out


def run(check):
    problems = problems_with_names()
    if problems:
        print("\n".join(problems))
        return 1
    stale = []
    for constant, name in SET_NAMES.items():
        path = data_path(constant)
        text = open(path, encoding="utf-8").read()
        new = text
        for lang in LANGUAGES:
            key = ["pokedex_data", lang, "name"]
            if jsonstyle.get_value(new, key) != name:
                new = jsonstyle.replace_value(new, key, name)
        if new != text:
            stale.append(os.path.relpath(path, ROOT))
            if not check:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(new)
    if check:
        for p in stale:
            print("name differs from form_names.py: " + p)
        return 1 if stale else 0
    for p in stale:
        print("wrote " + p)
    if not stale:
        print("nothing to do")
    return 0


if __name__ == "__main__":
    sys.exit(run("--check" in sys.argv[1:]))
