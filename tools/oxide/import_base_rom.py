#!/usr/bin/env python3
"""Carry species, move, trainer, encounter and npc-trade edits from a modified
Platinum ROM into this source tree.

Platinum Oxide project. The "base" ROM is Ian's earlier DSPRE-edited
Platinum; the "vanilla" ROM is the one this tree builds unmodified. For every
species and move whose binary record differs between the two, the differing
fields are written into the matching res/pokemon/<name>/data.json or
res/moves/<name>/data.json. Only the keys that changed are rewritten, so the
git diff shows exactly the edits and nothing else.

Usage:
    python3 tools/oxide/import_base_rom.py --base BASE.nds --vanilla VANILLA.nds [--dry-run]

Run from the repository root. Requires ndspy (pip install ndspy).
After running, rebuild and check with tools/oxide/verify_narcs.py.
"""
import argparse
import json
import os
import struct
import sys

import ndspy.narc
import ndspy.rom

sys.path.insert(0, os.path.dirname(__file__))
import jsonstyle  # noqa: E402

ROOT = os.getcwd()


# ---------------------------------------------------------------- name tables
_ENUM_CACHE = {}


def load_enum(name):
    """Value -> NAME for a generated enum. Reads build/generated/<name>.h
    (which carries the exact values, including bit-mask enums such as move
    ranges) and falls back to generated/<name>.txt (sequential values)."""
    import re
    if name in _ENUM_CACHE:
        return _ENUM_CACHE[name]
    header = os.path.join(ROOT, "build", "generated", name + ".h")
    table = {}
    if os.path.exists(header):
        body = open(header).read()
        m = re.search(r"enum \w+ \{(.*?)\};", body, re.S)
        for line in m.group(1).splitlines():
            # lowercase matters: plenty of generated names carry a hex suffix,
            # FLAG_UNK_0x0A8D and VAR_MAP_LOCAL_0x01 among them, and an
            # uppercase-only pattern drops them from the value-to-name map
            mm = re.match(r"\s*([A-Za-z0-9_]+)\s*=\s*(.+?),?\s*$", line)
            if mm:
                # evaluated against the members already seen, never this
                # module's namespace, so an alias resolves and a surprise raises
                table[eval(mm.group(2), {"__builtins__": {}}, {v: k for k, v in table.items()})] = mm.group(1)
        if table:
            _ENUM_CACHE[name] = table
            return table
    with open(os.path.join(ROOT, "generated", name + ".txt")) as f:
        for i, line in enumerate(l.strip() for l in f):
            if not line:
                continue
            if "=" in line:
                k, v = (x.strip() for x in line.split("=", 1))
                table[int(v, 0)] = k
            else:
                table[i] = line
    _ENUM_CACHE[name] = table
    return table


_ENUM_VALUE_CACHE = {}


def load_enum_values(name):
    """NAME -> value for a generated enum. load_enum() maps the other way and
    so loses aliases, which vars_flags has plenty of: VAR_MAP_LOCAL_0x00 and
    MAP_LOCAL_VARS_START are the same number. Values are evaluated against the
    members already parsed and nothing else, so an entry defined in terms of an
    earlier one resolves and anything stranger raises instead of reaching into
    this module's namespace."""
    import re
    if name in _ENUM_VALUE_CACHE:
        return _ENUM_VALUE_CACHE[name]
    header = os.path.join(ROOT, "build", "generated", name + ".h")
    body = open(header).read()
    found = re.search(r"enum \w+ \{(.*?)\};", body, re.S)
    table = {}
    for line in found.group(1).splitlines():
        entry = re.match(r"\s*([A-Za-z0-9_]+)\s*=\s*(.+?),?\s*$", line)
        if entry:
            table[entry.group(1)] = eval(entry.group(2), {"__builtins__": {}}, dict(table))
    _ENUM_VALUE_CACHE[name] = table
    return table


SPECIES = load_enum("species")
TRAINERS = load_enum("trainers")
TRAINER_CLASSES = load_enum("trainer_classes")
AI_FLAGS = load_enum("ai_flags")
ITEMS = load_enum("items")
MOVES = load_enum("moves")
TYPES = load_enum("pokemon_types")
ABILITIES = load_enum("abilities")
EGG_GROUPS = load_enum("egg_groups")
EXP_RATES = load_enum("exp_rates")
GENDER_RATIOS = load_enum("gender_ratios")
COLORS = load_enum("pokemon_colors")
EVO_METHODS = load_enum("evolution_methods")
MOVE_EFFECTS = load_enum("move_battle_effects")
MOVE_CLASSES = load_enum("move_classes")
MOVE_RANGES = load_enum("move_ranges")
MOVE_FLAGS = load_enum("move_flags")
CONTEST_EFFECTS = load_enum("move_contest_effects")
CONTEST_TYPES = load_enum("pokemon_contest_types")
GENDERS = load_enum("genders")

# include/constants/versions.h; not a generated enum, so it is spelled out here
LANGUAGES = {
    0: "LANGUAGE_NONE", 1: "LANGUAGE_JAPANESE", 2: "LANGUAGE_ENGLISH",
    3: "LANGUAGE_FRENCH", 4: "LANGUAGE_ITALIAN", 5: "LANGUAGE_GERMAN",
    6: "LANGUAGE_UNUSED_6", 7: "LANGUAGE_SPANISH", 8: "LANGUAGE_KOREAN",
}

NUM_TMS = 92  # the base ROM's TMs, TM01..TM92 then HM01..HM08; Oxide's own count is NUM_TMS in include/constants/items.h

# Alternate forms that have their own personal/learnset/evolution records,
# in NARC order after SPECIES_BAD_EGG (495). Mirrors alt_forms_with_data[] in
# tools/dataproc/src/speciesproc.c.
ALT_FORMS = [
    "deoxys/forms/attack", "deoxys/forms/defense", "deoxys/forms/speed",
    "wormadam/forms/sandy", "wormadam/forms/trash",
    "giratina/forms/origin", "shaymin/forms/sky",
    "rotom/forms/heat", "rotom/forms/wash", "rotom/forms/frost",
    "rotom/forms/fan", "rotom/forms/mow",
]


def species_dir(index):
    """Path under res/pokemon for a personal-NARC index, or None."""
    if index == 0:
        return None
    if index <= 493:
        name = SPECIES[index][len("SPECIES_"):].lower()
        # folder names use underscores and drop punctuation (mr_mime, farfetchd, ho_oh, nidoran_f)
        fixed = {"nidoran_f": "nidoran_f", "nidoran_m": "nidoran_m"}
        name = fixed.get(name, name)
        path = os.path.join(ROOT, "res", "pokemon", name)
        if not os.path.isdir(path):
            raise FileNotFoundError(f"no species folder for index {index} ({name})")
        return path
    if index in (494, 495):
        return None  # egg, bad egg
    alt = index - 496
    if 0 <= alt < len(ALT_FORMS):
        return os.path.join(ROOT, "res", "pokemon", ALT_FORMS[alt])
    return None


def move_dir(index):
    if index == 0:
        return None
    name = MOVES.get(index)
    if name is None:
        return None
    path = os.path.join(ROOT, "res", "moves", name[len("MOVE_"):].lower())
    return path if os.path.isdir(path) else None


def encounter_json(index):
    """Path under res/field/encounters for a pl_enc_data.narc member index.
    encounters.order is the authority on that mapping: line N names member N."""
    global _ENC_ORDER
    if _ENC_ORDER is None:
        path = os.path.join(ROOT, "res", "field", "encounters", "encounters.order")
        _ENC_ORDER = [l.strip() for l in open(path) if l.strip()]
    if index >= len(_ENC_ORDER):
        return None
    path = os.path.join(ROOT, "res", "field", "encounters", _ENC_ORDER[index] + ".json")
    return path if os.path.isfile(path) else None


_ENC_ORDER = None

# enum NPCTradeID in include/constants/npc_trades.h, which is also the order
# npctradeproc packs npc_trades.narc in
NPC_TRADES = ["kazza_abra", "charap_chatot", "gaspar_haunter", "foppa_magikarp", "murmur_chatot"]


def trade_json(index):
    if index >= len(NPC_TRADES):
        return None
    path = os.path.join(ROOT, "res", "npc_trades", NPC_TRADES[index] + ".json")
    return path if os.path.isfile(path) else None


def item_json(index):
    name = ITEMS.get(index)
    if name is None:
        return None
    path = os.path.join(ROOT, "res", "items", "data", name[len("ITEM_"):].lower() + ".json")
    return path if os.path.isfile(path) else None


def trainer_json(index):
    name = TRAINERS.get(index)
    if name is None:
        return None
    path = os.path.join(ROOT, "res", "trainers", "data", name[len("TRAINER_"):].lower() + ".json")
    return path if os.path.isfile(path) else None


# ---------------------------------------------------------------- ROM access
def walk(folder, prefix=""):
    out = {}
    for i, name in enumerate(folder.files):
        out[prefix + name] = folder.firstID + i
    for sub, f in folder.folders:
        out.update(walk(f, prefix + sub + "/"))
    return out


class Rom:
    def __init__(self, path):
        self.rom = ndspy.rom.NintendoDSRom.fromFile(path)
        self.names = walk(self.rom.filenames)
        self.arm9 = self.rom.arm9

    def narc(self, path):
        return ndspy.narc.NARC(self.rom.files[self.names[path]]).files


# ---------------------------------------------------------------- decoders
def decode_personal(b):
    (hp, atk, dfn, spe, spa, spd, t1, t2, catch, bexp, ev, item1, item2,
     gender, hatch, friend, growth, egg1, egg2, ab1, ab2, flee, colorflip) = \
        struct.unpack_from("<6B2BBBH2H4B2B2BBB", b, 0)
    tm = struct.unpack_from("<4I", b, 28)
    by_tm = []
    for idx in range(4):
        for bit in range(32):
            if tm[idx] & (1 << bit):
                v = idx * 32 + bit
                by_tm.append(f"HM{v - NUM_TMS + 1:02d}" if v >= NUM_TMS else f"TM{v + 1:02d}")
    return {
        "base_stats": {"hp": hp, "attack": atk, "defense": dfn, "speed": spe,
                       "special_attack": spa, "special_defense": spd},
        "types": [TYPES[t1], TYPES[t2]],
        "catch_rate": catch,
        "base_exp_reward": bexp,
        "ev_yields": {"hp": ev & 3, "attack": (ev >> 2) & 3, "defense": (ev >> 4) & 3,
                      "speed": (ev >> 6) & 3, "special_attack": (ev >> 8) & 3,
                      "special_defense": (ev >> 10) & 3},
        "held_items": {"common": ITEMS[item1], "rare": ITEMS[item2]},
        "gender_ratio": GENDER_RATIOS[gender],
        "hatch_cycles": hatch,
        "base_friendship": friend,
        "exp_rate": EXP_RATES[growth],
        "egg_groups": [EGG_GROUPS[egg1], EGG_GROUPS[egg2]],
        "abilities": [ABILITIES[ab1], ABILITIES[ab2]],
        "safari_flee_rate": flee,
        "body_color": COLORS[colorflip & 0x7F],
        "flip_sprite": bool(colorflip >> 7),
        "learnset.by_tm": by_tm,
    }


def decode_learnset(b):
    out = []
    for off in range(0, len(b) - 1, 2):
        v = struct.unpack_from("<H", b, off)[0]
        if v == 0xFFFF:
            break
        out.append([v >> 9, MOVES[v & 0x1FF]])
    return out


LEVEL_PARAM = {"EVO_LEVEL", "EVO_LEVEL_ATK_GT_DEF", "EVO_LEVEL_ATK_EQ_DEF", "EVO_LEVEL_ATK_LT_DEF",
               "EVO_LEVEL_PID_LOW", "EVO_LEVEL_PID_HIGH", "EVO_LEVEL_NINJASK", "EVO_LEVEL_SHEDINJA",
               "EVO_LEVEL_BEAUTY", "EVO_LEVEL_MALE", "EVO_LEVEL_FEMALE"}
ITEM_PARAM = {"EVO_TRADE_WITH_HELD_ITEM", "EVO_USE_ITEM", "EVO_USE_ITEM_MALE", "EVO_USE_ITEM_FEMALE",
              "EVO_LEVEL_WITH_HELD_ITEM_DAY", "EVO_LEVEL_WITH_HELD_ITEM_NIGHT"}


def decode_evolutions(b):
    out = []
    for i in range(7):
        method, param, target = struct.unpack_from("<3H", b, i * 6)
        if method == 0:
            continue
        m = EVO_METHODS[method]
        if m in LEVEL_PARAM:
            out.append([m, param, SPECIES[target]])
        elif m in ITEM_PARAM:
            out.append([m, ITEMS[param], SPECIES[target]])
        elif m == "EVO_LEVEL_KNOW_MOVE":
            out.append([m, MOVES[param], SPECIES[target]])
        elif m == "EVO_LEVEL_SPECIES_IN_PARTY":
            out.append([m, SPECIES[param], SPECIES[target]])
        else:
            out.append([m, SPECIES[target]])
    return out


def decode_move(b):
    effect, cls, power, typ, acc, pp, chance, rng, prio, flags, ceff, ctype = \
        struct.unpack_from("<HBBBBBBHbBBB", b, 0)
    return {
        "class": MOVE_CLASSES[cls],
        "type": TYPES[typ],
        "power": power,
        "accuracy": acc,
        "pp": pp,
        "effect": {"type": MOVE_EFFECTS[effect], "chance": chance},
        "range": MOVE_RANGES[rng],
        "priority": prio,
        "flags": [MOVE_FLAGS[1 << i] for i in range(8) if flags & (1 << i)],
        "contest": {"effect": CONTEST_EFFECTS[ceff], "type": CONTEST_TYPES[ctype]},
    }


BATTLE_TYPE_DOUBLES = 1 << 1  # include/constants/battle.h

# monDataType -> (struct format for one TrainerMon record, has_item, has_moves)
# matches include/struct_defs/trainer_data.h's four TrainerMon* variants
TRAINER_MON_FORMATS = {
    0: ("<4H", False, False),  # TrainerMonBase: ivScale, level, species, cbSeal
    1: ("<8H", False, True),   # TrainerMonWithMoves: + moves[4]
    2: ("<5H", True, False),   # TrainerMonWithItem: + item
    3: ("<9H", True, True),    # TrainerMonWithMovesAndItem: + item, moves[4]
}


def decode_trainer_header(b):
    monDataType, trainerType, _sprite, partySize = struct.unpack_from("<4B", b, 0)
    items = struct.unpack_from("<4H", b, 4)
    aiMask, battleType = struct.unpack_from("<2I", b, 12)
    header = {
        "class": TRAINER_CLASSES[trainerType],
        "items": [ITEMS[i] for i in items if i != 0],
        "ai_flags": [AI_FLAGS[1 << bit] for bit in range(32) if aiMask & (1 << bit)],
        "double_battle": bool(battleType & BATTLE_TYPE_DOUBLES),
    }
    return header, monDataType, partySize


def decode_trainer_party(buf, partySize, monDataType):
    """Decode a trainer's party. ivScale's low byte is iv_scale as vanilla
    uses it; the base ROM's DSPRE-compiled patch repurposed the high byte's
    two nibbles as {high nibble: force ability slot 1/2, low nibble: force
    gender}, per docs/oxide/phase3-answers-and-trainer-format.md section 2.
    Which raw nibble value (1 or 2) means male vs female could not be
    recovered from the ROM bytes (the compiled patch's bug made both behave
    identically in-game); 1=male, 2=female is Ian's own best guess (2026-09-15),
    to revisit if anything reads wrong in-game."""
    fmt, has_item, has_moves = TRAINER_MON_FORMATS[monDataType]
    mon_size = struct.calcsize(fmt)
    mons = []
    for i in range(partySize):
        vals = struct.unpack_from(fmt, buf, i * mon_size)
        pos = 0
        ivScale = vals[pos]; pos += 1
        level = vals[pos]; pos += 1
        speciesRaw = vals[pos]; pos += 1
        item = None
        if has_item:
            item = vals[pos]; pos += 1
        moves = None
        if has_moves:
            moves = vals[pos:pos + 4]; pos += 4
        cbSeal = vals[pos]

        low = ivScale & 0xFF
        high = (ivScale >> 8) & 0xFF
        ability_nibble = (high >> 4) & 0xF
        gender_nibble = high & 0xF

        mons.append({
            "species": SPECIES[speciesRaw & 0x3FF],
            "form": (speciesRaw >> 10) & 0x3F,
            "level": level,
            "item": ITEMS[item] if has_item else None,
            "moves": [MOVES[m] for m in moves] if has_moves else None,
            "iv_scale": low,
            "ball_seal": cbSeal,
            "ability": ability_nibble if ability_nibble in (1, 2) else 0,
            "gender": {1: "male", 2: "female"}.get(gender_nibble),
        })
    return mons


def decode_encounter(b):
    """tools/jsoncnv/encounter.py run backwards. The JSON's map_category block
    is not part of the 424-byte packed record, so nothing here touches it."""
    o = 0

    def u32():
        nonlocal o
        v = struct.unpack_from("<I", b, o)[0]
        o += 4
        return v

    def species():
        return SPECIES[u32()]

    def water():
        nonlocal o
        out = []
        for _ in range(5):
            level_max, level_min = struct.unpack_from("<2B", b, o)
            o += 4  # the two levels are followed by two bytes of padding
            out.append({"level_max": level_max, "level_min": level_min, "species": species()})
        return out

    d = {"land_rate": u32()}
    d["land_encounters"] = [{"level": u32(), "species": species()} for _ in range(12)]
    for key in ("swarms", "day", "night"):
        d[key] = [species() for _ in range(2)]
    d["radar"] = [species() for _ in range(4)]
    for key in ("rate_form0", "rate_form1", "rate_form2", "rate_form3", "rate_form4", "unown_table"):
        d[key] = u32()
    for key in ("ruby", "sapphire", "emerald", "firered", "leafgreen"):
        d[key] = [species() for _ in range(2)]
    d["surf_rate"] = u32()
    d["surf_encounters"] = water()
    o += 44  # unused block between the surf and rod tables
    for rod in ("old", "good", "super"):
        d[f"{rod}_rod_rate"] = u32()
        d[f"{rod}_rod_encounters"] = water()

    assert o == len(b), f"encounter record is {len(b)} bytes, decoder read {o}"
    return d


# Fields decoded from the encounter record but deliberately not carried over.
# DSPRE rewrites both of them on every table it saves, whether or not the map
# has anything that reads them, and the rewrite is not value-preserving:
#
#   unown_table: 98 tables go 0 -> 1, which the game reads identically
#     (WildEncounters_TrySetForm subtracts one from any non-zero value), so those
#     are pure noise. The 17 that change for real are every room in Solaceon
#     Ruins, all set to 8. Table 8 is UnownOnlyExcQue, the two-form secret-room
#     set, so importing this would leave the whole ruins spawning only Unown !
#     and ? and make the F-R-I-E-N-D letters and the 20-form dead-end group
#     unobtainable. That is a tool default, not a design choice.
#
#   rate_form0/rate_form1: pick the Shellos and Gastrodon form (west/east), read
#     as a boolean. Vanilla stores 100 on most tables; the base ROM has 34 going
#     to 1 (same meaning) and 29 to 0 (opposite meaning). Of those 29, exactly
#     two are maps that contain Shellos or Gastrodon at all (Route 212 north and
#     south), which reads as a checkbox being normalised rather than two maps
#     being deliberately flipped to the west form. Ian ruled otherwise on
#     2026-09-27: Route 212's Gastrodon is the pink West Sea form, as his base
#     ROM had it, so those two tables carry 0 in the encounter JSON. The keys
#     stay skipped here, since the other 27 zeros are still noise.
#
# rate_form2..4 are unused by the game and move with the other two.
ENCOUNTER_SKIP_KEYS = ("unown_table", "rate_form0", "rate_form1", "rate_form2", "rate_form3", "rate_form4")

# Move fields the base ROM changed that a later ruling of Ian's changed again,
# so the base ROM is no longer their truth and the importer must leave them
# alone. Keyed by move directory, then field (as flatten() names it), with the
# reason; the dry run reports each as "diverged, left alone" and does not count
# it. The same idea as verify_narcs.py's DIVERGED, which covers the built NARC.
MOVES_DIVERGED = {
    "poison_gas": {
        "range": "the base ROM made it hit everything around the user; Ian ruled "
                 "on 2026-09-22 (element 6, doubles) that it hits both foes only",
    },
    "leech_life": {
        "power": "the base ROM set 65; Ian ruled on 2026-09-26 that it takes "
                 "its modern 80",
    },
}
# The move data Ian ruled on 2026-09-27 from the Kaizo comparison
# (docs/oxide/kaizo-comparison.md, "Ian's answers"), one entry per field
# changed, so the importer never carries a base ROM value back over one.
_KAIZO_SETUP_PP = "every setup move goes to 1 to 3 PP (Ian, 2026-09-27)"
for _move in ("double_team", "harden", "focus_energy", "stockpile",
              "cosmic_power", "bulk_up", "acupressure", "defend_order"):
    MOVES_DIVERGED.setdefault(_move, {})["pp"] = _KAIZO_SETUP_PP
_KAIZO_DEBUFF_PP = ("the stat-lowering status moves take Kaizo's low PP "
                    "(Ian, 2026-09-27)")
for _move in ("screech", "charm", "sweet_scent", "feather_dance", "fake_tears",
              "metal_sound", "tickle", "captivate"):
    MOVES_DIVERGED.setdefault(_move, {})["pp"] = _KAIZO_DEBUFF_PP
# The rest of them at 5 PP and Defog at 1, Ian's values of 2026-10-15 for his
# ruling of 2026-10-02 (the tracker's "Stat-lowering status moves into the PP
# ruling"); the natives only, since the importer reads no move past 470.
_RULING_DEBUFF_PP = ("the rest of the stat-lowering status moves at 5 PP and Defog at 1 "
                     "(Ian's values of 2026-10-15 for his ruling of 2026-10-02)")
for _move in ("growl", "string_shot", "smoke_screen", "kinesis", "flash", "cotton_spore",
              "scary_face", "defog"):
    MOVES_DIVERGED.setdefault(_move, {})["pp"] = _RULING_DEBUFF_PP
_MODERN_PRIORITY = "the modern priority, answer 4 of the Kaizo comparison (Ian, 2026-09-27)"
for _move in ("protect", "detect", "endure", "extreme_speed", "fake_out", "follow_me"):
    MOVES_DIVERGED.setdefault(_move, {})["priority"] = _MODERN_PRIORITY
MOVES_DIVERGED.setdefault("cotton_spore", {})["range"] = (
    "hits both foes, from the Kaizo comparison's short list (Ian, 2026-09-27)")
for _move in ("drill_peck", "megahorn", "dragon_claw", "x_scissor", "power_whip"):
    MOVES_DIVERGED.setdefault(_move, {})["effect"] = (
        "a high critical-hit ratio, from the Kaizo comparison's short list (Ian, 2026-09-27)")
for _move in ("octazooka", "mirror_shot", "magnet_bomb", "needle_arm", "poison_tail", "crush_claw"):
    MOVES_DIVERGED.setdefault(_move, {})["power"] = (
        "raised to 80 to 90, from the Kaizo comparison's short list (Ian, 2026-09-27)")
for _move in ("hyper_fang", "octazooka", "rock_climb", "sky_uppercut", "double_hit", "dragon_rush"):
    MOVES_DIVERGED.setdefault(_move, {})["accuracy"] = (
        "100, from the Kaizo comparison's short list (Ian, 2026-09-27)")
# Poison Fang takes Kaizo's version, 90 power with a 40% chance to badly
# poison, over the base ROM's 75 and 30% (Ian, 2026-10-06, from Skorupi's
# exam verdict). "effect" holds the chance, so the whole field is left alone.
MOVES_DIVERGED.setdefault("poison_fang", {})["power"] = (
    "Kaizo's 90, over the base ROM's 75 (Ian, 2026-10-06)")
MOVES_DIVERGED.setdefault("poison_fang", {})["effect"] = (
    "Kaizo's 40% chance to badly poison, over the base ROM's 30% (Ian, 2026-10-06)")
# The base ROM gave Fire Fang the Snatch flag, which only a status move can
# use; the 2026-09-22 review found it, and it goes (element 4's QA leftovers).
MOVES_DIVERGED.setdefault("fire_fang", {})["flags"] = (
    "the base ROM's stray Snatch flag removed (2026-09-30)")
# The move reworks Ian accepted on 2026-10-06 (docs/oxide/learnset-rewrite.md,
# "1. The move reworks"; the numbers are in the standing rulings). Each move
# lists the fields it changed; "effect" covers the chance as well. Their
# descriptions are rewritten to match, in TEXT_ENTRIES_DIVERGED below.
# MOVE_REWORK_DESCRIBED holds the move ids whose description was rewritten.
MOVE_REWORKS = {}
MOVE_REWORK_DESCRIBED = set()
for _move in ("hyper_beam", "giga_impact", "rock_wrecker", "roar_of_time"):
    MOVE_REWORKS[_move] = ("power", "accuracy", "effect")
MOVE_REWORK_DESCRIBED |= {63, 416, 439, 459}
for _move in ("blast_burn", "frenzy_plant", "hydro_cannon"):
    MOVE_REWORKS[_move] = ("accuracy", "effect")
MOVE_REWORK_DESCRIBED |= {307, 308, 338}
MOVE_REWORKS["sky_attack"] = ("power", "effect")
MOVE_REWORK_DESCRIBED |= {143}
MOVE_REWORKS["dig"] = ("power", "effect")
MOVE_REWORKS["dive"] = ("effect",)
MOVE_REWORK_DESCRIBED |= {91, 291}
for _move in ("double_slap", "comet_punch", "fury_attack", "spike_cannon", "barrage",
              "fury_swipes", "arm_thrust"):
    MOVE_REWORKS[_move] = ("power",)
MOVE_REWORKS["fury_cutter"] = ("power", "accuracy", "effect")
MOVE_REWORK_DESCRIBED |= {210}
MOVE_REWORKS["spite"] = ("pp",)
MOVE_REWORKS["thrash"] = ("effect", "range")
for _move in ("petal_dance", "outrage", "uproar"):
    MOVE_REWORKS[_move] = ("power", "effect", "range")
MOVE_REWORK_DESCRIBED |= {37, 80, 200, 253}
MOVE_REWORKS["bone_rush"] = ("accuracy",)  # Ian's answer to the report, relayed 2026-10-07
_MOVE_REWORK_WHY = "the move reworks (Ian, 2026-10-06)"
for _move, _fields in MOVE_REWORKS.items():
    for _field in _fields:
        MOVES_DIVERGED.setdefault(_move, {})[_field] = _MOVE_REWORK_WHY

# Trainer fields Oxide has changed on purpose, so the base ROM's value is no
# longer the truth: trainer file -> {field: why}. A party field ("level")
# is left alone on every party member; "party" leaves the whole party alone.
# The importer reports each as "diverged, left alone" instead of carrying
# the base ROM's value back.
_SHEET_TEAM = (
    "Ian's testing team from his Boss Documentation sheet, which is Oxide's "
    "baseline (Ian, 2026-09-25) and is in no ROM, Test.nds included"
)
_NAME_FIX = "Ian corrected the base ROM's misspelling on 2026-09-25"
TRAINERS_DIVERGED = {
    "galactic_boss_cyrus_galactic_hq": {"party": _SHEET_TEAM},
    "galactic_boss_cyrus_distortion_world": {"party": _SHEET_TEAM},
    # "name" is carried by the text import (the trainer names bank), not by
    # apply_trainer_diff, and is honoured there.
    "galactic_grunt_celestic_town": {"name": _NAME_FIX + " (Officert Argo)"},
    "galactic_grunt_lake_valor_2": {"name": _NAME_FIX + " (Officer Hisperid)"},
}
# The Game Corner's challenger (Ian, 2026-10-06): vanilla's unused trainer 6
# (TRAINER_DUMMY_006, a level 5 Rattata) is the optional trainer whose win
# gives the TM the coins clerk gave for ten straight bonus rounds. His team
# is a placeholder for Maylene's split until the Kaizo study builds his.
_CHALLENGER = ("the Game Corner's challenger, in vanilla's unused trainer slot 6 "
               "(Ian, 2026-10-06); a placeholder team until the Kaizo study builds his")
TRAINERS_DIVERGED["game_corner_challenger"] = {
    field: _CHALLENGER for field in ("party", "name", "class", "ai_flags", "items")}
# Cyrus in the Distortion World has two hidden teams, and each save file meets
# one (Ian, 2026-12-22; docs/oxide/cyrus3-build.md). The second is in vanilla's
# unused trainer slot 833 (TRAINER_DUMMY_833, a level 5 Rattata).
_HIDDEN_TEAM = ("Cyrus 3's second hidden team, in vanilla's unused trainer slot 833 "
                "(Ian, 2026-12-22)")
TRAINERS_DIVERGED["galactic_boss_cyrus_distortion_world_minds"] = {
    field: _HIDDEN_TEAM for field in ("party", "name", "class", "ai_flags", "items")}
# Charon, at the end of Stark Mountain: each place in his team holds one of two
# Pokemon (Ian, 2026-12-24; docs/oxide/charon-build.md). The two parties are in
# vanilla's unused trainer slots 815 and 816, level 5 Rattata both.
_CHARON = "Charon's hidden six, in vanilla's unused trainer slots 815 and 816 (Ian, 2026-12-24)"
for _half in ("scientist_charon_stark_mountain", "scientist_charon_stark_mountain_second"):
    TRAINERS_DIVERGED[_half] = {field: _CHARON for field in ("party", "name", "class", "ai_flags", "items")}
TRAINERS_DIVERGED["galactic_boss_cyrus_distortion_world"] = {
    "party": "Cyrus 3's first hidden team (Ian, 2026-12-22; docs/oxide/cyrus3-build.md)"}
# The Battle Zone opens before the League, in the Galactic split (cap 65), so
# every level of its route and Stark Mountain trainers came down 18 (Ian,
# 2026-09-25; docs/oxide/balance-plan.md). "level" is left alone on every
# party member of each.
_BATTLE_ZONE_RELEVEL = ("the Battle Zone opens before the League, in the Galactic split, so "
                        "every level came down 18; Ian, 2026-09-25")
TRAINERS_DIVERGED.update({stem: {"level": _BATTLE_ZONE_RELEVEL} for stem in (
    "ace_trainer_abel", "ace_trainer_dana", "ace_trainer_deanna",
    "ace_trainer_felix", "ace_trainer_graham", "ace_trainer_jasmin",
    "ace_trainer_jose", "ace_trainer_kassandra", "ace_trainer_keenan",
    "ace_trainer_meagan", "ace_trainer_mikayla", "ace_trainer_moira",
    "ace_trainer_monique", "ace_trainer_natasha", "ace_trainer_quinn",
    "ace_trainer_rodolfo", "ace_trainer_sandra", "ace_trainer_saul",
    "ace_trainer_skylar", "ace_trainer_stefan", "bird_keeper_audrey",
    "bird_keeper_geneva", "bird_keeper_krystal", "black_belt_davon",
    "black_belt_griffin", "black_belt_jarrett", "black_belt_ray",
    "commander_jupiter_stark_mountain", "commander_mars_stark_mountain",
    "dragon_tamer_darien", "dragon_tamer_drake", "dragon_tamer_geoffrey",
    "dragon_tamer_kenny", "dragon_tamer_stanley", "psychic_chelsey",
    "psychic_corbin", "psychic_daisy", "psychic_sterling", "ranger_ashlee",
    "ranger_deshawn", "ranger_dwayne", "ranger_felicia", "ranger_krista",
    "ranger_kyler", "swimmer_glenn", "swimmer_joanna", "swimmer_kurt",
    "swimmer_lydia", "swimmer_mallory", "swimmer_sam", "swimmer_sophia",
    "swimmer_wade", "veteran_harlan", "buck_stark_mountain",
)})
# The weather abilities moved to the hidden slot (Ian, 2026-09-29), and the
# trainer Pokemon of those lines that bring the weather ask for it with
# "ability": 3, which the base ROM's record has no value for. "ability" is
# left alone on every party member of each.
_WEATHER_HIDDEN = ("its weather Pokemon take the hidden slot, where the weather ability "
                   "moved (Ian, 2026-09-29)")
for _stem in (
    "ace_trainer_jonah", "ace_trainer_mariah", "ace_trainer_meagan", "ace_trainer_sergio",
    "ace_trainer_stefan", "elite_four_bertha", "elite_four_bertha_rematch",
    "galactic_grunt_lake_verity_4", "galactic_grunt_mt_coronet_5f_1",
    "galactic_grunt_team_galactic_eterna_building_3f", "leader_candice_rematch",
    "leader_roark_rematch", "parasol_lady_alexa_rematch_2", "parasol_lady_alexa_rematch_3",
    "ruin_maniac_bryan", "skier_andrea_rematch_1",
    "skier_andrea_rematch_2", "skier_edward", "veteran_brenden",
):
    # Beside any field already diverged (Stefan's and Meagan's Battle Zone levels).
    TRAINERS_DIVERGED.setdefault(_stem, {})["ability"] = _WEATHER_HIDDEN
# The Restaurant's six late doubles (Ian, 2026-12-22; docs/oxide/restaurant.md).
# The chef and his waitress are in free slots 363 and 364.
_RESTAURANT = "the Restaurant's meal and chef's special (Ian, 2026-12-22)"
for _stem in ("veteran_emanuel", "lass_blythe", "gentleman_leonardo", "socialite_rebecca",
              "rich_boy_roman", "lady_kylie", "collector_eugene", "aroma_lady_alison",
              "scientist_emilio", "breeder_kaylee"):
    TRAINERS_DIVERGED[_stem] = {_f: _RESTAURANT for _f in ("party", "ai_flags")}
for _stem in ("dummy_363", "dummy_364"):
    TRAINERS_DIVERGED[_stem] = {
        _f: _RESTAURANT for _f in ("party", "name", "class", "ai_flags", "items")}
# The Kaizo comb's teams (alpha readiness step 12; Ian, 2026-10-07, copied as
# drafted) are listed in trainers_combed.txt beside this file: "party" is
# left alone on each.
_COMBED = "the Kaizo comb's team, alpha readiness step 12 (Ian, 2026-10-07)"
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "trainers_combed.txt"),
          encoding="utf-8") as _f:
    for _stem in (line.strip() for line in _f if line.strip() and not line.startswith("#")):
        TRAINERS_DIVERGED.setdefault(_stem, {})["party"] = _COMBED
# The named Galactic fights Ian redesigned back to his themes (2026-10-13 to
# 2026-10-22, the tracker's Galactic teams entry): their teams and AI flags
# are his, so the base ROM's are not carried back over them. The comb's
# reason above, where a stem has it, is replaced by this one.
_GALACTIC = ("Ian's redesign of the named Galactic fights, back to his themes "
             "(2026-10-13 to 2026-10-22)")
for _stem in ("galactic_grunt_valley_windworks_3", "commander_mars_valley_windworks",
              "galactic_grunt_team_galactic_eterna_building_3f",
              "commander_jupiter_team_galactic_eterna_building"):
    TRAINERS_DIVERGED.setdefault(_stem, {}).update({"party": _GALACTIC, "ai_flags": _GALACTIC})
# The League's five teams are Ian's own (2026-12-24 and 2026-12-25;
# docs/oxide/elite-four-build.md), in place of the comb's. Neither Bertha nor
# Flint carries the weather flag the base ROM gave them.
_LEAGUE = "Ian's own League teams (2026-12-25; docs/oxide/elite-four-build.md)"
for _stem in ("elite_four_aaron", "elite_four_bertha", "elite_four_flint",
              "elite_four_lucian", "champion_cynthia"):
    TRAINERS_DIVERGED.setdefault(_stem, {})["party"] = _LEAGUE
for _stem in ("elite_four_bertha", "elite_four_flint"):
    TRAINERS_DIVERGED[_stem]["ai_flags"] = _LEAGUE
# Trainers edited in the encounter tool's team builder (encounter build plan
# item 28) are listed in trainers_diverged.json beside this file, which the
# builder writes on every save, so a save never edits this code. The same
# shape as above, trainer file -> {field: why}: "party" leaves the whole party
# alone, and "ai_flags" or "double_battle" that header field.
TRAINERS_DIVERGED_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                      "trainers_diverged.json")
try:
    with open(TRAINERS_DIVERGED_FILE, encoding="utf-8") as _f:
        for _stem, _fields in json.load(_f).items():
            TRAINERS_DIVERGED.setdefault(_stem, {}).update(_fields)
except FileNotFoundError:
    pass

# Encounter files the authoring pass has rewritten from the species pick-list
# (docs/oxide/encounter-authoring-plan.md). The base ROM's table is no longer
# the truth for these, so the importer must not carry it back over them; the
# dry run reports them as "authored, skipped" and does not count them. Mirrors
# bulk_scripts.py's DIVERGED: stem -> why. Any area whose sidecar entry
# (docs/oxide/encounters/design.json) carries a `cast` is authored by
# definition and is added automatically by authored_encounters(), so this
# literal set is only for tables authored outside the sidecar.
AUTHORED = {
}


def authored_encounters():
    """{stem: reason} for every encounter file the importer must leave alone:
    AUTHORED plus every sidecar area with a land cast or an authored water
    table (surf or a rod), since a water-only area never has a cast."""
    out = dict(AUTHORED)
    path = os.path.join(ROOT, "docs", "oxide", "encounters", "design.json")
    try:
        with open(path, encoding="utf-8") as f:
            areas = json.load(f).get("areas") or {}
    except (FileNotFoundError, ValueError):
        areas = {}
    for name, entry in areas.items():
        if entry.get("cast"):
            out.setdefault(name, "authored from the pick-list (sidecar entry has a cast)")
        elif any(entry.get(k) for k in ("surf", "old_rod", "good_rod", "super_rod")):
            out.setdefault(name, "authored from the pick-list (sidecar entry has a water table)")
    return out


TRADE_FIELDS = [
    ("species", SPECIES), ("hpIV", None), ("atkIV", None), ("defIV", None),
    ("speedIV", None), ("spAtkIV", None), ("spDefIV", None), ("unused1", None),
    ("otID", None), ("cool", None), ("beauty", None), ("cute", None),
    ("smart", None), ("tough", None), ("personality", None), ("heldItem", ITEMS),
    ("otGender", GENDERS), ("unused2", None), ("language", LANGUAGES),
    ("requestedSpecies", SPECIES),
]


def decode_trade(b):
    """NPCTradeMon (include/overlay006/npc_trade.h): 20 u32 fields, in the same
    order the res/npc_trades/*.json files list them."""
    vals = struct.unpack_from("<20I", b, 0)
    return {name: (table[v] if table else v) for (name, table), v in zip(TRADE_FIELDS, vals)}


# ---------------------------------------------------------------- apply
def flatten(d, prefix=""):
    """{'a': {'b': 1}} -> {'a.b': 1}, but lists stay whole."""
    out = {}
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            out.update(flatten(v, key + "."))
        else:
            out[key] = v
    return out


def apply_diff(json_path, new, old, dry_run, log):
    """Write every key whose decoded value differs between new and old."""
    text = open(json_path, encoding="utf-8").read()
    fn, fo = flatten(new), flatten(old)
    changed = []
    for key, val in fn.items():
        if fo.get(key) == val:
            continue
        path = key.split(".")
        current = jsonstyle.get_value(text, path)
        if current == val:
            continue
        text = jsonstyle.replace_value(text, path, val)
        changed.append(f"{key}: {fo.get(key)!r} -> {val!r}")
    if changed:
        rel = os.path.relpath(json_path, ROOT)
        log.append((rel, changed))
        if not dry_run:
            with open(json_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
    return bool(changed)


def scalar_paths(obj, prefix=()):
    """Yield (path, value) for every scalar leaf, descending into lists as well
    as dicts so a list element is reached by index. flatten() deliberately stops
    at a list and treats it as one value; records that are mostly arrays
    (encounters, npc trades) need the finer grain to keep diffs small."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from scalar_paths(v, prefix + (k,))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from scalar_paths(v, prefix + (i,))
    else:
        yield list(prefix), obj


def apply_scalar_diff(json_path, new, old, dry_run, log):
    """apply_diff's array-aware sibling: patches one number or name at a time,
    wherever it sits in the record, and never rewrites a whole list."""
    text = open(json_path, encoding="utf-8").read()
    olds = {tuple(p): v for p, v in scalar_paths(old)}
    changed = []
    for path, val in scalar_paths(new):
        if olds.get(tuple(path)) == val:
            continue
        if jsonstyle.get_value(text, path) == val:
            continue
        text = jsonstyle.replace_value(text, path, val)
        pretty = ".".join(str(p) for p in path)
        changed.append(f"{pretty}: {olds.get(tuple(path))!r} -> {val!r}")
    if changed:
        rel = os.path.relpath(json_path, ROOT)
        log.append((rel, changed))
        if not dry_run:
            with open(json_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
    return bool(changed)


# Oxide lets a trainer's party member name its nature ("nature"), which the
# game then forces instead of rolling it (src/trainer_data.c). The base ROM
# has no such field, and a member that names one has been re-tuned in Oxide:
# its IV scale is free to rise now that the nature no longer depends on it.
# So for such a member both fields are Oxide's own, and the importer neither
# compares nor overwrites them.
def _has_nature(text, i):
    try:
        return jsonstyle.get_value(text, ["party", i, "nature"]) is not None
    except KeyError:
        return False


def _party_differs(current, new_party):
    """Whether the JSON party differs from the base ROM's, leaving out what
    is Oxide's own: every nature, and a re-tuned member's IV scale."""
    if len(current) != len(new_party):
        return True
    for cur, new in zip(current, new_party):
        a = {k: v for k, v in cur.items() if k != "nature"}
        b = dict(new)
        if cur.get("nature") is not None:
            a.pop("iv_scale", None)
            b.pop("iv_scale", None)
        if a != b:
            return True
    return False


def _keep_oxide_tuning(current, new_party):
    """The base ROM's party, with each re-tuned member's nature and IV scale
    carried over where the same species still stands in the same place."""
    out = []
    for i, m in enumerate(new_party):
        m = dict(m)
        old = current[i] if i < len(current) else {}
        if old.get("nature") is not None and old.get("species") == m["species"]:
            m["iv_scale"] = old["iv_scale"]
            m["nature"] = old["nature"]
        out.append(m)
    return out


def apply_trainer_diff(json_path, new_header, new_party, old_header, old_party, dry_run, log):
    """Like apply_diff, but for trainers: `party` is a list of objects, which
    the flatten()-based apply_diff can't reach into (it treats any list as
    one opaque value), so per-mon fields are patched individually here, and
    `ability`/`gender` are inserted as new keys the first time either is
    needed. When the party size itself changed, the whole array is rewritten
    at once instead (see below)."""
    text = open(json_path, encoding="utf-8").read()
    changed = []
    rel = os.path.relpath(json_path, ROOT)
    diverged = TRAINERS_DIVERGED.get(os.path.basename(json_path)[:-len(".json")], {})
    if "party" in diverged:
        new_party = old_party = []   # the whole party is Oxide's; headers still carry over

    fn, fo = flatten(new_header), flatten(old_header)
    for key, val in fn.items():
        if fo.get(key) == val:
            continue
        # A header field Oxide changed on purpose (the team builder's AI
        # flags or battle type) keeps Oxide's value, as a party field does.
        if key.split(".")[0] in diverged:
            continue
        path = key.split(".")
        if jsonstyle.get_value(text, path) == val:
            continue
        text = jsonstyle.replace_value(text, path, val)
        changed.append(f"{key}: {fo.get(key)!r} -> {val!r}")

    if len(new_party) != len(old_party):
        # Party size changed, so this isn't a per-field patch anymore - rewrite
        # the whole array. jsonstyle.dumps() round-trips this repo's party
        # arrays byte-for-byte in the overwhelming majority of cases (checked
        # against all 928 trainer files); the one known miss is a 2-element
        # "moves" list, which this repo always hand-formats one-per-line but
        # dumps() inlines (its general "<=2 scalars" rule). Still valid JSON,
        # just occasionally not matching this file's existing hand style.
        current = jsonstyle.get_value(text, ["party"])
        merged = _keep_oxide_tuning(current, new_party)
        # A diverged party field keeps Oxide's value wherever the member still stands.
        for field in diverged:
            for i, m in enumerate(merged):
                if i < len(current) and field in current[i]:
                    m[field] = current[i][field]
        if _party_differs(current, merged):
            text = jsonstyle.replace_value(text, ["party"], merged)
            changed.append(f"party: {len(old_party)} -> {len(new_party)} mons (full rewrite, size changed)")
    else:
        for i, (nm, om) in enumerate(zip(new_party, old_party)):
            # A member with an explicit nature has been re-tuned in Oxide, and
            # its IV scale is Oxide's, not the base ROM's (see _has_nature).
            tuned = _has_nature(text, i)
            for key in ("species", "form", "level", "item", "moves", "iv_scale", "ball_seal"):
                if key == "iv_scale" and tuned:
                    continue
                if key in diverged:
                    continue
                val = nm[key]
                if om.get(key) == val:
                    continue
                path = ["party", i, key]
                if jsonstyle.get_value(text, path) == val:
                    continue
                text = jsonstyle.replace_value(text, path, val)
                changed.append(f"party[{i}].{key}: {om.get(key)!r} -> {val!r}")

            # A diverged "ability" keeps Oxide's value, as a diverged field
            # does in the full rewrite above.
            if "ability" in diverged:
                try:
                    nm = dict(nm, ability=jsonstyle.get_value(text, ["party", i, "ability"]))
                except KeyError:
                    pass
            if nm["ability"] != om.get("ability", 0) or nm["gender"] != om.get("gender"):
                try:
                    jsonstyle.get_value(text, ["party", i, "ability"])
                except KeyError:
                    text = jsonstyle.insert_key(text, ["party", i], "ball_seal", "ability", 0)
                    text = jsonstyle.insert_key(text, ["party", i], "ability", "gender", None)
                # the outer test compares the base ROM against vanilla, which never
                # carries either field, so it fires on every mon that has one even
                # when this file already holds the right value. Only report what
                # actually gets written.
                wrote = False
                if jsonstyle.get_value(text, ["party", i, "ability"]) != nm["ability"]:
                    text = jsonstyle.replace_value(text, ["party", i, "ability"], nm["ability"])
                    wrote = True
                if jsonstyle.get_value(text, ["party", i, "gender"]) != nm["gender"]:
                    text = jsonstyle.replace_value(text, ["party", i, "gender"], nm["gender"])
                    wrote = True
                if wrote:
                    changed.append(f"party[{i}].ability/gender: {om.get('ability')!r}/{om.get('gender')!r} "
                                    f"-> {nm['ability']!r}/{nm['gender']!r}")

    for field, why in diverged.items():
        if field != "name":
            log.append((rel, [f"{field}: diverged, left alone ({why})"]))
    # A member that names a nature keeps Oxide's nature and IV scale, and the
    # importer neither compares nor writes them (see _has_nature). Name each
    # one here, as every other divergence is named, so the skip is not silent.
    # Report text only: it counts as no change.
    if "party" not in diverged:
        try:
            members = len(jsonstyle.get_value(text, ["party"]))
        except KeyError:
            members = 0
        tuned = [f"party[{i}].iv_scale: names {jsonstyle.get_value(text, ['party', i, 'nature'])}, "
                 "left alone (Oxide re-tuned this member's nature and IV scale)"
                 for i in range(members) if _has_nature(text, i)]
        if tuned:
            log.append((rel, tuned))
    if changed:
        log.append((rel, changed))
        if not dry_run:
            with open(json_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
    return bool(changed)


# ---------------------------------------------------------------- map events
#
# zone_event.narc holds one record per map: four length-prefixed arrays of
# background events (20 bytes each), object events (32), warps (12) and coord
# events (16). tools/jsoncnv/event.py packs them; this decodes them back.
#
# An object event's first field is its local id, which event.py writes as the
# array index unless the JSON overrides it with clone_id. The `id` string beside
# it is not packed: it names the LOCALID_* constant that
# res/field/events/events_<map>.h generates for the scripts to use. New objects
# imported here therefore need a name, and the name has to mean something to
# whoever writes the script that talks to them, so they are given a descriptive
# placeholder and listed in the report.
EVENTS_NARC = "fielddata/eventdata/zone_event.narc"
EVENTS_DIR = os.path.join("res", "field", "events")

BG_EVENT_DIRS = {}
MOVEMENT_TYPES = None
OBJECT_EVENT_GFX = None
TRAINER_TYPES = None
VARS_FLAGS = None


def _event_enums():
    global BG_EVENT_DIRS, MOVEMENT_TYPES, OBJECT_EVENT_GFX, TRAINER_TYPES, VARS_FLAGS
    if MOVEMENT_TYPES is None:
        BG_EVENT_DIRS = load_enum("bg_event_dirs")
        MOVEMENT_TYPES = load_enum("movement_types")
        OBJECT_EVENT_GFX = load_enum("object_events_gfx")
        TRAINER_TYPES = load_enum("trainer_types")
        VARS_FLAGS = load_enum("vars_flags")


def trim_trailing_zeros(values):
    """event.py pads an object event's data up to three on the way out, so the
    repo's files only spell out the entries that carry something."""
    out = list(values)
    while out and out[-1] == 0:
        out.pop()
    return out


def decode_script_ref(value):
    """event.py's from_script() in reverse: a trainer object stores its trainer
    id offset by 3000, or 5000 for the second trainer in a double battle.
    Anything else is a plain script number."""
    for base_, double in ((5000, 2), (3000, 1)):
        if base_ <= value < base_ + 1000:
            name = TRAINERS.get(value - base_ + 1)
            if name is not None:
                return name, double
    return value, None


def decode_events(buf):
    _event_enums()
    o = 0

    def take(fmt):
        nonlocal o
        vals = struct.unpack_from(fmt, buf, o)
        o += struct.calcsize(fmt)
        return vals

    d = {}
    (count,) = take("<I")
    d["bg_events"] = []
    for _ in range(count):
        script, type_, x, z, y, facing = take("<HHIIIH")
        o += 2  # padding
        d["bg_events"].append({"script": script, "type": type_, "x": x, "z": z, "y": y,
                               "player_facing_dir": BG_EVENT_DIRS[facing]})

    (count,) = take("<I")
    d["object_events"] = []
    for i in range(count):
        (clone_id, gfx, movement, trainer_type, hidden, script, initial_dir,
         d0, d1, d2, range_x, range_z, x, z, y) = take("<14HI")
        script_val, double = decode_script_ref(script)
        obj = {
            "graphics_id": OBJECT_EVENT_GFX[gfx],
            "movement_type": MOVEMENT_TYPES[movement],
            "trainer_type": TRAINER_TYPES[trainer_type],
            # left numeric on purpose: event.py's from_var_flag_or_map_header
            # accepts either a VarFlag or a MapHeaderID name here, and the two
            # enums overlap, so a number cannot be turned back into the right
            # name without looking at what the file already says. Comparison and
            # rendering both happen in apply_events_diff.
            "hidden_flag": hidden,
            "script": script_val,
            "initial_dir": initial_dir,
            "data": trim_trailing_zeros([d0, d1, d2]),
            "movement_range_x": range_x,
            "movement_range_z": range_z,
            "x": x, "z": z, "y": y // 0x10000,
        }
        if double == 2:
            obj["double_battle_id"] = 2
        if clone_id != i:
            obj["clone_id"] = clone_id
        d["object_events"].append(obj)

    (count,) = take("<I")
    d["warp_events"] = []
    for _ in range(count):
        x, z, dest_header, dest_warp = take("<4H")
        o += 4  # padding
        d["warp_events"].append({"x": x, "z": z,
                                 "dest_header_id": load_enum("map_headers")[dest_header],
                                 "dest_warp_id": dest_warp})

    (count,) = take("<I")
    d["coord_events"] = []
    for _ in range(count):
        script, x, z, width, length, y, value, var = take("<8H")
        d["coord_events"].append({"script": script, "x": x, "z": z, "width": width,
                                  "length": length, "y": y, "value": value,
                                  "var": var})  # numeric, as hidden_flag above

    assert o == len(buf), f"event record is {len(buf)} bytes, decoder read {o}"
    return d


def render_var_or_header(value, current):
    """Spell a hidden_flag or coord var the way this file already spells that
    kind of field: as a var/flag name, or a map header name, or a bare 0."""
    _event_enums()
    if value == 0:
        return "0"
    if isinstance(current, str) and current.startswith("MAP_HEADER_"):
        return load_enum("map_headers").get(value, value)
    return VARS_FLAGS.get(value, value)


def events_json(index):
    global _EVENT_ORDER
    if _EVENT_ORDER is None:
        path = os.path.join(ROOT, EVENTS_DIR, "zone_event.order")
        _EVENT_ORDER = [l.strip() for l in open(path) if l.strip()]
    if index >= len(_EVENT_ORDER):
        return None
    path = os.path.join(ROOT, EVENTS_DIR, _EVENT_ORDER[index] + ".json")
    return path if os.path.isfile(path) else None


_EVENT_ORDER = None


def events_to_scripts(van_arm9):
    """events archive id -> the script archive ids of every map header that uses
    it. Matching events to scripts by filename looks right and is not: a handful
    of maps, Mt Coronet's among them, do not line up by name."""
    count = sum(1 for line in open(os.path.join(ROOT, MAP_HEADERS_H))
                if line.startswith("    [MAP_HEADER_"))
    off = find_map_header_table(van_arm9, count)
    pairs = {}
    for i in range(count):
        h = decode_map_header(van_arm9[off + i * MAP_HEADER_SIZE: off + (i + 1) * MAP_HEADER_SIZE])
        pairs.setdefault(h["eventsArchiveID"], set()).add(h["scriptsArchiveID"])
    return pairs


def events_diverged():
    """The events files that deliberately differ from the base ROM, from
    bulk_events.py. Imported here rather than at the top, since bulk_events
    imports this module."""
    import bulk_events
    return bulk_events.DIVERGED


def import_events(base, van, dry_run, log):
    """Carry over the event edits that stand on their own.

    A map is only touched when its script file is unchanged, its arrays are the
    same length, and every script id its events point at already exists. That
    leaves in-place edits to existing objects, which is what most of these are:
    the base ROM mostly re-itemises the balls lying around the overworld, and a
    ball's script id is SCRIPT_ID_OFFSET_VISIBLE_ITEMS plus an index.

    Anything else is left for the per-map carry-over, because a new object event
    is an NPC that needs a LOCALID name and a script to run."""
    import scriptdis
    be, ve = base.narc(EVENTS_NARC), van.narc(EVENTS_NARC)
    bs, vs = base.narc(scriptdis.SCRIPTS_NARC), van.narc(scriptdis.SCRIPTS_NARC)
    changed_scripts = {i for i in range(len(bs)) if bytes(bs[i]) != bytes(vs[i])}
    ev2scr = events_to_scripts(van.arm9)

    def entries(buf):
        try:
            return len(scriptdis.script_entries(buf)[0])
        except Exception:
            return 0

    touched, deferred = 0, []
    for i in range(len(be)):
        if bytes(be[i]) == bytes(ve[i]):
            continue
        path = events_json(i)
        name = os.path.basename(path) if path else f"events member {i}"
        # A map whose events deliberately differ from the base ROM is left
        # alone. This matters most where an event was cut from the middle of
        # an array: the edits below go by position, so they would land on
        # the wrong records. bulk_events.py holds the one list of such maps.
        if path and name[:-len(".json")] in events_diverged():
            deferred.append(f"{name}: deliberately diverged, left alone"); continue
        scripts = ev2scr.get(i, set())
        if not scripts:
            deferred.append(f"{name}: no map header points at it"); continue
        if scripts & changed_scripts:
            deferred.append(f"{name}: its script file changed too"); continue
        new, old_ = decode_events(be[i]), decode_events(ve[i])
        if any(len(new[k]) != len(old_[k]) for k in old_):
            deferred.append(f"{name}: gained or lost events, so new LOCALID names are needed"); continue
        limit = max((entries(vs[s]) for s in scripts), default=0)
        refs = {o["script"] for o in new["object_events"] if isinstance(o["script"], int)}
        refs |= {b["script"] for b in new["bg_events"]} | {c["script"] for c in new["coord_events"]}
        unknown = sorted(r for r in refs if 0 < r <= 2000 and r > limit)
        if unknown:
            deferred.append(f"{name}: points at script {unknown} but the file has {limit} entries"); continue
        if path is None:
            deferred.append(f"{name}: no json in res/"); continue

        text = open(path, encoding="utf-8").read()
        changes = []
        for key in old_:
            for idx, (nrec, orec) in enumerate(zip(new[key], old_[key])):
                for field, value in nrec.items():
                    if orec[field] == value:
                        continue
                    keypath = [key, idx, field]
                    if field in ("hidden_flag", "var"):
                        value = render_var_or_header(value, jsonstyle.get_value(text, keypath))
                    if jsonstyle.get_value(text, keypath) == value:
                        continue
                    text = jsonstyle.replace_value(text, keypath, value)
                    changes.append(f"{key}[{idx}].{field}: {orec[field]!r} -> {value!r}")
        if changes:
            if not dry_run:
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(text)
            log.append((os.path.relpath(path, ROOT), changes))
            touched += 1
    log.append((EVENTS_NARC + " (partially imported)",
                [f"{len(deferred)} maps left for the per-map carry-over:"] + deferred))
    return touched


# ---------------------------------------------------------------- map headers
#
# sMapHeaders is a 593-entry array of 24-byte MapHeader records in arm9. It has
# no symbol in the ROM, and anchoring on the address from a local build does not
# work, because any source change ahead of it in the link order moves it. So the
# table is found by scanning for the offset at which several known headers'
# msgArchiveID fields all land on the text bank this repo assigns them; the
# match is unique and self-checking.
MAP_HEADER_SIZE = 24
MAP_HEADER_FMT = "<BBHHHHHHHHHBBH"
MAP_HEADER_FIELDS = [
    "areaDataArchiveID", "preloadedMapObjectsArchiveID", "mapMatrixID", "scriptsArchiveID",
    "initScriptsArchiveID", "msgArchiveID", "dayMusicID", "nightMusicID",
    "wildEncountersArchiveID", "eventsArchiveID", "label", "weather", "cameraType", "flags",
]
MAP_HEADERS_H = os.path.join("include", "data", "map_headers.h")

# Anchors for the scan: (map header name, the text bank its header points at).
MAP_HEADER_ANCHORS = [
    ("MAP_HEADER_ROUTE_202", "TEXT_BANK_ROUTE_202"),
    ("MAP_HEADER_POKEMON_LEAGUE", "TEXT_BANK_POKEMON_LEAGUE"),
    ("MAP_HEADER_TWINLEAF_TOWN", "TEXT_BANK_TWINLEAF_TOWN"),
]


def load_weather_names():
    import re
    table = {}
    path = os.path.join(ROOT, "include", "constants", "overworld_weather.h")
    for line in open(path):
        mm = re.match(r"\s*#define\s+(OVERWORLD_WEATHER_\w+)\s+(\d+)\s*$", line)
        if mm:
            table.setdefault(int(mm.group(2)), mm.group(1))
    return table


def find_map_header_table(arm9, count):
    maps = load_enum("map_headers")
    banks = load_enum("text_banks")
    by_map = {v: k for k, v in maps.items()}
    by_bank = {v: k for k, v in banks.items()}
    anchors = [(by_map[m] * MAP_HEADER_SIZE + 8, by_bank[b]) for m, b in MAP_HEADER_ANCHORS]
    hits = []
    for off in range(0, len(arm9) - count * MAP_HEADER_SIZE):
        if all(struct.unpack_from("<H", arm9, off + o)[0] == want for o, want in anchors):
            hits.append(off)
    if len(hits) != 1:
        raise LookupError(f"expected exactly one sMapHeaders offset, found {hits}")
    return hits[0]


def decode_map_header(b):
    return dict(zip(MAP_HEADER_FIELDS, struct.unpack(MAP_HEADER_FMT, b)))


def set_map_header_field(text, map_name, field, value):
    """Replace one `.field = ...,` line inside one `[MAP_HEADER_X] = { ... },`
    block. Returns (new text, what was there before)."""
    import re
    marker = f"[{map_name}] = {{"
    start = text.index(marker)
    end = text.index("\n    },", start)
    block = text[start:end]
    pat = re.compile(rf"(\.{field} = )([^,\n]+)(,)")
    mm = pat.search(block)
    if mm is None:
        raise KeyError(f"{map_name} has no .{field}")
    was = mm.group(2)
    if was == str(value):
        return text, was  # already carried over by an earlier run
    block = block[:mm.start()] + mm.group(1) + str(value) + mm.group(3) + block[mm.end():]
    return text[:start] + block + text[end:], was


def import_map_headers(base_arm9, van_arm9, dry_run, log):
    """Carry over the base ROM's map-header edits. Only the fields that actually
    differ are touched, and each is written as the named constant the repo uses
    rather than a bare number."""
    maps = load_enum("map_headers")
    weather = load_weather_names()
    backgrounds = load_enum("battle_backgrounds")
    count = sum(1 for _ in open(os.path.join(ROOT, MAP_HEADERS_H)) if _.startswith("    [MAP_HEADER_"))
    off = find_map_header_table(van_arm9, count)
    if base_arm9[off:off + count * MAP_HEADER_SIZE] == van_arm9[off:off + count * MAP_HEADER_SIZE]:
        return 0

    text = open(os.path.join(ROOT, MAP_HEADERS_H), encoding="utf-8").read()
    changed, skipped = [], []
    for i in range(count):
        o = off + i * MAP_HEADER_SIZE
        nb, vb = base_arm9[o:o + MAP_HEADER_SIZE], van_arm9[o:o + MAP_HEADER_SIZE]
        if nb == vb:
            continue
        new, old = decode_map_header(nb), decode_map_header(vb)
        name = maps[i]
        for field, value in new.items():
            if old[field] == value:
                continue
            if field == "weather":
                if value not in weather:
                    skipped.append(f"{name}: weather {old[field]} -> {value}, which has no constant; skipped")
                    continue
                text, was = set_map_header_field(text, name, "weather", weather[value])
                if was != weather[value]:
                    changed.append(f"{name}: weather {was} -> {weather[value]}")
            elif field == "flags":
                # mapType:7, battleBG:5, then one bit each for bike, running,
                # escape rope and fly
                for sub, shift, mask, table in (("mapType", 0, 0x7F, None),
                                                ("battleBG", 7, 0x1F, backgrounds),
                                                ("isBikeAllowed", 12, 1, None),
                                                ("isRunningAllowed", 13, 1, None),
                                                ("isEscapeRopeAllowed", 14, 1, None),
                                                ("isFlyAllowed", 15, 1, None)):
                    nv, ov = (value >> shift) & mask, (old[field] >> shift) & mask
                    if nv == ov:
                        continue
                    if mask == 1:
                        nv = "TRUE" if nv else "FALSE"
                    elif table is not None:
                        nv = table[nv]
                    text, was = set_map_header_field(text, name, sub, nv)
                    if was != str(nv):
                        changed.append(f"{name}: {sub} {was} -> {nv}")
            else:
                skipped.append(f"{name}: {field} {old[field]} -> {value}; not carried over, "
                               f"this importer only handles weather and the flags word")
    if changed and not dry_run:
        with open(os.path.join(ROOT, MAP_HEADERS_H), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    if changed or skipped:
        log.append((MAP_HEADERS_H, changed + skipped))
    return len(changed)


# ---------------------------------------------------------------- text banks
#
# pl_msg.narc is 724 message banks. 78 differ. They split cleanly in two:
#
#   60 have more (or fewer) messages than vanilla and, with a handful of
#   exceptions, nothing changed in the messages they share. Those are the NPC
#   dialogue for Ian's 91 edited field scripts: he appended lines rather than
#   rewriting them. Importing that text without the scripts that call it would
#   land half a change, and new messages need new symbolic ids, so they are left
#   for the script carry-over, which is already its own tracker item.
#
#   18 have exactly as many messages as vanilla, so every change is one message
#   swapped for another and the import is a straight per-index text replacement.
#   Those are handled here.
#
# Where a bank's text lives in res/ depends on the bank. Ten are free-standing
# res/text/<name>.json files. The rest are generated from other res/ data: item
# names and descriptions from res/items/data, move descriptions from res/moves,
# trainer names from res/trainers/data, species names and Pokedex entries from
# res/pokemon. TEXT_BANKS_BY_INDEX routes each one.
TEXT_BANK_TRAINER_NAMES = 618
TEXT_BANK_ITEM_DESCRIPTIONS = 391
TEXT_BANK_ITEM_NAMES = 392
TEXT_BANK_ITEM_NAMES_WITH_ARTICLES = 393
TEXT_BANK_ITEM_NAMES_PLURAL = 394
TEXT_BANK_MOVE_DESCRIPTIONS = 646
TEXT_BANK_ABILITY_DESCRIPTIONS = 612

# Single entries that deliberately differ from the base ROM inside a bank that
# is otherwise checked against it, keyed by bank and then by entry. A bank that
# grew in Phase 4 is still compared on the entries it shares with the base ROM
# (verify_narcs.py --text), so an intended rewording of one of those needs a
# line here or the gate reports it.
TEXT_ENTRIES_DIVERGED = {
    TEXT_BANK_MOVE_DESCRIPTIONS: {
        entry: "the Kaizo move data gave it a high critical-hit ratio, so its "
               "description says so (Ian, 2026-09-27)"
        for entry in (65, 224, 337, 404, 438)  # Drill Peck, Megahorn, Dragon Claw, X-Scissor, Power Whip
    },
}
# Element 7 put 22 of its new items (Eviolite to Ability Patch) in vanilla's
# unused item slots 113 to 134, whose name, article, plural and description
# were "???" or empty in the base ROM.
TEXT_ENTRIES_DIVERGED.update({
    bank: {entry: "one of element 7's new items, in a slot the base ROM left unused"
           for entry in range(113, 135)}
    for bank in (TEXT_BANK_ITEM_DESCRIPTIONS, TEXT_BANK_ITEM_NAMES,
                 TEXT_BANK_ITEM_NAMES_WITH_ARTICLES, TEXT_BANK_ITEM_NAMES_PLURAL)
})
# The Pocket PC took the Vs. Seeker's slot, 443. The base ROM renamed it in the
# item names but left "a Vs. Seeker" in the names with articles; the build
# writes both from the one name. It surfaced once element 7 grew the bank,
# which put its shared entries under comparison.
TEXT_ENTRIES_DIVERGED[TEXT_BANK_ITEM_NAMES_WITH_ARTICLES][443] = (
    "the Pocket PC, which the base ROM named in the item names only")
# The move reworks of 2026-10-06 rewrite the descriptions of the native moves
# they change (MOVE_REWORKS above).
TEXT_ENTRIES_DIVERGED[TEXT_BANK_MOVE_DESCRIPTIONS].update({
    _id: "the move reworks changed what the move does (Ian, 2026-10-06)"
    for _id in MOVE_REWORK_DESCRIBED
})
# Sturdy leaves its holder at 1 HP from a hit taken at full HP, as in the
# later games, so its description says so (Ian, 2026-09-29).
TEXT_ENTRIES_DIVERGED.setdefault(TEXT_BANK_ABILITY_DESCRIPTIONS, {})[5] = (
    "Sturdy's description gives its later-games rule, which Oxide has")
# Snow took hail's place (Ian, 2026-11-03, the Ice proposal's second lever):
# hail does no damage and raises an Ice type's Defense, so the Hail move's
# description and those of Snow Cloak, Ice Body and Snow Warning say
# "snowstorm" (Slush Rush's, which also does, is a Phase 4 entry the base ROM
# does not have).
TEXT_ENTRIES_DIVERGED[TEXT_BANK_MOVE_DESCRIPTIONS][258] = (
    "Hail summons snow, which raises Ice types' Defense and damages no one (Ian, 2026-11-03)")
TEXT_ENTRIES_DIVERGED[TEXT_BANK_MOVE_DESCRIPTIONS][130] = (
    "Skull Bash strikes in one turn and raises Defense as it lands (Ian, 2026-12-25)")
TEXT_ENTRIES_DIVERGED[TEXT_BANK_ABILITY_DESCRIPTIONS].update({
    entry: "snow took hail's place, so the ability's description says snowstorm (Ian, 2026-11-03)"
    for entry in (81, 115, 117)})  # Snow Cloak, Ice Body, Snow Warning
# The TM pass (2026-10-06) gives TM and HM numbers new moves, and a TM's
# description is its move's (tools/oxide/tm_items.py writes both from the TM
# list). Item ids 328 to 427 are ITEM_TM01 to ITEM_HM08, unchanged since
# vanilla.
TEXT_ENTRIES_DIVERGED[TEXT_BANK_ITEM_DESCRIPTIONS].update({
    entry: "a TM or HM's description follows its move, which the TM pass sets"
    for entry in range(328, 428)})
# Charon's fight (Ian, 2026-12-24) put the slip of paper with his code in the
# common scripts' bank (213), in a slot the base ROM left as garbage.
TEXT_ENTRIES_DIVERGED.setdefault(213, {})[255] = (
    "Charon's code, in a slot the base ROM left unused")

# Banks with an unchanged message count that this importer deliberately leaves
# alone, with why.
# Trades the encounter pass rebuilt (Ian, 2026-09-21). Their records are Oxide's
# now rather than the base ROM's, so carrying the base ROM's values back over
# them would undo the species, the IVs and the personality that makes them shiny.
# Keyed by the index in fld_trade.narc, which is enum NPCTradeID.
REBUILT_TRADES = {
    0: "Oreburgh: any Pokemon for a shiny Vullaby",
    1: "Eterna: any Pokemon for a shiny Popplio",
    2: "Snowpoint: a Snover for a shiny Suicune, Serious, 15 across (2026-09-26)",
    3: "Route 226: the Meister trades a Meloetta for a Finneon (2026-09-27)",
    4: "Canalave: the quay sailor trades a Chatot for a Tentacool, a fifth trade the base ROM has no record of (2026-12-25)",
}

TEXT_BANKS_SKIPPED = {
    74: "the Oreburgh trade takes any Pokemon for a Vullaby, and its lines now say so "
        "(Ian, 2026-12-25)",
    412: "species names decode identically; the bank differs only in bytes the decoder does not read",
    706: "Pokedex entries decode identically, same as species names",
    617: "trainer battle messages are keyed by TRMSG_* type per trainer, not by a flat bank index; "
         "mapping the 2,497 entries back needs trainerproc's packing order, which is its own job",
    117: "the Fan Club's gift menu names the species it hands out, and the encounter pass "
         "re-pooled that gift onto pick-list species (Ian, 2026-09-21)",
    568: "Sandgem's gift menu names the species it hands out, re-pooled with the same pass",
    578: "the Day Care man offers a Floette rather than the base ROM's Ditto "
         "(Ian, 2026-09-21), and his line names it",
    180: "Mindy in Snowpoint trades a Suicune for a Snover rather than a Haunter for a "
         "Medicham (Ian, 2026-09-26), and her lines name both",
    176: "the Snowpoint ferry sailor's refusal names Team Galactic, not the Pokemon "
         "League, now that the Battle Zone opens after Galactic HQ (battle-zone-plan.md)",
    192: "the Fight Area's arrival lines no longer assume the League or Spear Pillar, "
         "and four lines are added for the Beacon Badge gate (battle-zone-plan.md)",
    299: "Uxie's cavern holds the legendary pool's Acuity draw, so its line names the "
         "drawn species rather than UXIE (Ian, 2026-09-26)",
    293: "Mesprit's roamer is the legendary pool's roamer draw, so the scene's lines "
         "name the drawn species rather than MESPRIT (Ian, 2026-09-26)",
    141: "the clown's gift and its lines moved to the Restaurant (Ian, 2026-09-25), "
         "and the pick menu's orphaned species names went with the move",
    105: "the Underground is closed (Ian, 2026-09-27), so the Underground Man has a "
         "line saying so in place of the Explorer Kit gift",
    85: "the Underground is closed (Ian, 2026-09-27), so the woman who sent the "
        "player to the Underground Man for the Explorer Kit says the tunnels are sealed",
    477: "the Route 207 woman's search for Mira no longer ends in all nine evolution "
         "stones (Ian, 2026-09-27), so her two lines drop the promise",
    643: "the Meister on Route 226 trades a Meloetta rather than a Magikarp "
         "(2026-09-27), and two of his lines name it",
    370: "the trade nicknames: the Meister's Meloetta is MELOETTA, not the Magikarp's "
         "Foppa (2026-09-27)",
    # Stark Mountain comes before the Mt. Coronet climb (Ian, 2026-12-22);
    # Cynthia's new lines in Snowpoint fall under bank 176 above.
    288: "Saturn says the second Red Chain is being forged at Stark Mountain "
         "(Ian, 2026-12-22)",
    231: "the cave painting's wall is said to seal the way to the summit "
         "(Ian, 2026-12-22)",
    261: "the grunts, Looker and Buck speak of the second Red Chain "
         "(Ian, 2026-12-22)",
    262: "Mars, Jupiter and Charon speak of the second Red Chain "
         "(Ian, 2026-12-22)",
    263: "Buck warns that Charon might fight (Ian, 2026-12-24)",
    264: "Charon and Looker speak of the second Red Chain, and Charon fights with his code "
         "(Ian, 2026-12-22 and 24)",
}
# The gift clowns are gone (Ian, 2026-09-27; the encounter track's
# clown-replacements.md): each house's bank loses the giver's lines and the
# orphaned pick-menu names at its end. Sandgem's house (568) is listed above.
TEXT_BANKS_SKIPPED.update({
    i: "the gift clown and its lines removed (Ian, 2026-09-27)"
    for i in (38, 78, 574, 256, 97, 579, 159, 59)
})
# The options menu: UNLOCK FPS's third choice, SMOOTH, smooths the overworld since
# 2026-12-24, and its description, still vanilla's "three sets of button settings", now says what
# the option does. The bank keeps its size, so it is skipped whole.
TEXT_BANKS_SKIPPED[220] = "the UNLOCK FPS description rewritten for what its choices do (2026-12-24)"
# TEXT_BANK_ROUTE_217_WEST_HOUSE
TEXT_BANKS_SKIPPED[508] = "the cabin hiker lost his Heavy-Duty Boots, not an HM (Ian, 2026-12-25)"
# Fossils wait for Cycling Road (Ian, 2026-09-30): the researcher's unreachable
# "not yet" line, vanilla's wait for the Explorer Kit, now says why he waits.
TEXT_BANKS_SKIPPED[79] = "the Mining Museum's reviver waits for Cycling Road, and his line says so (2026-09-30)"
# The reward table (step 10 of docs/oxide/alpha-readiness.md, 2026-10-07)
# changed what 25 givers hand over, and each one's lines now name and explain
# the new item. Two of these banks were already skipped for other reasons.
for _i in (56, 61, 67, 85, 87, 98, 109, 133, 143, 144, 162, 165, 178, 257, 276, 470, 483,
           488, 500, 504, 517, 561, 574, 589, 594):
    _why = "a gift the reward table changed (2026-10-07), and its lines name the new item"
    TEXT_BANKS_SKIPPED[_i] = (TEXT_BANKS_SKIPPED[_i] + "; then " + _why
                              if _i in TEXT_BANKS_SKIPPED else _why)
# The Veilstone warehouse grunts are Officers Tyche and Hermes (Ian,
# 2026-10-29), so the scene's speaker labels name them, and Hermes no longer
# runs "like the grunts we are".
_why = "the warehouse grunts' lines name Officers Tyche and Hermes (Ian, 2026-10-29)"
TEXT_BANKS_SKIPPED[143] = (TEXT_BANKS_SKIPPED[143] + "; then " + _why
                           if 143 in TEXT_BANKS_SKIPPED else _why)
# The Pokemon Mansion's knockout (Ian, 2026-10-31) has no turn target and no
# Rich Boy Liam, ends with Lady Celeste every time and gives an Ability
# Capsule, so its bank loses the turn and Liam lines and gains the gift's.
TEXT_BANKS_SKIPPED[490] = ("the maid knockout's lines: no turn target or Liam, Celeste every time, "
                           "and her Ability Capsule (Ian, 2026-10-31)")
# Iron Island back on the story path (Ian, 2026-10-31): Barry at Canalave's
# library door waits for Riley's section, not HM Strength, and his line says so.
# Lucas or Dawn on Route 207 no longer gives the base ROM's Lucky Egg (Ian,
# 2026-10-31), so the hand choice and the egg's lines go.
TEXT_BANKS_SKIPPED[477] += ("; then the Lucky Egg's lines and the hand choice before it removed "
                            "(Ian, 2026-10-31)")
TEXT_BANKS_SKIPPED[54] = ("Barry at the library door sends the player to Iron Island rather than "
                          "for HM Strength (Ian, 2026-10-31)")
# The whole of Iron Island in Byron's split (Ian, 2026-10-31): Canalave's Gym
# Guide gains the line that turns the player back until Riley's tag battle.
TEXT_BANKS_SKIPPED[56] += ("; then the Gym Guide's line sending the player to Iron Island first "
                           "(Ian, 2026-10-31)")

# The level-cap line after Candice and after Volkner matched an older cap
# sheet (62 and 78); the engine's table sets 60 (HQ's split) and 71
# (Barry's), and the lines now say so (2026-10-31). Both banks are skipped
# for the reward table already.
for _i in (178, 165):
    TEXT_BANKS_SKIPPED[_i] += "; then its level-cap line matches the engine's table (2026-10-31)"

# Eterna's Oak asks the player back after the Hall of Fame before he gives
# the Upgrade and sets the birds roaming (Ian, 2026-10-31).
TEXT_BANKS_SKIPPED[103] = ("Oak asks the player back after the Hall of Fame before he gives the "
                           "Upgrade and the roaming birds (Ian, 2026-10-31)")
# Pal Park's lobby gains the partner double's lines (Ian, 2026-10-31).
TEXT_BANKS_SKIPPED[515] = ("the Pal Park partner double's lines: Lucas or Dawn and two Galactic "
                           "officers (Ian, 2026-10-31)")
# The Pal Park officers are Phobos and Deimos, the Jubilife pair (Ian, 2026-10-31).
TEXT_BANKS_SKIPPED[515] += "; then the officers named Phobos and Deimos (Ian, 2026-10-31)"
# Argenta, the Hall Matron, in the lobby's north gallery (Ian, 2026-11-01):
# her lines go at the end of the bank, so every earlier id stays.
TEXT_BANKS_SKIPPED[515] += "; then Argenta's lines and her item bundle (Ian, 2026-11-01)"
# Jubilife's two grunts are Officers Phobos and Deimos (Ian, 2026-10-31), so the
# Rowan scene's speaker labels name them and they name themselves.
TEXT_BANKS_SKIPPED[23] = ("the Rowan scene's grunts are Officers Phobos and Deimos, and their "
                          "lines name them (Ian, 2026-10-31)")
# Barry on Canalave's bridge sends the player to Pal Park until its partner
# double is won (Ian, 2026-10-31).
TEXT_BANKS_SKIPPED[54] += ("; then Barry on the bridge sends the player to Pal Park until its "
                           "partner double is won (Ian, 2026-10-31)")

# Iron Island B2F's two grunts are Officers Boreas and Laverna (Ian,
# 2026-11-01), so the scene's speaker labels name them and Laverna is no
# one's brother.
TEXT_BANKS_SKIPPED[277] = ("the B2F grunts' lines name Officers Boreas and Laverna "
                           "(Ian, 2026-11-01)")
# The Veilstone northeast house's man gives nothing now (Ian, 2026-11-02):
# his seven gift lines, which still named vanilla's Porygon, are gone, and
# his after-gift line and the woman's line renumber to 0 and 1.
TEXT_BANKS_SKIPPED[159] += "; then the man's Elekid gift and its lines removed (Ian, 2026-11-02)"
# Vitamins leave the game (Ian, 2026-12-22): the Veilstone Dept. Store's 2F says
# the counter has closed, and the Battleground's partners name their new gifts.
for _i, _why in ((149, "the vitamin counter's lines rewritten now that it is gone"),
                 (593, "Mints and Bottle Caps in place of the vitamins")):
    _why += " (Ian, 2026-12-22)"
    TEXT_BANKS_SKIPPED[_i] = (TEXT_BANKS_SKIPPED[_i] + "; then " + _why
                              if _i in TEXT_BANKS_SKIPPED else _why)
# Route 210's TM55 lines moved to the North's bank with the gift (2026-12-22).
for _i in (483, 485):
    _why = "Route 210's TM55 gift and its lines moved to the North's Black Belt (2026-12-22)"
    TEXT_BANKS_SKIPPED[_i] = (TEXT_BANKS_SKIPPED[_i] + "; then " + _why
                              if _i in TEXT_BANKS_SKIPPED else _why)
# Mints and Bottle Caps come only from three optional bosses, and the
# Restaurant is rebuilt around a meal and the chef's special (Ian, 2026-12-22;
# docs/oxide/restaurant.md).
for _i, _why in ((147, "Dahlia's lines for her one Mint"),
                 (402, "the Restaurant's meal and chef's special"),
                 (516, "a Silk Scarf in place of the Focus Sash"),
                 (593, "Sitrus Berries in place of the Mints and Bottle Caps")):
    _why += " (Ian, 2026-12-22)"
    TEXT_BANKS_SKIPPED[_i] = (TEXT_BANKS_SKIPPED[_i] + "; then " + _why
                              if _i in TEXT_BANKS_SKIPPED else _why)
# Palmer's lines at Route 224's mouth, and Barry's hint after his League fight
# that his father is there (Ian, 2026-12-22; docs/oxide/league-build.md).
for _i, _why in ((521, "Palmer's lines"),
                 (184, "Barry says where his father is")):
    _why += " (Ian, 2026-12-22)"
    TEXT_BANKS_SKIPPED[_i] = (TEXT_BANKS_SKIPPED[_i] + "; then " + _why
                              if _i in TEXT_BANKS_SKIPPED else _why)
# Mira's rescue in Wayward Cave (Ian, 2026-12-25): she warns of Team Galactic
# and asks before she comes along, Route 207's scientist pays with one stone,
# and Boreas and Laverna remember the player on Iron Island.
for _i, _why in ((272, "Mira warns of Team Galactic on the way out"),
                 (277, "Boreas and Laverna remember a player who led Mira out"),
                 (477, "the scientist offers a choice of one evolution stone for Mira"),
                 # Marley to Shaymin (docs/oxide/marley-build.md)
                 (251, "Marley asks before the battle and gives a Mint"),
                 (521, "Palmer's prize, and the scene at the stone tablet with Marley, Riley, Buck, Cheryl and Mira")):
    _why += " (Ian, 2026-12-25)"
    TEXT_BANKS_SKIPPED[_i] = (TEXT_BANKS_SKIPPED[_i] + "; then " + _why
                              if _i in TEXT_BANKS_SKIPPED else _why)

# The optional set fights leave with their split's badge (Ian, 2026-12-25;
# docs/oxide/expiring-fights.md).
for _i, _why in ((147, "Dahlia says when her tour moves on"),
                 (156, "the counter opens without Dahlia"),
                 (229, "Thorton says when he leaves"),
                 (402, "the waiter says when the meals end"),
                 (490, "Darach and the maids say when they stop"),
                 (492, "Darach took the Egg along"),
                 (515, "Argenta says when she leaves"),
                 # and the seven prizes of trainers who are passing through
                 (162, "Percy's lines"), (473, "Dolly's and her cameraman's lines"), (517, "the circus's lines"),
                 (522, "Nima's and Blaise's lines"), (527, "Janus's lines"), (531, "Jo's and Hank's lines")):
    _why += " (Ian, 2026-12-25)"
    TEXT_BANKS_SKIPPED[_i] = (TEXT_BANKS_SKIPPED[_i] + "; then " + _why
                              if _i in TEXT_BANKS_SKIPPED else _why)

# Lines the final audit before alpha 1 found out of date (Ian, 2026-12-25;
# docs/oxide/final-audit-2026-12-25.md).
for _i, _why in ((50, "the original's obedience rule left out"),
                 (57, "an HM comes from who gives it now"),
                 (65, "a used HM is gone, as a TM is"),
                 (101, "the original's obedience rule left out"),
                 (106, "the closed Underground left out"),
                 (150, "the third floor's people speak of what it sells"),
                 (151, "the fourth floor's clerks sell nothing now"),
                 (164, "a line too wide for its box"),
                 (169, "the Underground is sealed off"),
                 (232, "the lost grunt is an officer in Oxide"),
                 (248, "the hiker asks for a favor, and a used HM is gone"),
                 (278, "a held item evolves at a level, with no trade"),
                 (360, "Scorbunny's ball names Scorbunny"),
                 (478, "a sign without the Underground"),
                 (494, "shards without the closed Underground"),
                 (525, "a trainer's line without the closed Battle Frontier"),
                 (529, "the starters named are the ones Oxide has"),
                 (530, "badges in place of the Hall of Fame"),
                 (596, "the beach, not the Underground")):
    _why += " (Ian, 2026-12-25)"
    TEXT_BANKS_SKIPPED[_i] = (TEXT_BANKS_SKIPPED[_i] + "; then " + _why
                              if _i in TEXT_BANKS_SKIPPED else _why)

# Slips in the teleporting Abra's lines, which came with the base ROM, listed
# on the page of lines added to the game (Ian, 2026-12-29).
for _i, _why in ((85, "Eterna's Abra names Eterna, not Sandgem"),
                 (106, "the teleport menu says Solaceon Town"),
                 (266, "Distortion World spelled right"),
                 (268, "a grammar slip"),
                 (521, "Route 224 with its capital"),
                 (554, "Pokémon with its accent, and two sentences instead of a comma")):
    _why += " (Ian, 2026-12-29)"
    TEXT_BANKS_SKIPPED[_i] = (TEXT_BANKS_SKIPPED[_i] + "; then " + _why
                              if _i in TEXT_BANKS_SKIPPED else _why)

TEXT_ENTRIES_DIVERGED[TEXT_BANK_ABILITY_DESCRIPTIONS].update({
    entry: "its description says what the ability also does in Oxide (Ian, 2026-12-25)"
    for entry in (12, 20, 31, 35, 39, 114)})  # Oblivious, Own Tempo, Lightning Rod, Illuminate, Inner Focus, Storm Drain


def text_bank_names():
    return [l.strip() for l in open(os.path.join(ROOT, "generated", "text_banks.txt")) if l.strip()]


def decode_text_bank(msgenc, charmap, data, tmpdir, tag):
    """Run the repo's own msgenc in decode mode over one bank's bytes."""
    import subprocess
    binpath = os.path.join(tmpdir, tag + ".bin")
    jsonpath = os.path.join(tmpdir, tag + ".json")
    with open(binpath, "wb") as f:
        f.write(data)
    subprocess.run([msgenc, "-d", "--json", "-c", charmap, jsonpath, binpath],
                   check=True, capture_output=True)
    with open(jsonpath, encoding="utf-8") as f:
        return json.load(f)["messages"]


def message_body(msg):
    """A decoded message is either text or an unused slot msgenc calls garbage."""
    return msg["en_US"] if "en_US" in msg else ("garbage", msg.get("garbage"))


def text_targets(index, count):
    """[(json path, key path)] for each message in bank `index`, or None if this
    importer does not know where that bank's text lives. Index into the bank is
    the item / move / trainer id for the generated banks."""
    if index == TEXT_BANK_TRAINER_NAMES:
        return [(trainer_json(i), ["name"]) for i in range(count)]
    if index == TEXT_BANK_ITEM_NAMES:
        return [(item_json(i), ["name"]) for i in range(count)]
    if index == TEXT_BANK_ITEM_DESCRIPTIONS:
        return [(item_json(i), ["description"]) for i in range(count)]
    if index == TEXT_BANK_MOVE_DESCRIPTIONS:
        d = [move_dir(i) for i in range(count)]
        return [(os.path.join(x, "data.json") if x else None, ["description"]) for x in d]
    name = text_bank_names()[index][len("TEXT_BANK_"):].lower()
    path = os.path.join(ROOT, "res", "text", name + ".json")
    if os.path.isfile(path):
        return [(path, ["messages", i, "en_US"]) for i in range(count)]
    return None


def import_text(base, van, msgenc, charmap, tmpdir, dry_run, log):
    """Carry over the banks whose message count is unchanged. Returns the number
    of res/ files changed."""
    bb, vb = base.narc("msgdata/pl_msg.narc"), van.narc("msgdata/pl_msg.narc")
    names = text_bank_names()
    touched, resized, unknown = set(), [], []
    for i in range(len(bb)):
        if bb[i] == vb[i]:
            continue
        new = decode_text_bank(msgenc, charmap, bb[i], tmpdir, f"{i}_base")
        old = decode_text_bank(msgenc, charmap, vb[i], tmpdir, f"{i}_van")
        if len(new) != len(old):
            resized.append((i, names[i], len(old), len(new)))
            continue
        if i in TEXT_BANKS_SKIPPED:
            continue
        targets = text_targets(i, len(new))
        if targets is None:
            unknown.append((i, names[i]))
            continue
        for slot, (nm, om) in enumerate(zip(new, old)):
            nv, ov = message_body(nm), message_body(om)
            if nv == ov:
                continue
            path, keys = targets[slot]
            if path is None:
                log.append((f"{names[i]}[{slot}]", [f"text changed but no res/ file for it; skipped: {ov!r} -> {nv!r}"]))
                continue
            if isinstance(nv, tuple) or isinstance(ov, tuple):
                log.append((f"{names[i]}[{slot}]", [f"unused slot gained or lost text; skipped: {ov!r} -> {nv!r}"]))
                continue
            # {TRNAME} is a text-compression tag, not part of the name.
            # trainerproc decides per trainer whether to emit it (emit_name's
            # uncompressed_classes and uncompressed_trainers leave it off for
            # rivals, the Frontier brains and the five Battleground trainers),
            # and the base ROM has it on every entry because DSPRE re-tagged the
            # whole bank when it saved. Strip it and let trainerproc's rule
            # stand, which also means 38 entries where the base ROM tags a name
            # vanilla leaves untagged are correctly not treated as edits.
            if i == TEXT_BANK_TRAINER_NAMES:
                nv = nv.replace("{TRNAME}", "")
                why = TRAINERS_DIVERGED.get(os.path.basename(path)[:-len(".json")], {}).get("name")
                if why:
                    log.append((os.path.relpath(path, ROOT), [f"name: diverged, left alone ({why})"]))
                    continue
            text = open(path, encoding="utf-8").read()
            if jsonstyle.get_value(text, keys) == nv:
                continue
            text = jsonstyle.replace_value(text, keys, nv)
            if not dry_run:
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(text)
            touched.add(path)
            log.append((os.path.relpath(path, ROOT), [f"{names[i]}[{slot}]: {ov!r} -> {nv!r}"]))
    log.append(("pl_msg.narc (partially imported)", [
        f"{len(resized)} banks changed message count and are left for the script carry-over: "
        + ", ".join(f"{n} ({a}->{b})" for _, n, a, b in resized),
    ] + [f"{names[i]}: skipped, {why}" for i, why in TEXT_BANKS_SKIPPED.items()]
      + [f"{n}: same message count but no known res/ home; skipped" for _, n in unknown]))
    return len(touched)


HEIGHT_SLOTS = (("back", "female"), ("back", "male"), ("front", "female"), ("front", "male"))


def import_heights(base, van, dry_run, log):
    """Sprite Y-offsets from height.narc into each species' sprite_data.json.

    height.narc holds four members per species (back female, back male, front
    female, front male), empty where the species has no such gender. The base
    ROM changes 298 of them. 134 are real: they come with its new sprite set
    (the visual overhaul, which Ian ruled on 2026-09-27 comes over whole), and
    they mostly move the male offset alone because the new set replaced mostly
    male sprites. The other 164 are DSPRE writing a zero byte where the species
    has no such gender; the decomp derives those empty members from the gender
    ratio, and verify_narcs reads a lone zero byte as padding.

    This was a report of what was skipped until 2026-09-27, when the male-only
    pattern was taken for a sign of a re-save; it was a sign of new sprites."""
    b = base.narc("poketool/pokegra/height.narc")
    v = van.narc("poketool/pokegra/height.narc")
    written = 0
    for sp in range(1, 494):
        folder = species_dir(sp)
        path = os.path.join(folder, "sprite_data.json")
        text = open(path, encoding="utf-8").read()
        changes = []
        for k, (face, gender) in enumerate(HEIGHT_SLOTS):
            nb, nv = bytes(b[4 * sp + k]), bytes(v[4 * sp + k])
            if nb == nv or not nv or not nb:
                continue  # unchanged, or a gender this species does not have
            key = [face, "y_offset", gender]
            old = jsonstyle.get_value(text, key)
            if old == nb[0]:
                continue
            changes.append(f"{face} {gender} y_offset {old} -> {nb[0]}")
            text = jsonstyle.replace_value(text, key, nb[0])
        if changes:
            written += len(changes)
            log.append((f"{os.path.basename(folder)}/sprite_data.json", changes))
            if not dry_run:
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(text)
    return written


def report_skipped_items(base, van, log):
    """The six vitamin records are malformed in the base ROM, so there is
    nothing to carry over; this records why."""
    b, v = base.narc("itemtool/itemdata/pl_item_data.narc"), van.narc("itemtool/itemdata/pl_item_data.narc")
    differ = [i for i in range(len(b)) if b[i] != v[i]]
    changes = [f"{len(differ)} of {len(b)} records differ: "
               + ", ".join(ITEMS.get(i, str(i)) for i in differ)]
    for i in differ:
        changes.append(f"{ITEMS.get(i, i)}: {len(v[i])} bytes -> {len(b[i])} bytes")
    changes.append("every differing record grew from ItemData's 34 bytes to 36, with the "
                   "vitamin's EV amount zeroed and everything after it shifted one byte right, "
                   "so the friendship values no longer line up with the struct")
    changes.append("reading this as DSPRE writing a malformed record, not an edit; skipped "
                   "pending Ian. The vitamin change he described is the EV cap (100 -> 252), "
                   "which is a code edit and is already its own tracker item")
    log.append(("pl_item_data.narc (not imported)", changes))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--vanilla", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--msgenc", default="build/tools/msgenc/msgenc",
                    help="the repo's own message tool, used to decode text banks")
    ap.add_argument("--charmap", default="tools/msgenc/charmap.txt")
    ap.add_argument("--skip-text", action="store_true",
                    help="skip the text banks (they need a built msgenc)")
    ap.add_argument("--report", default="tools/oxide/import_report.md")
    a = ap.parse_args()

    base, van = Rom(a.base), Rom(a.vanilla)
    log = []
    counts = {}

    # Species whose evolutions Phase 4 element 3 added to, so the base ROM's
    # list is no longer the whole truth and re-importing it would drop the new
    # entry. Everything else about these species is still carried over.
    EVOLUTIONS_EXTENDED = {
        57: "Primeape gains Annihilape", 123: "Scyther gains Kleavor",
        130: "Gyarados gains Gyarados M", 133: "Eevee gains Sylveon",
        194: "Wooper gains Clodsire", 370: "Luvdisc gains Alomomola",
        428: "Lopunny gains Lopunny M",
    }

    # Species whose own evolution Ian changed since the base ROM.
    EVOLUTIONS_DIVERGED = {
        300: "Skitty evolves by levelling up knowing Charm (Ian, 2026-12-24)",
    }

    # Species whose wild ones held an evolution item, which Ian took off. The
    # set is verify_narcs.py's, so the two tools cannot disagree.
    from verify_narcs import WILD_EVOLUTION_ITEMS_REMOVED

    # Species whose trade evolutions element 8 stripped, since the base ROM's
    # level-up routes to the same species made them unreachable. Re-importing
    # the base ROM's list would put the trade entries back.
    TRADE_EVOLUTIONS_STRIPPED = {
        61: "Poliwhirl", 64: "Kadabra", 67: "Machoke", 75: "Graveler",
        79: "Slowpoke", 93: "Haunter", 95: "Onix", 112: "Rhydon",
        117: "Seadra", 123: "Scyther", 125: "Electabuzz", 126: "Magmar",
        137: "Porygon", 233: "Porygon2", 356: "Dusclops", 366: "Clamperl",
    }

    # Species whose level-up learnset Oxide has changed on purpose since the
    # base ROM, so re-importing the base ROM's list would undo it. The rest of
    # the record is still carried over. Same idea as MOVES_DIVERGED.
    LEARNSETS_DIVERGED = {
        215: "Sneasel loses Beat Up, which leaves the game (Ian, 2026-09-26)",
        228: "Houndour loses Beat Up, which leaves the game (Ian, 2026-09-26)",
        229: "Houndoom loses Beat Up, which leaves the game (Ian, 2026-09-26)",
    }
    # The natives that lose their weather moves by level-up, because the
    # player never sets weather (Ian, 2026-09-26; the moves half, 2026-09-30).
    # verify_narcs.WEATHER_LEVEL_UP_REMOVED is the same set.
    for i in (7, 8, 9, 60, 61, 79, 80, 95, 126, 131, 144, 145, 146, 183, 184, 194, 195,
              208, 240, 245, 246, 247, 248, 270, 273, 299, 328, 329, 330, 350, 351, 361,
              362, 363, 364, 365, 420, 421, 422, 423, 437, 443, 444, 445, 456, 457, 467,
              470, 471, 473, 476, 478, 490):
        LEARNSETS_DIVERGED[i] = "loses its weather moves: the player never sets weather (Ian, 2026-09-30)"
    # Since the learnset rewrite of 2026-10-06 Oxide authors every level-up
    # list (tools/oxide/balance/learnrewrite.py, checked by learncheck.py and
    # test_learnrewrite.py), so no re-import touches one.
    LEARNSETS_AUTHORED = True
    LEARNSETS_AUTHORED_WHY = "authored by the learnset rewrite of 2026-10-06"
    # Since the TM pass of 2026-10-06 every species' TM list is authored on
    # the new TM list (tools/oxide/balance/tmcompat.py), so no re-import
    # touches one either.
    TMS_AUTHORED = True
    TMS_AUTHORED_WHY = "authored by the TM pass of 2026-10-06"

    # The weather TMs (Hail, Sunny Day, Rain Dance, Sandstorm): a record whose
    # TM list carries none of them keeps none on a re-import, since no species
    # the player can own learns them (Ian, 2026-09-30); one the player cannot
    # own still carries them, for trainers, and is imported as it stands.
    WEATHER_TMS = {"TM07", "TM11", "TM18", "TM37"}

    # Records whose abilities Oxide has changed on purpose since the base ROM.
    # 499 and 500 are Wormadam's Sandy and Trash forms, which the base ROM gave
    # Snow Cloak, a slip: every official game gives all three forms
    # Anticipation, as the Plant form here has (Ian, 2026-09-27).
    ABILITIES_DIVERGED = {
        499: "Wormadam's Sandy form takes Anticipation back from Snow Cloak (Ian, 2026-09-27)",
        500: "Wormadam's Trash form takes Anticipation back from Snow Cloak (Ian, 2026-09-27)",
        # The player never sets or ends weather (Ian, 2026-09-29): the weather
        # abilities moved to the hidden slot.
        54: "Psyduck: Damp and Swift Swim; Cloud Nine is hidden (Ian, 2026-09-29)",
        55: "Golduck: Damp and Swift Swim; Cloud Nine is hidden (Ian, 2026-09-29)",
        248: "Tyranitar: Unnerve; Sand Stream is hidden (Ian, 2026-09-29 and 2026-09-30)",
        449: "Hippopotas: Thick Fat; Sand Stream is hidden (Ian, 2026-09-29)",
        450: "Hippowdon: Thick Fat; Sand Stream is hidden (Ian, 2026-09-29)",
        459: "Snover: Adaptability and Soundproof; Snow Warning is hidden (Ian, 2026-09-29)",
        460: "Abomasnow: Adaptability and Soundproof; Snow Warning is hidden (Ian, 2026-09-29)",
        # The blind buff review (Ian, 2026-09-29): the sheet's ability slips and
        # the junk-ability fixes.
        25: "Pikachu: Reckless (Ian, 2026-09-29)",
        26: "Raichu: Lightning Rod (Ian, 2026-09-29)",
        80: "Slowbro: Regenerator and Own Tempo (Ian, 2026-09-29)",
        97: "Hypno: Insomnia only (Ian, 2026-09-29)",
        163: "Hoothoot: Insomnia and Tinted Lens (Ian, 2026-09-29)",
        170: "Chinchou: Volt Absorb and Water Absorb (Ian, 2026-09-29)",
        171: "Lanturn: Volt Absorb and Water Absorb (Ian, 2026-09-29)",
        194: "Wooper: Water Absorb and Unaware (Ian, 2026-09-29)",
        195: "Quagsire: Water Absorb and Unaware (Ian, 2026-09-29)",
        199: "Slowking: Regenerator and Own Tempo (Ian, 2026-09-29)",
        220: "Swinub: Snow Cloak and Thick Fat (Ian, 2026-09-29)",
        221: "Piloswine: Snow Cloak and Thick Fat (Ian, 2026-09-29)",
        225: "Delibird: Vital Spirit and Adaptability (Ian, 2026-09-29)",
        300: "Skitty: Cute Charm (Ian, 2026-09-29)",
        301: "Delcatty: Cute Charm (Ian, 2026-09-29)",
        402: "Kricketune: Hyper Cutter and Technician (Ian, 2026-09-29)",
        # The review's second answers (Ian, 2026-09-29).
        413: "Wormadam: Anticipation and Overcoat, moved up from hidden (Ian, 2026-09-29)",
        348: "Armaldo: Swift Swim and Battle Armor, the sheet's (Ian, 2026-09-29)",
        250: "Ho-Oh: Magic Guard, Kaizo's, for the trainer that has it (Ian, 2026-09-29)",
        # Lines whose hidden ability repeated a regular one, and Kaizo's
        # Gallade (Ian, 2026-09-29).
        6: "Charizard: Blaze only; Solar Power stays hidden (Ian, 2026-09-29)",
        443: "Gible: Rough Skin; Sand Veil is hidden (Ian, 2026-09-29)",
        444: "Gabite: Rough Skin and Shed Skin; Sand Veil is hidden (Ian, 2026-09-29)",
        445: "Garchomp: Rough Skin; Sand Veil is hidden (Ian, 2026-09-29)",
        60: "Poliwag: Swift Swim and Water Absorb (Ian, 2026-09-29)",
        61: "Poliwhirl: Swift Swim and Water Absorb (Ian, 2026-09-29)",
        62: "Poliwrath: Swift Swim and Water Absorb (Ian, 2026-09-29)",
        320: "Wailmer: Pressure and Water Veil (Ian, 2026-09-29)",
        321: "Wailord: Pressure and Water Veil (Ian, 2026-09-29)",
        475: "Gallade: Hyper Cutter and Steadfast, as Kaizo's ROM has (Ian, 2026-09-29)",
        99: "Kingler: Hyper Cutter and Sheer Force; Shell Armor is hidden (Ian, 2026-09-29)",
        471: "Glaceon: Ice Scales in place of Snow Cloak (Ian, 2026-12-24)",
        472: "Gliscor: Hyper Cutter and Sand Veil, as Gligar (Ian, 2026-12-23)",
        # The abilities nobody used, each approved by name (Ian, 2026-12-25).
        118: "Goldeen: Swift Swim and Lightning Rod, as Seaking (Ian, 2026-12-25)",
        119: "Seaking: Swift Swim and Lightning Rod, moved up from hidden (Ian, 2026-12-25)",
        224: "Octillery: Mega Launcher in place of Suction Cups, and Sniper (Ian, 2026-12-25)",
        367: "Huntail: Swift Swim and Strong Jaw (Ian, 2026-12-25)",
        441: "Chatot: Scrappy and Punk Rock (Ian, 2026-12-25)",
    }
    # The two forms also take Overcoat beside Anticipation (Ian, 2026-09-29).
    ABILITIES_DIVERGED[499] += "; Overcoat too (Ian, 2026-09-29)"
    ABILITIES_DIVERGED[500] += "; Overcoat too (Ian, 2026-09-29)"

    # Base stats the base ROM set by a slip, which Oxide has corrected to Ian's
    # change sheet ("My Version RomHack Docs", Pokemon Changes; Kaizo agrees for
    # the two cocoons). The rest of each record is still carried over.
    BASE_STATS_DIVERGED = {
        11: "Metapod's +30 goes on Sp. Def, not Sp. Atk (Ian, 2026-09-29)",
        14: "Kakuna's +30 goes on Sp. Def, not Sp. Atk (Ian, 2026-09-29)",
        292: "Shedinja's Sp. Def is 10, not 5 (Ian, 2026-09-29)",
        # The blind buff review (Ian, 2026-09-29): the sheet's slips and the
        # high-confidence stat changes.
        22: "Fearow's Sp. Atk is 31, the sheet's (Ian, 2026-09-29)",
        64: "Kadabra takes Kaizo's bulk, not its Speed (Ian, 2026-09-29)",
        73: "Tentacruel's Atk 80 and Sp. Atk 90, the sheet's (Ian, 2026-09-29)",
        75: "Graveler's Speed is 45, the sheet's (Ian, 2026-09-29)",
        110: "Weezing's Sp. Atk 90 and Sp. Def 85, the sheet's (Ian, 2026-09-29)",
        164: "Noctowl's Sp. Atk is 86, the sheet's (Ian, 2026-09-29)",
        195: "Quagsire's HP 105 and Sp. Def 75 (Ian, 2026-09-29)",
        225: "Delibird to 65/90/60/85/60/100 (Ian, 2026-09-29)",
        227: "Skarmory's Atk 85 and Sp. Def 80, the sheet's (Ian, 2026-09-29)",
        268: "Cascoon's Sp. Def is 55, the sheet's (Ian, 2026-09-29)",
        303: "Mawile's HP 70 and Sp. Def 75 (Ian, 2026-09-29)",
        354: "Banette's Speed is 85, the sheet's (Ian, 2026-09-29)",
        402: "Kricketune to 87/105/61/55/61/75 (Ian, 2026-09-29)",
        # The review's second answers (Ian, 2026-09-29).
        114: "Tangela's Sp. Def is 50, Kaizo's (Ian, 2026-09-29)",
        186: "Politoed's Atk is 85, Kaizo's (Ian, 2026-09-29)",
        232: "Donphan's Sp. Atk is 55, the sheet's (Ian, 2026-09-29)",
        479: "Rotom takes Kaizo's 50/65/107/105/107/91, its forms coming after Fantina's split "
             "(Ian, 2026-09-29)",
        # Kaizo's numbers for the species the player cannot catch, so trainer
        # teams carried over from Kaizo fight as they did there (Ian, 2026-09-29).
        39: "Jigglypuff to Kaizo's 115/45/38/60/55/20 (Ian, 2026-09-29)",
        51: "Dugtrio's Atk is 100, Kaizo's (Ian, 2026-09-29)",
        83: "Farfetch'd to Kaizo's 52/95/85/58/82/65 (Ian, 2026-09-29)",
        88: "Grimer's Sp. Def is 75, Kaizo's (Ian, 2026-09-29)",
        165: "Ledyba's Atk is 50, Kaizo's (Ian, 2026-09-29)",
        167: "Spinarak's Speed is 50, Kaizo's (Ian, 2026-09-29)",
        174: "Igglybuff to Kaizo's 90/45/20/45/25/20 (Ian, 2026-09-29)",
        243: "Raikou's Sp. Atk is 135, Kaizo's (Ian, 2026-09-29)",
        244: "Entei's Atk is 135, Kaizo's (Ian, 2026-09-29)",
        # Halfway to Kaizo's numbers for two legendaries the player can own.
        144: "Articuno's Sp. Atk 110 and Sp. Def 120 (Ian, 2026-09-29)",
        245: "Suicune's HP is 110 (Ian, 2026-09-29)",
        # The variants Ian took from their scores (2026-09-29;
        # docs/oxide/archive/reviews/buff-review/scores.md).
        67: "Machoke to 90/100/80/50/70/45 (Ian, 2026-09-29)",
        87: "Dewgong to Odyssey's 100/70/90/70/100/70 (Ian, 2026-09-29)",
        93: "Haunter to Kaizo's 60/50/60/115/75/110 (Ian, 2026-09-29)",
        99: "Kingler's HP 65 and Sp. Def 65 (Ian, 2026-09-29)",
        111: "Rhyhorn to 90/95/95/30/30/25 (Ian, 2026-09-29)",
        119: "Seaking to Odyssey's 85/105/70/65/80/70 (Ian, 2026-09-29)",
        171: "Lanturn's Def 68, Sp. Atk 86 and Sp. Def 86 (Ian, 2026-09-29)",
        185: "Sudowoodo to 85/110/115/30/80/30 (Ian, 2026-09-29)",
        229: "Houndoom's Sp. Atk 120 and Speed 105 (Ian, 2026-09-29)",
        247: "Pupitar's HP 80 and Atk 94 (Ian, 2026-09-29)",
        272: "Ludicolo's Def 80 and Sp. Atk 100 (Ian, 2026-09-29)",
        337: "Lunatone's Sp. Atk 110 and Sp. Def 95 (Ian, 2026-09-29)",
        338: "Solrock's Atk 110 and Def 95 (Ian, 2026-09-29)",
        400: "Bibarel's Def 70 and Sp. Def 70 (Ian, 2026-09-29)",
        414: "Mothim to 80/94/60/94/60/76 (Ian, 2026-09-29)",
        444: "Gabite to 68/90/75/50/65/82 (Ian, 2026-09-29)",
        # The alternate forms' stat pass (docs/oxide/alternate-forms-stats.md).
        38: "Ninetales to 85/65/84/95/109/117, the slow special caster beside Alolan "
            "Ninetales (Ian, 2026-11-02)",
    }

    # species: personal + learnset + evolutions live in one data.json
    bp, vp = base.narc("poketool/personal/pl_personal.narc"), van.narc("poketool/personal/pl_personal.narc")
    bl, vl = base.narc("poketool/personal/wotbl.narc"), van.narc("poketool/personal/wotbl.narc")
    be, ve = base.narc("poketool/personal/evo.narc"), van.narc("poketool/personal/evo.narc")
    n = 0
    for i in range(len(bp)):
        if bp[i] == vp[i] and bl[i] == vl[i] and be[i] == ve[i]:
            continue
        d = species_dir(i)
        if d is None:
            log.append((f"personal index {i}", ["record differs but has no data.json (egg/unknown form); skipped"]))
            continue
        new = decode_personal(bp[i]); old = decode_personal(vp[i])
        new["learnset.by_level"] = decode_learnset(bl[i]); old["learnset.by_level"] = decode_learnset(vl[i])
        if i in EVOLUTIONS_EXTENDED:
            log.append((d, [f"evolutions not carried over, {EVOLUTIONS_EXTENDED[i]} "
                            f"(Phase 4 element 3); the rest of the record still is"]))
        elif i in TRADE_EVOLUTIONS_STRIPPED:
            log.append((d, [f"evolutions not carried over, {TRADE_EVOLUTIONS_STRIPPED[i]}'s "
                            f"trade entries were stripped (element 8); the rest of the record still is"]))
        elif i in EVOLUTIONS_DIVERGED:
            log.append((d, [f"evolutions: diverged, left alone ({EVOLUTIONS_DIVERGED[i]})"]))
        else:
            new["evolutions"] = decode_evolutions(be[i]); old["evolutions"] = decode_evolutions(ve[i])
        # nested keys expressed with dots need to become real nesting for flatten()
        for k in ("learnset.by_tm", "learnset.by_level"):
            for dd in (new, old):
                dd.setdefault("learnset", {})[k.split(".")[1]] = dd.pop(k)
        with open(os.path.join(d, "data.json"), encoding="utf-8") as f:
            current_tms = set(json.load(f).get("learnset", {}).get("by_tm", []))
        if not current_tms & WEATHER_TMS:
            for dd in (new, old):
                dd["learnset"]["by_tm"] = [m for m in dd["learnset"]["by_tm"] if m not in WEATHER_TMS]
        if LEARNSETS_AUTHORED or i in LEARNSETS_DIVERGED:
            new["learnset"].pop("by_level")
            old["learnset"].pop("by_level")
            why = LEARNSETS_DIVERGED.get(i, LEARNSETS_AUTHORED_WHY)
            log.append((os.path.relpath(os.path.join(d, "data.json"), ROOT),
                        [f"learnset.by_level: diverged, left alone ({why})"]))
        if TMS_AUTHORED:
            new["learnset"].pop("by_tm")
            old["learnset"].pop("by_tm")
            log.append((os.path.relpath(os.path.join(d, "data.json"), ROOT),
                        [f"learnset.by_tm: diverged, left alone ({TMS_AUTHORED_WHY})"]))
        if i in BASE_STATS_DIVERGED:
            new.pop("base_stats")
            old.pop("base_stats")
            log.append((os.path.relpath(os.path.join(d, "data.json"), ROOT),
                        [f"base_stats: diverged, left alone ({BASE_STATS_DIVERGED[i]})"]))
        if i in WILD_EVOLUTION_ITEMS_REMOVED:
            new.pop("held_items")
            old.pop("held_items")
            log.append((os.path.relpath(os.path.join(d, "data.json"), ROOT),
                        ["held_items: diverged, left alone (no wild Pokemon holds an evolution item; "
                         "Ian, 2026-12-24)"]))
        if i in ABILITIES_DIVERGED:
            new.pop("abilities")
            old.pop("abilities")
            log.append((os.path.relpath(os.path.join(d, "data.json"), ROOT),
                        [f"abilities: diverged, left alone ({ABILITIES_DIVERGED[i]})"]))
        else:
            # A hidden ability is a third entry the base ROM's record has no slot
            # for (element 8; the natives' came from the donor, 2026-09-27), so it
            # rides along when the base ROM's two are compared and written.
            with open(os.path.join(d, "data.json"), encoding="utf-8") as f:
                hidden = json.load(f).get("abilities", [])[2:]
            new["abilities"] = new["abilities"] + hidden
            old["abilities"] = old["abilities"] + hidden
        if apply_diff(os.path.join(d, "data.json"), new, old, a.dry_run, log):
            n += 1
    counts["species"] = n

    # moves
    bm, vm = base.narc("poketool/waza/pl_waza_tbl.narc"), van.narc("poketool/waza/pl_waza_tbl.narc")
    n = 0
    for i in range(len(bm)):
        if bm[i] == vm[i]:
            continue
        d = move_dir(i)
        if d is None:
            log.append((f"move index {i}", ["record differs but has no data.json; skipped"]))
            continue
        new, old = decode_move(bm[i]), decode_move(vm[i])
        for field, why in MOVES_DIVERGED.get(os.path.basename(d), {}).items():
            new.pop(field, None)
            old.pop(field, None)
            log.append((os.path.relpath(os.path.join(d, "data.json"), ROOT),
                        [f"{field}: diverged, left alone ({why})"]))
        if apply_diff(os.path.join(d, "data.json"), new, old, a.dry_run, log):
            n += 1
    counts["moves"] = n

    # trainers
    bh, vh = base.narc("poketool/trainer/trdata.narc"), van.narc("poketool/trainer/trdata.narc")
    bpk, vpk = base.narc("poketool/trainer/trpoke.narc"), van.narc("poketool/trainer/trpoke.narc")
    n = 0
    resized = 0
    for i in range(len(bh)):
        if bh[i] == vh[i] and bpk[i] == vpk[i]:
            continue
        d = trainer_json(i)
        if d is None:
            log.append((f"trainer index {i}", ["record differs but has no data.json; skipped"]))
            continue
        new_header, new_mdt, new_ps = decode_trainer_header(bh[i])
        old_header, old_mdt, old_ps = decode_trainer_header(vh[i])
        new_party = decode_trainer_party(bpk[i], new_ps, new_mdt)
        old_party = decode_trainer_party(vpk[i], old_ps, old_mdt)
        # Count a resize only when the file actually needs rewriting, so a dry run
        # on an already-imported tree reports 0 here like every other counter.
        if apply_trainer_diff(d, new_header, new_party, old_header, old_party, a.dry_run, log):
            n += 1
            if len(new_party) != len(old_party):
                resized += 1
    counts["trainers"] = n
    counts["trainers_party_resized"] = resized

    # wild encounters
    bencs, vencs = base.narc("fielddata/encountdata/pl_enc_data.narc"), van.narc("fielddata/encountdata/pl_enc_data.narc")
    n = 0
    skipped_fields = 0
    authored = authored_encounters()
    authored_skipped = []
    for i in range(len(bencs)):
        if bencs[i] == vencs[i]:
            continue
        d = encounter_json(i)
        if d is None:
            log.append((f"encounter index {i}", ["record differs but has no json; skipped"]))
            continue
        stem = os.path.basename(d)[:-len(".json")]
        if stem in authored:
            authored_skipped.append(f"{stem}: authored, skipped ({authored[stem]})")
            continue
        new_enc, old_enc = decode_encounter(bencs[i]), decode_encounter(vencs[i])
        for key in ENCOUNTER_SKIP_KEYS:
            if new_enc[key] != old_enc[key]:
                skipped_fields += 1
            del new_enc[key], old_enc[key]
        if apply_scalar_diff(d, new_enc, old_enc, a.dry_run, log):
            n += 1
    counts["encounters"] = n
    log.append(("pl_enc_data.narc (partially imported)", [
        f"{skipped_fields} differing values in {', '.join(ENCOUNTER_SKIP_KEYS)} were not carried "
        f"over; see ENCOUNTER_SKIP_KEYS in this importer for why",
        f"{len(authored_skipped)} authored table(s) left alone; see AUTHORED and the sidecar",
    ] + authored_skipped))

    # in-game trades
    btr, vtr = base.narc("fielddata/pokemon_trade/fld_trade.narc"), van.narc("fielddata/pokemon_trade/fld_trade.narc")
    n = 0
    for i in range(len(btr)):
        if btr[i] == vtr[i]:
            continue
        if i in REBUILT_TRADES:
            log.append((f"npc trade index {i}",
                        [f"rebuilt by the encounter pass, left alone ({REBUILT_TRADES[i]})"]))
            continue
        d = trade_json(i)
        if d is None:
            log.append((f"npc trade index {i}", ["record differs but has no json; skipped"]))
            continue
        if apply_scalar_diff(d, decode_trade(btr[i]), decode_trade(vtr[i]), a.dry_run, log):
            n += 1
    counts["npc_trades"] = n

    if a.skip_text:
        counts["text"] = "skipped"
    else:
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            counts["text"] = import_text(base, van, a.msgenc, a.charmap, tmpdir, a.dry_run, log)

    counts["map_headers"] = import_map_headers(base.arm9, van.arm9, a.dry_run, log)
    counts["events"] = import_events(base, van, a.dry_run, log)

    counts["heights"] = import_heights(base, van, a.dry_run, log)
    counts["items"] = report_skipped_items(base, van, log)

    with open(a.report, "w", encoding="utf-8") as f:
        f.write("# Base ROM import report\n\n")
        f.write(f"base: `{os.path.basename(a.base)}`  vanilla: `{os.path.basename(a.vanilla)}`  ")
        f.write(f"dry run: {a.dry_run}\n\nFiles changed: {counts}\n\n")
        for rel, changes in log:
            f.write(f"## {rel}\n")
            for c in changes:
                f.write(f"- {c}\n")
            f.write("\n")
    print(f"{'would change' if a.dry_run else 'changed'}: {counts}; report at {a.report}")


if __name__ == "__main__":
    main()
