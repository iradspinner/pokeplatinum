"""The trainer AI's odds for what stands on the calculator (docs/oxide/line-tester.md).

The Calc tab's View % sends the two Pokemon and the field as the page shows
them; this builds the same position in the simulator and reads the odds from
its copy of the game's AI, as the Battle tab does. The line tester's worker
answers it (op "odds"), so a matchup's damage rows are worked out once and
every later change to HP, stages, a status or the field costs a millisecond.

A page of two Pokemon does not say everything the AI reads. The panel asks for
the turn, Trick Room, moves with no PP left and whether a side is down to its
last Pokemon. The rest is taken one way: the trainer's bench stands at full HP,
no move has been used yet, and no ability has been announced. Held against
1,048 turns of the real AI in the test kit (2026-12-27), its favourite was one
of the AI's best scored moves in 94 in 100.
"""
import collections
import copy
import sys

from ..balance import calc as bcalc
from ..balance import data as bdata
from ..balance import fightai, plplan, plscore
from ..balance import fightsim as fs
from . import calc_trainers

STATUS = {"Healthy": None, "": None, "Poisoned": "psn", "Badly Poisoned": "tox", "Burned": "brn",
          "Paralyzed": "par", "Asleep": "slp", "Frozen": "frz", "Confused": None}
STAGES = {"at": "atk", "df": "def", "sa": "spa", "sd": "spd", "sp": "spe"}
# The page's Snow is not in Oxide, whose snow is hail.
WEATHER = {"Sun": "Sun", "Rain": "Rain", "Sand": "Sand", "Hail": "Hail", "Snow": "Hail"}
# Turns left on a condition the page only says is up. The AI asks whether it
# is, never how long it has.
UP = 3
KEPT = 24

_PREPARED = collections.OrderedDict()


def _tester():
    """The line tester as it is running. The server runs it as a script, so
    importing it there would make a second copy whose refusals the worker
    does not know."""
    main = sys.modules["__main__"]
    if getattr(getattr(main, "__spec__", None), "name", None) == "tools.oxide.encounters.linetester":
        return main
    from . import linetester
    return linetester


def _whole(x, default=0):
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return default


def _set(m, gender=None):
    """One of the page's Pokemon as the simulator's records have it."""
    iv, ev = m.get("ivs") or {}, m.get("evs") or {}
    out = {"species": m["species"], "level": _whole(m.get("level"), 50), "item": m.get("item") or None,
           "ability": m.get("ability") or None, "nature": m.get("nature") or "Hardy",
           "ivs": {k: _whole(iv.get(k), 31) for k in ("hp", "at", "df", "sa", "sd", "sp")},
           "evs": {k: _whole(ev.get(k)) for k in ("hp", "at", "df", "sa", "sd", "sp")},
           "moves": [x for x in m.get("moves") or [] if x and x not in ("(No Move)", "-")][:4], "mega": None}
    if gender or m.get("gender"):
        out["gender"] = gender or m["gender"]
    return out


def _fight(tr_id):
    """(split, the trainer's party with its genders, AI flags, the fight's own
    flags) for a trainer by id."""
    lt = _tester()
    if tr_id == calc_trainers.TEST_ID:
        from . import testtrainer
        place = testtrainer.state(bdata.ROOT)["place"]
        real = calc_trainers._tables(bdata.ROOT)["ids"]["TRAINER_" + place.upper()]
        team = calc_trainers.branch_file(bdata.ROOT, calc_trainers.TEST_BRANCH, None)
        stem = bdata.oxide_trainers()[real]["stem"]
        with lt._BranchTrainers(calc_trainers.TEST_BRANCH, [stem], team):
            t = bdata.oxide_trainers()[real]
            party = plscore.with_genders(t)
        tr_id = real
    else:
        t = bdata.oxide_trainers().get(tr_id)
        if t is None:
            raise lt.Refused(f"no trainer with id {tr_id}")
        party = plscore.with_genders(t)
    key, _v = lt.fight_of_trainer(tr_id)
    story = next((f for f in bdata.fights()["fights"] if f["key"] == key), None)
    split = story["split"] if story else plscore.SPLIT_OVERRIDE.get(tr_id) or _split_of(tr_id)
    double = t.get("battle_type") == "Doubles" and len(party) > 1 or bool(story and story.get("tag"))
    return {"split": split, "party": party, "flags": t["ai"], "double": double, "tr_id": tr_id,
            "room": fs.trick_room_for([t["constant"]], story and story.get("trick_room")),
            "constant": t["constant"]}


def _split_of(tr_id):
    placed = plscore.required.placements()
    return placed[tr_id]["split"] if tr_id in placed else plscore.splits.trainer_split(tr_id)


class _NoBox:
    """While a matchup is prepared, no split's box is worked out: the page has
    already named the player's Pokemon, and a split's box takes ten seconds
    the first time."""

    def __enter__(self):
        self.saved, fs.side_at = fs.side_at, lambda split, cap, blob: ([], {})

    def __exit__(self, *exc):
        fs.side_at = self.saved
        return False


def position(req):
    """The battle the page shows, and the fight it belongs to."""
    lt = _tester()
    tr = req.get("trainer") or {}
    if tr.get("tr_id") is None:
        raise lt.Refused("pick a trainer's Pokemon on the right side")
    fight = _fight(_whole(tr["tr_id"]))
    if fight["double"]:
        raise lt.Refused("this trainer fights a double battle, which these odds leave out")
    foe, me, field = req["foe"], req["player"], req.get("field") or {}
    slot = _whole(tr.get("sub_index"))
    if not 0 <= slot < len(fight["party"]):
        raise lt.Refused("that Pokemon is not on this trainer's team")

    mine, his = _set(me), _set(foe, fight["party"][slot].get("gender"))
    if not his["moves"]:
        raise lt.Refused("the trainer's Pokemon has no moves")
    his["sub_index"] = slot
    party = [his if i == slot else m for i, m in enumerate(fight["party"])]
    mine = dict(mine, constant=lt.species_constant(mine["species"]), how="plan", fill=False, label=mine["species"],
                holds=mine["item"])
    weather = WEATHER.get(field.get("weather") or "")

    key = repr((mine, party, weather, fight["split"], fight["flags"]))
    st = _PREPARED.pop(key, None)
    if st is None:
        with _NoBox():
            st = fs.prepare(fight["split"], [party], weather, fight["room"], given_side=[mine],
                            terrain=bcalc.fight_terrain([fight["tr_id"]]), fog=False)
        st["moves"]["p0"] = list(mine["moves"])
        st["held"] = {"p0": mine["item"]}
        while len(_PREPARED) >= KEPT:
            _PREPARED.popitem(last=False)
    _PREPARED[key] = st

    b = plplan.make_battle(st, ["p0"], st["bosses"][0], fight["flags"], 0)
    b.dice = b.rng = None
    b.b.active = slot
    _as_shown(b, b.p.cur(), me)
    _as_shown(b, b.b.cur(), foe)
    # The player's bench is a number to the AI: how many stand behind.
    behind = _whole(req.get("bench"), 5)
    b.p.mons += [_fresh(b.p.cur(), i) for i in range(behind)]
    for i, m in enumerate(b.b.mons):
        if i != slot and (req.get("trainer_last") or i in (req.get("fainted") or [])):
            m.hp = 0
    for name in req.get("spent") or []:
        if name in b.b.cur().pp:
            b.b.cur().pp[name] = 0
    _field(b, field, weather, fight["room"])
    if not req.get("first_turn"):
        b.turn = 1
        b.p.cur().turns_in = 1
        b.b.cur().turns_in = 0 if req.get("just_in") else 1
    return b, fight


def _fresh(mon, i):
    m = copy.copy(mon)
    m.key, m.hp, m.status = f"{mon.key}+{i}", mon.maxhp, None
    return m


def _as_shown(b, mon, shown):
    """HP, status and stat stages as the page has them, in place of what the
    leads' abilities did as the battle opened: the page shows those already."""
    mon.hp = max(1, min(mon.maxhp, _whole(shown.get("hp"), mon.maxhp)))
    status = shown.get("status") or ""
    mon.status = STATUS.get(status)
    mon.sleep = 2 if mon.status == "slp" else 0
    mon.toxic = 1 if mon.status == "tox" else 0
    mon.confused = 3 if status == "Confused" else 0
    mon.revealed = None
    for k in mon.stages:
        mon.stages[k] = 0
    for k, v in (shown.get("boosts") or {}).items():
        if k in STAGES:
            mon.stages[STAGES[k]] = max(-6, min(6, _whole(v)))


def _field(b, field, weather, room):
    b.weather, b.weather_turns = weather, UP if weather else 0
    b.fog = field.get("weather") == "Fog"
    b.trick_room = 999 if field.get("trick_room", room) else 0
    b.gravity = UP if field.get("gravity") else 0
    b.wonder_room = UP if field.get("wonder_room") else 0
    b.magic_room = UP if field.get("magic_room") else 0
    for side, name in ((b.p, "player"), (b.b, "trainer")):
        s = field.get(name) or {}
        side.screens = {"Reflect": UP if s.get("reflect") else 0, "Light Screen": UP if s.get("light_screen") else 0}
        side.aurora_veil = UP if s.get("aurora_veil") else 0
        side.tailwind = UP if s.get("tailwind") else 0
        side.hazards = {"rocks": 1 if s.get("rocks") else 0, "spikes": _whole(s.get("spikes")), "tspikes": 0}
        side.cur().seeded = bool(s.get("seeded"))


def odds(req):
    """The chance the trainer's Pokemon on the page picks each move, with the
    scores each can come out at ([[score, chance]]), and "other", the chance of
    anything else: a switch, by the Pokemon that comes in, or Struggle."""
    lt = _tester()
    b, fight = position(req)
    mixed, _parts = lt.ai_odds(b)
    detail = lt.ai_scores(b)
    u, t = b.b.cur(), b.p.cur()
    by_slot = {s["move"]: s for s in detail["slots"]}
    moves = []
    for mv in u.moves:
        d = by_slot.get(mv.name) or {}
        moves.append({"move": mv.name, "p": mixed.get(mv.name, 0.0), "scores": d.get("scores") or []})
    switches = collections.defaultdict(float)
    for lab, p in mixed.items():
        if lab not in {m["move"] for m in moves}:
            switches[lab] += p
    return {"moves": moves, "other": dict(switches), "hp": t.hp, "maxhp": t.maxhp, "flags": fight["flags"],
            "trick_room": b.trick_room > 0}
