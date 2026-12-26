#!/usr/bin/env python3
"""Compare NARCs inside a freshly built ROM against the same NARCs in a
reference ROM, member by member. Used to prove that data imported into res/
rebuilds to exactly the bytes the reference ROM carries.

Usage:
    python3 tools/oxide/verify_narcs.py --built build/pokeplatinum.us.nds --ref BASE.nds [PATH ...]

With no PATH arguments, checks the tables the importer handles byte-for-byte,
and the overworld sprite archive.
With --encounters, checks pl_enc_data.narc field by field instead, which is what
that table needs: a few fields are deliberately not imported, so its bytes are
not expected to match.
"""
import argparse
import importlib.util
import os
import sys
import struct

import ndspy.narc
import ndspy.rom

DEFAULT = [
    "poketool/personal/pl_personal.narc",
    "poketool/personal/wotbl.narc",
    "poketool/personal/evo.narc",
    "poketool/waza/pl_waza_tbl.narc",
    # The base ROM's six overworld sprites in vanilla's dummy slots; nothing
    # checked this archive until they were found missing in play (2026-09-20).
    "data/mmodel/mmodel.narc",
    # The base ROM's visual overhaul (Ian, 2026-09-27; the inventory's
    # corrections list every member). These compare byte for byte.
    "poketool/trgra/trfgra.narc",
    "battle/graphic/pl_batt_bg.narc",
    "battle/graphic/pl_batt_obj.narc",
    "itemtool/itemdata/item_icon.narc",
    "demo/title/titledemo.narc",
    "graphic/box.narc",
    "graphic/pl_plist_gra.narc",
    "battle/graphic/pl_b_plist_gra.narc",
    "battle/graphic/batt_obj.narc",
    "wazaeffect/effectdata/waza_particle.narc",
    "poketool/pokegra/pl_pokegra.narc",
    "poketool/pokegra/pl_otherpoke.narc",
    "poketool/pokegra/height.narc",
    "poketool/poke_edit/pl_poke_data.narc",
]


def walk(folder, prefix=""):
    out = {}
    for i, name in enumerate(folder.files):
        out[prefix + name] = folder.firstID + i
    for sub, f in folder.folders:
        out.update(walk(f, prefix + sub + "/"))
    return out


def load_editcheck():
    """The re-save rules live in editcheck.py, loaded by path like the importer."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "editcheck.py")
    spec = importlib.util.spec_from_file_location("editcheck", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check_by_content(b, r, path):
    """Member by member for an archive in CONTENT_ARCHIVES, APPENDED or GROWN: a
    member passes when its bytes match, when it differs only in zero padding,
    in a GROWN archive when it begins with the reference's member, or, in a
    content archive, when it differs only as a DSPRE re-save would. Appended
    members are counted, not compared."""
    extra, extra_why = APPENDED.get(path, (0, None))
    if len(b) != len(r) + extra:
        print(f"{path}: member count {len(b)} vs {len(r)}"
              f"{f' plus {extra} appended' if extra else ''}")
        return False
    ec = None
    if path in CONTENT_ARCHIVES:
        ec = load_editcheck()
        ec.ENCRYPTED = "pokegra/" in path
    same = resaved = padded = grown = 0
    bad = []
    for i in range(len(r)):
        if b[i] == r[i]:
            same += 1
            continue
        # DSPRE pads some members with zero bytes, as the byte path allows too
        if bytes(b[i]).rstrip(b"\0") == bytes(r[i]).rstrip(b"\0"):
            padded += 1
            continue
        if path in GROWN and len(b[i]) > len(r[i]) and bytes(b[i][:len(r[i])]) == bytes(r[i]):
            grown += 1
            continue
        kind = ec.classify(b[i], r[i]) if ec else "bytes differ"
        if ec and not ec.is_edit(kind):
            resaved += 1
        else:
            bad.append((i, kind))
    note = f"; {extra} appended, {extra_why}" if extra else ""
    if padded:
        note += f"; {padded} differing only in zero padding"
    if grown:
        note += f"; {grown} grown by appended records, {GROWN[path]}"
    if bad:
        print(f"{path}: {len(bad)} members differ: {[i for i, _ in bad[:20]]}{note}")
        print(f"   first: member {bad[0][0]}, {bad[0][1]}")
        return False
    if resaved:
        print(f"{path}: {same} members identical and {resaved} matching in content "
              f"(differing only as a DSPRE re-save does){note}")
    elif padded or grown:
        print(f"{path}: {same} members identical{note}")
    else:
        print(f"{path}: identical ({same} members){note}")
    return True


def load_importer():
    """The encounter decoder lives in import_base_rom.py; importing it by path
    keeps the two tools from needing a package."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "import_base_rom.py")
    spec = importlib.util.spec_from_file_location("import_base_rom", path)
    mod = importlib.util.module_from_spec(spec)
    argv, sys.argv = sys.argv, [path]
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.argv = argv
    return mod


def check_encounters(built, ref, nb, nr):
    """Field-level check for pl_enc_data.narc, which a byte comparison cannot
    do: the importer deliberately leaves unown_table and rate_form0..4 at their
    vanilla values (see ENCOUNTER_SKIP_KEYS). Everything else must match the
    reference exactly."""
    imp = load_importer()
    path = "fielddata/encountdata/pl_enc_data.narc"
    b = ndspy.narc.NARC(built.files[nb[path]]).files
    r = ndspy.narc.NARC(ref.files[nr[path]]).files
    order = [l.strip() for l in open(os.path.join("res", "field", "encounters", "encounters.order")) if l.strip()]
    # Tables the authoring pass rewrote no longer match the base ROM on
    # purpose; --source is their check. They are skipped here, and named, so
    # this mode stays usable for the tables that still track the reference.
    authored = imp.authored_encounters()
    mismatches, skipped, authored_skipped = 0, 0, []
    for i in range(min(len(b), len(r))):
        if i < len(order) and order[i] in authored:
            authored_skipped.append(order[i])
            continue
        db, dr = imp.decode_encounter(b[i]), imp.decode_encounter(r[i])
        for key in imp.ENCOUNTER_SKIP_KEYS:
            if db[key] != dr[key]:
                skipped += 1
            del db[key], dr[key]
        if db != dr:
            mismatches += 1
            name = order[i] if i < len(order) else f"member {i}"
            want = {tuple(p): v for p, v in imp.scalar_paths(dr)}
            diffs = [f"{'.'.join(str(x) for x in p)}: built {v!r} != ref {want.get(tuple(p))!r}"
                     for p, v in imp.scalar_paths(db) if want.get(tuple(p)) != v]
            print(f"{name}: {len(diffs)} fields differ: {diffs[:4]}")
    if mismatches:
        print(f"{path}: {mismatches} of {len(b)} tables differ outside the skipped fields")
    else:
        print(f"{path}: all {len(b) - len(authored_skipped)} unauthored tables match the "
              f"reference outside the skipped fields "
              f"({skipped} skipped-field differences left at their vanilla values, as intended)")
    if authored_skipped:
        print(f"  {len(authored_skipped)} authored table(s) not compared to the base ROM "
              f"(use --source for them): {', '.join(authored_skipped[:6])}"
              + (" ..." if len(authored_skipped) > 6 else ""))
    return mismatches == 0


def check_encounters_source(built, nb):
    """M7: the built pl_enc_data.narc against res/field/encounters/*.json,
    field by field.

    The --ref check proves the build matches the base ROM, which stops being
    the truth the moment a table is authored. This proves the build matches
    the source, which is the only thing that stays authoritative. Nothing is
    skipped: the JSON is what the build wrote from, so every field, including
    unown_table and rate_form0..4, must round-trip.

    encounters.order names the 183 land tables in NARC order; the two non-land
    files (Great Marsh lookout, honey tree) are built separately and are not
    members here. The decoder is the converter run backwards and yields
    species by name, so a decoded record compares directly against the JSON
    on the keys the packed record carries (map_category is not packed).
    """
    import json
    imp = load_importer()
    path = "fielddata/encountdata/pl_enc_data.narc"
    b = ndspy.narc.NARC(built.files[nb[path]]).files
    enc_dir = os.path.join("res", "field", "encounters")
    order = [l.strip() for l in open(os.path.join(enc_dir, "encounters.order"))
             if l.strip()]
    if len(b) != len(order):
        print(f"{path}: NARC has {len(b)} members but encounters.order names "
              f"{len(order)}; comparing the first {min(len(b), len(order))}")
    mismatches = fields_checked = 0
    unpacked_keys = set()
    for i in range(min(len(b), len(order))):
        name = order[i]
        with open(os.path.join(enc_dir, name + ".json"), encoding="utf-8") as f:
            src = json.load(f)
        got = imp.decode_encounter(b[i])
        unpacked_keys |= set(src) - set(got)
        want = {tuple(p): v for p, v in imp.scalar_paths({k: src[k] for k in got})}
        have = {tuple(p): v for p, v in imp.scalar_paths(got)}
        fields_checked += len(have)
        diffs = [f"{'.'.join(str(x) for x in p)}: rom {v!r} != json {want.get(p)!r}"
                 for p, v in have.items() if want.get(p) != v]
        diffs += [f"{'.'.join(str(x) for x in p)}: missing from rom"
                  for p in want if p not in have]
        if diffs:
            mismatches += 1
            print(f"{name}: {len(diffs)} field(s) differ: {diffs[:4]}")
    if mismatches:
        print(f"{path}: {mismatches} of {len(order)} tables differ from their "
              f"source JSON")
    else:
        print(f"{path}: all {len(order)} tables match their source JSON, "
              f"{fields_checked} fields checked, nothing skipped")
    if unpacked_keys:
        print(f"  (JSON keys not in the packed record, so not compared: "
              f"{', '.join(sorted(unpacked_keys))})")
    return mismatches == 0


def check_text(built, ref, nb, nr, msgenc, charmap):
    """Field-level check for pl_msg.narc. Only the banks whose message count is
    unchanged were imported, so the expected result is: those banks match the
    reference message for message, except the handful of slots the importer
    logged as skipped."""
    import tempfile
    imp = load_importer()
    path = "msgdata/pl_msg.narc"
    b = ndspy.narc.NARC(built.files[nb[path]]).files
    r = ndspy.narc.NARC(ref.files[nr[path]]).files
    names = imp.text_bank_names()
    checked = mismatches = skipped_slots = deferred = 0
    prefixed = prefix_bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(min(len(b), len(r))):
            if b[i] == r[i]:
                continue
            new = imp.decode_text_bank(msgenc, charmap, r[i], tmp, f"{i}_ref")
            got = imp.decode_text_bank(msgenc, charmap, b[i], tmp, f"{i}_built")
            if len(new) != len(got) or i in imp.TEXT_BANKS_SKIPPED:
                deferred += 1
                # A bank Phase 4 appended to cannot be compared entry for entry
                # against a reference that predates the append, but its shared
                # prefix still has to match, and without this nothing would
                # notice a native species name or move name coming out wrong.
                # Only a bank that grew qualifies: one that shrank or was
                # rewritten has no prefix to speak of.
                if (len(got) > len(new) and i not in imp.TEXT_BANKS_SKIPPED
                        and not isinstance(imp.message_body(new[0]), tuple)):
                    prefixed += 1
                    # Entries reworded on purpose are left out
                    # (import_base_rom.py's TEXT_ENTRIES_DIVERGED).
                    intended = imp.TEXT_ENTRIES_DIVERGED.get(i, {})
                    bad = [f"[{s}] built {imp.message_body(h)!r} != ref {imp.message_body(w)!r}"
                           for s, (w, h) in enumerate(zip(new, got))
                           if s not in intended
                           and imp.message_body(w) != imp.message_body(h)
                           and not isinstance(imp.message_body(w), tuple)
                           and not isinstance(imp.message_body(h), tuple)]
                    if bad:
                        prefix_bad += 1
                        print(f"{names[i]}: {len(bad)} of the {len(new)} entries it "
                              f"shares with the reference differ: {bad[:3]}")
                continue
            if imp.text_targets(i, len(new)) is None:
                deferred += 1
                continue
            checked += 1
            bad = []
            for slot, (want, have) in enumerate(zip(new, got)):
                wv, hv = imp.message_body(want), imp.message_body(have)
                if i == imp.TEXT_BANK_TRAINER_NAMES:
                    # The base ROM carries a {TRNAME} compression tag on every
                    # trainer name; vanilla leaves it off for rivals, the
                    # Frontier brains and the five Battleground trainers, and so
                    # does trainerproc (emit_name's uncompressed_classes and
                    # uncompressed_trainers). DSPRE re-tagged the whole bank on
                    # save, so the tag is not part of any edit and the built ROM
                    # is right to follow vanilla's rule. Compare the names only.
                    wv = wv.replace("{TRNAME}", "") if isinstance(wv, str) else wv
                    hv = hv.replace("{TRNAME}", "") if isinstance(hv, str) else hv
                    # A name Oxide corrected on purpose (import_base_rom.py's
                    # TRAINERS_DIVERGED) is not expected to match the reference.
                    target = imp.trainer_json(slot)
                    stem = os.path.basename(target)[:-len(".json")] if target else None
                    if wv != hv and imp.TRAINERS_DIVERGED.get(stem, {}).get("name"):
                        continue
                if wv == hv:
                    continue
                if isinstance(wv, tuple) or isinstance(hv, tuple):
                    skipped_slots += 1  # unused slot that gained or lost text
                    continue
                bad.append(f"[{slot}] built {hv!r} != ref {wv!r}")
            if bad:
                mismatches += 1
                print(f"{names[i]}: {len(bad)} messages differ: {bad[:3]}")
    print(f"{path}: {checked} imported banks checked, {mismatches} with unexpected differences; "
          f"{skipped_slots} unused slots left empty and {deferred} banks deferred, both as intended")
    print(f"{path}: of the deferred, {prefixed} grew in Phase 4 and were compared on the "
          f"entries they still share with the reference; {prefix_bad} disagree")
    return mismatches == 0 and prefix_bad == 0


def check_map_headers(built, ref):
    """sMapHeaders lives in arm9, not a NARC, and sits at a different address in
    every build, so both copies are located by content before being compared."""
    imp = load_importer()
    a, b = built.arm9, ref.arm9
    count = sum(1 for line in open(os.path.join("include", "data", "map_headers.h"))
                if line.startswith("    [MAP_HEADER_"))
    oa, ob = imp.find_map_header_table(a, count), imp.find_map_header_table(b, count)
    maps = imp.load_enum("map_headers")
    bad, intended = [], []
    for i in range(count):
        ha = a[oa + i * imp.MAP_HEADER_SIZE : oa + (i + 1) * imp.MAP_HEADER_SIZE]
        hb = b[ob + i * imp.MAP_HEADER_SIZE : ob + (i + 1) * imp.MAP_HEADER_SIZE]
        if ha == hb:
            continue
        allowed = MAP_HEADERS_DIVERGED.get(maps.get(i), ((), ""))[0]
        if allowed and all(ha[k] == hb[k] for k in range(imp.MAP_HEADER_SIZE) if k not in allowed):
            intended.append(maps.get(i))
        else:
            bad.append(i)
    if bad:
        print(f"sMapHeaders: {len(bad)} of {count} headers differ: "
              f"{[maps.get(i, i) for i in bad[:6]]}")
    else:
        print(f"sMapHeaders: all {count} headers identical to the reference"
              + (f", apart from {len(intended)} changed on purpose ({', '.join(intended)})"
                 if intended else ""))
    return not bad


def check_land_data(built, ref, nb, nr, reg=None):
    """land_data.narc against the reference, member by member. A member may
    differ only at the tiles tools/oxide/land_data_diverged.json records (the
    registry mapperm.py writes), and there it must hold exactly the recorded
    behaviour with every other bit of the tile unchanged. Everything else in
    the member (props, terrain model, heights) must be byte-identical, unless
    the registry says tall grass is drawn there: then mapgrass.py draws it on
    the reference's member too, and the result must be the built one."""
    import json
    import mapgrass
    path = "fielddata/land_data/land_data.narc"
    b = ndspy.narc.NARC(built.files[nb[path]]).files
    r = ndspy.narc.NARC(ref.files[nr[path]]).files
    order = [l.strip() for l in open(os.path.join("res", "field", "maps", "data", "map_data.order")) if l.strip()]
    reg_path = os.path.join("tools", "oxide", "land_data_diverged.json")
    if reg is None:
        reg = json.load(open(reg_path, encoding="utf-8")) if os.path.exists(reg_path) else {}
    behaviour = {}
    src = open(os.path.join("include", "constants", "field", "map_tile_behaviors.h")).read()
    value = -1
    for line in src[src.index("{") + 1:src.index("}")].splitlines():
        line = line.split("//")[0].strip().rstrip(",")
        if not line:
            continue
        if "=" in line:
            name, v = (s.strip() for s in line.split("="))
            value = int(v, 0)
        else:
            name, value = line, value + 1
        behaviour[name] = value
    bad, intended = [], []
    if len(b) != len(r):
        bad.append(f"{len(b)} members against the reference's {len(r)}")
    for i in range(min(len(b), len(r))):
        name = order[i][:-len(".bin")] if i < len(order) else f"member {i}"
        entry = reg.get(name)
        expected = bytearray(r[i])
        if entry:
            for tile, change in entry["tiles"].items():
                lx, lz = (int(v) for v in tile.split(","))
                o = 16 + (lz * 32 + lx) * 2
                v = struct.unpack_from("<H", expected, o)[0]
                struct.pack_into("<H", expected, o, (v & 0xFF00) | behaviour[change["to"]])
            if "drawn" in entry:
                try:
                    expected = mapgrass.lay_member(bytes(expected), entry)[0]
                except ValueError as e:
                    bad.append(f"{name}: no grass can be drawn on the reference's map, {e}")
                    continue
        if bytes(expected) == bytes(b[i]):
            if entry:
                intended.append(f"{name} ({len(entry['tiles'])} tiles{', drawn' if 'drawn' in entry else ''})")
            continue
        bad.append(name + (" differs beyond its registered tiles" if entry else " differs"))
    if bad:
        print(f"{path}: {len(bad)} members differ unexpectedly: {bad[:6]}")
    else:
        print(f"{path}: all {len(b)} members identical to the reference"
              + (f", apart from registered tile behaviours in {', '.join(intended)}" if intended else ""))
    return not bad


# Map headers that no longer match the base ROM on purpose, each with the byte
# offsets allowed to differ and why. Offsets are into the 24-byte MapHeader
# (include/map_header.h): 14 and 15 are wildEncountersArchiveID.
MAP_HEADERS_DIVERGED = {
    "MAP_HEADER_SNOWPOINT_CITY": (range(14, 16), "fishing in Snowpoint City reads "
                                  "encounters_snowpoint_city, the encounter track's rods "
                                  "table (Ian, 2026-09-25)"),
    "MAP_HEADER_AMITY_SQUARE": (range(14, 16), "Amity Square's new grass reads "
                                "encounters_amity_square (Ian, 2026-09-27)"),
    "MAP_HEADER_VERITY_LAKEFRONT": (range(14, 16), "Verity Lakefront's new grass reads "
                                    "encounters_verity_lakefront (Ian, 2026-09-27)"),
    "MAP_HEADER_SANDGEM_TOWN": (range(14, 16), "Sandgem Town's new grass, in place of its gift "
                                "clown, reads encounters_sandgem_town (Ian, 2026-09-27)"),
    "MAP_HEADER_JUBILIFE_CITY": (range(14, 16), "Jubilife City's new grass, in place of its gift "
                                 "clown, reads encounters_jubilife_city (Ian, 2026-09-27)"),
    "MAP_HEADER_FLOAROMA_TOWN": (range(14, 16), "Floaroma Town's new grass, in place of its gift "
                                 "clown, reads encounters_floaroma_town (Ian, 2026-09-27)"),
    "MAP_HEADER_SOLACEON_TOWN": (range(14, 16), "Solaceon Town's new grass, in place of its gift "
                                 "clown, reads encounters_solaceon_town (Ian, 2026-09-27)"),
    # Byte 18 is mapLabelTextID, the location name a gift or catch is met at.
    "MAP_HEADER_FUEGO_IRONWORKS_BUILDING": (range(18, 19), "the building takes a location "
                                            "name of its own, Ironworks Hall, so it is a "
                                            "capture apart from the yard (Ian, 2026-09-27)"),
    # Bytes 18 and 19 are mapLabelTextID and mapLabelWindowID: each floor of the
    # Lost Tower reads "Lost Tower" in an indoor window, as the Old Chateau does,
    # where vanilla gave it Route 209's name and sign.
    "MAP_HEADER_ROUTE_209_LOST_TOWER_1F": (range(18, 20), "the Lost Tower takes a location "
                                           "name of its own, a capture apart from Route 209 (Ian, 2026-10-31)"),
    "MAP_HEADER_ROUTE_209_LOST_TOWER_2F": (range(18, 20), "the Lost Tower takes a location "
                                           "name of its own, a capture apart from Route 209 (Ian, 2026-10-31)"),
    "MAP_HEADER_ROUTE_209_LOST_TOWER_3F": (range(18, 20), "the Lost Tower takes a location "
                                           "name of its own, a capture apart from Route 209 (Ian, 2026-10-31)"),
    "MAP_HEADER_ROUTE_209_LOST_TOWER_4F": (range(18, 20), "the Lost Tower takes a location "
                                           "name of its own, a capture apart from Route 209 (Ian, 2026-10-31)"),
    "MAP_HEADER_ROUTE_209_LOST_TOWER_5F": (range(18, 20), "the Lost Tower takes a location "
                                           "name of its own, a capture apart from Route 209 (Ian, 2026-10-31)"),
}


# Members that no longer match the base ROM on purpose. Phase 4 changes the game
# beyond what the base ROM had, so "identical to the base ROM" stops being the
# truth for these. Each entry names the members, the byte offsets allowed to
# differ, and why; a listed member that differs anywhere else still fails, and an
# unlisted member that differs at all still fails. Same idea as bulk_scripts.py's
# DIVERGED and import_base_rom.py's AUTHORED.
# The 95 native damaging moves that lacked the King's Rock flag, by move id.
# The new moves all carry it, so Ian gave it to these too (2026-09-22).
KINGS_ROCK_NATIVES = {
    7, 8, 9, 12, 23, 29, 32, 34, 40, 41, 44, 51, 52, 53, 58, 59, 60, 61, 62,
    68, 71, 72, 84, 85, 87, 90, 93, 94, 122, 123, 124, 125, 126, 132, 138,
    141, 145, 146, 157, 158, 161, 162, 168, 172, 181, 188, 189, 190, 192,
    196, 202, 209, 217, 221, 223, 228, 231, 232, 242, 243, 246, 247, 248,
    249, 252, 257, 263, 264, 265, 276, 282, 290, 295, 296, 299, 302, 304,
    305, 306, 310, 317, 323, 326, 329, 343, 353, 363, 364, 368, 374, 394,
    405, 411, 412, 448,
}

# The native moves given their modern power, accuracy or PP from hg-engine's
# Generation 9 data (the staples survey's answer 1, Ian, 2026-09-26), by move
# id and by field. Only fields still at their vanilla value were changed, so
# none of these bytes is one the base ROM set on purpose.
MODERN_POWER_NATIVES = {
    22, 26, 33, 37, 42, 53, 56, 57, 58, 59, 80, 83, 85, 87, 126, 130, 136,
    152, 168, 202, 210, 248, 250, 257, 265, 295, 296, 309, 314, 315, 317, 328,
    330, 331, 333, 343, 353, 358, 364, 387, 389, 396, 406, 408, 409, 412, 434,
    437, 448, 463,
}
MODERN_ACCURACY_NATIVES = {
    18, 20, 35, 46, 128, 178, 184, 198, 261, 309, 353, 375, 441, 463,
}
MODERN_PP_NATIVES = {
    22, 26, 37, 66, 80, 128, 130, 136, 141, 168, 200, 248, 317, 326, 343, 403,
    409,
}
# Barrier and Tailwind cut to 1 PP like the base ROM's other setup moves
# (Ian, 2026-09-26, answering the native-moves report).
SETUP_PP_NATIVES = {112, 366}
# Every other native setup move brought into the same 1 to 3 PP band (Ian,
# 2026-09-27, the Kaizo comparison's answer 2): Double Team, Harden, Focus
# Energy, Stockpile, Cosmic Power, Bulk Up, Acupressure and Defend Order.
KAIZO_SETUP_PP_NATIVES = {104, 106, 116, 254, 322, 339, 367, 455}
# The stat-lowering status moves at Kaizo's low PP (Ian, 2026-09-27, answer 3):
# Screech, Charm, Sweet Scent, Feather Dance, Fake Tears, Metal Sound, Tickle
# and Captivate.
KAIZO_DEBUFF_PP_NATIVES = {103, 204, 230, 297, 313, 319, 321, 445}
# The rest of the stat-lowering status moves at 5 PP and Defog at 1 (Ian's
# values of 2026-10-15 for his ruling of 2026-10-02): Growl, String Shot,
# SmokeScreen, Kinesis, Flash, Cotton Spore and Scary Face, and Defog.
# Venom Drench, Play Nice, Confide, Baby-Doll Eyes, Noble Roar and Tearful
# Look went to 5 with them; as Oxide's own moves (471 and up) they are
# counted, not compared.
RULING_DEBUFF_PP_NATIVES = {45, 81, 108, 134, 148, 178, 184, 432}
# The native moves whose priority changed after Generation 4, at the modern
# value (Ian, 2026-09-27, answer 4), read from the vendored calculator's
# Generation 9 data: Protect, Detect and Endure +4, Extreme Speed +2, Fake
# Out +3, Follow Me +2.
MODERN_PRIORITY_NATIVES = {182, 197, 203, 245, 252, 266}
# Drill Peck, Megahorn, X-Scissor, Power Whip and Dragon Claw given a high
# critical-hit ratio, Slash's effect in place of a plain hit (Ian, 2026-09-27).
HIGH_CRITICAL_NATIVES = {65, 224, 337, 404, 438}
# The weak signature attacks raised to 80 to 90 power (Ian, 2026-09-27):
# Octazooka, Needle Arm, Crush Claw, Poison Tail, Mirror Shot, Magnet Bomb.
KAIZO_POWER_NATIVES = {190, 302, 306, 342, 429, 443}
# 100 accuracy for the unreliable mid attacks (Ian, 2026-09-27): Hyper Fang,
# Octazooka, Sky Uppercut, Dragon Rush, Rock Climb, Double Hit.
KAIZO_ACCURACY_NATIVES = {158, 190, 327, 407, 431, 458}

# Ian's retypes from the original pick-list (2026-09-29), by dex number:
# Charizard, Ninetales, Larvitar, Pupitar, Tyranitar (Dark first), Sceptile,
# Masquerain, Trapinch, Vibrava, Flygon, Milotic, Glalie, Luxray, Electivire,
# Uxie, Mesprit and Azelf.
PICK_LIST_RETYPES = {
    6, 38, 246, 247, 248, 254, 284, 328, 329, 330, 350, 362, 405, 466,
    480, 481, 482,
}

# The blind buff review's stat changes (Ian, 2026-09-29), by dex number: the
# sheet's slips (Fearow, Kadabra's bulk, Tentacruel, Graveler, Weezing,
# Noctowl, Skarmory, Cascoon, Banette) and section B (Delibird, Kricketune,
# Mawile, Quagsire).
BUFF_REVIEW_STATS = {22, 64, 73, 75, 110, 164, 195, 225, 227, 268, 303, 354, 402}

# The review's second answers (Ian, 2026-09-29): Tangela, Politoed, Donphan and
# Rotom (Kaizo's appliance numbers, since its forms come after Fantina's split),
# halfway to Kaizo for Articuno and Suicune,
# and Kaizo's numbers for the species the player cannot catch, so trainer teams
# carried over from Kaizo fight as they did there.
BUFF_REVIEW_SECOND_STATS = {114, 144, 186, 232, 245, 479}
KAIZO_TRAINER_STATS = {39, 51, 83, 88, 165, 167, 174, 243, 244}
# The variants Ian took from the scores (2026-09-29): sections C and D and
# Houndoom's line.
BUFF_REVIEW_VARIANT_STATS = {67, 87, 93, 99, 111, 119, 171, 185, 229, 247, 272, 337, 338, 400, 414, 444}

# The move reworks Ian accepted on 2026-10-06 (docs/oxide/learnset-rewrite.md,
# "1. The move reworks"; the numbers are in the standing rulings), by move id.
# Hyper Beam, Giga Impact, Rock Wrecker, Roar of Time.
REWORK_RECHARGE_TO_RECOIL = {63, 416, 439, 459}
# Blast Burn, Hydro Cannon, Frenzy Plant.
REWORK_STARTER_ULTIMATES = {307, 308, 338}
# Sky Attack.
REWORK_SKY_ATTACK = {143}
# Skull Bash (Ian, 2026-12-25).
REWORK_SKULL_BASH = {130}
# Dig and Dive.
REWORK_DIG_DIVE = {91, 291}
# The two to five hit moves below 25 a hit: Double Slap, Comet Punch, Fury
# Attack, Spike Cannon, Barrage, Fury Swipes, Arm Thrust.
REWORK_MULTI_HIT_25 = {3, 4, 31, 131, 140, 154, 292}
# Fury Cutter.
REWORK_FURY_CUTTER = {210}
# Triple Kick, on Fury Cutter's rising effect since 2026-10-12.
REWORK_TRIPLE_KICK = {167}
# The rampage moves: Thrash, Petal Dance, Outrage, Uproar.
REWORK_RAMPAGE = {37, 80, 200, 253}

# The natives whose wild ones held an evolution item until Ian took them off:
# an evolution item is never a matter of luck (2026-12-24).
# test_rulings.py's "wild-evolution-items" rule keeps every species clear.
WILD_EVOLUTION_ITEMS_REMOVED = {
    15, 35, 36, 61, 62, 72, 73, 80, 81, 82, 113, 116, 117, 125, 126, 147,
    148, 149, 170, 171, 173, 186, 199, 208, 211, 222, 230, 239, 240, 242,
    297, 299, 304, 305, 306, 315, 318, 319, 337, 338, 367, 368, 369, 374,
    375, 376, 406, 407, 416, 436, 437, 440, 451, 452, 462, 466, 467, 476,
}

DIVERGED = {
    "poketool/personal/pl_personal.narc": [
        {
            "offsets": (12, 13, 14, 15),  # common held item, rare held item
            "members": WILD_EVOLUTION_ITEMS_REMOVED,
            "why": "no wild Pokemon holds an evolution item (Ian, 2026-12-24)",
        },
        {
            "offsets": (6, 7),  # type1, type2
            "members": {35, 36, 39, 40, 122, 173, 174, 175, 176, 183, 184,
                        209, 210, 280, 281, 282, 298, 303, 439, 468}
                       | PICK_LIST_RETYPES,
            "why": "twenty species retyped to Fairy (Phase 4 element 1, commit 64021978c), "
                   "and seventeen retyped from the original pick-list (Ian, 2026-09-29)",
        },
        {
            "offsets": (4, 5),  # Sp. Atk, Sp. Def
            "members": {11, 14, 292},
            "why": "the base ROM's slips in Metapod's, Kakuna's and Shedinja's special "
                   "stats, corrected to Ian's change sheet (2026-09-29; import_base_rom.py's "
                   "BASE_STATS_DIVERGED)",
        },
        {
            "offsets": (0, 1, 2, 3, 4, 5),  # HP, Atk, Def, Speed, Sp. Atk, Sp. Def
            "members": BUFF_REVIEW_STATS,
            "why": "the blind buff review (Ian, 2026-09-29): the sheet's slips, and the "
                   "high-confidence stat changes (import_base_rom.py's BASE_STATS_DIVERGED)",
        },
        {
            "offsets": (0, 1, 2, 3, 4, 5),
            "members": BUFF_REVIEW_SECOND_STATS | KAIZO_TRAINER_STATS,
            "why": "the buff review's second answers, and Kaizo's numbers for the species "
                   "the player cannot catch (Ian, 2026-09-29)",
        },
        {
            "offsets": (0, 1, 2, 3, 4, 5),
            "members": BUFF_REVIEW_VARIANT_STATS,
            "why": "the buff review's variants Ian took from their scores (2026-09-29; "
                   "docs/oxide/archive/reviews/buff-review/scores.md)",
        },
        {
            "offsets": (6, 7),  # type1, type2
            "members": {181},
            "why": "Ampharos to Electric/Dragon, a buff review variant (Ian, 2026-09-29)",
        },
        {
            "offsets": (6, 7),  # type1, type2
            "members": {333, 334, 370},
            "why": "the buff review's Fairy retypes: Swablu Fairy/Flying, Altaria "
                   "Dragon/Fairy, Luvdisc Water/Fairy (Ian, 2026-09-29)",
        },
        {
            "offsets": (0, 1, 2, 3, 4, 5),  # HP, Atk, Def, Speed, Sp. Atk, Sp. Def
            "members": {38},
            "why": "Ninetales as the slow special caster beside Alolan Ninetales, the "
                   "alternate forms' stat pass (Ian, 2026-11-02; "
                   "docs/oxide/alternate-forms-stats.md)",
        },
    ],
    # A list when more than one change touches the archive; a member passes if
    # every byte it differs at is allowed by some entry that lists it.
    "poketool/waza/pl_waza_tbl.narc": [
        {
            "offsets": (4,),  # type
            "members": {186, 204, 236},
            "why": "Charm, Sweet Kiss and Moonlight retyped to Fairy (Phase 4 element 1)",
        },
        {
            "offsets": (11,),  # flags
            "members": KINGS_ROCK_NATIVES,
            "why": "native damaging moves given the King's Rock flag (Ian, 2026-09-22)",
        },
        {
            "offsets": (11,),  # flags
            "members": {424},
            "why": "Fire Fang loses the Snatch flag the base ROM gave it, which only a "
                   "status move can use (element 4's QA leftovers, 2026-09-30)",
        },
        {
            "offsets": (8, 9),  # range
            "members": {139},
            "why": "Poison Gas hits both foes, not the partner too (Ian, 2026-09-22)",
        },
        {
            "offsets": (8, 9),  # range
            "members": {178},
            "why": "Cotton Spore hits both foes (Ian, 2026-09-27, the Kaizo comparison)",
        },
        {
            "offsets": (3,),  # power
            "members": MODERN_POWER_NATIVES,
            "why": "native moves given their modern power (Ian, 2026-09-26)",
        },
        {
            "offsets": (5,),  # accuracy
            "members": MODERN_ACCURACY_NATIVES,
            "why": "native moves given their modern accuracy (Ian, 2026-09-26)",
        },
        {
            "offsets": (6,),  # pp
            "members": MODERN_PP_NATIVES,
            "why": "native moves given their modern PP (Ian, 2026-09-26)",
        },
        {
            "offsets": (6,),  # pp
            "members": SETUP_PP_NATIVES,
            "why": "Barrier and Tailwind cut to 1 PP as setup moves (Ian, 2026-09-26)",
        },
        {
            "offsets": (6,),  # pp
            "members": KAIZO_SETUP_PP_NATIVES,
            "why": "the other native setup moves cut to 1 to 3 PP (Ian, 2026-09-27)",
        },
        {
            "offsets": (6,),  # pp
            "members": KAIZO_DEBUFF_PP_NATIVES,
            "why": "the stat-lowering status moves cut to 2 to 6 PP (Ian, 2026-09-27)",
        },
        {
            "offsets": (6,),  # pp
            "members": RULING_DEBUFF_PP_NATIVES,
            "why": "the rest of the stat-lowering status moves at 5 PP and Defog at 1 "
                   "(Ian's values of 2026-10-15 for his ruling of 2026-10-02)",
        },
        {
            "offsets": (10,),  # priority
            "members": MODERN_PRIORITY_NATIVES,
            "why": "native moves given their modern priority (Ian, 2026-09-27)",
        },
        {
            "offsets": (0, 1),  # effect
            "members": HIGH_CRITICAL_NATIVES,
            "why": "five attacks given a high critical-hit ratio (Ian, 2026-09-27)",
        },
        {
            "offsets": (3,),  # power
            "members": KAIZO_POWER_NATIVES,
            "why": "six weak attacks raised to 80 to 90 power (Ian, 2026-09-27)",
        },
        {
            "offsets": (5,),  # accuracy
            "members": KAIZO_ACCURACY_NATIVES,
            "why": "six mid attacks given 100 accuracy (Ian, 2026-09-27)",
        },
        {
            "offsets": (3,),  # power
            "members": {141},
            "why": "Leech Life at its modern 80 power, over the base ROM's 65 (Ian, 2026-09-26)",
        },
        {
            "offsets": (3,),  # power
            "members": {228},
            "why": "Pursuit at 60 power, over the base ROM's 40 (Ian, 2026-11-01)",
        },
        {
            "offsets": (3, 7),  # power, effect chance
            "members": {305},
            "why": "Poison Fang takes Kaizo's 90 power and 40% bad-poison chance, over the "
                   "base ROM's 75 and 30% (Ian, 2026-10-06)",
        },
        {
            "offsets": (0, 1, 3, 5),  # effect, power, accuracy
            "members": REWORK_RECHARGE_TO_RECOIL,
            "why": "Hyper Beam, Giga Impact, Rock Wrecker and Roar of Time at 180 power and "
                   "100 accuracy, with half the damage as recoil in place of the recharge "
                   "turn (the move reworks, Ian, 2026-10-06)",
        },
        {
            "offsets": (0, 1, 5, 7),  # effect, accuracy, effect chance
            "members": REWORK_STARTER_ULTIMATES,
            "why": "Blast Burn, Frenzy Plant and Hydro Cannon at 95 accuracy with Kaizo's "
                   "recoil and status in place of the recharge turn (the move reworks, "
                   "Ian, 2026-10-06)",
        },
        {
            "offsets": (0, 1, 3, 7),  # effect, power, effect chance
            "members": REWORK_SKY_ATTACK,
            "why": "Sky Attack in one turn at 120 power, with a third as recoil and a 20% "
                   "paralysis (the move reworks, Ian, 2026-10-06)",
        },
        {
            "offsets": (0, 1, 3),  # effect, power
            "members": REWORK_SKULL_BASH,
            "why": "Skull Bash in one turn at 95 power, raising Defense as it lands "
                   "(Ian, 2026-12-25)",
        },
        {
            "offsets": (0, 1, 3),  # effect, power
            "members": REWORK_DIG_DIVE,
            "why": "Dig at 60 and Dive at 80 as plain one turn hits (the move reworks, "
                   "Ian, 2026-10-06)",
        },
        {
            "offsets": (3,),  # power
            "members": REWORK_MULTI_HIT_25,
            "why": "every two to five hit move at 25 a hit (the move reworks, Ian, 2026-10-06)",
        },
        {
            "offsets": (0, 1, 3, 5),  # effect, power, accuracy
            "members": REWORK_FURY_CUTTER,
            "why": "Fury Cutter as three hits rising by 10, at 100 accuracy (the move "
                   "reworks, Ian, 2026-10-06), from 10 since 2026-10-12 (Ian): 10, 20, 30",
        },
        {
            "offsets": (0, 1, 3),  # effect, power
            "members": REWORK_TRIPLE_KICK,
            "why": "Triple Kick on Fury Cutter's rising effect from 20: 20, 30, 40, still "
                   "at 90 accuracy a hit (Ian, 2026-10-12)",
        },
        {
            "offsets": (6,),  # pp
            "members": {180},
            "why": "Spite at 5 PP, inside the 3 to 6 of the stat-lowering moves (the move "
                   "reworks, Ian, 2026-10-06)",
        },
        {
            "offsets": (0, 1, 3, 7, 8, 9),  # effect, power, effect chance, range
            "members": REWORK_RAMPAGE,
            "why": "the rampage moves in one turn with no lock: Thrash, Petal Dance and "
                   "Outrage as Kaizo has them, Uproar at 100 with a 20% confusion (the move "
                   "reworks, Ian, 2026-10-06)",
        },
        {
            "offsets": (5,),  # accuracy
            "members": {198},
            "why": "Bone Rush at 100 accuracy, over the base ROM's 90 (Ian's answer to the "
                   "move reworks' report, relayed 2026-10-07)",
        },
    ],
}


def diverged_rules(path):
    """DIVERGED's entries for path, always as a list."""
    rule = DIVERGED.get(path, [])
    return rule if isinstance(rule, list) else [rule]


def diverged_why(path):
    return "; ".join(r["why"] for r in diverged_rules(path))


# The three per-species archives are built from one registry, in this order:
# nothing, the species, EGG, BAD_EGG, the twelve alternate-form records, then
# the new species' forms (NEW_FORM_RECORDS). Phase 4 element 3 inserted 159 species before EGG, and Meloetta one more, so
# everything after the natives sits at a different index from the reference
# ROM's. This maps a reference index onto the built one so the two can still
# be compared.
SPECIES_ARCHIVES = ("poketool/personal/pl_personal.narc",
                    "poketool/personal/evo.narc",
                    "poketool/personal/wotbl.narc")

# The sixteen natives whose trade evolutions (methods 5 and 6) element 8
# stripped: the base ROM had already given each a level-up route to the same
# species, so the trade entry was unreachable in single player. Scyther (123)
# is also one of element 3's seven.
TRADE_EVOLUTIONS_STRIPPED = {
    61, 64, 67, 75, 79, 93, 95, 112, 117, 123, 125, 126, 137, 233, 356, 366,
}

# Whole members of a species archive that no longer match the reference on
# purpose, where the difference is not confined to a few byte offsets the way
# DIVERGED's entries are. Keyed by the reference's member index.
# The natives that lose a weather move from their level-up list, because the
# player never sets weather (Ian, 2026-09-26; the moves half, 2026-09-30).
# Species the player cannot own keep theirs for trainers.
# tools/oxide/balance/weather_moves.py made the change and keeps the census.
WEATHER_LEVEL_UP_REMOVED = {
    7, 8, 9, 60, 61, 79, 80, 95, 126, 131, 144, 145, 146, 183, 184, 194, 195,
    208, 240, 245, 246, 247, 248, 270, 273, 299, 328, 329, 330, 350, 351, 361,
    362, 363, 364, 365, 420, 421, 422, 423, 437, 443, 444, 445, 456, 457, 467,
    470, 471, 473, 476, 478, 490,
}

DIVERGED_MEMBERS = {
    "poketool/personal/wotbl.narc": {
        # Every member: the learnset rewrite authors every level-up list, so
        # no list is held to the base ROM's any more.
        "all": True,
        "members": {215, 228, 229} | WEATHER_LEVEL_UP_REMOVED,
        "why": "the learnset rewrite of 2026-10-06 authors every level-up list "
               "(tools/oxide/balance/learnrewrite.py, checked by learncheck.py "
               "and test_learnrewrite.py); before it, Beat Up left the game "
               "(Ian, 2026-09-26) and 53 species the player can own lost their "
               "weather moves (Ian, 2026-09-26 and 2026-09-30)",
    },
    "poketool/personal/evo.narc": {
        "members": {57, 123, 130, 133, 194, 370, 428,
                    42, 113, 172, 173, 174, 175, 298, 406, 427, 433, 446, 447,
                    77, 109, 37, 228, 218, 300}
                   | TRADE_EVOLUTIONS_STRIPPED,
        "why": "seven natives gain an evolution into a new species "
               "(Primeape, Scyther, Gyarados, Eevee, Wooper, Luvdisc, Lopunny; "
               "Phase 4 element 3); no evolution is by friendship any more "
               "(Ian, 2026-09-27; docs/oxide/encounters/friendship-evolutions.md): "
               "Golbat, Chansey, Pichu, Cleffa, Igglybuff, Togepi, Azurill, "
               "Buneary, Chingling, Munchlax, Riolu and Luvdisc evolve by level, "
               "Budew at the Moss Rock, Eevee's Espeon and Umbreon by Sun and "
               "Moon Stone; sixteen lose the trade entries the base ROM left "
               "beside its level-up routes (element 8); Ponyta and Koffing "
               "gain a Moon Stone branch to their Galarian forms beside their "
               "level evolutions, and Vulpix the Ice Stone's Alolan Ninetales "
               "(Ian, 2026-09-28); Houndour evolves at 27, after Gardenia's split "
               "(Ian, 2026-09-29); Slugma evolves at 30, by Fantina's split "
               "(Ian, 2026-10-14); Skitty evolves by levelling up knowing Charm "
               "(Ian, 2026-12-24)",
    },
}
REF_NATIVE_COUNT = 494  # 0 plus the 493 species the reference ROM has

# Archives the base ROM carries as DSPRE saved them. DSPRE re-saves whatever it
# touches (file version, sizes, palette bit 15, sprite encryption, zero-tile
# padding, the optional PCMP block, LZ recompression), so a member rebuilt from
# the same pixels and colours never matches its copy byte for byte. Members of
# these archives compare by content under tools/oxide/editcheck.py's rules;
# every other archive, and every archive that already matched, compares bytes.
CONTENT_ARCHIVES = {
    "battle/graphic/pl_batt_obj.narc": "the base ROM's battle platforms, HP box "
                                      "palette and one misc sprite (visual overhaul)",
    "itemtool/itemdata/item_icon.narc": "the Pocket PC's icon, member 441",
    "poketool/pokegra/pl_pokegra.narc": "the base ROM's Pokemon sprite set",
}
# Members Oxide appended after the reference's last; the rest still compare.
APPENDED = {
    "battle/graphic/pl_batt_obj.narc": (1, "the Fairy type icon (Phase 4 element 1)"),
    "poketool/pokegra/pl_pokegra.narc": (960, "six for each of the 160 new species "
                                               "(element 3's 159 and Meloetta)"),
    "poketool/pokegra/height.narc": (640, "four for each of the 160 new species "
                                         "(element 3's 159 and Meloetta)"),
    "itemtool/itemdata/item_icon.narc": (96, "a sprite and a palette for each of element 7's 46 new items, the Ice Stone and "
                                              "the Heavy-Duty Boots"),
    "poketool/pokegra/pl_otherpoke.narc": (8, "back, front, normal and shiny palettes of Arceus's "
                                              "Fairy form (element 7's Pixie Plate), then the "
                                              "same four of Meloetta's Pirouette"),
}
# Single-member tables whose member Oxide grew by appending records: the built
# member must begin with the reference's.
GROWN = {
    "poketool/poke_edit/pl_poke_data.narc": "each species' 89-byte sprite record, "
                                            "the 160 new species' after the base ROM's 494",
}


# Form records of the new species, appended after the reference's twelve:
# Meloetta's Pirouette. Being last, they move nothing the reference has, so
# the shift for everything after the natives is the new species alone.
NEW_FORM_RECORDS = 1


def reference_to_built(i, n_built, n_ref):
    """Where reference member i lives in the built archive."""
    if i < REF_NATIVE_COUNT:
        return i
    return i + (n_built - n_ref - NEW_FORM_RECORDS)


# The species record grew from 44 bytes to 48 in Phase 4 element 2, so
# pl_personal can no longer be compared byte for byte against a reference ROM
# that still has the old one. This lays the two layouts side by side instead.
# Both are the same fields in the same order; only the abilities moved.
PERSONAL_OLD_SIZE = 44
PERSONAL_NEW_SIZE = 48
PERSONAL_ABILITIES_AT = 0x16
PERSONAL_BASE_EXP_AT = 0x09

# Species records whose two regular abilities differ from the reference on
# purpose, by reference member, with the ability ids they must now hold.
PERSONAL_ABILITIES_DIVERGED = {
    499: ((107, 142), "Wormadam's Sandy form: Anticipation, not the base ROM's Snow Cloak (Ian, "
                      "2026-09-27), and Overcoat (2026-09-29)"),
    500: ((107, 142), "Wormadam's Trash form: Anticipation, not the base ROM's Snow Cloak (Ian, "
                      "2026-09-27), and Overcoat (2026-09-29)"),
    # The player never sets or ends weather (Ian, 2026-09-29): each weather
    # ability moves to the hidden slot, for trainers, and the regular slots
    # keep the line's others.
    54: ((6, 33), "Psyduck: Damp and Swift Swim; Cloud Nine is hidden (Ian, 2026-09-29)"),
    55: ((6, 33), "Golduck: Damp and Swift Swim; Cloud Nine is hidden (Ian, 2026-09-29)"),
    248: ((127, 0), "Tyranitar: Unnerve; Sand Stream is hidden (Ian, 2026-09-29 and 2026-09-30)"),
    449: ((47, 0), "Hippopotas: Thick Fat; Sand Stream is hidden (Ian, 2026-09-29)"),
    450: ((47, 0), "Hippowdon: Thick Fat; Sand Stream is hidden (Ian, 2026-09-29)"),
    459: ((91, 43), "Snover: Adaptability and Soundproof; Snow Warning is hidden (Ian, 2026-09-29)"),
    460: ((91, 43), "Abomasnow: Adaptability and Soundproof; Snow Warning is hidden (Ian, 2026-09-29)"),
    # The blind buff review (Ian, 2026-09-29): the sheet's ability slips and
    # the junk-ability fixes.
    25: ((120, 0), "Pikachu: Reckless, the sheet's (Ian, 2026-09-29)"),
    26: ((31, 0), "Raichu: Lightning Rod, the sheet's (Ian, 2026-09-29)"),
    80: ((144, 20), "Slowbro: Regenerator and Own Tempo; Oblivious is junk (Ian, 2026-09-29)"),
    97: ((15, 0), "Hypno: Insomnia only, the sheet's (Ian, 2026-09-29)"),
    163: ((15, 110), "Hoothoot: Insomnia and Tinted Lens, as Noctowl (Ian, 2026-09-29)"),
    170: ((10, 11), "Chinchou: Volt Absorb and Water Absorb; Illuminate is junk (Ian, 2026-09-29)"),
    171: ((10, 11), "Lanturn: Volt Absorb and Water Absorb; Illuminate is junk (Ian, 2026-09-29)"),
    194: ((11, 109), "Wooper: Water Absorb and Unaware; Damp is junk (Ian, 2026-09-29)"),
    195: ((11, 109), "Quagsire: Water Absorb and Unaware; Damp is junk (Ian, 2026-09-29)"),
    199: ((144, 20), "Slowking: Regenerator and Own Tempo; Oblivious is junk (Ian, 2026-09-29)"),
    220: ((81, 47), "Swinub: Snow Cloak and Thick Fat, as Mamoswine (Ian, 2026-09-29)"),
    221: ((81, 47), "Piloswine: Snow Cloak and Thick Fat, as Mamoswine (Ian, 2026-09-29)"),
    225: ((72, 91), "Delibird: Vital Spirit and Adaptability (Ian, 2026-09-29)"),
    300: ((56, 0), "Skitty: Cute Charm; Normalize is junk (Ian, 2026-09-29)"),
    301: ((56, 0), "Delcatty: Cute Charm; Normalize is junk (Ian, 2026-09-29)"),
    402: ((52, 101), "Kricketune: Hyper Cutter and Technician (Ian, 2026-09-29)"),
    413: ((107, 142), "Wormadam: Anticipation and Overcoat, moved up from hidden (Ian, 2026-09-29)"),
    348: ((33, 4), "Armaldo: Swift Swim and Battle Armor, the sheet's (Ian, 2026-09-29)"),
    250: ((98, 0), "Ho-Oh: Magic Guard, Kaizo's, for the trainer that has it (Ian, 2026-09-29)"),
    # Lines whose hidden ability repeated a regular one, and Kaizo's Gallade
    # (Ian, 2026-09-29); the hidden-only fixes need no entry here.
    6: ((66, 0), "Charizard: Blaze only; Solar Power stays hidden (Ian, 2026-09-29)"),
    443: ((24, 0), "Gible: Rough Skin; Sand Veil is hidden (Ian, 2026-09-29)"),
    444: ((24, 61), "Gabite: Rough Skin and Shed Skin; Sand Veil is hidden (Ian, 2026-09-29)"),
    445: ((24, 0), "Garchomp: Rough Skin; Sand Veil is hidden (Ian, 2026-09-29)"),
    60: ((33, 11), "Poliwag: Swift Swim and Water Absorb (Ian, 2026-09-29)"),
    61: ((33, 11), "Poliwhirl: Swift Swim and Water Absorb (Ian, 2026-09-29)"),
    62: ((33, 11), "Poliwrath: Swift Swim and Water Absorb (Ian, 2026-09-29)"),
    320: ((46, 41), "Wailmer: Pressure and Water Veil (Ian, 2026-09-29)"),
    321: ((46, 41), "Wailord: Pressure and Water Veil (Ian, 2026-09-29)"),
    475: ((52, 80), "Gallade: Hyper Cutter and Steadfast, as Kaizo's ROM has (Ian, 2026-09-29)"),
    99: ((52, 125), "Kingler: Hyper Cutter and Sheer Force; Shell Armor is hidden (Ian, 2026-09-29)"),
    471: ((246, 246), "Glaceon: Ice Scales in place of Snow Cloak (Ian, 2026-12-24)"),
    472: ((52, 8), "Gliscor: Hyper Cutter and Sand Veil, as Gligar (Ian, 2026-12-23)"),
    # The abilities nobody used, each approved by name (Ian, 2026-12-25).
    118: ((33, 31), "Goldeen: Swift Swim and Lightning Rod, as Seaking (Ian, 2026-12-25)"),
    119: ((33, 31), "Seaking: Swift Swim and Lightning Rod, moved up from hidden (Ian, 2026-12-25)"),
    224: ((178, 97), "Octillery: Mega Launcher in place of Suction Cups, and Sniper (Ian, 2026-12-25)"),
    367: ((33, 173), "Huntail: Swift Swim and Strong Jaw (Ian, 2026-12-25)"),
    441: ((113, 244), "Chatot: Scrappy and Punk Rock (Ian, 2026-12-25)"),
}


def personal_fields(member):
    """(head, abilities, base exp, tail) for a species record of either size.
    Two fields have moved since the reference ROM was made: the abilities are
    u16 now, and base experience left its byte at 0x09 for the two bytes of
    padding at the end, because Generation 7 values run past 255. Both are
    pulled out so what is left can be compared straight across."""
    head = bytearray(member[:PERSONAL_ABILITIES_AT])
    base_exp = head[PERSONAL_BASE_EXP_AT]
    head[PERSONAL_BASE_EXP_AT] = 0
    if len(member) == PERSONAL_OLD_SIZE:
        abilities = (member[0x16], member[0x17], 0)
        # 0x1A..0x1B is padding in the old layout and the hidden ability in the
        # new one, so it is left out of both tails.
        tail = member[0x18:0x1A] + member[0x1C:]
    else:
        abilities = struct.unpack("<3H", member[0x16:0x1C])
        base_exp = struct.unpack("<H", member[0x1E:0x20])[0]
        tail = member[0x1C:0x1E] + member[0x20:]
    return bytes(head), abilities, base_exp, tail


# The weather TMs (Hail, Sunny Day, Rain Dance, Sandstorm). No species the
# player can own learns them (Ian, 2026-09-26; the moves half, 2026-09-30),
# so a record may lack these bits where the reference sets them; species the
# player cannot own keep them for trainers. The TM bitfield starts two bytes
# into personal_fields' tail in both layouts (after the Safari flee rate and
# body colour), bit n - 1 for TM n.
WEATHER_TMS = (7, 11, 18, 37)
PERSONAL_TM_BITS_IN_TAIL = 2
WEATHER_TM_LABELS = {f"TM{n:02d}" for n in WEATHER_TMS}
# The TM bitfield: four u32 words, as in vanilla, until there are more than
# 120 TMs (TM_LEARNSET_MASKS). Bit n - 1 is TM n; the HMs follow the last TM.
PERSONAL_TM_BYTES = 16
VANILLA_NUM_TMS = 92


def without_weather_tms(tail):
    """The tail with the weather TMs' bits cleared (the balance track's
    test_weather_moves reads records through it)."""
    out = bytearray(tail)
    for tm in WEATHER_TMS:
        at = PERSONAL_TM_BITS_IN_TAIL + (tm - 1) // 8
        out[at] &= ~(1 << ((tm - 1) % 8)) & 0xFF
    return bytes(out)


# The TM pass of 2026-10-06 authors every species' TM list on the new TM list
# (tools/oxide/balance/tmcompat.py, from docs/oxide/tm-list.tsv), so a
# record's TMs are no longer the base ROM's; the rest of its tail still is.
TMS_AUTHORED = True


def built_num_tms():
    """TMs in the build: vanilla's 92 and the TMs past TM92 that
    include/constants/items.h counts (the TM pass, 2026-10-06)."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                        "include", "constants", "items.h")
    with open(path, encoding="utf-8") as f:
        import re
        m = re.search(r"#define NUM_EXTRA_TMS\s+(\d+)", f.read())
    return VANILLA_NUM_TMS + int(m.group(1))


def split_tms(tail, num_tms):
    """(the tail without its TM bitfield, the TM and HM numbers it sets). The
    HMs' bits sit after the last TM's, so where they are depends on the TM
    count: TM93 and TM94 moved every HM bit up by two, which compared as
    bytes would read as a changed learnset on every species that has an HM."""
    field = tail[PERSONAL_TM_BITS_IN_TAIL:PERSONAL_TM_BITS_IN_TAIL + PERSONAL_TM_BYTES]
    bits = int.from_bytes(field, "little")
    labels = {f"TM{b + 1:02d}" if b < num_tms else f"HM{b - num_tms + 1:02d}"
              for b in range(PERSONAL_TM_BYTES * 8) if bits >> b & 1}
    rest = tail[:PERSONAL_TM_BITS_IN_TAIL] + tail[PERSONAL_TM_BITS_IN_TAIL + PERSONAL_TM_BYTES:]
    return rest, labels


def check_personal(b, r, path):
    """Compare pl_personal field by field. The built archive holds more species
    than the reference and the ones after the natives have moved, so each
    reference member is looked up where it now lives; the shared ones have to
    agree, allowing the bytes DIVERGED's entries allow (the retypes, the
    corrected stats) and a hidden-ability slot the reference has no room for."""
    rules = diverged_rules(path)
    bad, intended, extra = [], [], max(0, len(b) - len(r))
    hidden = weather_tm_records = 0
    num_tms = built_num_tms()
    for i in range(len(r)):
        j = reference_to_built(i, len(b), len(r))
        if j >= len(b):
            bad.append(i)
            continue
        bh, ba, bx, bt = personal_fields(b[j])
        rh, ra, rx, rt = personal_fields(r[i])
        # A hidden ability is intended wherever it is: the reference has no slot
        # for one. The natives' came from the donor (2026-09-27, element 8).
        hidden += bool(ba[2])
        abilities_ok = tuple(ba[:2]) == tuple(ra[:2])
        # An intended ability change excuses the abilities only; the rest of
        # the record is still compared (until 2026-09-30 such a record was
        # accepted before its TMs and base experience were looked at).
        abilities_diverged = (not abilities_ok and i in PERSONAL_ABILITIES_DIVERGED
                              and tuple(ba[:2]) == PERSONAL_ABILITIES_DIVERGED[i][0])
        abilities_ok = abilities_ok or abilities_diverged
        # The TM learnset is compared by TM and HM number, each side read
        # with its own TM count; the rest of the tail byte for byte. Since the
        # TM pass authors every TM list (TMS_AUTHORED), a record whose TMs
        # differ is intended while the rest of its tail agrees.
        b_rest, b_tms = split_tms(bt, num_tms)
        r_rest, r_tms = split_tms(rt, VANILLA_NUM_TMS)
        rest_ok = b_rest.rstrip(b"\0") == r_rest.rstrip(b"\0")
        tail_ok = rest_ok and b_tms == r_tms
        weather_tms = not tail_ok and rest_ok and (TMS_AUTHORED or b_tms == r_tms - WEATHER_TM_LABELS)
        if not (tail_ok or weather_tms) or not abilities_ok or bx != rx:
            bad.append(i)
            continue
        if weather_tms:
            weather_tm_records += 1
        if bh == rh:
            if weather_tms or abilities_diverged:
                intended.append(i)
            continue
        # Pooled over every entry that lists the member, as intended_divergence
        # does for the move table.
        allowed = {o for rule in rules if i in rule["members"] for o in rule["offsets"]}
        if allowed and all(bh[o] == rh[o] or o in allowed for o in range(len(bh))):
            intended.append(i)
        else:
            bad.append(i)
    print(f"{path}: {len(b)} members against the reference's {len(r)}; "
          f"{len(bad)} disagree, {len(intended)} differ only at the intended bytes"
          + (f", {extra} are new species and their forms" if extra else "")
          + (f"; {hidden} of the shared records carry a hidden ability, which the "
             f"reference has no slot for" if hidden else "")
          + (f"; {weather_tm_records} carry TM lists the TM pass of 2026-10-06 authors, the weather TMs "
             f"gone since the player never sets weather (Ian, 2026-09-30)" if weather_tm_records and TMS_AUTHORED
             else f"; {weather_tm_records} no longer learn the weather TMs, since the player "
                  f"never sets weather (Ian, 2026-09-30)" if weather_tm_records else ""))
    if bad:
        i = bad[0]
        j = reference_to_built(i, len(b), len(r))
        print(f"   first: reference member {i} against built {j}\n"
              f"          built {b[j].hex() if j < len(b) else '(missing)'}\n"
              f"          ref   {r[i].hex()}")
    return not bad


def intended_divergence(path, i, built_member, ref_member):
    """True when member i of `path` differs from the reference only at bytes
    the DIVERGED entries that list it allow. The entries are pooled, because
    one move can carry two rulings at once (a new power and the King's Rock
    flag, say), each allowing its own byte."""
    if len(built_member) != len(ref_member):
        return False
    allowed = set()
    for rule in diverged_rules(path):
        if i in rule["members"]:
            allowed.update(rule["offsets"])
    return bool(allowed) and all(built_member[o] == ref_member[o] or o in allowed
                                 for o in range(len(built_member)))


# The level-up learnset entry grew from one packed u16, move:9 / level:7, to a
# pair of whole halfwords in Phase 4 element 4, because there are more than 511
# moves now. So wotbl can no longer be compared byte for byte against a
# reference ROM that still has the packed one; both sides are decoded to
# [(level, move)] and those are compared instead.
WOTBL = "poketool/personal/wotbl.narc"


def learnset_entries(member, packed):
    """[(level, move)] for one wotbl member, in either layout."""
    out = []
    if packed:
        for i in range(0, len(member) - 1, 2):
            (entry,) = struct.unpack_from("<H", member, i)
            if entry == 0xFFFF:
                break
            out.append((entry >> 9, entry & 0x1FF))
    else:
        for i in range(0, len(member) - 3, 4):
            level, move = struct.unpack_from("<2H", member, i)
            if level == 0xFFFF:
                break
            out.append((level, move))
    return out


def check_species_archive(b, r, path):
    """evo and wotbl, which are a straight byte comparison once the reference's
    indices are mapped onto the built archive's."""
    allowed = DIVERGED_MEMBERS.get(path, {"members": set(), "why": ""})
    learnsets = path == WOTBL
    bad, padded, intended = [], [], []
    for i in range(len(r)):
        j = reference_to_built(i, len(b), len(r))
        if j >= len(b):
            bad.append(i)
            continue
        if learnsets:
            if learnset_entries(b[j], False) != learnset_entries(r[i], True):
                (intended if allowed.get("all") or i in allowed["members"] else bad).append(i)
            continue
        if b[j] != r[i]:
            if i in allowed["members"]:
                intended.append(i)
            else:
                (padded if b[j].rstrip(b"\0") == r[i].rstrip(b"\0") else bad).append(i)
    extra = len(b) - len(r)
    if padded:
        print(f"{path}: {len(padded)} members differ only in trailing zero padding: {padded[:20]}")
    if intended:
        print(f"{path}: {len(intended)} members differ on purpose, {allowed['why']}: {intended}")
    print(f"{path}: {len(b)} members against the reference's {len(r)}; {len(bad)} disagree"
          + (" (compared as decoded learnsets, the entry format widened in element 4)"
             if learnsets else "")
          + (f", {extra} are new species and their forms" if extra > 0 else ""))
    if bad:
        i = bad[0]
        j = reference_to_built(i, len(b), len(r))
        print(f"   first: reference member {i} against built {j}\n"
              f"          built {b[j].hex() if j < len(b) else '(missing)'}\n"
              f"          ref   {r[i].hex()}")
    return not bad


WAZA = "poketool/waza/pl_waza_tbl.narc"


def check_move_table(b, r, path):
    """pl_waza_tbl, which element 4 appended to rather than rearranged.

    The reference's members stay where they are, all 471 of them, including the
    three inaccessible retail records at 468..470 that are ordinary move
    directories now. Everything from 471 up is a move Hardlove added, so the
    check is the ordinary byte comparison over the reference's range plus a
    count of the tail.
    """
    bad, intended = [], []
    for i in range(len(r)):
        if i >= len(b):
            bad.append(i)
        elif b[i] != r[i]:
            (intended if intended_divergence(path, i, b[i], r[i]) else bad).append(i)
    extra = len(b) - len(r)
    if intended:
        print(f"{path}: {len(intended)} members differ only at the intended bytes, "
              f"{diverged_why(path)}: {intended}")
    print(f"{path}: {len(b)} members against the reference's {len(r)}; "
          f"{len(bad)} disagree"
          + (f", {extra} are new moves" if extra > 0 else ""))
    if bad:
        i = bad[0]
        print(f"   first: member {i}\n"
              f"          built {b[i].hex() if i < len(b) else '(missing)'}\n"
              f"          ref   {r[i].hex()}")
    return not bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--built", required=True)
    ap.add_argument("--ref", help="reference ROM; not needed with --source")
    ap.add_argument("--source", action="store_true",
                    help="M7: check pl_enc_data.narc against res/field/encounters/*.json "
                         "field by field, no reference ROM involved")
    ap.add_argument("--map-headers", action="store_true",
                    help="compare arm9's sMapHeaders against the reference ROM's")
    ap.add_argument("--land-data", action="store_true",
                    help="compare land_data.narc with the reference, allowing only the tile "
                         "behaviours tools/oxide/land_data_diverged.json records")
    ap.add_argument("--text", action="store_true",
                    help="message-level check of pl_msg.narc instead of a byte comparison")
    ap.add_argument("--msgenc", default="build/tools/msgenc/msgenc")
    ap.add_argument("--charmap", default="tools/msgenc/charmap.txt")
    ap.add_argument("--encounters", action="store_true",
                    help="field-level check of pl_enc_data.narc instead of a byte comparison")
    ap.add_argument("paths", nargs="*", default=DEFAULT)
    a = ap.parse_args()
    built = ndspy.rom.NintendoDSRom.fromFile(a.built)
    nb = walk(built.filenames)
    if a.source:
        sys.exit(0 if check_encounters_source(built, nb) else 1)
    if not a.ref:
        ap.error("--ref is required for every check except --source")
    ref = ndspy.rom.NintendoDSRom.fromFile(a.ref)
    nr = walk(ref.filenames)
    ok = True
    if a.encounters:
        sys.exit(0 if check_encounters(built, ref, nb, nr) else 1)
    if a.text:
        sys.exit(0 if check_text(built, ref, nb, nr, a.msgenc, a.charmap) else 1)
    if a.map_headers:
        sys.exit(0 if check_map_headers(built, ref) else 1)
    if a.land_data:
        sys.exit(0 if check_land_data(built, ref, nb, nr) else 1)
    for p in a.paths:
        b, r = ndspy.narc.NARC(built.files[nb[p]]).files, ndspy.narc.NARC(ref.files[nr[p]]).files
        if p == "poketool/personal/pl_personal.narc":
            ok = check_personal(b, r, p) and ok
            continue
        if p in SPECIES_ARCHIVES:
            ok = check_species_archive(b, r, p) and ok
            continue
        if p == WAZA:
            ok = check_move_table(b, r, p) and ok
            continue
        if p in CONTENT_ARCHIVES or p in APPENDED or p in GROWN:
            ok = check_by_content(b, r, p) and ok
            continue
        if len(b) != len(r):
            print(f"{p}: member count {len(b)} vs {len(r)}"); ok = False
        bad = [i for i in range(min(len(b), len(r))) if b[i] != r[i]]
        # DSPRE pads some members with extra zero bytes; content is what matters
        padded = [i for i in bad if b[i].rstrip(b"\0") == r[i].rstrip(b"\0")]
        bad = [i for i in bad if i not in padded]
        if padded:
            print(f"{p}: {len(padded)} members differ only in trailing zero padding: {padded[:20]}")
        intended = [i for i in bad if intended_divergence(p, i, b[i], r[i])]
        bad = [i for i in bad if i not in intended]
        if intended:
            print(f"{p}: {len(intended)} members differ only at the intended bytes, "
                  f"{diverged_why(p)}: {intended[:20]}")
        if bad:
            ok = False
            print(f"{p}: {len(bad)} members differ: {bad[:20]}{' ...' if len(bad) > 20 else ''}")
            i = bad[0]
            print(f"   first: built {b[i][:48].hex()}\n          ref   {r[i][:48].hex()}")
        elif intended:
            print(f"{p}: identical apart from the intended bytes ({len(b)} members)")
        else:
            print(f"{p}: identical ({len(b)} members)")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
