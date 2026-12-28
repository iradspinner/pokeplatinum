"""Whole runs of the game, fight by fight, with the faints that happen in them.

Ian asked for it on 2026-12-25, for the balance forecast he compares the alpha
with ("Whole-run simulator and save copies"). The scorer reads one boss at a
time on three picked runs, and plrun is told how many Pokemon die in each
split. Here nobody is told. A run catches its Pokemon as plrun rolls them,
meets every fight of docs/oxide/encounters/run-order.json in order, picks a six
for each, plays it once at real odds, and buries what falls. A lost fight ends
the run on paper: it is marked, fought again until it is won, and the run plays
on to the League apart (Ian, the same day).

Two steps:

    PYTHONPATH=. python3 -m tools.oxide.balance.plwhole --paper --runs 1-100
    PYTHONPATH=. python3 -m tools.oxide.balance.plwhole --play NAME --runs 1-100

--paper works out, once for each fight, how every Pokemon those runs can bring
fares against each enemy, and which four moves it would know (paper). It takes
most of the time a six costs to pick, and it holds for every later --play on
the same game. --play takes the runs through the game side by side, one leg at
a time (leg), so that what a fight needs is worked out once for all of them. A
play stopped midway goes on where it stopped, and --again SLUG takes it back
to that fight, for when a team has changed since. The paper of a changed team
has to be deleted by hand, and all of it when a Pokemon, a move or a place
changed.

What a run may use:

- Its living catches, at the level the run has by then (level), evolved on
  time. A Pokemon held back for a move is left out, and so are the Ability
  Capsules, so a run is a little weaker than the scorer's box.
- Stones, held items to evolve by, and TMs, each as many times as the game has
  it. What a catch once took stays with it and dies with it. The scorer hands
  every boss the whole bag; a run here spends it. TMs are spent on bosses only,
  and a catch some of whose TMs are used up plays with the rest (in_reach).
- The items plfastpick hands a six (with_items), or for a boss tunes it to.

How it picks (choose): the six of the last fight stays if it wins this one
clean on a short trial, since nobody rebuilds a team for a Youngster. If not,
the best sixes on paper race. A boss is always raced for, and a player who
practises then tunes the six's moves, TMs, items and lead by play. That player
also goes back to an ordinary fight that costs more than HARD, and plans it
like a boss without spending a TM (play_leg). In a gauntlet and at the League
nobody can swap, so one six is picked for the whole section: its race runs
through every fight of it, the fallen left out of the rest (through).

The player is plfast's. PLAYERS holds how far it looks ahead and how often it
practises each boss (plfastlearn) before it plays.

What is kept of each fight, a line of JSON a run and fight: the six, their
moves and items, how the fight went, how it goes on average over MEASURE more
goes, and what each member did in them (Ledger). For a boss also how much worse
it goes with each member swapped for the best of the rest of the box.

Double battles have no player here. Each costs what plwhole_doubles.json and
SIMPLE say, and its line says that the number is a judgement.
"""
import argparse
import collections
import functools
import gzip
import json
import math
import multiprocessing
import os
import pickle
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from . import plthreads  # noqa: F401  (one numpy thread per process, before numpy loads)
import numpy as np

from ..encounters import alpha
from . import (calc, data, fightsim as fs, perfectline as pl, plengine, plfast, plfastlearn, plfastpick as pick,
               plgoal3 as goal, plniche, plplan, plrun, plteam, pool)

OUT = os.path.expanduser("~/oxide-trials/whole")
ORDER = os.path.join(data.ROOT, "docs", "oxide", "encounters", "run-order.json")
ROLES = os.path.join(data.ROOT, "docs", "oxide", "trainer-roles.tsv")
# Prize trainers the roles table does not know: the ones who leave with their
# split (docs/oxide/expiring-fights.md). Jo and Hank, and Nima and Blaise, are
# doubles.
TRAVELLERS = {"TRAINER_DUMMY_155": "Gardenia", "TRAINER_DUMMY_150": "Galactic", "TRAINER_DUMMY_149": "Volkner",
              "TRAINER_DUMMY_158": "Volkner", "TRAINER_DUMMY_165": "Volkner"}
FREE = "barry_1"            # a loss there costs nothing
# Gym trainers stand in no list of story fights (Ian left them out of the count
# of mandatory ones, 2026-10-29). The roles table has all but Eterna's three,
# whom the flower clock makes the player beat.
ETERNA_GYM = ("TRAINER_LASS_CAROLINE", "TRAINER_AROMA_LADY_JENNA", "TRAINER_AROMA_LADY_ANGELA")
# Those no way through the gym avoids. Found by walking each gym as the engine
# does, with its moving parts, slopes and lines of sight (2026-12-25). One who
# turns about can be slipped past while looking away, so counts as avoided.
IN_THE_WAY = {*ETERNA_GYM, "TRAINER_BLACK_BELT_RAFAEL",
              "TRAINER_TUBER_JACKY", "TRAINER_SAILOR_DAMIAN", "TRAINER_TUBER_CAITLYN", "TRAINER_SAILOR_SAMSON",
              "TRAINER_BLACK_BELT_DAVID", "TRAINER_BLACK_BELT_RICKY", "TRAINER_WORKER_GERARDO",
              "TRAINER_ACE_TRAINER_CESAR", "TRAINER_ACE_TRAINER_BREANNA",
              "TRAINER_SCHOOL_KID_TIERA", "TRAINER_SCHOOL_KID_FORREST", "TRAINER_GUITARIST_JERRY",
              "TRAINER_ACE_TRAINER_DESTINY", "TRAINER_GUITARIST_PRESTON", "TRAINER_ACE_TRAINER_ZACHERY"}
LEAGUE = "the League"

# How far the player looks ahead at each decision, and how many times it has
# practised a boss first. One who practises also picks a boss's six as the
# scorer does, by a longer race and by tuning its moves, items and lead
# (RACE's "planned"). It joins two practices where the scorer joins the best
# four of eight. At Wake, Gardenia and Saturn 2, three boxes each, two lost
# 0.40, 1.68 and 2.64 a fight and six to eight 0.49, 1.77 and 2.24, so more
# buys little (2026-12-26).
# What does buy a lot is the six: a player who tries two sixes picks as the
# scorer does, with the whole of its race, then tunes and practises the best
# two and takes the one that does better on fresh dice. "scorer" also has all
# of its practice.
PLAYERS = {"quick": (16, 0, 1), "careful": (160, 0, 1), "rehearsed": (160, 2, 1), "thorough": (160, 2, 2),
           "scorer": (160, 8, 2)}
CAUGHT = 24                 # catches a six is picked from: the best on paper, and two for each enemy
SAFE, WORTH = 0.9, 1.0      # an optional fight less likely won than this, or that costs more faints, is walked past
# An ordinary fight that costs more faints a go than this is planned like a
# boss. On the scorer's boxes that took Edwin from 0.60 to 0.07 on the boxes he
# hurt and Somnu at the windworks from 1.67 to 1.58, and it gives nothing once
# a box is nearly empty (2026-12-26).
HARD = 0.25
PRICES = 3, 8, 15           # the deaths that buy the first, the second and the third comeback spin
TRIAL = 10                  # goes that say whether the last six will do
CLEAN = 0.1                 # and the faints a go it may cost
MEASURE = {"boss": 24, "ordinary": 12}
WITHOUT = 12                # goes with a member swapped out
RACE = {"boss": dict(top=12, first=((4, 12), (10, 6)), new=((4, 8), (10, 4)), breed=8, generations=2,
                     last=((28, 3),), keep=6, step=4),
        "planned": dict(pick.RACE, top=16, last=((28, 3),)),
        "thorough": pick.RACE,
        "ordinary": dict(top=8, first=((4, 4), (12, 2)), new=(), breed=0, generations=0, last=((20, 1),), keep=2,
                         step=0)}
GAUNTLET = dict(top=16, first=((2, 10), (6, 6)), new=((2, 6), (6, 3)), breed=10, generations=3, last=((24, 3),),
                keep=5, step=3)
LEAGUE_HOW = dict(race=dict(top=16, first=((2, 12), (6, 8)), new=((2, 8), (6, 4)), breed=12, generations=2, last=((24, 6),),
                            keep=6, step=3),
                  climb=dict(generations=4, breed=60, new=4, keep=3, tries=1, tune=(2, 4)), sixes=1, practices=4,
                  runs=(200, 20))
TRIES = 25                  # goes at a lost fight before the run is waved through
DICE, MEASURED, SWAPPED = 0, 5_000_000, 6_000_000
FEMALE = {"F": "F", "M": "M"}
# What each player here loses for each faint, and each lost fight, of
# fightsim's simple player, from singles bosses read by both. Rounded, since a
# double battle's cost is a judgement anyway.
SIMPLE = {"quick": (0.6, 0.2), "careful": (0.5, 0.15), "rehearsed": (0.3, 0.02), "thorough": (0.3, 0.02), "scorer": (0.3, 0.02)}


# ---- the fights, in order -----------------------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def ids():
    return {t["constant"]: i for i, t in data.oxide_trainers().items()}


def where(split, constants):
    """How far along the walk this fight stands: plgoal3.place's rule, for
    trainers its list does not hold."""
    own = goal.own_areas(split)
    lo, hi = (min(o for o, _n in own), max(o for o, _n in own)) if own else (None, None)
    zo, at, known = goal.zone_order(), [], False
    for c in constants:
        h = alpha.trainer_map(data.ROOT, c)
        z = alpha.zone_of(h) if h else None
        if z not in zo:
            continue
        known = True
        if own and lo <= int(zo[z]) <= hi:
            at.append(zo[z])
            continue
        same = [o for o, n in own if n.startswith(z)]
        at.append(min(same) if same else goal.START)
    return min(at) if at else (goal.START if known else None)


@functools.lru_cache(maxsize=None)
def gym(split):
    """The constants of the trainers in this split's gym. Platinum keeps the
    maps of Diamond's Hearthome Gym, which no door leads to."""
    out = list(ETERNA_GYM) if split == "Gardenia" else []
    with open(ROLES) as fh:
        for line in fh:
            r = line.split("\t")
            if r[0] == split and "_GYM" in r[3] and "_DP_GYM" not in r[3]:
                out.append(r[1])
    return out


def _roles():
    """[(split, constant, role, section)] of the trainers who guard a prize
    or stand in a gauntlet."""
    out = []
    with open(ROLES) as fh:
        for line in fh:
            r = line.rstrip("\n").split("\t")
            if not line.startswith("#") and len(r) > 8 and r[6] in ("reward", "gauntlet"):
                out.append((r[0], r[1], r[6], r[7]))
    return out


@functools.lru_cache(maxsize=None)
def fights():
    """[{"slug", "name", "split", "role" ("boss", "ordinary", "optional
    boss", "prize", "gym"), "row" (as plgoal3's rows), "single", "way" (of the two up
    Mt. Coronet), "section", "place"}] in the order a run meets them. A prize
    trainer stands before the first fight of its split that is as far along
    the walk, and waits until the level cap is two levels over its ace, or as
    high as the split lets it go: nobody has to fight it earlier. The gym's
    trainers ("gym") stand right before their Leader."""
    rows = {tuple(sorted(r["ids"])): r for r in goal.all_rows()}
    by_slug = {r["slug"]: r for r in goal.all_rows()}
    ox, known = data.oxide_trainers(), {c: s for _p, c, role, s in _roles() if role == "gauntlet"}

    def ordinary(split, constants, role, way=None):
        who = [ids()[c] for c in constants]
        first = ox[who[0]]
        double = len(who) > 1 or (first.get("battle_type") == "Doubles" and len(first["party"]) > 1)
        row = rows.get(tuple(sorted(who))) or {
            "name": " and ".join(ox[i]["name"] for i in who), "kind": "ordinary", "split": split, "ids": who,
            "story": None, "slug": first["stem"], "single": not double}
        row = dict(row, single=not double, split=split)
        return {"slug": row["slug"], "name": row["name"], "split": split, "role": role, "row": row,
                "single": not double, "way": way, "section": known.get(constants[0]) or None,
                "place": where(split, constants)}
    with open(ORDER) as fh:
        order = json.load(fh)["splits"]
    out = []
    for s in order:
        split, here = s.get("split") or s["name"], []
        for f in s["fights"]:
            if f.get("boss") == FREE:
                continue
            if "boss" in f:
                r = by_slug[f["boss"]]
                here.append({"slug": r["slug"], "name": r["name"], "split": split, "way": None, "section": None,
                             "role": "optional boss" if f.get("optional") else "boss", "row": dict(r, split=split),
                             "single": r["single"], "place": goal.place(r["slug"])})
            else:
                here.append(ordinary(split, f["trainers"], "ordinary", f.get("either")))
        met = {i for f in here for i in f["row"]["ids"]}
        prizes = [c for sp, c, role, _s in _roles() if role == "reward" and sp == split] + \
                 [c for c, sp in TRAVELLERS.items() if sp == split]
        for c in prizes:
            if ids()[c] in met:
                continue
            f = ordinary(split, [c], "prize")
            far, strong = f["place"] if f["place"] is not None else math.inf, _ace(f)
            at = next((i for i, g in enumerate(here) if goal.closes(g["row"]) or
                       (g["place"] is not None and g["place"] >= far and _cap(here, i, split) >= min(strong + 2, pool.caps()[split]))), len(here))
            here.insert(at, f)
        door = next((i for i, f in enumerate(here) if f["slug"] == split.lower()), len(here))
        here[door:door] = [dict(ordinary(split, [c], "gym"), in_the_way=c in IN_THE_WAY) for c in gym(split)]
        out += here
    PLACES.update({f["slug"]: f["place"] for f in out if f["slug"] not in by_slug})
    return out


def _ace(f):
    return goal.ace(goal.trainers_of(f["row"]))


def _cap(run, i, split, behind=False):
    """The soft cap in force before run[i], one of this split's fights: the
    level the next boss or named officer ahead is met at, and never less than
    one behind it was. With `behind`, that floor alone."""
    cap, at = pool.caps()[split], pool.split_index(split)
    met = lambda g: goal.level(g["row"], goal.trainers_of(g["row"])[0])
    bosses = [(j, g) for j, g in enumerate(run) if g["split"] == split and g["role"] in ("boss", "ordinary")
              and g["row"]["kind"] not in ("ordinary", goal.ACE)]
    floor = max([pool.caps()[pool.SPLITS[at - 1]] if at else 5] + [met(g) for j, g in bosses if j < i])
    return floor if behind else max(floor, next((met(g) for j, g in bosses if j >= i), cap))


# plgoal3 looks a fight up by its slug, in its own list. The trainers only a
# whole run meets are looked up here.
PLACES = {}
_place = goal.place


def _place_of(slug):
    return PLACES[slug] if slug in PLACES else _place(slug)


goal.place = _place_of


def level(n, trainer):
    """The level a run stands at for fight n: plgoal3's for a boss, but never
    less than it had already, and the soft cap in force for anyone else."""
    f = fights()[n]
    if f["row"]["kind"] not in ("ordinary", goal.ACE):
        return max(goal.level(f["row"], trainer), _cap(fights(), n, f["split"], behind=True))
    return _cap(fights(), n, f["split"])


@functools.lru_cache(maxsize=None)
def legs():
    """[(name, [fight numbers])]: the stretches a run cannot change its six
    in: a gauntlet's section, the League, else a fight by itself."""
    out = []
    for n, f in enumerate(fights()):
        name = LEAGUE if f["split"] == "League" else f["section"]
        if name and out and out[-1][0] == name:
            out[-1][1].append(n)
        else:
            out.append((name or f["slug"], [n]))
    return out


# ---- the runs' catches ---------------------------------------------------------------------------------------

HOME = "Route 201"           # the place that stands behind a starter
WILD = ("land", "surf", "old_rod", "good_rod", "super_rod", "honey")
Got = collections.namedtuple("Got", "species level split place area slot gender coin cost own")
Got.__doc__ = """A catch as it goes through the game: the species and level it came at, where, which of its two abilities
it has, its gender, the coin that settles Wurmple's evolution, and for a trade the area of the Pokemon it cost."""
COINS = (0, 1, 2, 3)


@functools.lru_cache(maxsize=None)
def gendered(sp):
    """Whether a line's evolutions ask a gender."""
    return any("MALE" in str(e[0]) for s in family(sp) for e in plteam.mon_data(s).get("evolutions") or [])


@functools.lru_cache(maxsize=None)
def ghost(sp):
    return "Ghost" in calc.blob()["poks"][plteam.species_name(sp)]["types"]


@functools.lru_cache(maxsize=None)
def flips(sp):
    """Whether a coin settles which way a line evolves."""
    at = lambda coin, sex: str(plteam.chain(sp, 5, 100, places=tuple(pool.place_maps()), gender=sex, coin=coin))
    return any(len({at(c, sex) for c in COINS}) > 1 for sex in ("M", "F"))


@functools.lru_cache(maxsize=None)
def family(sp):
    out, todo = [], [sp]
    while todo:
        s = todo.pop()
        if s not in out:
            out.append(s)
            todo += [e[-1] for e in plteam.mon_data(s).get("evolutions") or []]
    return tuple(out)


@functools.lru_cache(maxsize=None)
def usual(sp):
    return fs.rolled_gender(sp, "usual")


@functools.lru_cache(maxsize=None)
def favourites():
    """The families Ian wants most (values.json, "wanted")."""
    with open(os.path.join(data.ROOT, "docs", "oxide", "encounters", "values.json")) as fh:
        return {plrun.line(sp) for sp in json.load(fh)["wanted"]}


@functools.lru_cache(maxsize=None)
def visits(run, plain=False):
    """plrun's visits, or the same run on the same dice in a game that holds
    none of Ian's favourites: a place gives its next Pokemon instead, and a
    favourite starter is swapped for the next one that is not."""
    if not plain:
        return plrun.visits(run)
    source, barred = plrun.world()[0]["starter_src"], plrun.Player.barred
    starters = source["pool"]
    other = [sp for sp in starters if plrun.line(sp) not in favourites()]
    source["pool"] = [sp if sp in other else other[i % len(other)] for i, sp in enumerate(starters)]
    plrun.Player.barred = lambda me, sp: plrun.line(sp) in favourites() or barred(me, sp)
    try:
        return plrun.visits.__wrapped__(run)
    finally:
        source["pool"], plrun.Player.barred = starters, barred


def catches(run, plain=False):
    """[Got] of one of plrun's runs, in the order caught. The deaths plrun
    rolls are left out. A run takes a trade that costs a Pokemon where what it
    gets is rated above both what it gives and what the place gave it."""
    ctx = plrun.world()[0]
    areas, out = {a["name"]: a for a in ctx["areas"]}, []

    def got(sp, now, name, cost=None, own=None):
        tag = f"whole / {run} / {name}"
        sex = fs.rolled_gender(sp, tag)
        split = None if now is None else pool.SPLITS[now]
        lvl = 5 if split is None else plniche.catch_level(sp, split)
        return Got(sp, lvl, split, None if split is None else goal.area_place(areas[name]), name,
                   goal.ability_slot(tag), sex if gendered(sp) else usual(sp),
                   COINS[int(plrun.luck(tag, "coin") * len(COINS))] if flips(sp) else 0, cost, own)
    for sp, now, name in visits(run, plain):
        mine = got(sp, now, name)
        if now is not None:
            for o in areas[name]["options"]:
                if not o.requires or o.repel is not None or ctx["rank"].get(o.split, 99) > now:
                    continue
                cost = next((c for c in out if c.species == o.requires), None)
                new = max(sorted(o.shares), key=plrun.rating)
                if plain and plrun.line(new) in favourites():
                    continue
                if cost and plrun.rating(new) > max(plrun.rating(sp), plrun.rating(cost.species)):
                    mine = got(new, now, name, cost.area, sp)
        out.append(mine)
    return out


@functools.lru_cache(maxsize=None)
def prizes_of():
    """{place: the fight whose winner is handed that place's Pokemon}:
    Darach's egg and Thorton's rental."""
    with open(os.path.join(data.ROOT, "generated", "trainers.txt")) as fh:
        ids = {name.strip(): i for i, name in enumerate(fh)}
    with open(os.path.join(data.ROOT, "docs", "oxide", "encounters", "scripted.json")) as fh:
        after = {s["id"]: ids[s["after"]] for s in json.load(fh)["sources"] if s.get("after") and s.get("simulate", True)}
    fight = {i: n for n, f in enumerate(fights()) for i in f["row"]["ids"]}
    return {a["name"]: fight[after[s]] for a in plrun.world()[0]["areas"] for s in a.get("sources") or [] if s in after}


def has(got, n):
    """Whether a run has made this catch by fight n."""
    if got.area in prizes_of():
        return n > prizes_of()[got.area]
    split = fights()[n]["split"]
    if got.split is None or got.split != split:
        return got.split is None or pool.split_index(got.split) < pool.split_index(split)
    return far(n) == math.inf or (got.place is not None and got.place <= far(n))


@functools.lru_cache(maxsize=None)
def far(n):
    """How far along the split's walk the run has been by fight n, all of it
    once the boss that closes the split is met. The walk may double back, but
    nothing caught is lost again."""
    mine = [g for g in fights()[:n + 1] if g["split"] == fights()[n]["split"]]
    if any(goal.closes(g["row"]) for g in mine):
        return math.inf
    return max([g["place"] for g in mine if g["place"] is not None] or [goal.START])


# ---- a fight on paper ---------------------------------------------------------------------------------------

def members(sp, came, slot, sex, coin, f, lvl, arrives=None):
    """The records of one catch at this fight: the way its line goes by
    itself, then each other use of the stones the run has."""
    split = f["split"]
    items, reached = goal.items_at(split), sorted(goal.places(f))
    way_of = lambda take: [list(p) for p in plteam.chain(sp, min(came, lvl), lvl, {}, places=reached, gender=sex,
                                                         coin=coin, items=items, take=take)]
    out = []
    for take, way in goal.takes(way_of, items, sex, {}):
        final, moves = plteam.move_pool(sp, min(came, lvl), lvl, {}, places=reached, gender=sex, coin=coin,
                                        items=items, take=take, known=arrives)
        learned = goal.taught(way, split)
        tm = {m: it for m, it in learned.items() if it and m not in moves}
        moves = moves + [m for m in learned if m not in moves]
        name = plteam.species_name(final)
        out.append(plteam.record(final, lvl, "Hardy", goal.regular(name, slot)[0], 15,
                                 [m for m in moves if usable(m)], label=name, gender=sex, caught=sp,
                                 caught_level=came, path=[s for s, _l in way], by_machine=tm, spends=[],
                                 evolved_with=plteam.path_items(way, items, sex)))
    return out


@functools.lru_cache(maxsize=None)
def usable(name):
    """Weather and borrowed moves are left out: each makes the calculator
    answer for every weather, or for every move of the box."""
    e = fs.move(name).effect
    return e not in fs.WEATHER_OF and e not in fs.BORROWS and e not in ("USE_RANDOM_ALLY_MOVE", "USE_LAST_USED_MOVE")


def threaded(jobs_at_once):
    """The calculator's questions split over several Node processes."""
    def run_all(blob_path, jobs):
        pairs = jobs.get("pairs") or []
        total = sum(1 + len(p[2]) for p in pairs)
        runs = calc.batches(pairs, min(calc.BATCH_MOVES, max(20_000, total // jobs_at_once + 1)))
        out = {"pokemon": {}, "results": [], "seconds": 0.0}
        with ThreadPoolExecutor(jobs_at_once) as ex:
            for part in ex.map(lambda r: calc._run_once(blob_path, dict(jobs, pairs=r)), runs):
                out["results"].extend(part["results"])
                for k, info in part["pokemon"].items():
                    out["pokemon"].setdefault(k, info)
        return out
    calc._run_all = run_all


def paper_path(n):
    f = fights()[n]
    return os.path.join(OUT, "paper", f"{f['slug']}-at-{level(n, goal.trainers_of(f['row'])[0])}.pkl.gz")


def identity(got):
    return (got.species, got.level, got.slot, got.gender, got.coin, bool(got.cost))


def kept(n):
    """Fight n's paper."""
    with gzip.open(paper_path(n)) as fh:
        return pickle.load(fh)


def paper(n, wanted):
    """Work out and keep fight n on paper for these catches ({identity: a Got
    like it}): for each record of each, with the moves anyone may have and
    with the scarce TMs too, its four moves and its margins against each
    enemy of each team the fight can be."""
    f = fights()[n]
    path = paper_path(n)
    have = kept(n) if os.path.exists(path) else {}
    todo = {i: g for i, g in wanted.items() if i not in have}
    if not todo:
        return 0
    t0 = time.time()
    trainers = goal.trainers_of(f["row"])
    lvl = level(n, trainers[0])
    recs, at = [], []
    for i, g in todo.items():
        arrives = goal.arrival(goal.Catch(g.species, g.split, g.place, g.area), min(g.level, lvl)) if g.cost else None
        for r in members(g.species, g.level, g.slot, g.gender, g.coin, f["row"], lvl, arrives):
            for with_tm in (False, True):
                moves = [m for m in r["moves"] if with_tm or m not in r["by_machine"]]
                if with_tm and len(moves) == len([m for m in r["moves"] if m not in r["by_machine"]]):
                    continue
                recs.append(dict(r, moves=moves, scarce=with_tm))
                at.append(i)
    # Many catches come to the same Pokemon with the same moves: ask once.
    what = [json.dumps([r["constant"], r["ability"], r["gender"], sorted(r["moves"])]) for r in recs]
    first = {}
    for w, r in zip(what, recs):
        first.setdefault(w, r)
    order = list(first)
    ask = [first[w] for w in order]
    key = f["row"]["story"] or f"tr:{trainers[0]['tr_id']}"
    calc.remember()
    st, keys, _b, _fl = goal.fight_state(key, ask, fs.player_items(f["split"]), 0, f["slug"], f["split"])
    calc.remember(False)
    prep = plscore_variants(key, st, trainers)
    rows, picks = {}, {}
    for v, boss_keys in enumerate(prep):
        mine, theirs, speed = plteam.matchups(st, keys, boss_keys)
        four = {k: plteam.pick_moves(st, k, boss_keys, by) for k, by in per_member(mine).items()}
        four.update({k: plteam.pick_moves(st, k, boss_keys, {}) for k in keys if k not in four})
        M = plteam.table(st, keys, boss_keys, four, mine, theirs, speed, {k: st["moves"][k] for k in keys})
        for k, row in zip(keys, M):
            rows.setdefault(k, []).append(np.asarray(row, np.float32))
            picks.setdefault(k, []).append(four[k])
    of = {w: k for w, k in zip(order, keys)}
    for i in todo:
        have[i] = []
    for i, w, r in zip(at, what, recs):
        k = of[w]
        own = {m: it for m, it in r["by_machine"].items() if any(m in p for p in picks[k])}
        if r["scarce"] and not own:
            continue                # the TMs change nothing here
        have[i].append(dict({x: y for x, y in r.items() if x != "moves"}, by_machine=own, machines=r["by_machine"],
                            pool=[m for m in r["moves"] if m not in r["by_machine"]], picks=picks[k], rows=rows[k]))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path + ".part", "wb", compresslevel=3) as fh:
        pickle.dump(have, fh)
    os.replace(path + ".part", path)
    print(f"  {n:3d} {f['name']}, {f['split']}, level {lvl}: {len(todo)} catches, {len(ask)} Pokemon, "
          f"{time.time() - t0:.0f} s", flush=True)
    return len(todo)


def per_member(mine):
    """matchups' answers by member: pick_moves looks through all of them for
    each one, which a box of a thousand feels."""
    out = collections.defaultdict(dict)
    for (k, m), s in mine.items():
        out[k][k, m] = s
    return out


def plscore_variants(key, st, trainers):
    """[the enemies' keys] of each team the fight can be."""
    return st["bosses"][:len(trainers)]


# ---- the runs' state -------------------------------------------------------------------------------------------

class Run:
    """One run as it goes: who is dead, what each catch has been given, the
    last six, the fight it was lost at, and the comeback spins it has used
    ([place, its new species, the fight it came after, the one that fell]).
    `keeps` is the share of the simulated player's losses it takes (let_off),
    `past` the fights it has walked past."""

    def __init__(self, number, prizes, plain=False, keeps=1.0):
        self.number, self.prizes, self.plain, self.keeps = number, prizes, plain, keeps
        self.catches = {c.area: c for c in catches(number, plain)}
        self.starter = next(iter(self.catches.values())).species
        self.dead, self.gone, self.paths, self.tms, self.last, self.lost = {}, set(), {}, {}, [], None
        self.fallen, self.spins, self.past = 0, [], set()

    def state(self):
        return {"number": self.number, "prizes": self.prizes, "plain": self.plain, "dead": self.dead, "gone": sorted(self.gone),
                "paths": self.paths, "tms": self.tms, "last": self.last, "lost": self.lost,
                "fallen": self.fallen, "spins": self.spins, "keeps": self.keeps, "past": sorted(self.past)}

    @classmethod
    def of(cls, s):
        r = cls(s["number"], s["prizes"], s.get("plain", False), s.get("keeps", 1.0))
        r.dead, r.gone, r.paths, r.tms = s["dead"], set(s["gone"]), s["paths"], s["tms"]
        r.last, r.lost, r.fallen, r.spins, r.past = s["last"], s["lost"], s["fallen"], s["spins"], set(s.get("past", []))
        for area, sp, *_ in r.spins:
            r.catches[area] = r.prize(area, sp)
        return r

    def prize(self, area, sp):
        """A spin's Pokemon, which takes the place of the one that fell."""
        c, tag, place = self.catches[area], f"whole / {self.number} / {area} / spin", self.reel(area)
        split = c.split or pool.SPLITS[0]
        return Got(sp, plniche.catch_level(sp, split), split, goal.area_place(place), area, goal.ability_slot(tag),
                   fs.rolled_gender(sp, tag) if gendered(sp) else usual(sp),
                   COINS[int(plrun.luck(tag, "coin") * len(COINS))] if flips(sp) else 0, None, None)

    def reel(self, area):
        """The place whose wild Pokemon a fallen one's reel holds, which for
        a starter is Route 201."""
        name = HOME if area == next(iter(self.catches)) else area
        return next(a for a in plrun.world()[0]["areas"] if a["name"] == name)

    def spin(self, n):
        """The comeback spin (docs/oxide/comeback-spin.md), used the moment
        the deaths have bought it: one reel, set by one of the fallen, with
        the wild Pokemon of its place that are no Ghosts and of no family the
        run has ever caught. A place left empty is passed over."""
        while len(self.spins) < len(PRICES) and self.fallen >= PRICES[len(self.spins)]:
            k, now = len(self.spins), pool.split_index(fights()[n]["split"])
            ctx = plrun.world()[0]
            known = {plrun.line(c.species) for c in self.catches.values() if self.has(c, n)} | {plrun.line(s[3]) for s in self.spins}
            if self.plain:
                known |= favourites()
            for area in sorted(self.dead, key=lambda a: plrun.luck(self.number, a, k, "reel")):
                odds = collections.Counter()
                for o in self.reel(area)["options"]:
                    if o.kind in WILD and o.repel is None and not o.requires and ctx["rank"].get(o.split, 99) <= now:
                        for sp, share in o.shares.items():
                            if plrun.line(sp) not in known and not ghost(sp):
                                odds[sp] += share
                if odds:
                    break
            else:
                return
            at = plrun.luck(self.number, area, k, "spin") * sum(odds.values())
            for sp in sorted(odds):
                at -= odds[sp]
                if at <= 0:
                    break
            self.spins.append([area, sp, n, self.catches[area].species])
            self.catches[area] = self.prize(area, sp)
            del self.dead[area]
            self.paths.pop(area, None)
            if area in self.tms:
                self.tms[f"{area}, fallen {k}"] = self.tms.pop(area)

    def has(self, c, n):
        """Whether this run holds a catch by fight n: a Pokemon handed over by
        a beaten trainer never comes to a run that walked past the fight."""
        return has(c, n) and prizes_of().get(c.area) not in self.past

    def living(self, n):
        """[(area, catch)] the run can field at fight n. A trade counts once
        the place is reached, if the Pokemon it costs still lives; without it
        the place's own catch was what the run took."""
        out = []
        for a, c in self.catches.items():
            if a in self.dead or a in self.gone or not self.has(c, n):
                continue
            out.append((a, c))
        return out

    def settle_trades(self, n):
        """Trades due by fight n: the Pokemon handed over leaves the box. One
        that fell before the trade leaves the run the place's own catch."""
        for a, c in list(self.catches.items()):
            if c.cost and self.has(c, n) and c.cost not in self.gone:
                if c.cost in self.dead:
                    tag = f"whole / {self.number} / {a}"
                    sex = fs.rolled_gender(c.own, tag)
                    self.catches[a] = c._replace(species=c.own, level=plniche.catch_level(c.own, c.split), cost=None,
                                                 gender=sex if gendered(c.own) else usual(c.own))
                else:
                    self.gone.add(c.cost)

    def allowed(self, area, rec, split, boss):
        """The items this version of a catch still has to be given ({item:
        1}), or None where it cannot be: its line went another way, a stone
        or TM it wants is used up, or it is an ordinary fight, on which no TM
        is spent."""
        path = self.paths.get(area)
        if path and rec["path"][:len(path)] != path and path[:len(rec["path"])] != rec["path"]:
            return None
        if path and len(rec["path"]) < len(path):
            return None             # it has evolved further than this
        had = self.tms.get(area, [])
        want = [it for it in dict.fromkeys(rec["by_machine"].values()) if it not in had]
        if want and not boss:
            return None
        have = self.spare(split)
        if any(have.get(it, 0) < 1 for it in want):
            return None
        stones = [it for it in rec["evolved_with"] if it not in had]
        if any(have.get(it, 99) < 1 for it in stones):
            return None
        return dict.fromkeys(want + stones, 1)

    def spare(self, split):
        """{item: copies left}, of the TMs and the items lines evolve by."""
        have = dict(goal.copies(split))
        for given in self.tms.values():
            for it in given:
                if it in have:
                    have[it] -= 1
        return have


# ---- a leg: the sixes it could be -----------------------------------------------------------------------------

_JOB = {}


def way_and_tms(rec):
    return ">".join(rec["path"]), rec["scarce"]


def variant(f, starter):
    return goal.met(f["row"], starter)[:2]


def in_reach(rec, plain, v, free):
    """This version of a catch, or where some of its TMs are used up the one
    with those it can still have: the moves paper gives it without any TM
    fill the gaps, and its margins are that one's. None where that leaves no
    TM at all."""
    gone = {m for m, it in rec["by_machine"].items() if not free(it)}
    if not gone:
        return rec
    own = {m: it for m, it in rec["by_machine"].items() if m not in gone}
    bare = plain[way_and_tms(rec)[0], False]
    four = [m for m in rec["picks"][v] if m not in gone]
    if not any(m in own for m in four):
        return None
    four = (four + [m for m in bare["picks"][v] if m not in four])[:4]
    return dict(rec, by_machine=own, rows=bare["rows"], picks={**dict(enumerate(rec["picks"])), v: four}, scarce=False)


def on_paper(run, hard, ns, boss, read=None):
    """A run's box on paper for a leg: (keys, state, margins), a key for each
    way a catch can be brought. `hard` is the leg's hardest fight, which the
    six takes its moves from; in a gauntlet and at the League the paper of
    every fight counts. `read` gives a fight's paper."""
    read = read or _JOB["paper"].__getitem__
    look = [hard] + [n for n in ns if n != hard]
    papers = [read(n) for n in look]
    vs = [variant(fights()[n], run.starter)[1] for n in look]
    split, keys, st, rows = fights()[hard]["split"], [], {"pokemon": {}, "moves": {}, "pool": {}}, []
    spare = run.spare(split)
    for area, c in run.living(ns[0]):
        others = [{way_and_tms(r): r for r in p.get(identity(c), ())} for p in papers]
        had = run.tms.get(area, [])
        free = lambda it: it in had or (boss and spare.get(it, 0) > 0)
        for j, rec in enumerate(papers[0].get(identity(c), ())):
            rec = in_reach(rec, others[0], vs[0], free)
            cost = rec and run.allowed(area, rec, split, boss)
            if cost is None:
                continue
            k = f"{area}#{j}"
            # Where the TMs change nothing, paper keeps no second version.
            way, tms = way_and_tms(rec)
            same = [o.get((way, tms)) or o[way, False] for o in others]
            keys.append(k)
            st["pokemon"][k] = dict({x: y for x, y in rec.items() if x not in ("rows", "picks", "pool", "machines")}, catch=area, area=area, held=False,
                                    evolved_with=[it for it in cost if it in rec["evolved_with"]],
                                    by_machine={m: it for m, it in rec["machines"].items() if it not in had and free(it)})
            st["moves"][k] = rec["picks"][vs[0]]
            st["pool"][k] = list(dict.fromkeys([*st["moves"][k], *rec["pool"], *(m for m, it in rec["machines"].items() if free(it))]))
            rows.append(np.hstack([p["rows"][v] for p, v in zip(same, vs)]))
    st["copies"] = {it: n for it, n in run.spare(split).items()}
    return keys, st, np.array(rows, float)


def options(run, hard, ns, boss, planned=None):
    """What a run could bring to a leg: its members with their records and
    moves, the best sixes on paper, and the last six it brought. A fight that
    is `planned` like a boss is given a boss's choice of members and moves,
    though TMs are spent on bosses alone."""
    planned = boss if planned is None else planned
    keys, st, M = on_paper(run, hard, ns, boss)
    slots = plteam.Slots(st, keys, M)
    U = slots.upper()
    C = np.clip(U, -3, 3)
    good = set(np.argsort(-C.sum(1), kind="stable")[:CAUGHT].tolist())
    good |= set(np.argsort(-C, axis=0, kind="stable")[:2].ravel().tolist())
    keep = [k for i in sorted(good) for k in slots.cands[slots.slots[i]]]
    had = [k for k in keys if st["pokemon"][k]["area"] in run.last]
    keep = [k for k in keys if k in set(keep) | set(had)]
    at = {k: i for i, k in enumerate(keys)}
    slots = plteam.Slots(st, keep, M[[at[k] for k in keep]])
    how = RACE["planned" if planned else "ordinary"]
    sixes = [list(t) for _s, t in slots.top(how["top"], 2 if len(slots.slots) > 7 else 1)]
    last = slots.team([next(k for k in keep if st["pokemon"][k]["area"] == a) for a in run.last
                       if any(st["pokemon"][k]["area"] == a for k in keep)]) if run.last else ()
    beats = {st["pokemon"][k]["area"]: 0 for k in keys}
    for k, row in zip(keys, M):
        a = st["pokemon"][k]["area"]
        beats[a] = max(beats[a], int((row[:len(row) // 2] > 0).sum()))
    # A run with fewer than six left, or a last six with a gap, is filled from
    # the sixes on paper.
    if last and len(last) < 6:
        for k in (sixes[0] if sixes else []):
            if len(last) < 6 and slots.slot_of[k] not in {slots.slot_of[x] for x in last}:
                last = tuple(last) + (k,)
        last = slots.team(last)
    need = set(keep) if planned else {k for s in sixes for k in s} | set(last)
    keep = [k for k in keep if k in need]
    return {"run": run.number, "keys": keep, "rec": {k: st["pokemon"][k] for k in keep},
            "moves": {k: st["moves"][k] for k in keep}, "pool": {k: st["pool" if planned else "moves"][k] for k in keep},
            "M": M[[at[k] for k in keep]], "copies": st["copies"],
            "sixes": sixes, "last": list(last), "beats": beats, "alive": len(beats)}


def _options_job(at):
    r = _JOB["runs"][at]
    return options(r, _JOB["hard"], _JOB["ns"], _JOB["boss"], _JOB["planned"])


# ---- a leg: playing it ----------------------------------------------------------------------------------------

class Apart(Exception):
    """Python and C have parted ways in a fight."""


class Ledger:
    """What each member of a six did, added up over the goes it is shown."""

    KINDS = ("in", "turns", "damage", "kills", "status", "hazards", "took", "hits", "pivots", "sacked", "fell", "healed")

    def __init__(self, team):
        self.rows, self.off = [collections.Counter() for _ in team], 0

    def add(self, st, setup, boss_keys, flags, lead, row, seed, start=None):
        """What each did in this go, added to the book. A go that Python plays
        another way than C did is counted in `off` and left out."""
        mine = [collections.Counter() for _ in self.rows]
        try:
            same = self.watch(mine, st, setup, boss_keys, flags, lead, row, seed, start)
        except Apart:
            same = False
        if same:
            for total, one in zip(self.rows, mine):
                total.update(one)
        else:
            self.off += 1

    @staticmethod
    def watch(rows, st, setup, boss_keys, flags, lead, row, seed, start=None):
        """Play the fight `row` once more in Python on its own dice, watching:
        "in" goes it took part in, "turns" on the field, "damage" done as
        shares of an enemy's HP (its poison and hazards too), "took" the same
        of its own, "hits" it lived through, "pivots" it switched into and
        kept three quarters of its HP, and "sacked" goes it fell having done
        nothing. False when it did not come out as it did in C."""
        rng = random.Random(seed)
        b = plplan.clone(start or plfast.opening(st, setup.team, boss_keys, flags, lead))
        b.dice, b.rng = pl.RunDice(rng), rng
        log, me = list(row["line"]), b.p.mons
        blame, laid, seen, did = {}, None, set(), collections.Counter()

        def pick_(b_):
            bench = [i for i, m in enumerate(b_.p.mons) if m.hp > 0 and i != b_.p.active]
            if len(bench) <= 1:
                return bench[0] if bench else None
            if b_.p.cur().hp > 0 or (b_.b.alive() and b_.b.cur().hp <= 0):
                return plfast.quick_replacement(b_)
            name = log.pop(0)[2][len("in comes "):] if log else None
            i = next((i for i in bench if b_.p.mons[i].species == name), None)
            if i is None:
                raise Apart
            return i
        while b.turn < plfast.TURN_CAP and b.p.alive() and b.b.alive():
            _t, who, what = log.pop(0) if log else (0, None, None)
            at = b.p.active
            act = next((a for a in plplan.options(b)
                        if (a[1].name if a[0] == "move" else "to " + b.p.mons[a[1]].species) == what), None)
            # A plan made turns before may heal a Pokemon that is full by now,
            # which the planner itself no longer lists.
            act = act or next((("move", m) for m in b.p.cur().moves if m.name == what), None)
            if act is None or who != b.p.cur().species:
                raise Apart
            mine, foes = [m.hp for m in me], [m.hp for m in b.b.mons]
            ill, webs = [m.status for m in b.b.mons], hazards(b)
            foe = b.b.active
            with plfast.replacing(pick_):
                plplan.real_turn(b, act, rng)
            seen.add(at)
            rows[at]["turns"] += 1
            for j, (m, was) in enumerate(zip(b.b.mons, foes)):
                if m.hp < was:
                    # What an enemy off the field, or one its status wears down
                    # while the player switches, loses is put to who caused it.
                    by = blame.get(j, at) if (act[0] != "move" or j != foe) else at
                    by = laid if j != foe and laid is not None else by
                    rows[by]["damage"] += (was - m.hp) / m.maxhp
                    did[by] += 1
                    if m.hp <= 0:
                        rows[by]["kills"] += 1
                if m.status and not ill[j]:
                    blame[j] = at
                    rows[at]["status"] += 1
                    did[at] += 1
            if hazards(b) > webs:
                laid = at
                rows[at]["hazards"] += 1
                did[at] += 1
            for i, (m, was) in enumerate(zip(me, mine)):
                if m.hp < was:
                    rows[i]["took"] += (was - m.hp) / m.maxhp
                    rows[i]["hits"] += m.hp > 0
                elif m.hp > was:
                    rows[i]["healed"] += (m.hp - was) / m.maxhp
                if was > 0 and m.hp <= 0:
                    seen.add(i)
                    rows[i]["fell"] += 1
                    rows[i]["sacked"] += not did[i]
            if act[0] == "switch":
                i = act[1]
                seen.add(i)
                if me[i].hp > 0 and mine[i] - me[i].hp <= me[i].maxhp / 4:
                    rows[i]["pivots"] += 1
                    did[i] += 1
        for i in seen:
            rows[i]["in"] += 1
        return bool(b.p.alive() and not b.b.alive()) == row["won"] and b.turn == row["turns"] and \
            sum(m.hp <= 0 for m in me) == row["deaths"]

    def share(self, goes):
        """A go's worth of it, out of this many shown."""
        goes = max(1, goes - self.off)
        return [{k: round(r[k] / goes, 3) for k in self.KINDS if r[k]} for r in self.rows]


def hazards(b):
    """How much lies on the trainer's side of the field."""
    return sum(b.b.hazards.values()) + b.b.web


class Here:
    """A pool whose workers are this process."""

    @staticmethod
    def imap(job, todo):
        return map(job, todo)

    @staticmethod
    def map(job, todo, chunksize=1):
        return [job(x) for x in todo]

    @staticmethod
    def apply(job, args):
        return job(*args)


def practise(st, setup, practices):
    """What this six learns here from this many practices, joined as the
    scorer joins them."""
    boss_keys, flags = pick._JOB["boss_keys"], pick._JOB["flags"]
    setup = setup._replace(lead=setup.lead or 0)
    # Told apart as the scorer tells them, where there are more than it joins.
    proof = 4 * pick.BATCH if practices > pick.JOINED else 1
    return pick.joined([pick.practised(st, boss_keys, flags, setup, i, proof, {}) for i in range(practices)])


def player(st, setup, looks, practices=0, mine=None):
    """(a function that plays the fight on a die, the search's own state of
    the fight): the shared player, or one that has practised this six here
    this many times, or that has `mine` from doing so. Only the newest one
    can play."""
    s, start, search = pick._shared_search(st, setup, seed=1)
    if practices or mine:
        boss_keys, flags = pick._JOB["boss_keys"], pick._JOB["flags"]
        setup = setup._replace(lead=setup.lead or 0)
        mine = mine or practise(st, setup, practices)
        start = plfast.opening(s, setup.team, boss_keys, flags, setup.lead)
        search = pick.played_by(mine, s, setup.team, boss_keys, start)
    if looks > plfast.LOOKS:
        plfast.for_reading(search)
    return (lambda seed: plfast.read_one(search, start, seed, looks)), s


def through(args, ns, seat):
    """[(worth, won, deaths, lead)] of this six over a whole gauntlet on these
    dice, for a race: a fallen member is out of the fights still to come, and
    a lost fight ends it. `seat` readies a fight of it. The goes that come to
    a fight with the same members standing are played together, since the
    engine keeps one fight's answers at a time."""
    setup, seeds, hints = args
    everyone = tuple(range(len(setup.team)))
    stay, done, first = {x: everyone for x in seeds}, collections.Counter(), {}
    for i, n in enumerate(ns):
        st, boss_keys, flags = seat(n)
        together = collections.defaultdict(list)
        for x in seeds:
            if done[x] == i:
                together[stay[x]].append(x)
        for who, dice in together.items():
            plplan.reset()
            now = make_again(st, setup, who)
            s, _start, search = pick._shared_search(st, now, seed=1)
            starts = [plfast.opening(s, now.team, boss_keys, flags, k) for k in range(len(who))]
            lead = plfast.best_lead(search, starts, pick.LEAD_LOOKS)
            for x in dice:
                first.setdefault(x, lead)
                r = plfast.read_one(search, starts[lead], x + 101 * i)
                stay[x] = tuple(k for k, left in zip(who, r["left"]) if left[0] > 0)
                done[x] += r["won"]
    rows = []
    for x in seeds:
        fell, won = len(everyone) - len(stay[x]), done[x] == len(ns)
        rows.append((won + 0.2 * done[x] / len(ns) - 0.04 * fell, won, fell, first[x]))
    return rows, hints


def summed(rows):
    n = len(rows)
    return {"won": round(sum(r["won"] for r in rows) / n, 3), "faints": round(sum(r["deaths"] for r in rows) / n, 3),
            "clean": round(sum(r["won"] and not r["deaths"] for r in rows) / n, 3),
            "worth": round(sum(r["worth"] for r in rows) / n, 4), "turns": round(sum(r["turns"] for r in rows) / n, 1)}


def _leg_job(at):
    """One run through the leg."""
    opt, run = _JOB["options"][at], _JOB["runs"][at]
    ns, hard, boss, keen, (looks, practices, sixes_tried) = _JOB["ns"], _JOB["hard"], _JOB["boss"], _JOB["planned"], _JOB["looks"]
    plplan.reset()
    of = opt["of"]                               # its keys in the leg's shared states
    back = {v: k for k, v in of.items()}
    keys = [of[k] for k in opt["keys"]]
    v = lambda n: variant(fights()[n], run.starter)[1]

    def seat(n):
        st, teams, flags = _JOB["states"][n]
        st = dict(st, pokemon=dict(st["pokemon"], **{of[k]: dict(st["pokemon"][of[k]], **opt["rec"][k]) for k in opt["keys"]}),
                  copies=opt["copies"])
        pick._start(st, keys, teams[v(n)], flags[v(n)], {of[k]: opt["pool"][k] for k in opt["keys"]})
        return st, teams[v(n)], flags[v(n)]
    st, boss_keys, flags = seat(hard)
    moves = {of[k]: list(opt["moves"][k]) for k in opt["keys"]}
    slots = plteam.Slots(dict(st, moves=moves), keys, opt["M"])
    make = lambda team: pick.with_items(st, team, {k: moves[k] for k in team})
    t0, how, tried, hints = time.time(), "kept", [], {}
    setup = trained = None
    last = [of[k] for k in opt["last"]]
    goes, long = range(40_000, 40_000 + TRIAL), len(ns) > 1
    job = (lambda x: through(x, ns, seat)) if long else pick._race_job
    if last:
        first = make(tuple(sorted(last, key=keys.index)))
        rows, hints = job((first, goes, {}))
        faints = sum(r[2] for r in rows) / len(rows)
        if not keen and all(r[1] for r in rows) and faints <= CLEAN:
            setup = first._replace(lead=collections.Counter(r[3] for r in rows).most_common(1)[0][0])
    if setup is None:
        how, sixes = "raced", ([last] if last else []) + [[of[k] for k in s] for s in opt["sixes"]]
        full = boss and sixes_tried > 1
        plan = GAUNTLET if long else RACE["thorough" if full else "planned" if boss and practices else "boss" if keen else "ordinary"]
        best = pick.race(st, sixes, slots, moves, Here, seed=run.number, log=lambda *_a: None,
                         how=dict(plan, top=plan["top"] + 1), make=make, job=job)
        setup, hints = best[0], {}
        tried = [[opt["rec"][back[k]]["area"] for k in s.team] for s in best[1:4]]
        if keen and practices and not long:
            two = [pick.tune(st, s, Here, run.number + i, log=lambda *_a: None)[0]
                   for i, s in enumerate(best[:sixes_tried if boss else 1])]
            setup = two[0]
            if full:
                # Each six with its own practice, on the dice the scorer proves its players with.
                dice = [x for lot in pick.proof_dice() for x in lot]
                best = None
                for s in two:
                    mine = practise(st, s, practices)
                    go, _s = player(st, s, looks, mine=mine)
                    worth = sum(go(x)["worth"] for x in dice)
                    if best is None or worth > best:
                        best, trained, setup = worth, mine, s
    st, boss_keys, flags = seat(hard)
    took = {"pick": round(time.time() - t0, 2)}
    # An ordinary fight worth planning gets the practice it always had.
    light = min(practices, PLAYERS["rehearsed"][1])
    of_area = lambda k: opt["rec"][back[k]]["area"]
    given = {}

    def led(now):
        """The six with the lead that comes out best in a few goes."""
        rows, _h = pick._race_job((now, range(41_000, 41_006), {}))
        return now._replace(lead=collections.Counter(r[3] for r in rows).most_common(1)[0][0])

    def anew(st, dead):
        """The best six on paper for this fight without the dead, once a run
        is lost midway through a gauntlet and is played on."""
        left = [i for i, k in enumerate(keys) if of_area(k) not in dead]
        box = plteam.Slots(st, [keys[i] for i in left], opt["M"][left])
        return led(make(tuple(box.top(1, 2 if len(box.slots) > 7 else 1)[0][1])))
    out, dead = [], set()
    for step, n in enumerate(ns):
        f = fights()[n]
        if n != hard or step:
            st, boss_keys, flags = seat(n)
        stay = [i for i, k in enumerate(setup.team) if of_area(k) not in dead]
        if not stay:
            break
        now = setup if n == hard and not step else led(make_again(st, setup, stay))
        dice = int(plrun.luck(run.number, f["slug"], "fight") * 1_000_000)
        many, t1 = MEASURE["boss" if boss else "ordinary"], time.time()
        go, s = player(st, now, looks, (practices if boss else light) if keen else 0,
                       trained if n == hard and not step else None)
        planned = bool(practices) and (keen or sum(go(x)["deaths"] for x in range(43_000, 43_000 + TRIAL)) > HARD * TRIAL)
        if planned and not keen:
            go, s = player(st, now, looks, light)
        took["ready"], t1 = round(time.time() - t1, 2), time.time()
        real, tries = go(dice), 1
        won = real["won"]
        seeds = range(MEASURED + 100 * n, MEASURED + 100 * n + many)
        rows = [go(x) for x in seeds]
        took["play"], t1 = round(time.time() - t1, 2), time.time()
        book, once = Ledger(now.team), Ledger(now.team)
        for x, r in zip(seeds, rows):
            book.add(s, now, boss_keys, flags, now.lead or 0, r, x)
        once.add(s, now, boss_keys, flags, now.lead or 0, real, dice)
        took["watch"] = round(time.time() - t1, 2)
        areas, turns = [of_area(k) for k in now.team], real["turns"]
        again = now
        if not won and step:
            setup = again = anew(st, dead)
            go, _s = player(st, again, looks, light if planned else 0)
        for k in now.team + again.team:
            rec = opt["rec"][back[k]]
            taught = [rec["by_machine"][m] for m in dict(zip(now.team + again.team, now.moves + again.moves))[k] if m in rec["by_machine"]]
            given[of_area(k)] = (rec["path"], [*rec["evolved_with"], *taught])
        while not real["won"] and tries < TRIES:
            real, tries = go(dice + 7919 * tries), tries + 1
        fell = [of_area(k) for k, left in zip(again.team, real["left"]) if left[0] <= 0] if real["won"] else []
        line = {"run": run.number, "fight": f["slug"], "n": n, "split": f["split"], "role": f["role"],
                "level": st["pokemon"][now.team[0]]["level"], "alive": opt["alive"] - len(dead),
                "how": how if not step else "same", "planned": planned, "lead": areas[now.lead or 0],
                "six": [{"area": a, "caught": st["pokemon"][k]["caught"], "is": st["pokemon"][k]["constant"],
                         "moves": list(mv), "item": it, "ability": st["pokemon"][k]["ability"]}
                        for a, k, mv, it in zip(areas, now.team, now.moves, now.held)],
                "won": won, "tries": tries, "fell": fell,
                "to": [foe for _m, foe in real["faints"]], "turns": turns,
                "mean": summed(rows), "work": book.share(many), "did": once.share(1), "off": book.off + once.off,
                "spread": dict(collections.Counter(r["deaths"] if r["won"] else "lost" for r in rows)),
                "paper": round(float(plteam.score_rows(opt["M"][[keys.index(k) for k in now.team]])), 2),
                "faints": dict(collections.Counter(f"{m}|{foe}" for r in rows for m, foe in r["faints"])),
                "beats": opt["beats"] if not step else None, "others": tried if not step else None}
        if boss and WITHOUT and len(ns) == 1:
            t0 = time.time()
            settled = dict(moves, **{k: list(m) for k, m in zip(now.team, now.moves)})
            line["without"] = without(st, now, slots, lambda team: pick.with_items(st, team, {k: settled[k] for k in team}))
            took["without"] = round(time.time() - t0, 2)
        if run.keeps < 1:
            who = {plteam.species_name(st["pokemon"][k]["constant"]): of_area(k) for k in again.team}
            let_off(run, line, [who.get(m) for m, _foe in real["faints"]], real["won"])
        dead |= set(line["fell"])
        line["took"], took = took, {}
        out.append(line)
        if not real["won"]:
            break                   # waved through: nothing here says who would have fallen
    return out, [of_area(k) for k in setup.team], given


def let_off(run, line, order, won):
    """Turn a fight's line into a better player's, who loses run.keeps of what
    the simulated one loses. In the go that counts, each faint stands with
    that chance, and so does the loss of a fight that was `won` in the end;
    the averages come down by the same share. `order` is the place each faint
    of that go came from.

    Ian's four blind wins cost 4 Pokemon where the simulated player loses
    about 7: too few fights to say more than that he loses between half and
    all of what it does (2026-12-26)."""
    keep = run.keeps
    stands = lambda *what: plrun.luck(run.number, line["fight"], *what) < keep
    if won and not line["won"] and not stands("the loss"):
        line["won"], line["tries"] = True, 1
    spared = [a for a in line["fell"] if not stands(a, "falls")]
    line.update(keeps=keep, spared=spared, fell=[a for a in line["fell"] if a not in spared],
                to=[foe for foe, a in zip(line["to"], order) if a not in spared])
    many, spread = sum(line["spread"].values()), collections.Counter()
    for k, goes in line["spread"].items():
        # A loss that does not stand is a win that costs what it may.
        fell, goes = (len(line["six"]) - 1, goes * (1 - keep)) if k == "lost" else (k, goes)
        for left in range(fell + 1):
            spread[left] += goes * math.comb(fell, left) * keep ** left * (1 - keep) ** (fell - left)
    lost = line["spread"].get("lost", 0) * keep
    line["spread"] = {k: round(v, 3) for k, v in [*sorted(spread.items()), ("lost", lost)] if v >= .0005}
    mean = line["mean"]
    mean.update(won=round(1 - (1 - mean["won"]) * keep, 3), faints=round(mean["faints"] * keep, 3), clean=round(spread[0] / many, 3))
    line["faints"] = {k: round(v * keep, 2) for k, v in line["faints"].items()}
    for at, work, did in zip([m["area"] for m in line["six"]], line["work"], line["did"]):
        if "fell" in work:
            work["fell"] = round(work["fell"] * keep, 3)
        if at in spared:
            did.pop("fell", None)
    for x in line.get("without") or []:
        if x:
            x.update(faints=round(x["faints"] * keep, 2), won=round(x["won"] * keep, 2))


def make_again(st, setup, stay):
    """The members still standing, with the moves they walked in with and the
    items the scorer's rule hands them for this fight."""
    return pick.with_items(st, [setup.team[i] for i in stay], {setup.team[i]: list(setup.moves[i]) for i in stay})


def without(st, setup, slots, make):
    """[how much worse the fight goes, in worth, faints and wins, with each
    member swapped for the best the box has instead of it]. `make` gives both
    sixes their items by the same rule."""
    dice = range(SWAPPED, SWAPPED + WITHOUT)
    # Each fight is led by whoever looks best for it, on both sides alike.
    goes = lambda team: np.mean([r[:3] for r in pick._race_job((make(team), dice, {}))[0]], 0)
    base, out = goes(setup.team), []
    for i, k in enumerate(setup.team):
        rest = [x for x in setup.team if x != k]
        used = {slots.slot_of[x] for x in setup.team}
        best = None
        for s in slots.slots:
            if s in used:
                continue
            team = slots.team([slots.slot_of[x] for x in rest] + [s])
            if plteam.overspent(st, [slots.cost[x] for x in team]):
                continue
            score = float(plteam.score_rows(slots.M[[slots.pos[x] for x in team]]))
            if best is None or score > best[0]:
                best = (score, team, s)
        if best is None:
            out.append(None)
            continue
        worth, won, faints = goes(tuple(best[1])) - base
        out.append({"worth": round(-worth, 3), "faints": round(faints, 2), "won": round(-won, 2),
                    "for": st["pokemon"][best[2]]["area"]})
    return out


def leg_states(ns, records):
    """{fight: (state, [each team's enemies], [their AI flags])} for the
    records the runs could bring, all of them in every fight of the leg."""
    out = {}
    for n in ns:
        f = fights()[n]
        trainers = goal.trainers_of(f["row"])
        key, lvl = f["row"]["story"] or f"tr:{trainers[0]['tr_id']}", level(n, trainers[0])
        recs = [dict(r, level=lvl) for r in records]
        prep = goal.plscore.prepare(goal.plscore.parse_fight(key), given_side=recs)
        st = prep["st"]
        st["item_stock"] = goal.with_copies(fs.player_items(f["split"]), f["split"])
        st["copies"] = {}
        out[n] = (st, [v[0] for v in prep["variants"]], [v[1] for v in prep["variants"]])
    return out


def _play_leg(ns, runs, looks, procs, planned, back):
    """A leg for every run, in a process of its own, so that all it took is
    given back when it ends."""
    try:
        boss = any(fights()[n]["role"] in ("boss", "optional boss") for n in ns)
        size = lambda n: sum(m["level"] for m in goal.trainers_of(fights()[n]["row"])[0]["party"])
        hard = max(ns, key=size)
        papers = {}
        for n in ns:
            papers[n] = kept(n)
        t0 = time.time()
        _JOB.update(paper=papers, runs=runs, hard=hard, ns=ns, boss=boss, planned=boss or planned, looks=looks)
        with plplan.fork_pool(procs, plplan.ROOM) as p:
            opts = p.map(_options_job, range(len(runs)))
        # The runs' members, each Pokemon with its four moves once, and with
        # every move a boss's six may be tuned to.
        shared, records = {}, []
        for o in opts:
            o["of"] = {}
            for k in o["keys"]:
                r = o["rec"][k]
                tag = json.dumps([r["constant"], r["ability"], r["gender"], o["moves"][k]])
                # Two of a run's own never share one, or a six would lose one.
                while (tag in shared) and shared[tag] in o["of"].values():
                    tag += "+"
                if tag not in shared:
                    shared[tag] = f"p{len(records)}"
                    records.append(dict(r, moves=[]))
                o["of"][k] = shared[tag]
                mine = records[int(shared[tag][1:])]["moves"]
                mine += [m for m in o["pool"][k] if m not in mine]
        t1 = time.time()
        states = leg_states(ns, records)
        t2 = time.time()
        for st, _t, _f in states.values():
            plengine.prepare(st)
        _JOB.update(options=opts, states=states)
        with plplan.fork_pool(procs, plplan.ROOM) as p:
            got = p.map(_leg_job, range(len(runs)))
        back.send((got, {"options": round(t1 - t0, 1), "states": round(t2 - t1, 1), "play": round(time.time() - t2, 1),
                         "pokemon": len(records)}))
    except BaseException as e:          # shown in the parent, which stops there
        import traceback
        back.send((e if isinstance(e, Exception) else RuntimeError(str(e)), traceback.format_exc()))
        raise


def play_leg(ns, runs, looks, procs, planned=False):
    """[(a line a fight, the six's places, what they were given)] a run, and
    the seconds it took. A player who practises looks at a fight again, as at
    a boss, where the first six it thought of loses more than it should, and
    plans a gauntlet from the start."""
    planned = planned or len(ns) > 1 and looks[1] > 0
    ours, theirs = multiprocessing.get_context("fork").Pipe(False)
    p = multiprocessing.get_context("fork").Process(target=_play_leg, args=(ns, runs, looks, procs, planned, theirs))
    p.start()
    theirs.close()
    got, took = ours.recv()
    p.join()
    if isinstance(got, Exception):
        raise SystemExit(took)
    hard = [i for i, (rows, _a, _g) in enumerate(got) if any(x["planned"] for x in rows)]
    if hard and not planned and not any(fights()[n]["role"] in ("boss", "optional boss") for n in ns):
        again, more = play_leg(ns, [runs[i] for i in hard], looks, procs, True)
        for i, x in zip(hard, again):
            got[i] = x
        took = {k: round(took[k] + more[k], 1) for k in took}
    return got, took


def judged(n, run, player="careful"):
    """A double battle's line, by judgement: plwhole_doubles.json holds what
    each costs fightsim's own simple player ([faints a go, share lost]), and
    SIMPLE brings that to this player. Who falls is drawn from the last six."""
    f = fights()[n]
    mean, risk = [a * b * run.keeps for a, b in zip(_doubles()[f["slug"]], SIMPLE[player])]
    left, x, many = [a for a in run.last if a not in run.dead], plrun.luck(run.number, f["slug"], "faints"), 0
    p = total = math.exp(-mean)
    while total < x and many < max(0, len(left) - 1):
        many += 1
        p *= mean / many
        total += p
    left.sort(key=lambda a: plrun.luck(run.number, f["slug"], a))
    return {"run": run.number, "fight": f["slug"], "n": n, "split": f["split"], "role": f["role"], "judged": True,
            "won": plrun.luck(run.number, f["slug"], "lost") >= risk, "fell": left[:many], "six": [], "mean": {"faints": round(mean, 2), "won": round(1 - risk, 3)}}


@functools.lru_cache(maxsize=None)
def _doubles():
    with open(os.path.join(os.path.dirname(__file__), "plwhole_doubles.json")) as fh:
        return json.load(fh)


# ---- the whole of it --------------------------------------------------------------------------------------------

def rolled(numbers, plain=False, least=1.0):
    """[Run], half of them taking the optional fights as they come. Each takes
    its own share of the simulated player's losses, from `least` to all of
    them, spread evenly over any count of runs."""
    keeps = lambda x: round(least + (1 - least) * (x * 0.6180339887 % 1), 3)
    return [Run(x, plrun.luck(x, "prizes") < 0.5, plain, keeps(x)) for x in numbers]


def costly(mean):
    return mean["won"] < SAFE or mean["faints"] > WORTH


def bury(run, lines, given):
    for area, (path, items) in given.items():
        run.paths[area] = path if len(path) >= len(run.paths.get(area, [])) else run.paths[area]
        run.tms[area] = list(dict.fromkeys(run.tms.get(area, []) + items))
    for line in lines:
        if not line["won"] and run.lost is None:
            run.lost = line["fight"]
        for a in line["fell"]:
            run.dead[a] = line["fight"]
            run.fallen += 1


def as_the_scorer(run, n):
    """The run's dead by fight n as plrun rolls them, in place of its own: what
    the scorer's boxes hold, to set this tool's readings beside the
    scorer's."""
    now = pool.split_index(fights()[n]["split"])
    falls = plrun.fallen(run.number)
    run.dead = {place: "rolled" for sp, _now, place in plrun.visits(run.number) if falls.get(sp, 99) < now}
    run.last = []


def back_to(name, slug):
    """Take a play back to the leg this fight is in, as the runs stood
    there."""
    at = next(i for i, (_leg, ns) in enumerate(legs()) if slug in [fights()[n]["slug"] for n in ns])
    out = os.path.join(OUT, name)
    with open(os.path.join(out, "states", f"{at:03d}.json")) as fh:
        state = fh.read()
    path = os.path.join(out, "lines.jsonl")
    with open(path) as fh:
        kept = [x for x in fh if json.loads(x)["n"] < legs()[at][1][0]]
    write(path, "".join(kept))
    write(os.path.join(out, "state.json"), state)


def write(path, text):
    with open(path + ".part", "w") as fh:
        fh.write(text)
    os.replace(path + ".part", path)


def passes(run, f, mean, gyms):
    """Whether a run walks past this fight, which on average goes as `mean`:
    one that is optional, and that it does not care for or finds too costly. A
    gym's trainers are fought as `gyms` says: "all" of them, those in the
    "way" alone, or the "cheap" ones too."""
    if f["role"] == "gym":
        return not f["in_the_way"] and (gyms == "way" or (gyms == "cheap" and costly(mean)))
    return f["role"] in ("prize", "optional boss") and (not run.prizes or costly(mean))


def play(name, numbers, player="careful", procs=None, only=None, stop=None, scorers=False, plain=False, gyms="way", least=1.0):
    """Take these runs through the game: OUT/name/lines.jsonl, a line a run
    and fight, state.json, from which a stopped play goes on, and in states/
    how the runs stood before each leg."""
    procs = procs or os.cpu_count()
    out = os.path.join(OUT, name)
    os.makedirs(os.path.join(out, "states"), exist_ok=True)
    saved = os.path.join(out, "state.json")
    if os.path.exists(saved):
        with open(saved) as fh:
            s = json.load(fh)
        runs, at = [Run.of(r) for r in s["runs"]], s["leg"]
    else:
        runs, at = rolled(numbers, plain, least), 0
    if not plengine.start():
        raise SystemExit("this machine has no C compiler, and the fights in Python would take days")
    threaded(procs)
    fs.move("Tackle")
    t0 = time.time()
    for i, (leg, ns) in enumerate(legs()):
        if i < at or (only and not set(only) & {fights()[n]["slug"] for n in ns}):
            continue
        if (stop is not None and i >= stop) or (leg == LEAGUE and not only):
            break
        write(os.path.join(out, "states", f"{i:03d}.json"), json.dumps({"leg": i, "runs": [r.state() for r in runs]}))
        f, lines = fights()[ns[0]], []
        way = lambda r: f["way"] is None or (f["way"] == "the tunnel") == (plrun.luck(r.number, "way up") < 0.5)
        here = [r for r in runs if way(r)]
        for r in here:
            if scorers:
                as_the_scorer(r, ns[0])
            r.settle_trades(ns[0])
        single = [n for n in ns if fights()[n]["single"]]
        took = {}
        if single:
            catch_up(here, i, procs)
            got, took = play_leg(single, here, PLAYERS[player], procs)
            for r, (rows, areas, given) in zip(here, got):
                # An optional fight the run walks past is read all the same,
                # and costs it nothing. Its team can be looked up, so nobody
                # takes one that is likely to be lost.
                past = passes(r, f, rows[0]["mean"], gyms)
                for x in rows:
                    x["side"] = past
                lines += rows
                if past:
                    r.past.add(ns[0])
                    continue
                r.last = areas
                bury(r, rows, given)
        for n in ns:
            if not fights()[n]["single"]:
                for r in here:
                    x = judged(n, r, player)
                    x["side"] = passes(r, fights()[n], x["mean"], gyms)
                    lines.append(x)
                    if x["side"]:
                        r.past.add(n)
                    else:
                        bury(r, [x], {})
        for r in here:
            r.spin(ns[-1])
        with open(os.path.join(out, "lines.jsonl"), "a") as fh:
            for x in lines:
                fh.write(json.dumps(x, separators=(",", ":")) + "\n")
        write(saved, json.dumps({"leg": i + 1, "runs": [r.state() for r in runs]}))
        real = [x for x in lines if not x.get("judged")]
        mean = lambda k: sum(x["mean"][k] for x in real) / max(1, len(real))
        print(f"{i:3d} {f['split']:9s} {leg[:44]:44s} "
              + (f"won {mean('won'):.3f} faints {mean('faints'):.2f} kept {sum(x['how'] == 'kept' for x in real):3d} "
                 if real else "judged                         ")
              + f"dead {sum(len(r.dead) for r in runs) / len(runs):5.1f} lost {sum(r.lost is not None for r in runs):3d} "
              + f"{took} {time.time() - t0:.0f} s", flush=True)


# ---- the League ------------------------------------------------------------------------------------------------

def door(run):
    """The box a run stands before Aaron with, as plleague.box gives one: what
    it can still make of each of its living, with the TMs and stones it has
    left."""
    from . import plleague
    calc.remember()
    first = legs()[-1][1][0]
    f, split = fights()[first]["row"], fights()[first]["split"]
    five, recs = plleague.the_five({"whole": [Got(run.starter, *[None] * 9)]}), []
    for area, c in run.living(first):
        arrives = goal.arrival(goal.Catch(c.species, c.split, c.place, c.area), c.level) if c.cost else None
        for r in members(c.species, c.level, c.slot, c.gender, c.coin, f, five[-1][3], arrives):
            left = run.allowed(area, dict(r, by_machine={}), split, True)
            if left is None:
                continue
            had = run.tms.get(area, [])
            tms = {m: it for m, it in r["by_machine"].items() if it not in had}
            recs.append(dict(r, area=area, catch=area, held=False, evolved_with=list(left), by_machine=tms))
    stock, spare = fs.player_items(split), run.spare(split)

    def ready(recs):
        states = plleague.states(recs, five, stock)
        for st, _bk, _f in states:
            st["copies"] = {it: spare.get(it, 99) for it in st["copies"]}
        return states
    states, keys = ready(recs), [f"p{i}" for i in range(len(recs))]
    every = [k for _st, bk, _f in states for k in bk]
    more = goal.with_spares(states[0][0], keys, every, recs, plleague.merged(states, keys))
    if len(more) > len(recs):
        recs, keys = more, [f"p{i}" for i in range(len(more))]
        states = ready(recs)
    calc.remember(False)
    return dict(fights=states, keys=keys, recs=recs, five=five, starter=run.starter, refills=plleague.refills(five))


def league(name, numbers, procs, full=False):
    """The League read as one fight (plleague.read) on the boxes these runs of
    a play reach its door with: OUT/name/league/NNNN/result.json. That reading
    looks at few sixes and practises little (LEAGUE_HOW), which shows where a
    run ends better than how often it wins. `full` reads as the scorer reads
    its own boxes, starting from the six the short one found, if it has been
    made: OUT/name/league-full/NNNN/result.json."""
    from . import plleague
    with open(os.path.join(OUT, name, "state.json")) as fh:
        s = json.load(fh)
    own, folder = plleague.box, goal.box_dir
    for r in s["runs"]:
        if r["number"] not in numbers:
            continue
        run = Run.of(r)
        run.settle_trades(legs()[-1][1][0])
        at = lambda kind: os.path.join(OUT, name, kind, f"{run.number:04d}")
        plleague.box = lambda _run, _seed: door(run)
        goal.box_dir = lambda play, slug, seed: at("league") if slug == "league" else folder(play, slug, seed)
        try:
            plleague.read(name, run.number, procs, out_dir=at("league-full" if full else "league"),
                          how=None if full else LEAGUE_HOW, runs=(name,) if full else ())
        finally:
            plleague.box, goal.box_dir = own, folder


def _paper_job(args):
    n, wanted = args
    return paper(n, wanted)


def wants(every, n):
    """{identity: a Got like it} of all these runs' catches could bring to
    fight n."""
    wanted = {}
    for run in every:
        for c in run:
            if has(c, n):
                wanted.setdefault(identity(c), c)
            if c.cost and has(c, n):
                own = c._replace(species=c.own, level=plniche.catch_level(c.own, c.split), cost=None)
                own = own._replace(gender=own.gender if gendered(own.species) else usual(own.species))
                wanted.setdefault(identity(own), own)
    return wanted


def catch_up(runs, at, procs):
    """Paper for what these runs hold that a leg's fights were never worked
    out for, which a spin's prize is: this leg's, and with them those of the
    legs to come, a fight to a process."""
    every = [[c for a, c in r.catches.items() if a not in r.dead and a not in r.gone] for r in runs]
    single = lambda leg: [n for n in leg[1] if fights()[n]["single"]]

    def short(n):
        have = kept(n) if os.path.exists(paper_path(n)) else {}
        return {i: c for i, c in wants(every, n).items() if i not in have}
    if not any(short(n) for n in single(legs()[at])):
        return
    todo = [(n, short(n)) for n in [n for leg in legs()[at:] for n in single(leg)][:3 * procs]]
    with plplan.fork_pool(procs, 1) as p:
        for _ in p.imap(_paper_job, [x for x in todo if x[1]]):
            pass


def papers(numbers, procs, only=None, plain=False):
    """Every single battle on paper, for all these runs can bring to it."""
    every = [catches(x, plain) for x in numbers]
    todo = [(n, wants(every, n)) for n, f in enumerate(fights()) if f["single"] and not (only and f["slug"] not in only)]
    # A worker is replaced after each fight: it holds the whole box's answers.
    with plplan.fork_pool(procs, 1) as p:
        for _ in p.imap(_paper_job, todo):
            pass


def span(text):
    """[run numbers] of "1-40" or "658,3437"."""
    out = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += range(int(a), int(b or a) + 1)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--paper", action="store_true", help="work the fights out on paper for these runs")
    ap.add_argument("--play", metavar="NAME", help="take the runs through the game")
    ap.add_argument("--league", metavar="NAME", help="read the League on the boxes --runs of this play reach it with")
    ap.add_argument("--full", action="store_true", help="with --league: as the scorer reads its own boxes, over an hour each")
    ap.add_argument("--again", metavar="SLUG", help="with --play: go back to this fight first")
    ap.add_argument("--runs", type=span, default=span("1-40"), help="which runs, as 1-40 or 658,3437")
    ap.add_argument("--player", choices=sorted(PLAYERS), default="careful")
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--only", type=lambda s: s.split(","), help="these fights alone, by slug")
    ap.add_argument("--as-the-scorer", action="store_true", help="the deaths plrun rolls, not the run's own")
    ap.add_argument("--without-favourites", action="store_true", help="a game that holds none of Ian's favourites")
    ap.add_argument("--gyms", choices=("way", "cheap", "all"), default="way", help="the gym trainers a run fights (passes)")
    ap.add_argument("--least", type=float, default=1.0, metavar="SHARE",
                    help="each run loses its own share of what the simulated player does, from this to all of it")
    ap.add_argument("--legs", type=int, help="stop after this many legs")
    ap.add_argument("--list", action="store_true", help="print the legs in order")
    args = ap.parse_args(argv)
    fights()
    if args.list:
        for i, (name, ns) in enumerate(legs()):
            print(i, name, [(fights()[n]["name"], fights()[n]["role"], fights()[n]["single"],
                             level(n, goal.trainers_of(fights()[n]["row"])[0])) for n in ns])
    if args.paper:
        papers(args.runs, args.procs, args.only, args.without_favourites)
    if args.play and args.again:
        back_to(args.play, args.again)
    if args.league:
        league(args.league, args.runs, args.procs, args.full)
    if args.play:
        play(args.play, args.runs, args.player, args.procs, args.only, args.legs, args.as_the_scorer,
             args.without_favourites, args.gyms, args.least)


if __name__ == "__main__":
    sys.exit(main())
