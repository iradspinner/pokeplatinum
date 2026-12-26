"""Where each saved field sits, asked of the game's own compiler.

The field names below are compiled against this build's headers, so a change
to a struct moves the made save with it and nothing here is counted by hand.
Needs a tree that `make rom` has built.
"""
import functools
import json
import os
import shlex
import struct
import subprocess
import tempfile

from tools.oxide import save_budget

FIELDS = {
    "SystemData": ["gameTime.canary", "gameTime.date.year", "gameTime.date.month", "gameTime.date.day"],
    "PlayerSave": ["options", "info.name", "info.id", "info.money", "info.gender", "info.language",
                   "info.badgeMask", "info.appearance", "coins", "playTime"],
    "Bag": ["items", "keyItems", "tmHms", "mail", "medicine", "berries", "pokeballs", "battleItems", "registeredItem"],
    "Poketch": ["appCount", "appIndex", "appRegistry", "calendarMonth"],
    "FieldOverworldState": ["player", "entrance", "previous", "special", "exit", "blackOutWarpId",
                            "playerData.runningShoes", "playerData.playerState", "playerData.cyclingGear"],
    "Pokedex": ["magic", "caughtPokemon", "seenPokemon", "shellosFormsSeen", "gastrodonFormsSeen",
                "burmyFormsSeen", "wormadamFormsSeen", "unownFormsSeen", "pokedexObtained",
                "nationalDexObtained", "rotomFormsSeen", "shayminFormsSeen", "giratinaFormsSeen"],
    "MiscSaveBlock": ["rivalName", "tabletName", "introMsg", "extraKey.keys", "extraKey.oldKeys"],
    "GameRecords": ["seed"],
    "Daycare": ["mons[0]", "mons[1]"],
    "Mailbox": ["mail[1]", "mail[0].mailType", "mail[0].trainerName", "mail[0].iconData"],
    "SpecialEncounter": ["trophyGarden.slot1", "treeStates.lastSlatheredTree", "repelSteps"],
    "RecordMixedRNG": ["playerName"],
    "BattleContext": ["battleMons[0].curHP", "battleMons[1].curHP", "battleMons[0].maxHP", "battleMons[0].ppCur", "battleMons[1].species",
                      "battleMons[1].personality", "battleMons[1].type2"],
    "FieldSystem": ["menuCursorPos"],
    "PCBoxes": ["currentBoxID", "boxMons", "names", "wallpapers"],
}
HEADERS = ["system_data.h", "save_player.h", "bag.h", "poketch.h", "field_overworld_state.h", "pokedex.h",
           "savedata_misc.h", "game_records.h", "pc_boxes.h", "struct_defs/player_data.h", "struct_defs/daycare.h", "mail.h",
           "struct_defs/special_encounter.h", "record_mixed_rng.h",
           "battle/battle_context.h", "field/field_system.h"]


@functools.lru_cache(maxsize=1)
def offsets():
    """{"Struct.field": byte offset}."""
    build = save_budget.BUILD
    with open(os.path.join(build, "compile_commands.json")) as f:
        entry = next(e for e in json.load(f) if e["file"].endswith("field_overworld_state.c"))
    names = [(s, m) for s, fields in FIELDS.items() for m in fields]
    with tempfile.TemporaryDirectory() as tmp:
        source, made = os.path.join(tmp, "probe.c"), os.path.join(tmp, "probe.o")
        with open(source, "w") as f:
            f.write("#include <nitro.h>\n" + "".join(f'#include "{h}"\n' for h in HEADERS))
            f.write("const u32 probe[] = {\n" + "".join(f"    (u32)&((({s} *)0)->{m}),\n" for s, m in names) + "};\n")
        command = shlex.split(entry["command"])
        command = command[:command.index("-gccdep")] + ["-o", made, "-c", source]
        subprocess.run(command, cwd=entry["directory"], check=True)
        raw = os.path.join(tmp, "probe.bin")
        subprocess.run(["arm-none-eabi-objcopy", "-O", "binary", "-j", ".rodata", made, raw], check=True)
        with open(raw, "rb") as f:
            values = struct.unpack(f"<{len(names)}I", f.read()[:4 * len(names)])
    return {f"{s}.{m}": v for (s, m), v in zip(names, values)}


@functools.lru_cache(maxsize=1)
def entries():
    """{save table entry id: (block, offset inside the block, padded size)} and {block: size}."""
    measured = save_budget.measure(save_budget.BUILD)
    where, at = {}, {}
    for e in measured["entries"]:
        size = save_budget.body_size(e["size"])
        where[e["id"]] = (e["block"], at.get(e["block"], 0), size)
        at[e["block"]] = at.get(e["block"], 0) + size
    return where, {b["block"]: b["size"] for b in measured["blocks"]}
