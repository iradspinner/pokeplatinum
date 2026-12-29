"""The fast search's player, which reads every boss since 2026-12-24.

plplan, the player before it, judges an option by playing the rest of the fight out many times, which
costs one to five minutes of a core a fight. This one looks a few turns ahead
and asks a small network what the position it reached is worth, so a fight
takes about half a second, and in C (plengine) a few hundredths. Ian saw ten
bosses read both ways that day and switched the scorer over.

How a decision is made (Search.sim):

- The fight is a graph of positions. A look starts at the position in hand and
  follows the option that looks best so far, with a little extra for options
  tried less often, until it meets a position it has not seen.
- Every turn outcome it draws is kept and used again, so a look costs about one
  new turn of the simulator, not a whole line. The number of outcomes kept for
  an option grows with the square root of how often it is tried.
- A new position is worth what the network says (SharedValue, taught on other
  bosses, or OwnValue, taught on this very fight by plfastlearn).
- Options are tried in the order that paid off elsewhere: `hints` keeps, for
  each (Pokemon out, enemy out, option), how much better than expected it did,
  and only the best few are opened at first.

What a fight is worth (Search.result): a win is 1 less FAINT a faint, a loss is
a small share for the damage done, so losing counts far above fainting (Ian,
2026-12-24: "Losing on a single crit is way too dangerous").

The trial scripts, the measurements and what did not work are in the project's
files under reports/tree-search/.
"""
import functools
import marshal
import math
import os
import random

from . import plthreads  # noqa: F401  (one numpy thread per process, before numpy loads)
import numpy as np

from . import fightai, fightsim as fs, perfectline as pl, plplan, plteam

LOOKS = 16           # looks ahead for each decision, in practice and the race
FAINT = 0.025        # what a faint costs in a won fight
PROGRESS = 0.15      # the most a lost fight is worth, for the damage done
STALLED = 0.1        # a fight still going at the turn cap
DISCOUNT = 0.996     # a turn later is worth a little less, so it does not dawdle
EXPLORE = 0.06       # the extra an option gets for being tried less often
FRESH = 0.5          # an option tried n times draws from up to n ** FRESH outcomes
CAUTION = 0.05       # what a thinly tried option gives up when one is chosen
TURN_CAP = 150
DEPTH_CAP = 80
# A trained player's reading, by play on every boss (2026-12-24): it knows the
# fight, so it gains from looking further, from a new outcome at each look and
# from less trying for its own sake. Practice under these learns worse.
READING = {"looks": 160, "explore": 0.035, "fresh": 1.0}
CROWDED = 25000      # positions kept before a reading's graph starts afresh
PLAYER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plfast_player.npz")

ENGINE = None        # plengine, once it is on: the search in C
IN_C = []            # the functions below and elsewhere that it runs whole


def in_c(fn):
    """A function of a search that the C engine runs from start to end, where
    the search it is given is the engine's. Its other arguments and what it
    returns are plain values and battles, copied across."""
    IN_C.append(fn)

    @functools.wraps(fn)
    def run(search, *args, **kw):
        there = getattr(search, "run", None)
        return there(fn, args, kw) if there else fn(search, *args, **kw)
    return run


def for_reading(search):
    """This search set to look as a reading does (READING)."""
    search.explore, search.fresh = READING["explore"], READING["fresh"]
    return search


def new_search(start, features, value=None, hints=None, seed=0, keep=False, extra=0, kind=None):
    """A Search, or its double in C once the engine is on."""
    s = (kind or Search)(start, features, value, hints, seed, keep, extra)
    return ENGINE.Search(s) if ENGINE else s


STAGES = ("atk", "def", "spa", "spd", "spe")
WEATHERS = ("Rain", "Sun", "Sand", "Hail")
RACE = 8             # numbers about the pair in front of each other
NEVER = 0.01         # a hit weaker than this share is counted as this share


# ---- a position as numbers -------------------------------------------------------------------------

class Features:
    """A position as a row of numbers: each side's HP, who is out, statuses,
    stages, screens, hazards, weather and PP left. The row means something
    only inside its own fight, so it teaches a network of the fight's own."""

    def __init__(self, st, team, boss_keys):
        self.team, self.boss = list(team), list(boss_keys)

    def __call__(self, b, waiting=False):
        """The row for this position; `waiting` is the pause after a faint,
        where the player has no Pokemon out until it picks one."""
        mine, theirs = b.p.mons, b.b.mons
        hp = [m.hp / m.maxhp if m.hp > 0 else 0.0 for m in mine]
        foe_hp = [m.hp / m.maxhp if m.hp > 0 else 0.0 for m in theirs]
        x = hp + foe_hp
        x += [1.0 if h > 0 else 0.0 for h in hp]
        x += [1.0 if h > 0 else 0.0 for h in foe_hp]
        n, f = len(mine), len(theirs)
        out, foe_out, pair = [0.0] * n, [0.0] * f, [0.0] * (n * f)
        foe_out[b.b.active] = 1.0
        if not waiting and hp[b.p.active] > 0:
            out[b.p.active] = 1.0
            pair[b.p.active * f + b.b.active] = 1.0
        x += out
        x += foe_out
        x += pair
        for m in mine + theirs:
            x += [1.0 if m.status else 0.0, 1.0 if m.status in ("slp", "frz") else 0.0]
        for m in (b.p.cur(), b.b.cur()):
            x += [m.stages[k] / 3.0 for k in STAGES]
            x += [1.0 if m.sub else 0.0, 1.0 if m.confused else 0.0, min(m.toxic or 0, 6) / 6.0,
                  1.0 if m.seeded else 0.0, 1.0 if m.yawn else 0.0, 1.0 if m.recharge else 0.0,
                  1.0 if m.choice else 0.0, 1.0 if m.taunt else 0.0, 1.0 if m.encore is not None else 0.0,
                  1.0 if m.item else 0.0]
        for side in (b.p, b.b):
            x += [1.0 if v else 0.0 for v in side.screens.values()]
            x += [min(3, int(v)) / 2.0 for v in side.hazards.values()]
            x += [1.0 if side.tailwind else 0.0, 1.0 if side.web else 0.0]
        x += [1.0 if b.weather == w else 0.0 for w in WEATHERS]
        x += [min(b.weather_turns or 0, 8) / 8.0, 1.0 if b.trick_room else 0.0]
        for m in theirs + mine:
            x.append(sum(m.pp.get(v.name, v.pp) for v in m.moves) / max(1, sum(v.pp for v in m.moves)))
        return x


def turns_to(share, hit):
    """How many hits of this share of a full bar take what is left, at most
    six."""
    return min(6, math.ceil(share / max(hit, NEVER)))


class RaceFeatures(Features):
    """The same row with the damage race spelled out: what each side's best
    hit does now, who is faster, and who answers whom at the HP left. It names
    no Pokemon, so a network taught on other bosses can read it."""

    def __init__(self, st, team, boss_keys):
        super().__init__(st, team, boss_keys)
        mine, theirs, speed = plteam.matchups(st, self.team, self.boss)
        held, first = fs.team_items(st, self.team), sorted({w for w, _a, _d in st["rows"]}, key=str)[0]
        speed = {k: fs.start_speed(st, k, first, held.get(k)) for k in speed}
        # Each member's best hit on each enemy and back, as shares of a full
        # bar, and whether the member is the faster of the two.
        self.hit = [[max([mine[(k, m)][j] for m in st["moves"][k] if (k, m) in mine] or [0.0])
                     for j in range(len(self.boss))] for k in self.team]
        self.taken = [[theirs[(e, k)] for e in self.boss] for k in self.team]
        self.first = [[1.0 if speed[k] > speed[e] else 0.0 for e in self.boss] for k in self.team]

    def __call__(self, b, waiting=False):
        x = super().__call__(b, waiting)
        room = bool(b.trick_room)
        mine, theirs, out, foe_out = b.p.mons, b.b.mons, b.p.active, b.b.active
        me, foe = mine[out], theirs[foe_out]
        front = [0.0] * RACE
        if not waiting and me.hp > 0 and foe.hp > 0:
            # The two in front of each other, at their stages and screens.
            give = fs.safe_attack(b, me, foe)[1] / foe.hp
            take = fs.safe_attack(b, foe, me)[1] / me.hp
            first = self.first[out][foe_out]
            lead = min(6, math.ceil(1 / max(take, NEVER))) - min(6, math.ceil(1 / max(give, NEVER)))
            front = [min(give, 1.5), min(take, 1.5), 1.0 if give >= 1 else 0.0, 1.0 if take >= 1 else 0.0,
                     1.0 if give >= 0.5 else 0.0, 1.0 if take >= 0.5 else 0.0, 1 - first if room else first,
                     max(-1.0, min(1.0, lead / 4))]
        x += front
        hp = [m.hp / m.maxhp if m.hp > 0 else 0.0 for m in mine]
        foe_hp = [m.hp / m.maxhp if m.hp > 0 else 0.0 for m in theirs]
        n = len(mine)
        # Each enemy left: my best and second-best answer to it, how many of
        # mine live through its best hit, and whether one of mine takes it out
        # at once.
        for j, left in enumerate(foe_hp):
            if left <= 0:
                x += [0.0, 0.0, 0.0, 0.0]
                continue
            best = second = -1.0
            live, at_once = 0, 0.0
            for i in range(n):
                if hp[i] <= 0:
                    continue
                need, last = turns_to(left, self.hit[i][j]), turns_to(hp[i], self.taken[i][j])
                v = (last - need + (0.5 if (self.first[i][j] > 0) != room else -0.5)) / 6
                if v > best:
                    best, second = v, best
                elif v > second:
                    second = v
                live += last > 1
                if need == 1:
                    at_once = 1.0
            x += [best, second, live / n, at_once]
        # Each of mine against the enemy out now: does it live through a hit
        # on the way in, and who wins from there.
        for i in range(n):
            if hp[i] <= 0 or foe_hp[foe_out] <= 0:
                x += [0.0, 0.0]
                continue
            need = turns_to(foe_hp[foe_out], self.hit[i][foe_out])
            last = turns_to(hp[i], self.taken[i][foe_out]) - (i != out)
            x += [1.0 if last >= 1 else 0.0, (last - need) / 6]
        return x


# ---- what a position is worth ----------------------------------------------------------------------

def squash(z):
    return 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))


def relu(a):
    return np.maximum(a, 0)


class OwnValue:
    """A small network for one fight, in numpy: two hidden layers, taught by
    Adam on how the search and its practice fights came out."""

    def __init__(self, inputs, h=64, h2=24, seed=0):
        r = np.random.default_rng(seed)
        self.w = [r.normal(0, 1 / np.sqrt(inputs), (inputs, h)).astype(np.float32), np.zeros(h, np.float32),
                  r.normal(0, 1 / np.sqrt(h), (h, h2)).astype(np.float32), np.zeros(h2, np.float32),
                  np.zeros(h2, np.float32), np.zeros(1, np.float32)]
        self.m, self.v, self.t = [np.zeros_like(w) for w in self.w], [np.zeros_like(w) for w in self.w], 0

    def one(self, x):
        a, b, c, d, e, f = self.w
        h = x @ a
        h += b
        np.maximum(h, 0, out=h)
        g = h @ c
        g += d
        np.maximum(g, 0, out=g)
        return squash(float(g @ e) + float(f[0]))

    def many(self, rows):
        a, b, c, d, e, f = self.w
        return 1 / (1 + np.exp(-(relu(relu(rows @ a + b) @ c + d) @ e + f)))

    def fit(self, rows, want, weight, epochs=4, batch=256, lr=2e-3, decay=1e-4, rng=None):
        """Teach it these positions' worths; the mean squared error of the
        last pass."""
        n, rng, err = len(rows), rng or np.random.default_rng(0), 0.0
        for _ in range(epochs):
            order, err = rng.permutation(n), 0.0
            for i in range(0, n, batch):
                j = order[i:i + batch]
                x, y, w = rows[j], want[j], weight[j]
                a, b, c, d, e, f = self.w
                h = relu(x @ a + b)
                g = relu(h @ c + d)
                q = 1 / (1 + np.exp(-(g @ e + f)))
                r = (q - y) * w / len(j)
                err += float(np.sum(w * (q - y) ** 2))
                dg = np.outer(r, e) * (g > 0)
                dh = (dg @ c.T) * (h > 0)
                self._step((x.T @ dh, dh.sum(0), h.T @ dg, dg.sum(0), g.T @ r, np.array([r.sum()], np.float32)),
                           lr, decay)
        return err / n

    def _step(self, grads, lr, decay):
        self.t += 1
        for k, g in enumerate(grads):
            self.m[k] = 0.9 * self.m[k] + 0.1 * g
            self.v[k] = 0.999 * self.v[k] + 0.001 * g * g
            step = self.m[k] / (1 - 0.9 ** self.t) / (np.sqrt(self.v[k] / (1 - 0.999 ** self.t)) + 1e-7)
            self.w[k] = (self.w[k] - lr * (step + decay * self.w[k])).astype(np.float32)


_SHARED = {}


def shared_weights(path=PLAYER):
    """The shared player's networks, each {layer: array}."""
    if path not in _SHARED:
        with np.load(path) as z:
            nets = sorted({k.split("/")[0] for k in z.files})
            _SHARED[path] = [{k.split("/")[1]: z[k] for k in z.files if k.startswith(n + "/")} for n in nets]
    return _SHARED[path]


class SharedValue:
    """The shared player at work in one fight: four networks taught on other
    bosses, averaged. Each judges every (mine, theirs) pair by the damage race
    between them, pools the pairs over each Pokemon, and those over each side,
    so it holds for any six and any boss."""

    def __init__(self, features, nets=None):
        self.nets = nets or shared_weights()
        self.hit, self.taken, self.first = (np.asarray(a, np.float32)
                                            for a in (features.hit, features.taken, features.first))
        self.n, self.f = len(features.team), len(features.boss)

    def _pieces(self, rows):
        """A RaceFeatures row cut into the parts that mean the same in every
        fight."""
        n, f, at, out = self.n, self.f, 0, {}
        rest = rows.shape[1] - RACE - 4 * f - 2 * n
        widths = [("hp", n), ("foe_hp", f), ("up", n), ("foe_up", f), ("out", n), ("foe_out", f), ("pair", n * f),
                  ("ill", 2 * n), ("foe_ill", 2 * f)]
        widths.append(("field", rest - f - n - sum(w for _k, w in widths)))
        for k, w in widths + [("foe_pp", f), ("pp", n), ("race", RACE)]:
            out[k] = rows[:, at:at + w]
            at += w
        return out

    def _inputs(self, rows):
        """(the pairs' numbers, which pairs are both up, the field's numbers,
        who of mine is up, who of theirs)."""
        g = self._pieces(rows)
        hp, foe_hp, up, foe_up = g["hp"], g["foe_hp"], g["up"], g["foe_up"]
        give = np.minimum(self.hit[None] / np.maximum(foe_hp[:, None, :], .02), 2.0)
        take = np.minimum(self.taken[None] / np.maximum(hp[:, :, None], .02), 2.0)
        need = np.minimum(6, np.ceil(1 / np.maximum(give, .02))) / 6
        last = np.minimum(6, np.ceil(1 / np.maximum(take, .02))) / 6
        room = g["field"][:, -1:][:, :, None] > 0
        first = np.where(room, 1 - self.first[None], np.broadcast_to(self.first[None], give.shape))
        own = [np.broadcast_to(a[:, :, None], give.shape)
               for a in (hp, g["out"], g["ill"][:, 0::2], g["ill"][:, 1::2], g["pp"])]
        foe = [np.broadcast_to(a[:, None, :], give.shape)
               for a in (foe_hp, g["foe_out"], g["foe_ill"][:, 0::2], g["foe_ill"][:, 1::2], g["foe_pp"])]
        pairs = np.stack([give, take, need, last, first, last - need + (first - .5) / 6,
                          (give >= 1).astype(np.float32), (take >= 1).astype(np.float32)] + own + foe,
                         -1).astype(np.float32)
        both = (up[:, :, None] * foe_up[:, None, :]).astype(np.float32)
        ups, foe_ups = up.sum(1, keepdims=True), foe_up.sum(1, keepdims=True)
        field = np.concatenate([g["field"], g["race"], ups / 6, foe_ups / 6, hp.sum(1, keepdims=True) / 6,
                                foe_hp.sum(1, keepdims=True) / 6, (ups - foe_ups) / 6], 1).astype(np.float32)
        return pairs, both, field, up, foe_up

    @staticmethod
    def _run(w, pairs, both, field, up, foe_up):
        def layer(x, k):
            return relu(x @ w[k + ".weight"].T + w[k + ".bias"])
        z = layer(layer(pairs, "a"), "b") * both[..., None]
        theirs = layer(np.concatenate([z.max(1), z.sum(1) / 6], -1), "c") * foe_up[..., None]
        mine = layer(np.concatenate([z.max(2), z.sum(2) / 6], -1), "d") * up[..., None]
        x = np.concatenate([theirs.sum(1) / 3, mine.sum(1) / 3, theirs.max(1), field], -1)
        return (layer(layer(x, "e"), "f") @ w["o.weight"].T + w["o.bias"])[:, 0]

    def logit(self, rows):
        t = self._inputs(rows.astype(np.float32))
        return sum(self._run(w, *t) for w in self.nets) / len(self.nets)

    def one(self, x):
        return float(1 / (1 + np.exp(-self.logit(x[None])[0])))

    def many(self, rows):
        return np.concatenate([1 / (1 + np.exp(-self.logit(rows[i:i + 4000]))) for i in range(0, len(rows), 4000)])


# ---- the graph's positions, kept small -------------------------------------------------------------

def share(b, parent):
    """Pokemon the turn left alone are the parent position's own objects, so
    a stored position holds only what changed."""
    if parent is not None:
        for side, was in ((b.p, parent.p), (b.b, parent.b)):
            for i, (m, q) in enumerate(zip(side.mons, was.mons)):
                if m is not q and m.__dict__ == q.__dict__:
                    side.mons[i] = q
    return b


_NAMES = {}


def _changed(d, was):
    """(names, values) of what differs from `was`, the names shared between
    all that differ in the same places."""
    names = tuple([k for k, v in d.items() if k not in was or (was[k] is not v and was[k] != v)])
    return _NAMES.setdefault(names, names), tuple([d[k] for k in names])


class Packed:
    """A stored position as what differs from the opening."""
    __slots__ = ("field", "p", "b")


class Packer:
    """Packs positions against the fight's opening and unpacks them. A graph
    kept through a whole practice takes over 3 GB unpacked."""

    def __init__(self, start):
        self.start = plplan.clone(start)
        self.field = {k: v for k, v in self.start.__dict__.items() if k not in ("p", "b")}

    @staticmethod
    def _side(side, was, seen):
        mons = []
        for m, q in zip(side.mons, was.mons):
            if id(m) not in seen:
                seen[id(m)] = _changed(m.__dict__, q.__dict__)
            mons.append(seen[id(m)])
        own, d = {k: v for k, v in side.__dict__.items() if k != "mons"}, was.__dict__
        return _changed(own, d), tuple([k for k in d if k not in side.__dict__]), tuple(mons)

    def pack(self, b, seen):
        """`seen` keeps the Pokemon already packed, which positions share."""
        c = Packed()
        c.field = _changed({k: v for k, v in b.__dict__.items() if k not in ("p", "b", "log")}, self.field)
        c.p, c.b = self._side(b.p, self.start.p, seen), self._side(b.b, self.start.b, seen)
        return c

    def unpack(self, c):
        b = fs.Battle.__new__(fs.Battle)
        b.__dict__.update(self.start.__dict__)
        b.__dict__.update(zip(*c.field))
        b.log = []
        b.dice = b.rng = None
        for name in ("p", "b"):
            was, (changed, gone, packed) = getattr(self.start, name), getattr(c, name)
            side = fs.Side.__new__(fs.Side)
            side.__dict__.update(was.__dict__)
            for k in gone:
                side.__dict__.pop(k, None)
            side.__dict__.update(zip(*changed))
            side.mons = []
            for q, diff in zip(was.mons, packed):
                m = fs.Mon.__new__(fs.Mon)
                m.__dict__.update(q.__dict__)
                m.__dict__.update(zip(*diff))
                side.mons.append(m)
            setattr(b, name, side)
        return b


class Node:
    """One position: its options, how often each was tried, what each is
    worth, the outcomes drawn for each, and what the position is worth."""
    __slots__ = ("b", "waiting", "acts", "tried", "q", "out", "n", "v", "v0", "x", "odds", "order", "prior", "keys")


# ---- replacements after a faint --------------------------------------------------------------------

def quick_replacement(b):
    """The bench Pokemon that trades best with the enemy out, for a
    replacement no one is asked about: both sides down at once, or a pivot
    inside a turn."""
    foe, best = b.b.cur(), None
    for i, m in enumerate(b.p.mons):
        if m.hp <= 0 or i == b.p.active:
            continue
        give, take = fs.safe_attack(b, m, foe)[1], fs.safe_attack(b, foe, m)[1]
        v = min(1.5, give / max(1, foe.hp)) - min(1.5, take / max(1, m.hp))
        if best is None or v > best[0]:
            best = (v, i)
    return best[1] if best else None


class replacing:
    """Who picks the player's next Pokemon while a turn runs
    (fightsim.player_replacement), put back afterwards."""

    def __init__(self, pick):
        self.pick = pick

    def __enter__(self):
        self.was, fs.player_replacement = fs.player_replacement, self.pick

    def __exit__(self, *_a):
        fs.player_replacement = self.was


# ---- the search ------------------------------------------------------------------------------------

class Search:
    """The graph for one fight and the looks taken through it. `value` says
    what a new position is worth (None: the HP left on each side), `features`
    turns positions into its rows, `hints` is what options did elsewhere and
    may be shared between searches of the same six. With `keep`, the graph is
    kept whole and can be packed (pack), as practice needs."""

    OPEN = 2             # options opened at once, and how fast more follow
    OPEN_MORE = 1.2

    def __init__(self, start, features, value=None, hints=None, seed=0, keep=False, extra=0):
        self.start, self.features, self.value = start, features, value
        self.hints = hints if hints is not None else {}
        self.rng = random.Random(seed)
        self.keep, self.extra = keep, extra
        self.nodes, self.turns, self.looks = {}, 0, 0
        self.packer = Packer(start) if keep else None
        self.loose = []          # kept positions not packed since they were made or last used
        # A fight with others behind it (plleague): what a loss is worth at
        # the least, what the damage done adds, and what winning is worth by
        # who is left standing, a bit for each member. None: the last fight.
        self.lost, self.hurt, self.onward = 0.0, PROGRESS, None
        self.explore, self.fresh = EXPLORE, FRESH

    def result(self, b):
        """What a finished fight is worth."""
        if not b.p.alive():
            return self.lost + self.hurt * (1 - plplan.foe_left(b))
        if self.onward is not None:
            return self.onward[sum(1 << i for i, m in enumerate(b.p.mons) if m.hp > 0)]
        return 1.0 - FAINT * sum(1 for m in b.p.mons if m.hp <= 0)

    def judge(self, x, b):
        """What a position nobody has looked into is worth."""
        if self.value is not None:
            return self.value.one(x)
        mine = sum(m.hp / m.maxhp for m in b.p.mons if m.hp > 0)
        theirs = sum(m.hp / m.maxhp for m in b.b.mons if m.hp > 0)
        return 0.15 + 0.7 * mine / (mine + theirs + 1e-9)

    def size(self):
        return len(self.nodes)

    def forget(self):
        """Drop the graph, keeping what was learned about the options."""
        self.nodes.clear()

    def key(self, b, waiting):
        """What tells this position from others in the graph. A graph of a
        million positions holds no whole keys but their hashes, taken of the
        written-out key because Python hashes -1 and -2 alike, and a stat
        stage can be either."""
        k = (plplan.merge_key(b), waiting)
        return hash(marshal.dumps(k, 2)) if self.keep else k

    def get(self, b, waiting, parent=None):
        """(this position's node, whether it is new)."""
        k = self.key(b, waiting)
        nd = self.nodes.get(k)
        if nd is not None:
            return nd, False
        nd = Node()
        nd.waiting, nd.acts, nd.n, nd.odds = waiting, None, 0, None
        x = np.array(self.features(b, waiting), np.float32)
        nd.v = nd.v0 = self.judge(x, b)
        self.store(nd, b, x, parent)
        self.nodes[k] = nd
        return self.nodes[k], True

    def store(self, nd, b, x, parent):
        """Put a new node's position and its row away."""
        nd.b, nd.x = share(b, parent), x
        if self.keep:
            self.loose.append(nd)

    def row(self, nd):
        """The row that stands for a node's position."""
        return nd.x

    def position(self, nd):
        """A node's position, whole."""
        if type(nd.b) is Packed:
            nd.b = self.packer.unpack(nd.b)
            self.loose.append(nd)
        return nd.b

    def pack(self):
        """Pack the kept positions made or used since the last time."""
        seen = {}
        for nd in self.loose:
            nd.b = self.packer.pack(nd.b, seen)
        self.loose = []

    def open(self, nd):
        """List a position's options, ranked by how they did elsewhere."""
        b = self.position(nd)
        nd.acts = ([("rep", i) for i, m in enumerate(b.p.mons) if m.hp > 0 and i != b.p.active] if nd.waiting
                   else plplan.options(b))
        k = len(nd.acts)
        nd.tried, nd.q, nd.out = [0] * k, [0.0] * k, [[] for _ in range(k)]
        nd.order, nd.prior, nd.keys = list(range(k)), [0.0] * k, None
        if k <= 2:
            return
        me = -1 if nd.waiting else b.p.active
        nd.keys = [(me, b.b.active, a[1].name if a[0] == "move" else a[1]) for a in nd.acts]
        for i, key in enumerate(nd.keys):
            h = self.hints.get(key)
            if h:
                nd.prior[i] = h[0] * h[1] / (h[1] + 4.0)
        nd.order.sort(key=lambda i: -nd.prior[i] - 0.004 * self.rng.random())

    def trainer_odds(self, nd, quick):
        """The trainer's exact choice odds here, worked out once a position
        is used often."""
        nd.odds = {} if nd.odds is None else nd.odds
        k = tuple(sorted(quick.items()))
        if k not in nd.odds:
            c = plplan.clone(self.position(nd))
            c.quick = quick
            nd.odds[k] = plplan.ai_distribution(c)
        return nd.odds[k]

    def draw(self, nd, i):
        """One new outcome of option i at the game's odds: (a node, whether
        new) or (a finished fight's worth, False)."""
        c, waiting = self.outcome(nd, i)
        if not waiting and (not c.p.alive() or not c.b.alive()):
            return self.result(c), False
        return self.get(c, waiting, self.position(nd))

    def outcome(self, nd, i):
        """(the battle after option i, played once at the game's odds, whether
        it waits for a replacement)."""
        a, parent = nd.acts[i], self.position(nd)
        c = plplan.clone(parent)
        self.turns += 1
        c.dice, c.rng = pl.RunDice(self.rng, luck="real"), self.rng
        if a[0] == "rep":
            fs.switch_in(c, c.p, a[1])
        else:
            quick = {m.key: fs.custap_fires(m, c) or (m.item == "Quick Claw" and self.rng.random() < 0.2)
                     for m in (c.p.cur(), c.b.cur())}
            if nd.n >= 12 or nd.odds:
                odds, r = self.trainer_odds(nd, dict(quick)), self.rng.random()
                theirs = odds[-1][0]
                for what, p in odds:
                    r -= p
                    if r < 0:
                        theirs = what
                        break
                fightai.record_last_move(c.p.cur())
                c.quick = quick
            else:
                c.quick = quick
                theirs = fightai.choose(c, c.b.cur(), c.p.cur())
            paused = []

            def pick(b):
                """A faint stops the turn there: the replacement is a choice
                of its own, so the position waits for it."""
                if b.p.cur().hp > 0 or (b.b.alive() and b.b.cur().hp <= 0):
                    return quick_replacement(b)
                bench = [j for j, m in enumerate(b.p.mons) if m.hp > 0 and j != b.p.active]
                if len(bench) > 1:
                    paused[:] = [plplan.clone(b)]
                return bench[0] if bench else None
            with replacing(pick):
                pl._turn(c, a, theirs)
            if paused and c.p.alive():
                c = paused[0]
                c.dice = c.rng = None
                return c, True
        c.dice = c.rng = None
        return c, False

    def pick(self, nd):
        """The option the next look follows: the best so far, plus a bonus
        for being tried less, among the best-ranked few."""
        k = len(nd.acts)
        if k == 1:
            return 0
        lg = math.log(nd.n + 2)
        explore = self.explore
        fresh, best, at = explore * math.sqrt(lg), -9.0, 0
        for i in nd.order[:min(k, self.OPEN + int(self.OPEN_MORE * math.sqrt(nd.n)))]:
            n = nd.tried[i]
            v = nd.q[i] + explore * math.sqrt(lg / n) + nd.prior[i] / (n + 1) if n else nd.v + nd.prior[i] + fresh
            if v > best:
                best, at = v, i
        return at

    def sim(self, root):
        """One look ahead, and what it found passed back up the way it came."""
        path, nd = [], root
        self.looks += 1
        while len(path) < DEPTH_CAP:
            if nd.acts is None:
                self.open(nd)
            i = self.pick(nd)
            outs = nd.out[i]
            path.append((nd, i))
            if len(outs) < (nd.tried[i] + 1) ** self.fresh:
                child, new = self.draw(nd, i)
                outs.append(child)
                if new:
                    break
            else:
                child = outs[self.rng.randrange(len(outs))]
            if not isinstance(child, Node):
                break
            nd = child
        for nd, i in reversed(path):
            outs, before = nd.out[i], nd.v
            nd.q[i] = DISCOUNT * sum(o.v if isinstance(o, Node) else o for o in outs) / len(outs)
            nd.tried[i] += 1
            nd.n += 1
            self.refresh(nd)
            if nd.keys:
                self._learn_hint(nd.keys[i], nd.q[i] - before)

    def refresh(self, nd):
        """A position's worth from its options': its most tried one's, mixed
        with the average of all while that one is still thinly tried."""
        tot = sum(nd.tried)
        j = max(range(len(nd.tried)), key=lambda i: nd.tried[i])
        mean = (nd.v0 + sum(n * q for n, q in zip(nd.tried, nd.q))) / (1 + tot)
        w = nd.tried[j] / (nd.tried[j] + 4.0)
        nd.v = w * nd.q[j] + (1 - w) * mean

    def _learn_hint(self, key, gain):
        """A running average of what this option gained over its position."""
        h = self.hints.get(key)
        if h is None:
            self.hints[key] = [gain, 1.0]
        else:
            h[1] = min(h[1] + 1, 60.0)
            h[0] += (gain - h[0]) / h[1]

    def choose(self, nd):
        """The option to play: the best, a thinly tried one marked down."""
        return max(range(len(nd.acts)),
                   key=lambda i: nd.q[i] - CAUTION / math.sqrt(nd.tried[i]) if nd.tried[i] else -9)

    def think(self, b, waiting, looks=LOOKS):
        """(the position's node, the option to play), after `looks` looks."""
        nd, _new = self.get(plplan.clone(b), waiting)
        if nd.acts is None:
            self.open(nd)
        if len(nd.acts) == 1:
            return nd, 0
        for _ in range(looks):
            self.sim(nd)
        return nd, self.choose(nd)


# ---- a real fight ----------------------------------------------------------------------------------

def opening(st, team, boss_keys, flags, lead):
    """The battle before its first turn, with no dice of its own."""
    b = plplan.make_battle(st, list(team), list(boss_keys), flags, lead)
    b.dice = b.rng = None
    return b


def play(search, start, seed, looks=LOOKS, luck="real", wander=0.0):
    """One fight on its own dice, the search choosing: {"won", "deaths",
    "turns", "worth", "faints" [(fainted, enemy out)], "visited" [(node,
    option)], "at" [(turn, luck so far)], "luck", "line" [(turn, Pokemon,
    choice)], "left" [each member's (HP, status, item, PP)]}. `luck` is the world's ("real" or "unlucky"), the search always
    reckoning at real odds. `wander` is how often practice plays some other
    option than its best, so that it learns about those too.

    "luck" is what the dice gave over what each option was worth beforehand;
    practice takes it out of how a fight ended before it learns from it."""
    rng = random.Random(seed)
    b = plplan.clone(start)
    b.dice, b.rng = pl.RunDice(rng, luck=luck), rng
    visited, at, line, faints = [], [], [], []
    luck_, due = 0.0, None

    def settle(waiting):
        """Luck so far, once an option's outcome is seen."""
        nonlocal luck_, due
        if due is not None:
            over = not b.p.alive() or not b.b.alive()
            luck_ += (search.result(b) if over else
                      search.judge(np.array(search.features(b, waiting), np.float32), b)) - due
            due = None

    def expect(nd, i):
        """What the option is worth before the dice, from outcomes drawn for
        this alone where practice asks for them."""
        nonlocal due
        got = [search.draw(nd, i)[0] for _ in range(search.extra)] if search.extra else nd.out[i]
        due = sum(o.v0 if isinstance(o, Node) else o for o in got) / len(got) if got else None

    def think(waiting):
        nd, i = search.think(b, waiting, looks)
        if wander and len(nd.acts) > 1 and search.rng.random() < wander:
            w = [n + 0.1 for n in nd.tried]
            i = search.rng.choices(range(len(w)), w)[0]
        visited.append((nd, i))
        at.append((b.turn, luck_))
        return nd, i

    def pick(b_):
        """The real fight's replacement after a faint: a choice like any
        other, unless there is only one or both sides are down."""
        bench = [i for i, m in enumerate(b_.p.mons) if m.hp > 0 and i != b_.p.active]
        if len(bench) <= 1:
            return bench[0] if bench else None
        if b_.p.cur().hp > 0 or (b_.b.alive() and b_.b.cur().hp <= 0):
            return quick_replacement(b_)
        dice, r = b_.dice, b_.rng
        settle(True)
        with replacing(plplan.plain_replacement):
            nd, i = think(True)
        b_.dice, b_.rng = dice, r
        line.append((b_.turn, b_.p.cur().species, "in comes " + b_.p.mons[nd.acts[i][1]].species))
        return nd.acts[i][1]

    while b.turn < TURN_CAP and b.p.alive() and b.b.alive():
        if len(search.nodes) > CROWDED and not search.keep:
            search.forget()
        nd, i = think(False)
        a = nd.acts[i]
        line.append((b.turn, b.p.cur().species, a[1].name if a[0] == "move" else "to " + b.p.mons[a[1]].species))
        expect(nd, i)
        up, foe = [m.hp > 0 for m in b.p.mons], b.b.cur().species
        with replacing(pick):
            plplan.real_turn(b, a, rng)
        faints += [(m.species, foe) for m, was in zip(b.p.mons, up) if was and m.hp <= 0]
        settle(False)
    won = b.p.alive() and not b.b.alive()
    return {"won": bool(won), "deaths": sum(1 for m in b.p.mons if m.hp <= 0), "turns": b.turn,
            "worth": search.result(b) if won or not b.p.alive() else search.lost + search.hurt * STALLED / PROGRESS,
            "faints": faints, "visited": visited, "at": at, "luck": luck_, "line": line,
            "left": [(m.hp, m.status, m.item, dict(m.pp)) for m in b.p.mons]}


@in_c
def read_one(search, start, seed, looks=LOOKS, luck="real"):
    """One fight of a reading: play's result without the graph's nodes."""
    return {k: v for k, v in play(search, start, seed, looks, luck).items() if k != "visited"}


def _lead(search, starts, looks):
    """Which of these openings, one for each lead, looks best after `looks`
    looks spread over them."""
    roots = [search.get(plplan.clone(b), False)[0] for b in starts]
    tried = [1] * len(roots)
    for _ in range(looks):
        lg = math.log(sum(tried) + 1)
        i = max(range(len(roots)), key=lambda i: roots[i].v + EXPLORE * math.sqrt(lg / tried[i]))
        search.sim(roots[i])
        tried[i] += 1
    return max(range(len(roots)), key=lambda i: roots[i].v - CAUTION / math.sqrt(tried[i]))


@in_c
def best_lead(search, starts, looks):
    """_lead, for a caller that plays the fight itself."""
    return _lead(search, starts, looks)


@in_c
def race_fight(search, starts, seed, looks):
    """(worth, won, faints, lead) of one fight led by whoever looks best."""
    lead = _lead(search, starts, looks)
    r = play(search, starts[lead], seed)
    return r["worth"], r["won"], r["deaths"], lead


def read(st, team, boss_keys, flags, lead, fights=100, value=None, features=None, hints=None, seed0=3000,
         looks=LOOKS, luck="real"):
    """[play's result for each of `fights` seeds from seed0]: a six read on
    dice it has not seen. With no `value` it is the shared player's reading."""
    plplan.reset()
    start = opening(st, team, boss_keys, flags, lead)
    if value is None:
        features = RaceFeatures(st, team, boss_keys)
        value = SharedValue(features)
    s = new_search(start, features, value, hints, seed=1)
    return [read_one(s, start, seed, looks, luck) for seed in range(seed0, seed0 + fights)]


def summary(rows):
    """{"fights", "won", "faints", "clean", "worth", "turns"} of a reading."""
    n = len(rows)
    return {"fights": n, "won": sum(r["won"] for r in rows) / n, "faints": sum(r["deaths"] for r in rows) / n,
            "clean": sum(r["won"] and not r["deaths"] for r in rows) / n,
            "worth": sum(r["worth"] for r in rows) / n, "turns": sum(r["turns"] for r in rows) / n}
