"""Writes a save this build can load, from a point in the story.

Everything story-shaped comes from story.py, which has run the game's scripts
up to that point; nothing here picks a flag. The player is put down by the
game's own way back from the Wi-Fi club: with FLAG_COMMUNICATION_CLUB_ACCESSIBLE
set, Continue puts the player at the save's "special" location and builds the
map from its flags (FieldTask_LoadSavedGameMap, src/field_map_change.c). So
the save never has to hold the list of people standing on the map.

A field the game fills with zeros on a new game is left at zero; the ones it
fills with anything else are listed in blank().
"""
import functools
import json
import os
import re
import struct

from tools.oxide.encounters import battlelog, savefile
from tools.oxide.savemaker import layout

(SYSTEM, PLAYER, PARTY, BAG, VARS, POKETCH, FIELD, POKEDEX, DAYCARE, PAL_PAD, MISC) = range(11)
MAILBOX, RECORD_MIXED, RECORDS, ENCOUNTERS = 15, 17, 20, 25
TV, RANKINGS, WIFI_HISTORY, MYSTERY_GIFT, LINK_CONTEST, EASY_CHAT, EMAIL, WIFI_PLAZA, BOXES = 27, 28, 30, 31, 33, 34, 35, 36, 37
# The entries that carry a checksum of their own (every SaveData_SetChecksum).
CHECKSUMMED = (TV, RANKINGS, WIFI_HISTORY, MYSTERY_GIFT, LINK_CONTEST, EASY_CHAT, EMAIL)
EMPTY_BOX_MON = bytes(8) + savefile._decode(bytes(savefile.BOX_RECORD - 8), 0)
EMPTY_MON = EMPTY_BOX_MON + savefile._decode(bytes(savefile.PARTY_RECORD - savefile.BOX_RECORD), 0)
FALLEN_BIT = 28         # MON_DATA_FALLEN among the first Sinnoh ribbons (docs/oxide/nuzlocke-rules.md)
BALL_POKE, ENGLISH, PLATINUM = 4, 2, 12
FIELD_POCKETS = {"POCKET_ITEMS": "items", "POCKET_KEY_ITEMS": "keyItems", "POCKET_TMHMS": "tmHms",
                 "POCKET_MAIL": "mail", "POCKET_MEDICINE": "medicine", "POCKET_BERRIES": "berries",
                 "POCKET_BALLS": "pokeballs", "POCKET_BATTLE_ITEMS": "battleItems"}


@functools.lru_cache(maxsize=1)
def charmap():
    out = {}
    with open("tools/msgenc/charmap.txt", encoding="utf-8") as f:
        for line in f:
            m = re.match(r"^([0-9A-F]{4})=(.)$", line.rstrip("\n"))
            if m:
                out.setdefault(m.group(2), int(m.group(1), 16))
    return out


def text(string, length):
    """A fixed-size string, ended and filled as the game does."""
    codes = [charmap()[c] for c in string[:length - 1]]
    return struct.pack(f"<{length}H", *(codes + [0xFFFF] * (length - len(codes))))


@functools.lru_cache(maxsize=None)
def species_data(species):
    with open(f"res/pokemon/{species[8:].lower()}/data.json", encoding="utf-8") as f:
        return json.load(f)


@functools.lru_cache(maxsize=None)
def move_pp(move):
    with open(f"res/moves/{move[5:].lower()}/data.json", encoding="utf-8") as f:
        return json.load(f)["pp"]


@functools.lru_cache(maxsize=1)
def places():
    """{place name: its number in the nuzlocke rules}, as a catch there would be marked."""
    with open("include/constants/nuzlocke_places.h", encoding="utf-8") as f:
        return {name.replace("_", " ").title(): int(n) for name, n in re.findall(r"PLACE_(\w+) = (\d+)", f.read())}


def pokemon(species, level, trainer, slot=0, moves=None, item=None, ability=None, pp=None, hp=None, status=0, met=None,
            nickname=None, fallen=False, pv=None, egg=False, ivs=(20,) * 6):
    """One party Pokemon, healthy unless given `hp` and `status`: 20 in every
    IV unless given `ivs` (HP, Attack, Defense, Speed, then the specials), a neutral nature, the last four moves its species learns by its level.
    `met` is a location's number, and counts as that place's catch. `fallen`
    gives it the nuzlocke mark; the first BOX_RECORD bytes are the same Pokemon
    in a box. `pv` is its personality; an `egg` hatches after 256 steps or so."""
    t, data = savefile._tables(), species_data(species)
    if pv is None:
        pv = 0x01020300 + slot * 0x101      # an odd and even mix, so not shiny
        pv -= pv % 25                       # Hardy
    if moves is None:
        learnt = [m for at, m in data["learnset"]["by_level"] if at <= level]
        moves = list(dict.fromkeys(reversed(learnt)))[:4]
    ids = [t["moves"].index(m) for m in moves] + [0] * (4 - len(moves))
    pp = [pp or move_pp(m) for m in moves] + [0] * (4 - len(moves))
    abilities = [a for a in data["abilities"][:2] if a != "ABILITY_NONE"]
    ability = t["abilities"].index(ability or (abilities[pv & 1] if len(abilities) > 1 else abilities[0]))
    hidden = data["abilities"][2:3] == [t["abilities"][ability]]
    ratio = data["gender_ratio"]
    female = {"GENDER_RATIO_FEMALE_ONLY": 254, "GENDER_RATIO_FEMALE_50": 127, "GENDER_RATIO_FEMALE_25": 63,
              "GENDER_RATIO_FEMALE_75": 191, "GENDER_RATIO_FEMALE_12_5": 31}.get(ratio, 0)
    gender = 2 if ratio == "GENDER_RATIO_NO_GENDER" else int((pv & 0xFF) < female)
    exp = t["exp"][data["exp_rate"].replace("EXP_RATE_", "").lower()][level]
    iv_bits = sum(iv << (5 * i) for i, iv in enumerate(ivs)) | (nickname is not None) << 31 | egg << 30
    held = t["items"].index(item) if item else 0
    a = struct.pack("<HHII", t["species"].index(species), held, trainer["id"], exp) + bytes([0 if egg else 120, hidden, 0, ENGLISH]) + bytes(12)
    a += struct.pack("<I", fallen << FALLEN_BIT)
    b = (struct.pack("<4H4B4BI", *ids, *pp, 0, 0, 0, 0, iv_bits) + bytes(4) + bytes([gender << 1, 0])
         + struct.pack("<HHH", ability, 0, met or trainer["met"]))
    place = places().get(t["places"][met], 0) if met else 0
    met = met or trainer["met"]
    c = text(nickname or data["pokedex_data"]["en"]["name"], 11) + bytes([place, PLATINUM]) + bytes(8)
    d = (text(trainer["name"], 8) + bytes([0, 0, 0, 26, 1, 1]) + struct.pack("<HH", 0, met)
         + bytes([0, BALL_POKE, 5 | trainer["gender"] << 7, 0, 0, 0]))
    order, blocks = savefile.BLOCK_POSITIONS[((pv & 0x3E000) >> 13) % 24], [None] * 4
    for block, p in zip((a, b, c, d), order):
        assert len(block) == 32, len(block)
        blocks[p] = block
    plain = b"".join(blocks)
    checksum = sum(struct.unpack("<64H", plain)) & 0xFFFF
    base = data["base_stats"]
    iv = dict(zip(("hp", "attack", "defense", "speed", "special_attack", "special_defense"), ivs))
    stat = lambda k: (2 * base[k] + iv[k]) * level // 100 + 5
    most = 1 if species == "SPECIES_SHEDINJA" else (2 * base["hp"] + iv["hp"]) * level // 100 + level + 10
    party = struct.pack("<IBBHHHHHHH", status, level, 0, most if hp is None else hp, most, stat("attack"), stat("defense"), stat("speed"),
                        stat("special_attack"), stat("special_defense"))
    party += bytes(savefile.PARTY_RECORD - savefile.BOX_RECORD - len(party))
    return struct.pack("<IHH", pv, 0, checksum) + savefile._decode(plain, checksum) + savefile._decode(party, pv)


OPTIONS = 2 | 0 << 4 | 1 << 6         # fast text, stereo, Set
if os.environ.get("OXIDE_SMOOTH"):
    OPTIONS |= 2 << 8                 # UNLOCK FPS on SMOOTH, to play any check with it


class Save:
    def __init__(self):
        self.where, self.sizes = layout.entries()
        self.at = layout.offsets()
        self.blocks = {b: bytearray(size) for b, size in self.sizes.items()}
        self.battles = []       # the battle log's records, oldest first, as battlelog.pack_copy takes them

    def put(self, entry, offset, raw):
        if isinstance(offset, str):
            offset = self.at[offset]
        block, start, size = self.where[entry]
        assert offset + len(raw) <= size, (entry, offset)
        self.blocks[block][start + offset:start + offset + len(raw)] = raw

    def word(self, entry, offset, value, form="<I"):
        self.put(entry, offset, struct.pack(form, value))

    def blank(self):
        """What a new game holds that is not zero (each entry's init function)."""
        self.word(SYSTEM, "SystemData.gameTime.canary", 1)
        for part, value in (("year", 26), ("month", 1), ("day", 1)):
            self.word(SYSTEM, "SystemData.gameTime.date." + part, value)
        self.word(PLAYER, "PlayerSave.options", OPTIONS, "<H")
        self.put(PLAYER, "PlayerSave.info.language", bytes([ENGLISH]))
        self.word(PARTY, 0, 6)
        for i in range(6):
            self.put(PARTY, 8 + i * len(EMPTY_MON), EMPTY_MON)
        self.put(POKETCH, "Poketch.appCount", bytes([1, 0, 1]))
        self.put(POKETCH, "Poketch.calendarMonth", bytes([1]))
        self.word(FIELD, "FieldOverworldState.blackOutWarpId", 1, "<H")
        self.word(POKEDEX, "Pokedex.magic", 0xBEEFCAFE)
        for form in ("shellos", "gastrodon", "burmy", "wormadam", "shaymin", "giratina"):
            self.put(POKEDEX, f"Pokedex.{form}FormsSeen", b"\xff")
        self.put(POKEDEX, "Pokedex.unownFormsSeen", b"\xff" * 28)
        self.put(POKEDEX, "Pokedex.rotomFormsSeen", b"\xff" * 4)
        for i in range(2):
            self.put(DAYCARE, f"Daycare.mons[{i}]", EMPTY_BOX_MON)
        self.put(MISC, "MiscSaveBlock.rivalName", text("Barry", 8))
        self.put(MISC, "MiscSaveBlock.tabletName", b"\xff" * 16)
        self.put(MISC, "MiscSaveBlock.introMsg", struct.pack("<HHHH", 4, 0, 0xFFFF, 0xFFFF))
        for keys in ("keys", "oldKeys"):
            self.put(MISC, "MiscSaveBlock.extraKey." + keys, b"\xff" * 20)
        for i in range(20):
            at = i * self.at["Mailbox.mail[1]"]
            self.put(MAILBOX, at + self.at["Mailbox.mail[0].mailType"], b"\xff" + b"\xff" * 16 + b"\xff" * 6)
        self.put(ENCOUNTERS, "SpecialEncounter.trophyGarden.slot1", b"\xff" * 4)
        self.put(ENCOUNTERS, "SpecialEncounter.treeStates.lastSlatheredTree", bytes([21]))
        self._records()
        self.word(WIFI_PLAZA, 0, 0xFFFFFFFF)
        for i in range(30 * 30):
            self.put(BOXES, 4 + i * len(EMPTY_BOX_MON), EMPTY_BOX_MON)
        for i in range(30):
            self.put(BOXES, self.at["PCBoxes.names"] + i * 40, text(f"BOX{i + 1}", 20))
            self.put(BOXES, self.at["PCBoxes.wallpapers"] + i, bytes([i % 16]))

    def _records(self):
        """The game records are kept encrypted, from their second word on."""
        seed = self.at["GameRecords.seed"]
        self.put(RECORDS, 4, savefile._decode(bytes(seed - 4), 0))

    def bag(self, items):
        """{item id: how many}, each in its own pocket and in id order."""
        names, at = savefile._tables()["items"], {}
        for item in sorted(i for i, n in items.items() if i and n > 0):
            name = names[item]
            path = f"res/items/data/{name[5:].lower()}.json"
            with open(path, encoding="utf-8") as f:
                pocket = "Bag." + FIELD_POCKETS[json.load(f)["fieldPocket"]]
            slot = at.get(pocket, 0)
            self.put(BAG, self.at[pocket] + 4 * slot, struct.pack("<HH", item, min(items[item], 999)))
            at[pocket] = slot + 1
            if name == "ITEM_BICYCLE":
                self.word(BAG, "Bag.registeredItem", item)

    def story(self, world, name, gender, trainer_id, money):
        """What the replay of the story left behind."""
        values = world.values
        start, count = values["VARS_START"], savefile._vars_layout()["num_vars"]
        for var, value in world.vars.items():
            if start <= var < start + count:
                self.word(VARS, 2 * (var - start), value & 0xFFFF, "<H")
        flags = bytearray(savefile._vars_layout()["num_flags"] // 8)
        for flag in world.flags | {values["FLAG_COMMUNICATION_CLUB_ACCESSIBLE"]}:
            if 0 < flag < 8 * len(flags):
                flags[flag // 8] |= 1 << flag % 8
        self.put(VARS, 2 * count, bytes(flags))
        self.put(PLAYER, "PlayerSave.info.name", text(name, 8))
        self.word(PLAYER, "PlayerSave.info.id", trainer_id)
        self.word(PLAYER, "PlayerSave.info.money", money)
        self.put(PLAYER, "PlayerSave.info.gender", bytes([gender]))
        self.put(PLAYER, "PlayerSave.info.badgeMask", bytes([sum(1 << b for b in world.badges)]))
        self.word(FIELD, "FieldOverworldState.playerData.runningShoes", int(world.engine["GiveRunningShoes"] > 0), "<H")
        self.put(POKEDEX, "Pokedex.pokedexObtained", bytes([int(world.engine["GivePokedex"] > 0)]))
        self.put(POKEDEX, "Pokedex.nationalDexObtained", bytes([int(world.national_dex)]))
        apps = sorted({0} | world.apps)
        self.put(POKETCH, 0, bytes([int(world.engine["EnablePoketch"] > 0) | (2 if 3 in apps else 0), len(apps)]))
        for app in apps:
            self.put(POKETCH, self.at["Poketch.appRegistry"] + app, b"\x01")
        self.bag(world.items)

    def place(self, header, x, z, facing):
        """Every location the game keeps, all naming the same tile."""
        spot = struct.pack("<iiiii", header, -1, x, z, facing)
        for which in ("player", "entrance", "previous", "special", "exit"):
            self.put(FIELD, "FieldOverworldState." + which, spot)

    def party(self, mons):
        self.word(PARTY, 4, len(mons))
        for i, raw in enumerate(mons):
            self.put(PARTY, 8 + i * len(raw), raw)
        species = [savefile.read_mon(raw, "")["species_id"] for raw in mons]
        for field in ("caughtPokemon", "seenPokemon"):
            block, start, _ = self.where[POKEDEX]
            for s in species:
                self.blocks[block][start + self.at["Pokedex." + field] + (s - 1) // 8] |= 1 << (s - 1) % 8

    def box(self, mons):
        """Pokemon put away from the first box on, each as pokemon() made it."""
        for i, raw in enumerate(mons):
            self.put(BOXES, 4 + i * len(EMPTY_BOX_MON), raw[:len(EMPTY_BOX_MON)])

    def write(self):
        for entry in CHECKSUMMED:
            block, start, size = self.where[entry]
            body = self.blocks[block][start:start + size - 4]
            self.word(entry, size - 4, savefile.crc16(bytes(body)), "<H")
        out, at = bytearray(b"\xff" * 0x80000), 0
        for block in sorted(self.blocks):
            body = bytes(self.blocks[block][:-savefile.FOOTER_SIZE])
            foot = struct.pack("<IIIIBBH", 1, 1, len(body) + savefile.FOOTER_SIZE, savefile.SIGNATURE, block, 0,
                               savefile.crc16(body))
            out[at:at + len(body) + len(foot)] = body + foot
            at += len(body) + len(foot)
        if self.battles:
            log = battlelog.pack_copy(self.battles, counter=1)
            out[battlelog.SECTORS[0]:battlelog.SECTORS[0] + len(log)] = log
        return bytes(out)
