"""Goal 3: every boss, rival, named Galactic fight and Ace Trainer of the
game read once, on the trainer files of the commit that lands alpha
readiness step 12 (step 15; docs/oxide/trainer-scoring-handoff.md, "Goal
3's driver").

Run it from an extracted copy of that commit, so that every file the
scorer reads (trainers, learnsets, encounters, items) is that commit's:

    git archive -o goal3.tar <commit>; mkdir <dir>; tar -x -C <dir> -f goal3.tar
    cd <dir> && PYTHONPATH=. tools/oxide/capped python3 -m tools.oxide.balance.plgoal3 --run <commit>

and afterwards, from the scoring worktree, put the pooled readings in the
difficulty store and write the summary:

    PYTHONPATH=. python3 -m tools.oxide.balance.plgoal3 --run <commit> --store

The fights: goal 3's single battles, as goal3_fights lists them (its kept
rows and those dropped only as doubles, as goal3.csv has them), less the
tag battles, which wait for the doubles planner: 39 bosses and 41 Ace
Trainers. The milestone reading before alpha 1 reads the bosses only (Ian,
2026-10-07, under his rule that each change is judged for its effect on
difficulty), so --kinds defaults to them.

The boxes (Ian's answer 3 of 2026-09-30, a spread of rolled boxes): three
runs through the whole game (Ian, 2026-10-15), so a catch is the same
Pokemon at every fight. plrun rolls them (Ian, 2026-12-25): each place is
caught at once, as soon as anything there can be, by a player who plans for
the bosses ahead at half the places, and 47 of its Pokemon fall by the
League, each in one of the fights it has to win, with three comeback spins on
the way (plrun, "The fallen", Ian, 2026-12-29). Ian cut five boxes to three on
2026-10-07 and kept three on 2026-12-25, now that they are picked to stand for
the average run;
the count is how many runs plrun --pick picks. Until 2026-12-25 the boxes
were seeds 1 to 3 of a simpler roll, every catch alive, so no reading from
before can be set beside a later one, and neither can one from before
2026-12-29, when who falls, and when, changed. OXIDE_NO_DEATHS=1 keeps every
catch alive, with no spins. Box k's starter is the starter list's k-th (Turtwig, Scorbunny,
Piplup), so every rival team is met by one box. A fight that closes its split (and each Elite Four
fight) takes the run's catches by the split's end; any other takes only
the catches made before it in walking order (the encounter sidecar's
order, which the OxiDex's Alpha tab follows) and every catch made from an
earlier split's options. Each member is the stage it reaches by the
fight's level, with its whole move pool from its catch, a Hardy nature,
IVs of 15, its first ability, and a gender rolled once from a fixed seed.

Held-back versions (Ian, 2026-10-15 and 2026-10-21): a boss's box also
offers each pre-evolution held back wherever that reaches, by the fight, a
move sooner than its evolution does or one its evolution never gets, of
any kind, the Pokemon and the move deciding and no power threshold
(plteam.holds_open; only a Starly held back, never a caught Staravia, has
Brave Bird by Maylene's split; a Fletchling held to 25 has Will-O-Wisp at
Gardenia), and the team search weighs both, never taking two versions of
one catch. So that a
hold's cost counts, a held-back version is offered only if no earlier
fight of the seed used the catch in a form the hold rules out (rule A),
and once a reading uses one, the seed's later fights see the line as the
hold left it (rule B). What each reading chose is kept in its box's
result.json ("chosen"), and the next fight's box is built from the chosen
of every earlier fight of the same seed, so each seed's fights read in
play order (play_order, run_all); the seeds still run side by side. A
hold rule A leaves out is listed in the result ("ruled_out") and the
summary, not modelled, since testing it means reading that earlier fight
again. Where the reading's chosen six uses a held-back version, the box
is read a second time with none on offer, and the result keeps both
readings ("without_holds", Ian, 2026-10-15: to measure what holds change;
narrowed on 2026-10-21 from wherever the screen's top sixes held one). An Ace Trainer's blind reading is offered no holds
and chooses no six, so it records nothing for later fights.

Stones, held items, TMs and tutors (Ian, 2026-12-22): a line also evolves
by the items the run can have by the fight's split (items_at), and its
moves include the TMs, HMs and tutors in reach (taught). A six never needs
more copies than the run has (copies, plteam.overspent): where a TM is in
dispute, each member that wants it also comes without it (with_spares).
Each fight is read as though the run had saved its items for it. Readings
from before this were on weaker boxes.

Trades that cost a Pokemon (Ian, 2026-12-25): a run that holds, unevolved
as caught, what a trader asks for by the time it reaches them is also
offered what they give (Meloetta for a Finneon, Suicune for a Snover). The
trade spends that Pokemon and the place's own catch, so a six takes one side
of it; and as with a hold, an earlier fight of the seed that used the
Pokemon evolved, or used the place's own catch, rules the trade out, and a
fight that used the trade takes both away from the later ones. The trade
adds no roll, so every other catch is what it was. OXIDE_NO_TRADES=1 leaves
the trades out, for a reading to set beside one from before.

Abilities (Ian, 2026-12-25): each catch has one of its line's two regular
abilities, rolled once a run by its slot as the game does, so it keeps the
slot as it evolves. Never a hidden one, nor one that sets or cancels weather
(his rule of 2026-09-26). A six may swap the ability of as many Pokemon as
the run has Ability Capsules by the split: one from Wake, two from Galactic
HQ, three from Barry 6 on. A swap in an earlier fight of the seed lasts, and
counts at the later ones as a stone does. Until then every Pokemon had its
first ability. OXIDE_FIRST_ABILITIES=1 reads on those boxes, for a reading to
set beside one from before. The roll changes no other roll.

The planned-box sample (Ian, 2026-10-15): with --planned, Mars 1,
Gardenia, Maylene and Wake are also read on a fourth box, the Box sim's
planning player's (its best catches and its encounter waits, planned to
each fight's own split as pboxes.planned_box plans it), under the same
rules, its fights in play order like a seed's; the summary reports it
beside the random boxes and the store leaves it out.

The levels (Ian, 2026-10-07): a fight that closes its split at the split's
cap, the Elite Four at their aces, every other boss at its own ace's level
(the interim soft caps of 2026-10-02, extended to the later mini-bosses),
and an Ace Trainer at the soft cap in force where it stands: the ace of
the next boss or tag battle of its split not yet beaten, else the split's
cap. Never above the split's cap. A boss fights.json marks no_own_cap is
read at its split's cap, whatever its ace: Mars 3 and Jupiter 2, and the
four officers on Mt. Coronet after them, all met at 65 (Ian, 2026-12-22).

The items: what the run can have by the end of the fight's split
(run_items). A six starts from the type boosters, Leftovers and Sitrus Berries
of fightsim.player_items, and the tuning tries every other held item and Berry
on it (Ian, 2026-12-29: "All held items and Berries"; until then none of
element 7's was given to the player's six, by his word of 2026-10-07).

The readings: a boss's six, its moves, items and lead by the fast search on
each box (plfastpick.search), then 75 fights at real odds and 25 very
unlucky by the player that practised on that six, the boxes pooled. An Ace
Trainer is read blind (plstudy.blind, by the play-out planner), its 75 and
25 fights shared among the boxes. Each box's result goes to
~/oxide-trials/goal3/<run>/ as it finishes, so a run stopped midway
resumes where it stopped. Jobs run fight by fight in play order, so a run
stopped early has read the early game on every box. After a change to the
game, plreread reads a run's sixes again in a fraction of the time.

The old search (--old): until 2026-12-24 a boss was read by the team search
(plteam.search) and the play-out planner at budget 64, one to two hours a
box. Ian saw ten bosses read both ways that day and switched over. It is
kept to compare with: its numbers are on their own scale, so a run holds
one search's readings only and the difficulty store takes none of the old
one's. One pair of networks serves each boss there (Ian's yes, 2026-10-07):
its first box labels and trains them, and its other boxes wait for them. It
also reports how a six uses Sticky Web (web_report; Ian, 2026-10-15), and
reads a box whose six uses a held-back version again without any.
"""
import argparse
import collections
import datetime
import functools
import itertools
import json
import multiprocessing
import os
import random
import subprocess
import sys
import time
import zlib

from . import plthreads  # noqa: F401  (one numpy thread per process, before anything loads numpy)
from ..encounters import alpha, calc_trainers as encounter_items, model as encounter_model, pokedex
from . import calc, data, fightsim as fs, pboxes, pldifficulty, plniche, plrun, plscore, plstudy, plteam, pool, splits

# The reading runs from an extracted copy of a commit, which is not a git
# checkout. The encounter tool finds its tree by asking git, which fails
# there, and run from inside another checkout quietly reads that one
# instead. Point it at the tree this module was loaded from.
encounter_model.repo_root = lambda: data.ROOT

OUT = os.path.expanduser("~/oxide-trials/goal3")
SEEDS = tuple(range(1, len(plrun.saved()["picked"]) + 1))
# Whether the boxes lose Pokemon as the run goes on (Ian, 2026-12-25).
# OXIDE_NO_DEATHS=1 reads on boxes where every catch lives, with no spins.
DEATHS = not os.environ.get("OXIDE_NO_DEATHS")
# The planned-box sample (Ian, 2026-10-15): a fourth box, the Box sim's
# planning player's, read once on these fights beside the random boxes.
PLANNED = "planned"
PLANNED_FIGHTS = ("mars_1", "gardenia", "maylene", "wake")
# An Ace Trainer's fights on each box, real and very unlucky: about 75 and
# 25 over the boxes.
BLIND = (75 // len(SEEDS), 25 // len(SEEDS))
ACE = "Ace Trainers"
# The fights that close a split, and the Elite Four, each at its split's
# cap or its own ace (fightsim.fight_cap).
CLOSES = set(pool.CLOSING.values()) | set(fs.ELITE_FOUR_CAPS)

# gives: for a trade, the Catch it costs; its place's own catch goes too.
# falls: the fight it falls in, as its number in must_fight, None for one that
# lives to the end.
# came: for a Pokemon from a comeback spin, the fight after which it came.
Catch = collections.namedtuple("Catch", "species split place area gives falls came", defaults=(None, None, None))


# ---- the fights -------------------------------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def all_rows():
    """[{name, kind, split, ids, story, slug, single}] for every row goal3.csv
    lists, in goal3_fights' order: its kept rows and those dropped only as
    doubles. A row is single unless it is a tag battle or a double.
    goal3_fights is in this folder since 2026-11-02; it lived in
    ~/oxide-trials/scorer-stage2 before."""
    from . import goal3_fights as g3
    rows = []
    g3.write = lambda rs, left: rows.extend(rs)
    g3.main()
    story = {tuple(sorted(f["tr_ids"])): f for f in data.fights()["fights"]}
    ox = data.oxide_trainers()
    out = []
    for r in rows:
        if r.drop and set(r.drop) - {"double"}:
            continue
        flags = " ".join(r.flags)
        multi = ("tag battle", "double against two trainers", "sight lines cross", "double battle")
        f = story.get(tuple(sorted(r.ids)))
        out.append({"name": r.name, "kind": r.kind, "split": f["split"] if f else r.split, "ids": list(r.ids),
                    "story": f["key"] if f else None, "slug": f["key"] if f else ox[r.ids[0]]["stem"],
                    "single": not any(m in flags for m in multi)})
    return out


def fights():
    """Goal 3's single battles: what this driver reads."""
    return [f for f in all_rows() if f["single"]]


def trainers_of(f):
    """The trainer records of a row, in the order its variants come."""
    if f["story"]:
        fight = next(x for x in data.fights()["fights"] if x["key"] == f["story"])
        return data.fight_trainers("oxide", fight)
    ox = data.oxide_trainers()
    return [dict(ox[i], tr_id=i) for i in f["ids"]]


def met(f, starter):
    """(fight key, variant index, trainer record): the team a run with this
    starter meets (plscore.variant_for's rule, read from the files)."""
    ts = trainers_of(f)
    want = plscore.SLOT_STARTER.get(plscore.STARTER_VARIANT.get(starter), starter)
    v = next((i for i, t in enumerate(ts) if len(ts) > 1 and plscore.slot_starter(t) == want), 0)
    if f["story"]:
        return f["story"], v, ts[v]
    return f"tr:{ts[v]['tr_id']}", 0, ts[v]


def ace(trainers):
    return max(m["level"] for t in trainers for m in t["party"])


def closes(f):
    return f["story"] in CLOSES


def no_own_cap(f):
    """Whether fights.json says this boss or officer is met at its split's
    cap though its ace stands under it."""
    if f["story"]:
        return any(x["key"] == f["story"] and x.get("no_own_cap") for x in data.fights()["fights"])
    officers, ox = data.fights()["no_own_cap"]["trainers"], data.oxide_trainers()
    return any(ox[i]["constant"] in officers for i in f["ids"])


# ---- where a fight stands, and its level --------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def zone_order():
    return alpha.zone_order(data.ROOT)


START = float("-inf")       # a fight met as its split opens: only earlier splits' catches come before it


@functools.lru_cache(maxsize=None)
def own_areas(split):
    """[(order, name)] of the areas first reached in this split."""
    return [(area_place(a), a["name"]) for a in pboxes.context(split)["areas"]
            if a["split"] == split and area_place(a) is not None]


@functools.lru_cache(maxsize=None)
def place(slug):
    """A row's place in walking order, the earliest of its trainers': the
    order of the zone its trainer's map lies in, when that falls among its
    split's own areas. A zone first reached in an earlier split (Mars 2 at
    Lake Verity, the officers on Mt. Coronet) is being revisited: the fight
    takes its split's own area of that zone's name where there is one (Mt.
    Coronet Peak), else the split's start (START). None where no map is
    known."""
    f = next(x for x in all_rows() if x["slug"] == slug)
    return stands(f["split"], [t["constant"] for t in trainers_of(f)])


def stands(split, constants):
    """The same, for any trainers of this split."""
    own = own_areas(split)
    lo, hi = (min(o for o, _n in own), max(o for o, _n in own)) if own else (None, None)
    zo, at, known = zone_order(), [], False
    for c in constants:
        h = alpha.trainer_map(data.ROOT, c)
        z = alpha.zone_of(h) if h else None
        if z not in zo:
            continue
        known = True
        if own and lo <= int(zo[z]) <= hi:    # a zone with no catch of its own sits just after the one before
            at.append(zo[z])
            continue
        same = [o for o, n in own if n.startswith(z)]
        at.append(min(same) if same else START)
    return min(at) if at else (START if known else None)


def area_place(area):
    if area.get("order") is not None:
        return area["order"]
    return zone_order().get(area["name"].split(" (")[0])


def level(f, trainer):
    """The level the player's box stands at for this fight (the module's
    rule)."""
    split = f["split"]
    cap = pool.caps()[split]
    if closes(f):
        return fs.fight_cap(split, f["story"])
    if no_own_cap(f):
        return cap
    if f["kind"] != ACE:
        return min(ace([trainer]), cap)
    # An Ace Trainer: the soft cap in force where it stands. A player's
    # level never falls along the walk, so the cap is never below a boss of
    # the split already beaten, nor below the split before's cap.
    at = place(f["slug"])
    bosses = [(place(r["slug"]), r) for r in all_rows()
              if r["kind"] != ACE and r["split"] == split and not closes(r)]
    bosses = [(p, r) for p, r in bosses if p is not None and at is not None]
    i = pool.SPLITS.index(split)
    floor = max([pool.caps()[pool.SPLITS[i - 1]]] if i else [0])
    floor = max([floor] + [ace(trainers_of(r)) for p, r in bosses if p < at])
    ahead = [(p, r) for p, r in bosses if p >= at]
    if not ahead:
        return cap
    _p, nxt = min(ahead, key=lambda pr: pr[0])
    return min(max(ace(trainers_of(nxt)), floor), cap)


@functools.lru_cache(maxsize=None)
def play_order():
    """[slug] of goal 3's fights in the order a run meets them, the order
    each seed's fights are read in (box's rules A and B). The story fights
    come in fights.json's order, the story path; every other fight (the
    officers, the Stark Mountain commanders, the Ace Trainers) comes before
    the first story fight of its split at or past its place, a closing fight
    counting as its split's end, so an officer met where a commander is
    (Somnu at Valley Windworks, Moira in the Eterna building) comes first,
    as the officers guard the way. A place cannot order a story fight met in
    a revisited zone, which takes its split's start (Lucas and Dawn 2's box
    lacks the catches Jupiter 1's has from their split, yet it comes after
    Jupiter 1), so the story path orders those."""
    rows = fights()
    story = {x["key"]: i for i, x in enumerate(data.fights()["fights"])}
    seq = sorted((f for f in rows if f["story"]), key=lambda f: story[f["story"]])

    def at(f):
        p = place(f["slug"])
        return float("inf") if p is None else p

    def mark(f):
        return float("inf") if closes(f) else at(f)

    for f in sorted((f for f in rows if not f["story"]), key=lambda f: (pool.split_index(f["split"]), at(f))):
        i = pool.split_index(f["split"])
        j = next((n for n, s in enumerate(seq) if s["story"] and pool.split_index(s["split"]) == i
                  and mark(s) >= at(f)), None)
        if j is None:
            j = max([n + 1 for n, s in enumerate(seq) if pool.split_index(s["split"]) <= i] or [0])
        seq.insert(j, f)
    return tuple(f["slug"] for f in seq)


# ---- the fights nobody walks past ---------------------------------------------------------------------------

# The fights a run has to win, in the order it meets them, so that the box a
# fight is read on has lost those who fell in the fights before it.
ORDER = os.path.join(data.ROOT, "docs", "oxide", "encounters", "run-order.json")
FREE = "barry_1"            # the one battle a run can lose, with nothing at stake
# split: its number. boss: its slug, None for an ordinary trainer. ids: its
# trainers. place and closes: what cut goes by.
Fight = collections.namedtuple("Fight", "split boss ids place closes")


@functools.lru_cache(maxsize=None)
def must_fight():
    """[Fight]: the required fights of docs/oxide/encounters/run-order.json.
    Both ways up Mt. Coronet are listed, though a run climbs only one."""
    ids = {t["constant"]: i for i, t in data.oxide_trainers().items()}
    rows, out = {r["slug"]: r for r in all_rows()}, []
    with open(ORDER) as fh:
        order = json.load(fh)["splits"]
    for s in order:
        for f in s["fights"]:
            if f.get("optional") or f.get("boss") == FREE:
                continue
            if "boss" in f:
                r = rows[f["boss"]]
                out.append(Fight(pool.split_index(s["split"]), r["slug"], tuple(r["ids"]), place(r["slug"]), closes(r)))
            else:
                out.append(Fight(pool.split_index(s["split"]), None, tuple(ids[c] for c in f["trainers"]),
                                 stands(s["split"], f["trainers"]), False))
    return tuple(out)


@functools.lru_cache(maxsize=None)
def by_then(split, at):
    """The number of the first required fight of this split that stands at
    this place or past it, or of the next split's first where none does or
    the place is not known."""
    at = float("inf") if at is None else at
    mine = [(n, x) for n, x in enumerate(must_fight()) if x.split == split]
    return next((n for n, x in mine if x.place is None or x.place >= at), mine[-1][0] + 1)


@functools.lru_cache(maxsize=None)
def _moment(split, ids, at):
    n = next((n for n, x in enumerate(must_fight()) if set(x.ids) & set(ids)), None)
    return n if n is not None else by_then(split, at)


def moment(f):
    """How many required fights a run has behind it as it meets this one."""
    return _moment(pool.split_index(f["split"]), tuple(f["ids"]), place(f["slug"]))


# ---- the boxes ----------------------------------------------------------------------------------------------

# A run is rolled over every capture area of the game, the last split's.
LAST = "League"


@functools.lru_cache(maxsize=None)
def run_of(seed):
    """[Catch] of box seed's one run through the whole game, the starter
    first (Ian, 2026-10-15: each box is one run, so a catch is the same
    Pokemon at every fight). The boxes read are the runs picked to stand for
    the average one (plrun, Ian, 2026-12-25), box k's starter the starter
    list's k-th; any higher number is the run of that number."""
    return run_from(plrun.saved()["picked"][seed - 1] if seed in SEEDS else seed)


def run_from(run):
    """[Catch] of one of plrun's runs, with what the traders offer beside
    each place's own catch, the fight each Pokemon falls in, and last the
    Pokemon the comeback spins brought. A spun one is kept apart from the one
    that fell, whose place it came from: a Capsule spent on the dead one is
    not spent on it."""
    ctx, fate = pboxes.context(LAST), plrun.fallen(run)
    rank, areas = ctx["rank"], {a["name"]: a for a in ctx["areas"]}
    caught = []
    for sp, now, name in plrun.visits(run):
        falls = fate.falls.get(sp)
        if now is None:
            caught.append(Catch(sp, None, None, name, falls=falls))
            continue
        offers = trade_offers(areas[name], now, rank, caught, falls)
        caught.append(Catch(sp, pool.SPLITS[now], area_place(areas[name]), name, falls=falls))
        caught += offers
    split, first = {name: now or 0 for _sp, now, name in plrun.visits(run)}, caught[0].area
    for k, s in enumerate(fate.spins, 1):
        caught.append(Catch(s.species, pool.SPLITS[split[s.place]], None,
                            f"{plrun.HOME if s.place == first else s.place}, comeback spin {k}",
                            falls=fate.falls.get(s.species), came=s.came))
    return tuple(caught)


def trade_offers(area, now, rank, caught, falls):
    """[Catch] of what this area's traders give a run that holds what they
    ask for as it gets here: the very species, as it was caught and still
    alive, since a trader turns away its evolution and the player can hold it
    back. Nothing is added to the box the later areas are rolled against, so
    an offer changes no roll. The place gives the run one Pokemon either way,
    so what the trader gives falls when the place's own catch does."""
    out, here = [], by_then(now, area_place(area))
    for o in area["options"]:
        if not o.requires or o.repel is not None or rank.get(o.split, 99) > now:
            continue
        cost = next((c for c in caught if c.species == o.requires and not c.gives
                     and (c.falls is None or c.falls >= here)), None)
        if cost:
            have = {plrun.line(c.species) for c in caught if not c.gives}
            out += [Catch(sp, pool.SPLITS[now], area_place(area), area["name"], cost, falls)
                    for sp in sorted(o.shares) if plrun.line(sp) not in have]
    return out


def roll(split, seed):
    """[Catch] of box seed's run by the split's end: its catches from options
    open by then, the starter first. Every fight of the seed draws on the
    one run (run_of); the planned box (PLANNED) on the planning player's
    run to the split's end (planned)."""
    if seed == PLANNED:
        return planned(split)
    rank = pboxes.context(LAST)["rank"]
    return tuple(c for c in run_of(seed) if (c.split is None or rank.get(c.split, 99) <= rank[split])
                 and (pboxes.TRADES or not c.gives))


@functools.lru_cache(maxsize=None)
def planned(split):
    """[Catch] of the Box sim's planning player's run to the split's end
    (pboxes.planned_run: each area's best option and its waits for a later
    table, the dupes clause, no deaths), the planned-box sample's box. It is
    planned to the fight's own split, as pboxes.planned_box plans it: one
    plan to the League waits for Super Rods until Candice's split at three
    of Roark's areas, which would leave them out of every box before then.
    So two splits' plans can catch differently, and rule B carries a hold
    only where the same area gave the same Pokemon. A catch the planner waited for is made
    at the end of the later table's split in the simulator's walk, so it has
    no place there: cut takes it only from that split's closing fight on."""
    by_name = {a["name"]: a for a in pboxes.context(split)["areas"]}
    return tuple(Catch(sp, s, None if s is None or waited else area_place(by_name[name]), name)
                 for sp, s, name, waited in pboxes.planned_run(split))


def cut(caught, f):
    """The catches a run has made by this fight, less those that fell in the
    fights before it, with those its comeback spins had brought (the module's
    rules)."""
    at, split, n = place(f["slug"]), pool.split_index(f["split"]), moment(f)
    if not DEATHS:
        return [c for c in caught if c.came is None and made(c.split, c.place, split, at, closes(f))]
    return [c for c in caught if (c.falls is None or c.falls >= n)
            and (made(c.split, c.place, split, at, closes(f)) if c.came is None else c.came < n)]


def made(split, place_, now, at, closing):
    """Whether a catch of this split and place is made by a fight of split
    number `now` that stands at `at`, or closes its split."""
    n = -1 if split is None else pool.split_index(split)
    return n < now or (n == now and (closing or at is None or (place_ is not None and place_ <= at)))


@functools.lru_cache(maxsize=None)
def place_starts():
    """{place evolution method: (split, order)}: where the walk first
    reaches one of the engine's maps for it (pool.place_maps: the magnetic
    field from Mt. Coronet 1F South, the Moss Rock in Eterna Forest, the Ice
    Rock on Route 217)."""
    from . import splits
    zo, out = zone_order(), {}
    for method, headers in pool.place_maps().items():
        at = []
        for h in headers:
            s, z = splits.map_split(h)[0], alpha.zone_of(h)
            if s in pool.SPLITS and z in zo:
                at.append((pool.split_index(s), zo[z], s))
        if at:
            _i, order, s = min(at)
            out[method] = (s, order)
    return out


def places(f):
    """The place evolutions the run has reached by this fight."""
    at, here = place(f["slug"]), pool.split_index(f["split"])
    return {m for m, (s, order) in place_starts().items()
            if here > pool.split_index(s)
            or (here == pool.split_index(s) and (closes(f) or (at is not None and at >= order)))}


# ---- what the run has by a fight: stones, TMs, tutors (Ian, 2026-12-22) ----------------------------

@functools.lru_cache(maxsize=None)
def copies(split):
    """{item constant: copies the player can have by the split's end}: balls,
    hidden items, gifts, trainers' rewards with their "x2", and a TM a
    counter sells once; anything else a mart sells counts 99."""
    out = collections.Counter()

    def upto(s):
        return s in pool.SPLITS and pool.split_index(s) <= pool.split_index(split)
    for s, _m, it, _how in splits.items():
        out[it] += upto(s)
    for s, _m, it in splits.gifts():
        out[it] += upto(s)
    # trainer_rewards drops the count, so it is read again from the same
    # comment lines, which it lists in the same order.
    block = splits._between(splits._read("res", "field", "scripts", "scripts_battles.s"),
                             "@ place_rewards.py: trainer rewards (begin)", "@ place_rewards.py: trainer rewards (end)")
    counts = [int((part.strip().split(" x") + ["1"])[1]) for _t, items, _f in splits._REWARD.findall(block)
              for part in items.split(",")]
    for (s, _t, it), n in zip(splits.trainer_rewards(), counts):
        out[it] += n * upto(s)
    once = splits.sold_once()
    for s, _t, it in splits.marts():
        if upto(s):
            out[it] += 1 if it in once else 99
    return out


@functools.lru_cache(maxsize=None)
def items_at(split):
    """{evolution item: the level the run has it from}: those in reach by
    this split, each from the cap of the split before the one it is first in
    reach in, since it is found on the way to that split's end."""
    out = {}
    for it, first in pool.evolution_items_first().items():
        if pool.reachable(0, it, split):
            i = pool.split_index(first)
            out[it] = pool.caps()[pool.SPLITS[i - 1]] if i else 5
    return out


def taught(path, split):
    """{move name: the TM or HM item it takes, None for a tutor's}: what the
    stages of this path can be taught by the split's end. Like the stones,
    each fight is read as though the run had kept its TMs for it."""
    names, have = plteam.move_names(), copies(split)
    machines, tutors = pokedex.machines(data.ROOT), pool._tutor_splits()
    out = {}
    for sp, _l in path:
        rec = pokedex.load(data.ROOT, sp) or {}
        for mv in rec.get("by_tutor") or []:
            if mv in names and mv in tutors and pool.split_index(tutors[mv]) <= pool.split_index(split):
                out[names[mv]] = None
        for m in rec.get("by_tm") or []:
            if have.get("ITEM_" + m) and machines.get(m) in names:
                out.setdefault(names[machines[m]], "ITEM_" + m)
    return out


@functools.lru_cache(maxsize=None)
def _tutored_moves():
    """The tutors' moves by name."""
    names = plteam.move_names()
    return tuple(names[m] for m in pool._tutor_splits() if m in names)


def takes(path_of, items, gender, fixed):
    """[(take, path)]: every way the player can use the stones and held items
    on this line, the way it goes by itself first, then each other choice
    (chain's `take`). `fixed` is the choice an earlier fight already made."""
    out, todo, seen = [], [dict(fixed)], set()
    while todo:
        take = todo.pop(0)
        path = path_of(take)
        if str(path) not in seen:
            seen.add(str(path))
            out.append((take, path))
        for stage, _l in path:
            if stage not in take:
                for target in [t for t, _it in plteam.item_steps(stage, items, gender)] + [None]:
                    todo.append(dict(take, **{stage: target}))
    return out


def with_spares(st, keys, boss_keys, recs, mine=None):
    """The box with a second version of each member whose picks need a TM too
    few to go round: the same Pokemon without the TMs in dispute. So the
    team search can give a single TM to one member and still field the
    others. `mine` is what each move does to each enemy, worked out here
    unless handed in (plleague's covers five fights). The picks are the screen's own (plteam.pick_moves), worked out
    again without each TM found in dispute until none is."""
    have = st["copies"]
    mine = mine or plteam.matchups(st, keys, boss_keys)[0]
    tm = {k: r["by_machine"] for k, r in zip(keys, recs)}
    out = set()             # the TMs in dispute

    def picks(k, bar=()):
        left = [m for m in st["moves"][k] if tm[k].get(m) not in bar]
        sub = dict(st, moves=dict(st["moves"], **{k: left}))
        return plteam.pick_moves(sub, k, boss_keys, {kk: s for kk, s in mine.items() if kk[0] == k and kk[1] in left})
    first = {k: picks(k) for k in keys}
    while True:
        wants = collections.defaultdict(set)
        for k, r in zip(keys, recs):
            for m in first[k] + (picks(k, out) if out else []):
                if m in tm[k]:
                    wants[tm[k][m]].add(r["catch"])
        more = {it for it, who in wants.items() if len(who) > have.get(it, 0)} - out
        if not more:
            break
        out |= more
    spare = []
    for k, r in zip(keys, recs):
        if r["held"] or not any(tm[k].get(m) in out for m in first[k]):
            continue
        spare.append(dict(r, moves=[m for m in r["moves"] if tm[k].get(m) not in out], spare=True,
                          label=f"{r['label']} (spare TMs)"))
    return list(recs) + spare


CAPSULE = "ITEM_ABILITY_CAPSULE"
TUTOR = "the tutor's "                                  # with a move's name: what that move costs, once a run
ROLLED = not os.environ.get("OXIDE_FIRST_ABILITIES")    # off, every Pokemon has its first ability, as before 2026-12-25


def ability_slot(tag):
    """Which of its two regular abilities a catch has, 0 or 1, for the whole
    run (`tag` is the catch's, as its gender's and its evolution's are)."""
    return random.Random(f"ability / {tag}").randrange(2) if ROLLED else 0


# A trial (Ian, 2026-12-30: "Yes, test it now"). OXIDE_ROLLS=n gives every
# catch a nature and IVs rolled as the game rolls them, the n-th set of rolls.
# Unset or 0, the scorer's own setting, is a neutral nature and IVs of 15.
ROLLS = int(os.environ.get("OXIDE_ROLLS") or 0)
# OXIDE_DICE=n moves the dice of the search and the practice, not the box or
# the dice the final 100 fights are read on: to measure the search's own luck.
DICE = int(os.environ.get("OXIDE_DICE") or 0)
NEUTRAL = ("Hardy", 15)
STATS = ("hp", "at", "df", "sp", "sa", "sd")
# The Pokemon the game hands over with a nature and IVs of its own, whoever
# plays: {(place, species): (nature, IVs)}. Every other gift, the starter, the
# eggs and the fossils among them, rolls as a wild catch does.
DAY_CARE = {("Pok\u00e9mon Day Care", "SPECIES_FLOETTE"): ("Hardy", dict.fromkeys(STATS, 31))}
TRADERS = {"SPECIES_POPPLIO": "Eterna City", "SPECIES_VULLABY": "Oreburgh City", "SPECIES_CHATOT": "Canalave City",
           "SPECIES_SUICUNE": "Snowpoint City", "SPECIES_MELOETTA": "Route 226"}


@functools.lru_cache(maxsize=None)
def set_ones():
    """DAY_CARE and the five trades: a trade's IVs are its file's
    (res/npc_trades), and its nature its personality's (npc_trade.c)."""
    out, folder = dict(DAY_CARE), os.path.join(data.ROOT, "res", "npc_trades")
    natures = list(fs.NATURES)
    for name in sorted(os.listdir(folder)):
        with open(os.path.join(folder, name)) as fh:
            t = json.load(fh)
        ivs = dict(zip(STATS, (t[k] for k in ("hpIV", "atkIV", "defIV", "speedIV", "spAtkIV", "spDefIV"))))
        out[TRADERS[t["species"]], t["species"]] = natures[t["personality"] % 25], ivs
    return out


def born(area, species, tag):
    """(nature, IVs) of a catch, for the whole run: `tag` is the catch's, as
    its gender's and its ability's are, so they stay as it evolves and move
    no other roll."""
    if not ROLLS:
        return NEUTRAL
    if (area, species) in set_ones():
        return set_ones()[area, species]
    rng = random.Random(f"nature and IVs / {ROLLS} / {tag}")
    return rng.choice(list(fs.NATURES)), {k: rng.randrange(32) for k in STATS}


def regular(name, slot):
    """(the ability a Pokemon of this species has by its slot, the other one
    an Ability Capsule would give it, or None). A species with one regular
    ability has it from either slot, and one that sets or cancels weather is
    never the player's."""
    has = (fs.calc.blob()["poks"].get(name) or {}).get("abilities", {})
    two = [has.get("0"), has.get("1") or has.get("0")]
    if not ROLLED:
        return two[0], None
    mine, other = two[slot], two[1 - slot]
    if mine in fs.NO_WEATHER_ABILITY and other not in fs.NO_WEATHER_ABILITY:
        mine = other
    return mine, None if other == mine or other in fs.NO_WEATHER_ABILITY else other


def purse(f, hist, also=(), later=None):
    """What is left at this fight of the things a run gets once, by the uses
    its earlier fights made (`hist`): {"left": {what a six can spend: how much
    of it}, "swap": {a cost: the catches it costs nothing}, "tutor": {tutor
    move: the catch it went to or is kept for}}. A Capsule is spent on a catch
    for good, so each counts once however often the catch fights (Ian,
    2026-12-25: a run swaps "as many Pokemon as it has Capsules by then";
    until 2026-12-28 every fight had them all again).

    `also` and `later` are an earlier run's sixes for this fight and for those
    after it. What they need is set aside for them in play order, as far as
    it goes, so that a new six here does not cost a later fight its own: at
    each fight to come, the catches it needs swapped by then and those swapped
    here can be no more than the run's Capsules by then."""
    have = lambda split: copies(split).get(CAPSULE, 0) if ROLLED else 0
    order = play_order()
    done = {a for a, us in hist.items() if any(u.get("swapped") for u in us)}
    tutor = {m: a for a, us in hist.items() for u in us for m in u.get("tutored") or ()}
    left, swap, mine = {CAPSULE: max(0, have(f["split"]) - len(done))}, {CAPSULE: set()}, set()
    for u in also:
        if u.get("swapped") and u["area"] not in done | mine and len(mine) < left[CAPSULE]:
            mine.add(u["area"])
        for m in u.get("tutored") or ():
            tutor.setdefault(m, u["area"])
    need, kept = set(), {}
    for u in sorted((u for us in (later or {}).values() for u in us), key=lambda u: order.index(u["fight"])):
        a, own = u["area"], have(u["split"]) - len(done)
        if u.get("swapped") and a not in done | need and len(need | mine | {a}) <= own:
            need.add(a)
        now = frozenset(need)
        kept[now] = min(kept.get(now, own), own - len(now))
        for m in u.get("tutored") or ():
            tutor.setdefault(m, a)
    for now, room in kept.items():
        cost = f"an Ability Capsule beside those kept for {', '.join(sorted(now)) or 'no one'}"
        left[cost], swap[cost] = max(0, room), now
    left.update({TUTOR + m: 1 for m in _tutored_moves()})
    return {"left": left, "swap": swap, "tutor": tutor}


def once(r, four):
    """What this member with these moves takes of the things counted once a
    run: Capsules, and the tutors' moves it has not been taught yet."""
    left, cost = r.get("left") or {}, r.get("by_machine") or {}
    return collections.Counter([it for it in r.get("spends") or () if it in left]
                               + [cost[m] for m in four if cost.get(m) == TUTOR + m])


def gone(r, four, spent):
    """Which of those the run no longer has, once the rest of a six has taken
    `spent`."""
    left = r.get("left") or {}
    return [it for it, n in once(r, four).items() if n + spent[it] > left.get(it, 1)]


def with_capsules(recs, has):
    """The box with a second version of each member that has another regular
    ability, where the run has an Ability Capsule left for it (purse): the
    same Pokemon with that one. It "spends" a Capsule, so a six swaps no more
    than the run has left, and shares its catch, so no six has both."""
    out = []
    for r in recs:
        cost = [it for it, free in has["swap"].items() if r["area"] not in free]
        if r["other"] and not r["swapped"] and all(has["left"][it] for it in cost):
            out.append(dict(r, ability=r["other"], other=r["ability"], swapped=True, spends=[*r["spends"], *cost],
                            label=f"{r['label']} ({r['other']} by Capsule)"))
    return recs + out


def box(caught, f, lvl, seed, hist=None, holds=True, also=(), later=None):
    """The box's members as the fight reads them, at this level, and the
    holds rule A leaves out: {"records": [record], "ruled_out": [hold]}.
    Each member has a gender rolled once at its catch, which a gendered
    evolution follows, and a coin that settles any choice among evolutions
    (Wurmple's, Eevee's).

    Each catch comes once as its line stands: evolved on time, or as the
    hold its last use in this seed left it (rule B, Ian, 2026-10-15: once a
    reading uses a held-back version, the seed's later fights see the line
    as the hold left it). `hist` is history's {area: [use]}. With `holds`,
    a catch also comes held back wherever that reaches a move sooner than
    its evolution does, or one its evolution never gets (plteam.holds_open,
    any kind of move, Ian, 2026-10-21), unless an earlier
    fight of the seed used the catch in a form the hold rules out (rule A,
    the same day): at that fight's level the hold would have made it a
    different stage, or one that evolved at another level. A hold rule A
    leaves out is listed in "ruled_out", not modelled, since testing it
    means reading that earlier fight again; it is left off the list where
    an offered hold brings the same moves. Of the held versions that bring
    the same moves (Starly held to 37 and Staravia to 43 both bring Brave
    Bird by Wake), the one held the fewest levels is kept.

    Every record carries its catch (its area; versions of one catch share
    it, and plteam's search never takes two in one six), its holds, whether
    it is a held-back version offered beside the line as it stands ("held"),
    the moves its hold brings ("gained") and of those the moves the hold is
    for, learned at the hold's level ("hold_for", which the play-off puts
    in first), and its path of evolutions at this level ("path", what rule
    A compares).

    Since 2026-12-22 (Ian's yes) a line also evolves by the stones and held
    items the run has by the fight, and its moves include the TMs, HMs and
    tutors in reach. With `holds`, a catch that can use an item two ways
    (Gardevoir or Gallade) comes as each, and as itself with no item used
    where too few copies go round. A use of the catch at an earlier fight
    binds its later ones as a hold does, except that a member that had not
    used its item yet still can.

    A trade that costs a Pokemon (Ian, 2026-12-25) comes beside the catch it
    costs and its place's own, sharing the place as its catch and "spends"
    with the Pokemon handed over, so that no six holds both sides. The
    earlier fights bind it as they do a hold (traded): once a six used one
    side, the seed's later fights have only that side. It comes at the level
    its cost was caught at, the lowest the player can trade it at, and so
    with every move it learns from there.

    Each member has the regular ability its catch rolled (ability_slot),
    which is in "ability", the other one in "other", and with `holds` comes
    beside itself with the other where the run has a Capsule left
    (with_capsules). A catch an earlier fight used so has it from then on, and
    has paid for it. A tutor's move is counted the same way: each is taught
    once a run, so once a catch has it no other can learn it ("tutored").

    `also` is an earlier run's six for this fight, its uses. Each member the
    earlier fights leave possible is offered, though no rule above brings it:
    a line held for a move that an earlier six used and this run's did not
    is still a line the player can have held. `later` is that run's uses for
    the fights to come (purse)."""
    hist = hist or {}
    has = purse(f, hist, also, later)
    caught = traded(caught, hist)
    swapped = {c.gives.area for c in caught if c.gives}
    items = items_at(f["split"])
    have = copies(f["split"])
    reached = sorted(places(f))
    recs, ruled, others = [], [], []
    for c in caught:
        came = c.gives or c
        caught_level = 5 if came.split is None else plniche.catch_level(came.species, came.split)
        arrives = arrival(c, min(caught_level, lvl)) if c.gives else None
        spends = [f"the catch from {a}" for a in [came.area] if a in swapped]
        tag = f"goal 3 / box {seed} / {c.area}"
        gender = fs.rolled_gender(c.species, tag)
        coin = random.Random(f"evolution / {tag}").randrange(1 << 16)
        slot = ability_slot(tag)
        nature, ivs = born(c.area, c.species, tag)

        def path(hold, at=lvl, where=reached, take=None, its=items):
            return [list(p) for p in plteam.chain(c.species, min(caught_level, at), at, hold, places=where,
                                                  gender=gender, coin=coin, items=its, take=take)]

        def member(hold, held, gained=(), take=None):
            final, pool_ = plteam.move_pool(c.species, min(caught_level, lvl), lvl, hold, places=reached,
                                            gender=gender, coin=coin, items=items, take=take, known=arrives)
            name, way = plteam.species_name(final), path(hold, take=take)
            learned = {m: it for m, it in taught(way, f["split"]).items()
                       if it or m in pool_ or has["tutor"].get(m, c.area) == c.area}
            tm = {m: it or TUTOR + m for m, it in learned.items() if m not in pool_ and (it or m not in tutored)}
            pool_ = pool_ + [m for m in learned if m not in pool_]
            ability, other = regular(name, slot)
            if swapped_now and other:
                ability, other = other, ability
            return plteam.record(final, lvl, nature, ability, ivs, pool_, label=plteam.hold_label(name, hold),
                                 gender=gender, line=plniche.line_of(c.species), caught=c.species,
                                 caught_level=caught_level, area=c.area, catch=c.area, hold=dict(hold),
                                 held=held, gained=list(gained), hold_for=plteam.hold_moves(base, hold, gained),
                                 path=way, take=dict(take or {}), by_machine=tm, arrives=arrives, other=other,
                                 slot=slot, swapped=swapped_now, spends=list(spends), tutored=sorted(tutored), left=has["left"],
                                 gives=c.gives and {"species": plteam.species_name(came.species), "area": came.area},
                                 evolved_with=plteam.path_items(way, items, gender))

        def fits(u, hold, take):
            """Whether the catch as `u` used it can still become this."""
            then = path(hold, u["level"], u["places"], take, items_at(u["split"]) if u.get("split") else {})
            n = len(u["path"])
            return then == u["path"] or (then[:n] == u["path"] and bool(plteam.path_items(then[n - 1:n + 1], items, gender)))

        uses = [u for u in hist.get(c.area, []) if u["caught"] == c.species]
        base = dict(uses[-1]["hold"]) if uses else {}
        swapped_now = bool(ROLLED and uses and uses[-1].get("swapped"))
        tutored = {m for u in uses for m in u.get("tutored") or ()}
        fixed = {s: t for s, t in (uses[-1].get("take") or {}).items() if t} if uses else {}
        recs.append(member(base, False, take=fixed))
        if not holds:
            continue
        ways = takes(lambda t: path(base, take=t), items, gender, fixed)
        for take, way in ways[1:]:
            if all(fits(u, base, take) for u in uses):
                others.append(member(base, False, take=take))
        offered, out = [], []
        for hold, gained, wait in plteam.holds_open(c.species, min(caught_level, lvl), lvl, base, places=reached,
                                                    gender=gender, coin=coin, items=items, take=fixed):
            if any(set(g) >= set(gained) for g in offered):
                continue            # an offered hold held no longer brings these moves already
            against = next((u for u in uses if not fits(u, hold, fixed)), None)
            if against is None:
                offered.append(gained)
                recs.append(member(hold, True, gained, fixed))
            elif not any(set(o["gained"]) >= set(gained) for o in out):
                stage = plteam.species_name(path(hold, take=fixed)[-1][0])
                out.append({"area": c.area, "label": plteam.hold_label(stage, hold), "hold": hold,
                            "gained": gained, "used_at": against["fight"], "used_as": against["label"]})
        ruled += [o for o in out if not any(set(g) >= set(o["gained"]) for g in offered)]
        for u in also:
            if ((u["area"], u["caught"]) == (c.area, c.species) and not any(same_line(r, u) for r in recs + others)
                    and all(fits(x, u["hold"], u["take"]) for x in uses)):
                recs.append(member(u["hold"], bool(u.get("held")), take=u["take"]))
    # A line left as it was, an item in reach unused, is offered only where
    # more catches want the item than the run has copies of.
    wants = collections.defaultdict(set)
    for r in recs + others:
        for it in r["evolved_with"]:
            wants[it].add(r["catch"])
    few = {it for it, who in wants.items() if 0 < have.get(it, 0) < len(who)}
    ends = {}
    for r in recs + others:
        ends.setdefault(r["catch"], []).append(r)
    for r in others:
        rest = [x for x in ends[r["catch"]] if x is not r and len(x["path"]) > len(r["path"])
                and x["path"][:len(r["path"])] == r["path"]]
        if not rest or any(set(x["evolved_with"]) & few for x in rest) or any(same_line(r, u) for u in also):
            recs.append(r)
    if holds:
        recs = with_capsules(recs, has)
    return {"records": recs, "ruled_out": ruled}


def traded(caught, hist):
    """The catches with each trade settled as the seed's earlier fights left
    it: gone where a six used the Pokemon it costs evolved, or the place's
    own catch, and once a six used what it gives, the Pokemon it cost and
    the place's own catch are gone instead."""
    used = lambda c: [u for u in hist.get(c.area, []) if u["caught"] == c.species]
    out = list(caught)
    for t in [c for c in caught if c.gives]:
        own = [c for c in caught if c.area == t.area and c != t]
        if used(t):
            out = [c for c in out if c != t.gives and c not in own]
        elif any(used(c) for c in own) or any(u["species"] != t.gives.species for u in used(t.gives)):
            out.remove(t)
    return out


def arrival(c, level):
    """The moves a traded Pokemon comes with: the game gives it the last four
    of its own list by the level of the Pokemon handed over, and a script
    may then write its own move over the first (Meloetta's Relic Song)."""
    four = []
    for at, mv in plteam.mon_data(c.species)["learnset"]["by_level"]:
        if 0 < at <= level and mv not in four:
            four = four[-3:] + [mv]
    own = pboxes.taught_by_trade().get((c.area, c.species))
    if own and own not in four:
        four[:1] = [own]
    return [plteam.move_names()[mv] for mv in four]


def records(caught, f, lvl, seed):
    """The box's members evolved on time, no hold offered or carried."""
    return box(caught, f, lvl, seed, holds=False)["records"]


def history(run, seed, slug):
    """({area: [use]}, [slug]): what the readings of this seed's fights
    before this one chose, in play order (each box's result.json keeps its
    "chosen", the uses that rules A and B read), and the fights they came
    from. A fight not yet read is not among them, which is why a seed's
    fights are read in play order (run_all)."""
    order = play_order()
    return _chosen(run, seed, order[:order.index(slug)])


def to_come(run, seed, slug):
    """{area: [use]}: what an earlier run chose for this seed's fights after
    this one, which a new six has to leave open (leaves_open)."""
    order = play_order()
    return _chosen(run, seed, order[order.index(slug) + 1:])[0]


def _chosen(run, seed, slugs):
    out, src = {}, []
    for s in slugs:
        path = os.path.join(box_dir(run, s, seed), "result.json")
        if not os.path.exists(path):
            continue
        with open(path) as fh:
            chosen = json.load(fh).get("chosen")
        if chosen is None:
            continue
        src.append(s)
        for u in chosen:
            out.setdefault(u["area"], []).append(u)
    return out, src


def uses(st, team, f, lvl, sets=None):
    """What a reading chose, for the seed's later fights (history): each
    member of its six, with the four moves it had, by its catch, the holds it
    carries, its stage and its path of evolutions at the fight's level and
    places."""
    return [used_at(st["pokemon"][k], f, lvl, four) for k, four in zip(team, sets or [()] * len(team))]


def used_at(r, f, lvl, four=()):
    """This member as a use of its catch at this fight, with these moves."""
    cost = r.get("by_machine") or {}
    return {"fight": f["slug"], "area": r["area"], "caught": r["caught"], "species": r["constant"],
            "label": r["label"], "hold": r.get("hold") or {}, "held": bool(r.get("held")), "level": lvl,
            "split": f["split"], "take": r.get("take") or {}, "swapped": bool(r.get("swapped")),
            "tutored": sorted({*(r.get("tutored") or ()), *(m for m in four if cost.get(m) == TUTOR + m)}),
            "places": sorted(places(f)), "path": r["path"]}


def same_line(r, u):
    """Whether this member is that use's catch, evolved the same way so far."""
    return (r["area"], r["caught"], r.get("path")) == (u["area"], u["caught"], u.get("path"))


def same_mon(r, u):
    """Whether this member is, for the fight at hand, the Pokemon that use
    was: the same catch, evolved the same way so far, with the same ability.
    The hold it goes by can differ (use): a line that a stone evolves is the
    same Pokemon whether an earlier fight had settled the stone or not. Nor
    does a Capsule spent on it matter once it has only one ability to have."""
    return same_line(r, u) and (bool(r.get("swapped")) == bool(u.get("swapped")) or not r.get("other"))


@functools.lru_cache(maxsize=None)
def bound_with(seed):
    """{area: the areas a six binds by using its catch}: its own, and for a
    trade that costs a Pokemon the place of the one it costs and its own."""
    out = collections.defaultdict(set)
    for c in roll(LAST, seed):
        out[c.area].add(c.area)
        if c.gives:
            for a in (c.area, c.gives.area):
                out[a] |= {c.area, c.gives.area}
    return dict(out)


def still_open(u, seed, before=None):
    """Whether the box of the fight that use was made at can have its member,
    after `before`, a use of an earlier fight."""
    f = next(x for x in fights() if x["slug"] == u["fight"])
    some = [c for c in cut(roll(f["split"], seed), f) if c.area in bound_with(seed)[u["area"]]]
    hist = {before["area"]: [before]} if before else {}
    return any(same_mon(r, u) for r in box(some, f, u["level"], seed, hist, also=[u])["records"])


def leaves_open(recs, later, f, lvl, seed):
    """The members of a box that take nothing from an earlier run's sixes for
    the fights to come (`later`, to_come). A six binds its catches for the
    rest of the seed's run (box's rules A and B), so without this a better
    six here could cost a later fight the six it had, and that fight would
    read worse with nothing changed in the game."""
    @functools.lru_cache(maxsize=None)
    def costs(area, i, before):
        u = later[area][i]
        return still_open(u, seed) and not still_open(u, seed, json.loads(before))

    def fine(r):
        now = json.dumps(dict(used_at(r, f, lvl), label=""), sort_keys=True)
        return not any(costs(a, i, now) for a in bound_with(seed)[r["area"]] for i in range(len(later.get(a, ()))))
    return [r for r in recs if fine(r)]


# ---- one fight on one box -----------------------------------------------------------------------------------

def box_dir(run, slug, seed):
    return os.path.join(OUT, run, slug, f"box{seed}")


def first_box_model(run, slug, seed):
    """The networks the boss's first box trained, for a later box to reuse;
    None on the first box, or where the first box has no result yet (the
    later box then labels and trains its own, as the first would)."""
    if seed == SEEDS[0]:
        return None
    path = os.path.join(box_dir(run, slug, SEEDS[0]), "result.json")
    if not os.path.exists(path):
        return None
    with open(path) as fh:
        return json.load(fh).get("model")


@functools.lru_cache(maxsize=None)
def run_items(split):
    """What a six can hold by the split's end: fightsim.player_items, which a
    six starts from, and under "every" {item: copies} of each held item and
    Berry the player can have (Ian, 2026-12-29: "All held items and Berries"),
    but for the few the simulator does not play."""
    from ..encounters import helditems
    return dict(fs.player_items(split), every=helditems.played(helditems.stock(split)))


def with_copies(stock, split):
    """The run's items, the copies it has of each type booster counted in
    (fightsim.boosters_for)."""
    named = {encounter_items._item_name(it): n for it, n in copies(split).items()}
    return dict(stock, copies={i: named[i] for i in {i for v in fs.TYPE_BOOSTERS.values() for i in v} & set(named)})


def fight_state(key, recs, stock, v, slug, split=None):
    """(st, keys, boss_keys, flags): the fight against this box, every member
    with its whole move pool, and the run's items by then. With `split`, the
    copies the run has of each stone and TM too (plteam.overspent)."""
    prep = plscore.prepare(plscore.parse_fight(key), given_side=recs)
    if prep.get("doubles"):
        raise SystemExit(f"{slug}: a double battle, which goal 3 leaves to the doubles planner")
    st = prep["st"]
    st["item_stock"] = dict(stock)
    if split:
        st["item_stock"] = with_copies(stock, split)
        # None counted means only wild Pokemon hold it: one for each catch.
        st["copies"] = {it: copies(split).get(it) or 99 for r in recs
                        for it in [*r["evolved_with"], *r["by_machine"].values()]}
        # A catch a trade hands over goes once, and what the run's earlier
        # sixes used up is gone (purse).
        st["copies"].update({it: copies(split).get(it, 1) for r in recs for it in r.get("spends") or ()})
        for r in recs:
            st["copies"].update(r.get("left") or {})
    boss_keys, flags, _s = prep["variants"][v]
    return st, [f"p{i}" for i in range(len(recs))], boss_keys, flags


def setup(run, slug, seed, spares=True, start=None):
    """Everything one fight on one box reads before its search: the fight,
    the seed's run by it, the team it meets, its level, the box (with this
    seed's history: box's rules A and B) and the run's items. Without
    `spares`, the box lacks the second versions a team search picks from
    (with_spares), and the damage rows they are weighed by are not worked
    out. With `start`, an earlier run, the box offers that run's six for the
    fight, and nothing that would cost a later fight the one it has there
    (leaves_open)."""
    f = next(x for x in fights() if x["slug"] == slug)
    whole = roll(f["split"], seed)
    caught = cut(whole, f)
    key, v, trainer = met(f, whole[0].species)
    lvl = level(f, trainer)
    hist, hist_from = history(run, seed, slug)
    # An Ace Trainer's blind reading chooses no six, so it is offered no
    # holds (it still sees each line as the seed's holds left it).
    also = _chosen(start, seed, [slug])[0] if start else {}
    later = to_come(start, seed, slug) if start else None
    built = box(caught, f, lvl, seed, hist, holds=f["kind"] != ACE, also=[u for us in also.values() for u in us], later=later)
    if start:
        built["records"] = leaves_open(built["records"], later, f, lvl, seed)
    stock = run_items(f["split"])
    if f["kind"] != ACE and spares:
        st, keys, boss_keys, _flags = fight_state(key, built["records"], stock, v, slug, f["split"])
        built["records"] = with_spares(st, keys, boss_keys, built["records"])
    return dict(f=f, whole=whole, caught=caught, key=key, v=v, trainer=trainer, lvl=lvl, hist_from=hist_from,
                built=built, stock=stock)


def use(r):
    """What tells this member from any other of its box, in a box rolled again."""
    return {"area": r["area"], "caught": r["caught"], "hold": r.get("hold") or {}, "take": r.get("take") or {},
            "swapped": bool(r.get("swapped"))}


def is_use(r, u):
    """Whether this member is that use of its catch. Runs from before the
    Ability Capsules (2026-12-25) do not say whether its ability was swapped,
    and none was."""
    return use(r) == {"swapped": False, **{k: u[k] for k in use(r) if k in u}}


def earlier(run, slug, seed, st, keys, recs, foes):
    """The player an earlier run left for this fight on this box, for the
    fast search to start from (plfastpick.search's `last`), where the box
    still has every member with every move; else None. A Capsule or a tutor's
    move that went to another catch, or that this six had twice (until
    2026-12-28 it could), does not lose it the six: the member comes with its
    own ability, or without the move. Where the run no longer has its items,
    it holds what the scorer's own rule hands out. One search does not always
    find a box's best six, nor one practice play it best."""
    from . import plfastpick
    at = box_dir(run, slug, seed)
    if not os.path.exists(os.path.join(at, "result.json")):
        return None
    with open(os.path.join(at, "result.json")) as fh:
        was = json.load(fh)
    if was.get("how") != FAST or len(was["foes"]) != foes:
        return None
    player = plfastpick.load_player(os.path.join(at, "player.npz"))
    setup = player["setup"]
    # The very use first, then any that is the same Pokemon here. A member and
    # its version with spare TMs are one use, told apart by label.
    tutors, spent, team, moves = set(_tutored_moves()), collections.Counter(), [], []
    ways = ((lambda r, u: is_use(r, u) and r["label"] == u["label"], ()), (is_use, ()), (same_mon, ()), (same_mon, tutors),
            (same_line, tutors))
    for u, four in zip(was["chosen"], setup.moves):
        for (same, loose), (k, r) in itertools.product(ways, zip(keys, recs)):
            can = tuple(m for m in four if m in st["moves"][k] and TUTOR + m not in gone(r, [m], spent))
            if k not in team and same(r, u) and set(four) - set(loose) <= set(can) and not gone(r, can, spent):
                break
        else:
            return None
        team.append(k)
        moves.append(can)
        spent += once(r, can)
    # The six keeps the order it was practised in, by which its network knows
    # it. A member whose ability was swapped in tuning stands out of the box's.
    setup = setup._replace(team=tuple(team), moves=tuple(moves))
    if not plfastpick.has_items(st, setup):
        setup = plfastpick.with_items(st, team, dict(zip(team, setup.moves)), setup.lead)
    if plfastpick.too_many(st, setup):
        return None
    worth = was["worth"] if "worth" in was else max(p["worth"] for p in was["practice"])
    return dict(player, setup=setup, tuned=was["tuned"], worth=worth)


def read_box(run, slug, seed, procs, old=False, alone=False, in_c=True, start=None):
    """One fight on one box: the team search and its winner's reading for a
    boss, the blind reading for an Ace Trainer; its result.json, whose
    "chosen" (the boss's six, uses) the seed's later fights are built from.
    The fast search (plfastpick) picks a boss's six and reads it, in C if
    `in_c`; with `old`, the team search and the play-out planner do. With
    `alone`, the box is built as if no earlier fight had been read, so that
    two runs read the same box. `start` names an earlier run whose
    player the fast search starts from (earlier)."""
    out_dir = box_dir(run, slug, seed)
    path = os.path.join(out_dir, "result.json")
    if os.path.exists(path):
        with open(path) as fh:
            return json.load(fh)
    os.makedirs(out_dir, exist_ok=True)
    t0 = time.time()
    if not old:
        calc.remember(side=procs)
    s = setup("none" if alone else run, slug, seed, start=None if alone else start)
    f, whole, key, v, trainer, lvl, stock = s["f"], s["whole"], s["key"], s["v"], s["trainer"], s["lvl"], s["stock"]
    split, recs = f["split"], s["built"]["records"]
    st, keys, boss_keys, flags = fight_state(key, recs, stock, v, slug, split)
    calc.remember(False)
    result = {"fight": f["name"], "slug": slug, "kind": f["kind"], "split": split, "seed": seed, "run": run,
              "starter": whole[0].species, "trainer": trainer["constant"], "key": key, "level": lvl,
              "place": place(slug), "box": [f"{r['label']} ({r['area']})" for r in recs],
              "left_out": len(whole) - len(s["caught"]), "items": {k: v for k, v in stock.items() if k != "every"},
              "foes": [f"{st['pokemon'][k]['species']} {st['pokemon'][k]['level']}" for k in boss_keys],
              "offered": [r["label"] for r in recs if r["held"]], "ruled_out": s["built"]["ruled_out"],
              "history_from": s["hist_from"]}
    if f["kind"] == ACE:
        real, unlucky, faints_to, fainted = plstudy.blind(
            st, keys, boss_keys, flags, real=BLIND[0], unlucky=BLIND[1], procs=procs, seed=11 + 100 * seed,
            cap=lvl, split=split, leave_out=[trainer["tr_id"]])
        result.update(how="blind", real=real, unlucky=unlucky, faints_to=faints_to, fainted=fainted, chosen=[])
    elif not old:
        from . import plfastpick
        dice, last = (seed if seed != PLANNED else 0) + 10 * DICE, None
        if start:                                    # a search of its own each night, not the last one's over again
            dice += 10 * (zlib.crc32(run.encode()) % 20)
            last = earlier(start, slug, seed, st, keys, recs, len(boss_keys))
            if not last:
                print(f"  {start} left no player this box can still field", flush=True)

        def again(wants):
            calc.remember(side=procs)                # the race's workers are gone, and the tuning's not started
            try:
                return fight_state(key, [dict(recs[keys.index(k)], holds=it) for k, it in wants], stock, v, slug, split)
            finally:
                calc.remember(False)
        got = plfastpick.search(st, keys, boss_keys, flags, procs=procs, out_dir=out_dir, seed=dice, in_c=in_c, last=last,
                                again=again)
        win, rows, st = got["winner_keys"], got.pop("rows"), got.pop("state")
        got.pop("minutes")
        result.update(got, how=FAST, faints_to=plteam.losing_enemies(rows), fainted=plstudy.fainted(rows),
                      chosen=uses(st, win, f, lvl, got["setup"]["moves"]),
                      held_used=[st["pokemon"][k]["label"] for k in win if st["pokemon"][k]["held"]])
    else:
        model = first_box_model(run, slug, seed)
        summary = plteam.search(f"g3-{run}-{slug}-b{seed}", key, recs, stock, os.path.join(out_dir, "search"),
                                procs=procs, prepared=(st, keys, boss_keys, flags), model=model)
        result.update(model=summary.get("model"), reused=model is not None)
        win = summary["winner_keys"]
        tallies = []
        real, unlucky, rows = plteam.full_reading(st, boss_keys, flags, win, {}, procs=procs, tallies=tallies)
        result.update(how=OLD, winner=summary["winner"],
                      moves={st["pokemon"][k]["species"]: st["moves"][k] for k in win},
                      items={st["pokemon"][k]["species"]: it for k, it in fs.assign_items(st, win).items() if it},
                      real=real, unlucky=unlucky, faints_to=plteam.losing_enemies(rows),
                      fainted=plstudy.fainted(rows), chosen=uses(st, win, f, lvl, [st["moves"][k] for k in win]),
                      held_used=[st["pokemon"][k]["label"] for k in win if st["pokemon"][k]["held"]])
        # The planning count, and what the tuning tried and kept (Ian,
        # 2026-12-23).
        result.update({f: summary[f] for f in ("planning", "tuning", "playouts_before_tuning", "lead")
                       if f in summary})
        result["sticky_web"] = web_report(st, boss_keys, flags, win, tallies, recs, real, procs)
        # The play-off's record, and the held versions it put in a finalist
        # (Ian's option 1, 2026-10-21).
        result["playoff"] = summary.get("playoff") or []
        result["playoff_won"] = sorted({n for p in result["playoff"] for n in p.get("kept", [])
                                        if n not in p["six"] and n in set(result["offered"])})
        offered = set(result["offered"])
        result["held_in_screen"] = sorted({n for six in summary["screen"] for n in six} & offered)
        # Paired only where the chosen six uses a held version (Ian,
        # 2026-10-21; until then wherever the screen's top sixes held one,
        # which from Barry 3 on was nearly every box).
        if result["held_used"]:
            result["without_holds"] = without_holds(run, slug, seed, s, summary.get("model"), procs, out_dir)
    result["minutes"] = round((time.time() - t0) / 60, 1)
    with open(path + ".part", "w") as fh:
        json.dump(result, fh, indent=1)
    os.replace(path + ".part", path)
    r, u = result["real"], result["unlucky"]
    pair = result.get("without_holds")
    print(f"{f['name']} box {seed} ({result['how']}, level {lvl}): real {r['won']:.0%} won, {r['faints']:.2f} "
          f"faints, {r['clean']:.0%} clean; very unlucky {u['won']:.0%}, {u['faints']:.2f}"
          + (f"; without holds {pair['real']['won']:.0%} won, {pair['real']['faints']:.2f} faints" if pair else "")
          + f"; {result['minutes']} minutes", flush=True)
    return result


# How a result.json names a boss's reading: by the fast search, or by the old
# one, whose numbers are on another scale and stay out of the store (Ian,
# 2026-12-24).
FAST, OLD = "fast search", "search"

WEB = "Sticky Web"


def web_report(st, boss_keys, flags, win, tallies, recs, real, procs, check=25):
    """How the reading's six uses Sticky Web (Ian, 2026-10-15: keep an eye
    out in case it becomes an omnipresent strategy for the scorer): the
    members whose four moves carry it, and for each of the reading's two
    tallies (real odds, very unlucky) the fights it was laid in and the
    wins with it laid and without. Where the six carries it, the six is
    read again on `check` fights at real odds by the same play-out planner,
    each carrier's web swapped for its strongest other attack from its move
    pool (by fightsim.play_strength), and "leans" says whether the win rate
    fell more than plteam.WIN_TOL below the reading's without it."""
    team = tuple(win)
    carriers = [k for k in win if WEB in st["moves"][k]]
    out = {"carried_by": [plteam.member_name(st["pokemon"][k]) for k in carriers]}
    if not carriers:
        return out
    for luck, t in zip(("real", "unlucky"), tallies):
        rows, chose = t.rows[team], t.chose.get(team, [])
        laid = [WEB in c for c in chose]
        out[luck] = {"fights": len(rows), "laid": sum(laid),
                     "won_laid": sum(1 for r, lay in zip(rows, laid) if lay and r[0]),
                     "won_not_laid": sum(1 for r, lay in zip(rows, laid) if not lay and r[0])}
    kept, swapped = {k: (st["moves"][k], st["pokemon"][k]) for k in carriers}, {}
    try:
        for k in carriers:
            pool_ = recs[int(k[1:])]["moves"]           # the record's whole move pool
            types = (fs.calc.blob()["poks"].get(st["pokemon"][k]["species"]) or {}).get("types") or []
            spare = sorted((n for n in pool_ if n not in st["moves"][k] and fs.move(n).damaging()
                            and fs.play_strength(n, types) > 0), key=lambda n: -fs.play_strength(n, types))
            new = [n for n in st["moves"][k] if n != WEB] + spare[:1]
            swapped[plteam.member_name(st["pokemon"][k])] = spare[0] if spare else None
            st["moves"][k] = new
            st["pokemon"][k] = dict(st["pokemon"][k], moves=new)
        t = plteam.read(st, boss_keys, flags, [list(win)], check, {}, procs=procs, seed0=4243)
    finally:
        for k, (mv, rec) in kept.items():
            st["moves"][k], st["pokemon"][k] = mv, rec
    out["without"] = dict(t.numbers(team), swapped=swapped)
    out["leans"] = out["without"]["won"] < real["won"] - plteam.WIN_TOL
    return out


def without_holds(run, slug, seed, s, model, procs, out_dir):
    """The paired reading (Ian, 2026-10-15): where the reading's chosen six
    uses a held-back version (the trigger Ian narrowed on 2026-10-21), the
    same box is read again with none on offer, each line as it stands (the
    holds rule B carries stay), by the same search and reading, so that the
    reading reports what the holds change. The search reuses the networks of the box's own
    search. Its winner chooses nothing for later fights: the reading with
    the holds on offer is the box's reading."""
    t0 = time.time()
    base = [r for r in s["built"]["records"] if not r["held"]]
    st, keys, boss_keys, flags = fight_state(s["key"], base, s["stock"], s["v"], slug, s["f"]["split"])
    summary = plteam.search(f"g3-{run}-{slug}-b{seed}-without-holds", s["key"], base, s["stock"],
                            os.path.join(out_dir, "search-without-holds"), procs=procs,
                            prepared=(st, keys, boss_keys, flags), model=model)
    win = summary["winner_keys"]
    real, unlucky, rows = plteam.full_reading(st, boss_keys, flags, win, {}, procs=procs)
    return {"winner": summary["winner"], "moves": {st["pokemon"][k]["species"]: st["moves"][k] for k in win},
            "real": real, "unlucky": unlucky, "faints_to": plteam.losing_enemies(rows),
            "minutes": round((time.time() - t0) / 60, 1)}


# ---- the run ------------------------------------------------------------------------------------------------

def jobs(only=None, kinds=("boss", "ace"), seeds=SEEDS, planned_sample=False):
    """(slug, seed) in run order: the fights in play order, each with its
    boxes side by side; with `planned_sample`, the planned box (PLANNED) of
    each sample fight (PLANNED_FIGHTS) among them as one more box, which
    reads in play order like a seed."""
    by = {f["slug"]: f for f in fights()}
    picked = [s for s in play_order() if (not only or s in only)
              and ("ace" if by[s]["kind"] == ACE else "boss") in kinds]
    return [(slug, s) for slug in picked
            for s in tuple(seeds) + ((PLANNED,) if planned_sample and slug in PLANNED_FIGHTS else ())]


def waits_on(job, todo):
    """The jobs of `todo` this one must wait for: every earlier boss of its
    seed in play order, whose chosen six its box is built from (box's rules
    A and B; an Ace Trainer chooses none), and for a boss's later box its
    first box, whose networks the old search reuses (first_box_model;
    run_all leaves that one out otherwise)."""
    slug, s = job
    rank = {x: i for i, x in enumerate(play_order())}
    kind = {f["slug"]: f["kind"] for f in fights()}
    out = [(x, ss) for x, ss in todo if ss == s and rank[x] < rank[slug] and kind[x] != ACE]
    if s != SEEDS[0] and kind[slug] != ACE and (slug, SEEDS[0]) in todo:
        out.append((slug, SEEDS[0]))
    return out


def ready(todo, how):
    """What every boss of a run reads, read once here before its jobs
    are forked: the game's data, each box's catches and the engine in C. A
    job of its own process spent longer on these than on the fight."""
    from . import plengine
    if "--python" not in how and plengine.start():
        plengine.prepare({"moves": {}})
    for seed in dict.fromkeys(s for _slug, s in todo):
        setup("none", play_order()[0], seed, spares=False)


def forked(run, slug, seed, procs, how, log):
    """A reading in a process forked from this one, its output in its
    log."""
    def job():
        for fd in (1, 2):
            os.dup2(log.fileno(), fd)
        start = how[how.index("--start") + 1] if "--start" in how else None
        read_box(run, slug, seed, procs, False, "--alone" in how, "--python" not in how, start)
    proc = multiprocessing.get_context("fork").Process(target=job)
    proc.start()
    return proc


def run_all(run, todo, parallel, procs, how=()):
    """The jobs not yet done, `parallel` at a time, each in its own process
    (a search forks its own workers, which a pool's workers may not). A
    seed's fights read in play order: a job starts once every job it waits
    on is done (waits_on), so the seeds run side by side. A job left waiting
    on one that failed cannot be read and is left for the next run. In an old
    run a boss's later boxes also wait for its first, whose failure only
    costs them its networks. `how` is passed on to each job (--old, --alone,
    --python, --tune, --start and its run)."""
    old = "--old" in how
    if any(r["kind"] != ACE and (r["how"] == OLD) != old for rs in results(run).values() for r in rs):
        raise SystemExit(f"run {run} holds readings by the {'fast' if old else 'old'} search, on another scale: "
                         "give this one its own name")

    def done(job):
        return os.path.exists(os.path.join(box_dir(run, *job), "result.json"))

    pending = [j for j in todo if not done(j)]
    print(f"goal 3, run {run}: {len(todo) - len(pending)} of {len(todo)} boxes done; {len(pending)} to go",
          flush=True)
    if pending and not old:
        ready(pending, how)
    running, failed = [], set()
    while pending or running:
        for job in list(pending):
            if len(running) >= parallel:
                break
            first = (job[0], SEEDS[0])
            deps = waits_on(job, todo)
            if "--alone" in how:             # only for the networks a boss's first box trained
                deps = [d for d in deps if d == first]
            if not old:                      # which the fast search does not use
                deps = [d for d in deps if d[1] == job[1]]
            if any(d in failed and d != first for d in deps):
                pending.remove(job)
                failed.add(job)
                print(f"LEFT {job[0]} box {job[1]}: an earlier fight of its box failed", flush=True)
                continue
            if not all(done(d) or (d == first and d in failed) for d in deps):
                continue
            pending.remove(job)
            slug, s = job
            os.makedirs(box_dir(run, slug, s), exist_ok=True)
            log = open(os.path.join(box_dir(run, slug, s), "log.txt"), "a")
            if not old:
                running.append((slug, s, forked(run, slug, s, procs, how, log), log))
                continue
            cmd = [sys.executable, "-m", "tools.oxide.balance.plgoal3", "--run", run, "--one", slug, str(s),
                   "--procs", str(procs), *how]
            running.append((slug, s, subprocess.Popen(cmd, cwd=data.ROOT, stdout=log, stderr=subprocess.STDOUT,
                                                      env=dict(os.environ, PYTHONPATH=".")), log))
        if not running:
            if pending:
                print(f"stopped: {len(pending)} boxes wait on boxes outside this run", flush=True)
            break
        time.sleep(5 if old else 1)
        for item in list(running):
            slug, s, proc, log = item
            code = proc.poll() if isinstance(proc, subprocess.Popen) else proc.exitcode
            if code is None:
                continue
            running.remove(item)
            log.close()
            path = os.path.join(box_dir(run, slug, s), "result.json")
            if code == 0 and os.path.exists(path):
                with open(path) as fh:
                    r = json.load(fh)
                print(f"done {slug} box {s}: real {r['real']['won']:.0%} won, {r['real']['faints']:.2f} faints; "
                      f"{r['minutes']} minutes", flush=True)
            else:
                failed.add((slug, s))
                print(f"FAILED {slug} box {s} (exit {code}); its log.txt says why", flush=True)


# ---- pooling, the store and the summary ---------------------------------------------------------------------

def results(run, seeds=SEEDS):
    """{slug: [box results]} of a run, in fight order: the random boxes',
    which the store pools (the planned box's are planned_results')."""
    out = {}
    for f in fights():
        rs = []
        for s in seeds:
            path = os.path.join(box_dir(run, f["slug"], s), "result.json")
            if os.path.exists(path):
                with open(path) as fh:
                    rs.append(json.load(fh))
        if rs:
            out[f["slug"]] = rs
    return out


def planned_results(run):
    """{slug: the planned box's result} of a run's planned-box sample."""
    return {slug: rs[0] for slug, rs in results(run, (PLANNED,)).items()}


def planned_table(run, by_slug):
    """The summary's table of the planned-box sample (Ian, 2026-10-15): each
    sample fight read on the planning player's box beside its random boxes
    pooled, which the sample stays out of."""
    plan, res = planned_results(run), results(run)
    if not plan:
        return []
    out = ["", "The planned-box sample: the Box sim's planning player's box (its best catches and its encounter "
               "waits), beside the random boxes pooled.", "",
           "| Fight | Planned box: members | Won | Faints | Clean | Random boxes: won | Faints |", "|---|---|---|---|---|---|---|"]
    for slug, r in plan.items():
        rand = pool_side([x["real"] for x in res[slug]]) if res.get(slug) else None
        out.append(f"| {by_slug[slug]['name']} | {len(r['box'])} | {r['real']['won']:.0%} | {r['real']['faints']:.2f} | "
                   f"{r['real']['clean']:.0%} | " + (f"{rand['won']:.0%} | {rand['faints']:.2f} |" if rand
                                                     else "not read | |"))
    return out


def pool_side(sides):
    """Three numbers pooled over several readings, weighted by their fights."""
    n = sum(s["fights"] for s in sides)
    return {"won": round(sum(s["won"] * s["fights"] for s in sides) / n, 4),
            "clean": round(sum(s["clean"] * s["fights"] for s in sides) / n, 4),
            "faints": round(sum(s["faints"] * s["fights"] for s in sides) / n, 4), "fights": n}


def store_key(f, trainer):
    """The store's key: the trainer constant, or the story fight's key when
    it has several (pldifficulty)."""
    return f["story"] if f["story"] and len(trainers_of(f)) > 1 else trainer


def store(run, commit, path=pldifficulty.PATH):
    """Each fight's pooled reading into the difficulty store: one per team
    the boxes met (a rival's teams by the boxes' starters)."""
    today = datetime.date.today().isoformat()
    by_slug = {f["slug"]: f for f in fights()}
    n = 0
    if any(r["how"] == OLD for rs in results(run).values() for r in rs):
        raise SystemExit("the old search's readings are not on the store's scale, so none is stored")
    for slug, rs in results(run).items():
        f = by_slug[slug]
        for trainer in dict.fromkeys(r["trainer"] for r in rs):
            mine = [r for r in rs if r["trainer"] == trainer]
            real = pool_side([r["real"] for r in mine])
            how = ("blind on each" if f["kind"] == ACE else "the fast search's six on each"
                   if all(r["how"] == FAST for r in mine) else "an earlier reading's six on each")
            label = f["name"] if len(mine) == len(rs) else f"{f['name']}, the team {trainer} fields"
            pldifficulty.put(store_key(f, trainer), dict(
                real, label=label, team="oxide", trainer=trainer, date=today, stale=None,
                unlucky=pool_side([r["unlucky"] for r in mine]),
                source=f"goal 3 on {commit}: {len(mine)} rolled box{'es' if len(mine) > 1 else ''} "
                       f"(seeds {', '.join(str(r['seed']) for r in mine)}), {how}"), path)
            n += 1
    problems = pldifficulty.problems(pldifficulty.load(path))
    print(f"{n} readings put in {path}; the store's problems: {problems or 'none'}")
    return problems


def box_notes(r):
    """A box's lines on its holds for the summary: the held-back versions it
    offered, those its winner took, and those rule A left out, with the
    earlier fight whose six rules each out."""
    out = []
    if r.get("offered"):
        out.append(f"  - held back on offer: {', '.join(r['offered'])}")
    if r.get("held_used"):
        out.append(f"  - the winner took held back: {', '.join(r['held_used'])}")
    if r.get("playoff_won"):
        out.append(f"  - the play-off put in a finalist: {', '.join(r['playoff_won'])}")
    for h in r.get("ruled_out") or []:
        out.append(f"  - not offered, not modelled: {h['label']} for {', '.join(h['gained'])}, since "
                   f"{by_slug_name(h['used_at'])} used it as {h['used_as']}")
    pair = r.get("without_holds")
    if pair:
        out.append(f"  - read again without them: {', '.join(pair['winner'])}; {pair['real']['won']:.0%} won, "
                   f"{pair['real']['faints']:.2f} faints")
    return out


def web_lines(rs):
    """A fight's lines on Sticky Web for the summary (Ian, 2026-10-15): each
    box whose winner carries it, the fights it was laid in, and the win rate
    with it and with it swapped out, which says whether the wins lean on it."""
    out = []
    for r in rs:
        w = r.get("sticky_web") or {}
        if not w.get("carried_by"):
            continue
        real, no = w["real"], w["without"]
        swap = ", ".join(f"{mv or 'nothing'} on {who}" for who, mv in no["swapped"].items())
        box = "the planned box" if r["seed"] == PLANNED else f"box {r['seed']}"
        out.append(f"- Sticky Web in {box}'s six ({', '.join(w['carried_by'])}): laid in {real['laid']} "
                   f"of {real['fights']} fights at real odds, {real['won_laid']} of them won; {r['real']['won']:.0%} "
                   f"won with it, {no['won']:.0%} with {swap} in its place, so the wins "
                   f"{'lean' if w['leans'] else 'do not lean'} on it")
    return out


def web_total(res):
    """The summary's line on Sticky Web over the whole run."""
    rs = [r for v in res.values() for r in v if r.get("how") == OLD]
    if not rs:                                       # the fast search does not watch for it
        return []
    carry = [r for r in rs if (r.get("sticky_web") or {}).get("carried_by")]
    lean = [r for r in carry if r["sticky_web"]["leans"]]
    return ["", f"Sticky Web: carried by the winners of {len(carry)} of {len(rs)} boss boxes read; their wins "
                f"lean on it in {len(lean)}."]


def paired_table(res, by_slug):
    """The summary's table of the paired readings (Ian, 2026-10-15): each box
    whose chosen six uses a held-back version, read with the holds on offer
    and again without, both numbers side by side."""
    rows = [(by_slug[slug], r) for slug, rs in res.items() for r in rs if r.get("without_holds")]
    if not rows:
        return []
    out = ["", "Paired readings: the boxes whose chosen six uses a held-back version, read again with none on "
               "offer.", "",
           "| Fight | Box | With holds: won, faints | Without: won, faints | Held back in the chosen six |",
           "|---|---|---|---|---|"]
    for f, r in rows:
        a, b = r["real"], r["without_holds"]["real"]
        out.append(f"| {f['name']} | {r['seed']} | {a['won']:.0%}, {a['faints']:.2f} | {b['won']:.0%}, "
                   f"{b['faints']:.2f} | {', '.join(r['held_used'])} |")
    return out


def by_slug_name(slug):
    return next((f["name"] for f in fights() if f["slug"] == slug), slug)


def species_of(name):
    """A member's species from its name in a result ("Staraptor (Starly held
    to 37)" is a Staraptor)."""
    return name.split(" (")[0]


def summary(run, commit):
    """The run's readings as Markdown: each fight's pooled numbers and
    difficulty, its boxes' winners, the lines every box's winner took, and
    the held-back versions each box offered, its winner took and rule A
    left out (listed, not modelled)."""
    by_slug = {f["slug"]: f for f in fights()}
    lines = [f"# Goal 3's readings, run {run} on {commit}", "",
             "| Fight | Split | Level | Boxes | Won | Faints | Clean | Difficulty | Very unlucky won |",
             "|---|---|---|---|---|---|---|---|---|"]
    detail = []
    plan = planned_results(run)
    for slug, rs in results(run).items():
        f = by_slug[slug]
        real, unl = pool_side([r["real"] for r in rs]), pool_side([r["unlucky"] for r in rs])
        lvls = sorted({r["level"] for r in rs})
        lines.append(f"| {f['name']} | {f['split']} | {', '.join(map(str, lvls))} | {len(rs)} | {real['won']:.0%} | "
                     f"{real['faints']:.2f} | {real['clean']:.0%} | {pldifficulty.difficulty(real):.2f} | "
                     f"{unl['won']:.0%} |")
        if f["kind"] != ACE:
            detail.append(f"## {f['name']}")
            # The planned box's line comes beside the random boxes', outside
            # their pooled numbers.
            for r in rs + ([plan[slug]] if slug in plan else []):
                detail.append(f"- {'the planned box' if r['seed'] == PLANNED else 'box ' + str(r['seed'])} "
                              f"({r['starter']}, {len(r['box'])} members, {r['trainer']}): "
                              f"{', '.join(r['winner'])}; {r['real']['won']:.0%} won, "
                              f"{r['real']['faints']:.2f} faints")
                detail += box_notes(r)
            every = set.intersection(*({species_of(n) for n in r["winner"]} for r in rs)) if len(rs) > 1 else set()
            if every:
                detail.append(f"- every box's winner took {', '.join(sorted(every))}")
            detail += web_lines(rs + ([plan[slug]] if slug in plan else []))
            detail.append("")
    every_box = {slug: rs + ([plan[slug]] if slug in plan else []) for slug, rs in results(run).items()}
    lines += web_total(every_box)
    lines += paired_table(every_box, by_slug)
    lines += planned_table(run, by_slug)
    text = "\n".join(lines + [""] + detail)
    with open(os.path.join(OUT, run, "summary.md"), "w") as fh:
        fh.write(text + "\n")
    return text


def dry(run, slug, seed, screen=False):
    """One box as its reading would build it, read from the run's earlier
    results, with nothing read: its members, the held-back versions on
    offer, the holds rule A leaves out and the fights its history came
    from; with `screen`, the matchup screen's top sixes too. A few seconds,
    a minute or so with the screen."""
    s = setup(run, slug, seed)
    recs = s["built"]["records"]
    print(f"{s['f']['name']} box {seed} at level {s['lvl']}, {len(s['caught'])} catches, history from "
          f"{', '.join(s['hist_from']) or 'no earlier reading'}")
    for r in recs:
        print(f"  {'held back ' if r['held'] else ''}{r['label']} ({r['area']}): {', '.join(r['moves'])}")
    for h in s["built"]["ruled_out"]:
        print(f"  not offered, not modelled: {h['label']} for {', '.join(h['gained'])}, since {h['used_at']} "
              f"used it as {h['used_as']}")
    if not screen:
        return
    st, keys, boss_keys, _flags = fight_state(s["key"], recs, s["stock"], s["v"], slug, s["f"]["split"])
    sixes, scores, _M, _moves = plteam.screen(st, keys, boss_keys)
    held = {k for k in keys if st["pokemon"][k]["held"]}
    for six, score in zip(sixes, scores):
        print(f"  {score:6.2f}  " + ", ".join(plteam.member_name(st["pokemon"][k]) for k in six))
    inside = sorted({plteam.member_name(st["pokemon"][k]) for six in sixes for k in six if k in held})
    print(f"held-back versions in the screen's top sixes: {', '.join(inside) or 'none'}"
          + ("; the box is read again without them if its chosen six takes one" if inside else ""))


def seed_of(text):
    """A box seed from the command line: a number, or planned."""
    return PLANNED if text == PLANNED else int(text)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--run", required=True, help="the run's name: the commit read")
    p.add_argument("--only", help="slugs, comma-separated (story keys or trainer file stems)")
    p.add_argument("--kinds", default="boss", help="boss, ace, or both comma-separated (this milestone: boss)")
    p.add_argument("--boxes", default=",".join(map(str, SEEDS)), help="box seeds, comma-separated")
    p.add_argument("--parallel", type=int, default=len(SEEDS), help="fights read at once (one a box)")
    p.add_argument("--procs", type=int, default=14, help="workers for each job")
    p.add_argument("--tune", action="store_true",
                   help="with --old, tune the best two sixes' moves and leads by playing them (pltune; hours more a boss)")
    p.add_argument("--planned", action="store_true",
                   help="also read the planned-box sample: the planning player's box on " + ", ".join(PLANNED_FIGHTS))
    p.add_argument("--one", nargs=2, metavar=("SLUG", "SEED"),
                   help="read one box (what each job runs); SEED a box seed, or planned for the planned box")
    p.add_argument("--box", nargs=2, metavar=("SLUG", "SEED"),
                   help="print one box as its reading would build it, from the run's earlier results, and read "
                        "nothing")
    p.add_argument("--screen", action="store_true", help="with --box, also run the matchup screen on it")
    p.add_argument("--list", action="store_true", help="print the fights in play order with their levels and places")
    p.add_argument("--store", action="store_true", help="pool the run's readings into the difficulty store")
    p.add_argument("--old", action="store_true",
                   help="read with the search from before 2026-12-24, one to two hours a box, to compare with")
    p.add_argument("--python", action="store_true",
                   help="play in Python, some fifteen times slower: for when the C cannot be written")
    p.add_argument("--alone", action="store_true",
                   help="build each box as if no earlier fight had been read, so two runs read the same box")
    p.add_argument("--start", metavar="RUN", help="an earlier run, whose six and player for each box the search starts from")
    p.add_argument("--commit", help="the commit read, for the store's source (default: the run's name)")
    a = p.parse_args(argv)
    if a.tune and not a.old:
        p.error("--tune goes with --old: the fast search tunes every six it reads")
    if a.start and a.old:
        p.error("--start goes with the fast search")
    plteam.TUNE = a.tune
    if a.one:
        read_box(a.run, a.one[0], seed_of(a.one[1]), a.procs, a.old, a.alone, not a.python, a.start)
    elif a.box:
        dry(a.run, a.box[0], seed_of(a.box[1]), a.screen)
    elif a.list:
        by = {f["slug"]: f for f in fights()}
        for slug in play_order():
            f = by[slug]
            _k, _v, t = met(f, roll(f["split"], 1)[0].species)
            print(f"{f['name']:44} {f['kind'][:12]:12} {f['split']:9} level {level(f, t):3}  "
                  f"place {place(f['slug'])}  {f['slug']}")
    elif a.store:
        store(a.run, a.commit or a.run)
        print(summary(a.run, a.commit or a.run))
    else:
        seeds = tuple(int(s) for s in a.boxes.split(","))
        todo = jobs(set(a.only.split(",")) if a.only else None, tuple(a.kinds.split(",")), seeds, a.planned)
        run_all(a.run, todo, a.parallel, a.procs,
                ["--" + x for x in ("old", "alone", "python", "tune") if getattr(a, x)]
                + (["--start", a.start] if a.start else []))


if __name__ == "__main__":
    main()
