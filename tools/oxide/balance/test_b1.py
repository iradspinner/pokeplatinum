"""B1 acceptance: the reference data, the story fights and the milestone maps.

    PYTHONPATH=. python3 -m tools.oxide.balance.test_b1

Reads the pinned reference files in ~/roms/balance-refs and res/trainers/.
Writes nothing.
"""
import glob
import hashlib
import json
import os
import re
import sys

from . import data, pool

# Sets per file, counted by hand from the raw JSON on 2026-09-22. A loader
# that drops or duplicates members fails here before anything is scored.
SET_COUNTS = {"vanilla": 1873, "renegade": 2823, "redux": 2829, "redux_hc": 2829,
              "kaizo": 3077, "null": 2282, "unbound": 357}
# Words a trainer's name must contain for a fight to count as found. The
# calculator's data calls the rival "Pkmn Trainer Cedric".
NAME_WORD = {"barry": "Cedric", "mars": "Mars", "jupiter": "Jupiter",
             "saturn": "Saturn", "cyrus": "Cyrus"}
PLATINUM_HACKS = [h for h in data.REFS if data.REFS[h]["game"] == "platinum"]


def check_pinned_files(results):
    """Every reference file is the copy MANIFEST.txt pinned. A changed file
    would silently change every score calibrated on it."""
    with open(os.path.join(data.REFS_DIR, "MANIFEST.txt"), encoding="utf-8") as f:
        pinned = dict(reversed(line.split(None, 1)) for line in f
                      if line.strip() and not line.startswith("#"))
    bad = []
    for name, digest in pinned.items():
        with open(os.path.join(data.REFS_DIR, name.strip()), "rb") as f:
            if hashlib.sha256(f.read()).hexdigest() != digest:
                bad.append(name.strip())
    results.append(("every pinned reference file matches its SHA-256", not bad,
                    f"{len(pinned)} files" + (f", changed: {bad}" if bad else "")))


def check_set_counts(results):
    """The loader keeps every set each file holds, no more and no fewer."""
    for hack, want in SET_COUNTS.items():
        raw = sum(len(v) for v in data.raw(hack)["formatted_sets"].values())
        loaded = sum(len(t["party"]) for t in data.calc_sets(hack).values())
        results.append((f"{hack}: every set is read once", raw == want == loaded,
                        f"{raw} in the file, {loaded} loaded, {want} expected"))


def check_oxide_members(results):
    """Oxide is read per trainer, so every party member of every real
    trainer arrives, duplicates of a species included. A dummy_ slot is real
    when a map battles it and it is not a Maid's training battle (Ian's
    Lucas and Dawn fights, Krystal, Officer Argo)."""
    want = 0
    for path in glob.glob(os.path.join(data.ROOT, "res", "trainers", "data", "*.json")):
        stem = os.path.basename(path)[:-len(".json")]
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        if stem.startswith("dummy_") and (
                not {"TRAINER_" + stem.upper(), stem[len("dummy_"):]} & data.battled()
                or raw.get("class") == "TRAINER_CLASS_MAID"):
            continue
        want += len(raw["party"])
    got = sum(len(t["party"]) for t in data.oxide_trainers().values())
    results.append(("oxide: every party member of every real trainer is read",
                    got == want, f"{got} of {want}"))


def _word(fight):
    return NAME_WORD.get(fight["key"].split("_")[0], fight["label"].split()[0])


def check_fights_resolve(results):
    """Each story fight finds its trainers in Oxide and in every hack that
    keeps Platinum's ids, under a name that says who they are."""
    for hack in ["oxide"] + PLATINUM_HACKS:
        word_ok = lambda f, n: (_word(f) in n or (hack == "oxide" and _word(f) == "Cedric"
                                                  and "Barry" in n)
                                or (f["key"] == "mars_jupiter" and ("Mars" in n or "Jupiter" in n))
                                or (f["key"] == "flint_volkner" and ("Flint" in n or "Volkner" in n))
                                or (f["key"] == "somnu_moira" and ("Somnu" in n or "Moira" in n))
                                or (f["key"].startswith("tyche_hermes") and ("Tyche" in n or "Hermes" in n))
                                # Officers Phobos and Deimos, in Jubilife and at
                                # Pal Park (Ian, 2026-10-31).
                                or (f["key"] in ("phobos_deimos_1", "pal_park_double", "phobos_deimos_3")
                                    and ("Phobos" in n or "Deimos" in n))
                                # Officers Boreas and Laverna at the HQ's 4F
                                # door (Ian, 2026-11-02).
                                or (f["key"] == "boreas_laverna_2"
                                    and ("Boreas" in n or "Laverna" in n))
                                # The tablet battle on Route 224 (Ian, 2026-12-25).
                                or (f["key"] == "riley_buck" and ("Riley" in n or "Buck" in n))
                                or (f["key"].startswith("lucas_dawn")
                                    and ("Lucas" in n or "Dawn" in n)))
        # A hack whose override lists no trainers has no seat for that fight
        # by design (Oxide's Lucas and Dawn fights, in slots the hacks leave
        # unused or give to their League).
        seated = [f for f in data.fights()["fights"]
                  if data.fights()["overrides"].get(hack, {}).get(f["key"]) != []]
        missing = []
        for fight in seated:
            ts = data.fight_trainers(hack, fight)
            if not ts or not all(word_ok(fight, t["name"]) for t in ts):
                missing.append(fight["key"])
        results.append((f"{hack}: all {len(seated)} story fights it seats resolve",
                        not missing, f"unresolved: {missing}" if missing else ""))


# Boss levels spike by importance (Ian, 2026-10-06, his answers of
# 2026-10-07): gym leaders, rivals and Cyrus keep their aces at the split's
# cap; officers and the other mini-bosses sit a few levels under it, about 2
# to 4 (Saturn 1 and 2, Mars 2 and Lucas and Dawn 3 at 3); the Elite Four's
# aces rise 72 to 75 to Cynthia's 78 (the rulebook's per-fight line), under
# the engine's single League cap of 78. The first three splits' mini-bosses
# keep the interim soft caps the rulebook gives them. Barry on Route 201 and
# Lucas or Dawn on Route 202, the first two fights, are left out, and so is
# the Fight Area's Flint and Volkner tag (their aces 69, cap 71; Barry beside
# the player came down to the cap, his ace at 71, on 2026-10-29), kept as drafted:
# the scorer cannot read a tag battle, and Ian may raise it in the alpha.
# Under the soft caps (Ian, 2026-10-29) a mini-boss with an honour cap of its
# own keeps its ace at that cap: Barry 3's is 36, "for fully evolved starters".
# Saturn 2 closes HQ's split at its cap of 60, and Cyrus 2, fought just
# before him, sits at 59 (Ian, 2026-11-02: "Saturn 2 is at 60, Cyrus is
# immediately beforehand at 59"; docs/oxide/hq-split.md).
AT_CAP = ("roark", "gardenia", "fantina", "maylene", "wake", "byron", "candice", "volkner",
          "barry_6", "saturn_2", "cyrus_3")
UNDER_CAP = ("saturn_1", "mars_2", "somnu_moira", "mars_jupiter", "lucas_dawn_3")
# Officers Tyche and Hermes at Veilstone keep their aces at 41 (Ian,
# 2026-10-29), under the honour cap of 42 that runs to Barry 4 (Ian, 2026-10-31:
# no cap of their own); at Spear Pillar their aces are at 61 (2026-12-22).
# Barry 4 in Pastoria keeps his ace at his honour cap of 42 (Ian, 2026-10-31).
# The mini-bosses' honour caps (Barry 2 11, Mars 1 20, Jupiter 1 29, Lucas
# and Dawn 2 31, Barry 3 36, Barry 4 42, Cyrus 1 47, Barry 5 50) are read from
# fights.json's honour_cap, the one table the OxiDex's over-cap flag reads too.
# Cyrus 1 and Barry 5 took their caps of 47 and 50 on 2026-10-31 (Ian, Byron's
# split in three stretches), before their teams were redesigned; until then
# each may keep the ace it had at Byron's cap of 53, and the check names them.
# Drop an entry once its team is at its cap. Cyrus 1's team came to 47 on
# 2026-10-31 (cyrus-argo-check.md), and Barry 5's to 50 the same day
# (barry5-riley.md), so none waits.
AWAITING_REDESIGN = {}
FIXED_ACES = {"aaron": 72, "bertha": 73, "flint": 74, "lucian": 75, "cynthia": 78,
              "tyche_hermes_1": 41,
              # Officers Phobos and Deimos (Ian, 2026-10-31): no caps of their
              # own, their aces two under Mars 1's 20 and two under Barry
              # 5's 50 (docs/oxide/archive/splits/phobos-deimos.md).
              "phobos_deimos_1": 18, "pal_park_double": 48,
              # Officers Argo 1 and Hesperid 1, no caps of their own: Argo's
              # ace at 44 under Cyrus 1's 47 (cyrus-argo-check.md), and
              # Hesperid's at 53, no higher than Saturn 1's (Ian, 2026-11-01).
              "argo_1": 44, "hesperid_1": 53,
              # HQ's split (Ian, 2026-11-02; docs/oxide/hq-split.md): Cyrus 2
              # at 59, one under Saturn 2's 60, and the four officer fights'
              # aces 2 to 3 under the cap of 60, as drafted for Ian.
              "cyrus_2": 59, "phobos_deimos_3": 57, "boreas_laverna_2": 57,
              "argo_hq": 58, "hesperid_hq": 58,
              # Mars and Jupiter at Stark Mountain, fought back to back, both aces
              # at 61 under the split's 65 with no honour cap, and the climb
              # after them starts lower (Ian, 2026-12-22;
              # docs/oxide/galactic-build.md).
              "mars_3": 61, "jupiter_2": 61, "tyche_hermes_2": 61,
              **{f["key"]: f["honour_cap"] for f in data.fights()["fights"] if "honour_cap" in f}}
# His feel for a mini-boss's ace is 2 to 4 under the cap (an estimate, Ian,
# 2026-12-26), so one outside it is named and fails nothing. At or over the
# cap still fails.
MINI_BOSS_UNDER = range(2, 5)


def check_sheet_levels(results):
    """Oxide's boss aces keep Ian's boss-level ruling: each fight named
    above, at its split's cap, a few levels under it, or at its fixed ace."""
    from . import pool
    caps = pool.caps()
    off, seen, waiting, noted = [], 0, [], []
    for fight in data.fights()["fights"]:
        key = fight["key"]
        cap = caps.get(fight["split"])
        if key not in AT_CAP and key not in UNDER_CAP and key not in FIXED_ACES:
            continue
        seen += 1
        ace = max(m["level"] for t in data.fight_trainers("oxide", fight) for m in t["party"])
        if key in UNDER_CAP:
            if ace >= cap:
                off.append(f"{key} {ace}, not under the cap of {cap}")
            elif cap - ace not in MINI_BOSS_UNDER:
                noted.append(f"{key} {ace}, {cap - ace} under the cap of {cap}")
        elif ace != (cap if key in AT_CAP else FIXED_ACES[key]):
            if AWAITING_REDESIGN.get(key) == ace:
                waiting.append(f"{key} {ace}, cap {FIXED_ACES[key]}")
                continue
            off.append(f"{key} {ace} vs {cap if key in AT_CAP else FIXED_ACES[key]}")
    results.append(("oxide's boss aces keep Ian's boss-level ruling", not off,
                    "; ".join(off) if off else f"{seen} fights"
                    + (f"; awaiting redesign: {', '.join(waiting)}" if waiting else "")
                    + (f"; outside his feel of 2 to 4 under: {', '.join(noted)}" if noted else "")))


def check_league_after_volkner(results):
    """No hack's League is weaker than its last gym. This is the check that
    caught Kaizo and Redux keeping vanilla's League in Platinum's slots."""
    by_key = {f["key"]: f for f in data.fights()["fights"]}
    for hack in ["oxide"] + PLATINUM_HACKS:
        ace = lambda k: max(m["level"] for t in data.fight_trainers(hack, by_key[k])
                            for m in t["party"])
        low = [k for k in ("aaron", "bertha", "flint", "lucian", "cynthia")
               if ace(k) < ace("volkner")]
        results.append((f"{hack}: the League is at or above Volkner", not low,
                        f"Volkner {ace('volkner')}" + (f", below it: {low}" if low else "")))


def check_roark(results):
    """Roark's party sizes, as read by hand from each file."""
    roark = next(f for f in data.fights()["fights"] if f["key"] == "roark")
    got = {h: len(data.fight_trainers(h, roark)[0]["party"])
           for h in ("oxide", "vanilla", "renegade", "kaizo")}
    want = {"oxide": 5, "vanilla": 3, "renegade": 6, "kaizo": 6}    # Oxide 5 since the comb (step 12)
    results.append(("Roark's party sizes", got == want, str(got)))


def check_megas_folded(results):
    """A Mega listed as its own set is folded into the Pokemon that becomes
    it, so no compared fight runs past six Pokemon a trainer. Null's gym
    leaders had seven before folding. Only the fights that get compared are
    checked: some filler keys (Null's Root Academy slots, Unbound's rivals
    keyed by name) hold several alternative teams under one key."""
    compared = data.fights()["fights"]
    for hack in ("null", "kaizo", "renegade", "unbound"):
        over = [t["name"] for f in compared for t in data.fight_trainers(hack, f)
                if len(t["party"]) > 6]
        megas = sum(1 for t in data.ref_trainers(hack).values() for m in t["party"] if m.get("mega"))
        results.append((f"{hack}: no compared fight over six a trainer, Megas folded", not over,
                        f"{megas} Megas folded" + (f"; over six: {over[:3]}" if over else "")))


def check_milestones_resolve(results):
    """Each hack built on another game has a counterpart for every gym, Elite
    Four seat and Champion, found under the name its milestone map gives."""
    seats = ("roark", "gardenia", "fantina", "maylene", "wake", "byron", "candice", "volkner",
             "aaron", "bertha", "flint", "lucian", "cynthia")
    by_key = {f["key"]: f for f in data.fights()["fights"]}
    for hack in ("null", "unbound"):
        want = data.fights()["milestones"][hack]
        missing = [k for k in seats if len(data.fight_trainers(hack, by_key[k])) != len(want[k])]
        results.append((f"{hack}: all 13 gym and League seats resolve", not missing,
                        f"unresolved: {missing}" if missing else ""))


# Trainers no map fields are expected to be one of these: a numbered or
# rematch copy, a tag partner or unused rival variant, or an unused slot.
UNPLACED_OK = re.compile(r"rematch|_\d+$|^rival_|^lucas_|^dawn_|^cheryl_|^mira_|^riley_"
                         r"|^marley_|^buck_|_unused$")
# First-run trainers the base ROM itself took off the map: Test.nds (the base
# ROM since 2026-09-25) puts Beauty Devon where Collector Brady stood.
REMOVED_BY_BASE = {"collector_brady"}
# First-run trainers Oxide took out of play: Rich Boy Liam, the maid
# knockout's other closer, which ends with Lady Celeste every time (Ian,
# 2026-10-31; docs/oxide/maid-knockout.md).
REMOVED_BY_BASE |= {"rich_boy_liam"}
# Eight of the Seven Stars Restaurant's eighteen diners left with its redesign,
# which seats five pairs and the chef's (Ian, 2026-12-22;
# docs/oxide/restaurant.md).
REMOVED_BY_BASE |= {"artist_ismael", "beauty_harley", "school_kid_esteban", "pokefan_meredith",
                    "cameraman_darryl", "reporter_valerie", "pi_kendrick", "beauty_gabriella"}
# The Battleground's copies of the five Frontier Brains left with its battles,
# which only opened after the Hall of Fame (Ian, 2026-12-25). The Brains Ian
# placed elsewhere as optional bosses are other trainers, and still checked.
REMOVED_BY_BASE |= {"arcade_star_dahlia_dummy", "castle_valet_darach_dummy",
                    "factory_head_thorton_dummy", "hall_matron_argenta_dummy",
                    "tower_tycoon_palmer_dummy"}
# Battle Girl Nima and Dragon Tamer Blaise took her place on Route 225 (Ian, 2026-12-25).
REMOVED_BY_BASE |= {"ace_trainer_deanna"}


def check_split_map(results):
    """B1d: every map outside the internal Mystery Zone has a split; every
    story fight lands in the split Ian's sheet gives it, apart from the
    fights STORY_REVISITS lists, which do not; and no trainer stays
    unplaced unless it is a rematch copy, a partner or rival variant, or an
    unused slot."""
    from . import splits
    unplaced = sorted({splits.location_name(h) for h in splits.headers()
                       if splits.map_split(h)[0] is None} - {"Mystery Zone"})
    results.append(("every map but the internal ones has a split", not unplaced,
                    f"{len(splits.headers())} maps" + (f", unplaced: {unplaced}" if unplaced else "")))
    wrong, revisits = [], []
    for fight in data.fights()["fights"]:
        got = {splits.trainer_split(t) for t in fight["tr_ids"]}
        (revisits if fight["key"] in splits.STORY_REVISITS else wrong).append(
            (fight["key"], got == {fight["split"]}))
    bad = [k for k, ok in wrong if not ok] + [k for k, ok in revisits if ok]
    results.append(("every story fight's map lands in its sheet split", not bad,
                    f"{len(wrong)} fights, {len(revisits)} listed revisits"
                    + (f"; wrong: {bad}" if bad else "")))
    ox = data.oxide_trainers()
    stray = [ox[t]["stem"] for t in ox if splits.trainer_split(t) is None
             and not UNPLACED_OK.search(ox[t]["stem"]) and ox[t]["stem"] not in REMOVED_BY_BASE]
    placed = sum(1 for t in ox if splits.trainer_split(t))
    results.append(("no first-run trainer is left without a split", not stray,
                    f"{placed} placed" + (f"; stray: {stray[:5]}" if stray else "")))


def check_split_overrides(results):
    """The Veilstone tag battle is fought after Maylene's badge, so its two
    officers and the six partner files (one per player gender and starter)
    are Wake's, not the map's Maylene (Ian, 2026-10-29). The partners start
    through a variable, so without the override no map places them at all."""
    from . import splits
    stems = ["galactic_grunt_veilstone_city_1", "galactic_grunt_veilstone_city_2"] + [
        f"{who}_veilstone_city_{starter}" for who in ("lucas", "dawn")
        for starter in ("turtwig", "chimchar", "piplup")]
    by_stem = {t["stem"]: tr for tr, t in data.oxide_trainers().items()}
    got = {stem: splits.trainer_split(by_stem[stem]) for stem in stems}
    wrong = {stem: split for stem, split in got.items() if split != "Wake"}
    results.append(("the Veilstone tag battle sits in Wake's split", not wrong,
                    f"{len(stems)} trainers" + (f"; wrong: {wrong}" if wrong else "")))
    # The Jubilife tag battle, Officers Phobos and Deimos beside Lucas or Dawn
    # (Ian, 2026-10-31), is fought once Roark is beaten: Gardenia's split.
    # Before the override the six partner files had no split at all.
    stems = ["galactic_grunt_jubilife_city_1", "galactic_grunt_jubilife_city_2"] + [
        f"{who}_jubilife_city_{starter}" for who in ("lucas", "dawn")
        for starter in ("turtwig", "chimchar", "piplup")]
    got = {stem: splits.trainer_split(by_stem[stem]) for stem in stems}
    wrong = {stem: split for stem, split in got.items() if split != "Gardenia"}
    results.append(("the Jubilife tag battle sits in Gardenia's split", not wrong,
                    f"{len(stems)} trainers" + (f"; wrong: {wrong}" if wrong else "")))
    # Four a side there since 2026-11-01 (Ian: "Have lucas/dawn go to 4
    # members (and not lead with their starters) and phobos/deimos go to 4
    # members"): every file brings four, and no partner leads with its
    # starter, which is the line the file's suffix beats.
    starters = {"turtwig": "Prinplup", "chimchar": "Turtwig", "piplup": "Monferno"}
    party = {stem: data.oxide_trainers()[by_stem[stem]]["party"] for stem in stems}
    sizes = {stem: len(p) for stem, p in party.items()}
    leads = {stem: party[stem][0]["species"] for stem in stems[2:]}
    bad = {stem: n for stem, n in sizes.items() if n != 4}
    led = {stem: sp for stem, sp in leads.items() if sp == starters[stem.rsplit("_", 1)[1]]}
    last = {stem: party[stem][-1]["species"] for stem in stems[2:]}
    gone = {stem: sp for stem, sp in last.items() if sp != starters[stem.rsplit("_", 1)[1]]}
    results.append(("Jubilife is four a side, and the partner keeps its starter but not in the lead",
                    not bad and not led and not gone,
                    f"sizes {sorted(set(sizes.values()))}"
                    + (f"; not four: {bad}" if bad else "") + (f"; starter leads: {led}" if led else "")
                    + (f"; starter missing: {gone}" if gone else "")))


def check_items_and_marts(results):
    """Every item ball and hidden item names an item and has a split, and
    every mart table has its city's split. Two anchors: Poke Balls are on
    sale from the start, and the Eterna herb shop opens in Gardenia's split."""
    from . import splits
    items = splits.item_reach()
    loose = [(h, i) for sp, h, i, _how, needs in items
             if (not sp and needs not in ("unreached", "closed map")) or not i or not i.startswith("ITEM_")]
    results.append(("every item ball and hidden item resolves", not loose,
                    f"{len(items)} items" + (f"; loose: {loose[:3]}" if loose else "")))
    marts = splits.marts()
    poke = [sp for sp, t, i in marts if t == "common" and i == "ITEM_POKE_BALL"]
    herb = {sp for sp, t, _i in marts if t == "EternaHerbShopStock"}
    ok = not [m for m in marts if m[0] is None] and poke == ["Roark"] and herb == {"Gardenia"}
    results.append(("every mart item has a split", ok, f"{len(marts)} mart items"))


def _table():
    """The reward table's rows (docs/oxide/reward-placements.tsv)."""
    import csv
    with open(os.path.join(data.ROOT, "docs", "oxide", "reward-placements.tsv"), encoding="utf-8") as f:
        return list(csv.DictReader((line for line in f if not line.startswith("#")), delimiter="\t"))


def check_tm_sources(results):
    """Every TM and HM on the TM pass's list (docs/oxide/tm-list.tsv) is
    found in a ball, a hidden item, a gift, a shop or a trainer's reward,
    and Roark's gym gives what the reward table says in Roark's split. The
    Frontier's three (TM08, TM61, TM73), which no source read offered
    before, are placed by the table. Until step 10 applies the table to the
    tree (place_rewards.py), TM93 and TM94 have no source and this fails."""
    import csv
    from . import splits
    found = {}
    for sp, _h, item, _how in splits.items():
        found.setdefault(item, sp)
    for sp, _t, item in splits.marts():
        found.setdefault(item, sp)
    for sp, _h, item in splits.gifts():
        found.setdefault(item, sp)
    for sp, _t, item in splits.trainer_rewards():
        found.setdefault(item, sp)
    with open(os.path.join(data.ROOT, "docs", "oxide", "tm-list.tsv"), encoding="utf-8") as f:
        tms = [f"ITEM_{r['tm']}" for r in csv.DictReader(f, delimiter="\t")]
    missing = [t for t in tms if t not in found]
    gym = next((r["reward"] for r in _table() if r["map"] == "MAP_HEADER_OREBURGH_CITY_GYM" and r["kind"] == "gift"),
               None)
    roark = [(sp, h) for sp, h, item in splits.gifts() if item == gym]
    ok = not missing and ("Roark", "OREBURGH_CITY_GYM") in roark
    results.append(("every TM and HM on the list has a source", ok,
                    f"{len(tms) - len(missing)} of {len(tms)}; not found: {missing}; "
                    f"Roark's gym gives {gym}: {bool(roark)}"))
    # The table's trainer rewards and once-sold TMs, as the census reads them
    # once step 10 has written them: each at its row's split.
    rewards = set(splits.trainer_rewards())
    marts = {(sp, item) for sp, _t, item in splits.marts()}
    off = [(r["trainer_id"], r["reward"]) for r in _table()
           if r["kind"] == "trainer" and (r["split"], r["trainer_id"], r["reward"]) not in rewards]
    off += [(r["place"], r["reward"]) for r in _table()
            if r["kind"] in ("mart", "prize") and r["reward"] != "ITEM_NONE"
            and (splits.BADGE_SPLIT[int(r["badges"])], r["reward"]) not in marts]
    results.append(("the census reads the table's trainer rewards and once-sold TMs at their splits", not off,
                    f"{len(off)} not read: {off[:4]}" if off else "all read"))


def check_weather(results):
    """The weather three gyms and two Elite Four rooms give a battle: sand at
    Roark's, rain at Wake's, hail at Candice's and Bertha's sand, set by the
    base ROM on the maps, and harsh sun at Flint's, set by the code while
    ash falls in the room (Ian, 2026-12-25)."""
    from . import splits
    by_key = {f["key"]: f for f in data.fights()["fights"]}
    got = {k: splits.trainer_weather(by_key[k]["tr_ids"][0])
           for k in ("roark", "wake", "candice", "bertha", "flint")}
    want = {"roark": ["Sand"], "wake": ["Rain"], "candice": ["Hail"], "bertha": ["Sand"], "flint": ["Sun"]}
    results.append(("boss fights start in the weather their maps set", got == want, str(got)))


def check_yearly_weather(results):
    """The maps that take their weather from the day-of-year table
    (field_overworld_weather.c) are fought in it: hail every day on Route
    216 and at Acuity Lakefront, rain on 365 days of 366 on Route 212 South,
    and none on Route 213, clear on all but ten days. Until 2026-11-03 the
    census read only plain map weathers, so all of these read clear. One
    trainer per map, through the calculator's own weather for a fight."""
    from . import calc, splits
    ids = splits._trainer_ids()
    probe = {"TRAINER_ACE_TRAINER_BLAKE": "Hail",     # Route 216
             "TRAINER_DUMMY_109": "Hail",             # Hiker Gunnar, Acuity Lakefront
             "TRAINER_FISHERMAN_JUAN": "Rain",        # Route 212 South
             "TRAINER_SWIMMER_SHELTIN": None}         # Route 213
    got = {c: calc.fight_weather([ids[c]]) for c in probe}
    results.append(("day-of-year maps start their fights in the weather of nearly every day",
                    got == probe, str(got)))


# When each way opens (Ian's split definition for the bike; the badge alone
# for the rest, since main-field-moves), and one item behind each, as the
# census had them wrong: Lake
# Verity's TM38 in Roark's split, Oreburgh Gate B1F's TM01 in Byron's,
# Valor Lakefront's Sun Stone in Wake's, and so on. Five of those balls now
# hold the reward table's items (step 10, 2026-10-07), named here.
FIELD_MOVE_SPLITS = {"Bicycle": "Fantina", "Rock Smash": "Gardenia", "Cut": "Fantina", "Surf": "Byron",
                     "Strength": "Candice", "Rock Climb": "HQ", "Waterfall": "Barry"}
REACH_ANCHORS = [("LAKE_VERITY", "ITEM_LUM_BERRY", "Byron", "Surf"),
                 ("RAVAGED_PATH", "ITEM_LUM_BERRY", "Gardenia", "Rock Smash"),
                 ("ETERNA_CITY", "ITEM_TM83", "Fantina", "Cut"),
                 ("OREBURGH_GATE_B1F", "ITEM_TM20", "Candice", "Strength"),
                 ("VALOR_LAKEFRONT", "ITEM_GANLON_BERRY", "HQ", "Rock Climb"),
                 ("SOLACEON_TOWN", "ITEM_SUN_STONE", "Maylene", "foot"),
                 # Behind a door or an edge that itself needs the move, which
                 # the flood of one map cannot see (walk.py, 2026-12-22).
                 ("FLOAROMA_MEADOW", "ITEM_LEAF_STONE", "Byron", "Surf"),
                 ("ACUITY_LAKEFRONT", "ITEM_REAPER_CLOTH", "HQ", "Rock Climb"),
                 ("MT_CORONET_1F_NORTH_ROOM_1", "ITEM_TM76", "Candice", "Strength"),
                 ("MT_CORONET_4F_ROOMS_1_AND_2", "ITEM_STONE_PLATE", "Barry", "Waterfall"),
                 ("WAYWARD_CAVE_B1F", "ITEM_HABAN_BERRY", "Fantina", "Bicycle"),
                 ("VICTORY_ROAD_B1F", "ITEM_SITRUS_BERRY", "Barry", "Waterfall"),
                 ("AMITY_SQUARE", "ITEM_SPOOKY_PLATE", "Fantina", "foot"),
                 ("VICTORY_ROAD_2F", "ITEM_TM18", "Barry", "Strength")]
# The items the flood cannot reach with every way open, named so a new one
# is noticed and goes on Ian's in-game checklist; the census gives them no
# split. None since Ian's answers of 2026-09-29: Wayward Cave's basement by
# ramp jumps, Amity Square's plate through the ruins' teleporters, Victory
# Road 2F's TM18 (a Max Elixir's ball until 2026-12-22) by a slow-gear ramp jump, and B1F's TM59 once
# waterfalls were read before the collision bit.
UNREACHED = set()


def check_item_reach(results):
    """An item behind water, a waterfall, a Rock Climb wall, a bike path or
    a Rock Smash rock, Cut tree or Strength boulder counts from the split
    the way to it first opens; one on foot keeps its map's; an item on
    several maps under one pickup flag counts once; and the items nothing
    reaches are the named ones. Each way opens when the game's own check
    allows it, the badge it names won (no HM since main-field-moves), with
    Surf where the encounter tool has it."""
    from . import splits
    moves = splits.field_move_splits()
    ok = moves == FIELD_MOVE_SPLITS and moves["Surf"] == splits.surf_split()
    results.append(("each field move opens in the split after its badge is won", ok, str(moves)))
    rows = splits.item_reach()
    got = {(r[1], r[2]): (r[0], r[4]) for r in rows}
    wrong = [(m, i, got.get((m, i))) for m, i, s, n in REACH_ANCHORS if got.get((m, i)) != (s, n)]
    results.append(("an item counts from the split the way to it opens", not wrong,
                    str(wrong) if wrong else f"{len(REACH_ANCHORS)} anchors"))
    unreached = {(r[1], r[2]) for r in rows if r[4] == "unreached"}
    ok = unreached == UNREACHED and all(r[0] is None for r in rows if r[4] == "unreached")
    results.append(("the items nothing reaches are the named ones, with no split", ok,
                    f"new {sorted(unreached - UNREACHED)}, gone {sorted(UNREACHED - unreached)}"
                    if not ok else f"{len(unreached)} named"))
    keys = splits.pickups()
    water = splits._surfable()
    ok = len(rows) == len(keys) and {"TILE_BEHAVIOR_WATER_SEA", "TILE_BEHAVIOR_WATER_RIVER"} <= water \
        and not [n for n in water if "BRIDGE" in n]
    results.append(("each pickup counts once, and only water is surfable", ok,
                    f"{len(rows)} items from {sum(len(m) for _r, m in keys.values())} map copies"))


def check_wild_held_items(results):
    """An evolution's item counts only from where it is found, bought, given
    or won, never from a wild Pokemon that might hold it (Ian, 2026-12-24)."""
    first = pool.evolution_items_first()
    got = {it: first.get("ITEM_" + it) for it in ("METAL_COAT", "MOON_STONE", "DRAGON_SCALE")}
    results.append(("a wild Pokemon's held item opens no evolution: the Metal Coat and the Dragon Scale "
                    "are Byron's, the Moon Stone Fantina's",
                    got == {"METAL_COAT": "Byron", "MOON_STONE": "Fantina", "DRAGON_SCALE": "Byron"}
                    and not pool.reachable(0, "ITEM_METAL_COAT", "Maylene"), str(got)))


# Gifts the census placed by their map's split though the game gates them
# (gates.py, 2026-10-22): (map, item, the split the gift counts from, or
# None for none, and why). The Flame Plate's Hiker was found in the boxes at
# least three times before the cause was fixed.
GATED_GIFTS = [
    ("OREBURGH_MINE_B1F", "ITEM_FLAME_PLATE", "Post", "Hiker hidden until the Arceus event"),
    ("IRON_ISLAND_HOUSE", "ITEM_METAL_COAT", "Byron",
     "Byron, shown with the National Dex, which Rowan's lab gives at the start (2026-12-25)"),
    ("ROUTE_205_NORTH", "ITEM_EVIOLITE", "Gardenia", "the giver stands there until Byron's split ends"),
    ("ROUTE_218_GATE_TO_JUBILIFE_CITY", "ITEM_OLD_ROD", "Roark", "the gate opens from Jubilife; the route needs Surf"),
    ("HEARTHOME_CITY_DP_GYM_LEADER_ROOM", "ITEM_TM65", None, "Diamond and Pearl's gym, which no door leads into"),
    ("ETERNA_CITY_SOUTH_HOUSE", "ITEM_UPGRADE", "Post",
     "Prof. Oak, after the Hall of Fame (Ian, 2026-10-31); Pal Park, which shows him, is Byron's"),
    ("ROUTE_210_SOUTH", "ITEM_OLD_CHARM", "Wake", "Cynthia asks for the SecretPotion"),
    ("CYCLE_SHOP", "ITEM_BICYCLE", "Fantina", "after Team Galactic leaves Eterna"),
    ("UNUSED_OREBURGH_CITY_NORTHWEST_HOUSE_3F", "ITEM_HARD_STONE", None, "only dead warps lead in"),
    ("UNUSED_JUBILIFE_CITY_CONDOMINIUMS_4F", "ITEM_FOCUS_BAND", None, "only dead warps lead in"),
]


def check_gated_gifts(results):
    """A gift counts only from the split the player can get it in: the
    gated gifts above at their splits, and the Flame Plate in no split
    before Stark Mountain's hidden one (the Battle Zone, Galactic's split),
    so no box before it holds one."""
    from . import pool, splits
    got = {}
    for sp, h, item in splits.gifts():
        got.setdefault((h, item), set()).add(sp)
    wrong = [(h, item, want, sorted(map(str, got.get((h, item), ())))) for h, item, want, _why in GATED_GIFTS
             if got.get((h, item)) != {want}]
    results.append(("a gated gift counts from the split its gate opens", not wrong,
                    str(wrong) if wrong else f"{len(GATED_GIFTS)} anchors"))
    stark = [r[0] for r in splits.items() if r[2] == "ITEM_FLAME_PLATE" and r[1] == "STARK_MOUNTAIN_ROOM_2"]
    by_split = pool.items_by_split()
    early = [s for s in pool.SPLITS if "Flame Plate" in by_split[s]]
    ok = stark == ["Galactic"] and early and early[0] == "Galactic"
    results.append(("the Flame Plate is in no box before Stark Mountain's", ok,
                    f"Stark Mountain {stark}; first held in {early[0] if early else None}"))


def check_badge_names(results):
    """A badge check dates from the gym that gives that badge, whether the
    script names it or writes its id. Each gym's own GiveBadge line is the
    evidence: Veilstone gives 2, Pastoria 3 and Hearthome 4."""
    from . import gates
    gyms = {"oreburgh_city_gym": "Roark", "eterna_city_gym": "Gardenia", "veilstone_city_gym": "Maylene",
            "pastoria_city_gym": "Wake", "hearthome_city_gym_leader_room": "Fantina", "canalave_city_gym": "Byron",
            "snowpoint_city_gym": "Candice", "sunyshore_city_gym_room_3": "Volkner"}
    wrong = []
    for stem, gym in gyms.items():
        with open(os.path.join(data.ROOT, "res", "field", "scripts", f"scripts_{stem}.s")) as f:
            given = re.search(r"^\s*GiveBadge\s+(\S+)", f.read(), re.M)
        name = gates._badge(given.group(1)) if given else None
        if gates.BADGE_GYMS.get(name) != gym or gates._badge(name or "") != name:
            wrong.append((gym, given and given.group(1), name))
    results.append(("a badge check dates from the gym that gives the badge", not wrong,
                    str(wrong) if wrong else f"{len(gyms)} gyms, by name and by id"))


def check_prize_counter_dahlia(results):
    """The Game Corner prize counter opens only once Dahlia is beaten, and
    Ian ruled (2026-10-31) that her win counts from Wake's split. Its TMs
    therefore count from the later of their badge's split and Wake's: a TM
    unlocked at two badges is moved up to Wake, one at five keeps Byron's.
    No real prize TM unlocks below four badges today, so the test feeds the
    census a table with an early one."""
    from . import gates, splits
    wake = splits.SPLITS.index("Wake")
    real = splits.sold_once
    splits.sold_once = lambda: {"ITEM_TM24": 2, "ITEM_TM49": 5}
    try:
        placed = {it: sp for sp, t, it in splits.marts.__wrapped__() if t == "GameCornerPrizes"}
    finally:
        splits.sold_once = real
    reads = gates.requirement_split(("defeated", "TRAINER_DUMMY_007")) == wake
    ok = reads and gates.prize_counter_split() == wake \
        and placed.get("ITEM_TM24") == "Wake" and placed.get("ITEM_TM49") == "Byron"
    results.append(("the prize counter's TMs count from Dahlia's win, Wake's split", ok,
                    f"win read at {splits.SPLITS[gates.requirement_split(('defeated', 'TRAINER_DUMMY_007'))]}; "
                    f"counter at {splits.SPLITS[gates.prize_counter_split()]}; "
                    f"two-badge TM at {placed.get('ITEM_TM24')}, five-badge TM at {placed.get('ITEM_TM49')}"))


def check_testkit(results):
    """The test kit adds nothing to the census, since only `make testkit`
    builds it. The filter keeps what a normal build keeps, #else branches
    and other conditionals included; no field script holds a conditional
    other than the kit's, so a new one gets a decision about which branch
    the census reads; and no item or trainer that only a kit block names
    reaches the gifts, the trainer maps or the battled set. The kit block
    does name items (its Rare Candies), so the last part has teeth."""
    from . import splits
    sample = ["a", "#ifdef OXIDE_TESTKIT", "kit", "#ifdef OTHER", "kit2", "#endif", "#else",
              "plain", "#endif", "#ifndef OXIDE_TESTKIT", "b", "#else", "kit3", "#endif",
              "#ifdef OTHER", "c", "#else", "d", "#endif", "e"]
    want = ["a", "plain", "b", "#ifdef OTHER", "c", "#else", "d", "#endif", "e"]
    got = data.without_testkit("\n".join(sample)).split("\n")
    results.append(("the test-kit filter keeps what a normal build keeps", got == want,
                    "sample of nested and #else blocks" if got == want else f"got {got}"))
    kit_files, other = {}, []
    for path in sorted(glob.glob(os.path.join(data.ROOT, "res", "field", "scripts", "*.s"))):
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        heads = [line.split()[:2] for line in raw.split("\n") if line.split()[:1] in (["#if"], ["#ifdef"], ["#ifndef"])]
        if any(h[1:] == [data.TESTKIT] for h in heads):
            kit_files[os.path.basename(path)[:-2]] = (raw, data.without_testkit(raw))
        other += [(os.path.basename(path), " ".join(h)) for h in heads if h[1:] != [data.TESTKIT] or h[0] == "#if"]
    results.append(("no field script has a conditional but the test kit's", not other,
                    f"{len(kit_files)} script(s) with kit blocks" + (f"; others: {other[:3]}" if other else "")))
    maps = {h for h, f in splits.headers().items() if f.get("scriptsArchiveID") in kit_files}
    items, trainers = set(), set()
    for raw, built in kit_files.values():
        items |= set(re.findall(r"\bITEM_\w+", raw)) - set(re.findall(r"\bITEM_\w+", built))
        trainers |= set(re.findall(r"\bTRAINER_\w+", raw)) - set(re.findall(r"\bTRAINER_\w+", built))
    leaked = sorted({i for _s, h, i in splits.gifts() if h in maps and i in items})
    ids = {data.oxide_trainers()[t]["constant"] for t in data.oxide_trainers()} & trainers
    tr_ids = {t for t in data.oxide_trainers() if data.oxide_trainers()[t]["constant"] in ids}
    leaked += sorted(str(t) for t in tr_ids if maps & (splits.trainer_maps().get(t, set())
                                                       | splits.trainer_mentions().get(t, set())))
    leaked += sorted(trainers & data.battled())
    results.append(("nothing only the test kit names reaches the census",
                    "ITEM_RARE_CANDY" in items and not leaked,
                    f"{len(items)} kit-only items, {len(trainers)} kit-only trainers"
                    + (f"; leaked: {leaked[:5]}" if leaked else "")))


def main():
    results = []
    for check in (check_pinned_files, check_set_counts, check_oxide_members,
                  check_fights_resolve, check_sheet_levels,
                  check_league_after_volkner, check_roark, check_megas_folded,
                  check_milestones_resolve,
                  check_split_map, check_split_overrides, check_items_and_marts, check_tm_sources,
                  check_weather, check_yearly_weather, check_item_reach, check_gated_gifts, check_wild_held_items,
                  check_badge_names, check_prize_counter_dahlia, check_testkit):
        check(results)
    width = max(len(label) for label, _, _ in results)
    failed = 0
    for label, ok, note in results:
        failed += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {label:{width}}  {note}")
    print(f"\n{len(results) - failed}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
