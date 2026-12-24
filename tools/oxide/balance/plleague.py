"""The League read as one fight: one six through the Elite Four and Cynthia.

    PYTHONPATH=. python3 -m tools.oxide.balance.plleague --run NAME
        [--boxes 1,2,3] [--procs 22] [--store --commit COMMIT]

Ian's rule (2026-12-24): how hard the League is, is how hard it is to beat all
five with the same six. What a player may do between the fights is what the
six may do here (between):

- The living are healed whole. A fainted member stays fainted.
- PP comes back only from the Ethers and Elixirs the run has found. Leppa
  Berries are left out until berries are looked at (Ian, the same day).
- Held items and the lead may change, and a single-use TM may be spent to
  write over a move, which is then gone.
- A member may walk in already poisoned or burned, for Guts, Poison Heal and
  the like, and is then not cured.

How the fast search (plfast) comes to play five fights as one: winning a fight
is worth the odds of finishing the League with whoever is left standing
(Search.onward), so a faint in front of Aaron costs what it costs in front of
Cynthia. Those odds are found backwards. Cynthia is practised first, from every
number of members a six may arrive with; how her practised player does with each
set of survivors is then what beating Lucian with them is worth, and so on to
Aaron's door.

The six is picked by whole runs (race), its moves, items, TMs and statuses by
what they change in each of the five (tune), and its number is read over whole
runs. Each fight is met at its ace's level, as its own reading meets it.
"""
import argparse
import collections
import datetime
import json
import os
import random
import sys
import time

from . import plthreads  # noqa: F401  (one numpy thread per process, before numpy loads)
import numpy as np

from . import calc, fightsim as fs, pldifficulty, plfast, plfastlearn, plfastpick as pick, plgoal3 as goal, plplan, plteam

NAME = "The League, all five with one six"
SLUGS = ("aaron", "bertha", "flint", "lucian", "cynthia")
LAST = len(SLUGS) - 1
RUNS, UNLUCKY = 300, 100             # whole runs a reading plays
RACE = dict(top=24, first=((3, 16), (8, 8)), new=((3, 12), (8, 6)), breed=24, generations=8,
            last=((32, 3), (48, 2)), keep=8, step=3)   # each "fight" of the race is all five
DEAR = 0.08                          # what a faint costs before anyone knows what it costs
SCREENED = 28                        # catches the sixes on paper are drawn from, the best against each enemy added
LISTED = 4000                        # sixes on paper weighed with each catch at its best version
SIXES = 2                            # the race's best, tuned and practised
ROUNDS = 2                           # of tuning
ROUGH, FINE = (8, 4, 2), (32, 16, 4)  # fights that say what a set of survivors is worth: before practice, after
SHORT, LONG = 24, 72                 # fights a change plays in each of the five, first and to decide
OPTIONS, FINALS = 14, 5              # changes a round plays, and how many of them go on
PRACTICES, PROOF = 8, 48
MISSING = (0.45, 0.25, 0.18, 0.12)   # how often practice starts with so many members already down
LEAD_LOOKS = 24
SHORT_OF = 8                         # a move with fewer uses left than this is short of PP

# What a member with this ability gains from walking in with a status, and
# which one it walks in with until play says otherwise.
GAINS = {"Guts": "brn", "Marvel Scale": "psn", "Quick Feet": "psn", "Toxic Boost": "psn", "Flare Boost": "brn",
         "Poison Heal": "psn"}
SPARED = {"psn": {"Poison", "Steel"}, "brn": {"Fire"}}
REFILLS = {"ITEM_ELIXIR": 4, "ITEM_MAX_ELIXIR": 4, "ITEM_ETHER": 1, "ITEM_MAX_ETHER": 1}      # moves one of them fills

Six = collections.namedtuple("Six", "team fights status lead")
Six.__doc__ = """One six for the League: its keys, a plfastpick.Setup for each
fight (its moves and items there), the status each member walks in with (or
None), and who leads most against the first."""

_JOB = {}


# ---- the box and its five fights ---------------------------------------------------------------------------

def _state_job(i):
    f, key, v, lvl = _JOB["five"][i]
    recs = [dict(r, level=lvl) for r in _JOB["recs"]]
    st, _keys, boss_keys, flags = goal.fight_state(key, recs, _JOB["stock"], v, f["slug"], f["split"])
    return st, boss_keys, flags


def states(recs, five, stock):
    """[(state, enemy keys, AI flags)] of the five fights against this box."""
    _JOB.update(recs=recs, five=five, stock=stock)
    with plplan.fork_pool(min(len(five), os.cpu_count())) as pool:
        return pool.map(_state_job, range(len(five)), chunksize=1)


def merged(fights, keys):
    """What each member's moves do to the enemies of all five fights, in
    plteam.matchups' form."""
    each = [plteam.matchups(st, keys, bk)[0] for st, bk, _f in fights]
    return {k: [x for m in each for x in m[k]] for k in each[0]}


def box(run, seed):
    """{"fights", "keys", "recs", ...}: the seed's box as the League meets it.
    A catch whose picks want a TM too few to go round comes a second time
    without it (plgoal3.with_spares)."""
    calc.remember()
    s = goal.setup(run, SLUGS[0], seed, spares=False)
    five = []
    for slug in SLUGS:
        f = next(x for x in goal.fights() if x["slug"] == slug)
        key, v, trainer = goal.met(f, s["whole"][0].species)
        five.append((f, key, v, goal.level(f, trainer)))
    recs = s["built"]["records"]
    fights = states(recs, five, s["stock"])
    keys = [f"p{i}" for i in range(len(recs))]
    every = [k for _st, bk, _f in fights for k in bk]
    more = goal.with_spares(fights[0][0], keys, every, recs, merged(fights, keys))
    if len(more) > len(recs):
        recs, keys = more, [f"p{i}" for i in range(len(more))]
        fights = states(recs, five, s["stock"])
    calc.remember(False)
    return dict(fights=fights, keys=keys, recs=recs, five=five, starter=s["whole"][0].species,
                refills={it: goal.copies(five[0][0]["split"]).get(it, 0) for it in REFILLS})


def screen(fights, keys):
    """(the screen's top sixes, the margin table over all five fights, each
    member's four moves)."""
    every = [k for _st, bk, _f in fights for k in bk]
    mine = merged(fights, keys)
    moves = {k: plteam.pick_moves(fights[0][0], k, every, mine) for k in keys}
    M = []
    for st, bk, _f in fights:
        one, theirs, speed = plteam.matchups(st, keys, bk)
        M.append(plteam.table(st, keys, bk, moves, one, theirs, speed, {k: st["moves"][k] for k in keys}))
    M = np.hstack(M)
    st = dict(fights[0][0], moves=dict(fights[0][0]["moves"], **moves))
    slots = plteam.Slots(st, keys, M)
    # Every six of eighty catches against thirty enemies is minutes of work,
    # so the sixes on paper come from the catches that do best over the five
    # fights and the best two against each enemy. The race can bring in any.
    U = slots.upper()
    C = np.clip(U, -3, 3)
    good = sorted(set(np.argsort(-C.sum(1))[:SCREENED].tolist()) | set(np.argsort(-C, axis=0)[:2].ravel().tolist()))
    tops = []
    for _s, six in sorted({slots.best([slots.slots[good[i]] for i in idx])
                           for _b, idx in plteam.score_sixes(U[good], keep=LISTED)}, reverse=True):
        if not plteam.overspent(st, [slots.cost[k] for k in six]) and all(len(set(six) - set(t)) >= 2 for t in tops):
            tops.append(six)
    return [list(six) for six in tops[:RACE["top"]]], slots, moves


# ---- a six ---------------------------------------------------------------------------------------------------

def can_have(st, k, status):
    """Whether this member can be given this status at all."""
    kinds = {t.title() for t in st["info"][k].get("types") or []}
    return not kinds & SPARED[status] and st["pokemon"][k]["ability"] not in ("Immunity", "Water Veil", "Natural Cure")


def first_status(st, k):
    want = GAINS.get(st["pokemon"][k]["ability"])
    return want if want and can_have(st, k, want) else None


def make(team, moves):
    """The Six of these members with these moves, holding what the scorer's
    own rule hands out."""
    fights = tuple(pick.with_items(st, team, {k: moves[k] for k in team}) for st, _bk, _f in _JOB["fights"])
    return Six(tuple(team), fights, tuple(first_status(_JOB["fights"][0][0], k) for k in team), 0)


def too_many(six):
    """Whether this six needs more copies of a TM or a stone than the run
    has. A TM is spent once however many of the fights its move is used in."""
    st = _JOB["fights"][0][0]
    costs = []
    for i, k in enumerate(six.team):
        r = st["pokemon"][k]
        cost = collections.Counter(r.get("evolved_with") or ())
        cost.update(r["by_machine"][m] for m in {m for s in six.fights for m in s.moves[i]} if m in (r.get("by_machine") or {}))
        costs.append(cost)
    return plteam.overspent(st, costs) > 0


# ---- between the fights ----------------------------------------------------------------------------------------

def fresh(six):
    """What a six brings to Aaron's door: {"up", "status", "pp" (used so far),
    "eaten", "refills" left}."""
    return {"up": [True] * len(six.team), "status": list(six.status), "pp": [{} for _ in six.team], "eaten": 0,
            "refills": dict(_JOB["refills"]), "used": 0}


def between(carry, left, setup, gaps):
    """What it brings to the next door: `left` is each member's (HP, status,
    item, PP) as the fight ended, `setup` what it fought with, `gaps` how many
    times there are still to refill PP, this one among them."""
    out = dict(carry, up=[], status=[], pp=[], refills=dict(carry["refills"]))
    for was, held, (hp, status, item, pp) in zip(carry["status"], setup.held, left):
        out["up"].append(hp > 0)
        out["status"].append(was if status == was else None)     # one that was cured cannot be had again
        out["pp"].append(dict(pp))
        out["eaten"] += held == "Sitrus Berry" and not item
    full = lambda m: fs.move(m).pp
    low = lambda i: [m for m in setup.moves[i] if out["pp"][i].get(m, full(m)) < min(SHORT_OF, full(m))]
    mine = out["refills"]
    allowed = -(-sum(mine.values()) // max(1, gaps))
    for i in sorted((i for i, up in enumerate(out["up"]) if up), key=lambda i: -len(low(i))):
        while low(i) and allowed > 0:
            wide = len(low(i)) > 1
            it = next((it for it in sorted(REFILLS, key=lambda it: (REFILLS[it] > 1) != wide) if mine.get(it)), None)
            if it is None:
                break
            mine[it] -= 1
            allowed -= 1
            out["used"] += 1
            for m in low(i)[:REFILLS[it]]:
                out["pp"][i][m] = full(m) if "MAX" in it else min(full(m), out["pp"][i].get(m, 0) + 10)
    return out


def door(bases, setup, carry, st):
    """[(lead, the battle as it opens)] for each member able to lead: the
    fight's openings at full health (`bases`) with what the six carries in."""
    berries = st["item_stock"].get("Sitrus Berry", 0) - carry["eaten"]
    out = []
    for lead, base in enumerate(bases):
        if not carry["up"][lead]:
            continue
        b = plplan.clone(base)
        for m, up, status, pp in zip(b.p.mons, carry["up"], carry["status"], carry["pp"]):
            if not up:
                m.hp = 0
            m.status = status
            m.pp = {name: min(n, pp.get(name, n)) for name, n in m.pp.items()}
            if m.item == "Sitrus Berry":
                berries -= 1
                if berries < 0:
                    m.item = None
        out.append((lead, b))
        berries = st["item_stock"].get("Sitrus Berry", 0) - carry["eaten"]
    return out


def survivors(carry):
    return sum(1 << i for i, up in enumerate(carry["up"]) if up)


def arriving(six, mask):
    """A carry with only these members standing, all else as at the start."""
    return dict(fresh(six), up=[bool(mask >> i & 1) for i in range(len(six.team))])


# ---- one of the five -------------------------------------------------------------------------------------------

def worths(i, onward):
    """What the search is to make of this fight's endings (Search.result): a
    loss is worth less than any later one, a win what `onward` says of the
    survivors."""
    n = len(SLUGS)
    return {"lost": plfast.PROGRESS * i / n, "hurt": plfast.PROGRESS / n,
            "onward": [float(x) for x in onward[i]] if i < LAST else None}


def seated(i, six):
    """(this six's state in fight i, its openings, one for each lead)."""
    st, bk, flags = _JOB["fights"][i]
    s = pick.state(st, six.fights[i])
    plplan.reset()
    return s, [plfast.opening(s, six.team, bk, flags, lead) for lead in range(len(six.team))]


SHARED = {"weights": [], "hints": {}}


def table(i, six, player, onward):
    """(state, openings, a search that plays fight i as `player` learned to)."""
    s, bases = seated(i, six)
    search = pick.played_by(player, s, six.team, _JOB["fights"][i][1], bases[0])
    if player["weights"]:
        plfast.for_reading(search)
    for name, v in worths(i, onward).items():
        setattr(search, name, v)
    return s, bases, search


def fight(search, s, bases, six, i, carry, seed, looks, luck="real"):
    """(who led, plfast.play's result)."""
    doors = door(bases, six.fights[i], carry, s)
    at = plfast.best_lead(search, [b for _l, b in doors], LEAD_LOOKS) if len(doors) > 1 else 0
    return doors[at][0], plfast.read_one(search, doors[at][1], seed, looks, luck)


def runs(six, seeds, onward, players=None, looks=plfast.LOOKS, luck="real"):
    """[a whole run on each of these dice]: {"worth", "won", "deaths", "lead",
    "used" (Ethers and Elixirs), "fights" [{"won", "up" (who walked in),
    "lead", "faints", "turns"}]}. All the runs' fights with one trainer are
    played on one search, which learns as it goes."""
    carries, out = {x: fresh(six) for x in seeds}, {x: {"fights": []} for x in seeds}
    going = list(seeds)
    for i in range(len(SLUGS)):
        if not going:
            break
        s, bases, search = table(i, six, players[i] if players else SHARED, onward)
        on = []
        for x in going:
            carry = carries[x]
            lead, r = fight(search, s, bases, six, i, carry, x * 10 + i, looks, luck)
            out[x]["fights"].append({"won": r["won"], "up": survivors(carry), "lead": lead, "turns": r["turns"],
                                     "faints": r["faints"], "down": r["deaths"]})
            out[x].update(worth=r["worth"], won=r["won"] and i == LAST, deaths=r["deaths"], used=carry["used"],
                          lead=out[x]["fights"][0]["lead"])
            if r["won"]:
                carries[x] = between(carry, r["left"], six.fights[i], LAST - i)
                on.append(x)
        going = on
    return [out[x] for x in seeds]


# ---- what a set of survivors is worth ------------------------------------------------------------------------------

MASKS = range(1, 64)
SIZE = [bin(m).count("1") for m in range(64)]


def _odds_job(args):
    """The summed worth of fight i, and the fights played, for each set of
    members walking in."""
    i, six, player, onward, plan = args
    s, bases, search = table(i, six, player, onward)
    out = {}
    for mask, seeds in plan:
        rows = [fight(search, s, bases, six, i, arriving(six, mask), x, plfast.LOOKS)[1]["worth"] for x in seeds]
        out[mask] = (sum(rows), len(rows))
    return out


def smoothed(got, floor):
    """64 worths, one for each set of survivors, from {mask: (sum, fights)}.
    A few fights a set say little, so each set's own average is drawn towards
    what its members and their number say across all the sets."""
    masks = [m for m in got if got[m][1]]
    row = lambda m: [1.0, SIZE[m], SIZE[m] ** 2, SIZE[m] ** 3] + [float(m >> i & 1) for i in range(5)]
    X, y = np.array([row(m) for m in masks]), np.array([got[m][0] / got[m][1] for m in masks])
    w = np.sqrt([got[m][1] for m in masks])
    fit = np.linalg.lstsq(np.vstack([X * w[:, None], 0.3 * np.eye(X.shape[1])]),
                          np.concatenate([y * w, np.zeros(X.shape[1])]), rcond=None)[0]
    out = np.full(64, floor)
    for m in MASKS:
        total, n = got.get(m, (0.0, 0))
        out[m] = min(1.0, max(floor, (total + 16 * float(np.dot(row(m), fit))) / (n + 16)))
    # Nobody is worth less than nobody: a member more never lowers it.
    for m in sorted(MASKS, key=SIZE.__getitem__):
        out[m] = max([out[m]] + [out[m & ~(1 << i)] for i in range(6) if m >> i & 1 and m != 1 << i])
    return [float(x) for x in out]


def odds(pool, i, sixes, players, onwards, each):
    """For each six, what walking up to fight i with each set of survivors is
    worth: `each` is the fights played with up to two members down, with
    three, and with more."""
    jobs = []
    for n, (six, player, onward) in enumerate(zip(sixes, players, onwards)):
        todo = [(m, range(5_000_000 + 1000 * m, 5_000_000 + 1000 * m + each[max(0, min(2, 4 - SIZE[m]))])) for m in MASKS]
        todo = sorted((t for t in todo if len(t[1])), key=lambda t: -len(t[1]))
        lots = max(1, sum(len(d) for _m, d in todo) // 24)
        jobs += [(n, (i, six, player, onward, todo[a::lots])) for a in range(lots)]
    got = [{} for _ in sixes]
    for (n, _j), out in zip(jobs, pool.map(_odds_job, [j for _n, j in jobs], chunksize=1)):
        got[n].update(out)
    return [smoothed(g, plfast.PROGRESS * i / len(SLUGS)) for g in got]


def backwards(pool, sixes, players=None, each=ROUGH):
    """For each six, `onward`: [what beating fight i with each set of
    survivors is worth], from Cynthia back."""
    onwards = [[None] * LAST for _ in sixes]
    for i in range(LAST, 0, -1):
        got = odds(pool, i, sixes, [p[i] if p else SHARED for p in players or [None] * len(sixes)], onwards, each)
        for o, g in zip(onwards, got):
            o[i - 1] = g
    return onwards


# ---- 1. the race -------------------------------------------------------------------------------------------------------

def by_count():
    """What beating each fight is worth before a six has been read: a set
    amount less for each member lost on the way (DEAR)."""
    return [[max(0.0, 1.0 - DEAR * (6 - SIZE[m])) for m in range(64)] for _ in range(LAST)]


def _race_job(args):
    """Each of these dice is all five fights, each met with all six standing.
    Whole runs would say little here: with no practice nearly all of them end
    early, a good six's too. What five fights come to on average, each faint
    dear, ranks the sixes."""
    six, seeds, hints = args
    hints, rows = dict(hints), [[] for _ in seeds]
    for i in range(len(SLUGS)):
        s, bases, search = table(i, six, dict(SHARED, hints=hints.get(i, {})), by_count())
        for row, x in zip(rows, seeds):
            row.append(fight(search, s, bases, six, i, fresh(six), x * 10 + i, plfast.LOOKS))
        hints[i] = search.hints
    return [(float(np.mean([r["worth"] for _l, r in row])), all(r["won"] for _l, r in row),
             sum(r["deaths"] for _l, r in row), row[0][0]) for row in rows], hints


# ---- 2. the tuning -----------------------------------------------------------------------------------------------------

def _runs_job(args):
    return runs(*args)


def all_runs(pool, six, seeds, onward, players=None, looks=plfast.LOOKS, luck="real"):
    lots = [seeds[a:a + pick.BATCH] for a in range(0, len(seeds), pick.BATCH)]
    return [r for rows in pool.map(_runs_job, [(six, list(x), onward, players, looks, luck) for x in lots], chunksize=1)
            for r in rows]


def arrivals(rows):
    """[(how often fight i is reached, [who walked in])]."""
    out = []
    for i in range(len(SLUGS)):
        ups = [r["fights"][i]["up"] for r in rows if len(r["fights"]) > i]
        out.append((len(ups) / len(rows), ups or [63]))
    return out


def _fights_job(args):
    """[worth] of fight i for this six on these dice, each with who walks in."""
    i, six, onward, lots = args
    s, bases, search = table(i, six, SHARED, onward)
    return [fight(search, s, bases, six, i, arriving(six, mask), x, plfast.LOOKS)[1]["worth"] for x, mask in lots]


def compared(pool, now, options, onward, reach, dice, fights):
    """[(gain in worth over a whole run, its error)] of each option over the
    six as it stands: the fights it changes, played on the same dice from the
    same arrivals, each weighed by how often a run gets there."""
    changed = [[i for i in range(len(SLUGS)) if o.fights[i] != now.fights[i] or o.status != now.status] for o in options]
    lots = {i: [(dice + 1000 * i + n, reach[i][1][n % len(reach[i][1])]) for n in range(fights)] for i in range(len(SLUGS))}
    todo = [(-1, i) for i in sorted({i for c in changed for i in c})] + [(o, i) for o, c in enumerate(changed) for i in c]
    jobs = [(at, i, a) for at, i in todo for a in range(0, fights, 24)]
    got = collections.defaultdict(list)
    for (at, i, _a), rows in zip(jobs, pool.map(_fights_job, [
            (i, now if at < 0 else options[at], onward, lots[i][a:a + 24]) for at, i, a in jobs], chunksize=1)):
        got[at, i] += rows
    out = []
    for o, c in enumerate(changed):
        d = {i: np.array(got[o, i]) - np.array(got[-1, i]) for i in c}
        out.append((sum(reach[i][0] * float(x.mean()) for i, x in d.items()),
                    sum((reach[i][0] * float(x.std())) ** 2 / len(x) for i, x in d.items()) ** .5))
    return out


def _probe_job(args):
    """What other moves would be worth to each member at the positions it
    reaches in fight i. Without `names`, {member: {move: gain}} of every move
    it could know; with them ({member: moves}), {member: {set of four: gain}}."""
    i, six, onward, ups, seed, names = args
    s, bases = seated(i, six)
    bk, setup = _JOB["fights"][i][1], six.fights[i]
    features = plfast.RaceFeatures(s, six.team, bk)
    search = plfast.new_search(bases[0], features, plfast.SharedValue(features), seed=seed, keep=True, kind=pick._Prober)
    for name, v in worths(i, onward).items():
        setattr(search, name, v)
    for n in range(pick.PROBE_FIGHTS):
        doors = [b for _l, b in door(bases, setup, arriving(six, ups[n % len(ups)]), s)]
        lead = plfast.best_lead(search, doors, LEAD_LOOKS) if len(doors) > 1 else 0
        pick.probe_fight(search, doors[lead], 7000 + 100 * seed + n)
    counts, rng = pick.reached(search), random.Random(seed)
    idle = plteam.IDLE | plteam.idle_sports(s, bk)
    out = {}
    for j, (k, four) in enumerate(zip(six.team, setup.moves)):
        out[k] = {}
        if counts[j] < 4:
            continue
        which = rng.sample(range(counts[j]), min(counts[j], pick.POSITIONS))
        often = counts[j] / pick.PROBE_FIGHTS
        if names is None:
            others = [m for m in _JOB["pools"][k] if m not in idle and m not in four]
            gains = pick.first_tries(search, j, which[:36], others)
            out[k] = {m: often * g / min(36, len(which)) for m, g in zip(others, gains)}
        else:
            out[k] = {frozenset(c): g for g, c in pick._best_sets(search, j, which, often, list(four), names[k] + list(four),
                                                                  keep=None)}
    return out


def _with(six, member, moves, since=0):
    """The six with these moves on this member from fight `since` on."""
    return six._replace(fights=tuple(pick._swapped(s, member, moves) if i >= since else s for i, s in enumerate(six.fights)))


def move_changes(pool, six, onward, reach, seed):
    """[Six]: the changes of moves worth playing, the most promising first:
    for each member its best other sets, and its best single-use TM written
    over a move at one of the four doors."""
    ask = lambda names: pool.map(_probe_job, [(i, six, onward, reach[i][1], seed + i, names) for i in range(len(SLUGS))], chunksize=1)
    weigh = lambda got, k: {x: sum(reach[i][0] * g[k].get(x, 0.0) for i, g in enumerate(got)) for x in {x for g in got for x in g[k]}}
    first = ask(None)
    names = {}
    for k in six.team:
        w = weigh(first, k)
        names[k] = sorted(w, key=lambda m: -w[m])[:pick.SHORT]
    sets = ask(names)
    out, st = [], _JOB["fights"][0][0]
    for j, k in enumerate(six.team):
        tms, w = st["pokemon"][k].get("by_machine") or {}, weigh(sets, k)
        own = set(six.fights[0].moves[j])
        if any(set(s.moves[j]) != own for s in six.fights):
            continue                                 # it has had its turn
        found = []
        for four in sorted(w, key=lambda c: -w[c])[:60]:
            if set(four) != own:
                found.append((w[four], _with(six, j, tuple(four))))
        for since in range(1, len(SLUGS)):
            for m in tms:
                for lost in own:
                    four = frozenset(own - {lost} | {m})
                    g = sum(reach[i][0] * sets[i][k].get(four, 0.0) for i in range(since, len(SLUGS)))
                    if g > 0 and len(four) == 4:
                        found.append((g - 0.01, _with(six, j, tuple(four), since)))    # a TM kept is worth a little
        found = [x for x in sorted(found, key=lambda t: -t[0]) if not too_many(x[1])]
        out += found[:4]
    return [s for _g, s in sorted(out, key=lambda t: -t[0])[:OPTIONS]]


def item_changes(six, i):
    """Each other way to hand out the items in fight i, which the player may
    change between fights."""
    s = pick.state(_JOB["fights"][i][0], six.fights[i])
    return [six._replace(fights=six.fights[:i] + (c,) + six.fights[i + 1:]) for c in pick._item_changes(s, six.fights[i])]


def status_changes(six):
    """Walking in poisoned, burned or healthy, for each member that could gain
    from it: by its ability, or by knowing Facade."""
    st, out = _JOB["fights"][0][0], []
    for j, k in enumerate(six.team):
        if st["pokemon"][k]["ability"] not in GAINS and "Facade" not in six.fights[0].moves[j]:
            continue
        for want in (None, "psn", "brn"):
            if want != six.status[j] and (want is None or can_have(st, k, want)):
                out.append(six._replace(status=six.status[:j] + (want,) + six.status[j + 1:]))
    return out


def best_change(pool, now, options, onward, reach, dice):
    """[(gain, its error, option)] of the options that beat the six as it
    stands, best first; the fights that decide had no say in the short list."""
    options = [o for o in dict.fromkeys(options) if o != now]
    if not options:
        return []
    first = compared(pool, now, options, onward, reach, dice, SHORT)
    order = sorted(range(len(options)), key=lambda n: -first[n][0])[:FINALS]
    second = compared(pool, now, [options[n] for n in order], onward, reach, dice + 100_000, LONG)
    got = [(g, e, options[n]) for (g, e), n in zip(second, order)]
    return sorted((x for x in got if x[0] > pick.GAIN / 2 and x[0] > x[1]), key=lambda x: -x[0])


def tune(pool, six, seed, log):
    """(the six with its moves, items, TMs and statuses chosen by play, what
    changed), by the race's reckoning: every fight met with all six."""
    st = _JOB["fights"][0][0]
    name = lambda j: plteam.member_name(st["pokemon"][six.team[j]])
    changes = []

    def note(what, gain, err):
        changes.append({"change": what, "gain": round(gain, 3), "error": round(err, 3)})
        log(f"    {what}: +{gain:.3f} (error {err:.3f})")

    reach, onward = [(1.0, [63])] * len(SLUGS), by_count()
    for r in range(ROUNDS):
        before, dice = six, 10_000_000 * (seed + 1) + 1_000_000 * r
        for gain, err, new in best_change(pool, six, move_changes(pool, six, onward, reach, seed * 10 + r), onward, reach, dice):
            # Each change is one member's; a second member's goes in with the
            # first unless the two together play worse than the first.
            j = next(j for j in range(len(six.team)) if any(a.moves[j] != b.moves[j] for a, b in zip(new.fights, before.fights)))
            if any(a.moves[j] != b.moves[j] for a, b in zip(six.fights, before.fights)):
                continue
            both = six._replace(fights=tuple(pick._swapped(s, j, n.moves[j]) for s, n in zip(six.fights, new.fights)))
            if too_many(both) or (six != before and compared(pool, six, [both], onward, reach, dice + 200_000, LONG)[0][0] < 0):
                continue
            since = next(i for i, (a, b) in enumerate(zip(new.fights, before.fights)) if a.moves[j] != b.moves[j])
            note(f"{name(j)} takes {', '.join(new.fights[-1].moves[j])}"
                 + (f" from {SLUGS[since].title()} on, by TM" if since else ""), gain, err)
            six = both
        for gain, err, new in best_change(pool, six, status_changes(six), onward, reach, dice + 300_000)[:1]:
            j = next(j for j, (a, b) in enumerate(zip(new.status, six.status)) if a != b)
            note(f"{name(j)} walks in {({'psn': 'poisoned', 'brn': 'burned'}).get(new.status[j], 'healthy')}", gain, err)
            six = new
        for i in range(len(SLUGS)):
            for gain, err, new in best_change(pool, six, item_changes(six, i), onward, reach, dice + 400_000 + 10_000 * i)[:1]:
                note(f"against {SLUGS[i].title()}: " + ", ".join(
                    f"{name(j)} {b or 'nothing'}" for j, (a, b) in enumerate(zip(six.fights[i].held, new.fights[i].held)) if a != b),
                     gain, err)
                six = new
        if six == before:
            break
    return six, changes


# ---- 3 and 4. practice and the reading ------------------------------------------------------------------------------

def _practice_job(args):
    """One practice of fight i, from the door with every number of members,
    and how what it learned plays on dice kept for telling practices apart."""
    i, six, onward, ups, seed = args
    s, bases = seated(i, six)
    st, bk, flags = _JOB["fights"][i]
    kept = {}

    def mask(rng):
        if i == 0:
            return 63
        if rng.random() < 0.5:
            return rng.choice(ups)
        down = rng.choices(range(len(MISSING)), MISSING)[0]
        return 63 & ~sum(1 << j for j in rng.sample(range(6), down))

    def starts(rng):
        m = mask(rng)
        if m not in kept:                            # the engine keeps each battle it is handed
            kept[m] = [b for _l, b in door(bases, six.fights[i], arriving(six, m), s)]
        return kept[m]

    whole = door(bases, six.fights[i], fresh(six), s)[0][1]
    t = plfastlearn.practise(s, six.team, bk, flags, 0, seed=seed, start=whole, starts=starts, worth=worths(i, onward))
    rng, search = random.Random(77), t.fresh()
    for name, v in worths(i, onward).items():
        setattr(search, name, v)
    worth = []
    for n in range(PROOF):
        carry = arriving(six, mask(rng))
        worth.append(fight(search, s, bases, six, i, carry, pick.PROOF + n, plfast.LOOKS)[1]["worth"])
    return {"setup": six.fights[i], "weights": t.value.w, "hints": search.hints, "rounds": t.rounds,
            "seconds": round(t.seconds, 1), "worth": float(np.mean(worth))}


def practise(pool, sixes, reaches, log, practices=PRACTICES):
    """(each six's five players, each six's onward tables), from Cynthia back
    to Aaron."""
    players, onwards = [[None] * len(SLUGS) for _ in sixes], [[None] * LAST for _ in sixes]
    for i in range(LAST, -1, -1):
        t = time.time()
        jobs = [(n, (i, six, onwards[n], reaches[n][i][1], 1000 * n + p)) for n, six in enumerate(sixes) for p in range(practices)]
        got = collections.defaultdict(list)
        for (n, _j), r in zip(jobs, pool.map(_practice_job, [j for _n, j in jobs], chunksize=1)):
            got[n].append(r)
        for n in range(len(sixes)):
            players[n][i] = pick.joined(got[n])
        if i:
            for o, w in zip(onwards, odds(pool, i, sixes, [p[i] for p in players], onwards, FINE)):
                o[i - 1] = w
        log(f"  practised {SLUGS[i].title()} in {time.time() - t:.0f} s: worth "
            + "; ".join(", ".join(f"{r['worth']:.2f}" for r in got[n]) for n in range(len(sixes))))
    return players, onwards


def numbers(rows):
    """What a reading of whole runs comes to."""
    n = len(rows)
    out = pick.numbers(rows)
    out["difficulty"] = round(out["faints"] + 40 * (1 - out["won"]), 2)
    out["used"] = sum(r["used"] for r in rows) / n
    out["each"] = []
    for i, slug in enumerate(SLUGS):
        here = [r["fights"][i] for r in rows if len(r["fights"]) > i]
        if here:
            out["each"].append({
                "boss": slug, "reached": len(here) / n, "won": sum(f["won"] for f in here) / len(here),
                "lost_here": sum(not f["won"] for f in here) / n,
                "walked_in": sum(SIZE[f["up"]] for f in here) / len(here),
                "faints": sum(len(f["faints"]) for f in here) / len(here), "turns": sum(f["turns"] for f in here) / len(here),
                "leads": dict(collections.Counter(f["lead"] for f in here).most_common()),
                "fainted": dict(collections.Counter(a for f in here for a, _b in f["faints"]).most_common()),
                "faints_to": dict(collections.Counter(b for f in here for _a, b in f["faints"]).most_common())})
    return out


def read(run, seed, procs=None, log=print, out_dir=None, how=None):
    """The League on one box: its result.json."""
    from . import plengine
    how = how or {}
    out_dir = out_dir or goal.box_dir(run, "league", seed)
    path = os.path.join(out_dir, "result.json")
    if os.path.exists(path):
        with open(path) as fh:
            return json.load(fh)
    t0, took = time.time(), {}
    x = box("none", seed)
    fights, keys = x["fights"], x["keys"]
    pools = {k: list(fights[0][0]["moves"][k]) for k in keys}
    quick = plengine.start()                         # the screen scores its sixes in C too
    tops, slots, moves = screen(fights, keys)
    _JOB.update(fights=fights, keys=keys, pools=pools, refills=x["refills"])
    if quick:
        for st, _bk, _f in fights:
            plengine.prepare(st)
    st = fights[0][0]
    name = lambda k: plteam.member_name(st["pokemon"][k])
    took["box"] = time.time() - t0
    log(f"  the League, box {seed}: {len(keys)} members, screened in {took['box']:.0f} s; "
        f"{sum(x['refills'].values())} Ethers and Elixirs; fights are played in {'C' if quick else 'Python'}")
    t = time.time()
    with plplan.fork_pool(procs or plplan.pool_size()) as pool:
        raced = pick.race(st, tops, slots, moves, pool, seed, log, how.get("race", RACE), _race_job, lambda team: make(team, moves))
        took["race"] = time.time() - t
        t = time.time()
        sixes, notes = [], []
        for n, six in enumerate(raced[:how.get("sixes", SIXES)]):
            six, changes = tune(pool, six, n + 10 * seed, log)
            sixes.append(six)
            notes.append(changes)
        took["tuning"] = time.time() - t
        t = time.time()
        shared = backwards(pool, sixes)
        reaches = [arrivals(all_runs(pool, s, range(8_000_000, 8_000_096), o)) for s, o in zip(sixes, shared)]
        players, onwards = practise(pool, sixes, reaches, log, how.get("practices", PRACTICES))
        proof = [float(np.mean([r["worth"] for r in all_runs(pool, s, range(8_500_000, 8_500_192), o, p)]))
                 for s, o, p in zip(sixes, onwards, players)]
        took["practice"] = time.time() - t
        t = time.time()
        at = int(np.argmax(proof))
        six, player, onward = sixes[at], players[at], onwards[at]
        n, hard = how.get("runs", (RUNS, UNLUCKY))
        real = all_runs(pool, six, range(3_000_000, 3_000_000 + n), onward, player, plfast.READING["looks"])
        unlucky = all_runs(pool, six, range(4_000_000, 4_000_000 + hard), onward, player, plfast.READING["looks"], "unlucky")
        took["reading"] = time.time() - t
    os.makedirs(out_dir, exist_ok=True)
    for slug, p in zip(SLUGS, player):
        pick.save_player(os.path.join(out_dir, f"player-{slug}.npz"), p)
    r, u = numbers(real), numbers(unlucky)
    out = {"fight": NAME, "slug": "league", "seed": seed, "run": run, "how": goal.FAST, "starter": x["starter"],
           "winner": [name(k) for k in six.team], "winner_keys": list(six.team), "proof": proof,
           "moves": {name(k): [list(s.moves[j]) for s in six.fights] for j, k in enumerate(six.team)},
           "items": {name(k): [s.held[j] for s in six.fights] for j, k in enumerate(six.team)},
           "status": {name(k): s for k, s in zip(six.team, six.status) if s},
           "real": r, "unlucky": u, "tuned": notes[at], "onward": onward, "refills": x["refills"],
           "box": [f"{m['label']} ({m['area']})" for m in x["recs"]],
           "other_six": [[name(k) for k in s.team] for n, s in enumerate(sixes) if n != at],
           "runs": {"real": [(q["won"], q["deaths"], len(q["fights"]), round(q["worth"], 4)) for q in real],
                    "unlucky": [(q["won"], q["deaths"], len(q["fights"]), round(q["worth"], 4)) for q in unlucky]},
           "took": {k: round(v, 1) for k, v in took.items()}, "minutes": round((time.time() - t0) / 60, 1)}
    with open(path + ".part", "w") as fh:
        json.dump(out, fh, indent=1)
    os.replace(path + ".part", path)
    log(f"  the League, box {seed}: {r['won']:.0%} of runs beat all five, {r['faints']:.2f} faints a run, difficulty "
        f"{r['difficulty']}; very unlucky {u['won']:.0%}; {out['minutes']} minutes: " + ", ".join(out["winner"]))
    for e in r["each"]:
        log(f"    {e['boss'].title()}: walked up to with {e['walked_in']:.1f}, won {e['won']:.0%}, {e['faints']:.2f} faints, "
            f"{e['lost_here']:.0%} of runs end here")
    return out


def store(run, commit, path=pldifficulty.PATH):
    """The run's boxes together in the difficulty store's sections, beside the
    gauntlets': the five trainers, and one reading of the whole."""
    rs = []
    for seed in goal.SEEDS:
        at = os.path.join(goal.box_dir(run, "league", seed), "result.json")
        if os.path.exists(at):
            with open(at) as fh:
                rs.append(json.load(fh))
    if not rs:
        raise SystemExit(f"{run} has no reading of the League")
    kept = pldifficulty.load(path)
    kept.setdefault("sections", {})["league"] = {
        "label": NAME, "trainers": [goal.trainers_of(f)[0]["constant"] for f in goal.fights() if f["slug"] in SLUGS],
        "readings": [dict(goal.pool_side([r["real"] for r in rs]), label=NAME, team="oxide", trainer=None, stale=None,
                          unlucky=goal.pool_side([r["unlucky"] for r in rs]), date=datetime.date.today().isoformat(),
                          source=f"the League on {commit}: {len(rs)} rolled box{'es' if len(rs) > 1 else ''}, one six on "
                                 "each through all five, healed between them, the fallen left out")]}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(kept, fh, indent=1)
        fh.write("\n")
    wrong = pldifficulty.problems(kept)
    print(f"the League put in {path}; the store's problems: {wrong or 'none'}")
    return wrong


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--run", required=True)
    p.add_argument("--boxes", default=",".join(map(str, goal.SEEDS)), help="box seeds, comma-separated")
    p.add_argument("--procs", type=int)
    p.add_argument("--store", action="store_true", help="put a finished run in the difficulty store")
    p.add_argument("--commit", help="with --store: what the run read")
    a = p.parse_args(argv)
    if a.store:
        return 1 if store(a.run, a.commit) else 0
    for seed in map(int, a.boxes.split(",")):
        read(a.run, seed, a.procs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
