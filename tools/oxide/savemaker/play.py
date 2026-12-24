"""Plays the ordinary ROM from a made save, in an emulator with no window.

    pip install py-desmume==0.0.9
    with Game(data) as game: game.boot(); game.press("a"); game.flag("FLAG_...")

Ian allowed it on 2026-12-24, for story, event and item checks. The ROM has to
be this tree's own build. Each game runs in its own folder, because the
emulator keeps the save under the ROM's name and two at once would share it.
"""
import functools
import os
import re
import shutil
import struct
import tempfile

from tools.oxide import save_budget
from tools.oxide.encounters import savefile
from tools.oxide.savemaker import layout
from tools.oxide.savemaker import save as writer

ROM = os.path.join(os.path.abspath(save_budget.BUILD), "pokeplatinum.us.nds")
BODY = 20       # SaveData's fields ahead of its body


@functools.lru_cache(maxsize=1)
def save_pointer():
    """Where this build keeps its pointer to the save, from the linker's map."""
    with open(os.path.join(save_budget.BUILD, "main.nef.xMAP"), encoding="latin-1") as f:
        return int(re.search(r"^\s*([0-9A-F]{8}) \S+ \.bss\s+sSaveDataPtr\b", f.read(), re.M).group(1), 16)


class Game:
    def __init__(self, data):
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        from desmume.emulator import DeSmuME
        self.lay, self.shots = savefile._vars_layout(), []
        self.folder = tempfile.mkdtemp(prefix="savemaker-")
        rom, sav = os.path.join(self.folder, f"play{os.getpid()}.nds"), os.path.join(self.folder, "made.sav")
        os.symlink(ROM, rom)
        with open(sav, "wb") as f:
            f.write(data)
        self.emu = DeSmuME()
        self.emu.open(rom, False)
        if not self.emu.backup.import_file(sav):
            raise RuntimeError("the emulator refused the save")
        self.emu.reset()
        self.emu.volume_set(0)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        shutil.rmtree(self.folder, ignore_errors=True)

    def run(self, frames):
        for _ in range(frames):
            self.emu.cycle(False)

    def press(self, key, hold=6, after=20):
        from desmume.controls import Keys, keymask
        mask = keymask(getattr(Keys, "KEY_" + key.upper()))
        self.emu.input.keypad_add_key(mask)
        self.run(hold)
        self.emu.input.keypad_rm_key(mask)
        self.run(after)

    def boot(self):
        """Through the title screen and Continue, to standing on the map."""
        for key in ("start", "a", "start", "a"):
            self.run(300)
            self.press(key)
        self.run(200)
        self.press("b")
        self.run(250)

    def shot(self):
        self.shots.append(self.emu.screenshot().convert("RGB"))

    def sheet(self, path, columns=6):
        """Every shot so far in one picture, for a person to look over."""
        from PIL import Image
        w, h = self.shots[0].size
        out = Image.new("RGB", (w * columns, h * -(-len(self.shots) // columns)))
        for i, shot in enumerate(self.shots):
            out.paste(shot, (i % columns * w, i // columns * h))
        out.save(path)

    def _at(self, entry, offset):
        block, start, _ = layout.entries()[0][entry]
        assert block == 0, "only the normal block is read"
        return self.emu.memory.unsigned.read_long(save_pointer()) + BODY + start + offset

    def flag(self, name):
        """A flag by name or number, as the running game holds it now."""
        n = self.lay["values"][name] if isinstance(name, str) else name
        at = self._at(writer.VARS, 2 * self.lay["num_vars"] + n // 8)
        return self.emu.memory.unsigned.read_byte(at) >> n % 8 & 1

    def said(self, lines):
        """Those of these lines of text, names filled in, that the message on
        screen holds. The next message writes over it, so ask at each one."""
        ram = bytes(self.emu.memory.unsigned[0x02200000:0x02400000])    # the heaps; a read takes a second
        return {line for line in lines if writer.text(line, len(line) + 1)[:-2] in ram}

    def beaten(self, trainer):
        with open("generated/trainers.txt", encoding="utf-8") as f:
            ids = [line.split("=")[0].strip() for line in f]
        return self.flag(self.lay["values"]["TRAINER_DEFEATED_FLAGS_START"] + ids.index(trainer))

    def where(self):
        """(map header id, x, z) of the player."""
        at = self._at(writer.FIELD, layout.offsets()["FieldOverworldState.player"])
        header, _, x, z = struct.unpack("<4i", bytes(self.emu.memory.unsigned.read_byte(at + i) for i in range(16)))
        return header, x, z
