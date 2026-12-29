"""The line tester: the OxiDex's Battle tab (docs/oxide/line-tester.md).

Ian sets up a party, from the calculator's party or from a reading's box,
and plays a hand-made line turn by turn against a trainer on the readings'
own simulator and trainer AI. Each position shows both sides, the speeds,
the AI's odds for every move and switch, and the damage both ways; each
turn lists every chance check it makes, any of which he can pin, and an
overview of every way it can go, from the planner's own enumeration. Every
position is a node of a tree he can return to, and a line saves to a file
under ~/oxide-lines/ that reloads to the same tree.

    PYTHONPATH=. python3 -m tools.oxide.encounters.linetester --serve

runs it as the OxiDex server's worker: one JSON request a line on stdin, one
answer a line on stdout. It runs in a process of its own because the
simulator keeps state in its modules, and the tester wraps a few of its
functions there.

Nothing here edits the simulator, the trainer AI or the scorer. The tester
reads them through the interfaces they already have: plplan.ai_distribution
and quick_outcomes for the AI's odds, turn_outcomes' enumeration for the
overview, and dice of its own for play, which answer the same calls as the
planner's EnumDice. Its only reach into their modules is in this process:
a pass-through around perfectline's move functions that records which
Pokemon and move a chance check belongs to, so each check can be labelled,
and around the two replacement functions, so that Ian picks his own
Pokemon after a faint and can pin the trainer's.
"""
import argparse
import collections
import datetime
import functools
import hashlib
import json
import math
import os
import random
import re
import subprocess
import sys
import time
import traceback
import zlib

from ..balance import plthreads  # noqa: F401  (one numpy thread, before numpy loads)
from ..balance import data as bdata
from ..balance import fightai
from ..balance import fightsim as fs
from ..balance import perfectline as pl
from ..balance import plgoal3
from ..balance import plniche
from ..balance import plplan
from ..balance import plscore
from ..balance import plteam
from ..balance import pool as bpool
from . import calc_export
from . import calc_trainers
from . import helditems
from . import pokedex

# Where lines are kept, and the notes Ian leaves where the game did
# something else (OXIDE_LINES moves them, for the tests).
LINES = os.environ.get("OXIDE_LINES") or os.path.expanduser("~/oxide-lines")
READINGS = plgoal3.OUT
FORMAT = "oxide-line 1"
OVERVIEWS_KEPT = 24


class Refused(Exception):
    """A request the tester cannot serve, with the reason in words."""


# ---- which Pokemon and move a chance check belongs to ----------------------------------------
#
# Each wrapped function pushes a frame (phase, user, move, target) while it
# runs and changes nothing else, so a die cast inside it can say whose it
# is. The planner's dice never ask, so the wrappers cannot change what any
# enumeration or reading finds; a test checks that turn_outcomes gives the
# same positions with them as without.

_STACK = []
_INSTALLED = []            # (module, name, original), to take them out again


def _frame():
    return _STACK[-1] if _STACK else None


def _pusher(orig, phase, order):
    """A pass-through for orig that pushes (phase, user, move, target),
    reading them from its arguments in `order` ("amd": b, att, mv, dfn;
    "adm": b, att, dfn, mv)."""
    def wrapped(b, x, y, z, *rest, **kw):
        if order == "amd":
            _STACK.append((phase, x, y, z))
        else:
            _STACK.append((phase, x, z, y))
        try:
            return orig(b, x, y, z, *rest, **kw)
        finally:
            _STACK.pop()
    wrapped.__wrapped__ = orig
    return wrapped


def _status_pusher(orig):
    def wrapped(b, target, status):
        _STACK.append(("status", target, None, target))
        try:
            return orig(b, target, status)
        finally:
            _STACK.pop()
    wrapped.__wrapped__ = orig
    return wrapped


def _helps_pusher(orig):
    def wrapped(b, mon, kind, p):
        _STACK.append(("helps", mon, None, mon))
        try:
            return orig(b, mon, kind, p)
        finally:
            _STACK.pop()
    wrapped.__wrapped__ = orig
    return wrapped


def _phase_pusher(orig, phase):
    def wrapped(*a, **kw):
        _STACK.append((phase, None, None, None))
        try:
            return orig(*a, **kw)
        finally:
            _STACK.pop()
    wrapped.__wrapped__ = orig
    return wrapped


def _switch_pusher(orig):
    def wrapped(b, side, index, *a, **kw):
        mon = side.mons[index] if 0 <= index < len(side.mons) else None
        _STACK.append(("switch", mon, None, None))
        try:
            return orig(b, side, index, *a, **kw)
        finally:
            _STACK.pop()
    wrapped.__wrapped__ = orig
    return wrapped


# How deep the turn is inside a move of several hits (perfectline's
# multi_hit and beat_up). There the tester's dice offer no roll_grouped, so
# each hit asks for a roll of its own, as the game rolls each hit (Ian,
# 2026-10-21); the planner's dice, which enumerate the overview, keep their
# one roll a band, as turn_outcomes does.
_MULTI = [0]


def _multi_pusher(orig):
    inner = _pusher(orig, "move", "amd")

    def wrapped(*a, **kw):
        _MULTI[0] += 1
        try:
            return inner(*a, **kw)
        finally:
            _MULTI[0] -= 1
    wrapped.__wrapped__ = orig
    return wrapped


# The play in progress (Play), whose replacements Ian chooses; None while
# the planner's own enumeration runs, which then picks as it always does.
_PLAY = None


class NeedReplacement(Exception):
    """The turn reached a point where Ian sends in a Pokemon he has not
    chosen yet."""

    def __init__(self, key, options, why):
        super().__init__(key)
        self.key, self.options, self.why = key, options, why


def _player_replacement(orig):
    def wrapped(b):
        p = _PLAY
        if p is None or b is not p.battle:
            return orig(b)
        side = b.p
        options = [i for i, m in enumerate(side.mons) if m.alive() and i != side.active]
        if not options:
            return None
        key = f"replace|p#{p.replacements}"
        p.replacements += 1
        out = side.cur()
        why = f"after {out.species} faints" if not out.alive() else f"as {out.species}'s move switches it out"
        pin = p.pins.get(key)
        if isinstance(pin, int) and pin in options:
            idx, how = pin, "your choice"
        elif len(options) == 1:
            idx, how = options[0], "the only one left"
        elif p.likeliest:
            idx, how = options[0], "you choose when it happens"
        else:
            raise NeedReplacement(key, options, why)
        p.record({"key": key, "kind": "replacement", "side": "p", "who": out.key,
                  "label": f"Your Pokemon to send in {why}",
                  "options": [side.mons[i].species for i in options], "values": options,
                  "probs": None, "outcome": options.index(idx), "value": idx, "how": how})
        return idx
    wrapped.__wrapped__ = orig
    return wrapped


def _ai_replacement(orig):
    def wrapped(b, side, target, owner=None):
        idx = orig(b, side, target, owner)
        p = _PLAY
        if p is None or b is not p.battle or idx is None or side is not b.b:
            return idx
        options = [i for i, m in enumerate(side.mons) if m.alive() and i not in (side.active, side.active2)]
        if idx not in options:
            options.append(idx)
        key = f"replace|b#{p.ai_replacements}"
        p.ai_replacements += 1
        pin = p.pins.get(key)
        chosen, how = (pin, "pinned") if isinstance(pin, int) and pin in options else (idx, "the AI's pick")
        gone = side.cur()
        why = f"after {gone.species} faints" if not gone.alive() else f"as {gone.species}'s move switches it out"
        p.record({"key": key, "kind": "replacement", "side": "b", "who": gone.key,
                  "label": f"The trainer's Pokemon to send in {why} (the AI's pick is certain; a pin overrides it)",
                  "options": [side.mons[i].species for i in options], "values": options,
                  "probs": [1.0 if i == idx else 0.0 for i in options],
                  "outcome": options.index(chosen), "value": chosen, "how": how})
        return chosen
    wrapped.__wrapped__ = orig
    return wrapped


def install():
    """Put the pass-throughs in place, once per process."""
    if _INSTALLED:
        return
    plan = [(pl, "use_move", lambda f: _pusher(f, "move", "amd")),
            (pl, "attack", lambda f: _pusher(f, "move", "amd")),
            (pl, "status_move", lambda f: _pusher(f, "move", "amd")),
            (pl, "accuracy_hits", lambda f: _pusher(f, "accuracy", "adm")),
            (pl, "crash", lambda f: _pusher(f, "crash", "adm")),
            (pl, "rolled_hits", lambda f: _pusher(f, "hits", "adm")),
            (pl, "crit_hits", lambda f: _pusher(f, "crit", "adm")),
            (pl, "multi_hit", _multi_pusher),
            (pl, "beat_up", _multi_pusher),
            (pl, "_after_attack", lambda f: _pusher(f, "effects", "amd")),
            (fs, "hit_aftermath", lambda f: _pusher(f, "aftermath", "adm")),
            (fs, "end_of_turn", lambda f: _phase_pusher(f, "end")),
            (fs, "switch_in", _switch_pusher),
            (fs, "helps", _helps_pusher),
            (fs, "player_replacement", _player_replacement),
            (fightai, "replacement", _ai_replacement)]
    for mod, name, make in plan:
        orig = getattr(mod, name)
        setattr(mod, name, make(orig))
        _INSTALLED.append((mod, name, orig))
    # perfectline put its own give_status into fightsim, and fightsim's
    # accuracy check for a landing Future Sight is perfectline's: both are
    # wrapped where they are called from.
    give = _status_pusher(pl.give_status)
    _INSTALLED.append((pl, "give_status", pl.give_status))
    _INSTALLED.append((fs, "give_status", fs.give_status))
    pl.give_status = fs.give_status = give
    _INSTALLED.append((fs, "DICE_ACCURACY", fs.DICE_ACCURACY))
    fs.DICE_ACCURACY = pl.accuracy_hits


def uninstall():
    """Take the pass-throughs out again (a test compares with and without)."""
    while _INSTALLED:
        mod, name, orig = _INSTALLED.pop()
        setattr(mod, name, orig)


# ---- the label of a check -----------------------------------------------------------------------

STATUS_WORDS = {"slp": "asleep", "par": "paralysed", "psn": "poisoned", "tox": "badly poisoned",
                "brn": "burned", "frz": "frozen"}
YES_NO = {
    "crit": ("critical hit", ("no critical hit", "critical hit")),
    "paralysis": ("fully paralysed", ("moves", "fully paralysed")),
    "confusion": ("hurts itself in confusion", ("acts", "hurts itself")),
    "love": ("immobilised by love", ("acts", "immobilised")),
    "flinch": ("the target flinches", ("no flinch", "flinches")),
    "kingsrock": ("King's Rock flinch", ("no flinch", "flinches")),
    "statdrop": ("its stat drop", ("no drop", "drops")),
    "statup": ("its stat rise", ("no rise", "rises")),
    "status": ("its added effect", ("no added effect", "the effect lands")),
    "confusehit": ("confuses the target", ("not confused", "confused")),
    "focusband": ("the Focus Band holds", ("does not hold", "holds")),
    "ohko": ("knocks out in one hit", ("fails", "knocks out")),
    "shedskin": ("Shed Skin cures it", ("not cured", "cured")),
    "cursedbody": ("Cursed Body disables the move", ("no", "disables")),
}


def _name(mon):
    return mon.species if mon is not None else "?"


def _owner(mon):
    return "Your" if mon is not None and mon.side == "p" else "The trainer's"


def _subject(frame, b=None):
    """(who key, what, phase, words) for the innermost frame: the key's
    parts from that frame, and the words from the move the check belongs to
    where one is running, naming the Pokemon it falls on when that is
    another (Sleep Powder's sleep on its target, Taunt's length on the
    taunted)."""
    if frame is None:
        return "field", "turn", "turn", "This turn"
    phase, user, mv, target = frame
    who = user.key if user is not None else "field"
    what = mv.name if mv is not None else phase
    if user is None:
        words = {"end": "End of turn", "turn": "This turn"}.get(phase, phase)
    elif phase == "switch":
        words = f"{_owner(user)} {user.species} coming in"
    elif mv is not None:
        words = f"{_owner(user)} {user.species}'s {mv.name}"
    else:
        outer = next((f for f in reversed(_STACK) if f[1] is not None and f[2] is not None), None)
        if outer is not None and outer[1] is not user:
            words = f"{_owner(outer[1])} {outer[1].species}'s {outer[2].name} on {_owner(user).lower()} {user.species}"
        elif outer is not None:
            words = f"{_owner(user)} {user.species}'s {outer[2].name}"
        else:
            words = f"{_owner(user)} {user.species}"
    return who, what, phase, words


def _victim(frame, side):
    """The Pokemon a duration or a roll of `side` falls on: the frame's
    target or user of that side, else that side's active Pokemon."""
    if frame is not None:
        _ph, user, _mv, target = frame
        for m in (target, user):
            if m is not None and m.side == side:
                return m
    return None


class Keys:
    """Each check's key: who, which move, which part of it, which call, and
    its count among checks alike this turn, so a pin finds its check again
    after the list is rebuilt, and is dropped once no check has its key."""

    def __init__(self):
        self.counts = {}

    def key(self, method, kind):
        who, what, phase, words = _subject(_frame())
        sig = f"{who}|{what}|{phase}|{method}:{kind or ''}"
        n = self.counts.get(sig, 0)
        self.counts[sig] = n + 1
        return f"{sig}#{n}", words


def binary_label(words, method, kind, frame):
    """(question, the two options' words) for a yes-or-no check."""
    phase = frame[0] if frame else "turn"
    if phase == "accuracy":
        return f"{words} hits", ("hits", "misses")
    if kind in YES_NO:
        q, opts = YES_NO[kind]
        if phase == "aftermath" and frame is not None and frame[3] is not None:
            return f"{_owner(frame[3])} {frame[3].species}'s {frame[3].ability or 'ability'} on {words}: {q}", opts
        return f"{words}: {q}", opts
    if method == "thaws":
        return f"{words} thaws out", ("stays frozen", "thaws")
    if method == "tie":
        return "Speed tie: who moves first", ("the trainer", "you")
    if kind is None and frame is not None and frame[2] is not None and frame[2].effect == "ONE_HIT_KO":
        return f"{words}: knocks out in one hit", ("fails", "knocks out")
    return f"{words}: {kind or 'a chance'}", ("no", "yes")


# ---- the tester's dice -----------------------------------------------------------------------------

def roll_groups(dmg, hp):
    """EnumDice.roll_grouped's grouping, as it groups: the rolls that knock
    out, then at most ROLL_BANDS bands of like damage among the rest."""
    groups = []
    kills = [r for r in range(16) if dmg[r] >= hp]
    if kills:
        groups.append(kills)
    rest = [r for r in range(16) if dmg[r] < hp]
    values = sorted({dmg[r] for r in rest})
    if len(values) <= plplan.ROLL_BANDS:
        groups += [[r for r in rest if dmg[r] == v] for v in values]
    else:
        n = len(rest)
        cuts = [round(n * k / plplan.ROLL_BANDS) for k in range(plplan.ROLL_BANDS + 1)]
        groups += [rest[cuts[k]:cuts[k + 1]] for k in range(plplan.ROLL_BANDS) if cuts[k + 1] > cuts[k]]
    return groups


def _roll_info(frame, side_hp, dmg, method):
    """What a damage roll's options show: each roll's damage and the HP it
    leaves, against whom."""
    phase = frame[0] if frame else "turn"
    if frame is None:
        victim = None
    elif phase == "crash":
        victim = frame[1]
    else:
        victim = frame[3]
    hp = side_hp if side_hp is not None else (victim.hp if victim is not None else None)
    maxhp = victim.maxhp if victim is not None else None
    return {"dmg": dmg, "hp": hp, "maxhp": maxhp, "victim": victim.side if victim is not None else None,
            "victim_name": _name(victim) if victim is not None else None}


class TesterDice:
    """Dice for play: the same calls as the planner's EnumDice, each made a
    check with its real odds; a pinned check takes its pin and the rest are
    drawn at their odds from `draw`, or, for the list shown before a turn is
    played, take their likeliest outcome. Every roll is exact: where
    perfectline hands over the damage of each roll (roll_grouped), the one
    drawn or pinned is played, never a band's stand-in."""
    mode = "run"
    luck = "real"
    one_crit = False

    def __init__(self, play, rng):
        self.play = play
        self.rng = rng
        self.crit_used = False

    def _choose(self, method, kind, probs, options, label, extra=None):
        p = self.play
        key, _words = p.keys.key(method, kind)
        pin = p.pins.get(key)
        if pin is None:
            pin = p.pins.get(key.rsplit("#", 1)[0] + "#*")     # a pin on every check alike: each hit's roll
        how = None
        if isinstance(pin, int) and 0 <= pin < len(probs) and probs[pin] > 0:
            o, how = pin, "pinned"
        else:
            if pin is not None:
                p.dropped.append({"key": key, "label": label, "why": "the pinned outcome cannot happen here"})
            o, how = (_likeliest(probs), "likeliest") if p.likeliest else (_draw(p.draw, probs), "drawn")
        who, what, phase, _w = _subject(_frame())
        rec = {"key": key, "kind": kind or method, "method": method, "label": label, "who": who,
               "options": list(options), "probs": list(probs), "outcome": o, "how": how,
               "multi": _MULTI[0] > 0}
        if extra:
            rec.update(extra)
        p.record(rec)
        return o

    def _yes(self, p, method, kind):
        if p <= 0:
            return False
        if p >= 1:
            return True
        frame = _frame()
        _who, _what, _phase, words = _subject(frame)
        if method == "thaws":
            words = f"{_owner(frame[1] if frame else None)} {_name(frame[1] if frame else None)}" if frame else words
        q, opts = binary_label(words, method, kind, frame)
        return self._choose(method, kind, (1 - p, p), opts, q) == 1

    def bad(self, kind, p):
        return self._yes(p, "bad", kind)

    def good(self, p, kind=None):
        return self._yes(p, "good", kind)

    def lands_on_player(self, kind, p):
        return self._yes(p, "lands", kind)

    def roll(self, top):
        """A roll asked for alone: each hit's of a move of several hits
        (its damage the hit's share of the row), Struggle's, or any other."""
        frame = _frame()
        who, what, phase, words = _subject(frame)
        hit = self.play.keys.counts.get(f"{who}|{what}|{phase}|roll:", 0) if _MULTI[0] else None
        dmg = [None] * 16
        if frame is not None and frame[2] is not None and frame[1] is not None and frame[3] is not None:
            att, mv, dfn = frame[1], frame[2], frame[3]
            b = self.play.battle
            try:
                if mv.effect == "STRUGGLE":
                    dmg = [pl.struggle_damage(att, dfn, 85 + r, b.wonder_room) for r in range(16)]
                elif hit is not None:
                    weights, whole = fs.hit_weights(att, mv, hit + 1)
                    dmg = [pl.damage_of(b, att, dfn, mv, False, top=False, roll=r, share=(weights[hit], whole))
                           for r in range(16)]
                else:
                    dmg = [b.damage(att, dfn, mv, roll=r) for r in range(16)]
            except Exception:
                dmg = [None] * 16
        info = _roll_info(frame, None, dmg, "roll")
        what_roll = f"hit {hit + 1}'s damage roll" if hit is not None else "damage roll"
        return self._choose("roll", None, (1 / 16,) * 16, [f"roll {r + 1}" for r in range(16)],
                            f"{words}: {what_roll}", {"rolls": info})

    @property
    def roll_grouped(self):
        """Inside a move of several hits, none: perfectline then asks each
        hit for its own roll (roll). Anywhere else the method below."""
        return None if _MULTI[0] else self._roll_grouped

    def _roll_grouped(self, damage, hp):
        dmg = [damage(r) for r in range(16)]
        groups = roll_groups(dmg, hp)
        if len(groups) == 1:
            g = groups[0]
            return g[len(g) // 2]           # every roll alike: no check, as EnumDice makes none
        frame = _frame()
        _who, _what, phase, words = _subject(frame)
        info = _roll_info(frame, hp, dmg, "roll_grouped")
        info["groups"] = groups
        what = "crash damage roll" if phase == "crash" else "damage roll"
        return self._choose("roll", None, (1 / 16,) * 16, [f"roll {r + 1}" for r in range(16)],
                            f"{words}: {what}", {"rolls": info})

    def pick_weighted(self, items, weights):
        tot = sum(weights)
        frame = _frame()
        _who, _what, phase, words = _subject(frame)
        mv = frame[2] if frame else None
        if phase == "hits":
            q = f"{words}: number of hits"
            opts = [f"{h} hits" for h in items]
        elif mv is not None and mv.name == "Magnitude":
            q, opts = f"{words}: its power", [f"power {x}" for x in items]
        elif mv is not None and mv.name == "Present":
            q, opts = f"{words}: its power", ["heals" if not x else f"power {x}" for x in items]
        elif mv is not None and mv.effect == "FICKLE_BEAM":
            q, opts = f"{words}: goes all out", [str(x) for x in items]
        else:
            q, opts = f"{words}: a pick", [str(x) for x in items]
        o = self._choose("pick", None, tuple(w / tot for w in weights), opts, q)
        return items[o]

    def crit_count(self, n, p):
        if p >= 1:
            return n
        _who, _what, _phase, words = _subject(_frame())
        probs = tuple(math.comb(n, k) * p ** k * (1 - p) ** (n - k) for k in range(n + 1))
        return self._choose("crits", None, probs, [f"{k} of {n}" for k in range(n + 1)],
                            f"{words}: critical hits")

    def _length(self, side, method, first, n, what):
        frame = _frame()
        mon = _victim(frame, side)
        if mon is None:
            b = self.play.battle
            mon = (b.p if side == "p" else b.b).cur()
        _who, _what, _phase, words = _subject(frame)
        # Named once: "it" where the words already name the Pokemon, as the
        # move's user or as the one it falls on.
        whose = f"{_owner(mon).lower()} {mon.species}"
        named = words.startswith(f"{_owner(mon)} {mon.species}") or words.endswith(f"on {whose}")
        label = f"{words}: {what.format('it' if named else whose)}"
        probs = (1 / n,) * n
        opts = [f"{first + i}" for i in range(n)]
        return first + self._choose(method, None, probs, opts, label, {"subject": mon.key})

    def sleep(self, side):
        return self._length(side, "sleep", 1, 4, "how long {} sleeps (the counter fightsim keeps)")

    def confusion(self, side):
        return self._length(side, "confusion", 2, 4, "how long {} stays confused (the counter fightsim keeps)")

    def taunt(self, side):
        return self._length(side, "taunt", 3, 3, "how long the Taunt on {} lasts")

    def bind(self, side):
        return self._length(side, "bind", 3, 4, "how long {} stays bound")

    def outrage(self, side):
        return self._length(side, "outrage", 2, 2, "how long {} stays locked into its move")

    def thaws(self, mon):
        _STACK.append(("thaw", mon, None, mon))
        try:
            return self._yes(0.2, "thaws", None)
        finally:
            _STACK.pop()

    def tie_player_first(self):
        return self._yes(0.5, "tie", None)

    def choice(self, kind, n):
        if n <= 1:
            return 0
        frame = _frame()
        _who, _what, _phase, words = _subject(frame)
        opts = [f"{i + 1}" for i in range(n)]
        what = f"{kind} ({n} ways)"
        if kind == "tri" and n == 3:
            opts, what = ["freeze", "paralysis", "burn"], "which status"
        elif kind == "tie" and n == 2:
            # fightsim.coin: the order of two Pokemon of equal Speed at the
            # turn's end (or another even coin the battle tosses).
            opts, what = ["one way", "the other way"], "a coin between two equally fast Pokemon"
        elif kind in ("moody", "harvest", "trace"):
            b = self.play.battle
            ability = {"moody": "Moody", "harvest": "Harvest", "trace": "Trace"}[kind]
            mon = next((m for m in (b.p.cur(), b.b.cur()) if m.ability == ability), None)
            if mon is not None:
                words = f"{_owner(mon)} {mon.species}'s {ability}"
        return self._choose("choice", kind, (1 / n,) * n, opts, f"{words}: {what}")

    def confusion_roll(self):
        frame = _frame()
        mon = frame[1] if frame else None
        dmg = [pl.confusion_damage(mon, 85 + r) for r in range(16)] if mon is not None else [None] * 16
        info = {"dmg": dmg, "hp": mon.hp if mon else None, "maxhp": mon.maxhp if mon else None,
                "victim": mon.side if mon else None, "victim_name": _name(mon)}
        _who, _what, _phase, words = _subject(frame)
        return 85 + self._choose("confusion roll", None, (1 / 16,) * 16, [f"roll {r + 1}" for r in range(16)],
                                 f"{words}: the damage roll of its hit on itself in confusion", {"rolls": info})


def _draw(rng, probs):
    x = rng.random()
    acc = 0.0
    last = 0
    for i, p in enumerate(probs):
        if p <= 0:
            continue
        last = i
        acc += p
        if x < acc:
            return i
    return last


def _likeliest(probs):
    best = max(probs)
    # The middle of equal odds, as a band's stand-in is its middle roll.
    ties = [i for i, p in enumerate(probs) if p >= best - 1e-12]
    return ties[len(ties) // 2] if len(ties) > 2 else ties[0]


class LabelledEnumDice(plplan.EnumDice):
    """The planner's enumerating dice, unchanged in what they decide, with
    each event keyed as the tester's dice key their checks, so an outcome of
    the overview can be followed by pinning the checks that define it."""

    def __init__(self, script, rng, battle):
        super().__init__(script, rng)
        self.keys = Keys()
        self.notes = []
        self.battle = battle

    def _note(self, method, kind, extra=None, event=True):
        key, words = self.keys.key(method, kind)
        rec = {"key": key, "method": method, "kind": kind or method, "event": len(self.events) if event else None,
               "multi": _MULTI[0] > 0}
        if extra:
            rec.update(extra)
        self.notes.append(rec)
        return rec

    def bad(self, kind, p):
        if 0 < p < 1:
            self._note("bad", kind)
        return super().bad(kind, p)

    def good(self, p, kind=None):
        if 0 < p < 1:
            self._note("good", kind)
        return super().good(p, kind)

    def lands_on_player(self, kind, p):
        if 0 < p < 1:
            self._note("lands", kind)
        return super().lands_on_player(kind, p)

    def roll(self, top):
        self._note("roll", None)
        return super().roll(top)

    def roll_grouped(self, damage, hp):
        dmg = [damage(r) for r in range(16)]
        groups = roll_groups(dmg, hp)
        if len(groups) == 1:
            g = groups[0]
        else:
            frame = _frame()
            rec = self._note("roll", None, {"rolls": dict(_roll_info(frame, hp, dmg, "roll_grouped"),
                                                         groups=groups)})
            g = groups[self._ev(tuple(len(x) / 16 for x in groups))]
            rec["group"] = groups.index(g)
        return g[len(g) // 2]

    def pick_weighted(self, items, weights):
        self._note("pick", None)
        return super().pick_weighted(items, weights)

    def crit_count(self, n, p):
        if p < 1:
            self._note("crits", None)
        return super().crit_count(n, p)

    def sleep(self, side):
        self._note("sleep", None)
        return super().sleep(side)

    def confusion(self, side):
        self._note("confusion", None)
        return super().confusion(side)

    def taunt(self, side):
        self._note("taunt", None)
        return super().taunt(side)

    def bind(self, side):
        self._note("bind", None)
        return super().bind(side)

    def outrage(self, side):
        self._note("outrage", None)
        return super().outrage(side)

    def thaws(self, mon):
        _STACK.append(("thaw", mon, None, mon))
        try:
            self._note("thaws", None)
            return super().thaws(mon)
        finally:
            _STACK.pop()

    def tie_player_first(self):
        self._note("tie", None)
        return super().tie_player_first()

    def choice(self, kind, n):
        if n > 1:
            self._note("choice", kind)
        return super().choice(kind, n)

    def confusion_roll(self):
        self._note("confusion roll", None)
        return super().confusion_roll()


# ---- one turn, played ---------------------------------------------------------------------------------

class Play:
    """One turn being played: its pins, its dice and the checks it made."""

    def __init__(self, battle, pins, draw, likeliest):
        self.battle = battle
        self.pins = dict(pins or {})
        self.draw = draw
        self.likeliest = likeliest
        self.keys = Keys()
        self.checks = []
        self.dropped = []
        self.replacements = 0
        self.ai_replacements = 0

    def record(self, rec):
        rec["n"] = len(self.checks)
        self.checks.append(rec)


def action_label(b, a, side="p"):
    if a[0] == "move":
        return a[1].name
    if a[0] == "switch":
        mons = (b.p if side == "p" else b.b).mons
        return "switch to " + mons[a[1]].species
    return str(a[1])


def ai_label(b, a):
    return action_label(b, a, "b")


def resolve_action(b, action):
    """The player's action as perfectline's turn takes it, from the page's
    ["move", name] or ["switch", party index]."""
    me = b.p.cur()
    kind, what = action[0], action[1]
    if kind == "move":
        if what == "Struggle":
            return "move", fs.move("Struggle")
        for m in me.moves:
            if m.name == what:
                return "move", m
        forced = fightai.forced_choice(me)
        if forced is not None and forced[1].name == what:
            return forced
        raise Refused(f"{me.species} has no move {what}")
    if kind == "switch":
        idx = int(what)
        if not 0 <= idx < len(b.p.mons) or idx == b.p.active or not b.p.mons[idx].alive():
            raise Refused("that Pokemon cannot come in")
        if fs.trapped(b, me):
            raise Refused(f"{me.species} is trapped and cannot switch")
        return "switch", idx
    raise Refused(f"unknown action {action}")


def run_turn(parent, action, pins, seed, likeliest=False):
    """Play one turn from `parent` (a battle, left as it is): the Quick Claw
    rolls and the trainer's choice first, settled as the turn begins and
    pinned or drawn like any other check, then perfectline's turn on the
    tester's dice. (battle after, the Play), or NeedReplacement raised with
    the Play so far kept on the exception (.play)."""
    global _PLAY
    draw = random.Random(seed)
    c = plplan.clone(parent)
    play = Play(c, pins, draw, likeliest)
    a = resolve_action(c, action)
    quick = {}
    for m in (c.p.cur(), c.b.cur()):
        if fs.custap_fires(m, c):
            quick[m.key] = True
        elif m.item == "Quick Claw":
            key = f"quick|{m.key}#0"
            probs = (0.8, 0.2)
            pin = play.pins.get(key)
            if isinstance(pin, int) and pin in (0, 1):
                o, how = pin, "pinned"
            else:
                o, how = (0, "likeliest") if likeliest else (_draw(draw, probs), "drawn")
            play.record({"key": key, "kind": "quickclaw", "method": "quick", "who": m.key,
                         "label": f"{_owner(m)} {m.species}'s Quick Claw fires",
                         "options": ["no", "fires"], "probs": list(probs), "outcome": o, "how": how})
            quick[m.key] = o == 1
        else:
            quick[m.key] = False
    c.quick = quick
    dist = plplan.ai_distribution(c)
    labels = [ai_label(c, x) for x, _p in dist]
    probs = [p for _x, p in dist]
    pin = play.pins.get("ai|choice#0")
    if isinstance(pin, str) and pin in labels:
        o, how = labels.index(pin), "pinned"
    else:
        if pin is not None:
            play.dropped.append({"key": "ai|choice#0", "label": "The trainer's choice",
                                 "why": f"{pin} is not among its choices here"})
        o, how = (0, "likeliest") if likeliest else (_draw(draw, probs), "drawn")
    if len(dist) > 1 or pin is not None:
        play.record({"key": "ai|choice#0", "kind": "ai", "method": "ai", "who": c.b.cur().key,
                     "label": f"The trainer's {c.b.cur().species} chooses", "options": labels,
                     "probs": probs, "outcome": o, "value": labels[o], "how": how})
    aa = dist[o][0]
    c.dice = TesterDice(play, random.Random(_mix(seed, "turn")))
    c.rng = c.dice.rng
    _PLAY = play
    try:
        pl._turn(c, a, aa)
    except NeedReplacement as exc:
        exc.play = play
        raise
    finally:
        _PLAY = None
        c.dice = c.rng = None
    for key, pin in play.pins.items():
        if key.startswith("replace|") or key == "ai|choice#0" or key.startswith("quick|"):
            continue
        if key.endswith("#*"):
            if not any(ch["key"].startswith(key[:-1]) for ch in play.checks):
                play.dropped.append({"key": key, "label": key, "why": "no such check this turn"})
            continue
        if not any(ch["key"] == key for ch in play.checks) and not any(d["key"] == key for d in play.dropped):
            play.dropped.append({"key": key, "label": key, "why": "no such check this turn"})
    return c, play


def _mix(*parts):
    return zlib.crc32(":".join(str(x) for x in parts).encode())


# ---- the overview: the planner's own enumeration, every outcome kept with its checks ----------

def enumerate_turn(c0, a, aa, key):
    """turn_outcomes, as the planner runs it, keeping each merged outcome's
    members and what their dice decided: [{"c": position, "p": probability,
    "merge": merge key, "members": [(position, probability, dice)]}], in
    turn_outcomes' own order, its positions the ones it returns."""
    raw, stack = [], [()]
    while stack and len(raw) < plplan.BRANCH_CAP:
        script = stack.pop()
        c = plplan.clone(c0)
        d = LabelledEnumDice(script, random.Random(plplan._mix(key, len(raw))), c)
        c.dice, c.rng = d, d.rng
        pl._turn(c, a, aa)
        prob = 1.0
        for probs, o in zip(d.events, d.picked):
            prob *= probs[o]
        raw.append((c, prob, d))
        for i in range(len(script), len(d.events)):
            for o in range(1, len(d.events[i])):
                if d.events[i][o] > 0:
                    stack.append(script + (0,) * (i - len(script)) + (o,))
    total = sum(p for _c, p, _d in raw)
    merged = {}
    for c, p, d in raw:
        k = plplan.merge_key(c)
        if k in merged:
            rep, q, members = merged[k]
            merged[k] = ((rep if q >= p else (c, d)), q + p, members + [(c, p, d)])
        else:
            merged[k] = ((c, d), p, [(c, p, d)])
    return [{"c": rep[0], "dice": rep[1], "p": q / total, "merge": k, "members": members}
            for k, (rep, q, members) in merged.items()]


# ---- building a fight --------------------------------------------------------------------------------

class _BranchTrainers:
    """While a fight is prepared, the trainers' files from another branch:
    data.oxide_trainers answers with those trainers rebuilt from the branch's
    files, and plscore.with_genders reads the branch's file for them. Taken
    out again as soon as the fight is prepared. `team` is the Test Trainer's,
    which every one of them then fields."""

    def __init__(self, branch, stems, team=None):
        self.branch, self.stems, self.team = branch, stems, team

    def __enter__(self):
        root = bdata.ROOT
        files = {}
        for stem in self.stems:
            try:
                files[stem] = self.team or calc_trainers.branch_file(root, self.branch, stem)
            except ValueError as exc:
                raise Refused(str(exc))
        base = bdata.oxide_trainers()
        out = dict(base)
        for tr_id, t in base.items():
            if t["stem"] in files:
                party = calc_trainers.build_trainer(root, t["stem"], files[t["stem"]])
                out[tr_id] = dict(t, ai=party[0][1].get("ai") if party else t["ai"],
                                  party=[bdata._mon(sp, s) for sp, s in party])
        self.saved = (bdata.oxide_trainers, plscore.with_genders)
        orig_genders = plscore.with_genders
        bdata.oxide_trainers = lambda root=bdata.ROOT: out
        plscore.with_genders = lambda t, tr=None: orig_genders(t, tr if tr is not None else files.get(t["stem"]))
        return files

    def __exit__(self, *exc):
        bdata.oxide_trainers, plscore.with_genders = self.saved
        return False


def fight_trainers(key):
    """The trainer records a fight key names, in variant order."""
    kind, k = plscore.parse_fight(key)
    if kind == "story":
        fight = next((x for x in bdata.fights()["fights"] if x["key"] == k), None)
        if fight is None:
            raise Refused(f"no story fight {k}")
        return fight, bdata.fight_trainers("oxide", fight)
    t = bdata.oxide_trainers().get(k)
    if t is None:
        raise Refused(f"no trainer {k}")
    return None, [t]


def test_team(branch):
    """The Test Trainer's team as a battle that asks for it starts with it,
    or None. The line keeps it, so an edit made later does not change a
    battle already played."""
    if branch != calc_trainers.TEST_BRANCH:
        return None
    team = calc_trainers.branch_file(bdata.ROOT, branch, None)
    if team.get("double_battle"):
        raise Refused("the Test Trainer's team is set to a double battle, and the Battle tab plays singles only")
    return team


def prepare_fight(key, records, branch=None, team=None):
    """plscore.prepare for this party, the trainers' files read from
    `branch` when one is named."""
    if not branch:
        return plscore.prepare(plscore.parse_fight(key), given_side=records)
    fight, trainers = fight_trainers(key)
    with _BranchTrainers(branch, [t["stem"] for t in trainers], team):
        return plscore.prepare(plscore.parse_fight(key), given_side=records)


def fight_of_trainer(tr_id):
    """(fight key, variant) for a trainer by id: its story fight, as the
    variant it is, else the trainer alone."""
    for fight in bdata.fights()["fights"]:
        if tr_id in fight["tr_ids"]:
            ts = bdata.fight_trainers("oxide", fight)
            for i, t in enumerate(ts):
                if t["tr_id"] == tr_id:
                    return fight["key"], i
    if tr_id not in bdata.oxide_trainers():
        raise Refused(f"no trainer with id {tr_id}")
    return f"tr:{tr_id}", 0


def fight_label(key):
    try:
        return plscore.fight_label(plscore.parse_fight(key))
    except Exception:
        return key


def build(setup):
    """The battle a setup describes: (st, team keys, boss keys, flags, root
    battle, the fight's split)."""
    records = setup["records"]
    if not 1 <= len(records) <= 6:
        raise Refused("a party is one to six Pokemon")
    if setup.get("held") is not None:
        # What each really holds, for the rows only an item can change (fightsim.player_row_item).
        records = [dict(r, holds=it) for r, it in zip(records, setup["held"])]
    prep = prepare_fight(setup["fight"], records, setup.get("branch"), setup.get("test_team"))
    if prep is None or prep.get("doubles"):
        raise Refused("this is a double or tag battle, which version 1 leaves out")
    st = prep["st"]
    st["item_stock"] = unspent(fs.player_items(prep["split"]), prep["split"], setup.get("spent") or [])
    v = setup.get("variant") or 0
    if not 0 <= v < len(prep["variants"]):
        raise Refused(f"the fight has no variant {v}")
    boss_keys, flags, _s = prep["variants"][v]
    team = [f"p{i}" for i in range(len(records))]
    for k, mv in zip(team, setup["moves"]):
        if mv:
            st["moves"][k] = list(mv)[:4]
    if setup.get("held") is not None:
        st["held"] = {k: it or None for k, it in zip(team, setup["held"])}
    lead = setup.get("lead") or 0
    b = plplan.make_battle(st, team, boss_keys, flags, lead)
    b.dice = b.rng = None
    return st, team, boss_keys, flags, b, prep["split"]


# ---- the party, from a reading's box or from the calculator ---------------------------------------

_BOXES = {}


def story_fight(f):
    """The fights.json entry of a goal 3 row, or {} for an Ace Trainer."""
    return next((x for x in bdata.fights()["fights"] if x["key"] == f["story"]), {}) if f["story"] else {}


def hidden_teams(f):
    """[(slug, name, variant)] for a boss with hidden teams (Cyrus 3), whose
    team follows the save file and not the starter: each is a fight of its
    own here. The first keeps the plain slug, which its readings and saved
    drafts use."""
    names = story_fight(f).get("hidden")
    if not names:
        return []
    return [(f["slug"] + (f":{names[t['constant']].lower()}" if v else ""), names[t["constant"]], v)
            for v, t in enumerate(plgoal3.trainers_of(f)) if t["constant"] in names]


def find_fight(slug):
    """(goal 3's row, the hidden team's variant or None) for a slug the fight
    list gave."""
    f = next((x for x in plgoal3.fights() if x["slug"] == slug.split(":")[0]), None)
    if f is not None:
        teams = hidden_teams(f)
        v = next((v for s, _n, v in teams if s == slug), None)
        if v is not None or (not teams and slug == f["slug"]):
            return f, v
    raise Refused(f"goal 3 has no single battle {slug}")


def reading_fights():
    """Goal 3's single battles, the fights a reading reads, each with its
    trainers' files so the Trainers tab can open one. A boss's hidden teams
    are listed one by one."""
    stems = {t["tr_id"]: t["stem"] for t in bdata.oxide_trainers().values()}
    out = []
    for f in plgoal3.fights():
        row = {"slug": f["slug"], "name": f["name"], "split": f["split"], "kind": f["kind"],
               "stems": [stems[i] for i in f["ids"] if i in stems]}
        teams = hidden_teams(f)
        ts = plgoal3.trainers_of(f) if teams else []
        out += [dict(row, slug=slug, name=f"{f['name']}, {name}", stems=[ts[v]["stem"]])
                for slug, name, v in teams] or [row]
    return out


def boxed(label, others):
    """A Pokemon of a reading's six by its name in this box: (label, whether
    the reading spent an Ability Capsule on it), or None where the box has no
    such Pokemon. The scorer lists one with its other ability, or without the
    TMs another needs, beside the plain one (plgoal3.with_capsules and
    with_spares); here they are one Pokemon. `others` is {label: the ability a
    Capsule would give it}."""
    label = label.removesuffix(" (spare TMs)")
    if label in others:
        return label, False
    m = re.fullmatch(r"(.+) \((.+) by Capsule\)", label)
    return (m[1], True) if m and others.get(m[1]) == m[2] else None


def latest_reading(slug, seed, recs):
    """The newest reading of this fight on this box whose six are all in the
    box: {"run", "six", "swapped", "moves", "items"}, or None. Each of the six
    has to be the same catch, met in the same place: a box rolled anew holds
    Pokemon of the old one's names, and a six picked for that one is not this
    one's (2026-12-29, when the boxes became other runs). A quick re-read
    keeps only what is left of an earlier six, so a reading that lost a
    Pokemon, a move or an item, or that names fewer than the box can send, is
    passed over (22 boxes offered one or two Pokemon, the same day)."""
    others = {r["label"]: r["other"] for r in recs}
    caught = {(r["area"], r["caught"]) for r in recs}
    whole = min(6, len(caught))
    best = None
    pattern = os.path.join(READINGS, "*", slug, f"box{seed}", "result.json")
    import glob
    for path in glob.glob(pattern):
        try:
            with open(path) as fh:
                r = json.load(fh)
        except (OSError, ValueError):
            continue
        won = r.get("winner") or []
        here = {x: boxed(x, others) for x in won}
        if len(won) < whole or r.get("lost") or not all(here.values()) or len(won) != len(r.get("chosen") or ()) or not all(
                (u["area"], u["caught"]) in caught for u in r["chosen"]):
            continue
        t = os.path.getmtime(path)
        if best is None or t > best[0]:
            mine = lambda of: {here[x][0] if x in here else x: v for x, v in (of or {}).items()}
            best = (t, {"run": r.get("run"), "six": [here[x][0] for x in won],
                        "swapped": [label for label, swapped in here.values() if swapped],
                        "moves": mine(r.get("moves")), "items": mine(r.get("items")), "when": datetime.datetime.fromtimestamp(t).isoformat(
                            timespec="minutes")})
    return best[1] if best else None


def reading_box(slug, seed):
    """A reading's box as plgoal3 reads it (roll, cut, met, level, records),
    with the reading's six and movesets where one has chosen them."""
    k = (slug, int(seed))
    if k in _BOXES:
        return _BOXES[k]
    f, team = find_fight(slug)
    whole = plgoal3.roll(f["split"], int(seed))
    caught = plgoal3.cut(whole, f)
    key, v, trainer = plgoal3.met(f, whole[0].species)
    name = f["name"]
    if team is not None:
        v, trainer = team, plgoal3.trainers_of(f)[team]
        name = next(f"{name}, {n}" for _s, n, i in hidden_teams(f) if i == team)
    lvl = plgoal3.level(f, trainer)
    recs = plgoal3.records(caught, f, lvl, int(seed))
    out = {"slug": slug, "seed": int(seed), "fight": key, "variant": v, "name": name, "split": f["split"],
           "level": lvl, "trainer": trainer.get("name"), "starter": whole[0].species,
           "foes": [f"{m['species']} {m['level']}" for m in trainer["party"]],
           "members": [{"label": r["label"], "species": r["species"], "constant": r["constant"],
                        "level": r["level"], "ability": r["ability"], "other": r["other"],
                        "pool": list(r["moves"]), "area": r.get("area"), "gives": r.get("gives")} for r in recs],
           "records": recs, "items": helditems.stock(f["split"]), "item_list": helditems.listed(f["split"]),
           "capsules": copies(f["split"])[plgoal3.CAPSULE],
           "reading": latest_reading(slug, seed, recs)}
    _BOXES[k] = out
    return out


copies = plgoal3.copies


def every_path(rec, split, cap, places, coin):
    """Every way this catch can have evolved by the fight: [[(species, the
    level it can first be that stage, the item it takes or None)]], the
    longest paths first. plteam.chain's rules, and with them what it leaves
    out: stones and held items the player can have by the split, every branch
    rather than the coin's pick, and each stage held back, since a player may
    keep a Sinistea for the Leaf Stone it needs later (Ian, 2026-12-24)."""
    def onward(sp, lvl):
        d = plteam.mon_data(sp)
        for e in d.get("evolutions") or []:
            kind, target, at, item = e[0], e[-1], None, None
            if kind == "EVO_LEVEL" or kind in plteam._LEVEL_IF:
                if isinstance(e[1], int) and (kind == "EVO_LEVEL" or plteam._LEVEL_IF[kind](d, rec["gender"], coin)):
                    at = max(e[1], lvl)
            elif kind == "EVO_LEVEL_KNOW_MOVE":
                learned = [lv for lv, mv in d["learnset"]["by_level"] if mv == e[1]]
                at = max(lvl, min(learned)) if learned else None
            elif kind.startswith(("EVO_USE_ITEM", "EVO_LEVEL_WITH_HELD_ITEM")):
                wants = {"EVO_USE_ITEM_FEMALE": "F", "EVO_USE_ITEM_MALE": "M"}.get(kind)
                if bpool.reachable(0, e[1], split) and wants in (None, rec["gender"]):
                    at, item = lvl, e[1]
            elif kind.startswith("EVO_LEVEL_") and kind[len("EVO_"):] in places:
                at = lvl
            if at is not None and at <= cap:
                yield target, at, item

    out = []

    def walk(path):
        nxt = {n[0]: n for n in onward(path[-1][0], path[-1][1])}      # a day and a night row are one way
        for n in nxt.values():
            walk(path + [n])
        out.append(path)
    walk([(rec["caught"], min(rec["caught_level"], cap), None)])
    return out


# ---- what the setup screen shows ----------------------------------------------------------------------

NATURE_ORDER = ("at", "df", "sp", "sa", "sd")      # the game's own order, for a nature's two stats


def stats_at(species, level, nature, ivs, evs=None):
    """The six stats the summary screen would show, by the game's formula,
    from the calculator blob's base stats; None for a species it lacks."""
    bs = (fs.calc.blob()["poks"].get(species) or {}).get("bs")
    if not bs:
        return None
    n = calc_trainers.NATURES.index(nature) if nature in calc_trainers.NATURES else 0
    up, down = NATURE_ORDER[n // 5], NATURE_ORDER[n % 5]
    out = {}
    for k in ("hp", "at", "df", "sa", "sd", "sp"):
        core = (2 * bs[k] + ivs.get(k, 0) + (evs or {}).get(k, 0) // 4) * level // 100
        if k == "hp":
            out[k] = 1 if species == "Shedinja" else core + level + 10
        else:
            v = core + 5
            out[k] = v if up == down else v * 110 // 100 if k == up else v * 90 // 100 if k == down else v
    return out


@functools.lru_cache(maxsize=None)
def _descriptions():
    """{move constant: the game's own description}."""
    return {c: re.sub(r"\s+", " ", " ".join(r["description"]) if isinstance(r.get("description"), list)
                      else r.get("description") or "") for c, r in pokedex.moves(bdata.ROOT).items()}


@functools.lru_cache(maxsize=None)
def move_info(name):
    mv = fs.Move(name)
    return {"name": name, "type": mv.type, "cat": mv.cat, "power": mv.power, "acc": mv.acc, "pp": mv.pp,
            "pri": mv.pri, "text": _descriptions().get(mv.const, "")}


def box_view(box):
    """A box as the setup screen draws it: its members with their types and
    stats, and every move any of them could take, once each."""
    poks = fs.calc.blob()["poks"]
    members = []
    for m, r in zip(box["members"], box["records"]):
        members.append(dict(m, catch=r["catch"], nature=r["nature"], ivs=r["ivs"], evs=r["evs"],
                            types=(poks.get(r["species"]) or {}).get("types") or [],
                            stats=stats_at(r["species"], r["level"], r["nature"], r["ivs"], r["evs"])))
    names = {n for m in members for n in m["pool"]}
    says = {calc_export.ability_name(a): text for a, text in pokedex.ability_descriptions(bdata.ROOT).items()}
    return dict({k: v for k, v in box.items() if k != "records"}, members=members,
                moves={n: move_info(n) for n in names},
                abilities={a: says.get(a) or "" for m in members for a in (m["ability"], m["other"]) if a})


def other_teams(stem):
    """The branches whose file for this trainer differs from the tree's: the
    newest branch for each different version, newest first."""
    rel = f"res/trainers/data/{stem}.json"

    def git(*a):
        return subprocess.run(["git", "-C", bdata.ROOT, *a], capture_output=True, text=True).stdout.strip()
    seen, out = {git("hash-object", rel)}, []
    refs = git("for-each-ref", "--sort=-committerdate", "--format=%(refname:short)%09%(committerdate:short)",
               "refs/heads", "refs/remotes").splitlines()[:60]
    for ref, date in (r.split("\t") for r in refs if "\t" in r):
        if ref.split("/")[-1] in ("main", "HEAD"):         # main is vanilla Platinum
            continue
        blob = git("rev-parse", "--verify", "--quiet", f"{ref}:{rel}")
        if blob and blob not in seen:
            seen.add(blob)
            out.append({"branch": ref, "date": date})
    return out[:6]


def team_view(slug, seed, branch=None):
    """The team a fight's box meets, from this tree or from `branch`, as the
    battle will field it: what the Trainers tab shows, with each stat."""
    box = reading_box(slug, seed)
    t = fight_trainers(box["fight"])[1][box["variant"]]
    try:
        data = calc_trainers.branch_file(bdata.ROOT, branch, t["stem"]) if branch else None
    except ValueError as exc:
        raise Refused(str(exc))
    if data is None:
        with open(os.path.join(bdata.ROOT, "res", "trainers", "data", t["stem"] + ".json"), encoding="utf-8") as fh:
            data = json.load(fh)
    poks, foes = fs.calc.blob()["poks"], []
    for (species, s), raw in zip(calc_trainers.build_trainer(bdata.ROOT, t["stem"], data), data["party"]):
        foes.append({"species": species, "constant": raw["species"], "level": s["level"], "nature": s["nature"],
                     "ability": s["ability"], "item": s.get("item"), "gender": s["gender"],
                     "types": (poks.get(species) or {}).get("types") or [],
                     "stats": stats_at(species, s["level"], s["nature"], s["ivs"], s["evs"]),
                     "moves": [move_info(m) for m in s["moves"]]})
    return {"slug": slug, "seed": int(seed), "branch": branch or None, "trainer": t.get("name"), "stem": t["stem"],
            "tr_id": t["tr_id"], "foes": foes, "others": other_teams(t["stem"])}


def party_check(req):
    """What a party would be refused or warned for, before the fight starts."""
    if not req.get("six"):
        return {"refused": None, "warnings": []}
    try:
        setup = setup_from_reading(req)
    except Refused as exc:
        return {"refused": str(exc), "warnings": []}
    return {"refused": None, "warnings": setup["party_warnings"]}


_FULL = {}


def full_box(slug, seed):
    """A reading's box as a player would have it, for a blind trial: the same
    catches at the same level, nature and IVs, but with what the reading
    leaves out (Ian, 2026-12-22, who found box 2 short of evolutions and
    moves): evolutions by stone or held item, the TMs, HMs and tutors in
    reach by the split, and each stage's level-up moves for as long as the
    player cares to hold it back. A catch that can become two Pokemon is
    listed as each, and so is each earlier stage, marked `held`; a party takes
    one of them. Each has the regular ability its catch rolled (plgoal3), with
    the one an Ability Capsule would give it in `other`. `how` says where each
    move comes from."""
    k = (slug, int(seed))
    if k in _FULL:
        return _FULL[k]
    box = reading_box(slug, seed)
    f, _team = find_fight(slug)
    split, cap, places = f["split"], box["level"], plgoal3.places(f)
    names, have = plteam.move_names(), copies(split)
    machines, tutors = pokedex.machines(bdata.ROOT), bpool._tutor_splits()
    recs, seen = [], collections.Counter()
    for old in box["records"]:
        coin = random.Random(f"evolution / goal 3 / box {box['seed']} / {old['area']}").randrange(1 << 16)
        paths = every_path(old, split, cap, places, coin)
        for path in paths:
            caught = path[0][1]
            how = {}
            for mv in [mv for lv, mv in plteam.mon_data(path[0][0])["learnset"]["by_level"] if 0 < lv <= caught][-4:]:
                how.setdefault(mv, "at capture")
            if old["arrives"]:
                const = {n: mv for mv, n in names.items()}
                how = {const[n]: "in the trade" for n in old["arrives"]}
            later = []
            for i, (sp, frm, _item) in enumerate(path):
                for lv, mv in plteam.mon_data(sp)["learnset"]["by_level"]:
                    if lv == 0 and i:
                        later.append((frm, mv, f"evolving into {plteam.species_name(sp)}"))
                    elif caught < lv <= cap and lv >= frm:
                        later.append((lv, mv, f"{plteam.species_name(sp)} {lv}"))
            for _lv, mv, why in sorted(later, key=lambda x: x[0]):
                how.setdefault(mv, why)
            own = [names[mv] for mv in how if mv in names]
            for sp, _frm, _item in path:
                rec = pokedex.load(bdata.ROOT, sp) or {}
                for m in rec.get("by_tm") or []:
                    if have.get("ITEM_" + m) and m in machines:
                        how.setdefault(machines[m], m)
                for mv in rec.get("by_tutor") or []:
                    if mv in tutors and bpool.split_index(tutors[mv]) <= bpool.split_index(split):
                        how.setdefault(mv, "tutor")
            final = path[-1][0]
            name = plteam.species_name(final)
            ability, other = plgoal3.regular(name, old["slot"])
            seen[name] += 1
            how = {names[mv]: why for mv, why in how.items() if mv in names}
            recs.append(plteam.record(
                final, cap, "Hardy", ability, 15, list(how), other=other,
                label=name if seen[name] == 1 else f"{name} ({old['area']})", gender=old["gender"], line=old["line"],
                caught=old["caught"], caught_level=old["caught_level"], area=old["area"], catch=old["catch"],
                gives=old["gives"], how_moves=how, own=own, evolved_with=[it for _s, _l, it in path if it],
                held=any(len(p) > len(path) and p[:len(path)] == path for p in paths)))
    out = dict(box, records=recs, reading=None, blind=True, items=dict(box["items"]),
               members=[{"label": r["label"], "species": r["species"], "constant": r["constant"], "level": r["level"],
                         "ability": r["ability"], "other": r["other"], "pool": r["moves"], "area": r["area"],
                         "gender": r["gender"],
                         "how": r["how_moves"], "own": r["own"], "held": r["held"], "gives": r["gives"],
                         "evolved_with": [f"{calc_trainers._item_name(it)} ({n_left(have, it)})"
                                          for it in r["evolved_with"]]} for r in recs])
    _FULL[k] = out
    return out


def n_left(have, item):
    """How many the player can have, in words: a mart's stock has no end."""
    n = have.get(item, 0)
    return "any number" if n >= 99 else f"{n} by now"


def unspent(stock, split, spent):
    """player_items' stock less the held items a party's evolutions used up
    (`spent`): the game takes the item when a Pokemon evolves holding it
    (src/evolution.c), so a Lopunny that evolved with the only Fist Plate
    cannot hold it as well (found on 2026-12-22, after Ian's first two blind
    trials let it)."""
    have, name = copies(split) - collections.Counter(spent), calc_trainers._item_name
    gone = {name(it) for it in spent if have[it] <= 0}
    boosters = dict(stock["boosters"])
    for t, it in stock["boosters"].items():
        if it in gone:
            left = [i for i in fs.TYPE_BOOSTERS[t] if any(name(c) == i and n > 0 for c, n in have.items())]
            boosters.pop(t)
            if left:
                boosters[t] = left[0]
    return dict(stock, boosters=boosters)


def party_warnings(recs, moves, split, held=None):
    """What a party asks for beyond the copies the player can have by now: an
    Ability Capsule, and in a blind trial a stone or a single-use TM. Flagged,
    never blocked, as the tester's other rules are."""
    have, used = copies(split), collections.defaultdict(list)
    names = {calc_trainers._item_name(it): it for it in have}
    for r, mv, item in zip(recs, moves, held or [None] * len(recs)):
        if r.get("swapped"):
            used[plgoal3.CAPSULE].append(r["label"])
        for it in r.get("evolved_with") or []:
            used[it].append(r["label"])
        # A held item an evolution also takes needs a second copy.
        if names.get(item) in {it for x in recs for it in x.get("evolved_with") or []}:
            used[names[item]].append(f"{r['label']} to hold")
        for m in mv:
            why = (r.get("how_moves") or {}).get(m, "")
            if re.fullmatch(r"(TM|HM)\d+", why):
                used["ITEM_" + why].append(f"{r['label']}'s {m}")
    # Nothing else is offered before there is a copy; a swapped ability is.
    called = lambda it: calc_trainers._item_name(it) or ("Ability Capsule" if it == plgoal3.CAPSULE else it[5:])
    return [f"{called(it)}: {', '.join(who)} need{'s' if len(who) == 1 else ''} {len(who)}, "
            f"and there {'is' if have[it] == 1 else 'are'} {have[it] or 'none'} by {split}'s split"
            for it, who in used.items() if have[it] < len(who) and (have[it] or it == plgoal3.CAPSULE)]


_NAMES = None


def species_constant(name):
    """A calculator species name's constant."""
    global _NAMES
    if _NAMES is None:
        from . import pokedex
        _NAMES = {}
        for sp in pokedex.species_list(bdata.ROOT):
            const = sp if isinstance(sp, str) else sp.get("species") or sp.get("constant")
            try:
                _NAMES.setdefault(plteam.species_name(const), const)
            except Exception:
                continue
    if name in _NAMES:
        return _NAMES[name]
    compact = {re.sub(r"[^a-z0-9]", "", k.lower()): v for k, v in _NAMES.items()}
    got = compact.get(re.sub(r"[^a-z0-9]", "", name.lower()))
    if got is None:
        raise Refused(f"no species named {name}")
    return got


IV_KEYS = ("hp", "at", "df", "sp", "sa", "sd")


def calc_records(party):
    """Simulator records for the calculator's party (its "My Box" sets),
    each through plteam.record, keeping its own IVs and EVs."""
    out = []
    for s in party:
        const = species_constant(s["species"])
        rec = plteam.record(const, int(s.get("level") or 50), s.get("nature") or "Hardy", s.get("ability"),
                            15, [m for m in (s.get("moves") or []) if m and m != "(No Move)"][:4],
                            label=s["species"])
        ivs = s.get("ivs") or {}
        evs = s.get("evs") or {}
        rec["ivs"] = {k: int(ivs.get(k, 31 if ivs else 15)) for k in IV_KEYS}
        rec["evs"] = {k: int(evs.get(k, 0)) for k in IV_KEYS}
        rec["item"] = s.get("item") or None
        out.append(rec)
    return out


# ---- the warnings ------------------------------------------------------------------------------------

def open_gaps(root=None):
    """{"effects": {effect: verdict}, "abilities": {ability: verdict}}: the
    rows of simulator-gaps.md's move and ability tables still open, that is
    neither fixed nor left as they are by Ian's choice."""
    root = root or bdata.ROOT
    path = os.path.join(root, "docs", "oxide", "simulator-gaps.md")
    out = {"effects": {}, "abilities": {}, "items": {}}
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except OSError:
        return out
    section = None
    for line in lines:
        if line.startswith("## "):
            section = {"## Moves, by effect": "effects", "## Abilities": "abilities",
                       "## Held items": "items"}.get(line.strip())
            continue
        if section is None or not line.startswith("| "):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 2 or not cells[0] or set(cells[0]) <= set("-:") or cells[0] in ("Mechanic", "Ability",
                                                                                         "Item"):
            continue
        verdict = cells[1]
        low = verdict.lower()
        if low.startswith("fixed") or "left as it is by ian's choice" in low:
            continue
        name = cells[0].split(":")[0].strip() if section == "effects" else cells[0].split(" (")[0].strip()
        out[section][name] = verdict
    return out


def gap_warnings(b):
    gaps = open_gaps()
    out = []
    for m in b.p.mons + b.b.mons:
        whose = "your" if m.side == "p" else "the trainer's"
        for mv in m.moves:
            v = gaps["effects"].get(mv.effect)
            if v:
                out.append(f"{mv.name} ({whose} {m.species}): simulator-gaps.md lists its effect {mv.effect} as "
                           f"open: {_short(v)}")
        v = gaps["abilities"].get(m.ability)
        if v:
            out.append(f"{m.ability} ({whose} {m.species}): simulator-gaps.md lists it as open: {_short(v)}")
        v = gaps["items"].get(m.item)
        if v:
            out.append(f"{m.item} ({whose} {m.species}): simulator-gaps.md lists it as open: {_short(v)}")
        elif m.item in helditems.UNPLAYED:
            out.append(f"{m.item} ({whose} {m.species}): the simulator leaves out what it does")
        if m.side == "p":
            out += [f"{mv} with {m.item} (your {m.species}): the simulator has no damage for it, and it hits for nothing"
                    for mv in unrowed_throws(b, m)]
    return out


def unrowed_throws(b, m):
    """Which of Fling and Natural Gift a player's Pokemon would use its item
    for and deal nothing: prepare makes their rows for the items the scorer
    hands out, and a page that offers every other item has to say so."""
    names, rowed = {mv.name for mv in m.moves}, {(k[1], mv) for k, r in b.st["rows"].items()
                                              for mv, v in r["moves"].items() if (v.get("rolls") or [0])[-1] > 0}
    want = []
    if m.item and "Fling" in names and fs.item_fling(m.item)[0]:
        want.append(("Fling", fs.fling_key(m.key, m.item)))
    if m.item and "Natural Gift" in names and m.item.endswith("Berry"):
        want.append(("Natural Gift", fs.natural_gift_key(m.key, m.item)))
    return [mv for mv, k in want if (k, mv) not in rowed]


def _short(text, n=160):
    text = re.sub(r"\s+", " ", text)
    return text if len(text) <= n else text[:n - 1] + "…"


def rule_warnings(setup, b, split, fight_level):
    """The scorer's rules the party departs from, flagged and never
    blocking: a nature other than Hardy, IVs other than 15, an ability other
    than the reading's slot, a move outside the member's pool, an item the
    split's stock lacks or more copies than it holds, a level above the
    reading's. A calculator party is held to the level and item rules
    against the fight's split, and its moves to its line's pool from the
    line's earliest catch in that split."""
    out = []
    reading = setup.get("source") in ("reading", "records")
    stock = helditems.stock(split)
    used = collections.Counter()
    for i, (rec, m) in enumerate(zip(setup["records"], b.p.mons)):
        name = rec.get("label") or m.species
        if reading:
            if rec.get("nature") != "Hardy":
                out.append(f"{name}: nature {rec.get('nature')}, where the reading's are Hardy")
            ivs = set((rec.get("ivs") or {}).values())
            if ivs != {15}:
                out.append(f"{name}: IVs other than 15")
            want = (setup.get("abilities") or {}).get(str(i))
            if want and m.ability != want:
                out.append(f"{name}: ability {m.ability}, where the reading's slot is {want}")
        pool = (setup.get("pools") or {}).get(str(i))
        if pool is None and not reading:
            pool = line_pool(rec, split, m.level)
        if pool is not None:
            extra = [mv.name for mv in m.moves if mv.name not in pool]
            if extra and reading:
                out.append(f"{name}: {', '.join(extra)} not in its pool at level {m.level}")
            elif extra:
                out.append(f"{name}: {', '.join(extra)} not in its line's pool at level {m.level} from any "
                           f"catch by {split}'s split")
        if m.item:
            used[m.item] += 1
        if fight_level and m.level > fight_level:
            out.append(f"{name}: level {m.level}, above the reading's {fight_level}")
    for item, n in used.items():
        have = stock.get(item, 0)
        if have == 0:
            out.append(f"{item}: the player can't have one by {split}'s split")
        elif n > have and have < helditems.ANY:
            out.append(f"{item}: {n} held, and there {'is' if have == 1 else 'are'} {have} by {split}'s split")
    return out


def line_pool(rec, split, level):
    """A calculator member's move pool by the scorer's rule, for the move
    warning: what its line could know at this level from any catch the run
    can have made by this split (each stage it is caught as, at each level
    the tables give it, its capture moves and every level-up move after),
    so a move is flagged only where no such catch could know it. None where
    the line has no catch by the split."""
    from ..balance import pool as bpool
    try:
        const = rec["constant"]
        here = bpool.split_index(split)
        line = plniche.line_of(const)
        out = set()
        for sp in _line_members(line):
            for s, lv, _how in bpool.catches().get(sp, []):
                if bpool.split_index(s) > here or lv > level:
                    continue
                path = plteam.chain(sp, lv, level)
                if not any(stage == const for stage, _at in path):
                    continue
                out.update(plteam.move_pool(sp, lv, level)[1])
        if not out and const == line:
            out.update(plteam.move_pool(const, min(5, level), level)[1])     # a gift or a starter, at 5
        return out or None
    except Exception:
        return None


def _line_members(line):
    out, todo = [], [line]
    while todo:
        sp = todo.pop()
        if sp in out:
            continue
        out.append(sp)
        for e in plteam.mon_data(sp).get("evolutions") or []:
            todo.append(e[-1])
    return out


# ---- what a position shows -------------------------------------------------------------------------

def _constant_of(b, m):
    """A Pokemon's species constant, for its sprite: the player's records
    carry it, a trainer's are named as the calculator names them."""
    c = (b.st["pokemon"].get(m.key) or {}).get("constant")
    if c:
        return c
    for name in (m.species, m.species.split("-")[0]):          # Deoxys-Attack draws as Deoxys
        try:
            return species_constant(name)
        except Refused:
            continue
    return None


def mon_view(b, m, side, i):
    out = {"index": i, "key": m.key, "species": m.species, "constant": _constant_of(b, m), "level": m.level,
           "hp": m.hp, "maxhp": m.maxhp,
           "status": m.status, "status_words": STATUS_WORDS.get(m.status), "sleep": m.sleep, "toxic": m.toxic,
           "confused": m.confused,
           "stages": {k: v for k, v in m.stages.items() if v}, "item": m.item, "ability": m.ability,
           "types": m.types, "alive": m.alive(), "active": i == side.active,
           "moves": [{"name": mv.name, "type": mv.type, "cat": mv.cat, "power": mv.power, "acc": mv.acc,
                      "pp": m.pp.get(mv.name, mv.pp), "maxpp": mv.pp} for mv in m.moves]}
    vol = []
    if m.confused:
        vol.append(f"confused ({m.confused})")
    if m.taunt:
        vol.append(f"taunted ({m.taunt})")
    if m.seeded:
        vol.append("seeded")
    if m.sub:
        vol.append(f"substitute {m.sub} HP")
    if m.charging is not None:
        vol.append(f"charging {m.charging.name}")
    if m.recharge:
        vol.append("must recharge")
    if m.lock:
        vol.append(f"locked into {m.lock[0].name} ({m.lock[1]})")
    if m.choice:
        vol.append(f"locked by its Choice item into {m.choice}")
    if m.encore is not None:
        vol.append(f"encored into {m.encore}")
    if m.disabled is not None:
        vol.append(f"{m.disabled} disabled")
    if m.bound:
        vol.append(f"bound ({m.bound})")
    if m.yawn:
        vol.append("drowsy")
    if m.perish:
        vol.append(f"perish count {m.perish}")
    if m.infatuated:
        vol.append("in love")
    if m.crit_stage:
        vol.append(f"critical stage +{m.crit_stage}")
    if m.protecting:
        vol.append("protected")
    out["volatile"] = vol
    rec = b.st["pokemon"].get(m.key) or {}
    out.update({k: rec[k] for k in ("nature", "ivs", "evs") if k in rec})      # for "Open in Calc"
    if i == side.active:
        out["speed"] = b.speed(m)
    return out


def side_view(b, s):
    out = {"mons": [mon_view(b, m, s, i) for i, m in enumerate(s.mons)], "active": s.active,
           "screens": {k: v for k, v in s.screens.items() if v}, "tailwind": s.tailwind,
           "hazards": {k: v for k, v in s.hazards.items() if v}, "safeguard": s.safeguard,
           "mist": getattr(s, "mist", 0)}
    if s.aurora_veil:
        out["aurora_veil"] = s.aurora_veil
    if s.web:
        out["web"] = s.web
    if s.lucky_chant:
        out["lucky_chant"] = s.lucky_chant
    return out


def field_view(b):
    out = {"weather": b.weather, "weather_turns": b.weather_turns, "trick_room": b.trick_room,
           "turn": b.turn}
    if b.gravity:
        out["gravity"] = b.gravity
    if b.magic_room:
        out["magic_room"] = b.magic_room
    if b.wonder_room:
        out["wonder_room"] = b.wonder_room
    if b.fog:
        out["fog"] = True
    return out


def order_view(b):
    """Both Speeds after every modifier, who moves first at equal priority,
    and the Quick Claws' chances."""
    me, foe = b.p.cur(), b.b.cur()
    sm, sf = b.speed(me), b.speed(foe)
    tr = b.trick_room > 0
    if sm == sf:
        first = "a speed tie, either side first at even odds"
    elif (sm > sf) != tr:
        first = f"{me.species} first"
    else:
        first = f"{foe.species} first"
    quick = []
    for m in (me, foe):
        if fs.custap_fires(m, b):
            quick.append(f"{m.species}'s Custap Berry fires this turn: it moves first in its bracket")
        elif m.item == "Quick Claw":
            quick.append(f"{m.species}'s Quick Claw: one turn in five it moves first in its bracket")
    pri = {}
    for m in (me, foe):
        for mv in m.moves:
            p = fs.move_priority(m, mv)
            if p:
                pri[f"{m.species}'s {mv.name}"] = p
    return {"mine": sm, "theirs": sf, "trick_room": tr, "first": first, "quick": quick, "priority": pri}


def ai_odds(b):
    """The trainer's odds at this position: plplan.ai_distribution mixed
    over plplan.quick_outcomes, since the AI reads the turn's Quick Claw
    rolls. ({label: probability}, [(quick, probability, [(label, p)])])."""
    mixed = collections.defaultdict(float)
    parts = []
    for quick, pq in plplan.quick_outcomes(b):
        c = plplan.clone(b)
        c.quick = quick
        dist = plplan.ai_distribution(c)
        rows = [(ai_label(c, a), p) for a, p in dist]
        for lab, p in rows:
            mixed[lab] += pq * p
        parts.append((quick, pq, rows))
    return dict(mixed), parts


def ai_scores(b):
    """Each of the trainer's move slots' score odds, read as plplan._build
    reads them (fightai.score_slot through plplan.outcomes), with no Quick
    Claw fired, and the chance its switch rules fire."""
    c = plplan.clone(b)
    c.quick = {m.key: fs.custap_fires(m, c) for m in (c.p.cur(), c.b.cur())}
    u, t = c.b.cur(), c.p.cur()
    forced = fightai.forced_choice(u)
    if forced is not None:
        return {"forced": ai_label(c, forced), "slots": [], "switch": {}}
    fightai.record_last_move(t)
    saved = c.rng
    c.rng = None
    try:
        side = fightai._side(c, u)
        switch = collections.defaultdict(float)
        for r, p in plplan.outcomes(lambda: fightai.should_switch(c, side, u, t)):
            if r is not None:
                switch[c.b.mons[r].species] += p
        fixed = fightai.fixed_move(c, u)
        figs = [fightai.figure(c, u, t, m) for m in u.moves]
        best = max((f for f in figs if f is not None), default=None)
        slots = []
        for i, m in enumerate(u.moves):
            d = collections.defaultdict(float)
            for s, p in plplan.outcomes(lambda i=i: fightai.score_slot(c, u, t, i, figs, best, c.ai_flags)):
                d[s] += p
            slots.append({"move": m.name, "figure": figs[i], "scores": sorted(d.items(), key=lambda x: -x[0])})
    finally:
        c.rng = saved
    return {"forced": None, "fixed": ai_label(c, fixed) if fixed else None, "slots": slots,
            "switch": dict(switch)}


# The moves whose power doubles on something that happens during the turn, which
# the damage table cannot know before it is played, with what sets it off: by
# effect, or by move for one whose effect is an ordinary hit's.
DOUBLES_LATER = {"DOUBLE_POWER_IF_MOVING_SECOND": "if it moves second",
                 "DOUBLE_POWER_IF_FASTER": "if it moves first, or as the target comes in",
                 "DOUBLE_POWER_IF_HIT": "if its user is hit first this turn",
                 "DOUBLE_POWER_IF_TARGET_HIT": "if the target loses HP first this turn",
                 "HIT_BEFORE_SWITCH": "if the target switches out",
                 "FICKLE_BEAM": "three times in ten",
                 "MOVE_LASH_OUT": "if one of its user's stats falls first this turn"}


def doubles_now(att, dfn, mv):
    """Whether the move's power is doubled as things stand: the conditions
    perfectline.attack reads as a hit lands, but for the ones the turn itself
    decides (DOUBLES_LATER)."""
    e = mv.effect
    if e in DOUBLES_LATER:
        return False
    if e == "DOUBLE_POWER_WHEN_STATUSED":
        return bool(att.status)                      # Facade
    if e == "DOUBLE_POWER_WHEN_BELOW_HALF":
        return dfn.hp * 2 <= dfn.maxhp               # Brine
    if e == "DOUBLE_POWER_HEAL_SLEEP":
        return fs.slap_doubles(att, dfn, mv)         # Wake-Up Slap
    return fs.doubled(att, dfn, mv)


def flat_damage(b, att, dfn, mv):
    """The rolls and critical rolls of a move that skips the damage formula,
    with a note, or None for any other: the fixed-damage moves, which know no
    stage, screen or critical hit (Psywave has eleven rolls, five to fifteen
    tenths of its user's level), and Beat Up, a hit for each healthy member of
    the party, its critical figure with the first hit critical."""
    if mv.effect in fs.FIXED_DAMAGE:
        tenths = range(5, 16) if mv.effect == "RANDOM_DAMAGE_1_TO_150_LEVEL" else (10,)
        got = [fs.fixed_damage(b, att, dfn, mv, t) for t in tenths]
        return got, got, ("no stat, stage or critical hit changes it" if len(got) == 1
                          else "0.5 to 1.5 times its user's level, whatever the stats")
    if mv.effect == "BEAT_UP":
        party = fs.beat_up_party(b, att)
        got = [[sum(fs.beat_up_damage(b, att, m, dfn, mv, first_crit and i == 0, r) for i, m in enumerate(party))
                for r in range(16)] for first_crit in (False, True)]
        return got[0], got[1], f"{len(party)} hit{'s' if len(party) > 1 else ''}, one for each healthy party member"
    return None


def row_keys(att, mv):
    """The rows the turn reads this move from, as (weight, key, power): one,
    but for a power rolled as the move is used (Magnitude, and Present when it
    is not a gift). The player's Fling, Natural Gift and either side's Spit Up
    have a row for what they spend (perfectline.attack picks the same ones)."""
    if mv.name == "Magnitude":
        return [(w, f"{att.key}#m{p}", p) for p, w in fs.MAGNITUDE_POWERS.items()]
    if mv.effect == "RANDOM_POWER_MAYBE_HEAL":
        return [(w, f"{att.key}#pr{p}", p) for p, w in fs.PRESENT_ODDS.items() if p]
    key = att.key
    if mv.effect == "SPIT_UP":
        key = f"{key}#su{100 * att.stockpile}"       # as fs.spit_up_key has it, without spending them
    elif mv.name == "Fling" and att.side == "p":
        key = fs.fling_key(key, att.item)
    elif mv.name == "Natural Gift" and att.side == "p":
        key = fs.natural_gift_key(key, att.item)
    return [(1, key, None)]


def damage_rows(b, att, dfn):
    """_damage_rows, with att's Metronome count put back after it."""
    beat = att.beat
    try:
        return _damage_rows(b, att, dfn, beat)
    finally:
        att.beat = beat


def _damage_rows(b, att, dfn, beat):
    """Every move's damage on dfn from the simulator's own numbers
    (Battle.rolls and Battle.damage): each roll as HP and a share of dfn's
    maximum, a critical hit's, and the chance to knock out from its HP now.
    A power the battle's state doubles is doubled here as the turn doubles it
    (doubles_now), and one the turn itself decides gets a second figure,
    "later" (DOUBLES_LATER). Until 2026-12-28 neither was: Infernal Parade
    showed the same damage on a burned target (Ian, 2026-12-27). A held
    Metronome counts as the move's next use would have it, from the `beat`
    att stands at (fightsim.next_beat)."""
    rows = []

    def shares(rolls):
        return [round(100 * d / dfn.maxhp, 1) for d in rolls]
    for mv in att.moves:
        if not mv.damaging():
            continue
        att.beat = beat
        att.beat = fs.next_beat(att, mv)
        flat = flat_damage(b, att, dfn, mv)
        keys = row_keys(att, mv)
        key, tables = att.key, []            # (weight, power, rolls, critical rolls) for each row
        try:
            for w, k, power in keys if not flat else ():
                att.key = k
                n = len(b.rolls(att, dfn, mv) or ())
                if n:
                    tables.append((w, power, *([b.damage(att, dfn, mv, crit=c, roll=i) or 0 for i in range(n)]
                                               for c in (False, True))))
        except Exception:
            continue
        finally:
            att.key = key
        if flat:
            tables = [(1, None, *flat[:2])]
        if not tables:
            continue
        _w, power, plain, crit = max(tables, key=lambda t: t[0])      # the likeliest power's
        n = len(plain)
        rh = fs.row_hits(att, mv)
        rate = 0 if mv.effect in fs.FIXED_DAMAGE else fs.crit_rate(b, att, dfn, mv)
        double = fs.doubled_power(att, mv)
        times = double if doubles_now(att, dfn, mv) else 1

        def lands(d, h):
            """A roll as the turn deals it: this use's hits, a resist Berry spent on the first, the doubling."""
            return int(fs.berry_first_hit(b, dfn, mv, fs.use_damage(att, mv, d, h), h) * times)
        odds = None if flat else fs.multi_hit_odds(att, mv)
        if odds:
            tot = sum(w for _h, w in odds)
            note = f"the row counts {rh} hits; " + ", ".join(f"{h} hits {w / tot:.0%}" for h, w in odds)
        else:
            # A rising move (Triple Kick, Triple Axel) counts one hit in
            # row_hits, for the AI's sake, but its row adds all three.
            rh = 3 if mv.effect in fs.RISING else rh
            note = flat[2] if flat else f"all {rh} hits" if rh > 1 else ""
        uses = [] if flat else odds or [(rh, 1)]

        def kos(which):
            """The chance that a use knocks out from the target's HP now, over the powers and the hits it can have."""
            got = [(w * u, sum(1 for d in t[which] if (d if h is None else lands(d, h)) >= dfn.hp) / len(t[which]))
                   for w, *t in tables for h, u in uses or [(None, 1)]]
            gift = fs.PRESENT_ODDS[0] if mv.effect == "RANDOM_POWER_MAYBE_HEAL" else 0      # it heals instead
            return sum(w * p for w, p in got) / (sum(w for w, _p in got) + gift)
        ko, ko_crit = kos(1), kos(2)
        if odds:
            plain, crit = [fs.in_time(att, mv, d) for d in plain], [fs.in_time(att, mv, d) for d in crit]
        elif not flat:
            plain, crit = [lands(d, rh) for d in plain], [lands(d, rh) for d in crit]
        if len(tables) > 1:
            low, high = min(tables, key=lambda t: t[1]), max(tables, key=lambda t: t[1])
            note = (f"at power {power}, its likeliest; {lands(low[2][0], rh)} at the least with power {low[1]}, "
                    f"{lands(high[2][-1], rh)} at the most with power {high[1]}")
        if times > 1:
            note = ", ".join(x for x in (note, "its power is doubled") if x)
        if att.beat and not flat:
            note = ", ".join(x for x in (note, f"{10 * att.beat}% more from the Metronome") if x)
        later = None
        when = DOUBLES_LATER.get(mv.effect) or DOUBLES_LATER.get(mv.const)
        if when and plain[-1] > 0:
            twice = [int(d * double) for d in plain]
            later = {"when": when, "rolls": twice, "pct": shares(twice)}
        holds = dfn.hp == dfn.maxhp and (dfn.item == "Focus Sash" or (dfn.ability == "Sturdy"
                                                                       and att.ability != "Mold Breaker"))
        rows.append({"move": mv.name, "type": mv.type, "cat": mv.cat, "rolls": plain, "crit_rolls": crit,
                     "pct": shares(plain), "crit_pct": shares(crit),
                     "crit_rate": rate, "ko": ko, "ko_crit": ko_crit,
                     "ko_chance": (1 - rate) * ko + rate * ko_crit if rate < 1 else ko_crit,
                     "note": note, "later": later, "holds": holds, "priority": fs.move_priority(att, mv)})
    return rows


def menu(b):
    """Every action the game lets Ian choose: each move with PP that Taunt,
    Disable, Encore, Torment, Heal Block, Gravity or a Choice lock does not
    bar (plplan.options leaves out the moves that would do nothing, so it is
    not the menu), and each living bench member unless he is trapped."""
    me = b.p.cur()
    forced = fightai.forced_choice(me)
    if forced is not None:
        return {"forced": True, "moves": [{"name": forced[1].name, "ok": True, "why": "it must"}], "switches": []}
    moves = []
    for mv in me.moves:
        why = None
        if me.pp.get(mv.name, 1) <= 0:
            why = "no PP left"
        elif me.taunt and mv.cat == "Status":
            why = "Taunt"
        elif fs.tormented_out(me, mv):
            why = "Torment"
        elif fs.move_heal_blocked(me, mv):
            why = "Heal Block"
        elif fs.disabled_out(me, mv):
            why = "Disable"
        elif (me.rare or b.gravity) and fs.move_barred(b, me, mv):
            why = "barred"
        elif fs.vest_bars(me, mv):
            why = "Assault Vest"
        elif me.choice and mv.name != me.choice:
            why = f"Choice lock into {me.choice}"
        elif me.encore is not None and mv.name != me.encore:
            why = f"Encore into {me.encore}"
        moves.append({"name": mv.name, "ok": why is None, "why": why, "pp": me.pp.get(mv.name, mv.pp),
                      "maxpp": mv.pp, "type": mv.type, "cat": mv.cat})
    if not any(m["ok"] for m in moves):
        moves.append({"name": "Struggle", "ok": True, "why": "no other move can be chosen"})
    trapped = fs.trapped(b, me)
    switches = [{"index": i, "species": m.species, "hp": m.hp, "maxhp": m.maxhp}
                for i, m in enumerate(b.p.mons) if i != b.p.active and m.alive()] if not trapped else []
    return {"forced": False, "moves": moves, "switches": switches, "trapped": trapped}


# ---- the tree ----------------------------------------------------------------------------------------

def fingerprint(b):
    """A digest of the whole position (perfectline.state_key), the same in
    every process, to check that a reloaded line reproduces it."""
    def canon(x):
        if isinstance(x, (set, frozenset)):
            return ("set",) + tuple(sorted(repr(canon(y)) for y in x))
        if isinstance(x, (tuple, list)):
            return tuple(canon(y) for y in x)
        if isinstance(x, dict):
            return tuple(sorted((repr(k), canon(v)) for k, v in x.items()))
        return x
    return hashlib.sha1(repr(canon(pl.state_key(b))).encode()).hexdigest()[:16]


def finished(b):
    if not b.p.alive():
        return "lost"
    if not b.b.alive():
        return "won"
    return None


def blind_checks(checks):
    """A turn's checks as a blind trial shows them: what the trainer chose,
    without the odds or the choices it passed over."""
    return [dict(ch, probs=None, options=[ch["options"][ch["outcome"]]], outcome=0)
            if ch["kind"] in ("ai", "replacement") and ch.get("options") else ch for ch in checks]


class Node:
    def __init__(self, nid, parent, kind, b, **kw):
        self.id, self.parent, self.kind, self.b = nid, parent, kind, b
        self.action = kw.get("action")
        self.pins = kw.get("pins") or {}
        self.seed = kw.get("seed")
        self.checks = kw.get("checks") or []
        self.dropped = kw.get("dropped") or []
        self.edits = kw.get("edits")
        self.outcome = kw.get("outcome")         # the overview outcome its turn fell into
        self.chance = kw.get("chance", 1.0)      # its turn's chance: that outcome's
        self.followed = kw.get("followed")
        self.note = kw.get("note")
        self.created = kw.get("created") or time.time()
        self.children = []


class Line:
    """One fight's tree of positions."""

    def __init__(self, setup, name=None):
        self.setup = setup
        st, team, boss_keys, flags, b, split = build(setup)
        self.st, self.team, self.boss_keys, self.flags, self.split = st, team, boss_keys, flags, split
        self.name = name or default_name(setup)
        self.nodes = {0: Node(0, None, "root", b)}
        self.next_id = 1
        self.overviews = {}
        # A blind trial (Ian, 2026-12-22) is played as the game is: no AI
        # odds, no pins, no going back. `pending` is the turn that stopped
        # for a replacement, the only one a blind line may take pins for.
        self.blind = bool(setup.get("blind"))
        self.pending = None
        self.fight_level = setup.get("level")
        t = fight_trainers(setup["fight"])[1][setup.get("variant") or 0]
        self.trainer = {"stem": t["stem"], "tr_id": t["tr_id"]}
        self.warnings = {"gaps": gap_warnings(b), "rules": (setup.get("party_warnings") or [])
                         + rule_warnings(setup, b, split, self.fight_level)}

    # -- growing the tree

    def add(self, parent, kind, b, **kw):
        n = Node(self.next_id, parent, kind, b, **kw)
        self.next_id += 1
        self.nodes[n.id] = n
        self.nodes[parent].children.append(n.id)
        return n

    def node(self, nid):
        n = self.nodes.get(int(nid))
        if n is None:
            raise Refused(f"no node {nid}")
        return n

    def preview(self, nid, action, pins):
        """The checks the turn makes with these pins, every other check at
        its likeliest outcome."""
        n = self.node(nid)
        try:
            _c, play = run_turn(n.b, action, pins, 0, likeliest=True)
        except NeedReplacement as exc:       # cannot happen with likeliest, but say so if it does
            play = exc.play
        return {"checks": play.checks, "dropped": play.dropped}

    def play(self, nid, action, pins, seed=None, followed=None):
        """Play the turn: a new node, or what Ian still has to choose."""
        n = self.node(nid)
        if finished(n.b):
            raise Refused("the battle is over at this position")
        seed = random.randrange(1 << 31) if seed is None else int(seed)
        try:
            c, play = run_turn(n.b, action, pins, seed)
        except NeedReplacement as exc:
            # The position as it stands at the stop goes with it, so the page
            # shows the hit that made the hole and not the turn's start.
            c = exc.play.battle
            return {"needs": {"key": exc.key, "why": exc.why,
                              "options": [{"index": i, "species": n.b.p.mons[i].species, "hp": n.b.p.mons[i].hp,
                                           "maxhp": n.b.p.mons[i].maxhp} for i in exc.options],
                              "now": {"player": side_view(c, c.p), "trainer": side_view(c, c.b),
                                      "field": field_view(c),
                                      "account": turn_account(n.b, c, list(action), exc.play.checks)}},
                    "checks": exc.play.checks, "seed": seed, "pins": dict(pins or {}), "followed": followed}
        outcome, chance = self.classify(n, action, play)
        child = self.add(n.id, "turn", c, action=list(action), pins=dict(pins or {}), seed=seed,
                         checks=play.checks, dropped=play.dropped, outcome=outcome, chance=chance,
                         followed=followed)
        self.save()
        return {"node": child.id}

    def play_blind(self, nid, action, pins, seed=None):
        """Play a blind trial's turn: from the newest position only, at real
        odds, with no pin but the replacement a stopped turn asked for."""
        n = self.node(nid)
        if n.id != max(self.nodes):
            raise Refused("a blind trial goes on from its newest position only")
        if self.pending:
            p, key = self.pending, self.pending["needs"]["key"]
            if list(action) != p["action"] or key not in (pins or {}):
                raise Refused("choose who comes in first")
            pins, seed = dict(p["pins"], **{key: pins[key]}), p["seed"]
        elif pins:
            raise Refused("a blind trial pins nothing")
        else:
            seed = None
        out = self.play(nid, action, pins, seed=seed)
        self.pending = dict(out, action=list(action)) if "needs" in out else None
        if "checks" in out:
            out["checks"] = blind_checks(out["checks"])
        return out

    # -- the overview, and following one of its outcomes

    def overview(self, nid, action):
        """Every way the turn can go after Ian's action, most likely first:
        for each Quick Claw roll and each of the AI's choices weighted by
        its odds, turn_outcomes' merged positions with their chances."""
        n = self.node(nid)
        ck = (n.id, json.dumps(action))
        if ck in self.overviews:
            return self.overviews[ck]
        b = n.b
        a = resolve_action(b, action)
        key = _mix(self.name, n.id, "overview")
        lines = []
        for quick, pq in plplan.quick_outcomes(b):
            c0 = plplan.clone(b)
            c0.quick = quick
            for aa, pa in plplan.ai_distribution(c0):
                for out in enumerate_turn(c0, a, aa, key):
                    lines.append({"quick": quick, "pq": pq, "ai": ai_label(c0, aa), "pa": pa, "p": out["p"],
                                  "chance": pq * pa * out["p"], "out": out, "c0": c0})
        lines.sort(key=lambda x: -x["chance"])
        # The overviews of the last few turns looked at, kept for following
        # and for the chance of a played turn; an enumeration holds many
        # positions, so the oldest goes once there are OVERVIEWS_KEPT.
        while len(self.overviews) >= OVERVIEWS_KEPT:
            self.overviews.pop(next(iter(self.overviews)))
        self.overviews[ck] = lines
        return lines

    def overview_view(self, nid, action):
        n = self.node(nid)
        rows = []
        for i, ln in enumerate(self.overview(nid, action)):
            rows.append(dict(describe_outcome(n.b, ln), index=i))
        return rows

    def follow(self, nid, action, index, mode="worst", rolls=None, seed=None):
        """Play the overview's outcome `index`: its checks pinned as its
        representative branch decided them, each of its damage rolls an
        exact roll within its band: Ian's (`rolls`, by check key), the
        band's worst for him (mode "worst"), or one drawn within the band at
        its odds (mode "draw")."""
        lines = self.overview(nid, action)
        if not 0 <= int(index) < len(lines):
            raise Refused("no such outcome")
        ln = lines[int(index)]
        pins = follow_pins(ln, mode, rolls or {}, random.Random(seed))
        return self.play(nid, action, pins, seed=seed,
                         followed={"index": int(index), "mode": mode, "chance": ln["chance"]})

    def classify(self, n, action, play):
        """(the overview outcome a played turn fell into, its chance): its
        Quick Claw rolls and the AI's choice, then the planner's dice run
        once along the checks it made, each exact roll counted as its band,
        to the merged position that outcome is."""
        try:
            lines = self.overview(n.id, action)
        except Exception:
            return None, None
        quick_played = {}
        ai = None
        by_key = {}
        for ch in play.checks:
            if ch["kind"] == "quickclaw":
                quick_played[ch["who"]] = ch["outcome"] == 1
            elif ch["kind"] == "ai":
                ai = ch["value"]
            elif not ch["key"].startswith("replace|"):
                by_key[ch["key"]] = ch
        b = n.b
        for m in (b.p.cur(), b.b.cur()):
            quick_played.setdefault(m.key, fs.custap_fires(m, b))
        dist_labels = None
        for ln in lines:
            if ln["quick"] == quick_played:
                dist_labels = ln
                break
        if dist_labels is None:
            return None, None
        if ai is None:
            ai = next((x["ai"] for x in lines if x["quick"] == quick_played), None)
        c0 = next((x["c0"] for x in lines if x["quick"] == quick_played), None)
        a = resolve_action(c0, action)
        aa = None
        for x, _p in plplan.ai_distribution(c0):
            if ai_label(c0, x) == ai:
                aa = x
        if aa is None:
            return None, None
        c = plplan.clone(c0)
        d = GuidedEnumDice(by_key, random.Random(0), c)
        c.dice, c.rng = d, d.rng
        pl._turn(c, a, aa)
        k = plplan.merge_key(c)
        for i, ln in enumerate(lines):
            if ln["quick"] == quick_played and ln["ai"] == ai and ln["out"]["merge"] == k:
                return i, ln["chance"]
        return None, None

    # -- setting a position by hand

    def set_position(self, nid, edits):
        n = self.node(nid)
        c = plplan.clone(n.b)
        apply_edits(c, edits)
        child = self.add(n.id, "set", c, edits=edits, chance=1.0)
        self.save()
        return {"node": child.id}

    # -- what the page shows

    def view(self, nid):
        n = self.node(nid)
        b = n.b
        out = {"line": self.name, "node": n.id, "kind": n.kind, "fight": self.setup["fight"],
               "label": self.setup.get("label") or fight_label(self.setup["fight"]),
               "split": self.split, "branch": self.setup.get("branch"), "trainer_file": self.trainer,
               "player": side_view(b, b.p), "trainer": side_view(b, b.b), "field": field_view(b),
               "finished": finished(b), "warnings": self.warnings, "path": self.path(n.id),
               "checks": n.checks, "dropped": n.dropped, "chance": n.chance, "path_chance": self.path_chance(n.id),
               "action": n.action,
               "account": turn_account(self.nodes[n.parent].b, b, n.action, n.checks, self.foe_action(n))
               if n.kind == "turn" else None,
               "pins": n.pins, "edits": n.edits, "followed": n.followed}
        if not finished(b):
            if not self.blind:
                mixed, parts = ai_odds(b)
                out["ai"] = {"odds": sorted(mixed.items(), key=lambda x: -x[1]),
                             "by_quick": [{"quick": q, "p": pq, "odds": rows} for q, pq, rows in parts]}
                out["scores"] = ai_scores(b)
            out["order"] = order_view(b)
            out["damage"] = {"mine": damage_rows(b, b.p.cur(), b.b.cur()),
                             "theirs": damage_rows(b, b.b.cur(), b.p.cur())}
            out["menu"] = menu(b)
        out["tree"] = self.tree_view()
        out["blind"] = self.blind
        if self.blind:
            # An outcome's chance counts the AI's odds, so it goes with them.
            out.update(checks=blind_checks(n.checks), chance=None, path_chance=None)
            out["tree"]["summary"] = None
            for row in out["tree"]["nodes"]:
                row.update(chance=None, path=None)
        return out

    def path(self, nid):
        out = []
        n = self.node(nid)
        while n is not None:
            out.append(n.id)
            n = self.nodes.get(n.parent) if n.parent is not None else None
        return out[::-1]

    def path_chance(self, nid):
        """A position's chance: the product, along its path, of the chances
        of the overview outcomes its turns fell into (so a band played at one
        roll counts as the whole band), from the root or from the last
        position set by hand; None where a turn's outcome is unknown."""
        p = 1.0
        n = self.nodes[nid]
        while n.parent is not None and n.kind == "turn":
            if n.chance is None:
                return None
            p *= n.chance
            n = self.nodes[n.parent]
        return p

    def foe_action(self, n):
        """What the trainer did on a node's turn, for the turn list: the
        choice its check recorded, or its only choice where it had no other
        (worked out once, since the list is drawn after every turn)."""
        if n.kind != "turn":
            return None
        if not hasattr(n, "foe_did"):
            did = next((ch.get("value") for ch in n.checks if ch["kind"] == "ai"), None)
            if did is None:
                try:
                    mixed = ai_odds(self.nodes[n.parent].b)[0]
                    did = next(iter(mixed)) if len(mixed) == 1 else None
                except Exception:        # a position the AI cannot be asked about
                    did = None
            n.foe_did = did
        return n.foe_did

    def tree_view(self):
        rows = []
        for nid in sorted(self.nodes):
            n = self.nodes[nid]
            rows.append({"id": n.id, "parent": n.parent, "kind": n.kind, "turn": n.b.turn,
                         "action": None if n.action is None else action_text(self.nodes[n.parent].b, n.action)
                         if n.parent is not None else None,
                         "ai": self.foe_action(n),
                         "summary": turn_summary(n), "chance": n.chance, "path": self.path_chance(nid),
                         "finished": finished(n.b),
                         "me": f"{n.b.p.cur().species} {round(n.b.p.cur().hp)}/{n.b.p.cur().maxhp}",
                         "foe": f"{n.b.b.cur().species} {round(n.b.b.cur().hp)}/{n.b.b.cur().maxhp}",
                         "faints": sum(1 for m in n.b.p.mons if not m.alive()), "note": n.note})
        return {"nodes": rows, "summary": self.coverage()}

    def coverage(self):
        """The share of the chance the played branches cover, and the share
        of that ending in a win, from the played leaves alone (no planner
        fills in the rest, by Ian's answer): from the root, or from the last
        position set by hand, along the action played last at each node,
        each overview outcome counted once."""
        def walk(nid):
            n = self.nodes[nid]
            if not n.children:
                end = finished(n.b)
                return 1.0, 1.0 if end == "won" else 0.0
            last = self.nodes[n.children[-1]]
            act = json.dumps(last.action)
            seen = {}
            for cid in n.children:
                ch = self.nodes[cid]
                if ch.kind != "turn" or json.dumps(ch.action) != act or ch.chance is None:
                    continue
                k = ch.outcome if ch.outcome is not None else f"n{cid}"
                if k not in seen:
                    seen[k] = (ch.chance, walk(cid))
            if not seen:
                sets = [cid for cid in n.children if self.nodes[cid].kind == "set"]
                return walk(sets[-1]) if sets else (0.0, 0.0)
            cov = sum(p * c for p, (c, _w) in seen.values())
            win = sum(p * w for p, (_c, w) in seen.values())
            return cov, win
        cov, win = walk(0)
        return {"covered": cov, "won": win, "won_of_covered": win / cov if cov else 0.0}

    # -- saving

    def to_json(self):
        nodes = []
        for nid in sorted(self.nodes):
            n = self.nodes[nid]
            rec = {"id": n.id, "parent": n.parent, "kind": n.kind, "state": fingerprint(n.b), "note": n.note,
                   "created": n.created}
            if n.kind == "turn":
                rec.update(action=n.action, pins=n.pins, seed=n.seed, followed=n.followed, chance=n.chance,
                           outcome=n.outcome,
                           outcomes={ch["key"]: ch.get("value", ch["outcome"]) for ch in n.checks})
            elif n.kind == "set":
                rec.update(edits=n.edits)
            nodes.append(rec)
        return {"format": FORMAT, "name": self.name, "saved": datetime.datetime.now().isoformat(timespec="seconds"),
                "commit": head_commit(), "setup": self.setup, "nodes": nodes}

    def save(self, path=None):
        path = path or line_path(self.name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(self.to_json(), fh, indent=1)
        os.replace(tmp, path)
        return path

    def transcript(self):
        out = [f"{self.setup.get('label') or fight_label(self.setup['fight'])}: line {self.name}",
               "Party: " + ", ".join(f"{m.species} {m.level}" for m in self.nodes[0].b.p.mons),
               "Against: " + ", ".join(f"{m.species} {m.level}" for m in self.nodes[0].b.b.mons), ""]

        def walk(nid, depth):
            n = self.nodes[nid]
            pad = "  " * depth
            if n.kind == "turn":
                parent = self.nodes[n.parent]
                out.append(f"{pad}[{n.id}] turn {parent.b.turn + 1}: {action_text(parent.b, n.action)}"
                           + (f" (chance {n.chance:.1%})" if n.chance is not None else ""))
                for ch in n.checks:
                    out.append(f"{pad}    {ch['label']}: {check_outcome_text(ch)}"
                               + (" (pinned)" if ch["how"] == "pinned" else ""))
                out.append(f"{pad}    after: you {n.b.p.cur().species} {n.b.p.cur().hp}/{n.b.p.cur().maxhp}, "
                           f"them {n.b.b.cur().species} {n.b.b.cur().hp}/{n.b.b.cur().maxhp}"
                           + (f"; the battle is {finished(n.b)}" if finished(n.b) else ""))
            elif n.kind == "set":
                out.append(f"{pad}[{n.id}] position set by hand: {json.dumps(n.edits)}")
            if n.note:
                out.append(f"{pad}    note: {n.note}")
            for cid in n.children:
                walk(cid, depth + 1)
        walk(0, 0)
        return "\n".join(out) + "\n"


class GuidedEnumDice(LabelledEnumDice):
    """The planner's dice run once along a played turn's checks: each event
    takes the outcome the turn's check of the same key took (a roll, the
    band its exact roll lies in; for a move of several hits, whose hits
    rolled apart, the band of their mean roll), so the turn lands on the
    merged position of the overview outcome it fell into."""

    def __init__(self, by_key, rng, battle):
        super().__init__((), rng, battle)
        self.by_key = by_key

    def _ev(self, probs):
        rec = self.notes[-1] if self.notes and self.notes[-1]["event"] == len(self.events) else None
        o = 0
        if rec is not None:
            ch = self.by_key.get(rec["key"])
            if ch is not None:
                if rec["method"] == "roll" and "groups" in (rec.get("rolls") or {}):
                    played = ch["outcome"]
                    if rec.get("multi"):
                        # Each hit rolled its own; the overview's one roll for
                        # all of them stands nearest their mean.
                        sig = rec["key"].rsplit("#", 1)[0] + "#"
                        hits = [c["outcome"] for k, c in self.by_key.items() if k.startswith(sig)]
                        played = round(sum(hits) / len(hits))
                    o = next((g for g, rolls in enumerate(rec["rolls"]["groups"]) if played in rolls), 0)
                else:
                    o = ch["outcome"]
        if not 0 <= o < len(probs) or probs[o] <= 0:
            o = 0
        self.events.append(probs)
        self.picked.append(o)
        return o


def follow_pins(ln, mode, rolls, rng):
    """The pins that play an overview outcome: its Quick Claw rolls, the
    AI's choice, and each check of its representative branch as its dice
    decided it; each damage roll an exact roll within the band it fell in."""
    pins = {}
    for k, fired in ln["quick"].items():
        pins[f"quick|{k}#0"] = 1 if fired else 0
    pins["ai|choice#0"] = ln["ai"]
    d = ln["out"]["dice"]
    for rec in d.notes:
        if rec["event"] is None or rec["event"] >= len(d.picked):
            continue
        o = d.picked[rec["event"]]
        if rec["method"] == "roll" and "groups" in (rec.get("rolls") or {}):
            band = rec["rolls"]["groups"][o]
            want = rolls.get(rec["key"])
            # The band of a move of several hits is one roll for all its hits,
            # as the overview takes it, so every hit is pinned to that roll.
            target = rec["key"].rsplit("#", 1)[0] + "#*" if rec.get("multi") else rec["key"]
            if isinstance(want, int) and want in band:
                pins[target] = want
            elif mode == "draw":
                pins[target] = band[rng.randrange(len(band))]
            else:
                # The band's worst for Ian: his own hits at their lowest,
                # the trainer's at their highest (the damage falls on the
                # victim, so the worst is the most on his side's Pokemon).
                victim = rec["rolls"].get("victim")
                dmg = rec["rolls"]["dmg"]
                pick = max if victim == "p" else min
                pins[target] = pick(band, key=lambda r: (dmg[r], r))
        else:
            pins[rec["key"]] = o
    return pins


def describe_outcome(b, ln):
    """One line of the overview: what happened, both sides' HP after as a
    range over the outcome's members, any faint."""
    out = ln["out"]
    rep, d = out["c"], out["dice"]
    events = []
    for rec in d.notes:
        if rec["event"] is None or rec["event"] >= len(d.picked):
            continue
        o = d.picked[rec["event"]]
        events.append({"key": rec["key"], "method": rec["method"], "kind": rec["kind"], "outcome": o,
                       "band": rec["rolls"]["groups"][o] if rec["method"] == "roll" and rec.get("rolls")
                       and "groups" in rec["rolls"] else None,
                       "rolls": rec.get("rolls")})
    hp = []
    for side_name, side0 in (("p", b.p), ("b", b.b)):
        for i, m0 in enumerate(side0.mons):
            vals = [(c.p if side_name == "p" else c.b).mons[i].hp for c, _p, _d in out["members"]]
            lo, hi = min(vals), max(vals)
            if lo != m0.hp or hi != m0.hp:
                hp.append({"side": side_name, "index": i, "species": m0.species, "lo": lo, "hi": hi,
                           "maxhp": m0.maxhp, "before": m0.hp})
    faints = [m.species for m in rep.p.mons + rep.b.mons if not m.alive()
              and any(m0.key == m.key and m0.alive() for m0 in b.p.mons + b.b.mons)]
    quick = [k for k, v in ln["quick"].items() if v and not _custap(b, k)]
    return {"chance": ln["chance"], "ai": ln["ai"], "pa": ln["pa"], "quick": quick, "pq": ln["pq"],
            "p": ln["p"], "events": [describe_event(rep, e) for e in events], "hp": hp, "faints": faints,
            "members": len(out["members"]), "finished": finished(rep)}


def _custap(b, key):
    m = next((x for x in (b.p.cur(), b.b.cur()) if x.key == key), None)
    return m is not None and fs.custap_fires(m, b)


def describe_event(c, e):
    """An event of the overview in words, from its key and outcome."""
    who, what, phase, call = e["key"].split("|", 3)
    method, _sep, rest = call.partition(":")
    kind = rest.split("#")[0]
    mon = next((m for m in c.p.mons + c.b.mons if m.key == who), None)
    name = mon.species if mon else "field"
    o = e["outcome"]
    if e["band"] is not None:
        dmg = e["rolls"]["dmg"]
        band = e["band"]
        lo, hi = min(dmg[r] for r in band), max(dmg[r] for r in band)
        dmg_text = f"{lo} damage" if lo == hi else f"{lo} to {hi} damage"
        text = f"{name}'s {what}: rolls {min(band) + 1} to {max(band) + 1}, {dmg_text}"
        return {"text": text, "key": e["key"], "band": band, "dmg": [dmg[r] for r in band],
                "victim": e["rolls"].get("victim"), "maxhp": e["rolls"].get("maxhp"), "hp": e["rolls"].get("hp")}
    if phase == "accuracy":
        text = f"{name}'s {what} {'misses' if o else 'hits'}"
    elif kind in YES_NO:
        q, opts = YES_NO[kind]
        text = f"{name}'s {what}: {opts[o]}" if what not in ("helps", "end") else f"{name}: {q}: {opts[o]}"
    elif method in ("sleep", "confusion", "taunt", "bind", "outrage"):
        first = {"sleep": 1, "confusion": 2, "taunt": 3, "bind": 3, "outrage": 2}[method]
        text = f"{method} lasts {first + o}"
    elif method == "crits":
        text = f"{name}'s {what}: {o} critical hits"
    elif method == "pick":
        text = f"{name}'s {what}: pick {o + 1}"
    elif method == "tie":
        text = "speed tie: " + ("you first" if o else "the trainer first")
    elif method == "thaws":
        text = f"{name} " + ("thaws" if o else "stays frozen")
    else:
        text = f"{name}'s {what}: {kind or method} {o + 1}"
    return {"text": text, "key": e["key"]}


def action_text(b, action):
    try:
        return action_label(b, resolve_action(b, action))
    except Refused:
        return f"{action[0]} {action[1]}"


def check_outcome_text(ch):
    if ch.get("options"):
        o = ch["outcome"]
        text = ch["options"][o]
        r = ch.get("rolls")
        if r and r.get("dmg") and r["dmg"][o] is not None:
            text += f": {r['dmg'][o]} damage"
            if r.get("hp") is not None:
                text += f", leaves {max(0, r['hp'] - r['dmg'][o])} HP"
        return text
    return str(ch.get("value"))


def turn_summary(n):
    """A node's turn in a few words, for the tree."""
    if n.kind == "root":
        return "start"
    if n.kind == "set":
        return "set by hand"
    bits = []
    for ch in n.checks:
        if ch["kind"] == "ai":
            continue
        o = ch["outcome"]
        if ch.get("method") == "roll" or ch["kind"] == "replacement" or ch.get("probs") is None:
            continue
        probs = ch["probs"]
        if probs[o] < 0.5 and len(probs) == 2:
            bits.append(ch["label"].split(": ")[-1] + ": " + ch["options"][o])
    return "; ".join(bits[:3])


def turn_account(before, after, action, checks, ai=None):
    """A played turn in plain words, for the page: what each side did, each
    Pokemon whose HP or status changed, who fainted and who came in. It reads
    the position before and the one after, so it also tells a turn that
    stopped for a replacement as far as it got."""
    mine, theirs = before.p.cur(), before.b.cur()
    if action[0] == "switch":
        you = f"You switched {mine.species} out for {before.p.mons[int(action[1])].species}."
    else:
        you = f"Your {mine.species} used {action_text(before, action)}."
    ai = next((ch.get("value") for ch in checks if ch["kind"] == "ai"), None) if ai is None else ai
    if ai is None:
        try:
            mixed = ai_odds(before)[0]
            ai = next(iter(mixed)) if len(mixed) == 1 else None
        except Exception:        # a position the AI cannot be asked about: say nothing
            ai = None
    if ai is None:
        them = None
    elif ai.startswith("switch to "):
        them = f"The trainer switched {theirs.species} out for {ai[len('switch to '):]}."
    else:
        them = f"The trainer's {theirs.species} used {ai}."
    notes = []
    for ch in checks:
        if ch["kind"] in ("ai", "replacement", "roll") or not ch.get("options") or ch["outcome"] == 0:
            continue
        label, opt = ch["label"], ch["options"][ch["outcome"]]
        if label.endswith(" hits") and opt == "misses":
            notes.append(label[:-len(" hits")] + " missed.")
        elif ch["kind"] == "quickclaw":
            notes.append(label + ".")
        else:
            notes.append(f"{label.split(': ')[0]}: {opt}.")
    hp, changes = [], []
    for who, s0, s1 in (("p", before.p, after.p), ("b", before.b, after.b)):
        own = "Your" if who == "p" else "The trainer's"
        whose = "your" if who == "p" else "the trainer's"
        whose = "your" if who == "p" else "the trainer's"
        for m0, m1 in zip(s0.mons, s1.mons):
            if m0.hp != m1.hp:
                hp.append({"side": who, "species": m1.species, "before": m0.hp, "after": m1.hp, "maxhp": m1.maxhp,
                           "fainted": not m1.alive()})
            if m0.status != m1.status and m1.alive():
                changes.append(f"{own} {m1.species} is {STATUS_WORDS.get(m1.status, m1.status)}." if m1.status
                               else f"{own} {m1.species} is healthy again.")
        was, now = s0.mons[s0.active], s1.mons[s1.active]
        chosen = who == "p" and action[0] == "switch" and int(action[1]) == s1.active
        told = who == "b" and ai is not None and ai == "switch to " + now.species
        if s0.active != s1.active and not chosen and not told:
            changes.append((f"You sent in {now.species}" if who == "p" else f"The trainer sent in {now.species}")
                           + (f" after {was.species} fainted." if not s1.mons[s0.active].alive() else "."))
        for k, word in (("rocks", "Stealth Rock"), ("spikes", "Spikes"), ("tspikes", "Toxic Spikes")):
            a, z = s0.hazards.get(k, 0), s1.hazards.get(k, 0)
            if z > a:
                changes.append(f"{word} went down on {whose} side"
                               + (f" ({z} layers)." if z > 1 else "."))
            elif z < a:
                changes.append(f"{word} left {whose} side.")
    if before.weather != after.weather:
        changes.append(f"The weather turned to {after.weather}." if after.weather else "The weather cleared.")
    return {"you": you, "them": them, "notes": notes, "hp": hp, "changes": changes}


def apply_edits(c, edits):
    """A position set by hand: each Pokemon's HP, status, stages and item,
    who is in on each side, and the field."""
    for side_name, side in (("player", c.p), ("trainer", c.b)):
        e = edits.get(side_name) or {}
        if "active" in e:
            i = int(e["active"])
            if not 0 <= i < len(side.mons):
                raise Refused("no such Pokemon")
            side.active = i
        for k in ("tailwind", "safeguard"):
            if k in e:
                setattr(side, k, int(e[k]))
        if "screens" in e:
            for s, v in e["screens"].items():
                if s in side.screens:
                    side.screens[s] = int(v)
        if "hazards" in e:
            for h, v in e["hazards"].items():
                if h in side.hazards:
                    side.hazards[h] = int(v)
        for i, me in (e.get("mons") or {}).items():
            m = side.mons[int(i)]
            if "hp" in me:
                m.hp = max(0, min(m.maxhp, int(me["hp"])))
            if "status" in me:
                st = me["status"] or None
                if st not in (None, *STATUS_WORDS):
                    raise Refused(f"unknown status {st}")
                # A status the edit leaves as it was keeps its counters; a new
                # one starts them (sleep at two turns unless the edit says).
                if st != m.status or "sleep" in me or "toxic" in me:
                    m.status = st
                    m.sleep = int(me.get("sleep") or (2 if st == "slp" else 0))
                    m.toxic = 0 if st != "tox" else int(me.get("toxic") or 0)
            if "stages" in me:
                for k, v in me["stages"].items():
                    if k in m.stages:
                        m.stages[k] = max(-6, min(6, int(v)))
            if "item" in me:
                m.item = me["item"] or None
            if "confused" in me:
                m.confused = int(me["confused"] or 0)
    f = edits.get("field") or {}
    if "weather" in f:
        c.weather = f["weather"] or None
        c.weather_turns = int(f.get("weather_turns") or 0)
    if "trick_room" in f:
        c.trick_room = int(f["trick_room"] or 0)


# ---- lines on disk -----------------------------------------------------------------------------------

def default_name(setup):
    stamp = datetime.datetime.now().strftime("%Y-%m-%d-%H%M%S")
    slug = re.sub(r"[^a-z0-9]+", "-", str(setup.get("fight")).lower()).strip("-")
    return f"{slug}-{stamp}"


def line_path(name):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name or ""):
        raise Refused("a line's name is letters, digits, dots, dashes and underscores")
    return os.path.join(LINES, name + ".json")


def head_commit():
    try:
        return subprocess.run(["git", "-C", bdata.ROOT, "rev-parse", "--short=9", "HEAD"], check=True,
                              capture_output=True, text=True).stdout.strip()
    except Exception:
        return None


def list_lines():
    out = []
    if not os.path.isdir(LINES):
        return out
    for f in sorted(os.listdir(LINES)):
        if not f.endswith(".json"):
            continue
        path = os.path.join(LINES, f)
        try:
            with open(path) as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        if d.get("format") != FORMAT:
            continue
        out.append({"name": d.get("name") or f[:-5], "saved": d.get("saved"), "fight": d["setup"].get("fight"),
                    "label": d["setup"].get("label"), "nodes": len(d.get("nodes") or []),
                    "commit": d.get("commit")})
    out.sort(key=lambda x: x.get("saved") or "", reverse=True)
    return out


def load(path_or_name):
    """A saved line, its tree rebuilt by replaying each turn with every one
    of its checks as recorded: (Line, [differences]); a difference is a node
    whose position does not match the one saved (another tree's simulator,
    most likely)."""
    path = path_or_name if os.sep in path_or_name else line_path(path_or_name)
    with open(path) as fh:
        d = json.load(fh)
    if d.get("format") != FORMAT:
        raise Refused(f"{path} is not a saved line")
    line = Line(d["setup"], name=d.get("name"))
    diffs = []
    root = d["nodes"][0]
    if root.get("state") and root["state"] != fingerprint(line.nodes[0].b):
        diffs.append({"node": 0, "why": "the starting position differs"})
    line.nodes[0].note = root.get("note")
    ids = {0: 0}
    for rec in d["nodes"][1:]:
        parent = line.nodes[ids[rec["parent"]]]
        if rec["kind"] == "turn":
            pins = dict(rec.get("outcomes") or {})
            try:
                c, play = run_turn(parent.b, rec["action"], pins, rec.get("seed") or 0)
            except NeedReplacement:
                diffs.append({"node": rec["id"], "why": "the replay needed a replacement the line did not record"})
                continue
            n = line.add(parent.id, "turn", c, action=rec["action"], pins=rec.get("pins") or {},
                         seed=rec.get("seed"), checks=play.checks, dropped=play.dropped,
                         outcome=rec.get("outcome"), chance=rec.get("chance"), followed=rec.get("followed"),
                         note=rec.get("note"), created=rec.get("created"))
            for ch in n.checks:
                if ch["key"] in (rec.get("pins") or {}):
                    ch["how"] = "pinned"
                elif ch["how"] == "pinned":
                    ch["how"] = "drawn"
            if play.dropped:
                diffs.append({"node": rec["id"], "why": "checks no longer match: "
                              + "; ".join(x["label"] for x in play.dropped[:3])})
        else:
            c = plplan.clone(parent.b)
            apply_edits(c, rec.get("edits") or {})
            n = line.add(parent.id, "set", c, edits=rec.get("edits"), note=rec.get("note"),
                         created=rec.get("created"))
        ids[rec["id"]] = n.id
        if rec.get("state") and rec["state"] != fingerprint(n.b):
            diffs.append({"node": rec["id"], "why": "the replayed position differs from the saved one"})
    return line, diffs


def save_mismatch(line, nid, note):
    """"The game did something else here": the node, the path to it and
    Ian's note, under ~/oxide-lines/mismatches/, for the Overseer to turn
    into a gap row."""
    n = line.node(nid)
    path = []
    for pid in line.path(n.id):
        x = line.nodes[pid]
        path.append({"id": x.id, "kind": x.kind,
                     "action": None if x.parent is None or x.action is None
                     else action_text(line.nodes[x.parent].b, x.action),
                     "checks": [{"label": ch["label"], "outcome": check_outcome_text(ch), "how": ch["how"]}
                                for ch in x.checks], "edits": x.edits})
    v = line.view(n.id)
    for k in ("tree", "scores"):
        v.pop(k, None)
    rec = {"line": line.name, "node": n.id, "note": note, "commit": head_commit(),
           "saved": datetime.datetime.now().isoformat(timespec="seconds"), "setup": line.setup, "path": path,
           "position": v}
    folder = os.path.join(LINES, "mismatches")
    os.makedirs(folder, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d-%H%M%S")
    out = os.path.join(folder, f"{line.name}-node{n.id}-{stamp}.json")
    with open(out, "w") as fh:
        json.dump(rec, fh, indent=1, default=str)
    n.note = note
    line.save()
    return out


# ---- setups ------------------------------------------------------------------------------------------

def setup_from_reading(req):
    """A setup from a reading's box: six of its members by label, in party
    order, each with four moves from its pool, items (None: the scorer's own
    rule), and which of them an Ability Capsule gave their other regular
    ability ("swapped")."""
    blind = bool(req.get("blind"))
    box = (full_box if blind else reading_box)(req["slug"], req["seed"])
    by_label = {r["label"]: r for r in box["records"]}
    six = req.get("six") or []
    if not six:
        raise Refused("choose the Pokemon to fight with")
    recs, moves, pools, abilities = [], [], {}, {}
    for i, label in enumerate(six):
        r = by_label.get(label)
        if r is None:
            raise Refused(f"{label} is not in box {box['seed']}")
        if label in (req.get("swapped") or ()):
            if not r["other"]:
                raise Refused(f"{label} has {r['ability']} and no other regular ability, so an Ability Capsule "
                              "does nothing for it")
            r = dict(r, ability=r["other"], other=r["ability"], swapped=True)
        recs.append(dict(r))
        mv = (req.get("moves") or {}).get(label) or []
        # With no moves chosen, the last four of its pool: the moves it
        # learned last, as the game's own default moveset takes them.
        moves.append([m for m in mv if m][:4] or list(r.get("own") or r["moves"])[-4:])
        pools[str(i)] = list(r["moves"])
        abilities[str(i)] = r["ability"]
    catches = collections.defaultdict(list)
    for r in recs:
        catches[r["catch"]].append(r["label"])
    for area, who in catches.items():
        if len(who) > 1:
            raise Refused(f"{' and '.join(who)} are the same catch, from {area}: take one")
    for r in recs:
        cost = r.get("gives")
        if cost and catches.get(cost["area"]):
            raise Refused(f"{r['label']} is traded for the {cost['species']} from {cost['area']}, so it and "
                          f"{catches[cost['area']][0]} are not both to be had: take one")
    items = req.get("items")
    held = None if items is None else [items.get(label) or None for label in six]
    return {"source": "reading", "fight": box["fight"], "variant": box["variant"], "branch": req.get("branch") or None,
            "test_team": test_team(req.get("branch")),
            "records": recs, "moves": moves, "held": held, "lead": int(req.get("lead") or 0),
            "level": box["level"], "pools": pools, "abilities": abilities,
            "reading": {"slug": box["slug"], "seed": box["seed"]}, "blind": blind,
            "party_warnings": party_warnings(recs, moves, box["split"], held),
            "spent": [it for r in recs for it in r.get("evolved_with") or []],
            "label": f"{box['name']}, box {box['seed']}" + (", blind" if blind else "")}


def setup_from_calc(req):
    """A setup from the calculator: its party's "My Box" sets and the
    trainer on its right side, by the trainer's id."""
    party = req.get("party") or []
    if not party:
        raise Refused("the calculator's party is empty")
    tr = req.get("trainer") or {}
    if tr.get("tr_id") is None:
        raise Refused("pick a trainer's Pokemon on the calculator's right side")
    tr_id, branch = int(tr["tr_id"]), req.get("branch") or None
    if tr_id == calc_trainers.TEST_ID:
        from . import testtrainer
        place = testtrainer.state(bdata.ROOT)["place"]
        tr_id, branch = calc_trainers._tables(bdata.ROOT)["ids"]["TRAINER_" + place.upper()], calc_trainers.TEST_BRANCH
    key, v = fight_of_trainer(tr_id)
    recs = calc_records(party[:6])
    level = None
    slug = plscore.parse_fight(key)[1] if key[:3] != "tr:" else None
    f = next((x for x in plgoal3.fights() if x["slug"] == slug), None) if slug else None
    if f is not None:
        try:
            level = plgoal3.level(f, fight_trainers(key)[1][v])
        except Exception:
            level = None
    return {"source": "calc", "fight": key, "variant": v, "branch": branch, "test_team": test_team(branch),
            "records": recs, "moves": [r["moves"] for r in recs], "held": [r.get("item") for r in recs],
            "lead": 0, "level": level, "label": f"{fight_label(key)} (from the calculator)",
            "trainer_set": tr.get("set")}


# ---- the worker ----------------------------------------------------------------------------------------

class Worker:
    def __init__(self):
        install()
        self.lines = {}

    def line(self, req):
        name = req.get("line")
        if name not in self.lines:
            try:
                line, _diffs = load(name)
            except FileNotFoundError:
                raise Refused(f"no line {name}")
            self.lines[name] = line
        return self.lines[name]

    def handle(self, req):
        op = req.get("op")
        if op == "fights":
            return {"fights": reading_fights()}
        if op == "box":
            box = (full_box if req.get("blind") else reading_box)(req["slug"], req["seed"])
            return box_view(box)
        if op == "team":
            return team_view(req["slug"], req["seed"], (req.get("branch") or "").strip() or None)
        if op == "party":
            return party_check(req)
        if op == "odds":
            # The Calc tab's View %: the AI's odds for what its page shows.
            from . import calcodds
            return calcodds.odds(req)
        if op == "new":
            setup = setup_from_reading(req) if req.get("source") == "reading" else setup_from_calc(req)
            line = Line(setup)
            line.save()
            self.lines[line.name] = line
            return {"line": line.name, "view": line.view(0)}
        if op == "lines":
            return {"lines": list_lines(), "dir": LINES}
        if op == "again":
            # The same party against the trainer read from another branch (or
            # this tree's again): a new line.
            old = self.line(req)
            branch = (req.get("branch") or "").strip() or None
            line = Line(dict(old.setup, branch=branch, test_team=test_team(branch)))
            line.save()
            self.lines[line.name] = line
            return {"line": line.name, "view": line.view(0)}
        if op == "open":
            line, diffs = load(req["line"])
            self.lines[line.name] = line
            nid = int(req.get("node") or 0) or (max(line.nodes) if line.blind else 0)     # where a trial goes on
            return {"line": line.name, "diffs": diffs, "view": line.view(nid)}
        line = self.line(req)
        if op == "view":
            return {"view": line.view(req.get("node") or 0)}
        if line.blind and op in ("checks", "overview", "follow", "set"):
            raise Refused("a blind trial shows no odds and sets nothing by hand")
        if line.blind and op == "transcript" and not any(finished(n.b) for n in line.nodes.values()):
            raise Refused("the transcript names the odds, so it opens when the blind trial is over")
        if op == "checks":
            return line.preview(req["node"], req["action"], req.get("pins") or {})
        if op == "play":
            if line.blind:
                out = line.play_blind(req["node"], req["action"], req.get("pins") or {})
            else:
                out = line.play(req["node"], req["action"], req.get("pins") or {}, req.get("seed"),
                                followed=req.get("followed"))
            if "node" in out:
                out["view"] = line.view(out["node"])
            return out
        if op == "overview":
            return {"outcomes": line.overview_view(req["node"], req["action"])}
        if op == "follow":
            out = line.follow(req["node"], req["action"], req["index"], req.get("mode") or "worst",
                              req.get("rolls"), req.get("seed"))
            if "node" in out:
                out["view"] = line.view(out["node"])
            return out
        if op == "set":
            out = line.set_position(req["node"], req.get("edits") or {})
            out["view"] = line.view(out["node"])
            return out
        if op == "rename":
            new = req["name"]
            line_path(new)
            old = line_path(line.name)
            line.name = new
            line.save()
            if os.path.exists(old) and old != line_path(new):
                os.remove(old)
            self.lines.pop(req["line"], None)
            self.lines[new] = line
            return {"line": new}
        if op == "note":
            line.node(req["node"]).note = req.get("note") or None
            line.save()
            return {"ok": True}
        if op == "transcript":
            return {"text": line.transcript()}
        if op == "mismatch":
            return {"path": save_mismatch(line, req["node"], req.get("note") or "")}
        raise Refused(f"unknown request {op}")


def serve():
    """Answer the OxiDex server: one JSON request a line on stdin, one JSON
    answer a line on the stdout this process started with. Anything else
    the simulator prints goes to stderr, so it cannot break an answer."""
    out = os.fdopen(os.dup(1), "w")
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    worker = Worker()
    print("line tester ready", file=sys.stderr, flush=True)
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        t0 = time.perf_counter()
        try:
            req = json.loads(raw)
            ans = worker.handle(req)
        except Refused as exc:
            ans = {"error": str(exc)}
        except Exception as exc:
            traceback.print_exc()
            ans = {"error": f"{type(exc).__name__}: {exc}"}
        ans["seconds"] = round(time.perf_counter() - t0, 3)
        out.write(json.dumps(ans, default=_jsonable) + "\n")
        out.flush()


def _jsonable(x):
    if isinstance(x, (set, frozenset)):
        return sorted(x)
    if isinstance(x, fs.Move):
        return x.name
    return str(x)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--serve", action="store_true", help="answer the OxiDex server on stdin and stdout")
    ap.add_argument("--transcript", metavar="LINE", help="print a saved line as a transcript")
    a = ap.parse_args(argv)
    if a.serve:
        serve()
        return 0
    if a.transcript:
        install()
        line, diffs = load(a.transcript)
        print(line.transcript())
        for d in diffs:
            print(f"replay difference at node {d['node']}: {d['why']}")
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
