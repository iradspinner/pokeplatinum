"""Check the nuzlocke rules the game keeps, by running src/nuzlocke.c and
src/nuzlocke_spin.c themselves.

They are compiled for this computer against a small stand-in for the save
(tools/oxide/nuzlocke_test/), and the rules of docs/oxide/nuzlocke-rules.md
and docs/oxide/comeback-spin.md are checked one by one. The places, the
families, the map names, the level caps and the wild tables come from the
game's own data. It needs gcc and a built tree, for the generated headers, the
table of base species, the wild tables and the types.

    python3 tools/oxide/test_nuzlocke.py [--build build]
"""
import argparse
import json
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "tools/oxide/nuzlocke_test"

# The game headers the two files include that the stand-in answers for.
STUBBED = ("nitro.h", "constants/heap.h", "field_battle_data_transfer.h", "field_overworld_state.h",
           "heap.h", "location.h", "map_header.h", "party.h", "pc_boxes.h", "pokemon.h", "poketch.h",
           "savedata.h", "savedata/save_table.h", "system_vars.h", "vars_flags.h",
           "field/field_system_decl.h", "field_task.h", "narc.h", "pokedex.h", "rtc.h", "save_catchrecords.h",
           "save_player.h", "trainer_info.h")

WILD_SIZE = 424  # the size of the game's WildEncounters


def members(narc):
    """The files packed in one of the build's archives."""
    data = narc.read_bytes()
    table, count = struct.unpack_from("<IH", data, 0x14)
    spans = struct.iter_unpack("<II", data[0x1C:0x1C + 8 * count])
    names = 0x10 + table
    base = names + struct.unpack_from("<I", data, names + 4)[0] + 8
    return [data[base + start:base + end] for start, end in spans]


def test_data(base_species, build, tmp):
    """The C tables the test reads: level caps, each map's location name, and
    the wild tables and each species' types as the build packed them."""
    wild = members(build / "res/field/encounters/pl_enc_data.narc")
    if any(len(m) != WILD_SIZE for m in wild):
        sys.exit("a wild table is not %d bytes any more" % WILD_SIZE)
    (tmp / "wild.bin").write_bytes(b"".join(wild))
    # Bytes 6 and 7 of a species' record are its two types.
    (tmp / "types.bin").write_bytes(b"".join(m[6:8] for m in members(build / "res/pokemon/pl_personal.narc")))
    caps = re.search(r"sLevelCaps\[[^\]]*\] = \{(.*?)\n\};", (ROOT / "src/system_vars.c").read_text(encoding="utf-8"), re.S)[1]
    headers = (ROOT / "include/data/map_headers.h").read_text(encoding="utf-8")
    labels = re.findall(r"\[(MAP_HEADER_\w+)\] = \{.*?\.mapLabelTextID = (\w+)", headers, re.S)
    if len(labels) < 500:
        sys.exit("cannot read the map headers any more: %d location names found" % len(labels))
    return "\n".join([
        f"#define TEST_BASE_SPECIES_FILE {json.dumps(str(base_species))}",
        f"#define TEST_WILD_FILE {json.dumps(str(tmp / 'wild.bin'))}",
        f"#define TEST_TYPES_FILE {json.dumps(str(tmp / 'types.bin'))}",
        f"#define TEST_WILD_SIZE {WILD_SIZE}",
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
        for name in ("nuzlocke.h", "nuzlocke_spin.h"):
            (tmp / name).write_text((ROOT / "include" / name).read_text(encoding="utf-8"), encoding="utf-8")
        (tmp / "test_data.h").write_text(test_data(build / "res/pokemon/pms.narc", build, tmp), encoding="utf-8")
        subprocess.run(["gcc", "-std=gnu11", "-Wall", "-Wno-unused", "-Wno-sign-compare", "-Werror=implicit",
                        "-DPOKEPLATINUM_GENERATED_ENUM", f"-I{tmp}", f"-I{HERE}", f"-I{build}", f"-I{ROOT / 'include'}",
                        f"-I{ROOT}", "-o", str(tmp / "test"), str(HERE / "main.c")], check=True)
        return subprocess.run([str(tmp / "test")]).returncode


if __name__ == "__main__":
    sys.exit(main())
