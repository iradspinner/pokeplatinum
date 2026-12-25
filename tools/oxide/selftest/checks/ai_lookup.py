"""The AI lookup page (tools/oxide/ai_lookup.py), held against the game's own AI.

For every move, the real AI scores it on the first turn of a battle whose state
is known, one AI flag at a time. The lookup's rules are then read for the same
state, and the score must be one of the totals they allow. A question the check
cannot answer for itself, such as the damage estimate, is let go either way.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools/oxide"))

import ai_lookup  # noqa: E402
from engine import mon  # noqa: E402
from harness import check  # noqa: E402

GAME = None


def game():
    global GAME
    if GAME is None:
        from encounters import pokedex
        GAME = ai_lookup.Game()
        GAME.chart = pokedex.type_chart(str(ROOT))
    return GAME


class Side:
    """What is true of one Pokemon as the battle opens."""

    def __init__(self, species, types, ability, sure, hp=100, status=None, item="ITEM_NONE", gender=None, moves=()):
        self.species, self.types, self.ability, self.sure = species, types, ability, sure
        self.hp, self.status, self.item, self.gender, self.moves = hp, status, item, gender, moves


STATUS = {"SLEEP": ("MON_CONDITION_SLEEP", "MON_CONDITION_ANY"),
    "BURN": ("MON_CONDITION_BURN", "MON_CONDITION_ANY", "MON_CONDITION_FACADE_BOOST")}
# True of nobody on the first turn of a battle of two lone Pokemon.
NEVER = ("IfVolatileStatus", "IfMoveEffect", "IfSideCondition", "IfFieldConditionsMask", "IfHoldEffectActive",
    "IfTargetIsTaunted", "IfWishIsPending", "IfBattlerUnderEffect", "IfPartyMemberStatus", "IfPartyMemberDealsMoreDamage",
    "IfAnyPartyMemberIsWounded", "IfAnyPartyMemberUsedPP", "IfCanUseLastResort", "IfActivatedFlashFire",
    "IfMoldBreakerIgnores", "raised", "darkprank", "IfBattlerKnowsPriorityMove")


def answer(c, move, user, target, faster):
    """True, False, or None where this check cannot tell."""
    who = {"AI_BATTLER_ATTACKER": user, "AI_BATTLER_DEFENDER": target}
    name = c[0]
    if name in NEVER:
        return False
    if name == "drawn":
        return True
    if name.startswith("IfHPPercent"):
        side = who.get(c[1])
        if side is None:
            return None
        return {"LessThan": side.hp < int(c[2]), "GreaterThan": side.hp > int(c[2]), "EqualTo": side.hp == int(c[2])}[name[11:]]
    if name.startswith("IfStatStage"):
        return {"LessThan": 6 < int(c[3]), "GreaterThan": 6 > int(c[3]), "EqualTo": int(c[3]) == 6}[name[11:]]
    if name == "IfStatus":
        return c[2] in STATUS.get(who[c[1]].status, ()) if c[1] in who else None
    if name == "IfMoveKnown":
        return c[2] in who[c[1]].moves if c[1] in who else None
    if name == "IfMoveEffectKnown":
        return any(game().moves[m]["effect"]["type"] == c[2] for m in who[c[1]].moves) if c[1] in who else None
    if name == "IfSpeedCompareEqualTo":
        return c[1] == ("COMPARE_SPEED_FASTER" if faster else "COMPARE_SPEED_SLOWER")
    if name == "IfHeldItemEqualTo":
        return who[c[1]].item == c[2] if c[1] in who else None
    if name == "IfLevel":
        return False
    if name != "val":
        return None

    load, op, v = c[1:]
    side = who.get(load[1]) if len(load) > 1 else None
    if load[0] == "LoadBattlerAbility" and side:
        return (side.ability == v) if op == "eq" else (side.ability in game().tables[v])
    if load[0] == "CheckBattlerAbility" and side:
        return ("AI_HAVE" if side.ability == load[2] else "AI_NOT_HAVE") == v
    if load[0] == "LoadTypeFrom" and "PARTNER" not in load[1]:
        t = (user if "ATTACKER" in load[1] else target).types[int(load[1][-1]) - 1]
        return t == v if op == "eq" else t in game().tables[v]
    if load[0] == "FlagBattlerIsType" and side:
        return (load[2] in side.types) == (v in ("AI_HAVE", "TRUE", "1"))
    if load[0] == "LoadCurrentWeather":
        return v == "AI_WEATHER_CLEAR"
    zero = ("CountAlivePartyBattlers", "LoadTurnCount", "LoadProtectChain", "LoadStockpileCount", "LoadSpikesLayers",
        "DiffStatStages", "SumPositiveStatStages")
    if load[0] in zero:
        return {"eq": 0 == int(v), "gt": 0 > int(v), "lt": 0 < int(v)}[op]
    if load[0] == "LoadIsFirstTurnInBattle":
        return v in ("TRUE", "1")
    if load[0] == "LoadGender" and side and side.gender:
        return v == side.gender
    if load[0] in ("LoadBattlerPreviousMove", "LoadRecycleItem"):
        return op == "eq" and v in ("MOVE_NONE", "ITEM_NONE")
    if load[0] == "LoadPowerOfLoadedMove":
        return op != "gt" and v == "0"
    if load[0] == "LoadHeldItem" and side:
        return side.item == v if op == "eq" else side.item in game().tables[v]
    if load[0] == "LoadHeldItemEffect" and side and side.item == "ITEM_NONE":
        return op == "eq" and v == "HOLD_EFFECT_NONE"
    return None


def totals(root, ask):
    """Every total the rules can reach, with unknown answers taken both ways."""
    nodes = game().graph.nodes
    memo = {}

    def go(i):
        if i not in memo:
            n = nodes[i]
            if n[0] == "end":
                memo[i] = {0}
            elif n[0] == "mark":
                memo[i] = go(n[1])
            elif n[0] == "add":
                memo[i] = {t + n[1] for t in go(n[2])}
            else:
                known = ask(n[1]) if n[0] == "if" else None
                memo[i] = (go(n[2]) if known is not False else set()) | (go(n[3]) if known is not True else set())
        return memo[i]
    return go(root)


# The states tried: who the AI has, who it faces, and who is faster.
STATES = {
    "fresh": (dict(species="chansey", ability="serene grace"), Side("chansey", ("TYPE_NORMAL",) * 2, "ABILITY_SERENE_GRACE", True),
        dict(species="mew", ability="synchronize"), Side("mew", ("TYPE_PSYCHIC",) * 2, "ABILITY_SYNCHRONIZE", True, moves=()), False),
    # Weavile on 65 of 145 HP, and Spiritomb asleep on 43 of 148.
    "hurt": (dict(species="weavile", ability="inner focus", hp=65), Side("weavile", ("TYPE_DARK", "TYPE_ICE"), "ABILITY_INNER_FOCUS", True, hp=44),
        dict(species="spiritomb", ability="pressure", hp=43, status=3), Side("spiritomb", ("TYPE_GHOST", "TYPE_DARK"), "ABILITY_PRESSURE", True, hp=29, status="SLEEP"), True),
}


def sweep(play, state, bit, moves, seeds=1):
    """Plays the moves four at a time and yields (move, score, the totals allowed)."""
    g = game()
    foe, user, player, target, faster = STATES[state]
    label = ai_lookup.FLAGS[bit][2]
    for at in range(0, len(moves), 4):
        four = moves[at:at + 4]
        slots = [m[5:].replace("_", " ").lower() for m in four]
        user.moves = tuple(four)
        for seed in range(1, seeds + 1):
            r = play(mon(player["species"], ["splash"], **{k: v for k, v in player.items() if k != "species"}),
                mon(foe["species"], slots, **{k: v for k, v in foe.items() if k != "species"}), 1 << bit, seed)
            got = r.ai_scores(1)
            for k, move in enumerate(four):
                can = totals(g.rules(move, label, "singles"), lambda c: ask(c, move, user, target, faster, label))
                yield move, got and got[k], can


def ask(c, move, user, target, faster, label):
    if c[0] == "IfMoveEffectivenessEquals":
        m = game().moves[move]
        if move in VARYING:
            return None
        x = 1.0
        for d in dict.fromkeys(target.types):
            x *= game().chart.get((m["type"][5:], d[5:]), 1.0)
        return {"TYPE_MULTI_IMMUNE": 0, "TYPE_MULTI_QUARTER_DAMAGE": .25, "TYPE_MULTI_HALF_DAMAGE": .5,
            "TYPE_MULTI_DOUBLE_DAMAGE": 2, "TYPE_MULTI_QUADRUPLE_DAMAGE": 4}[c[1]] == x
    return answer(c, move, user, target, faster)


# Moves whose type is worked out in battle.
VARYING = {"MOVE_HIDDEN_POWER", "MOVE_NATURAL_GIFT", "MOVE_JUDGMENT", "MOVE_WEATHER_BALL"}


@check("guide/lookup", "The AI lookup's rules allow every score the game's AI gives")
def lookup(t):
    # Every move, flag and state has been played this way (2026-12-24); a run of the kit tries a spread of them.
    # Belch cannot be chosen before a Berry is eaten, so it starts at 0.
    moves = sorted(m for m in game().moves if game().name(m).strip("- ") and m != "MOVE_BELCH")
    wrong, tried = [], 0
    for n, (state, bit) in enumerate((("fresh", 0), ("fresh", 2), ("hurt", 0), ("hurt", 2), ("hurt", 8), ("fresh", 7))):
        play = lambda player, foe, ai, seed: t.fight(player, foe, [1], trainer=True, ai_foe=True, ai=ai, seed=seed)
        for move, score, can in sweep(play, state, bit, moves[n * 11::58]):
            tried += 1
            if score is None or score - 100 not in can:
                wrong.append(f"{move} scored {score}, the rules allow {sorted(can)}")
    t.ok(tried >= 70 and not wrong, f"{tried} moves scored" + "".join("; " + w for w in wrong))
