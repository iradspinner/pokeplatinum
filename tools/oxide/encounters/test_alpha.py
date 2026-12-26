"""The alpha checklist (alpha readiness step 17): every count on the page
against the data it is read from.

    PYTHONPATH=. python3 -m tools.oxide.encounters.test_alpha

Read-only. Each source is counted on its own and then found on the page:
every story fight and every trainer the census places today once, the
mandatory ones being run-order.json's, every ball and
hidden item once, every NPC gift once, every row of the reward table once
(a trainer's reward on that trainer, a ball or gift on the place it
replaces, a shop TM in the shop list), every wild table a map uses once,
every scripted capture once, and every in-game checklist item once. The
play-order commands (gameorder.py) read the same page, so their few lines are
here too.
"""
import collections
import json
import os
import sys

from . import alpha, gameorder, locations, model, scripted
from ..balance import pool, required
from ..balance import data as bdata
from ..balance import splits as bsplits


def _all(data, kind):
    """[(split, zone, row)] for one kind across the page; gauntlet trainers
    count as trainers."""
    out = []
    for s in data["splits"]:
        for z in s["zones"]:
            rows = list(z[kind])
            if kind == "trainers":
                rows += [t for g in z["gauntlets"] for t in g["trainers"]]
            out += [(s["split"], z["zone"], r) for r in rows]
    return out


def check_trainers(results, data, root):
    roles, _where = alpha.tables(root)["roles"]
    with open(os.path.join(root, alpha.FIGHTS), encoding="utf-8") as f:
        fights = json.load(f)["fights"]
    ids = alpha._trainer_ids(root)
    want_bosses = [f["key"] for f in fights if any(c in ids for c in f["trainers"])]
    bosses = {c for f in fights for c in f["trainers"]}
    known = bdata.oxide_trainers()
    # The census as it stands today, every trainer the reward table lists,
    # and the partners fought once, whom the census leaves out as partners
    # (Marley, a boss since 2026-12-25, is among the story fights).
    want_ordinary = ({known[i]["constant"] for i in required.placements()} | {r["trainer_id"] for r in roles}
                     | {"TRAINER_CHERYL_ETERNA_FOREST", "TRAINER_MIRA_WAYWARD_CAVE", "TRAINER_BUCK_STARK_MOUNTAIN"}) - bosses
    # The census places three trainers on maps no door leads to.
    nowhere = want_ordinary & alpha.met_nowhere(root)
    want_ordinary -= nowhere
    got = collections.Counter(t["key"] for _s, _z, t in _all(data, "trainers"))
    once = all(got[k] == 1 for k in [*want_bosses, *want_ordinary])
    extra = set(got) - set(want_bosses) - set(want_ordinary)
    results.append(("the trainers who can't be met are the three known ones, and none is on the page",
                    nowhere == {"TRAINER_CAMPER_DREW", "TRAINER_PICNICKER_CHEYENNE", "TRAINER_BEAUTY_LINDSAY"}
                    and not nowhere & set(got), ", ".join(sorted(nowhere))))
    results.append(("every story fight and every trainer the census places shows once",
                    once and not extra and len(want_ordinary) > 0,
                    f"{len(want_bosses)} fights, {len(want_ordinary)} trainers, extra {sorted(extra)[:3]}"))
    teams = [t for _s, _z, t in _all(data, "trainers")]
    empty = [t["key"] for t in teams if not any(x["team"] for x in t["teams"]) and not t.get("planned")]
    planned = [t["key"] for t in teams if t.get("planned")]
    results.append(("every trainer row carries its team from res/trainers/data, but a planned one",
                    not empty, f"{len(teams)} rows, empty {empty[:4]}, planned {planned}"))
    gauntlet = sum(1 for r in roles if r.get("role") == "gauntlet")
    shown = sum(len(g["trainers"]) for s in data["splits"] for z in s["zones"] for g in z["gauntlets"])
    sections = {(r["split"], r["section"]) for r in roles if r.get("role") == "gauntlet"}
    shown_sections = {(s["split"], g["section"]) for s in data["splits"] for z in s["zones"]
                      for g in z["gauntlets"]}
    results.append(("every gauntlet trainer sits in its section",
                    shown == gauntlet and sections == shown_sections,
                    f"{gauntlet} trainers, {len(sections)} sections"))
    with open(os.path.join(root, alpha.RUN_ORDER), encoding="utf-8") as f:
        order = [x for s in json.load(f)["splits"] for x in s["fights"]]
    must = {k for x in order if not x.get("optional") for k in ([x["boss"]] if "boss" in x else x["trainers"])}
    marked = {t["key"] for t in teams if t["required"]}
    results.append(("the mandatory rows are the story order's fights, as on the Live page", marked == must,
                    f"{len(marked)} rows, differ {sorted(marked ^ must)[:4]}"))
    counted = sum(z["counts"]["mandatory"] + sum(t["required"] for g in z["gauntlets"] for t in g["trainers"])
                  for s in data["splits"] for z in s["zones"])
    results.append(("the mandatory counts add up to them", counted == len(must), f"{counted} of {len(must)}"))



def check_items(results, data, root):
    # The census's pickups and gifts the player can have: not those on a
    # map no usable warp leads into, nor a gift it gives no split.
    pickups = {k: v for k, v in bsplits.pickups().items() if v[0][4] != "closed map"}
    census_gifts = [g for g in bsplits.gifts() if g[0] is not None]
    got = _all(data, "pickups")
    tree = [r for _s, _z, r in got if r["item"]]
    results.append(("every ball and hidden item shows once, with a flag for the save",
                    len(tree) == len(pickups) and all(r["flag"] is not None for r in tree),
                    f"{len(tree)} of {len(pickups)}"))
    by_kind = collections.Counter(row[3] for row, _maps in pickups.values())
    counted = collections.Counter()
    for s in data["splits"]:
        for z in s["zones"]:
            counted["ball"] += z["counts"]["balls"]
            counted["hidden"] += z["counts"]["hidden"]
    results.append(("the ball and hidden counts add up to the census's",
                    counted["ball"] >= by_kind["ball"] and counted["hidden"] == by_kind["hidden"],
                    f"{dict(counted)} against {dict(by_kind)}"))
    gifts = [r for _s, _z, r in _all(data, "gifts") if r["item"]]
    results.append(("every item an NPC script gives shows once",
                    len(gifts) == len(census_gifts), f"{len(gifts)} of {len(census_gifts)}"))


def check_rewards(results, data, root):
    rewards, where = alpha.tables(root)["rewards"]
    kinds = collections.Counter(r["kind"] for r in rewards)
    trainer = sum(len(t["rewards"]) for _s, _z, t in _all(data, "trainers"))
    placed = [r for k in ("pickups", "gifts") for _s, _z, r in _all(data, k) if r["placed"]]
    unmatched = [r for r in placed if not r["item"]]
    shop = _all(data, "shop")
    dropped = sum(1 for r in rewards if r["kind"] in ("mart", "prize") and r["reward"] == "ITEM_NONE")
    results.append(("every reward-table row shows once: trainers, balls, hidden items and gifts, shops "
                    "(a dropped shop slot sells nothing and is left out)",
                    trainer == kinds["trainer"]
                    and len(placed) == kinds["ball"] + kinds["hidden"] + kinds["gift"]
                    and len(shop) == kinds["mart"] + kinds["prize"] - dropped and len(rewards) > 0,
                    f"from {where}: {dict(kinds)}, {dropped} shop slots dropped"))
    results.append(("every ball or gift reward found the place it replaces",
                    not unmatched, f"{len(unmatched)} unmatched"))
    badges = [r for _s, _z, r in shop if r["badges"] is None]
    results.append(("every shop and Game Corner TM carries its badge count",
                    not badges and len(shop) > 0, f"{len(shop)} rows"))


def check_wild(results, data, root):
    sc = (model.load_sidecar() or {}).get("areas") or {}
    used = locations.header_uses(root)
    want = []
    for a in model.load_all():
        e = sc.get(a.name) or {}
        split = e.get("split") if a.land_active else (e.get("water_split") or e.get("split"))
        if a.name in used and split in alpha.SPLITS:
            want.append(a.name)
    got = collections.Counter(r["area"] for _s, _z, r in _all(data, "wild"))
    results.append(("every encounter table a map uses shows once, under its split",
                    sorted(got) == sorted(want) and all(v == 1 for v in got.values()),
                    f"{len(got)} of {len(want)}"))
    srcs = scripted.load(root)
    got = _all(data, "scripted")
    results.append(("every scripted capture shows once",
                    len(got) == len(srcs), f"{len(got)} of {len(srcs)}"))


def check_zones(results, data, root):
    results.append(("nothing is left unplaced", not data["unplaced"],
                    f"{[(u['kind'], u['split'], u['zone']) for u in data['unplaced'][:4]]}"))
    missing = [z["zone"] for s in data["splits"] for z in s["zones"] if z["order"] is None]
    results.append(("every zone has a walking position", not missing, f"{missing[:5]}"))
    roark = [z["zone"] for z in data["splits"][0]["zones"]]
    barry = [z["zone"] for s in data["splits"] if s["split"] == "Barry" for z in s["zones"]]
    results.append(("walking order: Roark's split opens in Twinleaf Town and reaches Oreburgh "
                    "City after Jubilife; the Barry split ends at the League",
                    roark[:2] == ["Twinleaf Town", "Route 201"]
                    and roark.index("Jubilife City") < roark.index("Oreburgh City")
                    and barry[-1] == "Pokémon League", f"{roark[:3]}, {barry[-1:]}"))
    # The reward table's Jubilife ball (TM39 for the Potion): before step 10
    # applies the table the ball still holds the Potion it replaces, after it
    # the TM itself; either way the row carries the table's reward.
    jub = next(z for z in data["splits"][0]["zones"] if z["zone"] == "Jubilife City")
    rewards, _w = alpha.tables(root)["rewards"]
    row = next((r for r in rewards if r["map"] == "MAP_HEADER_JUBILIFE_CITY" and r["kind"] == "ball"), None)
    ball = [p for p in jub["pickups"] if p["placed"] and row and p["placed"]["item"] == row["reward"]]
    state = "no row" if row is None else "not found" if not ball \
        else "applied" if ball[0]["item"] == row["reward"] \
        else "not yet applied" if ball[0]["item"] == row["replaces"] else "holds " + str(ball[0]["item"])
    results.append(("Jubilife's reward-table ball holds its reward, or the item it replaces "
                    "until step 10 applies the table",
                    row is None or state in ("applied", "not yet applied"),
                    f"{row['reward'] if row else ''}: {state}"))


def check_checklist(results, data, root):
    items = alpha.checklist_items(root)
    keys = [i["key"] for i in items]
    placed = [c["key"] for s in data["splits"] for z in s["zones"] for c in z["checks"]]
    placed += [c["key"] for c in data["anywhere"]]
    results.append(("every in-game checklist item maps to a zone or to anywhere, once",
                    sorted(placed) == sorted(keys) and len(set(keys)) == len(keys),
                    f"{len(keys)} items, {len(data['anywhere'])} anywhere"))
    over = alpha._check_overrides(root)
    zones = {z["zone"] for s in data["splits"] for z in s["zones"]}
    stale = [k for k in over if k not in keys]
    bad = [v for v in over.values() if v.partition("|")[0] not in zones | {"anywhere"}]
    results.append(("every override names a live item and a real zone",
                    not stale and not bad, f"stale {stale[:2]}, bad {bad[:2]}"))
    lost = [c["key"] for c in data["anywhere"] if c.get("zone") not in ("anywhere", None)]
    results.append(("no item falls to anywhere because its zone is missing", not lost, f"{lost[:3]}"))


def check_ticks(results, data, root):
    """Check 4: a save with two trainers beaten (a rival fight's variant and
    an ordinary trainer) and two items taken (a ball and a hidden item) ticks
    those four rows and no other."""
    from . import savefile
    from . import test_savefile as T
    targets = alpha.tick_targets(root)
    start = savefile._vars_layout()["values"]["TRAINER_DEFEATED_FLAGS_START"]
    ids = alpha._trainer_ids(root)
    ball = next(p["flag"] for _s, _z, p in _all(data, "pickups") if p["how"] == "ball")
    hidden = next(p["flag"] for _s, _z, p in _all(data, "pickups") if p["how"] == "hidden")
    set_ = [start + ids["TRAINER_RIVAL_ROUTE_201_TURTWIG"], start + ids["TRAINER_YOUNGSTER_TRISTAN"],
            ball, hidden]
    save = T.make_save([], {}, box_size=T.BOX_SIZE_30, badges=0, flags=set_)
    got = alpha.ticks(root, save)
    beaten = sorted(k for k, v in got["trainers"].items() if v)
    taken = sorted(int(k) for k, v in got["pickups"].items() if v)
    results.append(("a test save ticks the rows its flags name and no other",
                    beaten == sorted(["barry_1", "TRAINER_YOUNGSTER_TRISTAN"])
                    and taken == sorted([ball, hidden])
                    and len(got["trainers"]) == len(targets["trainers"]),
                    f"beaten {beaten}, taken {taken}"))
    # The game sets no beaten flag for a battle a script starts: the badge, or
    # the variable or flag the script sets next, ticks it.
    scripted_ = alpha.ticks(root, T.make_save([], {}, box_size=T.BOX_SIZE_30, badges=1,
                                              variables={"VAR_ROUTE_203_RIVAL_STATE": 1}))
    won = sorted(k for k, v in scripted_["trainers"].items() if v)
    results.append(("a boss whose battle a script starts is ticked by what the script leaves",
                    won == ["barry_2", "roark"], f"{won}"))
    markers, bosses = alpha.win_markers(root), [k for k in targets["trainers"] if not k.startswith("TRAINER_")]
    bare = [k for k in bosses if k not in markers]
    results.append(("the signs name bosses the page has", len(set(markers) & set(bosses)) > 30, f"no sign: {bare}"))
    empty = alpha.ticks(root, T.make_save([], {}, box_size=T.BOX_SIZE_30, badges=0))
    # A planned trainer (the Game Corner challenger before step 10) has no id
    # yet, so nothing in the save can tick it.
    page_keys = {t["key"] for _s, _z, t in _all(data, "trainers") if not t.get("planned")}
    results.append(("an unplayed save ticks nothing, and every trainer row but a planned one has a tick",
                    not any(empty["trainers"].values()) and not any(empty["pickups"].values())
                    and page_keys == set(empty["trainers"]),
                    f"{len(empty['trainers'])} trainer rows, {len(empty['pickups'])} pickups"))
    old = T.make_save([], {}, box_size=T.BOX_SIZE_30, normal_size=T.NORMAL_SIZE - 4)
    try:
        alpha.ticks(root, old)
        refused = False
    except savefile.SaveError:
        refused = True
    results.append(("a save on an older layout is refused rather than ticked at the wrong place",
                    refused, ""))


def check_versions(results, data, root):
    """Ian's layout note 2: a fight kept once per starter knows whom each
    version is for, every player meets exactly one, and the save says which
    player it is (a girl who chose Scorbunny meets Lucas and his Turtwig)."""
    from . import savefile
    from . import test_savefile as T
    starters = {"SPECIES_TURTWIG", "SPECIES_SCORBUNNY", "SPECIES_PIPLUP"}
    bad = []
    for _s, _z, t in _all(data, "trainers"):
        if len(t["teams"]) < 2 or t.get("tag"):
            continue
        if any(c in alpha.hidden_teams(root) for c in t["constants"]):
            # Hidden teams (Cyrus 3, Charon) are told apart by name, and no save says which.
            names = ["015464", "329873"] if "CHARON" in t["constants"][0] else ["Blades", "Minds"]
            if [x["label"] for x in t["teams"]] != [f"hidden team: {n}" for n in names]:
                bad.append(t["key"])
            continue
        fors = [(x["for"] or {}).get("starter") for x in t["teams"]]
        pairs = [((x["for"] or {}).get("starter"), (x["for"] or {}).get("gender")) for x in t["teams"]]
        if set(fors) != starters or len(set(pairs)) != len(pairs):
            bad.append(t["key"])
    save = T.make_save([], {}, box_size=T.BOX_SIZE_30, gender=1,
                       variables={"VAR_PLAYER_STARTER": T.species_id("SPECIES_SCORBUNNY")})
    who = savefile.player(save)
    lucas = next(t for _s, _z, t in _all(data, "trainers") if t["key"] == "lucas_dawn_1")
    mine = [x for x in lucas["teams"] if x["for"]["starter"] == who["starter"] and x["for"]["gender"] == who["gender"]]
    turtwig = mine and any(m["species"] == "SPECIES_TURTWIG" for m in mine[0]["team"])
    results.append(("every version of a fight is for one player, and the save says which",
                    not bad and who == {"gender": "female", "starter": "SPECIES_SCORBUNNY"}
                    and len(mine) == 1 and turtwig and mine[0]["label"].startswith("Lucas"),
                    f"bad {bad}, save {who}, {mine[0]['label'] if mine else 'none'}"))
    items = alpha.checklist_items(root)
    seeker = next((i for i in items if "Vs. Seeker never reached" in i["text"]), None)
    results.append(("each check shows its whole first sentence; an abbreviation does not end one",
                    all(i["first"] for i in items) and seeker is not None
                    and "Vs. Seeker" in seeker["first"] and alpha.first_sentence("Lv. 16 holds. Next")[0]
                    == "Lv. 16 holds.", f"{len(items)} items"))


def check_notes(results, data, root):
    """Checks 3 and 6: a note is stamped from the save, a bad rating is
    refused, the export writes JSON and Markdown in the repo's folder, and
    with the local file gone the export is read back; a new run sets the
    run aside. All under OXIDE_ALPHA_DIR, so Ian's notes are never touched."""
    import tempfile
    from . import alphanotes
    from . import savefile
    from . import test_savefile as T
    old_env = os.environ.get("OXIDE_ALPHA_DIR")
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["OXIDE_ALPHA_DIR"] = tmp
        try:
            monferno = T.species_id("SPECIES_MONFERNO")
            party = [T.record(0x12345678, monferno, [T.move_id("MOVE_SCRATCH")],
                              T.ability_id("ABILITY_BLAZE"), party_level=16)]
            raw_bytes = T.make_save(party, {}, box_size=T.BOX_SIZE_30, badges=0x03)
            raw = (raw_bytes, savefile.parse(raw_bytes), 7,
                   "/mnt/c/Users/Ian/oxide-playtest/pokeplatinum-oxide-085f72211.sav")
            e = alphanotes.record(root, "roark", {"fought": True, "rating": 7, "note": "Onix hit hard",
                                                  "death": {"mon": "Starly", "killer": "Rock Tomb", "saw": "no"}},
                                  label="Roark", zone="Oreburgh City", split="Roark", raw=raw, bridge=False)
            s = e["stamp"]
            stamped = (s["rom"] == "085f72211" and s["badges"] == 2 and s["zone"] == "Oreburgh City"
                       and s["save_split"] and len(s["party"]) == 1 and "Monferno" in s["party"][0])
            try:
                alphanotes.record(root, "roark", {"rating": 11}, raw=raw, bridge=False)
                bad = False
            except ValueError:
                bad = True
            alphanotes.record(root, "zone:Roark:Route 202", {"note": "the Potion ball moved"},
                              label="Route 202", zone="Route 202", split="Roark", raw=None, bridge=False)
            results.append(("a note is stamped with the ROM, badges, split, party and zone; a rating "
                            "of 11 is refused", stamped and bad, f"{s['rom']}, {s['badges']} badges, {s['party']}"))
            before = alphanotes.load(root)["notes"]
            paths = alphanotes.export(root, [("Roark", "Route 202"), ("Roark", "Oreburgh City")])
            md = open(paths[1], encoding="utf-8").read()
            os.remove(os.path.join(tmp, alphanotes.LOCAL))
            back = alphanotes.load(root)
            results.append(("the export writes JSON and Markdown, and is read back in the local "
                            "file's place",
                            back["notes"] == before and back["from"] == "export"
                            and md.index("Route 202") < md.index("Oreburgh City")
                            and "rated 7 of 10" in md and "killed by Rock Tomb" in md
                            and all(os.path.dirname(p) == tmp for p in paths),
                            f"{len(back['notes'])} notes back"))
            alphanotes.record(root, "barry_1", {"fought": True}, raw=None, bridge=False)
            fresh = alphanotes.new_run(root, "run two")
            aside = [f for f in os.listdir(tmp) if f.startswith("alpha-feedback-")]
            results.append(("a new run starts empty and keeps the old one aside",
                            fresh["notes"] == {} and fresh["run"] == "run two" and len(aside) == 1,
                            f"{aside}"))
        finally:
            if old_env is None:
                os.environ.pop("OXIDE_ALPHA_DIR", None)
            else:
                os.environ["OXIDE_ALPHA_DIR"] = old_env


def check_order(results, data, root):
    # who: the trainers whose files name the species, counted straight from
    # the page's teams.
    want = {t["key"] for _s, _z, t in _all(data, "trainers")
            if any(m["species"] == "SPECIES_STEELIX" for v in t["teams"] for m in v["team"])}
    got = gameorder.who(root, "steelix")
    results.append(("who uses a Pokemon: every trainer whose team has it, in play order",
                    len(got["uses"]) == len(want) > 0
                    and [u["split"] for u in got["uses"]] == sorted((u["split"] for u in got["uses"]),
                                                                    key=alpha.SPLITS.index),
                    f"{len(got['uses'])} of {len(want)} trainers with a Steelix"))
    rock = gameorder.who(root, "stealth rock")
    results.append(("who uses a move: only members that know it",
                    rock["uses"] and all("Stealth Rock" in m["moves"] for u in rock["uses"] for m in u["members"]),
                    f"{len(rock['uses'])} trainers with Stealth Rock"))
    # have: a place never offers more than its split, nor less than the
    # split before, and the split's last place offers no less than an earlier.
    first, last = gameorder.have(root, "Eterna Forest"), gameorder.have(root, "Eterna City", "Gardenia")
    end, before = pool.species_by_split()["Gardenia"], pool.species_by_split()["Roark"]
    results.append(("what the player can have grows from split to place to split",
                    set(before) <= first["species"] <= last["species"] <= set(end)
                    and first["items"] <= last["items"] <= gameorder.have(root, "Gardenia")["items"],
                    f"{len(before)}, {len(first['species'])}, {len(last['species'])}, {len(end)} Pokemon"))
    # Cynthia's egg waits for Jupiter in Eterna, which pool leaves out so that
    # the scorer's numbers do not move.
    egg = [gameorder.who(root, name)["first"] for name in ("Togepi", "Togetic")]
    results.append(("the Togepi egg and what it grows into come in Fantina's split",
                    egg == ["Fantina", "Fantina"], str(egg)))
    # The story walk's legs are named by hand, so a new leg must have a split.
    walk, events = gameorder.story(root)
    zones = {z["zone"] for s in data["splits"] for z in s["zones"]}
    results.append(("the story's walk covers every split up to the League, and its events sit in places",
                    list(walk) == list(pool.SPLITS) and len(zones & set(events)) > 50,
                    f"{len(walk)} splits, events in {len(zones & set(events))} places"))


def main():
    root = model.repo_root()
    data = alpha.build(root)
    results = []
    for check in (check_trainers, check_items, check_rewards, check_wild, check_zones,
                  check_checklist, check_ticks, check_versions, check_notes, check_order):
        check(results, data, root)
    width = max(len(l) for l, _, _ in results)
    failed = 0
    for label, ok, note in results:
        failed += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {label:{width}}  {note}")
    print(f"\n{len(results) - failed}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
