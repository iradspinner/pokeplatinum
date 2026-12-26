"""Plays the ordinary ROM from a made save, in an emulator with no window.

    pip install py-desmume==0.0.9
    with Game(data) as game: game.boot(); game.press("a"); game.flag("FLAG_...")

Ian allowed it on 2026-12-24, for story, event and item checks. The ROM has to
be this tree's own build. Each game runs in its own folder, because the
emulator keeps the save under the ROM's name and two at once would share it.
"""
import ctypes
import functools
import json
import multiprocessing
import os
import re
import shutil
import struct
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from importlib.metadata import version

from tools.oxide import save_budget
from tools.oxide.encounters import livegame, savefile
from tools.oxide.savemaker import heap, layout
from tools.oxide.savemaker import save as writer

ROM = os.path.join(os.path.abspath(save_budget.BUILD), "pokeplatinum.us.nds")
BODY = 20       # SaveData's fields ahead of its body
RAM, RAM_SIZE = livegame.RAM_BASE, 0x400000
STRING_LIVE = struct.pack("<I", 0xB6F8D2EC)         # STRING_MAGIC_NUMBER, on every String in use
# MapObjectManager and MapObject (src/map_object.c), with livegame's offsets.
MANAGER_COUNT, MANAGER_OBJECTS, OBJECT_SIZE, OBJECT_ID, OBJECT_MOVES = 0x04, 0x124, 0x128, 0x08, 0x14
FOLLOW_PLAYER = 48              # MOVEMENT_TYPE_FOLLOW_PLAYER
FIELD_OBJECTS = 0x38
CONTEXT = multiprocessing.get_context("spawn")       # an emulator does not survive a fork
STEP = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
OTHER_WAY = {"up": "down", "down": "up", "left": "right", "right": "left"}


@functools.lru_cache(maxsize=None)
def symbol(name, section=r"\.bss"):
    """Where this build keeps a variable or a function, from the linker's map."""
    with open(os.path.join(save_budget.BUILD, "main.nef.xMAP"), encoding="latin-1") as f:
        return int(re.search(rf"^\s*([0-9A-F]{{8}}) \S+ {section}\s+{name}\b", f.read(), re.M).group(1), 16)


@functools.lru_cache(maxsize=1)
def letters():
    return {code: char for char, code in writer.charmap().items()}


def translate(emu):
    """Turns on DeSmuME's translator, as the self-playing kit does (selftest/engine.py)."""
    if os.environ.get("SELFTEST_JIT") == "0" or version("py-desmume") != "0.0.9" or sys.platform != "linux":
        return
    settings = ctypes.addressof(ctypes.c_char.in_dll(emu.lib, "CommonSettings"))
    ctypes.c_uint8.from_address(settings + 0x40E5).value = 1


def _child(work, args, pipe):
    pipe.send(work(*args))


def _apart(work, args, seconds):
    ours, theirs = CONTEXT.Pipe(False)
    child = CONTEXT.Process(target=_child, args=(work, args, theirs))
    child.start()
    theirs.close()
    try:
        if ours.poll(seconds):
            return ours.recv()
        fault = f"still going after {seconds} seconds"
    except EOFError:                # the pipe closed with nothing in it
        child.join()
        fault = f"the emulator died, exit code {child.exitcode}: the game ran off its own code"
    finally:
        child.kill()
        child.join()
    return str(args[0]), [(fault, False)]


def each(work, rows, jobs, seconds=600):
    """work(*row) for every row, each in a process of its own, as they finish.
    A game that crashes takes the emulator with it, so a dead or stuck process
    is that row's failure and the others go on."""
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for job in as_completed([pool.submit(_apart, work, row, seconds) for row in rows]):
            yield job.result()


class Game:
    def __init__(self, data):
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        os.environ.setdefault("SDL_ASSERT", "always_ignore")    # SDL counts to 255 loads, then asks what to do (selftest/engine.py)
        from desmume.emulator import DeSmuME
        self.lay, self.shots, self.snaps, self.heard, self._ram_at = savefile._vars_layout(), [], {}, [], None
        self.fought, self.parties, self.sent, self.hurt = [], {}, 0, None
        self.folder = tempfile.mkdtemp(prefix="savemaker-")
        rom = os.path.join(self.folder, f"play{os.getpid()}.nds")
        os.symlink(ROM, rom)
        self.emu = DeSmuME()
        translate(self.emu)
        self.emu.open(rom, False)
        self.load(data)
        self.emu.volume_set(0)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        shutil.rmtree(self.folder, ignore_errors=True)

    def load(self, data):
        """Turns the console on with this save in the cartridge, or with one
        nobody has played for None. A process can only hold one emulator, so a
        second save goes into the same one."""
        if data is not None:
            sav = os.path.join(self.folder, "made.sav")
            with open(sav, "wb") as f:
                f.write(data)
            if not self.emu.backup.import_file(sav):
                raise RuntimeError("the emulator refused the save")
        self.emu.reset()

    def run(self, frames):
        for i in range(frames):
            if i < frames - 2 and i % 8:
                self.emu.skip_next_frame()      # nothing looks at the picture
            self.emu.cycle(False)

    def press(self, key, hold=6, after=20):
        from desmume.controls import Keys, keymask
        mask = keymask(getattr(Keys, "KEY_" + key.upper()))
        self.emu.input.keypad_add_key(mask)
        self.run(hold)
        self.emu.input.keypad_rm_key(mask)
        self.run(after)

    def touch(self, x, y, hold=6, after=40):
        """Taps the bottom screen."""
        self.emu.input.touch_set_pos(x, y)
        self.run(hold)
        self.emu.input.touch_release()
        self.run(after)

    def boot(self):
        """Through the title screen and Continue, to standing on the map."""
        for key in ("start", "a", "start", "a"):
            self.run(300)
            self.press(key)
        self.run(200)
        self.press("b")
        self.run(250)

    def save(self, rows=4):
        """Saves through the start menu, over the made save. SAVE is the fifth
        row once the player has a Pokedex, a team and a bag."""
        self.press("x", after=60)
        for _ in range(rows):
            self.press("down", after=20)
        for _ in range(3):
            self.press("a", after=150)
        for _ in range(60):             # a changed box is "a lot of data", and takes most of a minute
            if self.free():
                break
            self.press("b", after=60)

    def reload(self):
        """Turns the game off and on, and goes on from the last save."""
        self.emu.reset()
        self.boot()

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
        return self.emu.memory.unsigned.read_long(symbol("sSaveDataPtr")) + BODY + start + offset

    def flag(self, name):
        """A flag by name or number, as the running game holds it now."""
        n = self.lay["values"][name] if isinstance(name, str) else name
        at = self._at(writer.VARS, 2 * self.lay["num_vars"] + n // 8)
        return self.emu.memory.unsigned.read_byte(at) >> n % 8 & 1

    def cycling(self):
        """None on foot, else the bicycle's gear: 1 is the fast one."""
        read, at = self.emu.memory.unsigned, layout.offsets()
        if read.read_long(self._at(writer.FIELD, at["FieldOverworldState.playerData.playerState"])) != 1:
            return None
        return read.read_short(self._at(writer.FIELD, at["FieldOverworldState.playerData.cyclingGear"]))

    def count(self, item):
        """How many of an item the bag holds, whatever its pocket."""
        items, at = savefile._tables()["items"], layout.offsets()
        with open(f"res/items/data/{item[5:].lower()}.json", encoding="utf-8") as f:
            pocket = at["Bag." + writer.FIELD_POCKETS[json.load(f)["fieldPocket"]]]
        end = min((o for k, o in at.items() if k.startswith("Bag.") and o > pocket), default=pocket + 400)
        start = self._at(writer.BAG, pocket)
        raw = struct.unpack(f"<{(end - pocket) // 4 * 2}H", bytes(self.emu.memory.unsigned[start:start + (end - pocket) // 4 * 4]))
        return sum(n for i, n in zip(raw[::2], raw[1::2]) if i == items.index(item))

    def on_screen(self, lines):
        """Those of these lines of text, names filled in, that the message on
        screen holds. The next message writes over it, so ask at each one."""
        ram = bytes(self.emu.memory.unsigned[0x02200000:0x02400000])    # the heaps; a read takes a second
        return {line for line in lines if writer.text(line, len(line) + 1)[:-2] in ram}

    def beaten(self, trainer):
        with open("generated/trainers.txt", encoding="utf-8") as f:
            ids = [line.split("=")[0].strip() for line in f]
        return self.flag(self.lay["values"]["TRAINER_DEFEATED_FLAGS_START"] + ids.index(trainer))

    # -- reading the running game
    def ram(self):
        """A copy of main memory. The emulator's own reads take a second for
        all of it, so its buffer is found once and then copied whole."""
        if self._ram_at is None:
            mmu = ctypes.addressof(ctypes.c_char.in_dll(self.emu.lib, "MMU"))
            head = bytes(self.emu.memory.unsigned[RAM:RAM + 256])
            self._ram_at = mmu + ctypes.string_at(mmu, 0x20000).index(head)
        return livegame.Ram(ctypes.string_at(self._ram_at, RAM_SIZE))

    def look(self):
        """The running game's save as the OxiDex reads it: party, boxes, box names, progress."""
        ram = self.ram()
        return savefile.parse(livegame.save_image(ram, livegame.beacon(ram)))

    def free(self, ram=None):
        """Whether the player stands on the map with nothing going on."""
        ram = ram or self.ram()
        field = ram.get(symbol("sFieldSystem"), "I")
        return bool(field and ram.get(field + livegame.FS_RUNNING, "I") and not ram.get(field + livegame.FS_TASK, "I"))

    def objects(self, ram=None):
        """{local id: (x, z, facing)} of everybody on the map; the player is 255."""
        ram = ram or self.ram()
        field = ram.get(symbol("sFieldSystem"), "I")
        manager = field and ram.get(field + FIELD_OBJECTS, "I")
        if not manager or not ram.get(field + livegame.FS_RUNNING, "I"):
            return {}
        out, first = {}, ram.get(manager + MANAGER_OBJECTS, "I")
        for i in range(ram.get(manager + MANAGER_COUNT, "i")):
            at = first + i * OBJECT_SIZE
            if ram.get(at, "I") & 1:
                out[ram.get(at + OBJECT_ID, "I")] = (ram.get(at + livegame.OBJECT_X, "i"), ram.get(at + livegame.OBJECT_Z, "i"),
                                                     livegame.FACING[ram.get(at + livegame.OBJECT_FACING, "i") & 3])
        return out

    def person(self, local):
        """Where somebody's map object is in memory, by their local id."""
        ram = self.ram()
        manager = ram.get(ram.get(symbol("sFieldSystem"), "I") + FIELD_OBJECTS, "I")
        first = ram.get(manager + MANAGER_OBJECTS, "I")
        return next((at for at in range(first, first + 80 * OBJECT_SIZE, OBJECT_SIZE)
                     if ram.get(at, "I") & 1 and ram.get(at + OBJECT_ID, "I") == local), None)

    def player(self, field):
        """A word of the player's own map object."""
        at = self.person(255)
        return at and self.ram().get(at + field, "I")

    def height(self):
        """How high the player stands, in the units of the land data."""
        at = self.person(255)
        return self.ram().get(at + livegame.OBJECT_X + 16, "i") / 4096 if at else 0

    def lift(self, local):
        """Puts the player on the same floor as somebody, where one tile has two."""
        me, them, y = self.person(255), self.person(local), livegame.OBJECT_X + 4
        memory = self.emu.memory.unsigned
        for field in (y - 12, y, y + 12):           # MapObject.yPrev, .y and .pos.y
            for i in range(4):
                memory[me + field + i] = memory.read_byte(them + field + i)
        self.run(10)

    def followers(self):
        """Local ids of partners walking behind the player, who step aside."""
        ram = self.ram()
        manager = ram.get(ram.get(symbol("sFieldSystem"), "I") + FIELD_OBJECTS, "I")
        first = ram.get(manager + MANAGER_OBJECTS, "I")
        at = [first + i * OBJECT_SIZE for i in range(ram.get(manager + MANAGER_COUNT, "i"))]
        return {ram.get(a + OBJECT_ID, "I") for a in at if ram.get(a, "I") & 1 and ram.get(a + OBJECT_MOVES, "I") == FOLLOW_PLAYER}

    def where(self):
        """(map header id, x, z) of the player."""
        ram = self.ram()
        location = ram.get(ram.get(symbol("sFieldSystem"), "I") + livegame.FS_LOCATION, "I")
        header, _, x, z = ram.get(location, "4i")
        return header, *self.objects(ram).get(255, (x, z))[:2]

    def header(self):
        with open("generated/map_headers.txt", encoding="utf-8") as f:
            return [line.strip() for line in f][self.where()[0]][11:].lower()

    def battle(self):
        """{"trainer_ids", "player_party"} while a battle is on, else None."""
        ram = self.ram()
        beacon = livegame.beacon(ram)
        return livegame.battle_parties(ram, beacon) if beacon else None

    def listen(self):
        """Notes every new text the game holds, with its line breaks as spaces."""
        data, at = self.ram().data, -1
        while (at := data.find(STRING_LIVE, at + 1)) >= 0:
            if at % 4 or at < 4:
                continue
            size = struct.unpack_from("<H", data, at - 2)[0]
            if not 2 < size < 1024:
                continue
            codes = struct.unpack_from(f"<{size}H", data, at + 4)
            line = " ".join("".join(letters().get(c, " ") for c in codes).split())
            if line and line not in self.heard:
                self.heard.append(line)

    def watch(self):
        """Notes the first time the game's memory is found damaged, and what was
        on the screen; a freeze may come only much later (see heap.py). A block
        being handed out as the frame ends looks the same, so it must last."""
        def faults():
            return heap.damage(self.ram().data, symbol("sHeapInfo"))
        first = [] if self.hurt else faults()
        for _ in range(3):
            if first:
                self.run(15)
                now = {f.split(":")[0] for f in faults()}
                first = [f for f in first if f.split(":")[0] in now]
        if first:
            self.hurt = f"{first[0]}, on {self.header()}, after: {' / '.join(self.heard[-3:])}"

    def said(self, words):
        """Whether a text with these words has come up since the last forget()."""
        want = " ".join(words.split())
        return any(want in line for line in self.heard)

    def forget(self):
        self.heard, self.sent = [], 0

    # -- playing
    def repel(self, steps=250):
        """No wild battles below the lead's level for that many steps."""
        self.emu.memory.unsigned[self._at(writer.ENCOUNTERS, layout.offsets()["SpecialEncounter.repelSteps"])] = steps

    def repel_left(self):
        return self.emu.memory.unsigned[self._at(writer.ENCOUNTERS, layout.offsets()["SpecialEncounter.repelSteps"])]

    def settle(self, frames=600):
        """Runs until the player is free, or gives up. True when free. A player
        stuck in Route 212's deep mud turns left and right to climb out of it."""
        for i in range(frames // 10):
            if self.free():
                return True
            if self.in_mud():
                self.press(("left", "right")[i % 2], hold=2, after=0)
            self.run(10)
        return self.free()

    def in_mud(self):
        ram = self.ram()
        field = ram.get(symbol("sFieldSystem"), "I")
        task = field and ram.get(field + livegame.FS_TASK, "I")
        return bool(task) and ram.get(task + 4, "I") & ~1 == symbol("FieldTask_StuckInDeepMud", r"\.text")

    def gears(self):
        """Which of their four turns the gears of Sunyshore's gym stand at: the
        first word a map keeps of itself, just before the rival's name."""
        return self.emu.memory.unsigned.read_long(self._at(writer.MISC, layout.offsets()["MiscSaveBlock.rivalName"] - 32))

    def step(self, way, run=False):
        """One tile. False when something stood in the way or took over. The
        Cycling Road rolls down whoever lets go, so there the next step
        follows at once. The deepest snow holds a step for over a second."""
        from desmume.controls import Keys, keymask
        before, mask = self.where(), keymask(getattr(Keys, "KEY_" + way.upper()))
        mask |= keymask(Keys.KEY_B) if run else 0
        self.emu.input.keypad_add_key(mask)
        moved = False
        for _ in range(20):
            self.run(4)
            if self.where() != before:
                moved = True
                break
            if not self.free():
                break
        self.emu.input.keypad_rm_key(mask)
        if not (moved and self.flag("FLAG_ON_CYCLING_ROAD")):
            self.run(8 if run else 16)
        return moved

    def walk(self, *ways):
        """Steps in order, as "down" or ("down", 4). Stops when something takes
        over, and says how many tiles were walked."""
        done = 0
        for way in ways:
            way, count = (way, 1) if isinstance(way, str) else way
            for _ in range(count):
                if not self.free() or not self.step(way):
                    return done
                done += 1
        return done

    def go(self, *tiles):
        """Along neighbouring tiles, each (x, z). A ledge can be two away."""
        done = 0
        for x, z in tiles:
            _, px, pz = self.where()
            if (px, pz) == (x, z):
                continue
            way = next(w for w, (dx, dz) in STEP.items()
                       if (dx and (x - px) * dx > 0 and z == pz) or (dz and (z - pz) * dz > 0 and x == px))
            if not self.free() or not self.step(way):
                return done
            done += 1
        return done

    def talk(self, presses=60, key="a", shots=True):
        """Presses on until the player is free again, noting what is said."""
        self.press(key, after=30)
        for _ in range(presses):
            self.listen()
            if shots:
                self.shot()
            if self.settle(40):
                return True
            if self.battle():
                self.fight(shots=shots)
                continue
            self.press(key, after=50)
        return self.settle(60)

    def hurry(self):
        """Every foe on the field down to 1 HP, the player's side at full and
        never out of a move, for checks about what a battle leads to and not about the battle."""
        ram, at = self.ram(), layout.offsets()
        context = livegame.beacon(ram)["context"]
        first, size = at["BattleContext.battleMons[0].curHP"], at["BattleContext.battleMons[1].curHP"]
        full = at["BattleContext.battleMons[0].maxHP"] - first
        for battler in range(4):
            spot = context + first + battler * (size - first)
            now, most = ram.get(spot, "i"), ram.get(spot + full, "I")
            want = 1 if battler % 2 else most
            if now > 0 and now != want and most < 1000:
                self.emu.memory.write_long(spot, want)
            moves = spot - first + at["BattleContext.battleMons[0].ppCur"]
            if battler % 2 == 0 and now > 0 and min(ram.bytes(moves, 4)) < 5:
                self.emu.memory.write_long(moves, 0x1E1E1E1E)       # 30 PP in each move

    def field_state(self):
        """The four battlers as raw bytes: HP, PP and conditions, so that two
        alike mean nobody has moved."""
        ram, at = self.ram(), layout.offsets()
        first, size = at["BattleContext.battleMons[0].curHP"], at["BattleContext.battleMons[1].curHP"]
        return ram.bytes(livegame.beacon(ram)["context"] + first, 4 * (size - first))

    REFUSED = ("has no energy left to battle", "is already in battle")

    def next_member(self, battle):
        """From a refusal on the party screen to the next who can still fight."""
        fainted = self.said(self.REFUSED[0])
        self.heard = [line for line in self.heard if not any(w in line for w in self.REFUSED)]
        fit = [i for i, m in enumerate(battle["player_party"]) if m and m["hp"][0] > 0] or [0]
        self.sent = 0 if fainted else self.sent + 1
        alive = fit[self.sent % len(fit)]
        for _ in range(2 if fainted else 1):    # out of the words, then out of SHIFT and SUMMARY
            self.press("b", after=40)
        for way, count in (("left", 1), ("up", 2), ("down", alive // 2), ("right", alive % 2)):
            for _ in range(count):
                self.press(way, after=10)
        self.press("a", after=40)
        self.press("a", after=40)

    def aiming(self):
        """Whether a move's target is being picked: COMMAND_SELECTION_TARGET_SELECT
        in curCommandState, the first bytes of BattleContext, for either of the
        player's two."""
        ram = self.ram()
        return 6 in ram.bytes(livegame.beacon(ram)["context"], 4)[::2]

    def other_move(self, turn):
        """From wherever the battle's menus are, the second or third move."""
        for _ in range(3):
            self.press("b", after=15)
        self.press("a", after=40)
        for way in ("left", "up", "right" if turn % 2 else "down"):
            self.press(way, after=10)
        self.press("a", after=30)
        self.press("a", after=30)

    def fight(self, presses=400, shots=False, hurry=True):
        """From a trainer's first words to standing on the map again: the first
        move every turn, and foes brought down to 1 HP with `hurry`. Returns the
        trainers fought, by name."""
        with open("generated/trainers.txt", encoding="utf-8") as f:
            names = [line.split("=")[0].strip() for line in f]
        fought, quiet, stall, known = [], 0, 0, None
        for _ in range(presses):
            if self.settle(30):
                self.run(20)                    # free for a moment between two scenes is not the end
                if self.free():
                    break
            battle = self.battle()
            if battle:
                quiet = 0
                self.listen()
                self.watch()
                if hurry:
                    self.hurry()
                if any(self.said(w) for w in self.REFUSED):
                    self.next_member(battle)
                    continue
                now = self.field_state()
                stall, known = (0, now) if now != known else (stall + 1, known)
                if stall and stall % 25 == 0:       # a move that cannot be used: the next one, then
                    self.other_move(stall // 25)
                elif stall and stall % 4 == 0 and self.aiming():    # at the place of a foe who is gone
                    self.press("left" if stall % 8 == 0 else "right", after=10)
                for t in battle["trainer_ids"]:
                    if names[t] not in fought:
                        fought.append(names[t])
                        self.fought.append(names[t])
                        self.parties[names[t]] = [m["hp"] for m in battle["player_party"] if m]
                        self.shot()
            else:
                self.listen()
                quiet += 1
                if shots and quiet % 3 == 0:
                    self.shot()
            self.press("a", after=30)
        return fought
