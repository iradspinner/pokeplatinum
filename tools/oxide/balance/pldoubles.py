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
import functools
import random
import time

from . import plthreads  # noqa: F401  (one numpy thread per process, before numpy loads)
import numpy as np

from . import fightai, fightsim as fs, perfectline as pl, plfast, plfastlearn, plfastpick, plplan, plteam

PARTNER = 0.5        # what a partner's HP counts beside the player's, where no network judges
RACE_LOOKS = 60      # looks a decision in the race, which has no network yet
TUNE_LOOKS = 24      # in the tuning, whose player has practised
READ_LOOKS = 160     # and in the reading, where a joined player gains from thinking longer
RACE = dict(top=20, first=((4, 12), (10, 8)), new=((4, 8), (10, 5)), breed=16, generations=8, learned=0.5,
            last=((40, 6),), keep=6, step=3)
TIMES = 3            # a double battle's fights spread wider, so a change is judged on more of them
SIXES = (4, 2)       # the race's best that practise and are tuned, round by round
CHECKED = 96         # new fights a tuned six has to win on, against the six it was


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
    second slots, their Wishes, where Leech Seed's sap goes, the slot a move that goes on is aimed at, and the one the
    last hit came from, which the switch rules read."""
    key = (plplan.merge_key(b), b.p.active2, b.b.active2, b.p.wish2, b.b.wish2)
    key += tuple([m.seeded_from for m in b.p.mons + b.b.mons if m.seeded])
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
    """(the prepared state, the box's keys, `again`) of a double fight on the
    scorer's made-up box of this run (plgoal3.roll). Beside a partner whose
    team goes by the player's starter, it is the one that box's starter meets.
    `again` prepares the fight anew for pairs of a member and an item, as
    plfastpick.fitted asks."""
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
    recs = plgoal3.with_spares(st, keys, enemies(st), box)
    st, keys = state(recs)

    def again(wants):
        new, there = state([dict(recs[keys.index(k)], holds=it) for k, it in wants])
        return new, there, enemies(new), None
    return st, keys, again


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
    visited, at, line, said, waiting = [], [], [], [], False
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
        said.append([b.turn, told(a)])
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
            "visited": visited, "at": at, "luck": luck_, "line": line, "told": said,
            "foes": sum(1 for m in b.b.mons if m.hp > 0)}


@plfast.in_c
def worth_one(search, start, seed, looks):
    """(worth, won, the player's own faints) of a fight."""
    p = play(search, start, seed, looks)
    return p["worth"], p["won"], p["deaths"]


@plfast.in_c
def read_one(search, start, seed, looks=plfast.LOOKS, luck="real"):
    """A fight's numbers alone: (won, the player's own faints, turns, the
    trainers' Pokemon left)."""
    p = play(search, start, seed, looks, luck)
    return p["won"], p["deaths"], p["turns"], p["foes"]


@plfast.in_c
def read_line(search, start, seed, looks=plfast.LOOKS):
    """read_one's answer with the player's choices, from which the fight can
    be played again on its own dice without the search (retold): for each, its
    turn and the choice (told)."""
    p = play(search, start, seed, looks)
    return p["won"], p["deaths"], p["turns"], p["foes"], p["told"]


def told(a):
    """A choice in plain values of its own. The option itself belongs to the
    search, which forgets it when it grows crowded."""
    if a[0] == "rep":
        return [["rep", a[1]]]
    return [[x[0], x[1].name if x[0] == "move" else x[1], x[2] and x[2][0], x[2] and x[2][1]] for x in a]


def retold(start, seed, line, look=None):
    """A read fight again, from its dice and the player's choices: the battle
    at its end. `look(b)` is called with the battle once its dice are in."""
    rng = random.Random(seed)
    b = plplan.clone(start)
    b.dice, b.rng = pl.RunDice(rng, luck="real"), rng
    if look:
        look(b)
    for _turn, a in line:
        turn(b, tuple(a[0]) if a[0][0] == "rep" else
             [(kind, fs.move(what) if kind == "move" else what, side and (side, slot)) for kind, what, side, slot in a])
    return b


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


def new_search(st, team, start, kind=PairSearch, **how):
    """A search for this six over the prepared double fight."""
    return plfast.new_search(start, PairFeatures(st, team, st["bosses"]), kind=kind, **how)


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
    """One practice of a six, as plfastpick.joined takes it: `fights` on dice
    kept for telling practices apart (plfastpick.PROOF) say what it is worth."""
    setup, seed, fights, how = args
    plplan.reset()
    s = plfastpick.state(_JOB["st"], setup)
    lead = leads(s, setup.team)[setup.lead]
    t = practise(s, setup.team, lead, seed, **how)
    out = {"setup": setup, "weights": t.value.w, "hints": t.search.hints, "rounds": t.rounds, "seconds": t.seconds}
    rows = _play_job((setup, range(plfastpick.PROOF, plfastpick.PROOF + fights)), out, plfast.LOOKS)
    return dict(out, worth=sum(r[0] for r in rows) / max(1, len(rows)))


def _searcher(setup, player, **how):
    """(the six's opening, a search with what a practised `player` learned; with
    none, it goes by the HP left)."""
    s = plfastpick.state(_JOB["st"], setup)
    start, value = opening(s, setup.team, leads(s, setup.team)[setup.lead]), None
    if player:
        value = plfast.OwnValue(len(player["weights"][0]))
        value.w = [np.asarray(w, np.float32) for w in player["weights"]]
    hints = {k: list(v) for k, v in player["hints"].items()} if player else None
    return start, new_search(s, setup.team, start, value=value, hints=hints, **how)


def _play_job(args, player=None, looks=TUNE_LOOKS):
    """[(worth, won, deaths)] of this six on these dice, in the hands of a
    practised player."""
    setup, seeds = args
    plplan.reset()
    start, search = _searcher(setup, player, seed=1)
    return [worth_one(search, start, seed, looks) for seed in seeds]


def _read_job(args):
    """[read_one's answer] of a six on these dice, by its practised player or,
    with none, by the HP left; "simple" is fightsim's simple player."""
    setup, player, seeds, looks = args
    plplan.reset()
    if player == "simple":
        s = plfastpick.state(_JOB["st"], setup)
        start = opening(s, setup.team, leads(s, setup.team)[setup.lead])
        return [simple(start, seed) for seed in seeds]
    start, search = _searcher(setup, player, seed=1)
    return [read_one(search, start, seed, looks) for seed in seeds]


# ---- choosing moves, items and the lead ------------------------------------------------------------

# What is no use whoever is out. plteam.IDLE also bars what only a double
# battle has a use for: Helping Hand, Follow Me and Ally Switch.
IDLE = plteam.IDLE - {"Helping Hand", "Follow Me", "Ally Switch"}


class PairProber(plfastpick._Prober, PairSearch):
    """plfastpick._Prober over a double battle's positions."""

    def status_move(self, nd, i, who):
        b = self.position(nd)
        for me, a in zip(mine(b), nd.acts[i]):
            if me is b.p.mons[who]:
                return a[0] == "move" and a[1].cat == "Status"
        return False

    def look(self, b, waiting):
        if not waiting and fs.doubles_over(b):
            return self.result(b)
        return self.judge(np.array(self.features(b, waiting), np.float32), b)


def _place(b, who):
    """Which of the player's own Pokemon out this member of the six is."""
    for n, me in enumerate(mine(b)):
        if me is b.p.mons[who]:
            return n
    return None


def _beside(b, who, name, base):
    """(a copy of the battle in which this member, out now, also knows this
    move, the choices that use it: one for each Pokemon it can be aimed at,
    with whoever stands beside it doing what it does in the choice `base`).
    No choices where it cannot be used or would do nothing."""
    c = plplan.clone(b)
    me, mv, at = c.p.mons[who], fs.move(name), _place(b, who)
    if all(m.name != name for m in me.moves):
        me.moves, me.pp = list(me.moves) + [mv], dict(me.pp, **{name: mv.pp})
    c.rng, acts = random.Random(0), []
    if any(m.name == name for m in _usable(c, me)):
        for t in _aims(c, me, mv):
            act = list(base)
            act[at] = ("move", mv, None if t is None else fs.spot_of(c, t))
            acts.append(tuple(act))
    c.rng = None
    return c, acts


def _best_act(nd):
    """The choice this position's looks went for."""
    best, at = -9.0, 0
    for i, (q, n) in enumerate(zip(nd.q, nd.tried)):
        if n and q > best:
            best, at = q, i
    return at


@plfast.in_c
def probe_fight(search, start, seed, looks):
    """plfastpick.probe_fight: one fight, noting the positions each of the
    player's Pokemon had a free choice at."""
    p = play(search, start, seed, looks)
    plfastlearn.feed(p, plfastlearn.luck_free(p))
    for nd, _i in p["visited"]:
        if nd.waiting:
            continue
        b = search.position(nd)
        for who, me in enumerate(b.p.mons):
            if _place(b, who) is not None and fightai.forced_choice(me) is None and me.choice is None and me.encore is None:
                search.reached[who].append(search.key(b, False))


@plfast.in_c
def item_walk(search, start, seed, hands, looks):
    """plfastpick.item_walk: each of the player's Pokemon that is out, or
    comes in, plays that turn once more with each item it has not used up."""
    p = play(search, start, seed, looks)
    worth, spent = [[0.0] * len(h) for h in hands], [[False] * len(h) for h in hands]
    for t, (nd, i) in enumerate(p["visited"]):
        a, b = nd.acts[i], search.position(nd)
        if nd.waiting:
            whose = [a[1]]
        else:
            whose = [w for w in range(len(hands)) if _place(b, w) is not None] + [x[1] for x in a if x[0] == "switch"]
        for who in whose:
            dice = 1000 * seed + t
            bare, waits = search.held_turn(nd, i, dice, who, hands[who][0])
            for n in range(1, len(hands[who])):
                if not spent[who][n]:
                    worth[who][n] += search.item_turn(nd, i, dice, who, hands[who][n], bare, waits, spent[who], n)
    return worth


def _aimed(search, c, acts, dice):
    """Which of a move's targets looks best on these dice."""
    if len(acts) == 1:
        return acts[0]
    best, at = -9.0, 0
    for i, act in enumerate(acts):
        got = sum(search.after(c, act, dice))
        if got > best:
            best, at = got, i
    return acts[at]


@plfast.in_c
def first_tries(search, member, which, names):
    """plfastpick.first_tries, each move at its best target."""
    out = [0.0] * len(names)
    for j, k in enumerate(which):
        nd = search.nodes[search.reached[member][k]]
        b, at = search.position(nd), _best_act(nd)
        now = nd.q[at] if nd.tried[at] else nd.v
        for i, m in enumerate(names):
            c, acts = _beside(b, member, m, nd.acts[at])
            if acts:
                worth = -9.0
                for act in acts:
                    worth = max(worth, search.after(c, act, [j * 31 + 7])[0])
                out[i] += max(-0.05, worth - now)
    return out


@plfast.in_c
def tries(search, member, which, names):
    """plfastpick.tries: a move's target is picked on two dice, and its worth
    read on four others."""
    out = []
    for j, k in enumerate(which):
        nd, dice, row = search.nodes[search.reached[member][k]], [j * 97 + i for i in range(4)], []
        b, at = search.position(nd), _best_act(nd)
        for m in names:
            c, acts = _beside(b, member, m, nd.acts[at])
            row.append(search.after(c, _aimed(search, c, acts, [j * 97 + 50, j * 97 + 51]), dice) if acts else None)
        n = _place(b, member)
        switches = sorted([(-nd.q[i], i) for i in range(len(nd.acts)) if nd.tried[i] and nd.acts[i][n][0] == "switch"])
        out.append((row, [search.after(b, nd.acts[i], dice) for _q, i in switches[:2]]))
    return out


def _probe_job(args, player=None):
    """plfastpick._probe_job, played by a practised player."""
    setup, seed = args
    plplan.reset()
    start, search = _searcher(setup, player, seed=seed, keep=True, kind=PairProber)
    for i in range(plfastpick.PROBE_FIGHTS):
        probe_fight(search, start, 7000 + 100 * seed + i, TUNE_LOOKS)
    counts = plfastpick.reached(search)
    rng, out = random.Random(seed), {}
    idle = IDLE | plteam.idle_sports(_JOB["st"], enemies(_JOB["st"]))
    for i, (k, four) in enumerate(zip(setup.team, setup.moves)):
        which = list(range(counts[i]))
        often = len(which) / plfastpick.PROBE_FIGHTS
        which = rng.sample(which, plfastpick.POSITIONS) if len(which) > plfastpick.POSITIONS else which
        pool = [m for m in _JOB["pools"][k] if m not in idle or m in four]
        out[k] = plfastpick._best_sets(search, i, which, often, list(four), pool, turns=(first_tries, tries)) \
            if len(which) >= 4 else []
    return out


def _walk_job(args, player=None):
    """plfastpick._walk_job, played by a practised player."""
    setup, hands, seeds = args
    plplan.reset()
    start, search = _searcher(setup, player, seed=1, keep=True, kind=PairProber)
    return [item_walk(search, start, seed, hands, TUNE_LOOKS) for seed in seeds]


def tuning(player):
    """The tuning's fights (plfastpick.Jobs) in the hands of this player."""
    return plfastpick.Jobs(*(functools.partial(job, player=player) for job in (_play_job, _probe_job, _walk_job)),
                           lambda st, setup: dict(enumerate(leads(st, setup.team))), TIMES)


# ---- a whole reading -------------------------------------------------------------------------------

def practised(pool, setups, seed, runs, how=None):
    """[the joined player of each six], from `runs` practices of each
    (plfastpick.joined)."""
    got = pool.map(_practice_job, [(s, 100 * seed + i, 4 * plfastpick.BATCH, how or {}) for s in setups for i in range(runs)],
                   chunksize=1)
    return [plfastpick.joined(got[i:i + runs]) for i in range(0, len(got), runs)]


def ready(st, setup, pools=None):
    """What the workers read, set before they are forked."""
    from . import plengine                           # it reads this module
    _JOB.update(st=st, looks=RACE_LOOKS, pools=pools or {k: list(st["moves"][k]) for k in setup.team})
    if plfast.ENGINE:
        plengine.prepare(st)
        _play_job((setup, [0]))


def search(st, keys, again, procs=None, seed=0, race_how=None, field=SIXES, log=print):
    """One double fight on one box, start to finish: the player of the best six
    found (plfastpick.joined's record), with its "state", "tuned" (what the
    tuning changed) and "rows", read_one's answers over plfastpick.REAL fights.

    The shared player knows single battles only, so each six in the running
    learns this fight first and that player tunes it. The race's order says
    little, since nobody in it knows the fight, so `field` says how many
    practise and are tuned in each round, the best of the round before. A
    tuned six takes the old one's place only if it does better on new fights:
    the tuning picks the best of many tries, and luck picks some of them. The
    last ones left practise eight times for the reading."""
    from . import plengine
    t0 = time.time()
    say = lambda what: log(f"  {(time.time() - t0) / 60:.1f} min: {what}")
    name = lambda st, setup: ", ".join(plteam.member_name(st["pokemon"][k]) for k in setup.team)
    plengine.start()
    st = dict(st, moves=dict(st["moves"]), pokemon=dict(st["pokemon"]))
    pools = {k: list(st["moves"][k]) for k in keys}
    top, _scores, M, moves = plteam.screen(st, keys, enemies(st))
    slots = plteam.Slots(st, keys, M)
    ready(st, plfastpick.with_items(st, top[0], {k: moves[k] for k in top[0]}), pools)
    with plplan.fork_pool(procs or plplan.pool_size()) as pool:
        raced = plfastpick.race(st, [list(s) for s in top], slots, moves, pool, seed, log, race_how or RACE,
                                job=_race_job, who_leads=lambda team: leads(st, team))[:field[0]]
    say("raced")
    st, _bosses, _flags, sixes = plfastpick.fitted(st, enemies(st), raced, again)
    ready(st, sixes[0], {k: list(st["moves"][k]) for k in st["fits"]})
    say("fitted")
    changes = [[] for _ in sixes]
    for r, _many in enumerate(field):
        with plplan.fork_pool(procs or plplan.pool_size(), room=plplan.ROOM) as pool:
            players = practised(pool, sixes, 10 * seed + r, plfastpick.JOINED)
        for p in players:
            say(f"practised, worth {p['worth']:.3f}: {name(st, p['setup'])}")
        worth = []
        with plplan.fork_pool(procs or plplan.pool_size()) as pool:
            for i, p in enumerate(players):
                new, what = plfastpick.tune(st, p["setup"], pool, 100 * seed + 10 * r + i, 1, log, tuning(p))
                was, now = plfastpick.play_all(pool, [p["setup"], new], 8_000_000 + 1000 * r, CHECKED, tuning(p).play)
                gain, err = plfastpick._gain(now, was)
                say(f"tuned, {gain:+.3f} (error {err:.3f}) on new fights: {name(st, new)}")
                if gain > 0:
                    changes[i] += what
                    sixes[i], was = new, now
                worth.append(sum(x[0] for x in was) / len(was))
        best = sorted(range(len(sixes)), key=lambda i: -worth[i])[:field[min(r + 1, len(field) - 1)]]
        sixes, changes = [sixes[i] for i in best], [changes[i] for i in best]
        say("round " + str(r + 1) + " over, worth " + ", ".join(f"{worth[i]:.3f}" for i in best))
    with plplan.fork_pool(procs or plplan.pool_size(), room=plplan.ROOM) as pool:
        players = practised(pool, sixes, 10 * seed + len(field), plfastpick.PRACTICES)
        dice, proof = plfastpick.proof_dice(), []
        for p in players:
            rows = [r for x in pool.map(functools.partial(_play_job, player=p, looks=READ_LOOKS),
                                        [(p["setup"], d) for d in dice], chunksize=1) for r in x]
            proof.append(sum(r[0] for r in rows) / len(rows))
            say(f"proved, worth {proof[-1]:.3f}: {name(st, p['setup'])}")
        best = max(range(len(players)), key=lambda i: proof[i])
        jobs = [(players[best]["setup"], players[best], d, READ_LOOKS)
                for d in plfastpick.batches(plfastpick.REAL, plfastpick.REAL_DICE)]
        rows = [r for x in pool.map(_read_job, jobs, chunksize=1) for r in x]
    say("read")
    return dict(players[best], state=st, tuned=changes[best], rows=rows, proof=proof, sixes=sixes,
                minutes=round((time.time() - t0) / 60, 1))
