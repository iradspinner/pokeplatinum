"""The League read as one fight: one six through the Elite Four and Cynthia.

    PYTHONPATH=. python3 -m tools.oxide.balance.plleague --run NAME
        [--was RUN] [--start RUN,RUN] [--boxes 1,2,3] [--procs 12]
        [--store --commit COMMIT]

With --was, the sixes and players of an earlier run meet the League as the
game stands now (again), as plreread does for the bosses. With --start, a new
search starts from what earlier runs picked (earlier).

Ian's rule (2026-12-24): how hard the League is, is how hard it is to beat all
five with the same six. What a player may do between the fights is what the
six may do here (between):

- The living are healed whole. A fainted member stays fainted.
- PP comes back only from the Ethers and Elixirs the run has found. Leppa
  Berries are left out until berries are looked at (Ian, the same day).
- A held item that was used up or lost is back for the next fight, as in the
  game (RestoreSpentHeldItems). Until 2026-12-29 an eaten Sitrus Berry was gone.
- Held items and the lead may change, and a single-use TM may be spent to
  write over a move, which is then gone.
- A member may walk in already poisoned or burned, for Guts, Poison Heal and
  the like, and is then not cured.

How the fast search (plfast) comes to play five fights as one: winning a fight
is worth the odds of finishing the League with whoever is left standing
(Search.onward), so a faint in front of Aaron costs what it costs in front of
Cynthia. Those odds are found backwards. Cynthia is practised first, with some
members already down; how often her practised player wins with each set of
survivors is then what beating Lucian with them is worth, and so on to Aaron's
door. Before any of that is known, a member lost leaves KEEP of the odds.

The six is picked by all five fights together, first by an unpractised player
(race), then by one that has practised each fight with it (climb), because five
fights in a row ask more of a six than any player gets out of it at sight. Its
moves, items, TMs and statuses are picked by what they change in each of the
five (tune), and its number is read over whole runs. Each fight is met at its
ace's level, as its own reading meets it.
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
from .plgoal3 import is_use, use

NAME = "The League, all five with one six"
SLUGS = ("aaron", "bertha", "flint", "lucian", "cynthia")
LAST = len(SLUGS) - 1
RUNS, UNLUCKY = 300, 100             # whole runs a reading plays
RACE = dict(top=24, first=((3, 16), (8, 12)), new=((3, 12), (8, 8)), breed=24, generations=5,
            last=((32, 12),), keep=12, step=3)         # each "fight" of the race is all five
CLIMB = dict(generations=18, breed=400, new=10, keep=6, tries=3, tune=(5, 11))
KEEP = 0.6                           # what of the odds a member lost leaves, before they are read
LOSS = 0.06                          # the most the search makes of a lost fight, for the damage done
SCREENED = 28                        # catches the sixes on paper are drawn from, the best against each enemy added
LISTED = 4000                        # sixes on paper weighed with each catch at its best version
SIXES = 5                            # the climb's best, tuned and practised for the whole run
ROUNDS = 2                           # of tuning
ODDS = (32, 16, 4)                   # fights that say what a set of survivors is worth: with two down, three, more
SHORT, LONG = 24, 72                 # fights a change plays in each of the five, first and to decide
OPTIONS, FINALS = 14, 5              # changes a round plays, and how many of them go on
PRACTICES, PROOF = 8, 48
FIGHTS = 144                         # practice fights a round: a door met with members down is harder to learn than a
                                     # boss met fresh, which gets by on plfastlearn's 48
LOST = (0.7, 0.27, 0.03)             # practice at a later door: how often each door before it cost none, one or
                                     # two; the runs that can still finish are mostly those that lost few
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


def the_five(s):
    """[(fight, its team's key, variant, the box's level there)] for goal.setup's box."""
    five = []
    for slug in SLUGS:
        f = next(x for x in goal.fights() if x["slug"] == slug)
        key, v, trainer = goal.met(f, s["whole"][0].species)
        five.append((f, key, v, goal.level(f, trainer)))
    return five


def refills(five):
    """{Ether or Elixir: how many the run has found by the League}."""
    return {it: goal.copies(five[0][0]["split"]).get(it, 0) for it in REFILLS}


def box(run, seed):
    """{"fights", "keys", "recs", ...}: the seed's box as the League meets it.
    A catch whose picks want a TM too few to go round comes a second time
    without it (plgoal3.with_spares)."""
    calc.remember()
    s = goal.setup(run, SLUGS[0], seed, spares=False)
    five = the_five(s)
    recs = s["built"]["records"]
    fights = states(recs, five, s["stock"])
    keys = [f"p{i}" for i in range(len(recs))]
    every = [k for _st, bk, _f in fights for k in bk]
    more = goal.with_spares(fights[0][0], keys, every, recs, merged(fights, keys))
    if len(more) > len(recs):
        recs, keys = more, [f"p{i}" for i in range(len(more))]
        fights = states(recs, five, s["stock"])
    calc.remember(False)
    return dict(fights=fights, keys=keys, recs=recs, five=five, stock=s["stock"], starter=s["whole"][0].species,
                refills=refills(five))


def furnished(x, asked):
    """The box again as these members alone, each under a key of its own with
    each of its items: `asked` is plfastpick.wanted's [(key, item or None)]."""
    calc.remember()
    recs = [dict(x["recs"][x["keys"].index(k)], holds=it) for k, it in asked]
    fights, keys = states(recs, x["five"], x["stock"]), [f"p{i}" for i in range(len(recs))]
    calc.remember(False)
    for st, bk, _f in fights:
        pick.furnish(st, keys, asked, bk)
    return dict(x, fights=fights, keys=keys, recs=recs)


def moved_in(x, asked, six):
    """A Six of the box `asked` came from, in the box furnished for it."""
    fights = tuple(pick.moved_in(st, asked, x["keys"], s) for s, (st, _bk, _f) in zip(six.fights, x["fights"]))
    return six._replace(team=tuple(x["keys"][asked.index((k, None))] for k in six.team), fights=fights)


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


def proven(run, seed, x):
    """[{member: moves}] for each of the five: the six this box's own reading
    of that trainer picked, with the moves it was tuned to, where the run has
    one. Nobody knows an answer to Flint better than the six picked for him."""
    out = []
    for slug in SLUGS:
        at, found = os.path.join(goal.box_dir(run, slug, seed), "result.json"), {}
        if os.path.exists(at):
            with open(at, encoding="utf-8") as fh:
                r = json.load(fh)
            for u, four in zip(r["chosen"], r["setup"]["moves"]):
                same = [k for k, m in zip(x["keys"], x["recs"]) if is_use(m, u) and set(four) <= set(m["moves"])]
                if same:
                    found[same[0]] = tuple(four)
        out.append(found)
    return out


def earlier(runs, seed, x):
    """[Six]: what these runs picked on this box, just as it played, where the
    box still has every member with every move and the run every TM. One
    search does not always find a box's best six (box 2 read 33 percent, then
    14 without it), so a new one starts from what the ones before it found."""
    out = []
    for run in runs:
        at = os.path.join(goal.box_dir(run, "league", seed), "result.json")
        if not os.path.exists(at):
            continue
        with open(at, encoding="utf-8") as fh:
            old = json.load(fh)
        moves, held = list(old["moves"].values()), list(old["items"].values())
        found = [next((k for k, m in zip(x["keys"], x["recs"]) if is_use(m, u) and set(sum(fours, [])) <= set(m["moves"])), None)
                 for u, fours in zip(old["chosen"], moves)]
        if None in found or len(set(found)) < len(found):
            continue
        order = sorted(range(len(found)), key=lambda j: x["keys"].index(found[j]))
        team = tuple(found[j] for j in order)
        six = Six(team, tuple(pick.Setup(team, tuple(tuple(moves[j][i]) for j in order), tuple(held[j][i] for j in order), 0)
                              for i in range(len(SLUGS))), tuple(old["statuses"][j] for j in order), 0)
        if six not in out and not too_many(six):
            out.append(six)
    return out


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
    """Whether this six needs more copies of a TM, a stone or an Ability
    Capsule than the run has. A TM is spent once however many of the fights
    its move is used in."""
    st = _JOB["fights"][0][0]
    costs = []
    for i, k in enumerate(six.team):
        r = st["pokemon"][k]
        cost = collections.Counter([*(r.get("evolved_with") or ()), *(r.get("spends") or ())])
        cost.update(r["by_machine"][m] for m in {m for s in six.fights for m in s.moves[i]} if m in (r.get("by_machine") or {}))
        costs.append(cost)
    return plteam.overspent(st, costs) > 0


# ---- between the fights ----------------------------------------------------------------------------------------

def fresh(six):
    """What a six brings to Aaron's door: {"up", "status", "pp" (used so far),
    "refills" left}."""
    return {"up": [True] * len(six.team), "status": list(six.status), "pp": [{} for _ in six.team],
            "refills": dict(_JOB["refills"]), "used": 0}


def between(carry, left, setup, gaps):
    """What it brings to the next door: `left` is each member's (HP, status,
    item, PP) as the fight ended, `setup` what it fought with, `gaps` how many
    times there are still to refill PP, this one among them."""
    out = dict(carry, up=[], status=[], pp=[], refills=dict(carry["refills"]))
    for was, (hp, status, _item, pp) in zip(carry["status"], left):
        out["up"].append(hp > 0)
        out["status"].append(was if status == was else None)     # one that was cured cannot be had again
        out["pp"].append(dict(pp))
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


def door(bases, carry):
    """[(lead, the battle as it opens)] for each member able to lead: the
    fight's openings at full health (`bases`) with what the six carries in."""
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
        out.append((lead, b))
    return out


def survivors(carry):
    return sum(1 << i for i, up in enumerate(carry["up"]) if up)


def arriving(six, mask):
    """A carry with only these members standing, all else as at the start."""
    return dict(fresh(six), up=[bool(mask >> i & 1) for i in range(len(six.team))])


# ---- one of the five -------------------------------------------------------------------------------------------

def worths(i, onward):
    """What the search is to make of this fight's endings (Search.result): a
    loss next to nothing, a win by what `onward` says of the survivors. The
    odds of finishing with all six are stretched to 1, because the search is set
    for worths between 0 and 1. And where one member lost costs more than KEEP
    says, which it does at every door but the last, the odds are bent until it
    costs that much: they keep their order, but a player taught that three wins
    in four are worth nothing learns nothing from them."""
    if i == LAST:
        return {"lost": 0.0, "hurt": LOSS, "onward": None}
    top = max(onward[i])
    one_down = float(np.mean([onward[i][63 & ~(1 << j)] for j in range(6)])) / top
    bend = min(1.0, float(np.log(KEEP) / np.log(min(one_down, 0.999)))) if one_down > 0 else 1.0
    return {"lost": 0.0, "hurt": LOSS, "onward": [LOSS + (1 - LOSS) * (x / top) ** bend for x in onward[i]]}


def chance(i, r, onward):
    """The odds of finishing the League as this fight has left the six."""
    if not r["won"]:
        return 0.0
    return 1.0 if i == LAST else onward[i][sum(1 << j for j, (hp, *_rest) in enumerate(r["left"]) if hp > 0)]


def told(i, r):
    """What a fight by the unpractised player says of a six: the odds it leaves
    by the number standing, or a little for the damage done in a lost one."""
    return chance(i, r, by_count()) if r["won"] else r["worth"] * LOSS / plfast.PROGRESS


def seated(i, six):
    """(this six's state in fight i, its openings, one for each lead)."""
    st, bk, flags = _JOB["fights"][i]
    s = pick.state(st, six.fights[i])
    plplan.reset()
    return s, [plfast.opening(s, six.fights[i].team, bk, flags, lead) for lead in range(len(six.team))]


SHARED = {"weights": [], "hints": {}}


def table(i, six, player, onward):
    """(state, openings, a search that plays fight i as `player` learned to).
    The unpractised player's network was taught on single fights, so it plays
    this one as a single fight too: told that two faints leave a win worth a
    third, it stalls, since every position still looks better to it than the
    end does."""
    s, bases = seated(i, six)
    search = pick.played_by(player, s, six.fights[i].team, _JOB["fights"][i][1], bases[0])
    if player["weights"]:
        plfast.for_reading(search)
        for name, v in worths(i, onward).items():
            setattr(search, name, v)
    return s, bases, search


def fight(search, s, bases, six, i, carry, seed, looks, luck="real"):
    """(who led, plfast.play's result)."""
    doors = door(bases, carry)
    at = plfast.best_lead(search, [b for _l, b in doors], LEAD_LOOKS) if len(doors) > 1 else 0
    return doors[at][0], plfast.read_one(search, doors[at][1], seed, looks, luck)


def runs(six, seeds, onward, players=None, looks=plfast.LOOKS, luck="real"):
    """[a whole run on each of these dice]: {"worth" (the share of the five
    beaten), "won", "deaths", "lead",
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
            out[x].update(worth=(i + r["won"]) / len(SLUGS), won=r["won"] and i == LAST, deaths=r["deaths"], used=carry["used"],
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
    """The summed odds of finishing, and the fights played, for each set of
    members walking up to fight i."""
    i, six, player, onward, plan = args
    s, bases, search = table(i, six, player, onward)
    out = {}
    for mask, seeds in plan:
        rows = [chance(i, fight(search, s, bases, six, i, arriving(six, mask), x, plfast.LOOKS)[1], onward) for x in seeds]
        out[mask] = (sum(rows), len(rows))
    return out


def smoothed(got):
    """64 odds, one for each set of survivors, from {mask: (sum, fights)}. A
    few fights a set say little, so each set's own average is drawn towards
    what its members and their number say across all the sets."""
    masks = [m for m in got if got[m][1]]
    row = lambda m: [1.0, SIZE[m], SIZE[m] ** 2, SIZE[m] ** 3] + [float(m >> i & 1) for i in range(5)]
    X, y = np.array([row(m) for m in masks]), np.array([got[m][0] / got[m][1] for m in masks])
    w = np.sqrt([got[m][1] for m in masks])
    fit = np.linalg.lstsq(np.vstack([X * w[:, None], 0.3 * np.eye(X.shape[1])]),
                          np.concatenate([y * w, np.zeros(X.shape[1])]), rcond=None)[0]
    out = np.zeros(64)
    for m in MASKS:
        total, n = got.get(m, (0.0, 0))
        out[m] = min(1.0, max(1e-6, (total + 16 * float(np.dot(row(m), fit))) / (n + 16)))
    # A member more never lowers the odds: where chance says so, the two meet
    # half way.
    for _ in range(50):
        for m in MASKS:
            for i in range(6):
                less = m & ~(1 << i)
                if less and less != m and out[less] > out[m]:
                    out[less] = out[m] = (out[less] + out[m]) / 2
    return [float(x) for x in out]


def odds(pool, i, sixes, players, onwards, each=ODDS):
    """For each six, the odds of finishing from fight i's door with each set of
    survivors: `each` is the fights played with up to two members down, with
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
    return [smoothed(g) for g in got]


# ---- 1. the race -------------------------------------------------------------------------------------------------------

def by_count():
    """The odds before a six has been read: KEEP of them for each member lost
    on the way."""
    return [[KEEP ** (6 - SIZE[m]) if m else 0.0 for m in range(64)] for _ in range(LAST)]


def _race_job(args):
    """Each of these dice is all five fights, each met with all six standing.
    Whole runs would say little here: with no practice nearly all of them end
    early, a good six's too. What five fights come to on average, each member
    lost dear, ranks the sixes."""
    six, seeds, hints = args
    hints, rows = dict(hints), [[] for _ in seeds]
    for i in range(len(SLUGS)):
        s, bases, search = table(i, six, dict(SHARED, hints=hints.get(i, {})), None)
        for row, x in zip(rows, seeds):
            row.append(fight(search, s, bases, six, i, fresh(six), x * 10 + i, plfast.LOOKS))
        hints[i] = search.hints
    return [(float(np.mean([told(i, r) for i, (_l, r) in enumerate(row)])), all(r["won"] for _l, r in row),
             sum(r["deaths"] for _l, r in row), row[0][0]) for row in rows], hints


# ---- 2. the climb ------------------------------------------------------------------------------------------------------

def _trial_job(args):
    """One practice of fight i with all six standing: (the odds its player
    leaves them, how often each member fell)."""
    i, six, seed = args
    t, s, bases, search = _practised(i, six, by_count(), seed, lambda rng: 63)
    rows = [fight(search, s, bases, six, i, fresh(six), pick.PROOF + n, plfast.LOOKS)[1] for n in range(PROOF)]
    fell = collections.Counter(a for r in rows for a, _b in r["faints"])
    return float(np.mean([chance(i, r, by_count()) for r in rows])), fell


def member_worths(doors, rng, pull=3.0):
    """What the practised sixes say each member is worth: a function that
    draws one opinion of it, and returns how that opinion rates a six (its log
    odds of the whole League). A six's odds are put down to its members alone
    (ridge regression, `pull` towards the average). Each draw is one opinion
    the results leave open (Thompson sampling), so a member seen once or never
    is tried now and then, and one seen often is taken at its record."""
    members = {k: j for j, k in enumerate(sorted({k for team in doors for k in team}))}
    has = np.zeros((len(doors), len(members)))
    for row, team in zip(has, doors):
        row[[members[k] for k in team]] = 1
    logs = np.log(np.maximum(np.array(list(doors.values())), 0.02)).sum(1)
    apart, mean = has - has.mean(0), logs.mean()
    sure = np.linalg.inv(apart.T @ apart + pull * np.eye(len(members)))
    worth = sure @ (apart.T @ (logs - mean))
    spread = max(0.5, float(np.sqrt(np.sum((logs - mean - apart @ worth) ** 2) / max(len(doors) - 1, 1))))
    root = np.linalg.cholesky(sure) * spread

    def opinion(open_minded=True):
        drawn = worth + root @ rng.normal(size=len(worth)) if open_minded else worth
        usual, unseen = mean - has.mean(0) @ drawn, {}

        def of(k):
            if k in members:
                return drawn[members[k]]
            return unseen.setdefault(k, rng.normal(0, spread / pull ** 0.5) if open_minded else 0.0)
        return lambda team: float(usual + sum(of(k) for k in team))
    return opinion


def with_abilities_of(st, six, team, slot_of):
    """This six, each member that is also in `team` with the ability it has
    there: its own, or the one an Ability Capsule gave it."""
    swapped = lambda k: bool(st["pokemon"][k].get("swapped"))
    there = {slot_of[k]: swapped(k) for k in team}
    return tuple(k if there.get(slot_of[k], swapped(k)) == swapped(k) else plteam.twin(st, k) or k for k in six)


def climb(pool, sixes, slots, moves, known, seed, log, how=CLIMB, kept=None):
    """The sixes that do best once they have practised, best first. Each new
    one is a good one with a member changed: mostly the member that falls most,
    and mostly for a catch from the trainer's own six (`known`) or one that
    does well on paper, against the trainer the six does worst against. Which
    of them practise goes by how their members have done in other sixes. (What
    an unpractised player makes of a six said nothing about it: over 120 sixes
    on box 1 its ranking had a correlation of 0.00 with the odds after
    practice, where the members' record had 0.44.)

    One practice can fail outright (Cynthia once won 0 and 94 percent with one
    six) and another can be lucky, so the leaders practise again each time, up
    to `tries`, and a door counts at the average of its best two. After the generations in `tune` the leader's moves are
    tuned, and what its members learn, the sixes after it use. `kept` is
    given a record of every six that practised."""
    st, keys, rng, dice = _JOB["fights"][0][0], slots.keys, random.Random(seed), np.random.default_rng(seed)
    ends = np.cumsum([0] + [len(bk) for _st, bk, _f in _JOB["fights"]])
    margins = np.clip(slots.upper(), -3, 3)
    against = [[slots.slot_of[k] for k in had] * 2 + [slots.slots[j] for j in np.argsort(-margins[:, a:b].sum(1))[:12]]
               for had, a, b in zip(known, ends, ends[1:])]
    order = lambda team: tuple(sorted(team, key=keys.index))
    doors, fell, all_of, tried = {}, {}, {}, collections.Counter()   # by team: its odds at each door, who fell, the six
    every = {}                                       # and what each practice of it came to, door by door
    odds_of = lambda team: float(np.prod(np.maximum(doors[team], 0.005)))
    leaders = lambda: sorted(doors, key=odds_of, reverse=True)[:how["keep"]]
    over = lambda team: plteam.overspent(st, [slots.cost[k] for k in team])

    def trial(new, times=1):
        jobs = [(order(six.team), (i, six, 100 * seed + tried[order(six.team)] + n)) for six in new for n in range(times)
                for i in range(len(SLUGS))]
        for six in new:
            all_of[order(six.team)] = six
            tried[order(six.team)] += times
        for (team, (i, _six, _s)), (w, f) in zip(jobs, pool.map(_trial_job, [j for _t, j in jobs], chunksize=1)):
            had = every.setdefault(team, [[] for _ in SLUGS])
            had[i].append(w)
            doors[team] = [float(np.mean(sorted(ws)[-2:])) if ws else 0.0 for ws in had]
            fell.setdefault(team, collections.Counter()).update(f)

    def taught(team):
        """The leader with its moves tuned, if it does better so. The tuning
        can also turn a member's ability round by Ability Capsule, and the six
        then goes by another name, which may have practised before."""
        new, _changes = tune(pool, all_of[team], 50 + seed, log, rounds=1)
        name = order(new.team)
        was = {t: (doors.pop(t), all_of[t], every.pop(t)) for t in dict.fromkeys((team, name)) if t in doors}
        trial([new], max(2, tried[team]))
        if odds_of(name) < float(np.prod(np.maximum(was[team][0], 0.005))):
            del doors[name], all_of[name], every[name]
            for t, (at, six, kept_by) in was.items():
                doors[t], all_of[t], every[t] = at, six, kept_by
        else:
            moves.update({k: new.fights[-1].moves[j] for j, k in enumerate(new.team)})
            slots.st["moves"].update(moves)
            slots.cost.update({k: plteam.spends(slots.st, k) for k in new.team})

    def note(what):
        best = max(doors, key=odds_of)
        log(f"  {what}: {len(doors)} sixes practised, best {odds_of(best):.3f} ("
            + " ".join(f"{w:.2f}" for w in doors[best]) + "): " + ", ".join(plteam.member_name(st["pokemon"][k]) for k in best))

    trial(sixes)
    note("practised race")
    for g in range(how["generations"]):
        parents, new = leaders(), []
        for _ in range(how["breed"]):
            team = parents[min(int(rng.expovariate(0.7)), len(parents) - 1)]
            out = rng.choices(team, [1 + 4 * fell[team][st["pokemon"][k]["species"]] / PROOF / tried[team] for k in team])[0]
            worst = rng.choices(range(len(SLUGS)), [1.02 - w for w in doors[team]])[0]
            into = rng.choice(against[worst]) if rng.random() < 0.7 else rng.choice(slots.slots)
            rest = [slots.slot_of[k] for k in team if k != out]
            if into in rest or into == slots.slot_of[out]:
                continue
            six = slots.team(rest + [into])
            # What an ability does in play the paper hardly sees, so the
            # members that stay keep the one they play with.
            same = with_abilities_of(st, six, team, slots.slot_of)
            six = six if over(same) else same
            if order(six) not in doors and order(six) not in new and not over(six):
                new.append(order(six))
        opinion, picked = member_worths(doors, dice), []
        for _ in range(min(how["new"], len(new))):
            picked.append(max((t for t in new if t not in picked), key=opinion()))
        guess = opinion(open_minded=False)
        guessed = {t: guess(t) for t in picked}
        trial([make(t, moves) for t in picked])
        if kept is not None:
            kept.extend({"climb": g + 1, "team": [plteam.member_name(st["pokemon"][k]) for k in t],
                         "guess": round(guessed[t], 3), "odds": [round(w, 3) for w in doors[t]]} for t in picked)
        trial([all_of[t] for t in leaders() if tried[t] < how["tries"]])
        if g in how["tune"]:
            taught(leaders()[0])
        note(f"climb {g + 1}")
    return [all_of[t] for t in sorted(doors, key=odds_of, reverse=True)]


# ---- 3. the tuning -----------------------------------------------------------------------------------------------------

def _runs_job(args):
    return runs(*args)


def all_runs(pool, six, seeds, onward, players=None, looks=plfast.LOOKS, luck="real"):
    lots = [seeds[a:a + pick.BATCH] for a in range(0, len(seeds), pick.BATCH)]
    return [r for rows in pool.map(_runs_job, [(six, list(x), onward, players, looks, luck) for x in lots], chunksize=1)
            for r in rows]


def _fights_job(args):
    """[what fight i says of this six (told)] on these dice."""
    i, six, dice = args
    s, bases, search = table(i, six, SHARED, None)
    return [told(i, fight(search, s, bases, six, i, fresh(six), x, plfast.LOOKS)[1]) for x in dice]


def compared(pool, now, options, dice, fights):
    """[(gain in worth over the five fights, its error)] of each option over
    the six as it stands: the fights it changes, played on the same dice."""
    changed = [[i for i in range(len(SLUGS)) if o.fights[i] != now.fights[i] or o.status != now.status] for o in options]
    todo = [(-1, i) for i in sorted({i for c in changed for i in c})] + [(o, i) for o, c in enumerate(changed) for i in c]
    jobs = [(at, i, range(dice + 1000 * i + a, dice + 1000 * i + min(a + 24, fights))) for at, i in todo
            for a in range(0, fights, 24)]
    got = collections.defaultdict(list)
    for (at, i, _d), rows in zip(jobs, pool.map(_fights_job, [(i, now if at < 0 else options[at], d) for at, i, d in jobs], chunksize=1)):
        got[at, i] += rows
    out = []
    for o, c in enumerate(changed):
        d = [np.array(got[o, i]) - np.array(got[-1, i]) for i in c]
        out.append((sum(float(x.mean()) for x in d), sum(float(x.var()) / len(x) for x in d) ** .5))
    return out


def _probing(i, six, seed):
    """(this six's state in fight i, a search that can weigh a single turn of
    it, the battle as it opens with the lead the search likes best)."""
    s, bases = seated(i, six)
    features = plfast.RaceFeatures(s, six.fights[i].team, _JOB["fights"][i][1])
    search = plfast.new_search(bases[0], features, plfast.SharedValue(features), seed=seed, keep=True, kind=pick._Prober)

    def start():
        doors = [b for _l, b in door(bases, fresh(six))]
        return doors[plfast.best_lead(search, doors, LEAD_LOOKS) if len(doors) > 1 else 0]
    return s, search, start


def _walk_job(args):
    """plfastpick.item_walk's worths for fight i on each of these dice."""
    i, six, hands, dice = args
    _s, search, start = _probing(i, six, 1)
    return [pick.item_walk(search, start(), x, hands) for x in dice]


def _probe_job(args):
    """What other moves would be worth to each member at the positions it
    reaches in fight i. Without `names`, {member: {move: gain}} of every move
    it could know; with them ({member: moves}), {member: {set of four: gain}}."""
    i, six, seed, names = args
    s, search, start = _probing(i, six, seed)
    bk, setup = _JOB["fights"][i][1], six.fights[i]
    for n in range(pick.PROBE_FIGHTS):
        pick.probe_fight(search, start(), 7000 + 100 * seed + n)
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


def in_order(four, now):
    """A set of four as a tuple: the moves known now as they stand, the new
    ones after them by name. A set's own order changes from run to run, and
    the search breaks its ties by the order of the moves."""
    return tuple([m for m in now if m in four] + sorted(m for m in four if m not in now))


def move_changes(pool, six, seed):
    """[Six]: the changes of moves worth playing, the most promising first:
    for each member its best other sets, and its best single-use TM written
    over a move at one of the four doors."""
    ask = lambda names: pool.map(_probe_job, [(i, six, seed + i, names) for i in range(len(SLUGS))], chunksize=1)
    weigh = lambda got, k: {x: sum(g[k].get(x, 0.0) for g in got) for x in dict.fromkeys(x for g in got for x in g[k])}
    first = ask(None)
    names = {}
    for k in six.team:
        w = weigh(first, k)
        names[k] = sorted(w, key=lambda m: -w[m])[:pick.SHORT]
    sets = ask(names)
    out, st = [], _JOB["fights"][0][0]
    for j, k in enumerate(six.team):
        tms, w = st["pokemon"][k].get("by_machine") or {}, weigh(sets, k)
        known = six.fights[0].moves[j]
        own = set(known)
        if any(set(s.moves[j]) != own for s in six.fights):
            continue                                 # it has had its turn
        found = []
        for four in sorted(w, key=lambda c: -w[c])[:60]:
            if set(four) != own:
                found.append((w[four], _with(six, j, in_order(four, known))))
        for since in range(1, len(SLUGS)):
            for m in tms:
                for lost in known:
                    four = frozenset(own - {lost} | {m})
                    g = sum(sets[i][k].get(four, 0.0) for i in range(since, len(SLUGS)))
                    if g > 0 and len(four) == 4:
                        found.append((g - 0.01, _with(six, j, in_order(four, known), since)))    # a TM kept is worth a little
        found = [x for x in sorted(found, key=lambda t: -t[0]) if not too_many(x[1])]
        out += found[:4]
    return [s for _g, s in sorted(out, key=lambda t: -t[0])[:OPTIONS]]


def new_items(pool, six, i, dice):
    """(what the six would gain with its items handed out anew for fight i,
    the six with them): the player may change them between fights."""
    s = pick.state(_JOB["fights"][i][0], six.fights[i])
    gain, new = pick.weigh_items(s, six.fights[i], lambda hands: pick.walks(pool, _walk_job, dice, i, six, hands))
    return gain, six._replace(fights=six.fights[:i] + (new,) + six.fights[i + 1:])


def ability_changes(six):
    """Each member with its other regular ability, where the run has an
    Ability Capsule left for it. One that gains from a status by it walks in
    with that status, and one that no longer does walks in healthy."""
    st, out = _JOB["fights"][0][0], []
    for j, k in enumerate(six.team):
        t = plteam.twin(st, k)
        if t:
            team = six.team[:j] + (t,) + six.team[j + 1:]
            keeps = six.status[j] if "Facade" in six.fights[0].moves[j] else None
            fights = [pick.wear(f, s._replace(team=team), s.held) for s, (f, _bk, _f) in zip(six.fights, _JOB["fights"])]
            if None in fights:
                continue
            new = six._replace(team=team, fights=tuple(fights),
                               status=six.status[:j] + (first_status(st, t) or keeps,) + six.status[j + 1:])
            if not too_many(new):
                out.append(new)
    return out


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


def best_change(pool, now, options, dice):
    """[(gain, its error, option)] of the options that beat the six as it
    stands, best first; the fights that decide had no say in the short list."""
    options = [o for o in dict.fromkeys(options) if o != now]
    if not options:
        return []
    first = compared(pool, now, options, dice, SHORT)
    order = sorted(range(len(options)), key=lambda n: -first[n][0])[:FINALS]
    second = compared(pool, now, [options[n] for n in order], dice + 100_000, LONG)
    got = [(g, e, options[n]) for (g, e), n in zip(second, order)]
    return sorted((x for x in got if x[0] > pick.GAIN / 2 and x[0] > x[1]), key=lambda x: -x[0])


def tune(pool, six, seed, log, rounds=ROUNDS):
    """(the six with its moves, items, TMs, abilities and statuses chosen by
    play, what changed), by the race's reckoning: every fight met with all
    six."""
    st = _JOB["fights"][0][0]
    name = lambda j: plteam.member_name(st["pokemon"][six.team[j]])
    changes = []

    def note(what, gain, err):
        changes.append({"change": what, "gain": round(gain, 3), "error": round(err, 3)})
        log(f"    {what}: +{gain:.3f} (error {err:.3f})")

    for r in range(rounds):
        before, dice = six, 10_000_000 * (seed + 1) + 1_000_000 * r
        for gain, err, new in best_change(pool, six, move_changes(pool, six, seed * 10 + r), dice):
            # Each change is one member's; a second member's goes in with the
            # first unless the two together play worse than the first.
            j = next(j for j in range(len(six.team)) if any(a.moves[j] != b.moves[j] for a, b in zip(new.fights, before.fights)))
            if any(a.moves[j] != b.moves[j] for a, b in zip(six.fights, before.fights)):
                continue
            both = six._replace(fights=tuple(pick._swapped(s, j, n.moves[j]) for s, n in zip(six.fights, new.fights)))
            if too_many(both) or (six != before and compared(pool, six, [both], dice + 200_000, LONG)[0][0] < 0):
                continue
            since = next(i for i, (a, b) in enumerate(zip(new.fights, before.fights)) if a.moves[j] != b.moves[j])
            note(f"{name(j)} takes {', '.join(new.fights[-1].moves[j])}"
                 + (f" from {SLUGS[since].title()} on, by TM" if since else ""), gain, err)
            six = both
        for gain, err, new in best_change(pool, six, ability_changes(six), dice + 700_000)[:1]:
            j = next(j for j, (a, b) in enumerate(zip(new.team, six.team)) if a != b)
            six = new
            note(f"{name(j)} has {st['pokemon'][six.team[j]]['ability']}", gain, err)
        for gain, err, new in best_change(pool, six, status_changes(six), dice + 300_000)[:1]:
            j = next(j for j, (a, b) in enumerate(zip(new.status, six.status)) if a != b)
            note(f"{name(j)} walks in {({'psn': 'poisoned', 'brn': 'burned'}).get(new.status[j], 'healthy')}", gain, err)
            six = new
        for i in range(len(SLUGS)):
            gain, new = new_items(pool, six, i, dice + 400_000 + 10_000 * i)
            played, err = compared(pool, six, [new], dice + 405_000 + 10_000 * i, LONG)[0] if new != six else (0.0, 0.0)
            if new != six and gain + played > 0:         # as plfastpick.tune
                note(f"against {SLUGS[i].title()}: " + ", ".join(
                    f"{name(j)} {b or 'nothing'}" for j, (a, b) in enumerate(zip(six.fights[i].held, new.fights[i].held)) if a != b),
                     (gain + played) / 2, err)
                six = new
        if six == before:
            break
    return six, changes


# ---- 4 and 5. practice and the reading ------------------------------------------------------------------------------

def standing(i, rng):
    """Who may be standing at fight i's door, for practice."""
    down = min(3, sum(rng.choices(range(len(LOST)), LOST)[0] for _ in range(i)))
    return 63 & ~sum(1 << j for j in rng.sample(range(6), down))


def _practised(i, six, onward, seed, who):
    """(the trained player, and `table`'s three with it playing) of one
    practice of fight i. `who` draws the members standing at the door."""
    s, bases = seated(i, six)
    _st, bk, flags = _JOB["fights"][i]
    kept = {}

    def starts(rng):
        m = who(rng)
        if m not in kept:                            # the engine keeps each battle it is handed
            kept[m] = [b for _l, b in door(bases, arriving(six, m))]
        return kept[m]

    whole = door(bases, fresh(six))[0][1]
    # The shared player has not been tried as a League fight's first teacher.
    t = plfastlearn.practise(s, six.fights[i].team, bk, flags, 0, seed=seed, start=whole, starts=starts, worth=worths(i, onward),
                             fights=FIGHTS, head_start=0)
    search = t.fresh()
    for name, v in worths(i, onward).items():
        setattr(search, name, v)
    return t, s, bases, search


def _practice_job(args):
    """One practice of fight i, some members already down, and how what it
    learned plays on dice kept for telling practices apart."""
    i, six, onward, seed = args
    t, s, bases, search = _practised(i, six, onward, seed, lambda rng: standing(i, rng))
    rng = random.Random(77)
    worth = [fight(search, s, bases, six, i, arriving(six, standing(i, rng)), pick.PROOF + n, plfast.LOOKS)[1]["worth"]
             for n in range(PROOF)]
    return {"setup": six.fights[i], "weights": t.value.w, "hints": search.hints, "rounds": t.rounds,
            "seconds": round(t.seconds, 1), "worth": float(np.mean(worth))}


def practise(pool, sixes, log, practices=PRACTICES, each=ODDS):
    """(each six's five players, each six's odds from each door on), from
    Cynthia back to Aaron."""
    players, onwards = [[None] * len(SLUGS) for _ in sixes], [[None] * LAST for _ in sixes]
    for i in range(LAST, -1, -1):
        t = time.time()
        jobs = [(n, (i, six, onwards[n], 1000 * n + p)) for n, six in enumerate(sixes) for p in range(practices)]
        got = collections.defaultdict(list)
        for (n, _j), r in zip(jobs, pool.map(_practice_job, [j for _n, j in jobs], chunksize=1)):
            got[n].append(r)
        for n in range(len(sixes)):
            players[n][i] = pick.joined(got[n])
        if i:
            for o, w in zip(onwards, odds(pool, i, sixes, [p[i] for p in players], onwards, each)):
                o[i - 1] = w
        log(f"  practised {SLUGS[i].title()} in {time.time() - t:.0f} s: worth "
            + "; ".join(", ".join(f"{r['worth']:.2f}" for r in got[n]) for n in range(len(sixes)))
            + ("; odds from this door with six, five ... standing: " + "; ".join(
                " ".join(f"{np.mean([o[i - 1][m] for m in MASKS if SIZE[m] == k]):.2f}" for k in range(6, 0, -1))
                for o in onwards) if i else ""))
    return players, onwards


def numbers(rows):
    """What a reading of whole runs comes to."""
    n = len(rows)
    out = pick.numbers(rows)
    out["difficulty"] = round(out["faints"] + 40 * (1 - out["won"]), 2)
    out["doors"] = sum(f["won"] for r in rows for f in r["fights"]) / n      # of the five, beaten in a run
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


def read(run, seed, procs=None, log=print, out_dir=None, how=None, runs=()):
    """The League on one box: its result.json. The sixes that earlier `runs`
    picked on it are climbed from, and play the whole League beside the new
    ones."""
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
    known = proven(run, seed, x)
    for had in known:
        moves.update(had)
        if len(had) == 6:
            tops.insert(0, list(had))
    slots.st["moves"].update(moves)
    slots.cost.update({k: plteam.spends(slots.st, k) for had in known for k in had})
    _JOB.update(fights=fights, keys=keys, pools=pools, refills=x["refills"])
    if quick:
        for st, _bk, _f in fights:
            plengine.prepare(st)
    before = earlier(runs, seed, x)
    for old in before:
        moves.update({k: old.fights[-1].moves[j] for j, k in enumerate(old.team)})
    slots.st["moves"].update(moves)
    slots.cost.update({k: plteam.spends(slots.st, k) for old in before for k in old.team})
    st = fights[0][0]
    name = lambda k: plteam.member_name(st["pokemon"][k])
    took["box"] = time.time() - t0
    log(f"  the League, box {seed}: {len(keys)} members, screened in {took['box']:.0f} s; "
        f"{sum(x['refills'].values())} Ethers and Elixirs; {sum(map(bool, known))} of the five have a six of their own; "
        f"{len(before)} sixes from earlier runs; "
        f"fights are played in {'C' if quick else 'Python'}")
    t = time.time()
    with plplan.fork_pool(procs or plplan.pool_size(), room=plplan.ROOM) as pool:
        raced = pick.race(st, tops, slots, moves, pool, seed, log, how.get("race", RACE), _race_job, lambda team: make(team, moves))
        took["race"] = time.time() - t
        t = time.time()
        own = [make(tuple(sorted(had, key=keys.index)), moves) for had in known if len(had) == 6]
        raced += [six for six in dict.fromkeys(own) if six.team not in {r.team for r in raced} and not too_many(six)]
        raced += [six for six in before if six.team not in {r.team for r in raced}]
        kept = []
        raced = climb(pool, raced, slots, moves, known, seed, log, how.get("climb", CLIMB), kept)
        took["climb"] = time.time() - t
    # The tuning may hand these sixes items that only damage rows can count.
    t, raced = time.time(), raced[:how.get("sixes", SIXES)]
    asked = pick.wanted([(st, bk) for st, bk, _f in fights], [six.team for six in raced + before])
    x = furnished(x, asked)
    raced, before = [moved_in(x, asked, six) for six in raced], [moved_in(x, asked, six) for six in before]
    fights, keys = x["fights"], x["keys"]
    st = fights[0][0]
    _JOB.update(fights=fights, keys=keys, pools={k: list(st["moves"][k]) for k in keys})
    if quick:
        for f, _bk, _f in fights:
            plengine.prepare(f)
    took["fitting"] = time.time() - t
    with plplan.fork_pool(procs or plplan.pool_size(), room=plplan.ROOM) as pool:
        t = time.time()
        sixes, notes = [], []
        for n, six in enumerate(raced):
            six, changes = tune(pool, six, n + 10 * seed, log)
            sixes.append(six)
            notes.append(changes)
        new = [six for six in before if six not in sixes]
        sixes, notes = sixes + new, notes + [[] for _ in new]
        took["tuning"] = time.time() - t
        t = time.time()
        players, onwards = practise(pool, sixes, log, how.get("practices", PRACTICES), how.get("odds", ODDS))
        proof = [float(np.mean([r["won"] + 0.05 * r["worth"] for r in all_runs(pool, s, range(8_500_000, 8_500_192), o, p)]))
                 for s, o, p in zip(sixes, onwards, players)]
        took["practice"] = time.time() - t
        t = time.time()
        at = int(np.argmax(proof))
        six, player, onward = sixes[at], players[at], onwards[at]
        n, hard = how.get("runs", (RUNS, UNLUCKY))
        real = all_runs(pool, six, range(3_000_000, 3_000_000 + n), onward, player, plfast.READING["looks"])
        unlucky = all_runs(pool, six, range(4_000_000, 4_000_000 + hard), onward, player, plfast.READING["looks"], "unlucky")
        took["reading"] = time.time() - t
    more = {"winner_keys": list(six.team), "proof": proof, "tuned": notes[at], "climbed": kept,
            "chosen": [use(x["recs"][keys.index(k)]) for k in six.team],
            "box": [f"{m['label']} ({m['area']})" for m in x["recs"]],
            "other_six": [[name(k) for k in s.team] for n, s in enumerate(sixes) if n != at]}
    return written(out_dir, six, player, onward, real, unlucky, took, t0, log, run=run, seed=seed, starter=x["starter"],
                   refills=x["refills"], how=goal.FAST, **more)


def as_run(r):
    """What is kept of a run, enough to tell whether a change reached it."""
    return [r["won"], r["deaths"], len(r["fights"]), round(r["worth"], 4)]


def written(out_dir, six, player, onward, real, unlucky, took, t0, log, **more):
    """The result.json of a reading, and its players beside it."""
    os.makedirs(out_dir, exist_ok=True)
    for slug, p in zip(SLUGS, player):
        pick.save_player(os.path.join(out_dir, f"player-{slug}.npz"), p)
    r, u = numbers(real), numbers(unlucky)
    st = _JOB["fights"][0][0]
    names = [plteam.member_name(st["pokemon"][k]) for k in six.team]
    out = {"fight": NAME, "slug": "league", "winner": names,
           "moves": {n: [list(s.moves[j]) for s in six.fights] for j, n in enumerate(names)},
           "items": {n: [s.held[j] for s in six.fights] for j, n in enumerate(names)},
           "status": {n: s for n, s in zip(names, six.status) if s}, "statuses": list(six.status),
           "real": r, "unlucky": u, "onward": onward,
           "runs": {"real": [as_run(q) for q in real], "unlucky": [as_run(q) for q in unlucky]},
           "took": {k: round(v, 1) for k, v in took.items()}, "minutes": round((time.time() - t0) / 60, 1), **more}
    path = os.path.join(out_dir, "result.json")
    with open(path + ".part", "w") as fh:
        json.dump(out, fh, indent=1)
    os.replace(path + ".part", path)
    log(f"  the League, box {out['seed']}: {r['won']:.0%} of runs beat all five, {r['doors']:.2f} of them on average, "
        f"{r['faints']:.2f} faints a run; very unlucky {u['won']:.0%}; {out['minutes']} minutes: " + ", ".join(names))
    for e in r["each"]:
        log(f"    {e['boss'].title()}: walked up to with {e['walked_in']:.1f}, won {e['won']:.0%}, {e['faints']:.2f} faints, "
            f"{e['lost_here']:.0%} of runs end here")
    return out


# ---- the League again after a change ----------------------------------------------------------------------------------

def six_now(old, records):
    """(records of the same six in the box as it is now, the Six, what it
    lost). A member that is gone means a new six has to be picked: None."""
    recs, lost = [], []
    for u in old["chosen"]:
        r = next((r for r in records if is_use(r, u)), None)
        if r is None:
            return None, None, [u["caught"]]
        recs.append(r)
    moves, held = list(old["moves"].values()), list(old["items"].values())
    fights = []
    for i in range(len(SLUGS)):
        kept = [tuple(m for m in four[i] if m in r["moves"]) for r, four in zip(recs, moves)]
        lost += [f"{n}'s {m}" for n, four, k in zip(old["winner"], moves, kept) for m in four[i] if m not in k]
        if not all(kept):
            return None, None, lost
        fights.append(pick.Setup(tuple(f"p{j}" for j in range(len(recs))), tuple(kept), tuple(h[i] for h in held), 0))
    return recs, Six(fights[0].team, tuple(fights), tuple(old["statuses"]), 0), sorted(set(lost))


def again(was, run, seed, procs=None, log=print):
    """The League on one box with the six and the players an earlier run left:
    the same runs if the change did not reach it, and otherwise a new reading
    by players that have practised it as it is now. The result, or None where
    the six is no longer to be had."""
    from . import plengine
    t0, there, took = time.time(), goal.box_dir(was, "league", seed), {}
    with open(os.path.join(there, "result.json"), encoding="utf-8") as fh:
        old = json.load(fh)
    s = goal.setup("none", SLUGS[0], seed, spares=False)
    recs, six, lost = six_now(old, s["built"]["records"])
    if six is None:
        log(f"  the League, box {seed}: {', '.join(lost)} gone from the box, so it wants a new six")
        return None
    five = the_five(s)
    asked = [(k, None) for k in six.team] + sorted({(k, it) for f in six.fights for k, it in zip(six.team, f.held)
                                                    if it in fs.PLAYER_ROW_ITEMS})
    x = furnished({"recs": [dict(r, moves=sorted({m for f in six.fights for m in f.moves[j]})) for j, r in enumerate(recs)],
                   "keys": list(six.team), "five": five, "stock": s["stock"]}, asked)
    six = moved_in(x, asked, six)
    _JOB.update(fights=x["fights"], keys=x["keys"], refills=refills(five))
    if plengine.start():
        for st, _bk, _f in x["fights"]:
            plengine.prepare(st)
    player = [dict(pick.load_player(os.path.join(there, f"player-{slug}.npz")), setup=f) for slug, f in zip(SLUGS, six.fights)]
    onward, looks = old["onward"], plfast.READING["looks"]
    n, hard = len(old["runs"]["real"]), len(old["runs"]["unlucky"])
    with plplan.fork_pool(procs or plplan.pool_size(), room=plplan.ROOM) as pool:
        def rows():
            return (all_runs(pool, six, range(3_000_000, 3_000_000 + n), onward, player, looks),
                    all_runs(pool, six, range(4_000_000, 4_000_000 + hard), onward, player, looks, "unlucky"))
        real, unlucky = rows()
        reached = [as_run(q) for q in real] != old["runs"]["real"] or [as_run(q) for q in unlucky] != old["runs"]["unlucky"]
        if reached:
            (player,), (onward,) = practise(pool, [six], log)
            real, unlucky = rows()
    return written(goal.box_dir(run, "league", seed), six, player, onward, real, unlucky, took, t0, log, run=run, seed=seed,
                   starter=s["whole"][0].species, refills=old["refills"], how="fast again", chosen=old["chosen"], was=was,
                   reached=reached, lost=lost, winner_keys=list(six.team),
                   before={k: old[k] for k in ("real", "unlucky")})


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
    p.add_argument("--was", help="an earlier run, whose sixes and players meet the League as it is now")
    p.add_argument("--start", default="", help="earlier runs whose sixes to start from, comma-separated")
    p.add_argument("--boxes", default=",".join(map(str, goal.SEEDS)), help="box seeds, comma-separated")
    p.add_argument("--procs", type=int)
    p.add_argument("--store", action="store_true", help="put a finished run in the difficulty store")
    p.add_argument("--commit", help="with --store: what the run read")
    a = p.parse_args(argv)
    if a.store:
        return 1 if store(a.run, a.commit) else 0
    for seed in map(int, a.boxes.split(",")):
        if a.was and not os.path.exists(os.path.join(goal.box_dir(a.was, "league", seed), "result.json")):
            print(f"  the League, box {seed}: {a.was} has no reading of it")
        elif a.was:
            got = again(a.was, a.run, seed, a.procs)
            if got:
                print(f"  the change {'reached' if got['reached'] else 'did not reach'} the League on box {seed}: "
                      f"{got['before']['real']['won']:.0%} of runs before, {got['real']['won']:.0%} now", flush=True)
        else:
            read(a.run, seed, a.procs, runs=[r for r in a.start.split(",") if r])
    return 0


if __name__ == "__main__":
    sys.exit(main())
