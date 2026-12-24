"""The C engine from Python: built when it is out of date, loaded, and handed
values both ways.

translate.py writes the scorer's Python as C. This compiles that with gcc,
keeps the result by a fingerprint of everything that went into it, and loads
it with ctypes. A value handed over is copied: tables and a fight's prepared
state stay in the engine for good and are handed over once, everything else
goes with its fight. What comes back is Python's own again, but for the
simulator's objects, which come back as Seen (their attributes, read only).
"""
import collections
import copy
import ctypes
import hashlib
import os
import random
import struct
import subprocess
import sys
import tempfile
import types

from .. import plthreads  # noqa: F401  (one numpy thread per process, before numpy loads)
import numpy as np

from . import translate

HERE = os.path.dirname(os.path.abspath(__file__))
HEADERS = ("runtime.h", "objects.h", "nets.h", "graph.h", "sixes.h", "bridge.h")
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "oxide-simc")
# No contraction of a * b + c into one rounding: Python rounds twice.
FLAGS = ["-O2", "-std=gnu11", "-march=native", "-ffp-contract=off", "-fno-strict-aliasing", "-fvisibility=hidden", "-shared",
         "-fPIC", "-w"]
FOREVER, CACHED, SEARCH, GRAPH, FIGHT, SCRATCH = range(6)

T_INT, T_SPEC, T_STR, T_TUP, T_OBJ, BACK, KEPT = 0xFFF9, 0xFFFA, 0xFFFB, 0xFFFC, 0xFFFD, 0xFFFE, 0xFFFF
K_TUPLE, K_LIST, K_DICT, K_SET, K_OBJ, K_FUN, K_RNG, K_FLOATS = range(8)
NONE, FALSE, TRUE, UNSET = (T_SPEC << 48 | k for k in (0, 2, 3, 4))
LOW = (1 << 48) - 1
FACTORY = {int: 1, float: 2, list: 3, set: 4}
_double, _word = struct.Struct("<d"), struct.Struct("<Q")


class EngineError(Exception):
    """What went wrong inside the engine."""


class Seen:
    """An object of the simulator's as the engine has it."""

    def __init__(self, cls):
        self.__dict__["of"] = cls

    def __repr__(self):
        return f"<{self.of} {getattr(self, 'key', '')}>"


def build(source, flags=()):
    """The compiled engine's path."""
    text = source.encode()
    parts = [text, " ".join([*FLAGS, *flags]).encode(), sys.version.encode()]
    for h in HEADERS:
        with open(os.path.join(HERE, h), "rb") as fh:
            parts.append(fh.read())
    with open("/proc/cpuinfo", encoding="utf-8") as fh:              # built for the machine it runs on
        parts.append(next((ln for ln in fh if ln.startswith("flags")), "").encode())
    path = os.path.join(CACHE, hashlib.sha256(b"\0".join(parts)).hexdigest()[:24] + ".so")
    if os.path.exists(path):
        return path
    os.makedirs(CACHE, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=CACHE) as d:
        c, so = os.path.join(d, "engine.c"), os.path.join(d, "engine.so")
        with open(c, "w", encoding="utf-8") as fh:
            fh.write(source)
        done = subprocess.run(["gcc", *FLAGS, *flags, "-I", HERE, c, "-o", so, "-lm"], capture_output=True, text=True)
        if done.returncode:
            raise EngineError("gcc: " + done.stderr[:4000])
        os.replace(so, path)
    return path


class Engine:
    """One engine to a process, copied by fork with everything it holds."""

    def __init__(self, unit, flags=()):
        self.unit = unit
        self.lib = lib = ctypes.CDLL(build(unit.source(), flags))
        W, P = ctypes.c_uint64, ctypes.POINTER
        lib.eng_error.restype = lib.eng_text.restype = ctypes.c_void_p
        lib.eng_load.restype = lib.eng_dump.restype = lib.eng_bytes.restype = ctypes.c_int64
        lib.eng_load.argtypes = [ctypes.c_void_p, ctypes.c_int64, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                 ctypes.c_int, P(W), ctypes.c_void_p]
        lib.eng_dump.argtypes = [W, P(ctypes.c_void_p)]
        lib.eng_text.argtypes = [ctypes.c_uint32, P(ctypes.c_uint32)]
        lib.eng_table.argtypes = [ctypes.c_int, W]
        lib.eng_table_now.restype, lib.eng_table_now.argtypes = W, [ctypes.c_int]
        lib.eng_proto.argtypes = [ctypes.c_int, ctypes.c_int, W]
        lib.eng_call.argtypes = [ctypes.c_int, ctypes.c_int, P(W), P(W)]
        lib.eng_answer.argtypes = [W]
        lib.eng_item.restype, lib.eng_item.argtypes = W, [W, ctypes.c_int]
        lib.eng_get.restype, lib.eng_get.argtypes = W, [W, ctypes.c_int]
        lib.eng_set.argtypes = [W, ctypes.c_int, W]
        lib.eng_nodes.restype, lib.eng_nodes.argtypes = ctypes.c_int64, [W]
        lib.eng_used.restype, lib.eng_used.argtypes = ctypes.c_int64, [W, ctypes.c_int64, ctypes.c_void_p]
        lib.eng_row_size.argtypes = [W]
        lib.eng_rows.restype, lib.eng_rows.argtypes = None, [W, ctypes.c_void_p, ctypes.c_int64, ctypes.c_int64,
                                                             ctypes.c_void_p, ctypes.c_void_p]
        lib.eng_sixes.restype = ctypes.c_int64
        lib.eng_sixes.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_double, ctypes.c_double,
                                  ctypes.c_int64, P(ctypes.c_void_p)]
        lib.eng_settle.argtypes = [W, ctypes.c_void_p, ctypes.c_int, ctypes.c_double, ctypes.c_double]
        self.kept, self.mine = {}, {}                # id of an object kept in the engine -> (value, object), and back
        self.lent = {}                               # the same for what goes at the next reset (lend)
        self.names = {}                              # text the engine holds, by its number
        self.fn_at = {translate.source_of(f.live): i for i, f in enumerate(unit.value_list) if f.live is not None}
        self.root_at = {f.name: i for i, f in enumerate(unit.value_list)}
        self.fields = {c: sorted((unit.offsets[a], a) for a, cs in unit.has.items() if c in cs) for c in unit.class_list}
        self.check(lib.eng_start())
        self.problem = None
        self._asked = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_int64)(self.answer)
        lib.eng_asked(self._asked)
        self.set_classes()
        self.set_tables()

    def check(self, bad):
        if bad:
            if self.problem is not None:
                p, self.problem = self.problem, None
                raise p
            raise EngineError(ctypes.string_at(self.lib.eng_error()).decode())

    # ---- values in ----

    def words(self, v, texts, met, keep):
        """The run of words for a value; `texts` {text: its place}, `met`
        every container written, in order."""
        out, back = [], {}
        kept, lent, unit = self.kept, self.lent, self.unit

        def one(v):
            if v is None:
                out.append(NONE)
            elif v is True or v is False:
                out.append(TRUE if v else FALSE)
            elif isinstance(v, (int, np.integer)):
                out.append(T_INT << 48 | (int(v) & LOW))
            elif isinstance(v, (float, np.floating)):
                out.append(_word.unpack(_double.pack(v))[0])
            elif isinstance(v, str):
                out.append(T_STR << 48 | texts.setdefault(v, len(texts)))
            elif id(v) in kept:
                out.extend((KEPT << 48, kept[id(v)][0]))
            elif id(v) in lent and not keep:
                out.extend((KEPT << 48, lent[id(v)][0]))
            elif id(v) in back:
                out.append(BACK << 48 | back[id(v)])
            elif type(v).__name__ == "Move" and not keep:         # moves never change, and are compared by which they are
                out.extend((KEPT << 48, self.load(v, keep=True)))
            else:
                many(v)

        def head(v, kind, n, extra=0):
            back[id(v)] = len(met)
            met.append(v)
            out.append((T_TUP << 48 | n) if kind == K_TUPLE else (T_OBJ << 48 | kind << 40 | extra << 32 | n))

        def many(v):
            if isinstance(v, tuple):
                head(v, K_TUPLE, len(v))
                for x in v:
                    one(x)
            elif isinstance(v, list):
                head(v, K_LIST, len(v))
                for x in v:
                    one(x)
            elif isinstance(v, dict):
                kind = 1 if isinstance(v, collections.Counter) else FACTORY.get(getattr(v, "default_factory", None), 0)
                head(v, K_DICT, len(v), kind)
                for k, x in v.items():
                    one(k)
                    one(x)
            elif isinstance(v, (set, frozenset)):
                head(v, K_SET, len(v))
                for x in v:
                    one(x)
            elif isinstance(v, np.ndarray):
                a = np.ascontiguousarray(v, np.float32).ravel()
                head(v, K_FLOATS, len(a))
                out.extend(np.frombuffer(a.tobytes() + b"\0" * (4 * (len(a) % 2)), np.uint64).tolist())
            elif type(v) is random.Random:
                head(v, K_RNG, 0)
                out.extend(v.getstate()[1])
            elif type(v) in unit.classes:
                held = [(k, x) for k, x in translate.state_of(v).items() if k in unit.attr_ids]
                lost = [k for k, _x in held if type(v) not in unit.has[k]]
                if lost:
                    raise EngineError(f"{type(v).__name__} has {lost}, which the engine did not expect of it")
                head(v, K_OBJ, len(held), unit.classes[type(v)])
                for k, x in held:
                    out.append(unit.attr_ids[k])
                    one(x)
            elif isinstance(v, types.FunctionType) and v.__code__ in self.fn_at:
                cells = dict(zip(v.__code__.co_freevars, v.__closure__ or ()))
                head(v, K_FUN, len(cells))
                out.append(self.fn_at[v.__code__])
                for name in sorted(cells):
                    one(cells[name].cell_contents)
            else:
                out.append(UNSET)                    # nothing the engine reads: it says so if it does
        one(v)
        return out

    def load(self, v, region=FIGHT, keep=False, lend=False):
        """A value copied into the engine, as the engine's own word for it.
        With `keep` it stays for good, and handing over the same object
        again costs nothing; with `lend` the same until the next reset.
        Either way it must not change meanwhile."""
        if id(v) in self.kept:
            return self.kept[id(v)][0]
        if id(v) in self.lent and not keep:
            return self.lent[id(v)][0]
        region = SEARCH if lend else region
        texts, met = {}, []
        out = self.words(v, texts, met, keep)
        raw = [s.encode() for s in texts]
        w = np.array(out, np.uint64)
        lens = np.array([len(s) for s in raw], np.uint32)
        got, made = ctypes.c_uint64(), np.zeros(max(1, len(met)), np.uint64)
        n = self.lib.eng_load(w.ctypes.data, len(w), b"".join(raw), lens.ctypes.data, len(raw), FOREVER if keep else region,
                              int(keep), ctypes.byref(got), made.ctypes.data)
        self.check(n < 0)
        if keep:
            for x, at in zip(met, made.tolist()):
                self.kept[id(x)] = (at, x)
                self.mine[at] = x
        if lend:
            for x, at in zip(met, made.tolist()):
                self.lent[id(x)] = (at, x)
        return got.value

    def load_all(self, values, region=FIGHT):
        """Several values handed over together, so that what they share stays
        shared: the engine's word for each."""
        t = self.load(tuple(values), region)
        return [self.lib.eng_item(t, i) for i in range(len(values))]

    # ---- values out ----

    def text(self, k):
        if k not in self.names:
            n = ctypes.c_uint32()
            at = self.lib.eng_text(k, ctypes.byref(n))
            self.names[k] = ctypes.string_at(at, n.value).decode()
        return self.names[k]

    def read(self, w):
        """Python's own value for a run of words."""
        at, met = 0, []
        classes = self.unit.class_list

        def one():
            nonlocal at
            v = w[at]
            at += 1
            tag = v >> 48
            if tag < T_INT:
                return _double.unpack(_word.pack(v))[0]
            if tag == T_INT:
                v &= LOW
                return v - (1 << 48) if v >> 47 else v
            if tag == T_SPEC:
                return {NONE: None, TRUE: True, FALSE: False}.get(v, UNSET)
            if tag == T_STR:
                return self.text(v & 0xFFFFFFFF)
            if tag == BACK:
                return met[v & LOW]
            if tag == KEPT:
                at += 1
                return self.mine[w[at - 1]]
            n, me = v & 0xFFFFFFFF, len(met)
            met.append(None)
            if tag == T_TUP:
                met[me] = t = tuple([one() for _ in range(n)])
                return t
            kind = v >> 40 & 0xFF
            if kind == K_LIST:
                met[me] = t = []
                t.extend(one() for _ in range(n))
            elif kind == K_DICT:
                met[me] = t = {}
                for _ in range(n):
                    k = one()
                    t[k] = one()
            elif kind == K_SET:
                met[me] = t = {one() for _ in range(n)}
            elif kind == K_OBJ:
                cls = classes[v >> 32 & 0xFF]
                met[me] = t = Seen(cls.__name__)
                names = dict(self.fields[cls])
                for i in range(n):
                    x = one()
                    if x is not UNSET and x != UNSET and i in names:
                        t.__dict__[names[i]] = x
            elif kind == K_FLOATS:
                met[me] = t = np.array([one() for _ in range(n)], np.float32)
            elif kind == K_RNG:
                t = random.Random()
                t.setstate((3, tuple(w[at:at + 625]), None))
                at += 625
                met[me] = t
            elif kind == K_FUN:
                met[me] = t = "function " + one()
            else:
                raise EngineError("words nobody knows")
            return t
        return one()

    def dump(self, v):
        """The Python value of one of the engine's words."""
        p = ctypes.c_void_p()
        n = self.lib.eng_dump(v, ctypes.byref(p))
        self.check(n < 0)
        return self.read(np.ctypeslib.as_array(ctypes.cast(p, ctypes.POINTER(ctypes.c_uint64)), (n,)).tolist())

    # ---- set-up ----

    def set_classes(self):
        """What a class itself says its attributes are."""
        for cls, i in self.unit.classes.items():
            for _at, name in self.fields[cls]:
                for k in cls.__mro__:
                    v = vars(k).get(name)
                    if v is not None and not callable(v) and not isinstance(v, (property, types.MemberDescriptorType)):
                        self.lib.eng_proto(i, self.unit.attr_ids[name], self.load(v, keep=True))
                        break
                    if name in vars(k) and v is None:
                        self.lib.eng_proto(i, self.unit.attr_ids[name], NONE)
                        break

    def set_tables(self):
        """The modules' values. An empty one is a cache: it goes in the
        region emptied between fights."""
        self.caches = []
        for i, (space, name) in enumerate(self.unit.table_list):
            v = space[name]
            if isinstance(v, (dict, list, set)) and not v:
                self.caches.append((i, copy.copy(v)))
            elif type(v) in self.unit.classes and not hasattr(type(v), "__slots__"):
                self.caches.append((i, copy.deepcopy(v)))
            elif (space.get("__name__"), name) in self.unit.rebound:
                self.caches.append((i, None if v is None or isinstance(v, (dict, list)) else v))
            else:
                self.lib.eng_table(i, self.load(v, keep=True))
        self.reset()

    def reset(self):
        """Empty everything but the tables: a new fight, or a new six."""
        self.lent.clear()
        for r in (SCRATCH, FIGHT, GRAPH, SEARCH, CACHED):
            self.lib.eng_clear(r, 4)
        for i, v in self.caches:
            self.lib.eng_table(i, self.load(v, CACHED))

    # ---- the screen ----

    SIX = np.dtype([("score", "<f8"), ("drawn", "<i8"), ("members", "<i4", 6)])

    def sixes(self, table, size, depth, hole, keep):
        """(members, the order each was drawn up in) of the best `keep` sixes
        of a margin table and any that all but tie with the last (sixes.h)."""
        table, out = np.ascontiguousarray(table, np.float64), ctypes.c_void_p()
        n = self.lib.eng_sixes(table.ctypes.data, *table.shape, size, depth, hole, keep, ctypes.byref(out))
        if n < 0:
            return None
        got = np.frombuffer(ctypes.string_at(out.value, n * self.SIX.itemsize), self.SIX)
        return got["members"][:, :size].astype(np.int64), got["drawn"].copy()

    # ---- calls ----

    def answer(self, k, w, n):
        """A question the engine has for Python (translate's hosts)."""
        try:
            _k, *args = self.read(np.ctypeslib.as_array(ctypes.cast(w, ctypes.POINTER(ctypes.c_uint64)), (n,)).tolist())
            self.lib.eng_answer(self.load(self.unit.hosts[k](*args), FOREVER, keep=True))
            return 0
        except BaseException as e:                   # raised again once the engine has come back
            self.problem = e
            return 1

    def call(self, fn, *args):
        """Call a translated function on values already in the engine; the
        engine's word for what it returns."""
        self.lib.eng_region(SCRATCH)
        a, out = (ctypes.c_uint64 * max(1, len(args)))(*args), ctypes.c_uint64()
        self.check(self.lib.eng_call(self.root_at[self.unit.function(fn).name], len(args), a, ctypes.byref(out)))
        return out.value
