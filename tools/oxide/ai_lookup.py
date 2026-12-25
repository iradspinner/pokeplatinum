#!/usr/bin/env python3
"""Write out, for every move, the exact checks the trainer AI runs on it.

The trainer AI is a script (src/battle/trainer_ai/script.s) of small jumps:
"if the target is asleep, go here", "add 2 to the score". It is run once for
each AI flag, for each move, against each target. This tool walks that script
the same way the game does, one move at a time, and answers every question the
move settles by itself (its effect, type, class, power and so on). What is left
is what the move's score depends on in battle, and that is written out as
nested English rules. Nothing here is typed by hand, so the page cannot drift
from the script.

It can read an older tree too (--ref main reads vanilla Platinum), which is how
the page marks what Oxide changed.

    tools/oxide/ai_lookup.py show "Will-O-Wisp"             one move, as text
    tools/oxide/ai_lookup.py show Protect --mode doubles
    tools/oxide/ai_lookup.py page out/                      the web page and its data
    tools/oxide/ai_lookup.py check                          the self-checks
"""

import argparse
import json
import re
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = "src/battle/trainer_ai/script.s"
AI_C = "src/battle/trainer_ai/trainer_ai.c"

# The flags in the order the game runs them, with the label each starts from.
FLAGS = [
    ("basic", "Basic", "Basic_Main"),
    ("eval", "Evaluate Attack", "EvalAttack_Main"),
    ("expert", "Expert", "Expert_Main"),
    ("setup", "Setup First Turn", "SetupFirstTurn_Main"),
    ("risky", "Risky", "Risky_Main"),
    ("extremes", "Prioritize Extremes", "PrioritizeExtremes_Main"),
    ("baton", "Baton Pass", "BatonPass_Main"),
    ("tag", "Tag Strategy", "TagStrategy_Main"),
    ("hp", "Check HP", "CheckHP_Main"),
    ("weather", "Weather", "Weather_Main"),
    ("harass", "Harassment", "Harrassment_Main"),
]
MODES = ("singles", "doubles", "partner")
# What the script reads from a single battle's two empty slots.
EMPTY_LOADS = {"CheckBattlerAbility": "AI_UNKNOWN", "LoadBattlerAbility": "ABILITY_NONE", "FlagBattlerIsType": "AI_NOT_HAVE"}
RANKED = " in the Speed order of all on the field"


# ---------------------------------------------------------------- reading

class Tree:
    """The files of one version of the game: the working tree, or a git ref."""

    def __init__(self, ref=None):
        self.ref = ref

    def read(self, path):
        if self.ref is None:
            return (ROOT / path).read_text(encoding="utf-8")
        return subprocess.run(["git", "show", f"{self.ref}:{path}"], cwd=ROOT, check=True,
            capture_output=True, text=True).stdout

    def folder(self, path, suffix):
        """Every file under path that ends in suffix, by its path from there."""
        if self.ref is None:
            base = ROOT / path
            return {str(p.relative_to(base)): p.read_text(encoding="utf-8")
                for p in base.rglob("*" + suffix.rsplit("/", 1)[-1])}
        # One git process for every file, not one each.
        names = subprocess.run(["git", "ls-tree", "-r", "--name-only", self.ref, path + "/"],
            cwd=ROOT, check=True, capture_output=True, text=True).stdout.splitlines()
        names = [n for n in names if n.endswith(suffix)]
        out = subprocess.run(["git", "cat-file", "--batch"], cwd=ROOT, check=True,
            input="".join(f"{self.ref}:{n}\n" for n in names).encode(), capture_output=True).stdout
        files, at = {}, 0
        for n in names:
            end = out.index(b"\n", at)
            size = int(out[at:end].split()[2])
            files[n[len(path) + 1:]] = out[end + 1:end + 1 + size].decode()
            at = end + 1 + size + 1
        return files

    def moves(self):
        return {"MOVE_" + k.split("/")[0].upper(): json.loads(v)
            for k, v in self.folder("res/moves", "/data.json").items()}

    def items(self):
        return {"ITEM_" + k[:-5].upper(): json.loads(v)
            for k, v in self.folder("res/items/data", ".json").items()}


def parse_script(text):
    """The script as a flat list of commands, with where each label points."""
    code, labels, tables = [], {}, {}
    last = None
    for raw in text.splitlines():
        line = raw.split("//")[0].strip()
        m = re.match(r"(\w+):$", line)
        if m:
            last = m.group(1)
            labels[last] = len(code)
            continue
        m = re.match(r"([A-Za-z]\w*)\b\s*(.*)$", line)
        if not m or line.startswith((".", "#")):
            continue
        name, args = m.group(1), m.group(2).strip()
        args = [a.strip() for a in args.split(",")] if args else []
        if name == "TableEntry":
            if args[0] != "TABLE_END":
                tables.setdefault(last, []).append(args[0])
            continue
        if name == "LabelDistance":
            continue
        # A macro whose first argument is separated by a space alone.
        code.append((name, args))
    return code, labels, tables


def c_list(text, name):
    m = re.search(name + r"\[\]\s*=\s*\{(.*?)\};", text, re.S)
    if not m:
        return []
    return re.findall(r"\b(?:BATTLE_EFFECT|MOVE)_\w+", re.sub(r"//.*", "", m.group(1)))


# ---------------------------------------------------------------- the graph
#
# A rule set is a graph of three kinds of node:
#   ("end",)                      this flag is finished with the move
#   ("add", n, next)              add n to the score, then go on
#   ("if", condition, yes, no)    a question only the battle can answer
#   ("rnd", chance, yes, no)      a roll of the dice
#   ("mark", next)                a new part starts here, kept apart from the last
# Equal nodes are the same object, so two routes that do the same thing are one
# route, and a question whose two answers lead to the same place disappears.

class Graph:
    def __init__(self):
        self.ids = {}
        self.nodes = []
        self.end = self.make(("end",))

    def make(self, node):
        if node[0] in ("if", "rnd") and node[2] == node[3]:
            return node[2]
        if node[0] == "add":
            # Two additions in a row are one.
            nxt = self.nodes[node[2]]
            if nxt[0] == "add":
                node = ("add", node[1] + nxt[1], nxt[2])
        if node[0] == "mark":
            # Nothing worth setting apart: the end, or one score and the end.
            nxt = self.nodes[node[1]]
            if nxt[0] == "end" or (nxt[0] == "add" and nxt[2] == self.end):
                return node[1]
        if node not in self.ids:
            self.ids[node] = len(self.nodes)
            self.nodes.append(node)
        return self.ids[node]


# Labels where a new part of a flag starts. Basic first asks whether the target is
# immune, by type or by ability, and then looks at what the move itself does.
MARKS = {"Basic_NoImmunityAbility", "Basic_ScoreMoveEffect"}

WEATHER_BALL_TYPES = ("TYPE_NORMAL", "TYPE_FIRE", "TYPE_WATER", "TYPE_ROCK", "TYPE_ICE")

RAISED_BY_USER = ("RANGE_USER", "RANGE_USER_SIDE", "RANGE_FIELD", "RANGE_ALLY", "RANGE_USER_OR_ALLY")


class Game:
    def __init__(self, ref=None):
        tree = Tree(ref)
        self.code, self.labels, self.tables = parse_script(tree.read(SCRIPT))
        c = tree.read(AI_C)
        self.no_calc = set(c_list(c, "sNoDamageCalcMoveEffects"))
        self.alt_power = set(c_list(c, "sAltPowerMoveEffects"))
        self.computed = set(c_list(c, "sComputedPowerHits"))
        self.moves = tree.moves()
        self.items = {k: v["name"] for k, v in sorted(tree.items().items())
            if not k.startswith(("ITEM_UNUSED", "ITEM_UNKNOWN"))}
        self.by_hold = {}
        for k, v in sorted(tree.items().items()):
            if k in self.items and v.get("holdEffect", "HOLD_EFFECT_NONE") != "HOLD_EFFECT_NONE":
                self.by_hold.setdefault(v["holdEffect"], []).append(v["name"])
        self.abilities = {squash(m["en_US"]): m["en_US"]
            for m in json.loads(tree.read("res/text/ability_names.json"))["messages"]}
        self.oxide = ref is None
        self.graph = Graph()
        self.by_effect = {}
        for key, m in self.moves.items():
            self.by_effect.setdefault(m["effect"]["type"], []).append(key)
        self.used_tables = set()

    def ability(self, const):
        return self.abilities.get(squash(const[len("ABILITY_"):]), title(const, "ABILITY_"))

    def item(self, const):
        return self.items.get(const, title(const, "ITEM_"))

    def name(self, move):
        return self.moves[move]["name"] if move in self.moves else title(move, "MOVE_")

    def is_costed(self, move):
        """Whether the AI works out damage for this move at all."""
        m = self.moves[move]
        eff = m["effect"]["type"]
        return eff in self.alt_power or move in self.computed \
            or (m["power"] > 1 and eff not in self.no_calc)

    @staticmethod
    def empty_slot(name, a):
        """What a yes or no question gets from an empty slot: no HP, no moves, no item, nothing on it."""
        if name.startswith("IfHPPercent"):
            n = int(a[1])
            return {"EqualTo": n == 0, "NotEqualTo": n != 0, "LessThan": n > 0, "GreaterThan": False}[name[11:]]
        if name in ("IfMoveKnown", "IfMoveEffectKnown", "IfStatus", "IfVolatileStatus", "IfMoveEffect",
                "IfHoldEffectActive"):
            return False
        if name in ("IfMoveNotKnown", "IfMoveEffectNotKnown", "IfNotStatus", "IfNotVolatileStatus", "IfNotMoveEffect"):
            return True
        if name == "IfHeldItemEqualTo":
            return a[1] == "ITEM_NONE"
        return None

    # ------------------------------------------------------ walking the script

    def rules(self, move, flag, mode):
        """The rule graph of one flag for one move against one kind of target."""
        m = self.moves[move]
        eff, cls, typ = m["effect"]["type"], m["class"], m["type"]
        doubles, partner = mode != "singles", mode == "partner"
        costed = self.is_costed(move)
        g = self.graph
        memo = {}
        sys.setrecursionlimit(20000)

        marks = {self.labels[x] for x in MARKS if x in self.labels}

        def const(v):
            return ("const", v)

        def test_loaded(loaded, op, value):
            """True, False, or None when only the battle can say."""
            kind = loaded[0]
            if kind == "const":
                v = loaded[1]
                if op == "eq":
                    return str(v) == str(value)
                if op == "in":
                    return v in self.tables.get(value, [])
                if op in ("lt", "gt") and str(v).isdigit() and str(value).isdigit():
                    return int(v) < int(value) if op == "lt" else int(v) > int(value)
                return None
            if kind == "types":
                if op == "mask":
                    return {"BATTLE_TYPE_DOUBLES": doubles, "BATTLE_TYPE_FRONTIER": False}.get(value)
                return None
            if op == "eq" and (value in loaded[2]):
                return False
            if loaded[1] == ("weatherball",) and value not in WEATHER_BALL_TYPES:
                return False
            return None

        def go(pc, loaded):
            key = (pc, loaded)
            if key not in memo:
                memo[key] = step(pc, loaded)
                if pc in marks:
                    memo[key] = g.make(("mark", memo[key]))
            return memo[key]

        def jump_if(known, cond, pc, target, loaded, yes_loaded=None, no_loaded=None):
            if known is True:
                return go(target, yes_loaded or loaded)
            if known is False:
                return go(pc + 1, no_loaded or loaded)
            yes = go(target, yes_loaded or loaded)
            no = go(pc + 1, no_loaded or loaded)
            return g.make(("if", cond, yes, no))

        def step(pc, loaded):
            name, a = self.code[pc]
            to = self.labels.get(a[-1]) if a else None

            if name in ("PopOrEnd", "Escape"):
                return g.end
            if name == "GoTo":
                return go(to, loaded)
            if name == "AddToMoveScore":
                return g.make(("add", int(a[0]), go(pc + 1, loaded)))
            if name == "Dummy3E":
                return go(pc + 1, loaded)

            # Rolls. The game's test is random(0 to 255) < n.
            if name == "IfRandomLessThan":
                return g.make(("rnd", Fraction(int(a[0]), 256), go(to, loaded), go(pc + 1, loaded)))

            # Questions the move answers by itself.
            if name == "IfCurrentMoveEffectEqualTo":
                return go(to if eff == a[0] else pc + 1, loaded)
            if name == "IfMoveEqualTo":
                return go(to if move == a[0] else pc + 1, loaded)
            if name == "IfTargetIsPartner":
                return go(to if partner else pc + 1, loaded)
            if name == "IfMoveCanBeReflected":
                ok = "MOVE_FLAG_CAN_MAGIC_COAT" in m["flags"] and m["range"] not in RAISED_BY_USER
                return go(to if ok else pc + 1, loaded)
            if name == "IfMoveCanBeDrawnIn":
                if m["range"] not in ("RANGE_SINGLE_TARGET", "RANGE_RANDOM_OPPONENT"):
                    return go(pc + 1, loaded)
                return jump_if(None, ("drawn",), pc, to, loaded)
            if name == "IfMoveHasRaisedPriority":
                if m["range"] in RAISED_BY_USER:
                    return go(pc + 1, loaded)
                if m["priority"] > 0:
                    return go(to, loaded)
                gale = typ == "TYPE_FLYING"
                if m["priority"] == 0 and (cls == "CLASS_STATUS" or gale):
                    return jump_if(None, ("raised", cls == "CLASS_STATUS", gale), pc, to, loaded)
                return go(pc + 1, loaded)
            if name == "IfPranksterBlockedByDark":
                if cls != "CLASS_STATUS" or m["range"] in RAISED_BY_USER + ("RANGE_OPPONENT_SIDE",):
                    return go(pc + 1, loaded)
                return jump_if(None, ("darkprank",), pc, to, loaded)
            if not doubles and a and a[0] in ("AI_BATTLER_ATTACKER_PARTNER", "AI_BATTLER_DEFENDER_PARTNER"):
                # A single battle's other two slots are marked empty, with 0 HP.
                if name == "IfBattlerFainted":
                    return go(to, loaded)
                known = self.empty_slot(name, a)
                if known is not None:
                    return go(to if known else pc + 1, loaded)
                if name in EMPTY_LOADS:
                    return go(pc + 1, const(EMPTY_LOADS[name]))
            if name in ("IfMoveEffectKnown", "IfMoveEffectNotKnown") and a[1] not in self.by_effect:
                # No move has this effect, so nobody can know one.
                return go(to if name == "IfMoveEffectNotKnown" else pc + 1, loaded)
            if name == "IfCurrentMoveKills" and not costed:
                return go(pc + 1, loaded)

            # Commands that remember a value for the next question.
            if name == "LoadCurrentMoveEffect":
                return go(pc + 1, const(eff))
            if name == "LoadMovePower":
                return go(pc + 1, const(m["power"]))
            if name == "LoadCurrentMoveClass":
                return go(pc + 1, const(cls))
            if name == "LoadCurrentMove":
                return go(pc + 1, const(move))
            if name == "LoadTypeFrom" and a[0] == "LOAD_MOVE_TYPE":
                if move == "MOVE_WEATHER_BALL" and self.oxide:
                    return go(pc + 1, ("val", ("weatherball",), frozenset()))
                return go(pc + 1, const(typ))
            if not doubles and name == "LoadTypeFrom" and "_PARTNER_" in a[0]:
                return go(pc + 1, const("TYPE_NORMAL"))
            if name == "LoadBattleType":
                return go(pc + 1, ("types",))
            if name in ("FlagMoveDamageScore", "CheckIfHighestDamageWithPartner"):
                if not costed:
                    return go(pc + 1, const("AI_NO_COMPARISON_MADE"))
                return go(pc + 1, ("val", (name,), frozenset(["AI_NO_COMPARISON_MADE"])))
            if name in ("LoadEffectOfLoadedMove", "LoadPowerOfLoadedMove", "LoadTypeOfLoadedMove"):
                return go(pc + 1, ("val", (name,) + loaded[1], frozenset()))
            if name == "LoadBattlerAbility" and a[0].startswith("AI_BATTLER_DEFENDER"):
                # A foe's unseen ability is guessed afresh at each reading, so two
                # readings are two questions.
                return go(pc + 1, ("val", (name, a[0], pc), frozenset()))
            if name.startswith(("Load", "Check", "Count", "Diff", "Sum", "Flag")):
                return go(pc + 1, ("val", (name, *a), frozenset()))

            # Questions about the remembered value.
            m2 = re.match(r"If(Loaded|Temp)(\w+)$", name)
            if m2:
                word = m2.group(2)
                op, neg = {"EqualTo": ("eq", 0), "NotEqualTo": ("eq", 1), "InTable": ("in", 0),
                    "NotInTable": ("in", 1), "GreaterThan": ("gt", 0), "LessThan": ("lt", 0),
                    "Mask": ("mask", 0), "NotMask": ("mask", 1)}[word]
                known = test_loaded(loaded, op, a[0])
                yes_l = no_l = loaded
                if known is None and op == "eq":
                    yes_l, no_l = const(a[0]), ("val", loaded[1], loaded[2] | {a[0]})
                yes_pc, no_pc = (pc + 1, to) if neg else (to, pc + 1)
                if known is None:
                    if op == "in":
                        self.used_tables.add(a[0])
                    if loaded[0] == "const":
                        raise ValueError(f"cannot settle {name} {a} for {move}: {loaded}")
                    return g.make(("if", ("val", loaded[1], op, a[0]), go(yes_pc, yes_l), go(no_pc, no_l)))
                return go(yes_pc if known else no_pc, loaded)

            # Everything else is a question for the battle.
            if name.startswith("If"):
                pair = {"IfNotStatus": "IfStatus", "IfNotVolatileStatus": "IfVolatileStatus",
                    "IfNotMoveEffect": "IfMoveEffect", "IfNotSideCondition": "IfSideCondition",
                    "IfMoveNotKnown": "IfMoveKnown", "IfMoveEffectNotKnown": "IfMoveEffectKnown",
                    "IfHPPercentNotEqualTo": "IfHPPercentEqualTo", "IfStatStageNotEqualTo": "IfStatStageEqualTo",
                    "IfTargetIsNotTaunted": "IfTargetIsTaunted"}
                args = a[:-1]
                if name in pair:
                    yes, no = go(to, loaded), go(pc + 1, loaded)
                    return g.make(("if", (pair[name], *args), no, yes))
                return jump_if(None, (name, *args), pc, to, loaded)
            raise ValueError(f"unknown command {name} at {pc}")

        return go(self.labels[flag], ("none",))


# ---------------------------------------------------------------- the English

def squash(s):
    return re.sub(r"[^A-Z0-9]", "", s.upper())


def title(const, prefix):
    small = {"Of": "of", "The": "the", "And": "and"}
    words = [w.capitalize() for w in const[len(prefix):].split("_")]
    return " ".join(small.get(w, w) if i else w for i, w in enumerate(words))


# Ian's words (2026-12-25): a side is always named, never "you", "the user" or
# "a teammate". The trainer's Pokemon is the one the AI is choosing a move for,
# and an ally is only ever the other Pokemon on the same side in a double battle.
MINE, YOURS = "the trainer's Pokemon", "the player's Pokemon"
MY_ALLY, YOUR_ALLY = "the trainer's ally Pokemon", "the player's ally Pokemon"
SLOTS = {"ATTACKER": MINE, "DEFENDER": YOURS, "ATTACKER_PARTNER": MY_ALLY, "DEFENDER_PARTNER": YOUR_ALLY}
STAT = {"HP": "HP", "ATTACK": "Attack", "DEFENSE": "Defense", "SPEED": "Speed", "SP_ATTACK": "Sp. Atk",
    "SP_DEFENSE": "Sp. Def", "ACCURACY": "accuracy", "EVASION": "evasion"}
MULTI = {"TYPE_MULTI_IMMUNE": "0x", "TYPE_MULTI_QUARTER_DAMAGE": "1/4x", "TYPE_MULTI_HALF_DAMAGE": "1/2x",
    "TYPE_MULTI_DOUBLE_DAMAGE": "2x", "TYPE_MULTI_QUADRUPLE_DAMAGE": "4x"}
CONDITION = {"MON_CONDITION_SLEEP": "asleep", "MON_CONDITION_PARALYSIS": "paralyzed",
    "MON_CONDITION_BURN": "burned", "MON_CONDITION_TOXIC": "badly poisoned",
    "MON_CONDITION_ANY_POISON": "poisoned", "MON_CONDITION_POISON | MON_CONDITION_TOXIC": "poisoned",
    "MON_CONDITION_ANY": "suffering any status", "MON_CONDITION_FACADE_BOOST": "burned, poisoned or paralyzed"}
VOLATILE = {"ATTRACT": "infatuated", "BIND": "held by a binding move such as Wrap", "CURSE": "cursed (Ghost Curse)",
    "FOCUS_ENERGY": "under Focus Energy", "MEAN_LOOK": "kept in by Mean Look or its kind",
    "SUBSTITUTE": "behind a Substitute", "CONFUSION": "confused", "FORESIGHT": "under Foresight",
    "NIGHTMARE": "under Nightmare", "TORMENT": "under Torment"}
EFFECT = {"AQUA_RING": "under Aqua Ring", "CAMOUFLAGE": "under Camouflage", "IMPRISON": "using Imprison",
    "INGRAIN": "rooted by Ingrain", "LEECH_SEED": "seeded by Leech Seed", "MAGNET_RISE": "under Magnet Rise",
    "MUD_SPORT": "using Mud Sport", "PERISH_SONG": "on a Perish Song count", "POWER_TRICK": "under Power Trick",
    "WATER_SPORT": "using Water Sport", "YAWN": "drowsy from Yawn", "ABILITY_SUPPRESSED": "without its ability (Gastro Acid)",
    "EMBARGO": "under Embargo", "HEAL_BLOCK": "under Heal Block", "IMPRISONED": "under Imprison",
    "MIRACLE_EYE": "under Miracle Eye", "LOCK_ON": "locked on to (Lock-On, Mind Reader)"}
WEATHER = {"AI_WEATHER_CLEAR": "clear", "AI_WEATHER_SUNNY": "harsh sunlight", "AI_WEATHER_RAINING": "rain",
    "AI_WEATHER_SANDSTORM": "a sandstorm", "AI_WEATHER_HAILING": "hail", "AI_WEATHER_DEEP_FOG": "deep fog"}
FIELD = {"TRICK_ROOM": "Trick Room is up", "GRAVITY": "Gravity is up", "UPROAR": "an Uproar is going on",
    "TRICK_ROOM_PERM": "Trick Room is up for the whole battle", "WONDER_ROOM_PERM": "Wonder Room is up for the whole battle"}
HOLD = {"HOLD_EFFECT_AIR_BALLOON": "a working Air Balloon", "HOLD_EFFECT_SAFETY_GOGGLES": "working Safety Goggles"}


def type_line(who, types, yes):
    names = [title(t, "TYPE_") for t in types]
    an = "an" if names[0][0] in "AEIOU" else "a"
    return f"{who} is {'' if yes else 'not '}{an} {join(names)} type"


def stage(n):
    n = int(n) - 6
    return "0" if n == 0 else f"{n:+d}"


def join(items, word="or"):
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + f" {word} " + items[-1]


class Phrases:
    """Turns one condition into English, plain or denied."""

    def __init__(self, game):
        self.g = game
        self.lists = {}
        self.mode = "singles"

    def who(self, slot):
        """Whose Pokemon a slot of the script is. Aimed at its own side, the target is the ally."""
        slot = slot.replace("AI_BATTLER_", "")
        if self.mode == "partner" and slot == "DEFENDER":
            return MY_ALLY
        return SLOTS[slot]

    def side(self, slot):
        return "the player" if self.who(slot) in (YOURS, YOUR_ALLY) else "the trainer"

    def one_of(self, table, yes):
        names = self.table(table)
        if len(names) <= 4:
            return ("" if yes else "not ") + join(names)
        return f"{'one of' if yes else 'none of'} [[{table}]]"

    def listed(self, names):
        """A list of moves: in the line when short, folded away on the page when long."""
        names = sorted(set(names))
        if len(names) <= 6:
            return join(names)
        key = "+".join(names)
        self.lists.setdefault(key, names)
        return f"[[{key}]]"

    def effect_moves(self, effect):
        names = sorted({self.g.name(k) for k in self.g.by_effect.get(effect, [])})
        return names

    def table(self, name):
        out = []
        for e in self.g.tables[name]:
            if e.startswith("BATTLE_EFFECT_"):
                out += self.effect_moves(e)
            elif e.startswith("MOVE_"):
                out.append(self.g.name(e))
            elif e.startswith("ITEM_"):
                out.append(self.g.item(e))
            elif e.startswith("ABILITY_"):
                out.append(self.g.ability(e))
            elif e.startswith("TYPE_"):
                out.append(title(e, "TYPE_"))
            elif e.startswith("HOLD_EFFECT_"):
                out += self.g.by_hold.get(e, [])
            else:
                out.append(e)
        return list(dict.fromkeys(out))

    def __call__(self, c, yes=True):
        name, a = c[0], c[1:]
        no = "" if yes else "not "
        who = self.who(a[0]) if a and str(a[0]).startswith("AI_BATTLER_") else None
        target = self.who("DEFENDER")

        if name == "val":
            return self.value(a[0], a[1], a[2], yes)
        if name == "drawn":
            return (f"{MINE} has neither Normalize nor an unopposed Mold Breaker" if yes else
                f"{MINE} has Normalize, or Mold Breaker with no Ability Shield on the field")
        if name == "raised":
            ab = join([x for x, on in (("Prankster", a[0]), ("a working Gale Wings", a[1])) if on])
            return f"{MINE} {'has' if yes else 'does not have'} {ab}"
        if name == "darkprank":
            return (f"{MINE} has Prankster and {target} is a Dark type" if yes else
                f"{MINE} lacks Prankster, or {target} is not a Dark type")
        if name == "IfMoldBreakerIgnores":
            return (f"{MINE} has Mold Breaker and {who} has no Ability Shield" if yes else
                f"{MINE} has no Mold Breaker, or {who} holds an Ability Shield")
        if name == "IfMoveEffectivenessEquals":
            return f"the move is {no}{MULTI[a[0]]} on {target}"
        if name == "IfPartnerEffectivenessEquals":
            return f"the move is {no}{MULTI[a[0]]} on {MY_ALLY}"
        if name == "IfCurrentMoveKills":
            return f"the AI's damage estimate {'KOs' if yes else 'does not KO'} {target}"
        if name.startswith("IfHPPercent"):
            n, op = int(a[1]), name[len("IfHPPercent"):]
            if op == "EqualTo":
                if n == 100:
                    return f"{who} is {no}at full HP"
                if n == 0:
                    return f"{who} has {'no HP' if yes else 'HP'} left"
                return f"{who} is {no}at {n}% HP"
            if op == "LessThan":
                return f"{who} is " + (f"below {n}% HP" if yes else f"at {n}% HP or more")
            return f"{who} is " + (f"above {n}% HP" if yes else f"at {n}% HP or less")
        if name.startswith("IfStatStage"):
            stat, n, op = STAT[a[1][len("BATTLE_STAT_"):]], int(a[2]), name[len("IfStatStage"):]
            s = f"{who} has its {stat} at "
            if op == "EqualTo":
                return s + ("" if yes else "anything but ") + stage(n)
            low = op == "LessThan"
            # "less than n" is "n - 1 or lower"; its denial is "n or higher".
            if low == yes:
                n = n - 1 if low else n
                return s + ("-6" if n == 0 else f"{stage(n)} or lower")
            n = n if low else n + 1
            return s + ("+6" if n == 12 else f"{stage(n)} or higher")
        if name == "IfStatus":
            if a[1] == "MON_CONDITION_ANY":
                return f"{who} has {'a' if yes else 'no'} status condition"
            return f"{who} is {no}{CONDITION[a[1]]}"
        if name == "IfVolatileStatus":
            return f"{who} is {no}{VOLATILE[a[1][len('VOLATILE_CONDITION_'):]]}"
        if name == "IfMoveEffect":
            if a[1] == "MOVE_EFFECT_ABILITY_SUPPRESSED":
                return f"the ability of {who} {'has' if yes else 'has not'} been suppressed (Gastro Acid)"
            return f"{who} is {no}{EFFECT[a[1][len('MOVE_EFFECT_'):]]}"
        if name == "IfSideCondition":
            what = title(a[1], "SIDE_CONDITION_").replace("Future Sight", "Future Sight on its way")
            return f"{self.side(a[0])}'s side has {'' if yes else 'no '}{what}"
        if name == "IfMoveKnown":
            return self.knows(a[0], self.g.name(a[1]), yes)
        if name == "IfMoveEffectKnown":
            return self.knows(a[0], self.listed(self.effect_moves(a[1])), yes)
        if name == "IfSpeedCompareEqualTo":
            k = a[0][len("COMPARE_SPEED_"):]
            if k == "FASTER":
                return f"{MINE} is {'faster' if yes else 'slower'} than {target} (a Speed tie is a coin flip)"
            if k == "SLOWER":
                return f"{MINE} is " + (f"slower than {target}" if yes else f"faster than {target}, or tied")
            return (f"{MINE} and {target} are tied on Speed and the AI's coin flip comes up" if yes else
                f"{MINE} and {target} are not tied on Speed, or the AI's coin flip fails")
        if name == "IfFieldConditionsMask":
            s = FIELD[a[0][len("FIELD_CONDITION_"):]]
            return s if yes else s.replace(" is up", " is not up").replace("an Uproar is going", "no Uproar is going")
        if name == "IfBattlerFainted":
            return f"{who} {'has fainted' if yes else 'is still standing'}"
        if name == "IfHeldItemEqualTo":
            if a[1] == "ITEM_NONE":
                return f"{who} holds {'no' if yes else 'an'} item"
            return f"{who} {'holds' if yes else 'does not hold'} {self.g.item(a[1])}"
        if name == "IfHoldEffectActive":
            return f"{who} {'holds' if yes else 'does not hold'} {HOLD[a[1]]}"
        if name == "IfTargetIsTaunted":
            return f"{target} is {no}taunted"
        if name == "IfWishIsPending":
            return f"{'a' if yes else 'no'} Wish by {MINE} is {'still ' if yes else ''}on its way"
        if name == "IfNoFoeSharesMove":
            if self.mode == "singles":
                foe = YOURS
            else:
                foe = f"{'neither' if yes else 'one'} of the player's Pokemon on the field"
            none = yes and self.mode == "singles"
            return f"{foe} knows {'none' if none else 'any' if yes else 'at least one'} of the moves of {MINE}"
        if name == "IfBattlerUnderEffect":
            return f"{who} is {no}" + {"CHECK_DISABLE": "under Disable", "CHECK_ENCORE": "under Encore",
                "CHECK_SALT_CURE": "salted by Salt Cure"}[a[1]]
        if name == "IfPartyMemberStatus":
            return f"{'a' if yes else 'no'} living Pokemon on {self.side(a[0])}'s bench has a status condition"
        if name == "IfHasSuperEffectiveMove":
            return f"{MINE} knows {'a' if yes else 'no'} move that is super effective on " + (
                YOURS if self.mode == "singles" else "either of the player's Pokemon on the field")
        if name == "IfPartyMemberDealsMoreDamage":
            return (f"{'a' if yes else 'no'} living Pokemon on the trainer's bench has a move that would do more damage "
                f"than the best move of {MINE}")
        if name == "IfBattlerDealsMoreDamage":
            return (f"the last move of {who} {'would do' if yes else 'would not do'} more damage "
                f"than the best move of {MINE}")
        if name == "IfCanUseLastResort":
            return f"{who} {'can' if yes else 'cannot yet'} use Last Resort"
        if name == "IfAnyPartyMemberIsWounded":
            return f"{'a' if yes else 'no'} Pokemon on {self.side(a[0])}'s bench is missing HP"
        if name == "IfAnyPartyMemberUsedPP":
            return f"{'a' if yes else 'no'} Pokemon on {self.side(a[0])}'s bench has used PP"
        if name == "IfActivatedFlashFire":
            return f"Flash Fire {'has' if yes else 'has not'} been set off on {who}"
        if name == "IfLevel":
            return f"{MINE} is {'at a lower level than' if yes else 'at the same level as, or a higher one than,'} {target}"
        if name == "IfBattlerKnowsPriorityMove":
            return f"{who} {'has' if yes else 'has not'} been seen using a move with raised priority"
        if name == "IfAttackerHasNoDamagingMoves":
            return f"{MINE} knows {'no attacking move' if yes else 'an attacking move'}"
        raise ValueError(f"no phrase for {c}")

    def holds(self, who, table, yes):
        names = self.table(table)
        if len(names) <= 4:
            return f"{who} {'holds' if yes else 'does not hold'} {join(names)}"
        return f"{who} holds {self.one_of(table, yes)}"

    def knows(self, who, what, yes):
        # Of its own side the AI knows every move; of the player's, only what it has seen.
        if who.startswith("AI_BATTLER_DEFENDER"):
            return f"{self.who(who)} {'has' if yes else 'has not'} been seen using {what}"
        return f"{self.who(who)} {'knows' if yes else 'does not know'} {what}"

    def value(self, load, op, v, yes):
        name, a = load[0], load[1:]
        no = "" if yes else "not "
        who = self.who(a[0]) if a and str(a[0]).startswith("AI_BATTLER_") else None
        num = {"eq": ("{}", "not {}"), "lt": ("under {}", "{} or more"), "gt": ("over {}", "{} or less")}

        def count(n=v):
            return num[op][0 if yes else 1].format(n)

        if name in ("LoadBattlerAbility", "LoadAbility", "CheckBattlerAbility"):
            if name == "CheckBattlerAbility":
                ab = self.g.ability(a[1])
                foe = a[0].startswith("AI_BATTLER_DEFENDER")
                sure = "certainly " if foe else ""
                if v == "AI_HAVE":
                    return f"{who} {sure + 'has' if yes else 'does not ' + sure + 'have'} {ab}"
                if v == "AI_NOT_HAVE":
                    return f"{who} {sure + 'does not have' if yes else ('may have' if foe else 'has')} {ab}"
                return f"the AI is {'unsure' if yes else 'sure'} whether {who} has {ab}"
            sure = " (read outright)" if name == "LoadAbility" else ""
            if op == "in" and len(self.table(v)) > 4:
                return f"{who} has {self.one_of(v, yes)} as its ability{sure}"
            if v == "ABILITY_NONE":
                return f"{who} has {'no' if yes else 'an'} ability{sure}"
            names = join(self.table(v)) if op == "in" else self.g.ability(v)
            return f"{who} {'has' if yes else 'does not have'} the ability{sure} {names}"
        if name in ("FlagMoveDamageScore", "CheckIfHighestDamageWithPartner"):
            whose = f"all the moves of {MINE}"
            if name[0] == "C" and self.mode != "singles":
                whose += f" and {MY_ALLY}"
            high = (v == "AI_MOVE_IS_HIGHEST_DAMAGE") == yes
            return (f"this move's damage estimate is the highest of {whose}" if high else
                f"this move's damage estimate is not the highest of {whose}")
        if name == "weatherball":
            return f"Weather Ball is {no}{title(v, 'TYPE_')} type in this weather"
        if name == "LoadTypeFrom":
            who = self.who(a[0][5:].rsplit("_TYPE_", 1)[0])
            slot = "first" if a[0].endswith("1") else "second"
            if op == "in":
                return f"the {slot} type of {who} is {self.one_of(v, yes)}"
            return f"the {slot} type of {who} is {no}{title(v, 'TYPE_')}"
        if name == "FlagBattlerIsType":
            is_type = (v in ("TRUE", "1", "AI_HAVE")) == yes
            return type_line(who, [a[1]], is_type)
        if name == "LoadCurrentWeather":
            return f"the weather is {no}{WEATHER[v]}"
        if name == "CountAlivePartyBattlers":
            if v == "0" and op == "eq":
                return f"{self.side(a[0])} has {'no' if yes else 'a'} living Pokemon on the bench"
            return f"{self.side(a[0])} has {count()} living Pokemon on the bench"
        if name == "LoadIsFirstTurnInBattle":
            first = (v in ("TRUE", "1")) == yes
            return f"it is {'' if first else 'not '}the first turn on the field for {MINE}"
        if name == "LoadTurnCount" and op == "eq" and v == "0":
            return f"it is {no}the battle's first turn"
        if name == "LoadTurnCount":
            return f"the battle's turn count is {count()} (the first turn is 0)"
        if name == "LoadBattlerTurnCount":
            return f"{who} has been out for {count()} turns"
        if name == "LoadProtectChain":
            return f"the number of Protect moves {who} has used in a row is {count()}"
        if name == "LoadStockpileCount":
            return f"the Stockpile count of {who} is {count()}"
        if name == "LoadSpikesLayers":
            most = {"SIDE_CONDITION_SPIKES": "3", "SIDE_CONDITION_TOXIC_SPIKES": "2"}[a[1]]
            assert op == "eq" and v == most
            return f"{self.side(a[0])}'s side has {'all' if yes else 'fewer than'} {v} layers of {title(a[1], 'SIDE_CONDITION_')}"
        if name == "LoadGender":
            return f"{who} is {no}" + {"GENDER_MALE": "male", "GENDER_FEMALE": "female", "GENDER_NONE": "genderless"}[v]
        if name == "LoadHeldItem":
            if op == "in":
                return self.holds(who, v, yes)
            if v == "ITEM_NONE":
                return f"{who} holds {'no' if yes else 'an'} item"
            return f"{who} {'holds' if yes else 'does not hold'} {self.g.item(v)}"
        if name == "LoadHeldItemEffect":
            if op == "in":
                return self.holds(who, v, yes)
            if v == "HOLD_EFFECT_NONE":
                return f"{who} holds {'no item' if yes else 'an item'} that does anything in battle"
            return f"{who} {'holds' if yes else 'does not hold'} {self.listed(self.g.by_hold[v])}"
        if name == "LoadRecycleItem":
            if op == "in":
                names = self.table(v)
                return (f"{who} {'has' if yes else 'has not'} used up {join(names)}" if len(names) <= 4 else
                    f"{who} has used up {self.one_of(v, yes)}")
            if v == "ITEM_NONE":
                return f"{who} has {'used up no' if yes else 'used up an'} item"
            return f"{who} {'has' if yes else 'has not'} used up {self.g.item(v)}"
        if name == "LoadFlingPower":
            return f"the Fling power of the item {who} holds is {count()}"
        if name == "LoadCurrentMovePP":
            return f"the move has {count()} PP left"
        if name == "LoadBattlerSpeedRank":
            rank = {"0": "first", "1": "second", "2": "third", "3": "last"}
            if op == "lt" and v == "1":
                op, v = "eq", "0"
            if op == "eq":
                return f"{who} is {no}{rank[v]}{RANKED}"
            return f"the place of {who} in the Speed order is {count()} (0 is fastest)"
        if name == "DiffStatStages":
            stat = STAT[a[1][len("BATTLE_STAT_"):]]
            s, n, than = f"{who} has its {stat} stage ", int(v), f"that of {MINE}"
            if op == "lt":
                op, n, yes = "gt", n - 1, not yes
            if op == "eq":
                return s + ("" if yes else "not ") + ("level with " if n == 0 else f"exactly {n} above ") + than
            if n == 0:
                return s + ("" if yes else "not ") + "above " + than
            return s + (f"{n + 1} or more above " if yes else f"less than {n + 1} above ") + than
        if name == "SumPositiveStatStages":
            return f"the raised stat stages of {who} add up to {count()}"
        if name == "LoadDefenderLastUsedMoveClass":
            return f"the last move of {self.who('DEFENDER')} was {no}" + {"CLASS_PHYSICAL": "physical", "CLASS_SPECIAL": "special",
                "CLASS_STATUS": "a status move"}[v]
        if name == "LoadBattlerPreviousMove":
            if op == "in":
                return f"the last move of {who} was {self.one_of(v, yes)}"
            if v == "MOVE_NONE":
                return f"{who} has made no move yet" if yes else f"{who} has made a move"
            return f"the last move of {who} was {no}{self.g.name(v)}"
        if name in ("LoadEffectOfLoadedMove", "LoadPowerOfLoadedMove", "LoadTypeOfLoadedMove"):
            who = "the last move of " + self.who(a[1] if a[1:2] and "DEFENDER" in a[1] else "ATTACKER")
            if name == "LoadPowerOfLoadedMove":
                if v == "0":
                    st = (op == "eq") == yes
                    return f"{who} was {'a status move, or it has made none' if st else 'an attack'}"
                return f"{who} had a listed power of {count()}"
            if op == "in":
                return f"{who} was {self.one_of(v, yes)}"
            moves = self.effect_moves(v)
            return f"{who} was {'' if yes else 'not '}" + self.listed(moves)
        raise ValueError(f"no phrase for value {load} {op} {v}")


# ---------------------------------------------------------------- writing rules out

class Writer:
    """Turns a rule graph into indented lines."""

    def __init__(self, game):
        self.game = game
        self.nodes = game.graph.nodes
        self.end = game.graph.end
        self.say = Phrases(game)
        self._after = {}
        self._size = {}
        self._stages = {}
        self._into = {}

    def always_reached(self, i):
        """Every node that is met on all routes from here, this one included."""
        if i not in self._after:
            n = self.nodes[i]
            if n[0] == "end":
                s = frozenset([i])
            elif n[0] in ("add", "mark"):
                s = self.always_reached(n[-1]) | {i}
            else:
                s = (self.always_reached(n[2]) & self.always_reached(n[3])) | {i}
            self._after[i] = s
        return self._after[i]

    def meet(self, a, b):
        """Where two routes first come back together."""
        both = self.always_reached(a) & self.always_reached(b)
        return max(both, key=lambda i: len(self.always_reached(i)))

    def size(self, i):
        """How long the rules from here are once written."""
        if i not in self._size:
            lines = []
            self.block(i, None, 0, lines, ())
            self._size[i] = len(lines)
        return self._size[i]

    def passes(self, a, b):
        """Whether some route from a goes through b."""
        if b not in self._into:
            self._into[b] = {b: True, self.end: False}
        seen = self._into[b]
        if b == self.end:
            return True
        if a not in seen:
            n = self.nodes[a]
            seen[a] = self.passes(n[-1], b) or (n[0] in ("if", "rnd") and self.passes(n[2], b))
        return seen[a]

    def gather(self, i):
        """Fold neighbouring questions with a shared answer into one and/or."""
        kind, cond, yes, no = self.nodes[i]
        if kind == "rnd":
            while True:
                y, n = self.nodes[yes], self.nodes[no]
                if n[0] == "rnd" and n[2] == yes:
                    cond, no = cond + (1 - cond) * n[1], n[3]
                elif n[0] == "rnd" and n[3] == yes:
                    cond, no = cond + (1 - cond) * (1 - n[1]), n[2]
                elif y[0] == "rnd" and y[2] == no:
                    cond, yes = cond * (1 - y[1]), y[3]
                elif y[0] == "rnd" and y[3] == no:
                    cond, yes = cond * y[1], y[2]
                else:
                    return cond, yes, no
        return self.stages(i)[-1]

    def stages(self, i):
        """The same fold, step by step: the plain question first, then each wider one.

        A question is joined to its neighbour at the first step where they share an
        answer. Going straight to the widest would swallow the part that comes after."""
        if i in self._stages:
            return self._stages[i]
        _, cond, yes, no = self.nodes[i]
        expr = ("is", cond)
        found = [(expr, yes, no)]
        more = True
        while more:
            more = False
            for side in (no, yes):
                if self.nodes[side][0] != "if" or more:
                    continue
                for e, y2, n2 in self.stages(side):
                    if side == no and yes in (y2, n2):
                        expr, no = (either(expr, e), n2) if y2 == yes else (either(expr, deny(e)), y2)
                    elif side == yes and no in (y2, n2):
                        expr, yes = (both(expr, e), y2) if n2 == no else (both(expr, deny(e)), n2)
                    else:
                        continue
                    found.append((expr, yes, no))
                    more = True
                    break
        self._stages[i] = found
        return found

    def plan(self, i):
        """The rules as lines of (depth, kind, value), conditions not yet in words."""
        lines = []
        self.block(i, self.end, 0, lines, ())
        return lines

    def write(self, i):
        return [(d, k, self.english(v) if k in ("if", "elif") else v) for d, k, v in self.plan(i)]

    def block(self, i, stop, depth, out, known):
        """Write from node i up to node stop. stop None means: write the end too.

        known holds the answers already given on the way here, so the same thing
        is not asked twice."""
        while i != stop:
            n = self.nodes[i]
            if n[0] == "end":
                out.append((depth, "stop", ""))
                return
            if n[0] == "add":
                out.append((depth, "add", n[1]))
                i = n[2]
                continue
            if n[0] == "mark":
                i = n[1]
                continue
            expr, yes, no = self.gather(i)
            if n[0] == "if":
                expr = settle(expr, known)
                if expr in (True, False):
                    i = yes if expr else no
                    continue
                if_yes, if_no = known + facts(expr), known + facts(deny(expr))
            else:
                if_yes = if_no = known
            meet = self.meet(yes, no)
            if n[0] == "rnd":
                say = lambda flip: ("chance", (1 - expr) if flip else expr)
            else:
                say = lambda flip: ("if", tidy(deny(expr) if flip else expr))
            if yes == meet or no == meet:
                flip = yes == meet
                out.append((depth, *say(flip)))
                self.block(no if flip else yes, meet, depth + 1, out, if_no if flip else if_yes)
                i = meet
                continue
            if meet == self.end:
                # The two routes only meet at the end.
                outer = stop if stop is not None and stop != self.end else None
                skip_yes, skip_no = self.leads(no, yes, outer), self.leads(yes, no, outer)
                if self.leaf(yes) or self.leaf(no):
                    # A verdict at once: say it, and go on with the rest.
                    flip = not self.leaf(yes)
                    first, rest, upto = (no, yes, None) if flip else (yes, no, None)
                elif skip_yes or skip_no:
                    # One passes into the other: the part before it is an exception.
                    flip = skip_yes
                    first, rest, upto = (no, yes, yes) if flip else (yes, no, no)
                elif outer is not None and self.passes(yes, outer) and self.passes(no, outer):
                    flip = yes == stop
                    first, rest = (no, yes) if flip else (yes, no)
                    out.append((depth, *say(flip)))
                    self.block(first, stop, depth + 1, out, if_no if flip else if_yes)
                    self.otherwise(rest, stop, depth, out, if_yes if flip else if_no)
                    return
                else:
                    # Say the shorter first, or the one that ends here.
                    flip = self.passes(yes, outer) if outer is not None else self.size(no) < self.size(yes)
                    first, rest, upto = (no, yes, None) if flip else (yes, no, None)
                out.append((depth, *say(flip)))
                self.block(first, upto, depth + 1, out, if_no if flip else if_yes)
                if upto is None:
                    known = if_yes if flip else if_no
                i = rest
                continue
            out.append((depth, *say(False)))
            self.block(yes, meet, depth + 1, out, if_yes)
            self.otherwise(no, meet, depth, out, if_no)
            i = meet

    def otherwise(self, i, stop, depth, out, known):
        rest = []
        self.block(i, stop, depth + 1, rest, known)
        top = [k for d, k, _ in rest if d == depth + 1]
        if top and top[0] == "if" and all(k in ("elif", "else") for k in top[1:]):
            # "Otherwise: if x" reads better on one line.
            out.append((depth, "elif", rest[0][2]))
            out += [(d - 1, k, v) for d, k, v in rest[1:]]
        elif rest:
            out.append((depth, "else", ""))
            out += rest

    def leaf(self, i):
        """The end, or a score and then the end."""
        n = self.nodes[i]
        return n[0] == "end" or (n[0] == "add" and n[2] == self.end)

    def leads(self, a, b, outer):
        """Whether a runs into b, and slips past it to outer by no route."""
        if self.leaf(b) or not self.passes(a, b):
            return False
        if outer is None:
            return True
        seen, todo = set(), [a]
        while todo:
            i = todo.pop()
            if i == outer:
                return False
            if i in seen or i == b or i == self.end:
                continue
            seen.add(i)
            n = self.nodes[i]
            todo += [n[-1]] + ([n[2]] if n[0] in ("if", "rnd") else [])
        return True

    # An expression is ("is", condition), ("not", condition), ("any", [...]) or ("all", [...]).
    def english(self, e):
        """A tree the page can lay out: text, or [any/all, [parts]]."""
        if e[0] == "is":
            return self.say(e[1], True)
        if e[0] == "not":
            return self.say(e[1], False)
        parts = merge_parts(e, self)
        if len(parts) == 1:
            return parts[0]
        return [e[0], parts]


def deny(e):
    if e[0] == "is":
        return ("not", e[1])
    if e[0] == "not":
        return ("is", e[1])
    return ("all" if e[0] == "any" else "any", tuple(deny(p) for p in e[1]))


def either(a, b):
    parts = (a[1] if a[0] == "any" else (a,)) + (b[1] if b[0] == "any" else (b,))
    return ("any", tuple(dict.fromkeys(parts)))


# Questions that can be answered differently when asked again: a foe's guessed
# ability, and anything about speed, since a tie is a coin flip each time.
def steady(c):
    if c[0] == "IfSpeedCompareEqualTo":
        return False
    return not (c[0] == "val" and (c[1][0] in ("LoadBattlerAbility", "LoadBattlerSpeedRank")))


def facts(e):
    """The plain answers that hold whenever e holds."""
    if e[0] in ("is", "not"):
        return (e,) if steady(e[1]) else ()
    if e[0] == "all":
        return tuple(f for p in e[1] for f in facts(p))
    return ()


def settle(e, known):
    """What is left to ask of e, given the answers known: a condition, True or False."""
    if e[0] in ("is", "not"):
        if any(implies(k, e) for k in known):
            return True
        if any(implies(k, deny(e)) for k in known):
            return False
        return e
    parts = []
    for p in e[1]:
        p = settle(p, known)
        if p in (True, False):
            if p == (e[0] == "any"):
                return p
            continue
        parts.append(p)
    if not parts:
        return e[0] == "all"
    return parts[0] if len(parts) == 1 else (e[0], tuple(parts))


def both(a, b):
    return deny(either(deny(a), deny(b)))


def subject(p):
    """The remembered value a plain part asks about, and the answer it names."""
    if p[0] in ("is", "not") and p[1][0] == "val" and p[1][2] == "eq":
        return p[1][1], p[1][3]
    return None, None


# Ordered questions, where one answer can make another certain.
ORDERED = ("IfHPPercentLessThan", "IfHPPercentGreaterThan", "IfStatStageLessThan", "IfStatStageGreaterThan")


def span(p):
    """The numbers an ordered part allows, as (what, lowest, highest)."""
    if p[0] not in ("is", "not") or p[1][0] not in ORDERED:
        return None
    name, *what, n = p[1]
    n = int(n)
    what = (name[:9], *what)
    if name.endswith("LessThan"):
        return (what, -1, n - 1) if p[0] == "is" else (what, n, 999)
    return (what, n + 1, 999) if p[0] == "is" else (what, -1, n)


def implies(a, b):
    """Whether part a being true makes part b true."""
    if a == b:
        return True
    sa, sb = span(a), span(b)
    if sa and sb and sa[0] == sb[0]:
        return sa[1] >= sb[1] and sa[2] <= sb[2]
    va, na = subject(a)
    vb, nb = subject(b)
    if va is not None and va == vb and a[0] == "is" and b[0] == "not" and na != nb:
        return True
    if a[0] == "any":
        return all(implies(x, b) for x in a[1])
    if a[0] == "all":
        return any(implies(x, b) for x in a[1])
    if b[0] == "any":
        return any(implies(a, x) for x in b[1])
    return False


def tidy(e):
    """Drop every part that another part already settles."""
    if e[0] in ("is", "not"):
        return e
    flatter = []
    for p in map(tidy, e[1]):
        flatter += p[1] if p[0] == e[0] else [p]
    kept = list(dict.fromkeys(flatter))
    for p in list(kept):
        others = [q for q in kept if q != p]
        # "Any of": a part that another covers adds nothing. "All of": a part
        # that another makes certain asks nothing.
        if any(implies(p, q) if e[0] == "any" else implies(q, p) for q in others):
            kept.remove(p)
    return kept[0] if len(kept) == 1 else (e[0], tuple(kept))


def merge_parts(e, w):
    """Say "its ability is A, B or C" once, in place of three separate lines."""
    want = "is" if e[0] == "any" else "not"
    yes = want == "is"
    plain = [p[1] for p in e[1] if p[0] == want]
    done = set()

    # "Its first type is Fire" with "its second type is Fire" is "it is a Fire type".
    slots = {}
    for c in plain:
        if c[0] == "val" and c[1][0] == "LoadTypeFrom":
            who, slot = c[1][1][len("LOAD_"):].rsplit("_TYPE_", 1)
            slots.setdefault((who, c[2]), {}).setdefault(slot, []).append(c)
    whole = {}
    for (who, op), by_slot in slots.items():
        two = [c for c in by_slot.get("2", [])]
        for c in by_slot.get("1", []):
            twin = next((d for d in two if d[3] == c[3]), None)
            if twin:
                whole.setdefault((who, op), []).append((c, twin))

    def first_of(cs):
        return min(e[1].index((want, c)) for c in cs)

    lines = []
    for (who, op), pairs in whole.items():
        name = w.say.who(who)
        cs = [c for pair in pairs for c in pair]
        done.update(cs)
        if op == "eq":
            lines.append((first_of(cs), type_line(name, [c[3] for c, _ in pairs], yes)))
        else:
            for c, _ in pairs:
                lines.append((first_of([c]), f"{'a' if yes else 'neither'} type of {name} is one of [[{c[3]}]]"))

    groups = {}
    for i, p in enumerate(e[1]):
        c = p[1]
        if p[0] in ("is", "not") and c in done:
            continue
        key = ("alone", i)
        if p[0] == want:
            if c[0] == "val" and c[2] == "eq" and c[1][0] in MERGE_VALUES:
                key = ("val", c[1])
            elif c[0] == "val" and c[1][0] == "FlagBattlerIsType" and c[3] == "AI_HAVE":
                key = ("type", c[1][1])
            elif c[0] in ("IfMoveEffectivenessEquals", "IfPartnerEffectivenessEquals"):
                key = (c[0],)
            elif c[0] in ("IfMoveKnown", "IfMoveEffectKnown"):
                key = ("knows", c[1])
            elif c[0] == "IfSideCondition":
                key = (c[0], c[1])
            elif c[0] == "val" and c[1][0] == "CheckBattlerAbility" and c[3] == "AI_HAVE":
                key = ("has", c[1][1])
        groups.setdefault(key, []).append((i, p))
    for key, group in groups.items():
        at = group[0][0]
        cs = [p[1] for _, p in group]
        if len(group) == 1:
            lines.append((at, w.english(group[0][1])))
        elif key[0] == "type":
            lines.append((at, type_line(w.say.who(key[1]), [c[1][2] for c in cs], yes)))
        elif key[0] == "knows":
            names = []
            for c in cs:
                names += [w.game.name(c[2])] if c[0] == "IfMoveKnown" else w.say.effect_moves(c[2])
            lines.append((at, w.say.knows(key[1], w.say.listed(names), yes)))
        elif key[0] == "val" and key[1][0] == "LoadEffectOfLoadedMove":
            names = [n for c in cs for n in w.say.effect_moves(c[3])]
            lines.append((at, f"the last move of {w.say.who(key[1][2])} was {'' if yes else 'not '}{w.say.listed(names)}"))
        else:
            said = [w.say(c, yes) for c in cs]
            # What the lines share at the front is said once.
            head = said[0]
            for s in said[1:]:
                while not s.startswith(head):
                    head = head[:-1]
            head = head[:head.rfind(" ") + 1]
            ends = [f" on {x}" for x in SLOTS.values()] + [RANKED]
            end = next((x for x in ends if all(s.endswith(x) for s in said)), "")
            bits = [s[len(head):len(s) - len(end)] for s in said]
            if key[0].endswith("EffectivenessEquals"):
                bits.sort(key=["0x", "1/4x", "1/2x", "2x", "4x"].index)
            lines.append((at, head + join(bits) + end))
    return [text for _, text in sorted(lines, key=lambda x: x[0])]


MERGE_VALUES = {"LoadBattlerAbility", "LoadAbility", "LoadTypeFrom", "LoadHeldItemEffect", "LoadHeldItem",
    "LoadCurrentWeather", "LoadEffectOfLoadedMove", "LoadBattlerPreviousMove", "LoadBattlerSpeedRank"}


def percent(p):
    s = f"{float(p) * 100 + 1e-9:.1f}".rstrip("0").rstrip(".") + "%"
    return s + (f" ({p * 256}/256)" if (p * 256).denominator == 1 else "")


def flat(e, inner=False):
    if isinstance(e, str):
        return e
    s = f" {'or' if e[0] == 'any' else 'and'} ".join(flat(p, True) for p in e[1])
    return f"({s})" if inner else s


def as_text(lines, say=None):
    out = []

    def names(s):
        if say is None:
            return s
        return re.sub(r"\[\[(.*?)\]\]", lambda m: ", ".join(say.lists.get(m.group(1)) or say.table(m.group(1))), s)

    def spell(e, pad):
        """A condition with several parts gets a line for each."""
        for part in e[1]:
            if isinstance(part, str):
                out.append(f"{pad}- {part}")
            else:
                out.append(f"{pad}- {'any' if part[0] == 'any' else 'all'} of:")
                spell(part, pad + "  ")

    for depth, kind, v in lines:
        pad = "    " * depth
        if kind == "add":
            out.append(f"{pad}Score {v:+d}")
        elif kind == "stop":
            if out and re.match(r"\s*Score", out[-1]) and len(out[-1]) - len(out[-1].lstrip()) == len(pad):
                out[-1] += " and stop"
            else:
                out.append(pad + "Stop")
        elif kind == "else":
            out.append(pad + "Otherwise:")
        elif kind == "chance":
            out.append(f"{pad}{percent(v)} chance:")
        elif isinstance(v, str):
            out.append(f"{pad}{'Otherwise, if' if kind == 'elif' else 'If'} {v}:")
        else:
            out.append(f"{pad}{'Otherwise, if' if kind == 'elif' else 'If'} {'any' if v[0] == 'any' else 'all'} of these hold:")
            spell(v, pad + "  ")
    return names("\n".join(out))


# ---------------------------------------------------------------- the page's data

def totals_of(lines):
    """Every total one flag's rules could add up to, whatever the battle says."""

    def body(k, depth):
        while k < len(lines) and lines[k][0] >= depth:
            k += 1
        return k

    def run(k, depth, total):
        """Set of (total, stopped) from line k to the end of its block."""
        if k >= len(lines) or lines[k][0] < depth:
            return {(total, False)}
        _, kind, v = lines[k]
        if kind == "stop":
            return {(total, True)}
        if kind == "add":
            return run(k + 1, depth, total + v)
        ends, at, kinds = set(), k, []
        while True:
            kind = lines[at][1]
            kinds.append(kind)
            ends |= run(at + 1, depth + 1, total)
            at = body(at + 1, depth + 1)
            if kind == "else" or at >= len(lines) or lines[at][0] != depth or lines[at][1] not in ("elif", "else"):
                break
        if kinds[-1] != "else":
            ends.add((total, False))
        out = {e for e in ends if e[1]}
        for t in {t for t, stopped in ends if not stopped}:
            out |= run(at, depth, t)
        return out

    return {t for t, _ in run(0, 0, 0)}


SPLITS = ("Roark", "Gardenia", "Fantina", "Maylene", "Wake", "Byron", "Candice", "HQ", "Galactic", "Volkner",
    "Barry", "League")


def trainer_rows(moves):
    """Every trainer of the main game with its flags and team, in the order they are met."""
    sys.path.insert(0, str(ROOT / "tools"))
    from oxide.encounters import trainers
    index = {m: i for i, m in enumerate(moves)}
    items = Game().items
    bits = {f"AI_FLAG_{x}": i for i, x in enumerate(("BASIC", "EVAL_ATTACK", "EXPERT", "SETUP_FIRST_TURN", "RISKY",
        "PRIORITIZE_EXTREMES", "BATON_PASS", "TAG_STRATEGY", "CHECK_HP", "WEATHER", "HARRASSMENT"))}

    def row(stem, label, split):
        d = trainers.detail(ROOT, stem)
        party = []
        for m in d["members"]:
            # A Pokemon with no moves of its own gets its last four level-up moves.
            known = m["file"].get("moves") or m["default_move_ids"]
            party.append([m["name"], m["file"]["level"], items.get(m["file"].get("item"), ""),
                m["built"]["ability"], [index[k] for k in known if k in index]])
        return [label, SPLITS.index(split), sum(1 << bits[f] for f in d["ai_flags"]), int(d["double_battle"]), party]

    summary = [t for t in trainers.summary(ROOT) if t["split"] in SPLITS]
    summary.sort(key=lambda t: (SPLITS.index(t["split"]), t["top"]))
    # Two trainers met together fight as a double too.
    paired = {s for p in trainers.pair_rows(ROOT) if p["split"] in SPLITS for s in p["stems"]}
    out = []
    for t in summary:
        label = t["label"] + (f" ({t['version']})" if t["version"] else "")
        r = row(t["stem"], label, t["split"])
        if t["stem"] in paired:
            r[3] = 2
        out.append(r)
    return out


def page_data():
    """Everything the lookup page shows, both games' rules side by side."""
    lists, list_ids, rules, rule_ids = [], {}, [], {}

    def pack(lines, say):
        def token(m):
            names = tuple(say.lists.get(m.group(1)) or say.table(m.group(1)))
            if names not in list_ids:
                list_ids[names] = len(lists)
                lists.append(names)
            return f"[[{list_ids[names]}]]"

        def words(e):
            return re.sub(r"\[\[(.*?)\]\]", token, e) if isinstance(e, str) else [e[0], [words(p) for p in e[1]]]

        out = []
        for depth, kind, v in lines:
            if kind == "chance":
                v = percent(v)
            elif kind in ("if", "elif"):
                v = words(v)
            out.append([depth, kind, v])
        key = json.dumps(out)
        if key not in rule_ids:
            totals = totals_of(lines)
            rule_ids[key] = len(rules)
            rules.append([min(totals), max(totals), out])
        return rule_ids[key]

    def every(game, moves):
        w, seen, out = Writer(game), {}, {}
        for m in moves:
            out[m] = []
            for mode in MODES:
                for _, _, label in FLAGS:
                    root = game.rules(m, label, mode)
                    if (root, mode) not in seen:
                        w.say.mode = mode
                        seen[root, mode] = pack(w.write(root), w.say)
                    out[m].append(seen[root, mode])
        return out

    oxide, vanilla = Game(), Game("main")
    # A few slots hold no move at all and are named with a dash.
    order = sorted((m for m in oxide.moves if oxide.name(m).strip("- ")), key=lambda m: oxide.name(m))
    ours, theirs = every(oxide, order), every(vanilla, [m for m in order if m in vanilla.moves])
    moves = []
    for m in order:
        d = oxide.moves[m]
        moves.append({"n": d["name"], "t": title(d["type"], "TYPE_"), "c": title(d["class"], "CLASS_"),
            "p": d["power"], "a": d["accuracy"], "pr": d["priority"], "e": int(oxide.is_costed(m)),
            "r": ours[m], "v": theirs.get(m)})
    return {"flags": [[short, name] for short, name, _ in FLAGS], "splits": SPLITS, "moves": moves, "rules": rules,
        "lists": lists, "trainers": trainer_rows(order)}


GUIDE = "docs/oxide/battle-ai/how-the-ai-plays.md"
SWITCHING = ("When it switches", "Baiting a switch", "Who comes in after a knockout")


def write_page(folder):
    """The web page: the lookup, its data beside it, and the guide's text."""
    sys.path.insert(0, str(ROOT / "tools"))
    from oxide.encounters import docview
    text = (ROOT / GUIDE).read_text(encoding="utf-8")
    sections = {s.split("\n", 1)[0]: "## " + s for s in re.split(r"^## ", text, flags=re.M)[1:]}
    # The flags' one-line accounts sit above each flag's rules on the page.
    says = {r[0]: r[1] for r in (
        [c.strip() for c in line.strip("| ").split("|")] for line in sections["The flags"].splitlines()
        if line.startswith("|")) if r[0] in {name for _, name, _ in FLAGS}}
    if len(says) != len(FLAGS):
        sys.exit(f"{GUIDE}: 'The flags' must describe all {len(FLAGS)} flags")

    def html(names):
        body = docview.render("\n".join(sections[n] for n in names), GUIDE)[1]
        return re.sub(r'href="(?!http)[^"]*?([\w-]+\.md)[^"]*"',
            r'href="https://github.com/iradspinner/pokeplatinum/blob/oxide/docs/oxide/battle-ai/\1"', body)

    page = (ROOT / "tools/oxide/ai_lookup_page.html").read_text(encoding="utf-8")
    page = page.replace("<!--SWITCHING-->", html(SWITCHING))
    page = page.replace("<!--SCORING-->", html([n for n in sections if n not in SWITCHING and n != "The flags"]))
    page = page.replace("/*FLAGTEXT*/{}", json.dumps(says))
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "index.html").write_text(page, encoding="utf-8")
    (folder / "data.json").write_text(json.dumps(page_data(), ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8")


# ---------------------------------------------------------------- the self-check

class Battle:
    """A made-up battle that answers every question, and never contradicts itself."""

    def __init__(self, dice, answers):
        self.dice, self.answers, self.held = dice, answers, {}

    def one(self, key, pick):
        if key not in self.held:
            self.held[key] = pick()
        return self.held[key]

    def true(self, c):
        name = c[0]
        if name.startswith(("IfHPPercent", "IfStatStage")):
            hp = name.startswith("IfHP")
            n = int(c[-1])
            have = self.one((name[:9], *c[1:-1]), lambda: self.dice.randint(0, 100 if hp else 12))
            return {"LessThan": have < n, "GreaterThan": have > n, "EqualTo": have == n}[name[11:]]
        if name == "val" and c[2] == "eq":
            return self.one(c[1], lambda: self.dice.choice(self.answers[c[1]])) == c[3]
        return self.one(c, lambda: self.dice.random() < 0.5)

    def holds(self, e):
        if e[0] in ("is", "not"):
            return self.true(e[1]) == (e[0] == "is")
        return (any if e[0] == "any" else all)(self.holds(p) for p in e[1])


def odds_from_graph(nodes, i, battle):
    """Every total the rules can add to the score, with its chance."""
    n = nodes[i]
    if n[0] == "end":
        return {0: Fraction(1)}
    if n[0] == "mark":
        return odds_from_graph(nodes, n[1], battle)
    if n[0] == "add":
        return {t + n[1]: p for t, p in odds_from_graph(nodes, n[2], battle).items()}
    if n[0] == "if":
        return odds_from_graph(nodes, n[2] if battle.true(n[1]) else n[3], battle)
    out = {}
    for side, p in ((n[2], n[1]), (n[3], 1 - n[1])):
        for t, q in odds_from_graph(nodes, side, battle).items():
            out[t] = out.get(t, 0) + p * q
    return out


def odds_from_lines(lines, battle):
    """The same, by reading the written rules from top to bottom as a person would."""

    def body(k, depth):
        """Where the block that starts at line k and sits at this depth ends."""
        while k < len(lines) and lines[k][0] >= depth:
            k += 1
        return k

    def run(k, depth, total):
        """Read on from line k. Returns {(total, stopped): chance} for this block."""
        if k >= len(lines) or lines[k][0] < depth:
            return {(total, False): Fraction(1)}
        _, kind, v = lines[k]
        if kind == "stop":
            return {(total, True): Fraction(1)}
        if kind == "add":
            return run(k + 1, depth, total + v)
        # An if, with any "otherwise if" and "otherwise" that belong to it.
        arms, at = [], k
        while True:
            _, kind, v = lines[at]
            end = body(at + 1, depth + 1)
            arms.append((kind, v, at + 1))
            at = end
            if kind == "else" or at >= len(lines) or lines[at][0] != depth or lines[at][1] not in ("elif", "else"):
                break
        out, left = {}, Fraction(1)

        def take(res, p):
            for (t, stopped), q in res.items():
                if stopped:
                    out[t, True] = out.get((t, True), 0) + p * q
                else:
                    for key, r in run(at, depth, t).items():
                        out[key] = out.get(key, 0) + p * q * r

        for kind, v, start in arms:
            p = v if kind == "chance" else Fraction(int(kind == "else" or battle.holds(v)))
            if p and left:
                take(run(start, depth + 1, total), left * p)
            left *= 1 - p
        if left:
            take({(total, False): Fraction(1)}, left)
        return out

    totals = {}
    for (t, _), p in run(0, 0, 0).items():
        totals[t] = totals.get(t, 0) + p
    return totals


def check(tries):
    """The written rules must give the same odds as the script's own graph."""
    import random
    dice = random.Random(1)
    bad = count = 0
    for ref in (None, "main"):
        game = Game(ref)
        w = Writer(game)
        roots = {}
        for move in game.moves:
            for _, flag, label in FLAGS:
                for mode in MODES:
                    roots.setdefault(game.rules(move, label, mode), (move, flag, mode))
        answers = {}
        for n in game.graph.nodes:
            if n[0] == "if" and n[1][0] == "val" and n[1][2] == "eq":
                answers.setdefault(n[1][1], ["something else"]).append(n[1][3])
        for root, where in roots.items():
            lines = w.plan(root)
            w.say.mode = where[2]
            w.write(root)
            for k, line in enumerate(lines):
                if line[1] in ("if", "elif", "else", "chance") and (k + 1 == len(lines) or lines[k + 1][0] <= line[0]):
                    print("empty branch:", *where)
                    bad += 1
            for _ in range(tries):
                battle = Battle(dice, answers)
                count += 1
                if odds_from_graph(game.graph.nodes, root, battle) != odds_from_lines(lines, battle):
                    print("odds differ:", *where)
                    bad += 1
                    break
    print(f"{count} made-up battles read both ways, {bad} faults")
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ref", help="read this git ref in place of the working tree")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show")
    s.add_argument("move")
    s.add_argument("--mode", choices=MODES, default="singles")
    s.add_argument("--flag")
    j = sub.add_parser("page")
    j.add_argument("folder")
    c = sub.add_parser("check")
    c.add_argument("--tries", type=int, default=40)
    args = ap.parse_args()
    if args.cmd == "check":
        sys.exit(1 if check(args.tries) else 0)
    if args.cmd == "page":
        write_page(args.folder)
        return
    game = Game(args.ref)
    if args.cmd == "show":
        key = "MOVE_" + re.sub(r"\W+", "_", args.move.strip().upper())
        w = Writer(game)
        w.say.mode = args.mode
        for short, name, label in FLAGS:
            if args.flag and args.flag != short:
                continue
            lines = w.write(game.rules(key, label, args.mode))
            print(f"== {name}\n{as_text(lines, w.say) or '(no rule)'}\n")


if __name__ == "__main__":
    main()
