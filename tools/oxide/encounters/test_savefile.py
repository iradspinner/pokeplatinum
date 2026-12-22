"""The save reader (savefile.py), on a save built here byte by byte.

    PYTHONPATH=. python3 -m tools.oxide.encounters.test_savefile

The save is made in memory the way the game writes one: two copies, each a
normal block and a box block with footers and CRCs, Pokemon records
shuffled and encrypted as include/struct_defs/pokemon.h lays them out, and
empty slots as the encrypted zeros BoxPokemon_Init leaves. No real save is
in the repository, which is public. Ian's own save is read too when its
working copy is on this machine (~/roms/oxide-save-2026-09-21.sav, never the
original), and that check is skipped where it is not, as on a cloud session.
"""
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile

from . import model
from . import savefile as S

# The normal block this build writes: 0xD01C until element 7 widened the Bag
# by 184 bytes (2026-09-28), 0xD0D4 until the TM pass's two new TMs widened
# its TM pocket by 8 more (2026-10-06). The fixtures keep element 7's 18-box
# block by default, which test_savewatch's packed save counts on; a fixture
# that stands for a save from this build passes BOX_SIZE_30, the 30 PC boxes
# (2026-09-29), since no build writes the new normal block with 18.
NORMAL_SIZE, BOX_SIZE, BOX_SIZE_30 = 0xD0DC, 0x121E4, 0x1E310
OLD_NORMAL_SIZE = 0xD01C
IAN_COPY = os.path.expanduser("~/roms/oxide-save-2026-09-21.sav")
# His first save on a current ROM (53b863005), in his room after the intro.
IAN_CURRENT = os.path.expanduser("~/roms/oxide-save-2026-09-27-53b863005.sav")


def species_id(constant):
    return S._tables()["species"].index(constant)


def move_id(constant):
    return S._tables()["moves"].index(constant)


def ability_id(constant):
    return S._tables()["abilities"].index(constant)


def record(pv, species, moves, ability, exp=0, hidden=False, met=0, party_level=None,
           corrupt=False, swapped=False, trained=0, mint=0, ivs=31 | 31 << 5):
    """One Pokemon record as the game stores it. `trained` is the six Hyper
    Training bits (bit 0 HP ... bit 5 Sp. Def) and `mint` the byte a Mint
    writes, one more than the nature's index."""
    a = (struct.pack("<HHII", species, 0, 25097 | 32454 << 16, exp)
         + bytes([70, (1 if hidden else 0) | (2 if swapped else 0) | trained << 2, 0, 2])
         + bytes(12) + bytes(4))
    b = (struct.pack("<4H", *(moves + [0] * (4 - len(moves)))) + bytes(8)
         + struct.pack("<I", ivs) + bytes(4) + bytes([0, mint])
         + struct.pack("<H", ability) + struct.pack("<HH", 0, met))
    c, d = bytes(32), bytes(28) + bytes([5, 0, 0, 0])
    arranged = [None] * 4
    for blk, p in zip((a, b, c, d), S.BLOCK_POSITIONS[((pv & 0x3E000) >> 13) % 24]):
        arranged[p] = blk
    plain = b"".join(arranged)
    checksum = sum(struct.unpack("<64H", plain)) & 0xFFFF
    body = S._decode(plain, checksum)
    if corrupt:
        body = bytes([body[0] ^ 0xFF]) + body[1:]
    rec = struct.pack("<IHH", pv, 0, checksum) + body
    if party_level is not None:
        stats = bytes(4) + bytes([party_level, 0]) + struct.pack("<HH", 17, 20) + bytes(90)
        rec += S._decode(stats, pv)
    return rec


EMPTY = struct.pack("<IHH", 0, 0, 0) + S._decode(bytes(128), 0)


def footer(body, block, save_counter, block_counter, size):
    return (struct.pack("<IIII", save_counter, block_counter, size, S.SIGNATURE)
            + bytes([block, 0]) + struct.pack("<H", S.crc16(body)))


def make_save(party, boxed, normal_counters=(2, 3), box_counters=(1, 0), split=4, badges=0x1F,
              money=12345, normal_size=NORMAL_SIZE, box_size=BOX_SIZE, flags=(), variables=None,
              gender=0):
    """A 512 KB save. `boxed` is {(box, slot): record}; the counters say which
    copy of each block is newer (0 leaves that copy's block unwritten).
    `normal_size` other than this build's makes a save on an older layout,
    and `box_size` sets the box block, so the number of boxes. `flags` are
    flag ids to set (a beaten trainer, a picked-up item), for the alpha
    checklist's ticks; `variables` ({name: value}) sets variables, and
    `gender` the player's (0 a boy, 1 a girl)."""
    NORMAL_SIZE, BOX_SIZE = normal_size, box_size
    n_boxes = (BOX_SIZE - S.FOOTER_SIZE - 5) // S.BOX_STRIDE
    data = bytearray(b"\xff" * 0x80000)
    normal = bytearray(NORMAL_SIZE - S.FOOTER_SIZE)
    struct.pack_into("<HH", normal, S.TRAINER_ID_AT, 25097, 32454)
    struct.pack_into("<ii", normal, S.PARTY_AT, 6, len(party))
    struct.pack_into("<I", normal, 0x7C, money)
    normal[0x82] = badges
    lay = S._vars_layout()
    var = lay["values"]["VAR_LEVEL_CAP_SPLIT"] - lay["vars_start"]
    struct.pack_into("<H", normal, lay["at"] + 2 * var, split)
    for n in flags:
        normal[lay["at"] + 2 * lay["num_vars"] + n // 8] |= 1 << (n % 8)
    for name, value in (variables or {}).items():
        struct.pack_into("<H", normal, lay["at"] + 2 * (lay["values"][name] - lay["vars_start"]), value)
    normal[S.PLAYER_GENDER_AT] = gender
    for i, rec in enumerate(party):
        normal[S.PARTY_AT + 8 + i * S.PARTY_RECORD:S.PARTY_AT + 8 + (i + 1) * S.PARTY_RECORD] = rec
    boxes = bytearray(BOX_SIZE - S.FOOTER_SIZE)
    for i in range(n_boxes * 30):
        rec = boxed.get((i // 30 + 1, i % 30 + 1), EMPTY)
        boxes[4 + i * S.BOX_RECORD:4 + (i + 1) * S.BOX_RECORD] = rec
    for base, n_ctr, b_ctr in ((0, normal_counters[0], box_counters[0]),
                               (S.BACKUP_START, normal_counters[1], box_counters[1])):
        if n_ctr:
            data[base:base + NORMAL_SIZE] = normal + footer(normal, 0, 1, n_ctr, NORMAL_SIZE)
        if b_ctr:
            at = base + NORMAL_SIZE
            data[at:at + BOX_SIZE] = boxes + footer(boxes, 1, 1, b_ctr, BOX_SIZE)
    return bytes(data)


def main():
    results = []
    chimchar, glimmet = species_id("SPECIES_CHIMCHAR"), species_id("SPECIES_GLIMMET")
    party = [record(0x12345678, chimchar, [move_id("MOVE_SCRATCH"), move_id("MOVE_LEER")],
                    ability_id("ABILITY_BLAZE"), exp=S._tables()["exp"]["medium_slow"][6] + 10,
                    met=3, party_level=6)]
    names = S._tables()["move_names"]
    new_move = next(i for i, m in enumerate(S._tables()["moves"]) if i > S.VANILLA_MOVES
                    and names.get(m) not in (None, "", "-"))
    boxed = {(2, 5): record(0x0BADF00D, glimmet, [new_move], ability_id("ABILITY_TOXIC_DEBRIS")
                            if "ABILITY_TOXIC_DEBRIS" in S._tables()["abilities"] else 1,
                            exp=1000, hidden=True),
             (3, 1): record(0x0000BEEF, chimchar, [move_id("MOVE_SCRATCH")],
                            ability_id("ABILITY_BLAZE"), corrupt=True)}
    # A save from this build: since the TM pass's Bag (2026-10-06) no build
    # writes this normal block with element 7's 18 boxes, so it has 30.
    data = make_save(party, boxed, box_size=BOX_SIZE_30)
    s = S.parse(data, "synthetic")

    results.append(("each block comes from its newest valid copy: the backup's normal block "
                    "(counter 3), the primary's boxes (the backup's never written)",
                    s["blocks"][0]["copy"] == "backup" and s["blocks"][1]["copy"] == "primary"
                    and s["box_count"] == 30, str({k: v["copy"] for k, v in s["blocks"].items()})))
    p = s["party"][0] if s["party"] else {}
    results.append(("a party Pokemon decodes: species, level from its stats, moves, "
                    "ability from Oxide's u16 in block B, nature, trainer id",
                    p.get("species") == "SPECIES_CHIMCHAR" and p.get("level") == 6
                    and p.get("moves") == ["Scratch", "Leer"] and p.get("ability") == "Blaze"
                    and p.get("nature") == S.NATURES[0x12345678 % 25] and p.get("hp") == (17, 20)
                    and (s["trainer_id"], s["secret_id"]) == (25097, 32454), S.describe(p) if p else ""))
    # The game stores a party Pokemon's level; a boxed one's comes from its
    # experience on its species' curve, so the two must agree on a party
    # Pokemon (Chimchar is medium slow; reading every curve as medium fast
    # once gave level 5 here).
    results.append(("the level from experience follows the species' own curve and agrees "
                    "with the level the party stores",
                    p.get("level") == 6 and S._level("SPECIES_CHIMCHAR", p.get("exp", 0)) == 6,
                    f"stored {p.get('level')}, from experience "
                    f"{S._level('SPECIES_CHIMCHAR', p.get('exp', 0))}"))
    by_slot = {(m["box"], m["box_slot"]): m for m in s["boxes"]}
    g = by_slot.get((2, 5), {})
    results.append(("a boxed Pokemon decodes in its box and slot, with its level from "
                    "experience and its hidden ability bit",
                    g.get("species") == "SPECIES_GLIMMET" and g.get("hidden_ability") is True
                    and g.get("level") == S._level("SPECIES_GLIMMET", 1000) and g.get("level", 0) > 1,
                    S.describe(g) if g else "missing"))
    results.append(("empty slots, the encrypted zeros the game leaves, are not Pokemon",
                    len(s["boxes"]) == 2, f"{len(s['boxes'])} boxed"))
    era = s["era"]
    results.append(("the build signs: Oxide's layout since 2026-09-21, a move past vanilla's "
                    "467, a hidden ability; a record failing its checksum is a mismatch",
                    era["layout"] and any("467" in x and "element 4" in x for x in era["signs"])
                    and any("hidden" in x for x in era["signs"])
                    and any("box 3 slot 1" in x and "checksum" in x for x in era["mismatches"]),
                    "; ".join(era["mismatches"])))
    pr = s["progress"]
    results.append(("the save's progress: money and badges from the trainer, the level-cap "
                    "split from its variable (after the party and the bag), with the engine's cap",
                    # 0xDAC until element 7's Bag (2026-09-28), 0xE64 until the
                    # TM pass's two TMs (2026-10-06): the TM pocket's size is
                    # NUM_TMHMS, which the reader resolves.
                    pr["money"] == 12345 and pr["badges"] == 5 and pr["split"]
                    == {"index": 4, "name": "Wake", "cap": 44} and S._vars_layout()["at"] == 0xE6C
                    # the split names are the simulator's, so it can resume there
                    and S._vars_layout()["splits"][7] == "HQ"
                    and S._vars_layout()["splits"][12] == "Post",
                    f"{pr['badges']} badges, {pr['split']}"))
    # The caps are soft since 2026-10-29: a Pokemon may level past the cap in
    # force, and the OxiDex flags it. Fantina's split (2) has a cap of 33, so
    # a level 34 Chimchar is over it and a level 33 one, at it, is not. The
    # save shows both of the split's mini-bosses won (Jupiter 1's flag, Lucas
    # and Dawn 2's variable), so the split's own cap is the one in force.
    exp_at = S._tables()["exp"]["medium_slow"]
    lay = S._vars_layout()

    def chimchars(*levels):
        return [record(0x12345678 + i, chimchar, [move_id("MOVE_SCRATCH")], ability_id("ABILITY_BLAZE"),
                       exp=exp_at[lv], party_level=lv) for i, lv in enumerate(levels)]
    jupiter_won = [lay["values"]["FLAG_TEAM_GALACTIC_LEFT_ETERNA_BUILDING"]]
    lucas_dawn_won = {"VAR_ROUTE_207_COUNTERPART_TRIGGER_STATE": 1}
    capped = make_save(chimchars(34, 33), {}, split=2, box_size=BOX_SIZE_30,
                       flags=jupiter_won, variables=lucas_dawn_won)
    cs = S.parse(capped, "capped")
    over = S.over_cap(cs) if hasattr(S, "over_cap") else None
    lines = S.summary(cs)["party"]
    results.append(("a party member above the cap in force is flagged with the cap named, "
                    "and one at the cap is not",
                    cs["progress"]["split"]["cap"] == 33
                    and over == [{"slot": "party 1", "name": "Chimchar", "level": 34, "cap": 33,
                                  "fight": None}]
                    and lines[0].endswith("(over the cap of 33)") and "over the cap" not in lines[1]
                    and S.summary(cs).get("over_cap") == over,
                    f"{over}; {lines}"))
    # Mini-bosses' honour caps (Ian, 2026-10-29 and 2026-10-31), read from
    # fights.json: before Jupiter 1 is won Fantina's split flags above 29;
    # after it, above Lucas and Dawn 2's 31; in Wake's split, above Barry 4's
    # 42 until Pastoria's state shows him beaten, then above Wake's 44.
    def flagged(save):
        return [(m["level"], m["cap"], m["fight"]) for m in S.over_cap(S.parse(save, "honour"))]
    before_jupiter = make_save(chimchars(30, 29), {}, split=2, box_size=BOX_SIZE_30)
    hs = S.parse(before_jupiter, "honour")
    after_jupiter = make_save(chimchars(32, 31), {}, split=2, box_size=BOX_SIZE_30, flags=jupiter_won)
    wake_before = make_save(chimchars(43, 42), {}, split=4, box_size=BOX_SIZE_30)
    wake_after = make_save(chimchars(43, 42), {}, split=4, box_size=BOX_SIZE_30,
                           variables={"VAR_PASTORIA_CITY_STATE": 2})
    honour = {f["key"]: f["cap"] for f in S.honour_caps()} if hasattr(S, "honour_caps") else {}
    results.append(("a mini-boss's honour cap is in force until its win shows in the save: "
                    "Jupiter 1's 29, then Lucas and Dawn 2's 31, Barry 4's 42 before Wake's 44",
                    honour == {"barry_2": 11, "mars_1": 20, "jupiter_1": 29, "lucas_dawn_2": 31,
                               "barry_3": 36, "barry_4": 42, "cyrus_1": 47, "barry_5": 50,
                               "jupiter_2": 61}
                    and flagged(before_jupiter) == [(30, 29, "Jupiter 1")]
                    and S.summary(hs)["party"][0].endswith("(over Jupiter 1's honour cap of 29)")
                    and flagged(after_jupiter) == [(32, 31, "Lucas and Dawn 2")]
                    and flagged(wake_before) == [(43, 42, "Barry 4")]
                    and flagged(wake_after) == [],
                    f"{honour}; {flagged(before_jupiter) if honour else ''}"))
    # Byron's split runs in three stretches (Ian, 2026-10-31): above Cyrus 1's
    # 47 until Celestic's state shows him beaten, then above Barry 5's 50
    # until Canalave's does, then above Byron's 53.
    byron = {"before Cyrus 1": make_save(chimchars(48, 47), {}, split=5, box_size=BOX_SIZE_30),
             "before Barry 5": make_save(chimchars(51, 50), {}, split=5, box_size=BOX_SIZE_30,
                                         variables={"VAR_CELESTIC_TOWN_STATE": 1}),
             "after Barry 5": make_save(chimchars(53, 52), {}, split=5, box_size=BOX_SIZE_30,
                                        variables={"VAR_CELESTIC_TOWN_STATE": 1,
                                                   "VAR_CANALAVE_CITY_STATE": 1})}
    got = {k: flagged(v) for k, v in byron.items()} if hasattr(S, "honour_caps") else {}
    results.append(("Byron's split flags above Cyrus 1's 47, then Barry 5's 50, then none at 53",
                    got == {"before Cyrus 1": [(48, 47, "Cyrus 1")],
                            "before Barry 5": [(51, 50, "Barry 5")], "after Barry 5": []},
                    str(got)))
    # Each fight's win marker is one its own battle script sets, so a save
    # that shows it has won the fight.
    import re
    scripts = os.path.join(os.path.dirname(__file__), "..", "..", "..", "res", "field", "scripts")
    texts = {n: open(os.path.join(scripts, n), encoding="utf-8").read() for n in os.listdir(scripts)
             if n.endswith(".s")}
    from . import calc_trainers
    ids = calc_trainers._tables(model.repo_root())["ids"]
    unset = []
    for f in S.honour_caps() if hasattr(S, "honour_caps") else []:
        trainers_ = next(x["trainers"] for x in json.load(open(os.path.join(
            os.path.dirname(__file__), "..", "balance", "fights.json")))["fights"] if x["key"] == f["key"])
        m = f["beaten"]
        want = (rf"SetFlag {m['flag']}\b" if "flag" in m
                else rf"SetVar(?:FromValue)? {m['var']}, {m['at_least']}\b")
        home = [n for n, t in texts.items() if re.search(want, t)]
        battles = [n for n, t in texts.items()
                   if any(re.search(rf"StartTrainerBattle {c}\b", t) for c in trainers_)
                   or any(re.search(rf"StartTrainerBattle {ids.get(c)}, ", t) for c in trainers_)]
        if not home or not set(home) & set(battles):
            unset.append(f"{f['key']}: set in {home}, fought in {battles}")
    results.append(("each honour-capped fight's win marker is set by the script that fights it",
                    hasattr(S, "honour_caps") and not unset, "; ".join(unset)))
    vanilla_sized = S.KNOWN_LAYOUTS.get((0xCF2C, 0x121E4), "")
    results.append(("a save with no valid normal block is refused, not guessed at",
                    _refuses(bytes(0x80000)) and "2026-09-21" in vanilla_sized, ""))
    # A save on the layout before element 7's Bag (Ian: a layout change costs a
    # new game, 2026-09-28): its party still reads, its variables do not.
    older = make_save(party, {}, normal_size=OLD_NORMAL_SIZE, box_size=BOX_SIZE)
    o = S.parse(older, "older")
    try:
        S.flag(older, "FLAG_HAS_POKEDEX")
        flag_refused = False
    except S.SaveError:
        flag_refused = True
    results.append(("a save on the layout before element 7 still gives its party, but not its "
                    "split, and says it needs a new game; its flags are refused",
                    o["party"] and o["party"][0]["species"] == "SPECIES_CHIMCHAR"
                    and o["progress"]["split"] is None and o["progress"]["money"] == 12345
                    and any("older layout" in m and "new game" in m for m in o["era"]["mismatches"])
                    and flag_refused, "; ".join(o["era"]["mismatches"])[:120]))
    # Element 7 (save-layout.md): a Mint's nature at block B 0x19, and block A
    # 0x0D's Ability Capsule bit and Hyper Training bits beside the hidden bit.
    # IVs 1 to 6 by stat, so every stat reads apart; Speed and Sp. Atk trained.
    six = sum((i + 1) << (5 * i) for i in range(6))
    adamant = S.NATURES.index("Adamant")
    changed = make_save([record(0x12345678, chimchar, [move_id("MOVE_SCRATCH")],
                                ability_id("ABILITY_IRON_FIST"), met=3, party_level=6,
                                swapped=True, trained=0b011000, mint=adamant + 1, ivs=six),
                         record(0x0000BEEF, chimchar, [move_id("MOVE_SCRATCH")],
                                ability_id("ABILITY_BLAZE"), party_level=6, mint=26)], {})
    c = S.parse(changed, "element 7")
    m, bad = c["party"][0], c["party"][1]
    results.append(("element 7's changes read apart from what they leave alone: the Mint's "
                    "nature for the stats beside the personality's, the Capsule's swap, and "
                    "the Hyper Trained stats at 31 with the stored IVs kept",
                    m["nature"] == S.NATURES[0x12345678 % 25] and m["mint"] == "Adamant"
                    and m["stat_nature"] == "Adamant" and m["ability_swapped"]
                    and not m["hidden_ability"] and m["hyper_trained"] == ["Spe", "SpA"]
                    and m["ivs"] == [1, 2, 3, 4, 5, 6] and m["stat_ivs"] == [1, 2, 3, 31, 31, 6]
                    and "by a Mint" in S.describe(m) and "Hyper Trained Spe, SpA" in S.describe(m)
                    and any("element 7" in x for x in c["era"]["signs"]), S.describe(m)))
    # The 30 PC boxes (2026-09-29): the box block grows to 0x1E310 and keeps
    # its shape, so the count comes from its size and box 30 is where the
    # records run to; the Sync bridge's header carries the count.
    thirty = make_save(party, {(18, 1): record(0x0000BEEF, chimchar, [move_id("MOVE_SCRATCH")],
                                                 ability_id("ABILITY_BLAZE")),
                               (19, 1): record(0x00C0FFEE, glimmet, [move_id("MOVE_SCRATCH")], 1),
                               (30, 30): record(0x0BADF00D, chimchar, [move_id("MOVE_LEER")],
                                                ability_id("ABILITY_BLAZE"))},
                       box_size=BOX_SIZE_30)
    t30 = S.parse(thirty, "thirty")
    where = sorted((m["box"], m["box_slot"], m["name"]) for m in t30["boxes"])
    head = S.packed(thirty)[:18]
    results.append(("a 30-box save reads all 30 boxes, to box 30 slot 30, on the layout this "
                    "build writes, and the Sync bridge's header says 30 boxes and 900 slots",
                    t30["box_count"] == 30 and where == [(18, 1, "Chimchar"), (19, 1, "Glimmet"),
                                                         (30, 30, "Chimchar")]
                    and t30["era"]["layout"] == S.KNOWN_LAYOUTS[S.CURRENT_LAYOUT]
                    and S.CURRENT_LAYOUT == (NORMAL_SIZE, BOX_SIZE_30)
                    and not t30["era"]["mismatches"]
                    and head[9] == 30 and struct.unpack_from("<H", head, 14)[0] == 900,
                    f"{t30['box_count']} boxes, {where}; {t30['era']['mismatches']}"))
    results.append(("a Mint byte past the 25 natures counts as none, as the engine reads it, "
                    "and is reported",
                    bad["mint"] is None and bad["stat_nature"] == bad["nature"]
                    and any("Mint byte reads 26" in x for x in c["era"]["mismatches"])
                    and p.get("mint") is None and p.get("hyper_trained") == []
                    and p.get("stat_ivs") == p.get("ivs"), "; ".join(c["era"]["mismatches"])))

    # Read-only: reading the file leaves it byte for byte as it was.
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "synthetic.sav")
        with open(path, "wb") as f:
            f.write(data)
        before = (hashlib.sha1(open(path, "rb").read()).hexdigest(), os.stat(path).st_mtime_ns)
        S.read(path)
        rc = subprocess.run([sys.executable, "-m", "tools.oxide.encounters.cli", "save", path],
                            capture_output=True, text=True, env=dict(os.environ, PYTHONPATH="."),
                            cwd=S.model.repo_root())
        after = (hashlib.sha1(open(path, "rb").read()).hexdigest(), os.stat(path).st_mtime_ns)
    results.append(("reading a save never changes it; `cli save` exits 2 on a mismatch",
                    before == after and rc.returncode == 2 and "does not match" in rc.stdout,
                    f"exit {rc.returncode}"))

    # The calculator reads the same saves through its own reader, with
    # Oxide's tables from the blob and two patches (VENDORED.md, 14 and 15).
    from . import calc_export
    inc = calc_export.save_includes()
    t = S._tables()
    results.append(("the calculator's save tables line up with the game's ids: species with "
                    "their growth curves, moves, items, abilities, and the two eggs",
                    len(inc["poks"]) == len(t["species"]) == len(inc["growths"])
                    and len(inc["moves"]) == len(t["moves"]) and len(inc["items"]) == len(t["items"])
                    and len(inc["abilities"]) == len(t["abilities"])
                    and inc["poks"][chimchar] == "Chimchar" and inc["growths"][chimchar] == 3
                    and inc["poks"][species_id("SPECIES_EGG")] == "Egg"
                    and inc["moves"][move_id("MOVE_SCRATCH")] == "Scratch"
                    and inc["abilities"][ability_id("ABILITY_BLAZE")] == "Blaze",
                    {k: len(v) for k, v in inc.items()}))
    calc = os.path.join(S.model.repo_root(), "tools", "oxide", "encounters", "calc", "js")
    reader = open(os.path.join(calc, "savereaders", "savereader.js"), encoding="utf-8").read()
    init = open(os.path.join(calc, "initialize.js"), encoding="utf-8").read()
    oxide_branch = init[init.index('title == "Platinum Oxide"'):init.index('title == "Platinum Kaizo"')]
    # Element 7's part (VENDORED.md patch 20) was checked end to end once in
    # headless Chrome on the save the element 7 check above builds: Adamant,
    # Ability Slot 2 and "IVs: 1 HP / 2 Atk / 3 Def / 31 SpA / 6 SpD / 31 Spe".
    results.append(("the calculator's reader carries Oxide's patches: the layout by footer, the "
                    "u16 ability and hidden bit, element 7's Mint, Capsule and Hyper Training, "
                    "the blob's tables kept from the Gen 6-7 extender",
                    "applyOxideSaveLayout(view)" in reader and "0x20060623" in reader
                    and "decryptedData[move_data_offset + 13]" in reader
                    and "nature = natures[mint - 1]" in reader
                    and "((pv & 0x1) ^ 0x1) + 1" in reader and "(oxideByte >> (2 + i)) & 1" in reader
                    # VENDORED.md patch 21: Read Save reads as many boxes as
                    # the block holds, the last the graveyard (checked once
                    # in headless Chrome on a 30-box save).
                    and "totalBoxSlotCount = oxideBoxCount * DS_SAVE_SLOTS_PER_BOX" in reader
                    and "liveBoxSlotCount = totalBoxSlotCount - DS_SAVE_SLOTS_PER_BOX" in reader
                    and "settings.readIncludes = true" in oxide_branch
                    and 'TITLE != "Platinum Oxide"' in init, ""))
    # Met places by Oxide's ids (VENDORED.md 17): the calculator's own Platinum
    # table ran on into HeartGold's, so Rowan's Briefcase read New Bark Town.
    places = calc_export.met_locations()
    briefcase = next((i for i, p in enumerate(places) if p.replace("’", "'") == "Rowan's Briefcase"), None)
    results.append(("the calculator names met places from Oxide's own table, the save reader's, "
                    "so the starter's Rowan's Briefcase is not New Bark Town",
                    places == t["places"] and briefcase is not None
                    and 'locations["Pt"] = data["met_locations"]' in init,
                    f"Rowan's Briefcase is id {briefcase}"))

    if os.path.exists(IAN_COPY):
        ian = S.read(IAN_COPY)
        first = ian["party"][0] if ian["party"] else {}
        # His saves predate element 7's Bag: the party reads, and the save is
        # reported as made on an older layout.
        results.append(("Ian's save of 2026-09-21 (its working copy): Chimchar at level 6 with "
                        "Blaze, reported as an older layout than this build's",
                        first.get("species") == "SPECIES_CHIMCHAR" and first.get("level") == 6
                        and S._level("SPECIES_CHIMCHAR", first.get("exp", 0)) == 6
                        and first.get("ability") == "Blaze"
                        and any("older layout" in m for m in ian["era"]["mismatches"])
                        and ian["blocks"][1]["copy"] == "backup",
                        S.describe(first) if first else "no party"))
    else:
        print(f"  skip  Ian's save: no working copy at {IAN_COPY}")
    if os.path.exists(IAN_CURRENT) and os.path.exists(IAN_COPY):
        now = S.read(IAN_CURRENT)
        old = open(IAN_COPY, "rb").read()
        try:
            S.flag(old, "FLAG_HAS_POKEDEX")
            refused = False
        except S.SaveError:
            refused = True
        results.append(("Ian's save of 2026-09-27 on a pre-element-7 ROM: the old layout, an "
                        "empty party and 3000 money read; its split and flags are not read, "
                        "and it is reported as needing a new game",
                        now["blocks"][0]["size"] == OLD_NORMAL_SIZE and not now["party"]
                        and now["progress"]["money"] == 3000 and now["progress"]["split"] is None
                        and any("new game" in m for m in now["era"]["mismatches"]) and refused,
                        str(now["progress"])))
    else:
        print(f"  skip  Ian's current save: no working copy at {IAN_CURRENT}")

    width = max(len(l) for l, _, _ in results)
    failed = 0
    for label, ok, note in results:
        failed += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {label:{width}}  {note}")
    print(f"\n{len(results) - failed}/{len(results)} passed")
    return 1 if failed else 0


def _refuses(data):
    try:
        S.parse(data)
    except S.SaveError:
        return True
    return False


if __name__ == "__main__":
    sys.exit(main())
