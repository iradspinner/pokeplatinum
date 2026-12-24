"""The tuning: a six's moves and lead chosen by playing them (Ian,
2026-12-23, his go on "Planning count and better picking").

The screen fixes four moves for each member from expected damage alone,
before a fight is played, and the planner picks its lead by one look ahead.
Ian's own sixes showed what both miss: played from his leads, they won 19
of 24 fights with his moves and 10 of 24 with the screen's
(/mnt/project-files/reports/ian-vs-scorer). No rule about healing or
priority is written down here. A move earns its place by what it does in
positions the six really reaches:

1. Trials. The six plays some fights as it stands. At decisions drawn from
   them, every move of the member's whole pool is put beside its four and
   weighed by the planner's own play-outs, cheaply first, and the closest
   again twice more, on two separate sets of dice.
2. Sets. Of the moves tried, each member takes the four whose best option,
   averaged over its positions, is worth most, within the TM copies the run
   has (plteam.overspent). One set of dice picks the option and the other
   says what it is worth, since the best of many rough numbers is mostly
   the luckiest: read off one set, the trials filled Saturn 2's six with
   Flatter, Swagger and Whirlpool, and it won 49 of 120 against 61 with the
   moves it had. For the same reason a new four picked on half the fights
   must be worth more on the other half, by GAIN_Z standard errors.
3. The check. The new sets play the same fresh fights as the old ones and
   are kept only where they score better by more than the tolerance
   (plteam.WIN_TOL), so a lucky trial changes nothing.
4. Leads. Each member leads a few fights, the best a few more, all on the
   same fights. The planner's own lead gives way only to a clearly better one.

The result goes in st["tuned"][six], which plteam's fights read.
"""
import collections
import itertools
import random

from . import plthreads  # noqa: F401  (one numpy thread per process, before numpy loads)
import numpy as np

from . import fightsim as fs, plplan, plteam

TRIAL_FIGHTS = 12       # fights the positions are drawn from
PER_MEMBER = 4          # positions a fight gives each member at most
FIRST, SECOND = 8, 32   # play-outs an option gets in the first pass, then on each set of dice
GAIN_Z = 2.0            # standard errors a new four must gain, on fights that had no say in it
CLOSE = 6               # moves a position weighs again
CHECK_FIGHTS = 16       # fights the new sets and the old ones share
LEAD_FIGHTS = (4, 8)    # fights for every lead, then for its own and the best two others
LEAD_GAIN = 0.1         # what another lead must score above the six's own (Tally.score)

_JOB = {}


def candidates(st, k, boss_keys, mine):
    """The moves of member k's pool worth a trial beside its four: all but
    the idle ones (plteam.IDLE), its attacks that do nothing here, and an
    attack another of the same type and class matches or beats on every
    enemy, where neither has a second effect or priority."""
    idle = plteam.IDLE | plteam.idle_sports(st, boss_keys)
    four = list(st["moves"][k])
    pool_ = [n for n in (st.get("pools") or {}).get(k, four) if n not in idle and n not in four]
    plain = lambda n: fs.move(n).effect == "HIT" and not fs.move(n).pri
    out = []
    for n in pool_:
        mv = fs.move(n)
        if not mv.damaging():
            out.append(n)
            continue
        row = mine.get((k, n)) or []
        if not any(x > 0.01 for x in row):
            continue
        if plain(n) and any(o != n and plain(o) and (k, o) in mine and fs.move(o).type == mv.type
                            and fs.move(o).cat == mv.cat and all(a >= b for a, b in zip(mine[(k, o)], row))
                            and (mine[(k, o)] != row or o < n) for o in pool_ + four):
            continue
        out.append(n)
    return out


def beside(b, name):
    """A copy of the battle in which the active member also has this move."""
    c = plplan.clone(b)
    me = c.p.cur()
    mv = fs.move(name)
    me.moves = list(me.moves) + [mv]
    me.pp = dict(me.pp, **{name: mv.pp})
    return c


def weigh(b, name, key, budget):
    """What the option called `name` is worth at b, or None where it cannot
    be used or would do nothing."""
    act = next((a for a in plplan.options(b) if plplan._name(a, b) == name), None)
    if act is None:
        return None
    return plplan.Planner(0, budget=budget).weigh(b, [act], key)[0][0]


def trial(b, extra, key):
    """{option: (its worth on one set of dice, its worth on another)} at one
    position: the options the member has, and each of `extra` put beside its
    four. The closest after a cheap first pass are weighed on both sets; one
    left out of that is worth no more than the least of those."""
    own = [plplan._name(a, b) for a in plplan.options(b)]
    at = {n: b for n in own}
    at.update({n: beside(b, n) for n in extra})
    got = {n: weigh(c, n, key, FIRST) for n, c in at.items()}
    got = {n: v for n, v in got.items() if v is not None}
    close = sorted(got, key=lambda n: -got[n])[:CLOSE]
    sides = [{n: weigh(at[n], n, plplan._mix(key, side), SECOND) for n in close} for side in ("one", "two")]
    low = [min(d.values()) for d in sides]
    return {n: tuple(d.get(n, min(v, f)) for d, f in zip(sides, low)) for n, v in got.items()}


def _trial_job(seed):
    """One fight of the six as it stands, and the trials at its positions:
    [(member key, {option: worth})]."""
    j = _JOB
    st, lead = plteam.tuned(j["st"], j["team"])
    if lead is None:
        lead = j["lead"]
    seen = []
    plplan.play(st, list(j["team"]), j["boss_keys"], j["flags"], lead, seed, j["cfg"], seen=seen)
    rng = random.Random(seed)
    by = collections.defaultdict(list)
    for b in seen:
        if len(plplan.options(b)) > 1:
            by[b.p.cur().key].append(b)
    out = []
    for k, bs in by.items():
        for b in rng.sample(bs, min(PER_MEMBER, len(bs))):
            out.append((k, trial(b, j["extra"][k], plplan._mix(seed, "trial", b.turn))))
    return out


def worths(rows, four):
    """At each of a member's positions, what its best option is worth with
    these moves and its switches: chosen on one set of dice, valued on the
    other, both ways round."""
    out = []
    for r in rows:
        opts = [v for n, v in r.items() if n in four or n.startswith("switch to ")] or [min(r.values())]
        out.append((max(opts, key=lambda v: v[0])[1] + max(opts, key=lambda v: v[1])[0]) / 2)
    return np.array(out)


def top_four(rows, four, names, allowed):
    """The four of these moves worth most over the positions: every four of
    the dozen that add most one at a time."""
    add = sorted((n for n in names if n not in four), key=lambda n: -worths(rows, set(four) | {n}).mean())
    short = list(four) + add[:12 - len(four)]
    top, pick = worths(rows, set(four)).mean(), list(four)
    for c in itertools.combinations(short, min(4, len(short))):
        if any(fs.move(n).damaging() for n in c) and allowed(list(c)):
            w = worths(rows, set(c)).mean()
            if w > top + 1e-9:
                top, pick = w, list(c)
    return pick


def best_four(rows, fights, four, names, allowed):
    """(the best four of these moves over the member's positions, how much
    more they are worth than `four`). The gain is read on fights that had no
    say in the choice: the fours picked on the even fights are valued on the
    odd ones and the other way round, and the four picked on all of them is
    taken only where that gain stands GAIN_Z standard errors clear."""
    gains = []
    for side in (0, 1):
        chose = [r for r, f in zip(rows, fights) if f % 2 == side]
        judge = [r for r, f in zip(rows, fights) if f % 2 != side]
        if not chose or not judge:
            return list(four), 0.0
        pick = top_four(chose, four, names, allowed)
        gains.extend(worths(judge, set(pick)) - worths(judge, set(four)))
    g = np.array(gains)
    if g.mean() <= GAIN_Z * g.std(ddof=1) / len(g) ** 0.5 + 1e-9:
        return list(four), 0.0
    return top_four(rows, four, names, allowed), float(g.mean())


def sets(st, team, boss_keys, flags, cfg, lead, procs=None, seed=5, log=print, mine=None):
    """One round of trials: {member: its new four}, the members that change
    only, most gained first."""
    now, _lead = plteam.tuned(st, team)
    mine = mine or plteam.matchups(dict(now, moves=dict(now["moves"], **{k: st["pools"][k] for k in team})),
                                   list(team), boss_keys)[0]
    extra = {k: candidates(now, k, boss_keys, mine) for k in team}
    _JOB.update(st=st, team=tuple(team), boss_keys=boss_keys, flags=flags, cfg=cfg, lead=lead, extra=extra)
    rows, fights = collections.defaultdict(list), collections.defaultdict(list)
    with plplan.fork_pool(procs or plplan.pool_size()) as pool_:
        for i, got in enumerate(pool_.imap(_trial_job, [seed * 1000 + i for i in range(TRIAL_FIGHTS)], chunksize=1)):
            for k, r in got:
                rows[k].append(r)
                fights[k].append(i)
    chosen, gain = {k: list(now["moves"][k]) for k in team}, {}

    def fits(k):
        def allowed(four):
            trial_st = plteam.with_moves(now, dict(chosen, **{k: four}))
            return not plteam.overspent(trial_st, [plteam.spends(trial_st, m) for m in team])
        return allowed
    for k in sorted(rows, key=lambda k: -len(rows[k])):
        four, g = best_four(rows[k], fights[k], chosen[k], extra[k], fits(k))
        if g > 0:
            chosen[k], gain[k] = four, g
    names = lambda k: plteam.member_name(st["pokemon"][k])
    for k in sorted(gain, key=lambda k: -gain[k]):
        log(f"    {names(k)}: {', '.join(now['moves'][k])} becomes {', '.join(chosen[k])} "
            f"(+{gain[k]:.2f} a turn over {len(rows[k])} positions)")
    return {k: chosen[k] for k in sorted(gain, key=lambda k: -gain[k])}


def put(st, team, moves=None, lead=None):
    """The state with this six's tuning written in, all six members' moves
    with it, so that a later change to the state's own moves cannot leak
    into the readings. It is a new state, as the workers' copies go by its
    identity."""
    t = dict(st.get("tuned") or {})
    old = t.get(tuple(team)) or {"moves": {k: list(st["moves"][k]) for k in team}, "lead": None}
    t[tuple(team)] = {"moves": dict(old["moves"], **(moves or {})), "lead": old["lead"] if lead is None else lead}
    return dict(st, tuned=t)


def played(st, team, boss_keys, flags, cfg, seeds, procs=None):
    """This six's tally over these fights at real odds."""
    return plteam.play_jobs(st, boss_keys, flags, [(tuple(team), s, cfg, "real", False) for s in seeds], procs)


def leads(st, team, boss_keys, flags, cfg, procs=None, seed=6, log=print):
    """(the lead that plays best, {lead: its numbers}): every member leads
    the same few fights, then the best two and the six's own lead the same
    few more. Its own lead, the planner's one look ahead unless a tuning set
    another, stays unless one scores LEAD_GAIN more: on seven bosses it was
    within a few fights of the best on most, and far off on Cyrus 1 (18 of
    60 won against 42)."""
    team = tuple(team)
    own = plteam.tuned(st, team)[1]
    if own is None:
        own = plplan.Planner(0, **cfg).lead(st, list(team), boss_keys, flags)[0]
    tallies, start = {i: plteam.Tally() for i in range(len(team))}, seed * 1_000_003
    left = list(tallies)
    for fights in LEAD_FIGHTS:
        for i in left:
            t = played(put(st, team, lead=i), team, boss_keys, flags, cfg, range(start, start + fights), procs)
            tallies[i].rows.setdefault(team, []).extend(t.rows[team])
        start += fights
        left = [own] + sorted((i for i in left if i != own), key=lambda i: -tallies[i].score(team))[:2]
    out = {plteam.member_name(st["pokemon"][k]): tallies[i].numbers(team) for i, k in enumerate(team)}
    log("    leads: " + ", ".join(f"{n} {v['won']:.0%} won and {v['faints']:.1f} faints on {v['fights']}"
                                  for n, v in out.items()))
    best = max(left[1:], key=lambda i: tallies[i].score(team), default=own)
    return best if tallies[best].score(team) > tallies[own].score(team) + LEAD_GAIN else own, out


def tune(st, team, boss_keys, flags, cfg, procs=None, rounds=2, seed=5, log=print):
    """(the state with this six's moves and lead tuned, a record of what was
    tried). The six leads with its best lead first, then its sets are tried
    from it; where they change, the leads are played once more."""
    team = tuple(team)
    name = lambda k: plteam.member_name(st["pokemon"][k])
    log(f"  tuning {', '.join(name(k) for k in team)}")
    lead, tried = leads(st, team, boss_keys, flags, cfg, procs, seed + 1, log)
    st = put(st, team, lead=lead)
    record = {"six": [name(k) for k in team], "leads": tried, "sets": []}
    changed = False
    for r in range(rounds):
        new = sets(st, team, boss_keys, flags, cfg, lead, procs, seed + 10 * r, log)
        if not new:
            break
        seeds = range((seed + 10 * r + 3) * 1_000_003, (seed + 10 * r + 3) * 1_000_003 + CHECK_FIGHTS)
        base = played(st, team, boss_keys, flags, cfg, seeds, procs)
        # Every change together, and the half that gained most alone.
        half = {k: new[k] for k in list(new)[:max(1, len(new) // 2)]}
        best, top = None, base.score(team) + plteam.WIN_TOL
        for change in ([new, half] if len(half) < len(new) else [new]):
            cand = put(st, team, moves=change)
            t = played(cand, team, boss_keys, flags, cfg, seeds, procs)
            record["sets"].append({"moves": {name(k): m for k, m in change.items()},
                                   "numbers": t.numbers(team), "before": base.numbers(team)})
            log(f"    {len(change)} changed: {t.numbers(team)['won']:.0%} won, {t.numbers(team)['faints']:.2f} faints, "
                f"against {base.numbers(team)['won']:.0%} and {base.numbers(team)['faints']:.2f}")
            if t.score(team) > top + 1e-9:
                best, top = cand, t.score(team)
        if best is None:
            break
        st, changed = best, True
    if changed:
        lead, tried = leads(st, team, boss_keys, flags, cfg, procs, seed + 2, log)
        st = put(st, team, lead=lead)
        record["leads_after"] = tried
    record.update(lead=name(team[lead]), moves={name(k): list(plteam.tuned(st, team)[0]["moves"][k]) for k in team})
    return st, record
