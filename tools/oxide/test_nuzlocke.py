"""Check the nuzlocke rules the game keeps, by running src/nuzlocke.c itself.

The file is compiled for this computer against a small stand-in for the save
(tools/oxide/nuzlocke_test/), and the rules of docs/oxide/nuzlocke-rules.md
are checked one by one. The places, the families, the map names and the level
caps come from the game's own data. It needs gcc and a built tree, for the
generated headers and the table of base species.

    python3 tools/oxide/test_nuzlocke.py [--build build]
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "tools/oxide/nuzlocke_test"

# The game headers src/nuzlocke.c includes that the stand-in answers for.
STUBBED = ("nitro.h", "constants/heap.h", "field_battle_data_transfer.h", "field_overworld_state.h",
           "heap.h", "location.h", "map_header.h", "party.h", "pc_boxes.h", "pokemon.h", "poketch.h",
           "savedata.h", "savedata/save_table.h", "system_vars.h", "vars_flags.h")


def test_data(base_species):
    """The C tables the test reads: level caps and each map's location name."""
    caps = re.search(r"sLevelCaps\[[^\]]*\] = \{(.*?)\n\};", (ROOT / "src/system_vars.c").read_text(encoding="utf-8"), re.S)[1]
    headers = (ROOT / "include/data/map_headers.h").read_text(encoding="utf-8")
    labels = re.findall(r"\[(MAP_HEADER_\w+)\] = \{.*?\.mapLabelTextID = (\w+)", headers, re.S)
    if len(labels) < 500:
        sys.exit("cannot read the map headers any more: %d location names found" % len(labels))
    return "\n".join([
        f"#define TEST_BASE_SPECIES_FILE {json.dumps(str(base_species))}",
        "#define MAX_POKEMON_LEVEL 100",
        f"static const u8 sTestLevelCaps[] = {{{caps}\n}};",
        "static const u16 sTestMapLabels[] = {",
        *(f"    [{header}] = {label}," for header, label in labels), "};", ""])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--build", default="build")
    build = ROOT / ap.parse_args().build
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for name in STUBBED:
            (tmp / name).parent.mkdir(parents=True, exist_ok=True)
            (tmp / name).write_text('#include "stub.h"\n')
        # Copied, since a header looks for its own includes beside itself first.
        (tmp / "nuzlocke.h").write_text((ROOT / "include/nuzlocke.h").read_text(encoding="utf-8"), encoding="utf-8")
        (tmp / "test_data.h").write_text(test_data(build / "res/pokemon/pms.narc"), encoding="utf-8")
        subprocess.run(["gcc", "-std=gnu11", "-Wall", "-Wno-unused", "-Wno-sign-compare", "-Werror=implicit",
                        "-DPOKEPLATINUM_GENERATED_ENUM", f"-I{tmp}", f"-I{HERE}", f"-I{build}", f"-I{ROOT / 'include'}",
                        f"-I{ROOT}", "-o", str(tmp / "test"), str(HERE / "main.c")], check=True)
        return subprocess.run([str(tmp / "test")]).returncode


if __name__ == "__main__":
    sys.exit(main())
