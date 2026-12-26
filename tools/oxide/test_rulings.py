#!/usr/bin/env python3
"""Test the game's data against Ian's standing rulings.

Platinum Oxide project. The gate runs this on every landing that touches the
game's data (Ian, 2026-12-24: "Every landing, plus a weekly page"), so a
landing cannot quietly undo something he decided. It covers the rulings in
.claude/rules/ and docs/oxide/rulings-detail.md that a script can test:
exact numbers, bans, and things that exist once. A ruling that takes
judgement is left out on purpose, because a check that needs arguing with
costs more than it gives. So are the rulings another check already covers:
level caps (test_level_caps), weather moves (test_weather_moves), swarms, the
Radar and dual slots (the encounter lint), and the reward table's copies
(test_place_rewards).

Breaks that already stood when this was written are in rulings_known.tsv with
the reason each is still there. A break in that list is counted, not failed; a
new one fails. When a listed one is fixed, the gate warns until its line goes.

    python3 tools/oxide/test_rulings.py            # the check, exit 1 on a new break
    python3 tools/oxide/test_rulings.py --known    # also print the listed breaks
    python3 tools/oxide/test_rulings.py --prune    # drop the listed breaks now fixed
    python3 tools/oxide/test_rulings.py --root DIR # check another checkout's res/, include/ and src/

To add a rule, write a function that yields (subject, what is wrong) and list
it in RULES. When Ian changes a ruling, change its rule here in the same
commit. Reads the tree only, in about two seconds.
"""
import argparse
import collections
import glob
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
KNOWN = os.path.join(HERE, "rulings_known.tsv")

OHKO = {"MOVE_FISSURE", "MOVE_GUILLOTINE", "MOVE_HORN_DRILL", "MOVE_SHEER_COLD"}
# Off every list the player can reach (Ian, 2026-10-06).
PLAYER_BANNED = OHKO | {"MOVE_PROTECT", "MOVE_DETECT", "MOVE_DOUBLE_TEAM"}
# Ian's removals from the TM list (2026-09-28).
NOT_TMS = {"MOVE_" + m for m in (
    "PROTECT DOUBLE_TEAM SUNNY_DAY RAIN_DANCE SANDSTORM HAIL THIEF SNATCH SKILL_SWAP FOCUS_PUNCH "
    "SUBSTITUTE DREAM_EATER SWORDS_DANCE EMBARGO").split()}
# Partners fight beside the player, so the rulings on enemy teams pass them by.
PARTNERS = ("TRAINER_CHERYL_", "TRAINER_MIRA_", "TRAINER_RILEY_", "TRAINER_MARLEY_", "TRAINER_BUCK_")

# Move numbers Ian set by name: (power, accuracy, PP), None where he set none.
MOVES = {
    "thrash": (120, None, None), "petal_dance": (100, None, None), "outrage": (140, None, None),
    "uproar": (100, None, None), "raging_fury": (120, None, None),
    "hyper_beam": (180, 100, None), "giga_impact": (180, 100, None), "rock_wrecker": (180, 100, None),
    "roar_of_time": (180, 100, None), "blast_burn": (None, 95, None), "frenzy_plant": (None, 95, None),
    "hydro_cannon": (None, 95, None), "sky_attack": (120, None, None), "dig": (60, None, None),
    "dive": (80, None, None), "bone_rush": (25, 100, None), "fury_cutter": (10, None, None),
    "triple_kick": (20, None, None), "poison_fang": (90, None, None), "pursuit": (60, None, None),
    "spite": (None, None, 5), "sweet_scent": (None, None, 2), "defog": (None, None, 1),
    # Generation 4's accuracy, kept on purpose.
    "spore": (None, 100, None), "sleep_powder": (None, 75, None), "hypnosis": (None, 60, None),
    "sing": (None, 55, None), "grass_whistle": (None, 55, None), "lovely_kiss": (None, 75, None),
    "dark_void": (None, 80, None), "stun_spore": (None, 75, None), "poison_powder": (None, 75, None),
    "thunder_wave": (None, 100, None), "swagger": (None, 90, None),
}
# One turn, and no turn lost to recharge (Ian, 2026-10-06).
ONE_TURN = ("thrash petal_dance outrage uproar raging_fury hyper_beam giga_impact rock_wrecker "
            "roar_of_time blast_burn frenzy_plant hydro_cannon sky_attack dig dive").split()
SLOW_EFFECT = re.compile(r"RECHARGE|CONTINUE|CHARGE_TURN|RAMPAGE|UPROAR|LOCK|SKY_ATTACK|_DIG|_DIVE")

# Abilities Ian placed by name. "regular" is one of the first two slots, which
# the player rolls; "hidden" is the third, which only trainers' Pokemon have.
ABILITIES = [
    ("sylveon", "PIXILATE", "regular"), ("talonflame", "GALE_WINGS", "regular"),
    ("toucannon", "SHEER_FORCE", "regular"), ("arboliva", "HARVEST", "regular"),
    ("glaceon", "ICE_SCALES", "regular"),
    ("pelipper", "DRIZZLE", "hidden"), ("torkoal", "DROUGHT", "hidden"),
    ("solrock", "DROUGHT", "hidden"), ("greninja", "PROTEAN", "hidden"),
]
# Abilities that set, change or end weather, and the three legendaries that
# keep one in a regular slot because the player never gets them.
WEATHER = {"DRIZZLE", "DROUGHT", "SAND_STREAM", "SNOW_WARNING", "SAND_SPIT", "CLOUD_NINE", "AIR_LOCK",
           "DELTA_STREAM", "DESOLATE_LAND", "PRIMORDIAL_SEA", "ORICHALCUM_PULSE"}
NEVER_OWNED = {"kyogre", "groudon", "rayquaza"}

# Items the player never gets, and those with a fixed number of places.
MINT = re.compile(r"ITEM_\w+_MINT$")
NEVER_ITEMS = re.compile(r"ITEM_(LIFE_ORB|CHOICE_(BAND|SCARF|SPECS)|FOCUS_SASH|GOLD_BOTTLE_CAP|"
                         r"HP_UP|PROTEIN|IRON|CALCIUM|ZINC|CARBOS)$")
MINT_PLACES = {"scripts_restaurant", "scripts_game_corner", "scripts_victory_road_1f_room_2"}
CAP_PLACES = {"scripts_pal_park_lobby"}


class Tree:
    """The parts of a checkout the rules read, each read once."""

    def __init__(self, root):
        self.root = root
        self.edits = {}     # text read in place of a file's own, for plant_breaks
        self.species = {os.path.relpath(os.path.dirname(p), os.path.join(root, "res/pokemon")): self.json(p)
                        for p in self.glob("res/pokemon/**/data.json")}
        self.moves = {os.path.basename(os.path.dirname(p)): self.json(p)
                      for p in self.glob("res/moves/*/data.json")}
        self.scripts = {os.path.basename(p)[:-2]: without_testkit(self.read(p))
                        for p in self.glob("res/field/scripts/*.s")}
        self.events = {os.path.basename(p)[:-5]: self.json(p) for p in self.glob("res/field/events/*.json")}
        self.item_names = self.read("generated/items.txt").split()
        self.trainers = self.enemies()

    def glob(self, pattern):
        return sorted(glob.glob(os.path.join(self.root, pattern), recursive=True))

    def read(self, path):
        if path in self.edits:
            return self.edits[path]
        with open(os.path.join(self.root, path), encoding="utf-8") as f:
            return f.read()

    def json(self, path):
        return json.loads(self.read(path))

    def enemies(self):
        """{constant: its data} for every trainer a map or a script battles.
        Left out: partners, the maids (a service for experience, not a fight),
        and leaders' rematches, which are out of the first run."""
        order = self.read("generated/trainers.txt").split()
        fought = set()
        for text in self.scripts.values():
            for operands in re.findall(r"^\s*Start(?:Trainer|First|Tag)Battle\s+([\w ,]+)$", text, re.M):
                for t in (t.strip() for t in operands.split(",")):
                    fought.add(order[int(t)] if t.isdigit() and int(t) < len(order) else t)
        # A trainer on the map names itself where a script number would go.
        for ev in self.events.values():
            fought.update(o["script"] for o in ev.get("object_events", []) if isinstance(o.get("script"), str))
        out = {}
        for path in self.glob("res/trainers/data/*.json"):
            const = "TRAINER_" + os.path.basename(path)[:-5].upper()
            if const not in fought or const.startswith(PARTNERS) or "REMATCH" in const:
                continue
            t = self.json(path)
            if t.get("party") and t.get("class") != "TRAINER_CLASS_MAID":
                out[const] = t
        return out

    def flags(self):
        """{flag name: its number}, numbered as the build numbers them: one
        past the name before, unless set to a number or an earlier name."""
        out, nxt = {}, 0
        for line in self.read("generated/vars_flags.txt").split("\n"):
            name, _, expr = (s.strip() for s in line.partition("="))
            if name:
                out[name] = nxt if not expr else out[expr] if expr in out else int(expr, 0)
                nxt = out[name] + 1
        return out

    def items(self):
        """[(item, where)] for everything the player can pick up, be given,
        buy, win or take from a wild Pokemon. The Battle Frontier is out of
        scope (Ian, 2026-12-22), so its scripts and counters are not read."""
        out = []

        def add(token, where):
            out.append((self.item_names[int(token)] if token.isdigit() else token, where))
        balls = dict(re.findall(r"^VisibleItems_Entry(\d+):\n\s*SetVarFromValue VAR_0x8008, (\w+)",
                                self.scripts["scripts_visible_items"], re.M))
        for name, ev in self.events.items():
            for obj in ev.get("object_events", []):
                n = obj.get("script")
                if isinstance(n, int) and 7000 <= n < 8000 and str(n - 7000) in balls:
                    add(balls[str(n - 7000)], name)
        # A hidden item left out of every map stays in the table, so only the
        # placed ones count: their sign's script is 8000 plus their flag's place.
        flags = self.flags()
        hidden = {flags[flag] - flags["HIDDEN_ITEM_FLAGS_START"]: item for item, flag in
                  re.findall(r"HIDDEN_ITEM_ENTRY\((ITEM_\w+),\s*\d+,\s*\d+,\s*(FLAG_\w+)\)",
                             self.read("include/data/field/hidden_items.h"))}
        for name, ev in self.events.items():
            for bg in ev.get("bg_events", []):
                n = bg.get("script")
                if bg.get("type") == 2 and isinstance(n, int) and n - 8000 in hidden:
                    add(hidden[n - 8000], f"{name}, hidden")
        for name, text in self.scripts.items():
            if name == "scripts_visible_items" or re.search(r"battle_(frontier|tower|hall|castle|arcade|factory|park)",
                                                            name):
                continue
            for token in re.findall(r"^\s*(?:(?:Set|Add)Var(?:FromValue)?\s+VAR_0x800\w,|AddItem)\s*(ITEM_\w+)",
                                    text, re.M):
                add(token, name)
            # The generated scripts write items as numbers, which only a give
            # command tells from any other number.
            last = None
            for line in text.splitlines():
                m = re.match(r"\s*(?:SetVar(?:FromValue)?\s+(?:VAR_0x8004|32772),|AddItem)\s*(\w+)", line)
                if m and "AddItem" in line and m.group(1).isdigit() and int(m.group(1)) < len(self.item_names):
                    add(m.group(1), name)
                elif m:
                    last = m.group(1)
                elif last and last.isdigit() and re.match(
                        r"\s*(?:Common_GiveItemQuantity|CallCommonScript\s+(?:2044|2016|0x7FC|0x7E0)\s*$)", line):
                    add(last, name)
        for path in ("include/data/mart_items.h", "include/data/pickup.h",
                     "include/data/nuzlocke_spin_tables.h", "src/scrcmd_game_corner_prize.c"):
            for item in re.findall(r"\bITEM_\w+", self.read(path)):
                add(item, os.path.basename(path))
        for name, sp in self.species.items():
            for item in (sp.get("held_items") or {}).values():
                if isinstance(item, str):
                    add(item, f"wild {name}")
        return out


def without_testkit(text):
    """A script without the lines only the test kit's ROM has."""
    out, depth, kit = [], 0, None
    for line in text.splitlines():
        word = line.strip()
        if re.match(r"#\s*if", word):
            depth += 1
            if kit is None and "OXIDE_TESTKIT" in word:
                kit = depth
        if kit is None:
            out.append(line)
        if re.match(r"#\s*else", word) and kit == depth:
            kit = None
        elif re.match(r"#\s*endif", word):
            if kit == depth:
                kit = None
            depth -= 1
    return "\n".join(out)


def repeated(values):
    return sorted(v for v, n in collections.Counter(values).items()
                  if n > 1 and v not in (None, "ITEM_NONE"))


def moves_of(mon):
    return [m for m in mon.get("moves") or [] if m != "MOVE_NONE"]


# ---------------------------------------------------------------- the rules
def trainer_ohko(t):
    for name, tr in t.trainers.items():
        found = sorted({(m["species"][8:], mv[5:]) for m in tr["party"] for mv in moves_of(m) if mv in OHKO})
        if found:
            yield name, ", ".join(f"{sp} has {mv}" for sp, mv in found)


def trainer_items(t):
    for name, tr in t.trainers.items():
        twice = repeated(m.get("item") for m in tr["party"])
        if twice:
            yield name, "held twice: " + ", ".join(twice)


def trainer_natures(t):
    for name, tr in t.trainers.items():
        twice = repeated(m.get("nature") for m in tr["party"])
        if twice:
            yield name, "used twice: " + ", ".join(twice)


def trainer_by_hand(t):
    for name, tr in t.trainers.items():
        gaps = [f"{m['species'][8:]} lacks " + " and ".join(what)
                for m in tr["party"]
                for what in [[w for w, there in (("moves", moves_of(m)), ("a nature", m.get("nature")),
                                                 ("an item", m.get("item") not in (None, "ITEM_NONE")))
                              if not there]] if what]
        if gaps:
            yield name, ", ".join(gaps)


def player_moves(t):
    for name, sp in t.species.items():
        ls = sp.get("learnset") or {}
        found = {mv for _, mv in ls.get("by_level", []) if mv in PLAYER_BANNED} | \
            {mv for mv in ls.get("by_tutor", []) if mv in PLAYER_BANNED}
        if found:
            yield name, "learns " + ", ".join(sorted(found))


def tm_list(t):
    for line in t.read("docs/oxide/tm-list.tsv").splitlines()[1:]:
        tm, move = line.split("\t")[:2]
        if move in NOT_TMS | OHKO | {"MOVE_DETECT"}:
            yield tm, f"teaches {move}"


def move_numbers(t):
    for name, want in MOVES.items():
        mv = t.moves[name]
        wrong = [f"{field} is {mv[field]}, Ian set {w}"
                 for field, w in zip(("power", "accuracy", "pp"), want) if w is not None and mv[field] != w]
        if wrong:
            yield name, "; ".join(wrong)


def move_turns(t):
    for name in ONE_TURN:
        effect = t.moves[name]["effect"]["type"]
        if SLOW_EFFECT.search(effect.replace("BATTLE_EFFECT", "")):
            yield name, f"takes more than one turn again ({effect})"


def multi_hit(t):
    for name, mv in t.moves.items():
        if mv["effect"]["type"] == "BATTLE_EFFECT_MULTI_HIT" and mv["power"] != 25:
            yield name, f"is {mv['power']} a hit, not 25"


def setup_pp(t):
    # The list of which effects raise and lower stats is the learnset study's.
    sys.path.insert(0, ROOT)
    from tools.oxide.balance import learncheck as lc
    for name, mv in t.moves.items():
        const, effect = "MOVE_" + name.upper(), mv["effect"]["type"][len("BATTLE_EFFECT_"):]
        if mv["class"] != "CLASS_STATUS":
            continue
        if (effect in lc.SETUP_EFFECTS or const in lc.SETUP_BY_NAME) and const not in lc.SETUP_BORDERLINE:
            if not 1 <= mv["pp"] <= 3:
                yield name, f"raises stats at {mv['pp']} PP, not 1 to 3"
        elif effect in lc.LOWERING_EFFECTS and const not in lc.LOWERING_EXACT and const not in lc.LOWERING_AS_IS:
            if not 3 <= mv["pp"] <= 6:
                yield name, f"lowers stats at {mv['pp']} PP, not 3 to 6"


def named_abilities(t):
    for species, ability, slot in ABILITIES:
        have = [a[len("ABILITY_"):] for a in t.species[species]["abilities"]]
        if ability not in (have[:2] if slot == "regular" else have[2:]):
            yield species, f"should have {ability} as a {slot} ability, has {have}"


def weather_abilities(t):
    for name, sp in t.species.items():
        found = {a[len("ABILITY_"):] for a in sp["abilities"][:2]} & WEATHER
        if found and name.split(os.sep)[0] not in NEVER_OWNED:
            yield name, f"has {', '.join(sorted(found))} in a regular slot (if the player can never own it, " \
                        "add it to NEVER_OWNED)"


def hidden_gifts(t):
    for name, text in t.scripts.items():
        if re.search(r"GiveHiddenAbility|FLAG_NEXT_MON_HIDDEN_ABILITY", text):
            yield name, "gives the player a Pokemon with its hidden ability"


def named_levels(t):
    levels = [lv for lv, mv in t.species["gabite"]["learnset"]["by_level"] if mv == "MOVE_EARTHQUAKE"]
    if levels != [66]:
        yield "gabite", f"learns Earthquake at {levels}, not 66"
    early = [lv for lv, mv in t.species["charmander"]["learnset"]["by_level"] if mv == "MOVE_DRAGON_RAGE"]
    if early:
        yield "charmander", f"learns Dragon Rage at {early}"


def wild_evolution_items(t):
    # Every item some evolution uses, read from the evolutions themselves, so a
    # new line's stone is covered the day it goes in.
    evolving = {part for sp in t.species.values() for evolution in sp.get("evolutions") or []
                for part in evolution if str(part).startswith("ITEM_")}
    for name, sp in t.species.items():
        held = sorted(evolving & set((sp.get("held_items") or {}).values()))
        if held:
            yield name, "a wild one can hold " + ", ".join(held)


def named_evolutions(t):
    evolutions = t.species["skitty"]["evolutions"]
    if evolutions != [["EVO_LEVEL_KNOW_MOVE", "MOVE_CHARM", "SPECIES_DELCATTY"]]:
        yield "skitty", f"evolves by {evolutions}, not by levelling up knowing Charm"


def banned_items(t):
    for item, where in sorted(set(t.items())):
        if NEVER_ITEMS.match(item):
            yield f"{item} in {where}", "the player can get it"


def rare_items(t):
    for item, where in sorted(set(t.items())):
        if MINT.match(item) and where not in MINT_PLACES:
            yield f"{item} in {where}", "Mints come only from Dahlia, the restaurant's meal and Marley"
        if item == "ITEM_BOTTLE_CAP" and where not in CAP_PLACES:
            yield f"{item} in {where}", "Bottle Caps come only from Argenta"
    # Ace Trainer Jose and Palmer each give an Ability Patch, and Route 207's scientist
    # offers any one stone for saving Mira (Ian, 2026-12-25).
    for item, also in (("ITEM_ABILITY_PATCH", "scripts_route_224"), ("ITEM_ICE_STONE", "scripts_route_207")):
        places = sorted({w for i, w in t.items() if i == item} - {also})
        if len(places) != 1:
            yield item, f"should be in one place besides {also}, is in {places}"


RULES = [
    ("trainer-ohko", "no trainer has a one-hit KO move", trainer_ohko),
    ("trainer-items", "no team holds one item twice", trainer_items),
    ("trainer-natures", "no team uses one nature twice", trainer_natures),
    ("trainer-by-hand", "every enemy has its own moves, nature and item", trainer_by_hand),
    ("player-moves", "no Pokemon learns Protect, Detect, Double Team or a one-hit KO move", player_moves),
    ("tm-list", "the TMs Ian removed stay removed", tm_list),
    ("move-numbers", "the move numbers Ian set by name", move_numbers),
    ("move-turns", "the moves Ian made one turn stay one turn", move_turns),
    ("multi-hit", "every two-to-five-hit move is 25 a hit", multi_hit),
    ("setup-pp", "stat moves keep their low PP", setup_pp),
    ("named-abilities", "the abilities Ian placed by name", named_abilities),
    ("weather-abilities", "no regular ability controls weather", weather_abilities),
    ("hidden-gifts", "no script gives a hidden ability", hidden_gifts),
    ("named-levels", "Gabite's Earthquake at 66, no Dragon Rage on Charmander", named_levels),
    ("wild-evolution-items", "no wild Pokemon holds an evolution item", wild_evolution_items),
    ("named-evolutions", "Skitty evolves by levelling up knowing Charm", named_evolutions),
    ("banned-items", "no Life Orb, Choice item, Focus Sash, Gold Bottle Cap or vitamin to be had", banned_items),
    ("rare-items", "Mints, Caps, the Ability Patch and the Ice Stone only where Ian put them", rare_items),
]


def plant_breaks(t):
    """Break every ruling once in a tree held in memory. A rule that looks in
    the wrong place passes for ever, so main() checks that each one sees its
    planted break. Returns {rule: the subject it must report}."""
    name, tr = next((n, tr) for n, tr in t.trainers.items()
                    if len(tr["party"]) > 1 and n == "TRAINER_YOUNGSTER_TRISTAN")
    a, b = tr["party"][:2]
    a.update(moves=["MOVE_FISSURE"], item="ITEM_POTION", nature="NATURE_HARDY")
    b.update(moves=[], item="ITEM_POTION", nature="NATURE_HARDY")
    t.species["bidoof"]["learnset"]["by_level"].append([5, "MOVE_PROTECT"])
    t.species["bidoof"]["abilities"][0] = "ABILITY_DRIZZLE"
    t.species["sylveon"]["abilities"][:2] = ["ABILITY_CUTE_CHARM"] * 2
    t.species["gabite"]["learnset"]["by_level"].append([30, "MOVE_EARTHQUAKE"])
    t.species["beldum"]["held_items"]["rare"] = "ITEM_METAL_COAT"
    t.species["skitty"]["evolutions"] = [["EVO_USE_ITEM", "ITEM_MOON_STONE", "SPECIES_DELCATTY"]]
    t.moves["outrage"]["power"] = 120
    t.moves["hyper_beam"]["effect"]["type"] = "BATTLE_EFFECT_RECHARGE_AFTER"
    t.moves["bullet_seed"]["power"] = 10
    t.moves["swords_dance"]["pp"] = 20
    t.edits["docs/oxide/tm-list.tsv"] = "tm\tmove\nTM17\tMOVE_PROTECT\n"
    town = "scripts_jubilife_city"
    t.scripts[town] += ("\n    GiveHiddenAbility 0, VAR_RESULT\n    SetVar VAR_0x8004, ITEM_LIFE_ORB\n"
                        "    AddItem ITEM_BOLD_MINT, 1, VAR_RESULT\n")
    return {"trainer-ohko": name, "trainer-items": name, "trainer-natures": name, "trainer-by-hand": name,
            "player-moves": "bidoof", "tm-list": "TM17", "move-numbers": "outrage", "move-turns": "hyper_beam",
            "multi-hit": "bullet_seed", "setup-pp": "swords_dance", "named-abilities": "sylveon",
            "weather-abilities": "bidoof", "hidden-gifts": town, "named-levels": "gabite",
            "wild-evolution-items": "beldum", "named-evolutions": "skitty",
            "banned-items": f"ITEM_LIFE_ORB in {town}", "rare-items": f"ITEM_BOLD_MINT in {town}"}


def read_known(path=KNOWN):
    """{(rule, subject): why} of the breaks already known."""
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip() and not line.startswith("#"):
                rule, subject, why = line.rstrip("\n").split("\t")
                out[rule, subject] = why
    return out


def prune(fixed, path=KNOWN):
    with open(path, encoding="utf-8") as f:
        lines = f.readlines()
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(ln for ln in lines if ln.startswith("#") or tuple(ln.split("\t")[:2]) not in fixed)


def changed_bosses():
    """Labels of the story fights whose team this landing changes. A team Ian
    designed or has seen changes only through a question to him, and only a
    person can tell whether he was asked, so the gate says it and goes on."""
    diff = subprocess.run(["git", "-C", ROOT, "diff", "--name-only", "origin/oxide", "HEAD", "--",
                           "res/trainers/data"], capture_output=True, text=True)
    files = {"TRAINER_" + os.path.basename(p)[:-5].upper() for p in diff.stdout.split()}
    with open(os.path.join(HERE, "balance", "fights.json"), encoding="utf-8") as f:
        return [f["label"] for f in json.load(f)["fights"] if files & set(f["trainers"])]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Test the game's data against Ian's standing rulings.")
    ap.add_argument("--known", action="store_true", help="print the known breaks too")
    ap.add_argument("--prune", action="store_true", help="drop known breaks that are fixed")
    ap.add_argument("--root", default=ROOT, help="the checkout to test")
    args = ap.parse_args(argv)
    tree, known = Tree(os.path.abspath(args.root)), read_known()
    broken = Tree(tree.root)
    planted = plant_breaks(broken)
    failed, seen = 0, set()
    for rule, says, find in RULES:
        found = list(find(tree))
        new = [(s, w) for s, w in found if (rule, s) not in known]
        old = [(s, w) for s, w in found if (rule, s) in known]
        seen |= {(rule, s) for s, _ in found}
        blind = planted[rule] not in {s for s, _ in find(broken)}
        failed += bool(new or blind)
        if blind:
            print(f"  FAIL  the rule \"{rule}\" no longer sees a break planted for it: fix the rule")
        print(f"  {'FAIL' if new else 'ok  '}  {says}" + (f" ({len(old)} known)" if old else ""))
        for s, w in new:
            print(f"          NEW  {s}: {w}")
        if args.known:
            for s, w in old:
                print(f"          known  {s}: {w} [{known[rule, s]}]")
    fixed = set(known) - seen
    if fixed and args.prune:
        prune(fixed)
        print(f"dropped {len(fixed)} fixed lines from {os.path.relpath(KNOWN, ROOT)}")
    elif fixed:
        print(f"gate warning: {len(fixed)} known ruling breaks are fixed, so run "
              f"tools/oxide/test_rulings.py --prune: {', '.join(sorted(s for _, s in fixed)[:5])}")
    if args.root == ROOT:
        bosses = changed_bosses()
        if bosses:
            print(f"gate warning: this landing changes the teams of {', '.join(bosses)}; "
                  "each needs Ian's word first")
    if failed:
        print("A ruling is broken. Fix the data. If Ian changed his mind, change the rule here in the same commit; "
              "if he accepts this one break, add it to rulings_known.tsv with his words.")
    print(f"\n{len(RULES) - failed}/{len(RULES)} rulings " + ("passed" if not failed else "hold"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
