"""Runs battles in the self-playing test ROM (make selftest) and reads back what happened.

The ROM boots into an app that waits for a battle in the gSelfTest struct
(include/self_test.h). `Runner.play` writes one there, lets the emulator run
until the script is used up or the battle ends, and decodes the ROM's log.
Every battle starts from the same savestate, so none can affect the next.
"""
import os
import re
import signal
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BUILD = ROOT / "build-selftest"

CURSOR_AT, MONS_AT, INPUTS_AT, LOG_AT, LOG_SIZE = 48, 60, 732, 924, 0x5000
MON = struct.Struct("<HBBHH4HBBBBHHI")
IDLE, GO, RUNNING, SCRIPT_DONE, BATTLE_OVER = range(5)

TRAINER, DOUBLES = 1, 2


def _names(name):
    out = {}
    value = 0
    for line in (ROOT / "generated" / f"{name}.txt").read_text().split("\n"):
        line = line.split("//")[0].strip()
        if not line:
            continue
        if "=" in line:
            line, given = (part.strip() for part in line.split("=", 1))
            value = out[given] if given in out else eval(given, {}, out)
        out[line] = value
        value += 1
    return out


SPECIES, MOVES, ITEMS, ABILITIES, TYPES, TRAINERS, AI_FLAGS = map(
    _names, "species moves items abilities pokemon_types trainers ai_flags".split())
NATURES = ("HARDY LONELY BRAVE ADAMANT NAUGHTY BOLD DOCILE RELAXED IMPISH LAX TIMID HASTY SERIOUS "
           "JOLLY NAIVE MODEST MILD QUIET BASHFUL RASH CALM GENTLE SASSY CAREFUL QUIRKY").split()


def _find(table, prefix, name):
    if isinstance(name, int):
        return name
    key = prefix + re.sub(r"[^A-Z0-9]+", "_", name.upper().replace("'", "").replace(".", "")).strip("_")
    if key not in table:  # a few names are run together, as ABILITY_WATERCOMPACTION is
        key = next((k for k in table if k.replace("_", "") == key.replace("_", "")), key)
    if key not in table:
        raise KeyError(f"{key} is not a name the game has")
    return table[key]


def move_id(name):
    return _find(MOVES, "MOVE_", name)


def mon(species, moves=(), level=50, ability=0, item=0, nature="HARDY", ivs=31, gender=0xFF, form=0, hp=0, status=0, shiny=0):
    ids = [move_id(m) for m in moves] + [0] * (4 - len(moves))
    return dict(species=_find(SPECIES, "SPECIES_", species), level=level, form=form,
                ability=_find(ABILITIES, "ABILITY_", ability), item=_find(ITEMS, "ITEM_", item), moves=ids,
                ivs=ivs, nature=NATURES.index(nature.upper()), gender=gender, hp=hp, status=status, shiny=shiny)


def _charmap():
    table = {}
    for line in (ROOT / "tools/msgenc/charmap.txt").read_text(encoding="utf-8").split("\n"):
        m = re.match(r"\s*([0-9A-Fa-f]{4})=(.+)", line)
        if m:
            table[int(m[1], 16)] = m[2]
    return table


CHARS = _charmap()


def _text(codes):
    out, i = "", 0
    while i < len(codes):
        c = codes[i]
        if c == 0xFFFE:  # a formatting command: its id, a count and that many values
            i += 3 + (codes[i + 2] if i + 2 < len(codes) else 0)
            continue
        ch = CHARS.get(c, f"<{c:04X}>")
        out += " " if ch in (r"\n", r"\r", r"\f") else ch
        i += 1
    return re.sub(r" +", " ", out).replace("\u2019", "'").strip()


def _plain(text):
    """A line without case or spaces: the longest move names are shown run together."""
    return text.lower().replace(" ", "").replace("-", "")


class Turn:
    """The field as a turn ended: `mons[battler]` has each battler's state."""

    def __init__(self, number, field, sides, mons):
        self.number, self.field, self.sides, self.mons = number, field, sides, mons


class Result:
    """What the ROM logged, in order. `events` holds (kind, data) pairs."""

    def __init__(self, raw, state, timed_out):
        self.state, self.timed_out = state, timed_out
        self.events, self.final_party = [], []
        try:
            self._decode(raw)
        except struct.error:
            pass    # the log was taken while the game was still writing its last event, so that one is left out

    def _decode(self, raw):
        at = 0

        def take(fmt):
            nonlocal at
            s = struct.Struct("<" + fmt)
            values = s.unpack_from(raw, at)
            at += s.size
            return values

        while at < len(raw):
            kind = take("B")[0]
            if kind == 1:
                hp = take("4H")
                codes = []
                while (c := take("H")[0]) != 0xFFFF:
                    codes.append(c)
                self.events.append(("msg", (_text(codes), hp)))
            elif kind == 2:
                self.events.append(("hp", take("BHh")))
            elif kind == 3:
                number, count, field, side0, side1 = take("BBIII")
                mons = []
                for _ in range(count):
                    v = take("BB10HIII3B8b" + "HB" * 4)
                    keys = ("slot level species ability item hp max_hp attack defense speed sp_attack sp_defense "
                            "status volatile effects type1 type2 form").split()
                    m = dict(zip(keys, v))
                    m["stages"] = dict(zip("hp atk def spe spa spd acc eva".split(), (s - 6 for s in v[18:26])))
                    m["moves"], m["pp"] = v[26::2], v[27::2]
                    mons.append(m)
                self.events.append(("turn", Turn(number, field, (side0, side1), mons)))
            elif kind == 4:
                who, *scores = take("B4b")
                if who >> 4:        # in a double battle, its scores against one battler
                    self.events.append(("aimed", (who & 15, (who >> 4) - 1, *scores)))
                else:
                    self.events.append(("ai", (who, *scores)))
            elif kind == 5:
                v = take("BBBBHHHH4H")
                self.final_party.append(dict(zip("battler slot level form species ability item hp".split(), v), moves=v[8:]))
            elif kind == 6:
                self.events.append(("assert", take("I")[0]))
            elif kind == 7:
                self.events.append(("asked", take("BB")))
            else:
                raise ValueError(f"unknown event {kind} at {at} of {len(raw)}")

    @property
    def messages(self):
        return [d[0] for k, d in self.events if k == "msg"]

    @property
    def turns(self):
        return [d for k, d in self.events if k == "turn"]

    @property
    def asserts(self):
        return [d for k, d in self.events if k == "assert"]

    def turn_events(self, number):
        """The events of one turn, the first being 1."""
        n, out = 1, []
        for event in self.events:
            if n == number:
                out.append(event)
            if event[0] == "turn":
                n += 1
        return out

    def _at(self, text, turn=None):
        """Where a line first shows among a turn's events, or None."""
        events = self.events if turn is None else self.turn_events(turn)
        for i, (k, d) in enumerate(events):
            if k == "msg" and text.lower() in d[0].lower():
                return i
        return None

    def said(self, text, turn=None):
        return self._at(text, turn) is not None

    def count(self, text, turn=None):
        events = self.events if turn is None else self.turn_events(turn)
        return sum(k == "msg" and text.lower() in d[0].lower() for k, d in events)

    def before(self, first, second, turn=None):
        """Whether both lines showed, the first of them earlier."""
        a, b = self._at(first, turn), self._at(second, turn)
        return a is not None and b is not None and a < b

    def hits(self, battler, turn, move):
        """The HP a battler lost to each strike of a move, up to the next move of the turn."""
        out, counting = [], False
        for k, d in self.turn_events(turn):
            if k == "msg" and " used " in d[0]:
                counting = _plain(d[0]).endswith(_plain(f"used{move}!"))
            elif k == "hp" and d[0] == battler and d[2] < 0 and counting:
                out.append(-d[2])
        return out

    def hit(self, battler, turn, move):
        """The HP a battler lost to a move's first strike, 0 if it lost none."""
        return (self.hits(battler, turn, move) or [0])[0]

    def lost(self, battler, turn):
        """All the HP a battler lost over a turn, whatever took it."""
        return -sum(d[2] for k, d in self.turn_events(turn) if k == "hp" and d[0] == battler and d[2] < 0)

    def healed(self, battler, turn):
        return sum(d[2] for k, d in self.turn_events(turn) if k == "hp" and d[0] == battler and d[2] > 0)

    def ai_scores(self, turn, battler=1):
        for k, d in self.turn_events(turn):
            if k == "ai" and d[0] == battler:
                return d[1:]
        return None

    def stage(self, battler, stat, turn=-1):
        """A battler's stat stage as a turn ended, the last by default."""
        return self.turns[turn if turn < 0 else turn - 1].mons[battler]["stages"][stat]

    def transcript(self):
        lines = []
        for k, d in self.events:
            if k == "msg":
                lines.append(f"  {d[0]}")
            elif k == "hp":
                lines.append(f"    battler {d[0]}: {d[2]:+d}, now {d[1]} HP")
            elif k == "ai":
                lines.append(f"    AI scores of battler {d[0]}: {d[1:]}")
            elif k == "aimed":
                lines.append(f"    AI scores of battler {d[0]} against battler {d[1]}: {d[2:]}")
            elif k == "assert":
                lines.append("    AN ASSERTION FAILED")
            elif k == "turn":
                lines.append(f"-- end of turn {d.number}: " + ", ".join(f"{m['hp']}/{m['max_hp']}" for m in d.mons))
        return "\n".join(lines)


class Runner:
    def __init__(self, build=BUILD, workdir="/tmp"):
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        # Every state the emulator loads counts as one more user of the sound,
        # and its library stops the program at 255 of them. A sweep loads more
        # than that, and a player that dies takes its battle with it.
        os.environ.setdefault("SDL_ASSERT", "always_ignore")
        from desmume.emulator import DeSmuME

        xmap = (Path(build) / "main.nef.xMAP").read_text(errors="replace")
        self.base = int(re.search(r"^\s*([0-9A-Fa-f]{8})\s.*\bgSelfTest\b", xmap, re.M)[1], 16)
        self.emu, self._ram_at = DeSmuME(), None
        self._translate()
        self.emu.set_savetype(5)
        self.emu.open(str(Path(build) / "pokeplatinum.us.nds"))
        # The emulator's screen library catches the stop signal, so a sweep
        # could wait for ever on a player it had already told to stop.
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        self.emu.volume_set(0)
        for frame in range(3000):
            self.emu.cycle(False)
            if self._u32(0) == 0x5453584F:
                break
        else:
            raise RuntimeError("the ROM never reached the test app")
        self.boot_frames = frame
        self.state = str(Path(workdir) / f"selftest-{os.getpid()}.dst")
        self.emu.savestate.save_file(self.state)

    def _translate(self):
        """Turns on DeSmuME's translator, which py-desmume leaves off and offers no switch for.

        The place of the setting is that of py-desmume 0.0.9's Linux library,
        so any other build keeps the slower interpreter. SELFTEST_JIT=0 asks
        for the interpreter too.
        """
        import ctypes
        from importlib.metadata import version

        if os.environ.get("SELFTEST_JIT") == "0" or version("py-desmume") != "0.0.9" or sys.platform != "linux":
            return
        settings = ctypes.addressof(ctypes.c_char.in_dll(self.emu.lib, "CommonSettings"))
        ctypes.c_uint8.from_address(settings + 0x40E5).value = 1

    def _read(self, offset, size):
        start = self.base + offset
        return bytes(self.emu.memory.unsigned[start:start + size])

    def _u32(self, offset):
        return self.emu.memory.unsigned.read_long(self.base + offset)

    def ram(self):
        """A copy of main memory. Read a byte at a time it takes a second, so
        the emulator's own buffer is found once and then copied whole."""
        import ctypes
        if self._ram_at is None:
            mmu = ctypes.addressof(ctypes.c_char.in_dll(self.emu.lib, "MMU"))
            head = bytes(self.emu.memory.unsigned[0x02000000:0x02000100])
            self._ram_at = mmu + ctypes.string_at(mmu, 0x20000).index(head)
        return ctypes.string_at(self._ram_at, 0x400000)

    def _write(self, offset, data):
        for i, value in enumerate(data):
            self.emu.memory.unsigned[self.base + offset + i] = value

    def play(self, player, foe, script, foe_script=None, seed=1, battle_type=0, ally=(), foe2=(), ally_script=None,
             foe2_script=None, ai=0, weather=0, status_mask=0, trainers=(0, 0, 0, 0), max_frames=30000, to_the_end=False, look=None, press_on=False):
        """Fights one battle.

        `script` lists the player's choices: 1 to 4 for a move, ("switch", slot)
        with the party counted from 0, or (move, target battler). A side with no
        script is left to the game's own AI.

        With `to_the_end` the scripts start over when they run out, so only the
        battle's own end or max_frames stops it, and A is pressed at a screen
        that waits, such as a level's new stats; `press_on` asks for the last
        alone. `look(runner)` is called about
        once a second of play, to watch the picture or the memory.
        """
        self.emu.savestate.load_file(self.state)
        seed = seed * 0x9E3779B1 & 0xFFFFFFFF  # so that seeds side by side roll differently
        parties = [list(player), list(foe), list(ally), list(foe2)]
        scripts = [script, foe_script, ally_script, foe2_script]
        head = struct.pack("<IIIIII", battle_type, seed, ai, status_mask, weather, 0)
        head += struct.pack("<4H", *trainers) + bytes(len(p) for p in parties)
        head += bytes(s is not None for s in scripts) + bytes(12)
        self._write(8, head)
        for b, party in enumerate(parties):
            for i, m in enumerate(party):
                self._write(MONS_AT + (b * 6 + i) * MON.size, MON.pack(
                    m["species"], m["level"], m["form"], m["ability"], m["item"], *m["moves"],
                    m["ivs"], m["nature"], m["gender"], m["shiny"], m["hp"], 0, m["status"]))
        for b, s in enumerate(scripts):
            data = b""
            for choice in s or ():
                if isinstance(choice, int):
                    data += bytes((choice, 0))
                elif choice[0] == "switch":
                    data += bytes((5 + choice[1], 0))
                else:
                    data += bytes((choice[0], choice[1] + 1))
            self._write(INPUTS_AT + b * 48, data.ljust(48, b"\0"))
        self._write(4, struct.pack("<I", GO))
        state, kept, quiet = GO, b"", (0, 0)
        for frame in range(max_frames):
            if frame % 8:
                self.emu.skip_next_frame()  # nothing looks at the picture
            self.emu.cycle(False)
            if frame % 8 == 0:
                state = self._u32(4)
                if state in (SCRIPT_DONE, BATTLE_OVER):
                    break
            if look and frame % 60 == 0:
                look(self)
            if (to_the_end or press_on) and frame % 64 == 0:
                kept, quiet = self._go_on(kept, quiet, frame, to_the_end)
        self.frames = frame
        size = self._u32(28)
        if size >= LOG_SIZE:
            raise RuntimeError("the battle's log ran out of room")
        return Result(kept + self._read(LOG_AT, size), state, state not in (SCRIPT_DONE, BATTLE_OVER))

    def _go_on(self, kept, quiet, frame, again):
        """Keeps a long battle going: takes the log away before it is full,
        starts a script over before its end, and presses A when nothing has
        been logged for fifteen seconds."""
        size = self._u32(28)
        logged = len(kept) + size
        if size > LOG_SIZE // 2:
            kept += self._read(LOG_AT, size)
            self._write(28, struct.pack("<I", 0))
        for battler, place in enumerate(self._read(CURSOR_AT, 4)):
            if again and place >= 16:
                self._write(CURSOR_AT + battler, b"\0")
        if logged != quiet[0]:
            return kept, (logged, frame)
        if frame - quiet[1] >= 900:
            from desmume.controls import Keys, keymask
            press = self.emu.input.keypad_rm_key if (frame - quiet[1]) // 64 % 2 else self.emu.input.keypad_add_key
            press(keymask(Keys.KEY_A))
        return kept, quiet
