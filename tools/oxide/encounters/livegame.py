"""Reads the running game: Ian's melonDS build answers /ram on 127.0.0.1:31124
with a copy of the DS's main memory, and this turns it into what the OxiDex
already knows how to read.

    PYTHONPATH=. python3 -m tools.oxide.encounters.livegame [--ram FILE] [--screen OUT.png]

Read-only: it asks the emulator for a copy and never writes to the game.

The game keeps its save data in memory exactly as it writes it to the card,
the blocks end to end, with only the footers and the battle log's sector out
of date between saves. So `save_image` copies that data into a .sav-shaped
image and works the footers out again, and every reader of a save (savefile,
battlelog, areaitems, alpha) then reads the game as it stands now, with no
in-game save. The beacon (docs/oxide/battle-log.md) says where the data is.

Three things are not in the save data:

- Where the player stands. The FieldSystem holds it, found as the one struct
  that points at the save data and, 16 bytes on, into it.
- The battle. /battle_state gives the Pokemon on the field. The party's HP is
  in the BattleSystem's own copy, since the save's is written back only when
  the battle ends.
- The picture, from /screen.

The struct offsets below are vanilla Platinum's, which no Oxide change has
moved. Each is checked by what it leads to, so a build that moves one reads
as None here and never as a wrong answer.
"""
import argparse
import binascii
import datetime
import json
import os
import struct
import sys
import urllib.error
import urllib.request
import zlib

from . import model
from . import savefile

BRIDGE = os.environ.get("OXIDE_BRIDGE", "http://127.0.0.1:31124")
RAM_BASE = 0x02000000
BEACON = struct.pack("<II", 0x4E42584F, 0x4E42584F ^ 0xFFFFFFFF)
NORMAL_PARTY_AT = savefile.PARTY_AT
LOG_SECTOR = 0x2C000
LOG_ID = 0x4C42
SAVE_SIZE = 0x80000
FACING = ("north", "south", "west", "east")

# FieldSystem, PlayerAvatar, MapObject and MapObjectManager.
FS_SAVE, FS_TASK, FS_LOCATION, FS_RUNNING, FS_AVATAR = 0x0C, 0x10, 0x1C, 0x68, 0x3C
AVATAR_OBJECT = 0x30
OBJECT_FACING, OBJECT_X, OBJECT_Z, OBJECT_MANAGER = 0x28, 0x64, 0x6C, 0xB4
MANAGER_FIELD = 0x128
# BattleSystem.
BS_CONTEXT, BS_MAX_BATTLERS, BS_PARTIES, BS_TRAINERS = 0x30, 0x44, 0x68, 0xA0


class Ram:
    """The DS's main memory by address. A read outside it raises ValueError."""

    def __init__(self, data):
        self.data = data

    def bytes(self, addr, size):
        at = addr - RAM_BASE
        if at < 0 or size < 0 or at + size > len(self.data):
            raise ValueError(f"{addr:#x} is outside main memory")
        return self.data[at:at + size]

    def get(self, addr, fmt):
        got = struct.unpack("<" + fmt, self.bytes(addr, struct.calcsize("<" + fmt)))
        return got[0] if len(got) == 1 else got

    def words(self, value):
        """Every aligned address holding a u32."""
        want, at = struct.pack("<I", value), -1
        while (at := self.data.find(want, at + 1)) >= 0:
            if at % 4 == 0:
                yield RAM_BASE + at


def beacon(ram):
    """The game's pointers, or None before the game has set them."""
    at = ram.data.find(BEACON)
    while at >= 0:
        try:
            version, size, save, party, boxes, log, context = ram.get(RAM_BASE + at + 8, "HH5I")
            if version >= 2 and size >= 0x2C and ram.get(party, "i") == 6:
                return {"save": save, "party": party, "boxes": boxes, "log": log,
                        "context": context, "box_count": ram.get(RAM_BASE + at + 0x24, "H")}
        except ValueError:
            pass
        at = ram.data.find(BEACON, at + 4)
    return None


def _footed(block, kind):
    """A block with its footer as a save would write it now."""
    body = block[:-savefile.FOOTER_SIZE]
    return body + struct.pack("<IIIIBxH", 1, 1, len(block), savefile.SIGNATURE, kind,
                              binascii.crc_hqx(body, 0xFFFF))


def save_image(ram, b):
    """The running game's save data as the bytes of a .sav."""
    start = b["party"] - NORMAL_PARTY_AT
    normal = ram.bytes(start, b["boxes"] - start)
    # The boxes block is the PCBoxes struct, rounded as the save table rounds
    # an entry, then its footer.
    struct_size = 4 + b["box_count"] * savefile.BOX_STRIDE + 1
    struct_size += -struct_size % 4
    boxes = ram.bytes(b["boxes"], savefile._entry_body(struct_size) + savefile.FOOTER_SIZE)
    image = bytearray(b"\xff" * SAVE_SIZE)
    image[:len(normal)] = _footed(normal, savefile.BLOCK_NORMAL)
    image[len(normal):len(normal) + len(boxes)] = _footed(boxes, savefile.BLOCK_BOXES)
    if ram.bytes(b["log"], 4) == b"OBL1":
        size, capacity = ram.get(b["log"] + 6, "HH")
        body = ram.bytes(b["log"], 16 + size * capacity)
        image[LOG_SECTOR:LOG_SECTOR + len(body) + 16] = body + struct.pack(
            "<IIIHH", savefile.SIGNATURE, 1, len(body), LOG_ID, binascii.crc_hqx(body, 0xFFFF))
    return bytes(image)


def _whole(record):
    """Whether a stored Pokemon was caught whole. The game decrypts a record in
    place while it reads one, so a copy can land in the middle of that."""
    flags, checksum = struct.unpack_from("<HH", record, 4)
    if flags & 3:
        return False
    plain = savefile._decode(record[8:savefile.BOX_RECORD], checksum)
    return record[:4] == b"\0" * 4 and checksum == 0 or \
        sum(struct.unpack("<64H", plain)) & 0xFFFF == checksum


def _party(ram, addr):
    """A Party struct's records, raw. ValueError when it is not one."""
    capacity, count = ram.get(addr, "ii")
    if capacity != 6 or not 0 <= count <= 6:
        raise ValueError("not a party")
    size = savefile.PARTY_RECORD
    return [ram.bytes(addr + 8 + i * size, size) for i in range(count)]


def _map_headers():
    with open(os.path.join(model.repo_root(), "generated", "map_headers.txt"), encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]


def field(ram, b):
    """Where the player is, or None outside a loaded game. x and z are tiles.
    During a battle or a full-screen menu the map is put away, and the tile is
    the one the map was left on ("on_field" False)."""
    for at in ram.words(b["save"]):
        fs = at - FS_SAVE
        try:
            loc = ram.get(fs + FS_LOCATION, "I")
            if not b["save"] < loc < b["boxes"]:
                continue
            map_id, _warp, x, z, facing = ram.get(loc, "5i")
            headers = _map_headers()
            if not 0 <= map_id < len(headers):
                continue
            out = {"id": map_id, "header": headers[map_id], "x": x, "z": z,
                   "facing": FACING[facing] if 0 <= facing < 4 else None, "on_field": False,
                   "event_running": ram.get(fs + FS_TASK, "I") != 0}
        except ValueError:
            continue
        try:
            obj = ram.get(ram.get(fs + FS_AVATAR, "I") + AVATAR_OBJECT, "I")
            manager = ram.get(obj + OBJECT_MANAGER, "I")
            facing = ram.get(obj + OBJECT_FACING, "i")
            if ram.get(fs + FS_RUNNING, "I") and ram.get(manager + MANAGER_FIELD, "I") == fs \
                    and 0 <= facing < 4:
                out.update(x=ram.get(obj + OBJECT_X, "i"), z=ram.get(obj + OBJECT_Z, "i"),
                           facing=FACING[facing], on_field=True)
        except ValueError:
            pass
        return out
    return None


def battle_parties(ram, b):
    """{"trainer_ids", "player_party"} of the battle being fought, or None."""
    if not b["context"]:
        return None
    for at in ram.words(b["context"]):
        bs = at - BS_CONTEXT
        try:
            if ram.get(bs + BS_MAX_BATTLERS, "i") not in (2, 4):
                continue
            parties = [_party(ram, p) for p in ram.get(bs + BS_PARTIES, "4I")[:2]]
            if not all(parties):
                continue
            ids = ram.get(bs + BS_TRAINERS, "4H")
        except ValueError:
            continue
        mons = [savefile.read_mon(r, f"party {i + 1}") if _whole(r) else None
                for i, r in enumerate(parties[0])]
        # Battler 0 is the player; 1 and 3 are the opponents, 2 a partner.
        # A true double against one trainer has it in both seats, as Volkner's
        # does. It is one trainer, as in the battle log.
        foes = [ids[1]] if ids[1] == ids[3] else [ids[1], ids[3]]
        return {"trainer_ids": [i for i in foes if i], "player_party": mons}
    return None


def _get(path, timeout):
    with urllib.request.urlopen(BRIDGE + path, timeout=timeout) as r:
        return r.read()


def read(source=None, timeout=3, attempts=4):
    """The running game as it stands, or None when none answers. `source` is a
    file holding a copy of main memory, to read in place of the emulator.

    {"at", "save_bytes", "map", "battle", "torn"}: save_bytes is `save_image`,
    map is `field`, battle is /battle_state with `battle_parties` added, or
    None outside one. torn says a party Pokemon was still mid-update after
    `attempts` copies, so a caller keeps the last good party."""
    for attempt in range(attempts):
        try:
            if source:
                with open(source, "rb") as f:
                    data = f.read()
            else:
                data = _get("/ram", timeout)
        except (OSError, urllib.error.URLError):
            return None
        ram = Ram(data)
        b = beacon(ram)
        if not b:
            return None
        try:
            torn = not all(_whole(r) for r in _party(ram, b["party"]))
            image = save_image(ram, b)
        except ValueError:
            return None
        if not torn or source:
            break
    battle = None
    if b["context"]:
        battle = {"inBattle": True}
        if not source:
            try:
                battle = json.loads(_get("/battle_state", timeout))
            except (OSError, ValueError):
                pass
        battle.update(battle_parties(ram, b) or {"trainer_ids": None, "player_party": None})
        if not battle.get("inBattle"):
            battle = None
    return {"at": datetime.datetime.now().isoformat(timespec="seconds"), "save_bytes": image,
            "map": field(ram, b), "battle": battle, "torn": torn}


def screen_png(timeout=3):
    """Both screens as PNG bytes, or None when no game answers."""
    try:
        bmp = _get("/screen", timeout)
    except (OSError, urllib.error.URLError):
        return None
    start, = struct.unpack_from("<I", bmp, 10)
    width, height = struct.unpack_from("<ii", bmp, 18)
    rows = bytearray()
    for y in range(-height):
        line = bmp[start + y * width * 4:start + (y + 1) * width * 4]
        rgb = bytearray(width * 3)
        rgb[0::3], rgb[1::3], rgb[2::3] = line[2::4], line[1::4], line[0::4]
        rows += b"\0" + rgb
    chunk = lambda kind, body: struct.pack(">I", len(body)) + kind + body + \
        struct.pack(">I", zlib.crc32(kind + body))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, -height, 8, 2, 0, 0, 0)) \
        + chunk(b"IDAT", zlib.compress(bytes(rows), 6)) + chunk(b"IEND", b"")


def main(argv=None):
    p = argparse.ArgumentParser(description="Say what the running game shows right now.")
    p.add_argument("--ram", help="read this copy of main memory in place of the emulator")
    p.add_argument("--screen", help="also write both screens to this PNG")
    args = p.parse_args(argv)
    live = read(args.ram)
    if live is None:
        print("no game answers: melonDS is closed, has no Oxide ROM running, or is a build without /ram")
        return 1
    save = savefile.parse(live["save_bytes"], "the running game")
    s = savefile.summary(save)
    print(json.dumps({"at": live["at"], "torn": live["torn"], "map": live["map"], "party": s["party"],
                      "boxed": s["boxed"], "progress": s["progress"], "over_cap": s["over_cap"],
                      "mismatches": s["era"]["mismatches"], "battle": live["battle"]}, indent=2))
    if args.screen:
        png = screen_png()
        if png is None:
            print("no picture")
            return 1
        with open(args.screen, "wb") as f:
            f.write(png)
    return 0


if __name__ == "__main__":
    sys.exit(main())
