"""The fast search's player in a double battle: a trainer with two Pokemon out,
two trainers at once, or two trainers met beside a partner of the player's.

It is plfast's search, graph and practice, with the turn, the player's options
and the row of numbers a double battle needs. The battle itself is
fightsim.doubles_turn, so everything the game's trainers do in one, the
partner's AI included, is played as it is there.

What the player chooses each turn (options): for each of its own Pokemon out, a
move and the slot it is aimed at, or a switch. With two of its own out a choice
is a pair. Beside a partner it is one Pokemon's, and the partner's choice is the
AI's, drawn at its real odds and not known beforehand, like the trainers'.

What a fight is worth (Search.result): plfast's rule, counting the player's own
Pokemon. The partner's faints cost nothing by themselves, but the player loses
once its own are down, whatever the partner has left (fightsim.doubles_over).
"""
import random
import time

from . import plthreads  # noqa: F401  (one numpy thread per process, before numpy loads)
import numpy as np

from . import fightai, fightsim as fs, perfectline as pl, plfast, plfastlearn, plfastpick, plplan

PARTNER = 0.5        # what a partner's HP counts beside the player's, where no network judges


# ---- the player's options --------------------------------------------------------------------------

def _usable(b, me):
    """The moves this Pokemon can choose, plplan.options' rules."""
    out = []
    for mv in me.moves:
        if me.pp.get(mv.name, 1) <= 0 or (me.taunt and mv.cat == "Status") or fs.tormented_out(me, mv) \
                or fs.move_heal_blocked(me, mv) or fs.disabled_out(me, mv) or fs.vest_bars(me, mv) \
                or ((me.rare or b.gravity) and fs.move_barred(b, me, mv)):
            continue
        if (me.choice and mv.name != me.choice) or (me.encore is not None and mv.name != me.encore):
            continue
        out.append(mv)
    return out


def _aims(b, me, mv):
    """The Pokemon this move can be aimed at that it would do something to
    (plplan.would_fail), or [None] for a move that is not aimed."""
    foes = fs.foes_of(b, me)
    works = [f for f in foes if not plplan.would_fail(b, me, f, mv)]
    if mv.range in ("SINGLE_TARGET", "SINGLE_TARGET_ME_FIRST"):
        ally = fs.ally_of(b, me)
        if ally is not None and (mv.cat == "Status" or mv.effect == "HEAL_ALLY_OR_DAMAGE"):
            works = works + [ally]
        return works
    if mv.range in ("ALLY", "USER_OR_ALLY"):
        return [None] if mv.range == "USER_OR_ALLY" or fs.ally_of(b, me) is not None else []
    return [None] if works else []


def _own(b, me):
    """What one of the player's Pokemon out can do this turn: [("move",
    move, target) or ("switch", party index, None)]."""
    forced = fightai.forced_choice(me)
    if forced is not None:
        return [("move", forced[1], None)]
    out, saved = [], b.rng
    b.rng = saved or random.Random(0)
    try:
        usable = _usable(b, me)
        for mv in usable:
            for t in _aims(b, me, mv):
                out.append(("move", mv, t))
    finally:
        b.rng = saved
    if not out:
        foes = fs.foes_of(b, me)
        out.append(("move", usable[0] if usable else fs.move("Struggle"), foes[0] if foes else None))
    if not fs.trapped(b, me):
        out += [("switch", i, None) for i, m in enumerate(b.p.mons)
                if m.owner == "player" and m.hp > 0 and i not in (b.p.active, b.p.active2)]
    return out


def mine(b):
    """The player's own Pokemon standing on the field."""
    return [m for m in b.p.on_field() if m.owner == "player" and m.hp > 0]


def options(b):
    """The player's choices: one action for each of its Pokemon out, as a
    tuple, no Pokemon sent in twice. A target is written as its slot
    (fightsim.spot_of), so a choice reads the same on every copy of the
    position."""
    per = [[(kind, what, None if t is None else fs.spot_of(b, t)) for kind, what, t in _own(b, me)] for me in mine(b)]
    if len(per) == 1:
        return [(a,) for a in per[0]]
    return [(x, y) for x in per[0] for y in per[1] if not (x[0] == "switch" and y[0] == "switch" and x[1] == y[1])]


def acted(b, a):
    """The choice `a` as fightsim.doubles_turn takes it, on this battle."""
    return [(me, (kind, what, fs.in_spot(b, spot))) for me, (kind, what, spot) in zip(mine(b), a)]


def named(b, a):
    """A choice in words that hold for any position: what the hints go by."""
    return tuple([(kind, what.name if kind == "move" else what, spot) for kind, what, spot in a])


# ---- a position as numbers -------------------------------------------------------------------------

class PairFeatures:
    """plfast.Features for a double battle: every Pokemon's HP and status, who
    is out on each side, the four out with their stages and states, the
    sides, the field and the PP left."""

    def __init__(self, st, team, boss_keys):
        self.team, self.boss = list(team), list(boss_keys)

    def __call__(self, b, waiting=False):
        ours, theirs = b.p.mons, b.b.mons
        every = ours + theirs
        x = [m.hp / m.maxhp if m.hp > 0 else 0.0 for m in every]
        x += [1.0 if m.hp > 0 else 0.0 for m in every]
        n, f = len(ours), len(theirs)
        out, foe_out = [0.0] * n, [0.0] * f
        pair, foes = [0.0] * (len(self.team) * f), [0.0] * (f * f)
        up = [i for i in (b.p.active, b.p.active2) if i is not None and ours[i].hp > 0]
        foe_up = [i for i in (b.b.active, b.b.active2) if i is not None and theirs[i].hp > 0]
        for i in up:
            out[i] = 1.0
        for j in foe_up:
            foe_out[j] = 1.0
        for i in up:
            if ours[i].owner == "player":
                for j in foe_up:
                    pair[i * f + j] = 1.0
        if len(foe_up) == 2:
            foes[foe_up[0] * f + foe_up[1]] = 1.0
        x += out
        x += foe_out
        x += pair
        x += foes
        for m in every:
            x += [1.0 if m.status else 0.0, 1.0 if m.status in ("slp", "frz") else 0.0]
        for side in (b.p, b.b):
            for i in (side.active, side.active2):
                m = side.mons[i] if i is not None else None
                if m is None or m.hp <= 0:
                    x += [0.0] * 15
                    continue
                x += [m.stages[k] / 3.0 for k in plfast.STAGES]
                x += [1.0 if m.sub else 0.0, 1.0 if m.confused else 0.0, min(m.toxic or 0, 6) / 6.0,
                      1.0 if m.seeded else 0.0, 1.0 if m.yawn else 0.0, 1.0 if m.recharge else 0.0,
                      1.0 if m.choice else 0.0, 1.0 if m.taunt else 0.0, 1.0 if m.encore is not None else 0.0,
                      1.0 if m.item else 0.0]
        for side in (b.p, b.b):
            x += [1.0 if v else 0.0 for v in side.screens.values()]
            x += [min(3, int(v)) / 2.0 for v in side.hazards.values()]
            x += [1.0 if side.tailwind else 0.0, 1.0 if side.web else 0.0]
        x += [1.0 if b.weather == w else 0.0 for w in plfast.WEATHERS]
        x += [min(b.weather_turns or 0, 8) / 8.0, 1.0 if b.trick_room else 0.0, 1.0 if waiting else 0.0]
        for m in every:
            x.append(sum(m.pp.get(v.name, v.pp) for v in m.moves) / max(1, sum(v.pp for v in m.moves)))
        return x


# ---- the search ------------------------------------------------------------------------------------

def merge_key(b):
    """plplan.merge_key with what only a double battle has: who stands in the
    second slots, the slot a move that goes on is aimed at, and the one the
    last hit came from, which the switch rules read."""
    key = (plplan.merge_key(b), b.p.active2, b.b.active2)
    for m in b.p.on_field() + b.b.on_field():
        key += (m.aim if m.charging is not None or m.lock else None, m.last_hit_from if m.last_hit_by is not None else None)
    return key


class PairSearch(plfast.Search):
    """plfast.Search over a double battle's positions."""

    def result(self, b):
        ours = [m for m in b.p.mons if m.owner == "player"]
        if all(m.hp <= 0 for m in ours):
            return self.lost + self.hurt * (1 - plplan.foe_left(b))
        return 1.0 - plfast.FAINT * sum(1 for m in ours if m.hp <= 0)

    def judge(self, x, b):
        if self.value is not None:
            return self.value.one(x)
        ours = sum(m.hp / m.maxhp * (1.0 if m.owner == "player" else PARTNER) for m in b.p.mons if m.hp > 0)
        theirs = sum(m.hp / m.maxhp for m in b.b.mons if m.hp > 0)
        return 0.15 + 0.7 * ours / (ours + theirs + 1e-9)

    def key(self, b, waiting):
        k = (merge_key(b), waiting)
        return hash(plfast.marshal.dumps(k, 2)) if self.keep else k

    def open(self, nd):
        b = self.position(nd)
        nd.acts = ([("rep", i) for i, m in enumerate(b.p.mons)
                    if m.owner == "player" and m.hp > 0 and i not in (b.p.active, b.p.active2)] if nd.waiting
                   else options(b))
        k = len(nd.acts)
        nd.tried, nd.q, nd.out = [0] * k, [0.0] * k, [[] for _ in range(k)]
        nd.order, nd.prior, nd.keys = list(range(k)), [0.0] * k, None
        if k <= 2:
            return
        foes = tuple([i if i is not None and b.b.mons[i].hp > 0 else None for i in (b.b.active, b.b.active2)])
        out = -1 if nd.waiting else b.p.active
        nd.keys = [(out, foes, a if nd.waiting else named(b, a)) for a in nd.acts]
        for i, key in enumerate(nd.keys):
            h = self.hints.get(key)
            if h:
                nd.prior[i] = h[0] * h[1] / (h[1] + 4.0)
        nd.order.sort(key=lambda i: -nd.prior[i] - 0.004 * self.rng.random())

    def draw(self, nd, i):
        c, waiting = self.outcome(nd, i)
        if not waiting and fs.doubles_over(c):
            return self.result(c), False
        return self.get(c, waiting, self.position(nd))

    def outcome(self, nd, i):
        c = plplan.clone(self.position(nd))
        self.turns += 1
        c.dice, c.rng = pl.RunDice(self.rng, luck="real"), self.rng
        waiting = turn(c, nd.acts[i])
        c.dice = c.rng = None
        return c, waiting


def turn(b, a):
    """Play the player's choice, a turn's or a replacement, in place, at the
    battle's own dice. Whether it now waits for the player's pick of a
    replacement."""
    if a[0] == "rep":
        waiting = fs.doubles_refill(b, pick=a[1], ask=True)
    else:
        fs.doubles_ready(b)
        b.down = fs.fallen(b)
        waiting = fs.doubles_turn(b, acted(b, a) + fs.doubles_foes(b)) and fs.doubles_refill(b, ask=True)
    if not waiting:
        fs.next_turn(b, b.down)
    return waiting


# ---- the fight and the box -------------------------------------------------------------------------

def prepared(slug, run):
    """(the prepared state, the box's keys) of a double fight on the scorer's
    made-up box of this run (plgoal3.roll). Beside a partner whose team goes
    by the player's starter, it is the one that box's starter meets."""
    from . import calc, data, plgoal3, plscore       # the readings' own modules, which read this package's others
    f = next(x for x in plgoal3.all_rows() if x["slug"] == slug)
    whole, ts = plgoal3.roll(f["split"], run), plgoal3.trainers_of(f)
    story = next((x for x in data.fights()["fights"] if x["key"] == f["story"]), {})
    known = data.oxide_trainers()
    partners = [dict(known[p], tr_id=p) for p in story.get("partner_ids", []) if p in known]
    slot = plscore.SLOT_STARTER.get(plscore.STARTER_VARIANT.get(whole[0].species))
    partner = [p for p in partners if plscore.slot_starter(p) == slot] or partners[:1]
    level = plgoal3.level(f, ts[0]) if len(ts) == 1 else min(plgoal3.ace(ts), plgoal3.pool.caps()[f["split"]])
    box = plgoal3.box(plgoal3.cut(whole, f), f, level, run, {}, holds=False)["records"]
    ids = [t["tr_id"] for t in ts]
    stock = plgoal3.with_copies(plgoal3.run_items(f["split"]), f["split"])

    def state(box):
        st = fs.prepare(f["split"], [plscore.with_genders(t) for t in ts], calc.fight_weather(ids),
                        fs.trick_room_for([t["constant"] for t in ts], story.get("trick_room")), cap=level,
                        given_side=box, partners=[p["party"] for p in partner], doubles=True,
                        terrain=calc.fight_terrain(ids), fog=calc.fight_fog(ids))
        st["battle"] = "tag" if len(ts) > 1 else "doubles"
        st["group_flags"] = [t["ai"] for t in ts]
        st["partner_flags"] = partner[0]["ai"] if partner else 0
        st["item_stock"], st["copies"] = stock, plgoal3.box_copies(box, f["split"])
        return st, [f"p{i}" for i in range(len(box))]
    # Each member that wants a TM too few to go round comes a second time
    # without it, as in a single fight's box.
    st, keys = state(box)
    return state(plgoal3.with_spares(st, keys, enemies(st), box))


def enemies(st):
    """Every trainer's Pokemon, in one list, as the screen of sixes takes them."""
    return [k for party in st["bosses"] for k in party]


# ---- a real fight ----------------------------------------------------------------------------------

def leads(st, team):
    """Who can lead, each as the places in the six that start on the field:
    one beside a partner, a pair where the player fills both slots."""
    n = len(team)
    if st.get("partners"):
        return [(i,) for i in range(n)]
    return [(i, j) for i in range(n) for j in range(n) if i < j] or [(0,)]


def opening(st, team, lead=(0,)):
    """The battle before its first turn, led by the members in these places
    of the six (leads)."""
    b = fs.doubles_battle(st, team, st["bosses"], random.Random(0), st["group_flags"],
                          partner_keys=st["partners"][0] if st.get("partners") else (),
                          partner_flags=st.get("partner_flags", 0), trick_room=st["trick_room"])
    b.p.active = lead[0]
    if len(lead) > 1:
        b.p.active2 = lead[1]
    b.dice = pl.RunDice(b.rng, luck="real")
    fs.open_battle(b)
    b.dice = b.rng = None
    b.luck_spent = 0.0
    return b


def play(search, start, seed, looks=plfast.LOOKS, luck="real", wander=0.0):
    """One fight on its own dice, the search choosing: plfast.play's result,
    its "deaths" the player's own Pokemon, with "foes" the trainers' left."""
    rng = random.Random(seed)
    b = plplan.clone(start)
    b.dice, b.rng = pl.RunDice(rng, luck=luck), rng
    visited, at, line, waiting = [], [], [], False
    luck_ = 0.0
    while b.turn < plfast.TURN_CAP and (waiting or not fs.doubles_over(b)):
        if len(search.nodes) > plfast.CROWDED and not search.keep:
            search.forget()
        nd, i = search.think(b, waiting, looks)
        if wander and len(nd.acts) > 1 and search.rng.random() < wander:
            w = [n + 0.1 for n in nd.tried]
            i = search.rng.choices(range(len(w)), w)[0]
        visited.append((nd, i))
        at.append((b.turn, luck_))
        a = nd.acts[i]
        line.append((b.turn, a if waiting else named(b, a)))
        # What the option is worth before the dice; what they gave over that
        # is luck, which practice takes out (plfast.play).
        got = [search.draw(nd, i)[0] for _ in range(search.extra)] if search.extra else nd.out[i]
        due = sum(o.v0 if isinstance(o, plfast.Node) else o for o in got) / len(got) if got else None
        waiting = turn(b, a)
        if due is not None:
            over = not waiting and fs.doubles_over(b)
            luck_ += (search.result(b) if over else
                      search.judge(np.array(search.features(b, waiting), np.float32), b)) - due
    lost = sum(1 for m in b.p.mons if m.owner == "player" and m.hp <= 0)
    alive = any(m.owner == "player" and m.hp > 0 for m in b.p.mons)
    won = alive and not b.b.alive()
    return {"won": bool(won), "deaths": lost, "turns": b.turn,
            "worth": search.result(b) if won or not alive else search.lost + search.hurt * plfast.STALLED / plfast.PROGRESS,
            "visited": visited, "at": at, "luck": luck_, "line": line,
            "foes": sum(1 for m in b.b.mons if m.hp > 0)}


@plfast.in_c
def read_one(search, start, seed, looks=plfast.LOOKS, luck="real"):
    """A fight's numbers alone: (won, the player's own faints, turns, the
    trainers' Pokemon left)."""
    p = play(search, start, seed, looks, luck)
    return p["won"], p["deaths"], p["turns"], p["foes"]


def simple(start, seed, luck="real"):
    """The same fight in the hands of fightsim's simple player, which takes
    the best hit each turn and never switches: read_one's answer."""
    rng = random.Random(seed)
    b = plplan.clone(start)
    b.dice, b.rng = pl.RunDice(rng, luck=luck), rng
    while b.turn < plfast.TURN_CAP and not fs.doubles_over(b):
        fs.doubles_ready(b)
        b.down = fs.fallen(b)
        acts = [(m, ("move", fs.move("Struggle"), None) if fs.struggles(b, m) else fs.player_choice_doubles(b, m))
                for m in mine(b)]
        if fs.doubles_turn(b, acts + fs.doubles_foes(b)):
            fs.doubles_refill(b)
            fs.next_turn(b, b.down)
    ours = [m for m in b.p.mons if m.owner == "player"]
    lost = sum(1 for m in ours if m.hp <= 0)
    return lost < len(ours) and not b.b.alive(), lost, b.turn, sum(1 for m in b.b.mons if m.hp > 0)


# ---- practice --------------------------------------------------------------------------------------

def scatter(start, rng, foes):
    """plfastlearn.scatter for a double battle: a made-up later position,
    `foes` enemies left in all, some of the player's and its partner's, and
    each slot filled from its own party where that has anyone left."""
    b = plplan.clone(start)
    ours = [i for i, m in enumerate(b.p.mons) if m.owner == "player"]
    others = [i for i, m in enumerate(b.p.mons) if m.owner != "player"]
    stay = rng.sample(ours, rng.randint(1, len(ours)))
    if others:
        stay = stay + rng.sample(others, rng.randint(0, len(others)))
    for side, keep in ((b.p, stay), (b.b, rng.sample(range(len(b.b.mons)), foes))):
        for i, m in enumerate(side.mons):
            if i not in keep:
                m.hp = 0
            elif rng.random() < 0.6:
                m.hp = max(1, int(m.maxhp * rng.uniform(0.1, 1.0)))
        first, second = side.active, side.active2
        for slot in (0, 1):
            was = first if slot == 0 else second
            if was is None:
                continue
            can = [i for i in keep if side.mons[i].owner == side.mons[was].owner
                   and not (slot == 1 and i == side.active)]
            if can and slot == 0:
                side.active = rng.choice(can)
            elif can:
                side.active2 = rng.choice(can)
            elif slot == 1 and side.active2 == side.active:
                side.active2 = first         # the one left has moved to the first slot
    b.turn = 1 + rng.randrange(20)
    b.dice = b.rng = None
    return b


@plfast.in_c
def endgame(search, start, rng, foes):
    """Look from a made-up position as a decision in a fight does."""
    nd, _new = search.get(scatter(start, rng, foes), False)
    for _ in range(plfast.LOOKS):
        search.sim(nd)


@plfast.in_c
def lesson(search, start, seed):
    """plfastlearn.lesson: one practice fight."""
    p = play(search, start, seed, wander=plfastlearn.WANDER)
    ends = plfastlearn.luck_free(p)
    plfastlearn.feed(p, ends)
    return (p["won"], [search.row(nd) for nd, _i in p["visited"]],
            [plfastlearn.ENDING_SHARE * z + (1 - plfastlearn.ENDING_SHARE) * nd.v for (nd, _i), z in zip(p["visited"], ends)])


def new_search(st, team, start, **how):
    """A search for this six over the prepared double fight."""
    return plfast.new_search(start, PairFeatures(st, team, st["bosses"]), kind=PairSearch, **how)


def practise(st, team, lead, seed=0, rounds=plfastlearn.ROUNDS, fights=plfastlearn.FIGHTS,
             endgames=plfastlearn.ENDGAMES, log=None):
    """plfastlearn.practise in a double battle: a Trained player for this six
    led by `lead`."""
    t0 = time.process_time()
    start = opening(st, team, lead)
    rng = random.Random(seed)
    s = new_search(st, team, start, seed=seed + 1, keep=True, extra=plfastlearn.EXTRA)
    lessons = plfastlearn.Lessons(s, seed)
    for foes in range(1, len(start.b.mons) + 1):
        for _ in range(endgames):
            endgame(s, start, rng, foes)
            s.pack()
        lessons.teach(12 if foes < 3 else 6, plfastlearn.RATE[0])
    out, played = plfastlearn.Trained(s, None), 0
    for r in range(rounds):
        won = 0
        for _ in range(fights):
            w, rows, ends = lesson(s, start, 10 ** 6 + seed * 10 ** 5 + played)
            played += 1
            won += w
            lessons.rows += rows
            lessons.worth += ends
            s.pack()
        a, z = plfastlearn.RATE
        err = lessons.teach(6, a * (z / a) ** (r / max(1, rounds - 1)))
        out.rounds.append(won / fights)
        if log:
            log(f"  practice round {r + 1}: {won} of {fights} won, {s.size()} positions, error {err:.3f}, "
                f"{time.process_time() - t0:.0f} s")
    out.value, out.seconds = lessons.value, time.process_time() - t0
    s.extra = 0
    return out


# ---- picking a six ---------------------------------------------------------------------------------

@plfast.in_c
def race_fight(search, starts, seed, looks, fight_looks):
    """(worth, won, faints, lead) of one fight led by whoever looks best
    (plfast.race_fight)."""
    lead = plfast._lead(search, starts, looks)
    p = play(search, starts[lead], seed, fight_looks)
    return p["worth"], p["won"], p["deaths"], lead


_JOB = {}


def _race_job(args):
    """plfastpick._race_job for a double battle: no network knows doubles
    before it has practised, so a race's fights are judged by the HP left."""
    setup, seeds, hints = args
    plplan.reset()
    s = plfastpick.state(_JOB["st"], setup)
    starts = [opening(s, setup.team, lead) for lead in leads(s, setup.team)]
    search = new_search(s, setup.team, starts[0], seed=1, hints=hints)
    return [race_fight(search, starts, seed, plfastpick.LEAD_LOOKS, _JOB["looks"]) for seed in seeds], search.hints


def _practice_job(args):
    """One practice of a six: its network's weights and hints."""
    setup, seed, how = args
    plplan.reset()
    s = plfastpick.state(_JOB["st"], setup)
    t = practise(s, setup.team, leads(s, setup.team)[setup.lead], seed, **how)
    return {"w": t.value.w, "hints": t.search.hints, "rounds": t.rounds, "seconds": t.seconds}


def _read_job(args):
    """[read_one's answer] of a six on these dice, by its practised network
    or, with none, by the HP left; "simple" is fightsim's simple player."""
    setup, player, seeds, looks = args
    plplan.reset()
    s = plfastpick.state(_JOB["st"], setup)
    start = opening(s, setup.team, leads(s, setup.team)[setup.lead])
    if player == "simple":
        return [simple(start, seed) for seed in seeds]
    value = None
    if player:
        value = plfast.OwnValue(len(player["w"][0]))
        value.w = player["w"]
    search = new_search(s, setup.team, start, value=value, hints=dict(player["hints"]) if player else None, seed=1)
    return [read_one(search, start, seed, looks) for seed in seeds]
