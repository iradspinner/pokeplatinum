"""What a check is written with: the registry, the fight helpers and the pass marks.

A check is a function under `@check(number, title)`, the number being its place
among the open entries of docs/oxide/ingame-checklist.md at a2708c02, with a
part after a slash where one entry covers several fights. It plays battles with
`t.fight` and marks what it saw with `t.ok`.
"""
from engine import DOUBLES, TRAINER, mon

CHECKS = []
STAND_IN = "TRAINER_YOUNGSTER_TRISTAN"  # lends a foe's side its name and class


def check(number, title):
    def add(function):
        CHECKS.append((str(number), title, function))
        return function
    return add


def mew(*moves, **kw):
    return mon("mew", moves, **kw)


def wall(*moves, **kw):
    """A foe that outlasts a long fight and cannot be hit critically."""
    kw = {"level": 100, "ability": "battle armor", **kw}
    return mon("blissey", moves or ("splash",), **kw)


class Trial:
    """One check being run: its fights and what they showed."""

    def __init__(self, runner):
        self.runner, self.marks, self.fights = runner, [], []

    def fight(self, player, foe, script, foe_script=None, trainer=False, doubles=False, ai_foe=False, **kw):
        """Fights a battle where each side may be one Pokemon or a list of them.

        The foe's script is its first move throughout unless one is given, or
        its own AI's choice with `ai_foe`. A trainer battle with no trainer
        named borrows a stand-in for the foe's name.
        """
        player = player if isinstance(player, list) else [player]
        foe = foe if isinstance(foe, list) else [foe]
        kind = kw.pop("battle_type", 0) | (DOUBLES if doubles else 0) | (TRAINER if trainer else 0)

        if trainer:
            from engine import TRAINERS
            name = STAND_IN if trainer is True else trainer
            kw.setdefault("trainers", (0, TRAINERS[name], 0, TRAINERS[name] if doubles else 0))

        if foe_script is None and not ai_foe:
            foe_script = [1]

        if foe_script is not None:
            foe_script = (list(foe_script) + [foe_script[-1]] * 24)[:23]

        result = self.runner.play(player, foe, script, foe_script, battle_type=kind, **kw)
        self.fights.append(result)

        if result.asserts:
            self.ok(False, "no assertion fails in the game's code")

        if result.timed_out:
            self.ok(False, "the battle gets to its end")

        return result

    def ok(self, passed, what):
        self.marks.append((bool(passed), what))

    def said(self, result, text, turn=None):
        self.ok(result.said(text, turn), f'shows "{text}"' + (f" on turn {turn}" if turn else ""))

    def silent(self, result, text, turn=None):
        self.ok(not result.said(text, turn), f'does not show "{text}"' + (f" on turn {turn}" if turn else ""))

    def ratio(self, a, b, low, high, what):
        value = a / b if b else float("inf")
        self.ok(low <= value <= high, f"{what}: {a:.0f} against {b:.0f}, {value:.2f} times (wants {low} to {high})")

    def average(self, user, foe, turns=6, move=1, side=1, **kw):
        """The mean of a move's first strikes over a fight's turns, misses left out."""
        name = _spoken(user, move) if side == 1 else _spoken(foe, 1)
        r = self.fight(user, foe, [move] * turns, **kw)
        got = [h for h in (r.hit(side, n, name) for n in range(1, len(r.turns) + 1)) if h]
        return sum(got) / len(got) if got else 0


def _spoken(m, slot):
    from engine import MOVES
    number = m["moves"][slot - 1]
    return next(k for k, v in MOVES.items() if v == number)[5:].replace("_", " ")
