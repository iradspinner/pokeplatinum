"""The fast search in C.

`start()` turns the search and the simulator under it (plfast, fightsim,
fightai, and all they call) into C with simc and switches plfast over: from
then on plfast.new_search hands out this module's Search, whose fights play
out in C from start to end. The Python stays the one source. The C is written
from it anew at each start and compiled again when it came out different, so a
change to the engine or the trainer AI is made once, in Python.

What is C and what is not: every turn, the trainer's choices, the looks, the
graph and the small networks' answers are C. Teaching a network stays in
numpy, and so does everything that runs once a six. With no network a fight is
the Python's to the last roll; a network adds its numbers in another order, so
a position's worth can differ in its eighth digit.

A process holds one search at a time: a new one empties the last one's graph.
"""
import inspect
import random
import shutil
import sys

from . import plthreads  # noqa: F401  (one numpy thread per process, before numpy loads)
import numpy as np

from . import fightsim as fs, perfectline as pl, pldoubles, plfast, plfastpick, plplan, plteam
from .simc import engine, translate


# ---- what the C does its own way ---------------------------------------------------------------------

def _pack_node(search, nd, b, x):
    """simc/graph.h's node_pack."""


def _unpack_node(search, nd):
    """simc/graph.h's node_unpack."""


def _unpack_row(search, nd):
    """simc/graph.h's row_unpack."""


def _strict_hash(k):
    """simc/graph.h's strict_hash."""


def _key(self, b, waiting):
    k = (plplan.merge_key(b), waiting)
    return _strict_hash(k) if self.keep else hash(k)


def _key_doubles(self, b, waiting):
    k = (pldoubles.merge_key(b), waiting)
    return _strict_hash(k) if self.keep else hash(k)


def _store(self, nd, b, x, parent):
    if self.keep:
        _pack_node(self, nd, b, x)
    else:
        nd.b, nd.x = plfast.share(b, parent), x


def _position(self, nd):
    return _unpack_node(self, nd) if self.keep else nd.b


def _row(self, nd):
    return _unpack_row(self, nd) if self.keep else nd.x


def _pack(self):
    """A kept graph is packed as it is made."""


def unit():
    """Everything the engine is made of (translate.Unit)."""
    s = plfast.Search
    return translate.Unit(
        [*plfast.IN_C, plfast.play, pldoubles.play, plplan.real_turn, plplan.options, s.get, s.sim, s.__init__, s.forget,
         plfast.Features.__call__, pldoubles.PairFeatures.__call__, plfast.RaceFeatures.__call__, plfast.SharedValue.one, plfast.OwnValue.one],
        [fs.Mon, fs.Side, fs.Battle, fs.Move, pl.RunDice, plfast.Search, plfast.Features, plfast.RaceFeatures,
         plfast.SharedValue, plfast.OwnValue, plfastpick._Prober, pldoubles.PairSearch, pldoubles.PairProber,
         pldoubles.PairFeatures],
        swaps={s.key: _key, pldoubles.PairSearch.key: _key_doubles, s.store: _store, s.position: _position, s.row: _row, s.pack: _pack},
        natives={s.forget: "graph_forget", plfast.SharedValue.one: "shared_one", plfast.OwnValue.one: "own_one",
                 _pack_node: "node_pack", _unpack_node: "node_unpack", _unpack_row: "row_unpack",
                 _strict_hash: "strict_hash"},
        scoped=[s.sim, plfastpick._Prober.once, plfastpick._Prober.item_turn])


# ---- a search ----------------------------------------------------------------------------------------------

class Search:
    """A plfast.Search living in the engine. Battles handed to its functions
    are copied over once, so they must not change between calls."""
    now = None                                       # the one the engine holds

    def __init__(self, s):
        e, last = ENGINE, Search.now
        if last is not None:                         # what it learned outlives its graph
            last.hints, last.e = last.hints, None
        e.reset()
        self.e, self.start, self.features, self.keep = e, s.start, s.features, s.keep
        self._state(s.start.st)
        self.at = e.load(s, lend=True)
        e.call(plfast.Search.forget, self.at)
        Search.now = self

    def _state(self, st):
        """The fight's prepared state: the parts all sixes share are there
        already (prepare), this six's own go with its search."""
        self.e.load(st, lend=True)

    def _set(self, name, v):
        """A copy each time: a network is the same object after each lesson,
        with other weights."""
        e = self.e
        e.check(e.lib.eng_set(self.at, e.unit.attr_ids[name], e.load(v, engine.SEARCH)))

    def _get(self, name):
        return self.e.lib.eng_get(self.at, self.e.unit.attr_ids[name])

    def __getattr__(self, name):
        if name in ("hints", "value", "extra", "looks", "turns") and self.__dict__.get("e"):
            return self.e.dump(self._get(name))
        raise AttributeError(name)

    def __setattr__(self, name, v):
        if name in ("value", "extra", "lost", "hurt", "onward", "explore", "fresh") and self.__dict__.get("e"):
            self._set(name, v)
        else:
            self.__dict__[name] = v

    def run(self, fn, args, kw):
        """One of plfast.IN_C, start to end."""
        e = self.e
        if e is None:
            raise engine.EngineError("this search's graph went when a newer one was made")
        call = inspect.signature(fn).bind(self, *args, **kw)
        call.apply_defaults()
        given = call.args[1:]
        words = [e.load(v, lend=_lasts(v)) for v in given]
        out = e.dump(e.call(fn, self.at, *words))
        for v, w in zip(given, words):
            if type(v) is random.Random:
                v.setstate(e.dump(w).getstate())
        for r in (engine.SCRATCH, engine.FIGHT):
            e.lib.eng_clear(r, 4)
        return out

    def pack(self):
        """A kept graph is packed as it is made."""

    def size(self):
        return self.e.lib.eng_nodes(self.at)

    def _rows(self, at, first, n):
        """(rows, worths) of the positions at these places, or of n from the
        first on."""
        lib = self.e.lib
        x, v = np.empty((n, lib.eng_row_size(self.at)), np.float32), np.empty(n, np.float32)
        lib.eng_rows(self.at, None if at is None else at.ctypes.data, first, n, x.ctypes.data, v.ctypes.data)
        return x, v

    def used(self, least, most, rng):
        at = np.empty(self.size(), np.int64)
        at = at[:self.e.lib.eng_used(self.at, least, at.ctypes.data)]
        if len(at) > most:
            at = at[rng.choice(len(at), most, replace=False)]
        at = np.ascontiguousarray(at)
        return self._rows(at, 0, len(at))

    def settle(self, value, sweeps, caution, chunk=20000):
        """plfastlearn.settle over the engine's graph."""
        n = self.size()
        v0 = np.concatenate([value.many(self._rows(None, i, min(chunk, n - i))[0]) for i in range(0, n, chunk)]).astype(np.float64)
        self.e.check(self.e.lib.eng_settle(self.at, v0.ctypes.data, sweeps, caution, plfast.DISCOUNT))


def _lasts(v):
    """Whether an argument is a battle, or several, to be copied over once."""
    return isinstance(v, fs.Battle) or (isinstance(v, (list, tuple)) and bool(v) and isinstance(v[0], fs.Battle))


# ---- on and off ----------------------------------------------------------------------------------------------

ENGINE = None


def start(flags=()):
    """Switch plfast over to the engine, if this machine can compile it: True
    if it is on. Before the workers are forked, so that they share it."""
    global ENGINE
    if ENGINE is None:
        if not shutil.which("gcc"):
            return False
        ENGINE = engine.Engine(unit(), flags)
    plfast.ENGINE, plteam.QUICK_SIXES = sys.modules[__name__], ENGINE.sixes
    return True


def stop():
    """Back to the Python."""
    plfast.ENGINE = plteam.QUICK_SIXES = None
    return False


def prepare(st):
    """Copy over, for good, what every six of this fight shares. A fight not
    prepared is copied again for each decision, which a practice keeps: one
    run took 9 GB where a prepared one takes under 1."""
    if ENGINE is not None:
        for name in {m for ms in st["moves"].values() for m in ms}:
            fs.move(name)                            # each one's first look reads the disk
        for v in [*st.values(), plfast.shared_weights()]:
            if isinstance(v, (dict, list, tuple)):
                ENGINE.load(v, keep=True)
