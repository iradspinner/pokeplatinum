"""The trainer team builder's model (build plan item 28, Ian, 2026-09-27).

Every trainer is one file under res/trainers/data/, which the packer
(tools/dataproc/src/trainerproc.c) turns into the game's trainer archives.
This module reads those files for the Trainers tab: a list of every trainer
with its split and level cap, and one trainer's team as the game builds it
in battle (nature, ability, gender and default moves come from
calc_trainers, which follows TrainerData_BuildParty).

The split is the balance tools' placement, read without building any party
so the whole list costs about three seconds once: a story fight's split from
fights.json, else the split the census places the trainer in
(balance/required.py, placements), else the maps that field it. A trainer
with no split (the dummies, and the slots no map fields) has no cap.
Each trainer's difficulty is the fight scorer's stored reading
(balance/pldifficulty.py); the tab never scores a team itself.

Saving (piece 3) edits the file's text field by field with jsonstyle, never
a reformat, so a change is an ordinary git diff. A save runs the trainer lint
first and refuses on an error, then runs the real packer over the folder it
wrote to and puts the file back if the packer refuses, and then registers
the trainer in trainers_diverged.json beside the base ROM importer, which
otherwise carries the base ROM's team back.
"""
import datetime
import functools
import json
import os
import re
import subprocess
import tempfile

from . import calc_trainers
from . import dex
from . import model
from . import pokedex
from .. import jsonstyle

DATA = ("res", "trainers", "data")
REGISTRY = ("tools", "oxide", "trainers_diverged.json")
PACKER = ("build", "tools", "dataproc", "trainerproc")
# A member's keys in the order the files keep them; a key a member lacks goes
# in after the nearest one before it that it has.
MEMBER_ORDER = ["species", "form", "level", "item", "moves", "iv_scale", "nature",
                "ball_seal", "ability", "gender"]
# The trainer's own fields the builder edits; the rest of the header is left
# as it is.
HEADER_EDITS = ("ai_flags", "double_battle")
CHOICE_ITEMS = {"ITEM_CHOICE_BAND", "ITEM_CHOICE_SPECS", "ITEM_CHOICE_SCARF"}
# enum TrainerMonAbility: 0 either ordinary slot by personality, 1 and 2 that
# slot, 3 the hidden ability (1832a346c).
ABILITY_CHOICES = {0: "either, by personality", 1: "slot 1", 2: "slot 2", 3: "hidden"}


def data_dir(root):
    """The trainer folder. OXIDE_TRAINERS_DIR points a test server at a
    scratch copy, so a save can be tried end to end without touching res/."""
    return os.environ.get("OXIDE_TRAINERS_DIR") or os.path.join(root, *DATA)


def registry_path(root):
    """The divergence registry, which OXIDE_TRAINERS_REGISTRY can point at a
    scratch copy alongside OXIDE_TRAINERS_DIR."""
    return os.environ.get("OXIDE_TRAINERS_REGISTRY") or os.path.join(root, *REGISTRY)


def path_of(root, stem):
    return os.path.join(data_dir(root), stem + ".json")


def stems(root):
    return sorted(f[:-5] for f in os.listdir(data_dir(root)) if f.endswith(".json"))


def load(root, stem):
    """The trainer's file as JSON. A stem is a file name, never a path. The
    Test Trainer's is outside the tree (testtrainer.py)."""
    if stem == calc_trainers.TEST_STEM:
        from . import testtrainer
        return testtrainer.state(root)["data"]
    if not stem or "/" in stem or "\\" in stem or stem.startswith("."):
        raise KeyError(stem)
    with open(path_of(root, stem), encoding="utf-8") as f:
        return json.load(f)


def _stamp(root):
    """Changes whenever a trainer file does, so the list is rebuilt after a save."""
    base = data_dir(root)
    return max(os.stat(os.path.join(base, f)).st_mtime_ns for f in os.listdir(base))


@functools.lru_cache(maxsize=1)
def split_map(root):
    """{stem: split or None}: a story fight's split, else the census's
    placement, else the trainer's map's."""
    from ..balance import data as bdata, required, splits as bsplits
    ids = calc_trainers._tables(root)["ids"]
    story = {}
    for fight in bdata.fights()["fights"]:
        for tr in fight["tr_ids"]:
            story.setdefault(tr, fight["split"])
    placed = required.placements()
    out = {}
    for stem in stems(root):
        tr = ids.get("TRAINER_" + stem.upper())
        if tr is None:
            out[stem] = None
            continue
        out[stem] = story.get(tr) or (placed.get(tr) or {}).get("split") \
            or bsplits.trainer_split(tr)
    return out


@functools.lru_cache(maxsize=1)
def caps():
    """{split: level cap}, the balance track's, which its tests hold to the engine's."""
    from ..balance import pool
    return dict(pool.caps())


def split_order():
    from ..balance import pool
    return list(pool.SPLITS)


@functools.lru_cache(maxsize=1)
def fought(root):
    """The stems of the trainers the player can battle before the Hall of
    Fame, mandatory and optional: the story bosses and every ordinary trainer
    the Alpha tab lists, so the two tabs agree. The rest of the 928 files are
    rematches (the Vs. Seeker is gone, and the game ends at the Hall of Fame),
    empty slots, trainers who only fight beside the player, and the Pokemon
    Center's visitors, hidden for alpha 1. Ian asked for them to be out of
    every search on 2026-12-26."""
    from . import alpha
    with open(os.path.join(root, alpha.FIGHTS), encoding="utf-8") as f:
        constants = {c for x in json.load(f)["fights"] for c in x["trainers"]}
    constants |= {r["trainer_id"] for r in alpha.ordinary(root) if r["split"] != "Post"}
    return frozenset(c[len("TRAINER_"):].lower() for c in constants) & frozenset(stems(root))


def listed(root=None):
    """summary's rows for the trainers a search offers: those who are fought."""
    root = root or model.repo_root()
    return [r for r in summary(root) if r["stem"] in fought(root)]


def summary(root=None):
    """One row per trainer file, rebuilt when a trainer file changes, each
    with its stored difficulty (or None) for the list to sort by."""
    root = root or model.repo_root()
    hard = stored_difficulty(root)
    rated = ratings(root)
    return [dict(r, difficulty=hard.get(r["stem"]), rating=rated.get(r["stem"])) for r in _summary(root, _stamp(root))]


# -- the difficulty number (Ian, 2026-10-07) ----------------------------------------
# One number per fight from the scorer's three, replacing the old fight-scale
# score: average faints plus 40 times the losing rate, at real odds, so
# losing one fight in ten weighs as four Pokemon lost and the win rate leads
# (docs/oxide/fight-difficulty-ranking.md has why 40; Ian approved it). The
# readings and the formula are the scoring track's (balance/pldifficulty.py
# and difficulty.json beside it): each key, a trainer constant or a story
# fight's key, holds one reading per team read, "oxide" (the trainer's own
# file), "study" (the Kaizo study's rewrite) or "kaizo" (Kaizo's own team).
# A reading counts for the trainer whose team it read; the tab shows the
# Oxide team's reading, else the study's, and never stores a number itself.

TEAM_ORDER = ("oxide", "study")


def difficulty_path(root):
    from ..balance import pldifficulty
    return os.environ.get("OXIDE_DIFFICULTY_FILE") or pldifficulty.PATH


def stored_difficulty(root=None):
    """{stem: {"difficulty", "unlucky", "won", "faints", "clean", "fights",
    "date", "team", "stale", "label", "key"}} for every trainer with an Oxide
    or study reading; {} while the scoring track's store does not exist."""
    root = root or model.repo_root()
    path = difficulty_path(root)
    if not os.path.exists(path):
        return {}
    return _stored_difficulty(root, path, os.stat(path).st_mtime_ns)


@functools.lru_cache(maxsize=2)
def _stored_difficulty(root, path, stamp):
    from ..balance import pldifficulty
    store = pldifficulty.load(path)
    out = {}
    for key, readings in (store.get("fights") or {}).items():
        for r in readings:
            if r.get("team") not in TEAM_ORDER or not r.get("trainer"):
                continue
            stem = r["trainer"][len("TRAINER_"):].lower()
            held = out.get(stem)
            if held and TEAM_ORDER.index(held["team"]) <= TEAM_ORDER.index(r["team"]):
                continue
            unlucky = r.get("unlucky")
            out[stem] = {"difficulty": round(pldifficulty.difficulty(r), 2),
                         "unlucky": round(pldifficulty.difficulty(unlucky), 2) if unlucky else None,
                         "won": r["won"], "faints": r["faints"], "clean": r.get("clean"),
                         "fights": r.get("fights"), "date": r.get("date"), "team": r["team"],
                         "stale": r.get("stale"), "label": r.get("label"), "key": key}
    return out


# -- the rating: every fight on one scale (Ian, 2026-12-26) ---------------------------
# What a fight costs a good player who walks in without having looked it up,
# from 0 to 100, simulated the same way for a Youngster and for Cynthia
# (balance/plrate.py, kept in ratings.json). The list shows and sorts by it. The
# reading above is another scale, the best six after practice, and stands beside
# it on a boss's card. The page keeps a rating to itself until the save has left
# its split behind (Ian, the same day).

def ratings(root=None):
    """{stem or pair key: {"score", "won", "faints", "clean", "fights",
    "estimate", "stale", "rank", "of", "date"}}; `rank` is its place among the
    `of` rated fights of its split, hardest first."""
    from ..balance import pldifficulty
    root = root or model.repo_root()
    path = os.environ.get("OXIDE_RATINGS_FILE") or pldifficulty.RATINGS
    if not os.path.exists(path):
        return {}
    return _ratings(root, path, os.stat(path).st_mtime_ns, _stamp(root))


@functools.lru_cache(maxsize=2)
def _ratings(root, path, _mtime, stamp):
    from ..balance import pldifficulty
    with open(path, encoding="utf-8") as f:
        kept = json.load(f)
    split = {r["stem"]: r["split"] for r in _summary(root, stamp) if r["stem"] in fought(root)}
    split.update({p["key"]: p["split"] or split.get(p["stems"][0]) for p in pair_entries()})
    out, by_split = {}, {}
    for key, r in kept["fights"].items():
        stems_ = key.split("+")
        if key not in split or not all(s in split for s in stems_):
            continue            # renamed or taken out since
        now = [pldifficulty.mark(load(root, s)) for s in stems_]
        out[key] = {"score": pldifficulty.score(r), "won": r["won"], "faints": r["faints"], "clean": r["clean"],
                    "fights": r["fights"], "estimate": r["estimate"], "stale": now != r["marks"], "date": kept["date"]}
        by_split.setdefault(split[key], []).append((-pldifficulty.difficulty(r), key))
    for rows in by_split.values():
        for n, (_d, key) in enumerate(sorted(rows), 1):
            out[key].update(rank=n, of=len(rows))
    return out


def versions(root):
    """{stem: which version it is} for every trainer of a story fight kept
    once per starter ("if you chose Turtwig", "Dawn, if you chose Turtwig"),
    so Barry's three rows on Route 201 can be told apart (Ian, 2026-10-07).
    The label is the Alpha tab's, so the two tabs agree."""
    from . import alpha
    with open(os.path.join(root, alpha.FIGHTS), encoding="utf-8") as f:
        fights = json.load(f)["fights"]
    out = {}
    for fight in fights:
        if len(fight["trainers"]) > 1 and not fight.get("tag"):
            for c in fight["trainers"]:
                # The row already names Dawn or Lucas, so only the choice.
                label = alpha._variant_label(root, c, False)
                out[c[len("TRAINER_"):].lower()] = label[label.find("if you chose"):] \
                    if "if you chose" in label else label
    return out


@functools.lru_cache(maxsize=2)
def _summary(root, stamp):
    from . import fightweather      # it reads the teams through this module
    places, cap = split_map(root), caps()
    version = versions(root)
    rows = []
    for stem in stems(root):
        data = load(root, stem)
        party = data.get("party") or []
        split = places.get(stem)
        rows.append({
            "stem": stem, "name": data.get("name", ""), "label": calc_trainers.trainer_name(root, data, stem),
            "version": version.get(stem),
            "class": data.get("class"), "split": split, "cap": cap.get(split),
            "double": bool(data.get("double_battle")),
            "party": [{"species": m["species"], "level": m["level"]} for m in party],
            "top": max((m["level"] for m in party), default=0),
            # A trainer who is only ever met in a pair shows the pair's.
            "weather": fightweather.ways(root, stem)[0]["weather"] if party else None,
        })
    return rows


# -- pairs: two trainers fought as one double (Ian, 2026-09-28) ---------------------
# The balance track's finder (balance/pairs.py) is the one list of them, so
# this tab and the scores always agree on which trainers fight together. It
# names three kinds with two opponents: two trainers who can see the player
# at once ("eye contact"), a script that starts one battle against both
# ("scripted"), and a tag battle with a partner beside the player ("tag").
# Its fourth kind, one trainer's own double, is a single team already, and
# the list marks it from the trainer's file as before. A pair is shown and
# saved as one fight; its difficulty is the pair's own reading when the
# scorer's store keys the pair, else the harder of its two trainers'.

def pair_entries():
    """The finder's entries with two opponents, in its order."""
    from ..balance import pairs
    return [p for p in pairs.pairs() if len(p["stems"]) > 1]


def pair_entry(key):
    for p in pair_entries():
        if p["key"] == key:
            return p
    raise KeyError(key)


def pair_rows(root=None):
    """One row per pair for the list: both trainers' names and parties, the
    pair's difficulty, the higher level, the split and its cap, and how the
    pair is fought. A trainer in two pairs (Ranger Ashlee on Route 225) is
    in both rows."""
    from . import fightweather
    root = root or model.repo_root()
    by_stem = {r["stem"]: r for r in summary(root)}
    label = lambda st: by_stem[st]["label"] if st in by_stem else st
    out = []
    for p in pair_entries():
        sides = [by_stem.get(st) for st in p["stems"]]
        if not all(sides):
            continue
        split = p["split"] or sides[0]["split"]
        out.append({
            "key": p["key"], "stems": p["stems"], "how": p["how"], "story": p.get("story"),
            "labels": [s["label"] for s in sides], "label": " & ".join(s["label"] for s in sides),
            "parties": [s["party"] for s in sides],
            # A pair's difficulty: its own reading when the store keys the
            # pair, else the harder of its two trainers' readings.
            "difficulty": stored_difficulty(root).get(p["key"]) or max(
                (s["difficulty"] for s in sides if s.get("difficulty")),
                key=lambda d: d["difficulty"], default=None),
            "rating": ratings(root).get(p["key"]),
            "top": max(s["top"] for s in sides), "split": split, "cap": caps().get(split),
            "maps": p["maps"], "partners": [label(st) for st in p["partners"]],
            "weather": fightweather.pair(root, p["key"]),
            # For two trainers who see the player at once: how many tiles both
            # see, and whether the player can meet each alone instead.
            "shared_tiles": p.get("shared_tiles"), "each_alone": p.get("each_alone"),
        })
    return out


def pair_detail(root, key):
    """Both trainers of a pair as the Trainers tab edits them, and the
    pair's facts."""
    from . import fightweather
    p = pair_entry(key)
    sides = [detail(root, stem) for stem in p["stems"]]
    split = p["split"] or sides[0]["split"]
    return {"key": key, "how": p["how"], "story": p.get("story"), "maps": p["maps"],
            "split": split, "cap": caps().get(split), "weather": fightweather.pair(root, key),
            "partners": [calc_trainers.trainer_name(root, load(root, st), st) for st in p["partners"]],
            # Who fights beside the player, with the team they bring: a pair
            # read without it looks like the player's six against both teams
            # (Ian read Stark Mountain's pairs that way, 2026-12-24).
            "partner_teams": _partner_teams(root, p["partners"]),
            "shared_tiles": p.get("shared_tiles"), "each_alone": p.get("each_alone"),
            "sides": sides}


def _partner_teams(root, stems):
    """[{stem, label, version, party: [{species, level}]}] for the partners'
    own trainer files, in the finder's order. A partner whose team follows
    the player's starter or gender has one entry for each."""
    by_stem = {r["stem"]: r for r in summary(root)}
    return [{"stem": st, "label": by_stem[st]["label"], "version": by_stem[st]["version"],
             "party": by_stem[st]["party"]} for st in stems if st in by_stem]


def _pair_edits(key, edits):
    """The pair's entry and the edits that belong to it, refusing a stem
    that is not one of its two trainers."""
    p = pair_entry(key)
    if not isinstance(edits, dict) or not edits:
        raise SaveRefused("send the edited trainers as data, keyed by file name")
    stray = sorted(set(edits) - set(p["stems"]))
    if stray:
        raise SaveRefused(f"not in the pair {key}: {', '.join(stray)}")
    return p


def pair_preview(root, key, edits):
    """Each edited side rebuilt and linted as `preview` does. Nothing is
    written."""
    from . import fightweather
    _pair_edits(key, edits)
    out = {"sides": {stem: preview(root, stem, data) for stem, data in edits.items()}}
    if all(s["detail"] for s in out["sides"].values()):
        out["weather"] = fightweather.pair(root, key, edits)
    return out


def pair_save(root, key, edits, folder=None, registry=None):
    """Write a pair's edits as one: both sides are linted first and nothing is
    written unless both pass, and if the packer refuses the second side
    after the first was written, the first is put back, file and registry
    both, so a pair is never half-saved. Returns {stem: what changed}."""
    p = _pair_edits(key, edits)
    stems = [st for st in p["stems"] if st in edits]
    findings = {st: lint(root, edits[st]) for st in stems}
    if any(f["severity"] == "error" for fs in findings.values() for f in fs):
        err = SaveRefused("the trainer lint found errors in the pair; neither team was written",
                          [dict(f, stem=st) for st, fs in findings.items() for f in fs])
        raise err
    folder = folder or data_dir(root)
    reg_path = registry or registry_path(root)

    def read(path):
        try:
            with open(path, encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError:
            return None

    before = {st: read(os.path.join(folder, st + ".json")) for st in stems}
    reg_before = read(reg_path)
    done, out = [], {}
    try:
        for st in stems:
            out[st] = save(root, st, edits[st], folder, registry)
            done.append(st)
    except SaveRefused as exc:
        for st in done:
            with open(os.path.join(folder, st + ".json"), "w", encoding="utf-8", newline="\n") as f:
                f.write(before[st])
        if reg_before is not None:
            with open(reg_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(reg_before)
        elif done and os.path.exists(reg_path):
            os.remove(reg_path)        # the first side's save had created it
        raise SaveRefused(f"{exc}; the pair's other team was put back too", exc.findings)
    return out


def _ability_options(root, species, form):
    """The names a party member's ability value can give, from the record the
    game reads: the form's own where it has one (f801cc160)."""
    folder = calc_trainers.FORM_FOLDERS.get((species, form or 0))
    record = calc_trainers._raw_species(root, species, folder)
    a1, a2, hidden = (record["abilities"] + ["ABILITY_NONE"] * 3)[:3]
    tidy = lambda a: None if a == "ABILITY_NONE" else a.replace("ABILITY_", "")
    return {"1": tidy(a1), "2": tidy(a2), "hidden": tidy(hidden)}


def _default_move_ids(root, member):
    folder = calc_trainers.FORM_FOLDERS.get((member["species"], member.get("form") or 0))
    record = calc_trainers._raw_species(root, member["species"], folder)
    learnset = [tuple(e) for e in (record.get("learnset") or {}).get("by_level") or []]
    return calc_trainers.default_moves(learnset, member["level"])


def _class_folder(root, cls):
    """TRAINER_CLASS_LEADER_ROARK is res/trainers/classes/leader_roark, or
    None when the class has no folder."""
    folder = str(cls or "").replace("TRAINER_CLASS_", "").lower()
    return folder if folder and os.path.isdir(
        os.path.join(root, "res", "trainers", "classes", folder)) else None


def detail(root, stem, data=None):
    """One trainer's team, as the file has it and as the game builds it.
    `data` is an unsaved edit of the file, shown the same way."""
    from . import fightweather
    data = data if data is not None else load(root, stem)
    moves = pokedex.moves(root)
    built = calc_trainers.build_trainer(root, stem, data)
    party = data.get("party") or []
    test = None
    if stem == calc_trainers.TEST_STEM:
        from . import testtrainer
        test = testtrainer.facts(root)
    split = split_map(root).get(test["place"] if test else stem)
    members = []
    for m, (showdown, s) in zip(party, built):
        rec = pokedex.load(root, m["species"]) or {}
        file_moves = m.get("moves")
        types, stats = rec.get("types") or [], rec.get("stats") or {}
        # A form with a record of its own (Rotom's appliances, Deoxys, Giratina
        # Origin) shows its own types, stats and sprite, as the game builds it;
        # the base form's made a form change look ignored (Ian, 2026-10-29).
        form_folder = calc_trainers.FORM_FOLDERS.get((m["species"], m.get("form") or 0))
        if form_folder:
            raw = calc_trainers._raw_species(root, m["species"], form_folder)
            types = list(dict.fromkeys(t.replace("TYPE_", "") for t in raw.get("types") or []))
            stats = raw.get("base_stats") or stats
        members.append({
            "file": m,
            "name": dex.display_name(m["species"]),
            "folder": rec.get("folder"),
            "form_folder": form_folder,
            "types": types,
            "stats": stats,
            "abilities": _ability_options(root, m["species"], m.get("form")),
            "iv": m["iv_scale"] * calc_trainers.MAX_IV // calc_trainers.MAX_IV_SCALE,
            "built": {"nature": s["nature"], "ability": s["ability"], "gender": s["gender"],
                      "moves": s["moves"], "item": s.get("item"), "personality": s["personality"],
                      "default_moves": not isinstance(file_moves, list)},
            "move_names": [(moves.get(mv) or {}).get("name", mv)
                           for mv in (file_moves or []) if mv and mv != "MOVE_NONE"],
            # The level-up default as move constants, the starting point when
            # a trainer that lists no moves is given some.
            "default_move_ids": _default_move_ids(root, m),
            "calc_name": showdown,
        })
    return {
        "data": data,
        "stem": stem, "label": calc_trainers.trainer_name(root, data, stem),
        "name": data.get("name", ""), "class": data.get("class"),
        # The class's sprite folder under res/trainers/classes, which the
        # page asks /api/trainer-sprite for (the redesign, 2026-09-29).
        "sprite": _class_folder(root, data.get("class")),
        "ai_flags": data.get("ai_flags") or [], "double_battle": bool(data.get("double_battle")),
        "items": data.get("items") or [], "split": split, "cap": caps().get(split),
        "members": members,
        # Every way of meeting them, since a pair can open in the other's weather.
        "weather": [dict(w["weather"], beside=[calc_trainers.trainer_name(root, load(root, st), st)
                                               for st in w["stems"] if st != stem])
                    for w in fightweather.ways(root, stem, data)] if party else [],
        "all_ai_flags": ai_flags(root, data.get("ai_flags") or []),
        "ability_choices": ABILITY_CHOICES,
        # The Test Trainer only: whom it stands in for (testtrainer.facts).
        "test": test,
    }


def preview(root, stem, data):
    """An unsaved edit rebuilt as the game would build it, with its lint.
    Nothing is written. A team the lint rejects may not build at all, and
    then only the findings come back."""
    findings = lint(root, data)
    try:
        shown = detail(root, stem, data)
    except (KeyError, ValueError, TypeError, IndexError, FileNotFoundError):
        shown = None
    return {"detail": shown, "findings": findings}


def warm():
    """The pair finder reads every map's events, about 2.5 s; the server
    reads it at start, off to one side, so the first trainer list is quick."""
    try:
        pair_entries()
    except Exception:
        pass


def choices(root):
    """What the editor offers: every species, move, item and nature by name.
    A move also carries its type, which colours its box in the editor, and
    its numbers and description, and each ability its description, for the
    hover text over a move or an ability (Ian, 2026-10-29)."""
    moves = pokedex.moves(root)
    tidy = lambda c, p: c[len(p):].replace("_", " ").title()
    e = enums(root)
    offered = [c for c, r in moves.items()
               if c != "MOVE_NONE" and "(Special)" not in (r.get("name") or "")]
    return {
        "moves": sorted(([c, moves[c].get("name") or c, moves[c].get("type") or ""] for c in offered),
                        key=lambda x: x[1]),
        "move_info": {c: {k: moves[c].get(k) for k in ("type", "class", "power", "accuracy", "pp",
                                                       "priority", "effect_chance", "description")}
                      for c in offered},
        "abilities": pokedex.ability_descriptions(root),
        "items": sorted(([c, tidy(c, "ITEM_")] for c in e["items"] if c != "ITEM_NONE"),
                        key=lambda x: x[1]),
        "natures": [[c, nature_label(n, tidy(c, "NATURE_"))] for n, c in enumerate(e["natures"])],
        "species": sorted(([c, dex.display_name(c)] for c in e["species"]), key=lambda x: x[1]),
        "forms": e["forms"],
        "form_names": e["form_names"],
    }


# A nature's id n raises stat n // 5 and lowers stat n % 5, in this order;
# the five where the two are the same change nothing.
NATURE_STATS = ("Atk", "Def", "Spe", "SpA", "SpD")


def nature_label(n, name):
    """"Adamant (+Atk, -SpA)", or "Hardy (neutral)", for the pick list (Ian,
    2026-10-29)."""
    up, down = divmod(n, 5)
    if up == down:
        return f"{name} (neutral)"
    return f"{name} (+{NATURE_STATS[up]}, -{NATURE_STATS[down]})"


def ai_flags(root, chosen=()):
    """The AI flags in bit order: every named one, and an unused bit only
    when this trainer sets it, since nothing reads those."""
    bits = calc_trainers._tables(root)["ai_bits"]
    return [f for f in sorted(bits, key=bits.get)
            if not f.startswith("AI_FLAG_UNUSED") or f in chosen]


# -- the trainer lint -----------------------------------------------------------

@functools.lru_cache(maxsize=2)
def enums(root):
    """The names the packer accepts, from the generated lists it is built with,
    and each species' form count from include/constants/forms.h."""
    def lines(name):
        with open(os.path.join(root, "generated", name + ".txt"), encoding="utf-8") as f:
            return [l.strip() for l in f if l.strip()]
    with open(os.path.join(root, "include", "constants", "forms.h"), encoding="utf-8") as f:
        text = f.read()
    forms = {"SPECIES_" + name: int(n) for name, n in
             re.findall(r"#define (\w+)_FORM_COUNT\s+(\d+)", text)}
    # Each form's name where forms.h gives one ("Heat" for ROTOM_FORM_HEAT),
    # else its number, for the editor's form list.
    named = {}
    for name, form, n in re.findall(r"^#define ([A-Z0-9]+)_FORM_(\w+)\s+(\d+)\s*$", text, re.M):
        if form != "COUNT":
            named[("SPECIES_" + name, int(n))] = form.replace("_", " ").title()
    form_names = {sp: [named.get((sp, i), str(i)) for i in range(count)]
                  for sp, count in forms.items()}
    return {"species": set(lines("species")) - {"SPECIES_NONE", "SPECIES_EGG"},
            "items": set(lines("items")), "natures": lines("natures")[:25],
            "forms": forms, "form_names": form_names}


def lint(root, data):
    """[{severity, member, message}] for one trainer, member None for the
    trainer itself. An error is anything the packer would refuse or the game
    would get wrong; a warning is legal but worth a look."""
    e, out = enums(root), []
    moves = pokedex.moves(root)
    flags = set(calc_trainers._tables(root)["ai_bits"])

    def add(severity, member, message):
        out.append({"severity": severity, "member": member, "message": message})
    party = data.get("party") or []
    if not 1 <= len(party) <= 6:
        add("error", None, f"a party holds 1 to 6 Pokemon, not {len(party)}")
    if data.get("double_battle") and len(party) < 2:
        add("error", None, "a double battle needs at least two Pokemon")
    for f in data.get("ai_flags") or []:
        if f not in flags:
            add("error", None, f"{f} is not an AI flag")
    # The packer reads the first member to decide whether the party carries
    # moves and items at all (a list of moves, an item name; null or no key
    # is none), so every member must match it.
    carries = {"moves": lambda m: isinstance(m.get("moves"), list),
               "item": lambda m: isinstance(m.get("item"), str)}
    for key, has in carries.items():
        if party and len({has(m) for m in party}) > 1:
            add("error", None, f"every Pokemon lists {key} or none does")
    for i, m in enumerate(party):
        sp = m.get("species")
        if sp not in e["species"]:
            add("error", i, f"{sp} is not a species")
            continue
        form = m.get("form", 0)
        if not isinstance(form, int) or not 0 <= form < e["forms"].get(sp, 1):
            add("error", i, f"form {form} does not exist for {dex.display_name(sp)}")
        level = m.get("level")
        if not isinstance(level, int) or not 1 <= level <= 100:
            add("error", i, f"level {level} is outside 1 to 100")
        iv = m.get("iv_scale")
        if not isinstance(iv, int) or not 0 <= iv <= 255:
            add("error", i, f"IV scale {iv} is outside 0 to 255")
        if isinstance(m.get("item"), str):
            if m["item"] not in e["items"]:
                add("error", i, f"{m['item']} is not an item")
            elif m["item"] in CHOICE_ITEMS:
                add("warn", i, f"{m['item'].replace('ITEM_', '').replace('_', ' ').title()}: "
                    "Ian wants Choice items nearly gone (2026-09-26)")
        if isinstance(m.get("moves"), list):
            real = [mv for mv in m["moves"] if mv and mv != "MOVE_NONE"]
            if not real or len(m["moves"]) > 4:
                add("error", i, "a Pokemon lists one to four moves")
            for mv in real:
                if mv not in moves:
                    add("error", i, f"{mv} is not a move")
            if len(set(real)) != len(real):
                add("error", i, "the same move is listed twice")
        nature = m.get("nature")
        if nature is not None and nature not in e["natures"]:
            add("error", i, f"{nature} is not one of the 25 natures")
        ability = m.get("ability", 0)
        if ability not in ABILITY_CHOICES:
            add("error", i, f"ability {ability} is not 0, 1, 2 or 3")
        else:
            names = _ability_options(root, sp, form if isinstance(form, int) else 0)
            if ability == 2 and not names["2"]:
                add("warn", i, "slot 2 is empty for this species, so it takes slot 1")
            if ability == 3 and not names["hidden"]:
                add("warn", i, "no hidden ability here, so it keeps its ordinary one")
        gender = m.get("gender")
        ratio = (pokedex.load(root, sp) or {}).get("gender_ratio", "")
        if gender not in (None, "male", "female"):
            add("error", i, f"gender {gender!r} is not male, female or null")
        elif gender and ratio.endswith("NO_GENDER"):
            add("error", i, "this species has no gender")
        # The ratio is compared whole ("MALE_ONLY", the reader having dropped
        # GENDER_RATIO_): "FEMALE_ONLY" also ends in "MALE_ONLY", which once
        # refused a female-only species marked female.
        elif gender == "female" and ratio == "MALE_ONLY":
            add("error", i, "this species is male only")
        elif gender == "male" and ratio == "FEMALE_ONLY":
            add("error", i, "this species is female only")
    return out


# -- saving ----------------------------------------------------------------------

class SaveRefused(Exception):
    def __init__(self, message, findings=()):
        super().__init__(message)
        self.findings = list(findings)


def _after(member_keys, key):
    """The key a new `key` is inserted after in a member."""
    idx = MEMBER_ORDER.index(key) if key in MEMBER_ORDER else len(MEMBER_ORDER)
    for k in reversed(MEMBER_ORDER[:idx]):
        if k in member_keys:
            return k
    return list(member_keys)[-1]


def _dump(value, indent):
    """A value as the trainer files write it: every list one element a line,
    however short, and an empty one as []. jsonstyle's default puts a list of
    one or two on one line, which in these files would change 361 AI flag
    lists and 11 move lists that are not being edited."""
    return jsonstyle.dumps(value, indent, max_inline=0, empty_array="[]")


def dump_party(party, indent):
    """The party array as the files write it (all 928 match but the empty one)."""
    return _dump(party, indent)


def _replace(text, path, value):
    """jsonstyle.replace_value, in the trainer files' own list style."""
    vs, ve, indent = jsonstyle._find_key(text, path)
    return text[:vs] + _dump(value, indent) + text[ve:]


def edit_text(text, new):
    """The file's text with `new`'s editable fields written into it, and the
    list of what changed. Only the fields that differ are touched."""
    old = json.loads(text)
    changed = []
    # A field left null that the file never had (no named nature, say) stays
    # out of the file rather than appearing as null.
    new = dict(new, party=[
        {k: v for k, v in m.items()
         if v is not None or (i < len(old.get("party") or []) and k in old["party"][i])}
        for i, m in enumerate(new.get("party") or [])])
    for key in set(old) | set(new):
        if key in HEADER_EDITS or key == "party":
            continue
        if old.get(key) != new.get(key):
            raise SaveRefused(f"{key} is not edited here; only the team, the AI flags "
                              "and the battle type are")
    for key in HEADER_EDITS:
        if old.get(key) != new.get(key):
            text = _replace(text, [key], new.get(key))
            changed.append(key)
    old_party, new_party = old.get("party") or [], new.get("party") or []
    order = lambda party: [m.get("species") for m in party]
    moved = (len(old_party) == len(new_party) and order(old_party) != order(new_party)
             and sorted(order(old_party)) == sorted(order(new_party)))
    if len(old_party) != len(new_party):
        vs, ve, indent = jsonstyle._find_key(text, ["party"])
        text = text[:vs] + dump_party(new_party, indent) + text[ve:]
        changed.append(f"party: {len(old_party)} to {len(new_party)} Pokemon")
    elif moved:
        # Members swapped in the team builder (Ian, 2026-10-29: drag a Pokemon
        # onto another's slot) carry their own fields with them, so the party
        # is written whole. Each member is still held to the file's rule that
        # a field is set to null, not removed, against its own old entry.
        left = list(old_party)
        for i, nm in enumerate(new_party):
            om = left.pop(next(j for j, m in enumerate(left) if m.get("species") == nm.get("species")))
            for key in om:
                if key not in nm:
                    raise SaveRefused(f"party[{i}] drops {key}; a field is set to null, not removed")
        vs, ve, indent = jsonstyle._find_key(text, ["party"])
        text = text[:vs] + dump_party(new_party, indent) + text[ve:]
        changed.append("party: reordered")
    else:
        for i, (om, nm) in enumerate(zip(old_party, new_party)):
            for key in [k for k in MEMBER_ORDER if k in nm] + [k for k in nm if k not in MEMBER_ORDER]:
                if key not in om:
                    text = jsonstyle.insert_key(text, ["party", i], _after(om, key), key, nm[key])
                    if isinstance(nm[key], list):      # insert_key writes a short list inline
                        text = _replace(text, ["party", i, key], nm[key])
                    om = dict(om, **{key: nm[key]})
                    changed.append(f"party[{i}].{key}")
                elif om[key] != nm[key]:
                    text = _replace(text, ["party", i, key], nm[key])
                    changed.append(f"party[{i}].{key}")
            for key in om:
                if key not in nm:
                    raise SaveRefused(f"party[{i}] drops {key}; a field is set to null, not removed")
    if json.loads(text) != new:
        raise SaveRefused("the edited text does not read back as the team sent; nothing was written")
    return text, changed


def refresh_packer(root):
    """Bring the checkout's packer and trainer header up to date, or say why
    not. The packer compiles in the game's item, move, species and ability
    names, so one built before a landing added names refuses every team that
    uses them: the OxiDex's checkout kept a packer of 2026-09-27 that knew no
    Eviolite, and every save failed on six other trainers' files (Ian,
    2026-10-29). ninja does nothing when both are current. A checkout with
    no build is left alone, and pack_check says it cannot pack."""
    if not os.path.exists(os.path.join(root, "build", "build.ninja")):
        return ""
    try:
        r = subprocess.run(["ninja", "-C", os.path.join(root, "build"),
                            "/".join(PACKER[1:]), "generated/trainers.h"],
                           capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"the packer could not be rebuilt ({exc}); "
    return "" if r.returncode == 0 else \
        "the packer could not be rebuilt: " + _plain(r.stdout + r.stderr)[-1000:] + "; "


def _plain(text):
    """Terminal output without its colour codes, for the page's message."""
    return re.sub(r"\x1b\[[0-9;]*m", "", text or "").strip()


def pack_check(root, data_dir):
    """(ok, message): the real packer over the folder, into a scratch folder."""
    rebuilt = refresh_packer(root)
    exe = os.path.join(root, *PACKER)
    header = os.path.join(root, "build", "generated", "trainers.h")
    if not (os.path.exists(exe) and os.path.exists(header)):
        return None, rebuilt + "the packer is not built in this checkout, so the save was not packed"
    with tempfile.TemporaryDirectory() as out:
        r = subprocess.run([exe, "-M", os.path.join(out, "trainers.d"), "-o", out, header, data_dir],
                           capture_output=True, text=True, timeout=180)
    message = (rebuilt + _plain(r.stderr or r.stdout))[-2000:]
    # A packer built before its source last changed judges by the old rules
    # (it refused ability 3 on 2026-09-27 until rebuilt), so say so.
    source = os.path.join(root, "tools", "dataproc", "src", "trainerproc.c")
    if os.path.getmtime(source) > os.path.getmtime(exe):
        message = ("the packer is older than its source; rebuild it with "
                   "`ninja -C build -j2 tools/dataproc/trainerproc`. " + message).strip()
    return r.returncode == 0, message


def register(root, stem, fields, registry=None):
    """Record the trainer's edited fields as intended divergences from the
    base ROM, so import_base_rom.py leaves them alone."""
    path = registry or registry_path(root)
    try:
        with open(path, encoding="utf-8") as f:
            reg = json.load(f)
    except FileNotFoundError:
        reg = {}
    why = f"edited in the OxiDex team builder, {datetime.date.today().isoformat()}"
    entry = reg.setdefault(stem, {})
    for field in fields:
        entry.setdefault(field, why)
    ordered = {k: reg[k] for k in sorted(reg)}
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(ordered, indent=2) + "\n")


def save(root, stem, new, folder=None, registry=None):
    """Write an edited trainer. `folder` and `registry` point a test at a
    scratch copy; by default they are the tree's own. Returns what changed."""
    findings = lint(root, new)
    if any(f["severity"] == "error" for f in findings):
        raise SaveRefused("the trainer lint found errors; nothing was written", findings)
    folder = folder or data_dir(root)
    if not stem or "/" in stem or "\\" in stem or stem.startswith("."):
        raise SaveRefused(f"not a trainer: {stem}")
    path = os.path.join(folder, stem + ".json")
    with open(path, encoding="utf-8") as f:
        before = f.read()
    text, changed = edit_text(before, new)
    if not changed:
        return {"changed": [], "findings": findings, "packer": None}
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    ok, message = pack_check(root, folder)
    if ok is False:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(before)
        raise SaveRefused("the packer refused the edited file, so it was put back: " + message,
                          findings)
    fields = sorted({"party" if c.startswith("party") else c for c in changed})
    register(root, stem, fields, registry)
    return {"changed": changed, "findings": findings, "packer": message if ok is None else "packed"}
