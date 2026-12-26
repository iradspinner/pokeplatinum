"""The trainer team builder (build plan item 28): the Trainers tab's model
(trainers.py) and its routes.

    PYTHONPATH=. python3 -m tools.oxide.encounters.test_trainers

It never writes the tree's trainers: every save goes to a scratch copy of
res/trainers/data/ in a temporary folder, through save()'s folder and
registry arguments or a throwaway server pointed there by
OXIDE_TRAINERS_DIR. It checks that nothing in the checkout changed.
"""
import http.client
import json
import os
import re
import subprocess
import sys
import tempfile
import threading

from . import calc_trainers
from . import model
from . import server
from . import trainers


def get(port, path):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    conn.request("GET", path)
    resp = conn.getresponse()
    body = json.loads(resp.read().decode("utf-8") or "{}")
    conn.close()
    return resp.status, body


def check_difficulty(results, root):
    """The difficulty number (Ian, 2026-10-07): average faints plus 40 times
    the losing rate, the scoring track's formula on its store's readings
    (balance/pldifficulty.py). Checked on a small store made up here, because
    the real one changes with every reading of the bosses. A reading counts
    for the trainer whose team it read, the Oxide team's before the study's,
    whichever comes first in the store; one read only on the study's team
    shows that one, marked; one version of Barry is not another; a stale
    reading says so; and a trainer never read has none."""
    def reading(trainer, team, won, faints, stale=None):
        numbers = {"won": won, "clean": 0.5, "faints": faints, "fights": 100}
        return {"label": trainer, "team": team, "source": "made up", "trainer": f"TRAINER_{trainer}", **numbers,
                "unlucky": dict(numbers, faints=faints + 1), "date": "2026-12-24", "stale": stale}
    store = {"about": "", "formula": "", "sections": {}, "fights": {
        "TRAINER_LEADER_GARDENIA": [reading("LEADER_GARDENIA", "study", 0.5, 3.0), reading("LEADER_GARDENIA", "oxide", 0.9, 2.85)],
        "TRAINER_YOUNGSTER_MICHAEL": [reading("YOUNGSTER_MICHAEL", "study", 0.98, 1.29)],
        "rival_route_203": [reading("RIVAL_ROUTE_203_PIPLUP", "oxide", 1.0, 0.0, "its team changed")]}}
    before = os.environ.get("OXIDE_DIFFICULTY_FILE")
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["OXIDE_DIFFICULTY_FILE"] = os.path.join(tmp, "difficulty.json")
        with open(os.environ["OXIDE_DIFFICULTY_FILE"], "w", encoding="utf-8") as f:
            json.dump(store, f)
        rows = {r["stem"]: r.get("difficulty") for r in trainers.summary(root)}
    del os.environ["OXIDE_DIFFICULTY_FILE"]
    if before is not None:
        os.environ["OXIDE_DIFFICULTY_FILE"] = before
    shown = {stem: (d["difficulty"], d["unlucky"], d["team"], bool(d["stale"])) for stem, d in rows.items() if d}
    results.append(("the difficulty is faints plus 40 times the losing rate on the trainer's own "
                    "reading, the study's when it has no other",
                    shown == {"leader_gardenia": (6.85, 7.85, "oxide", False), "youngster_michael": (2.09, 3.09, "study", False),
                              "rival_route_203_piplup": (0.0, 1.0, "oxide", True)}, str(shown)))
    real = trainers.stored_difficulty(root)
    results.append(("every reading in the real store has its very unlucky half",
                    bool(real) and all(v["unlucky"] is not None for v in real.values()), f"{len(real)} trainers read"))


def check_ratings(results, root):
    """The rating, every fight on one scale (Ian, 2026-12-26), from a small
    store made up here: 0 to 100, ranked in its split hardest first, a pair's
    beside its trainers', out of date once the team is no longer the one that
    was read, and none for a fight the store does not have."""
    from ..balance import pldifficulty
    pair = next(p for p in trainers.pair_entries() if p["split"] == "Fantina")
    mark = lambda stem: pldifficulty.mark(trainers.load(root, stem))
    row = lambda won, faints, marks, estimate=False: {"won": won, "faints": faints, "clean": 0.0, "fights": 144,
                                                      "estimate": estimate, "marks": marks}
    store = {"about": "", "date": "2026-12-26", "fights": {
        "leader_roark": row(0.5, 3.0, [mark("leader_roark")]), "youngster_tristan": row(1.0, 0.0, ["another team"]),
        pair["key"]: row(0.0, 6.0, [mark(s) for s in pair["stems"]], True), "nobody_of_that_name": row(1.0, 0.0, ["x"])}}
    before = os.environ.get("OXIDE_RATINGS_FILE")
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["OXIDE_RATINGS_FILE"] = os.path.join(tmp, "ratings.json")
        with open(os.environ["OXIDE_RATINGS_FILE"], "w", encoding="utf-8") as f:
            json.dump(store, f)
        rows = {r["stem"]: r["rating"] for r in trainers.summary(root) if r["rating"]}
        rows.update({p["key"]: p["rating"] for p in trainers.pair_rows(root) if p["rating"]})
    del os.environ["OXIDE_RATINGS_FILE"]
    if before is not None:
        os.environ["OXIDE_RATINGS_FILE"] = before
    shown = {k: (r["score"], r["rank"], r["of"], r["stale"], r["estimate"]) for k, r in rows.items()}
    results.append(("a rating runs from 0 to 100, ranked in its split, and says when its team has changed",
                    shown == {"leader_roark": (90, 1, 2, False, False), "youngster_tristan": (0, 2, 2, True, False),
                              pair["key"]: (100, 1, 1, False, True)}, str(shown)))
    page = open(os.path.join(root, "tools", "oxide", "encounters", "ui", "index.html"), encoding="utf-8").read()
    results.append(("the page shows a rating only through the check that keeps an unbeaten split's hidden",
                    page.count(".rating.score") == 2 and page.count("rateOpen(") >= 3, ""))


def check_read(results, root):
    rows = trainers.summary(root)
    files = [f for f in os.listdir(os.path.join(root, *trainers.DATA)) if f.endswith(".json")]
    results.append(("every trainer file is a row, with its party, split and cap",
                    len(rows) == len(files) and all("party" in r for r in rows)
                    and next(r for r in rows if r["stem"] == "leader_roark")["cap"] == 16,
                    f"{len(rows)} rows"))
    # Ian, 2026-10-07: Barry's three Route 201 rows looked alike. Each
    # version of a fight kept once per starter says whom it is for.
    by = {r["stem"]: r for r in rows}
    hidden = {r["stem"]: r["version"] for r in rows if (r.get("version") or "").startswith("hidden team")}
    versioned = [r for r in rows if r.get("version") and r["stem"] not in hidden]
    results.append(("every version of a starter-kept fight says whom it is for",
                    len(versioned) == 36
                    and by["rival_route_201_turtwig"]["version"] == "if you chose Turtwig"
                    and by["rival_route_201_chimchar"]["version"] == "if you chose Scorbunny"
                    and all(r["version"].startswith("if you chose") for r in versioned)
                    and by["leader_roark"].get("version") is None,
                    f"{len(versioned)} rows"))
    # Cyrus 3's two hidden teams are told apart by name (Ian, 2026-12-22), and
    # Charon's two halves by their digits (Ian, 2026-12-24).
    results.append(("Cyrus 3's and Charon's rows name their hidden team",
                    hidden == {"galactic_boss_cyrus_distortion_world": "hidden team: Blades",
                               "galactic_boss_cyrus_distortion_world_minds": "hidden team: Minds",
                               "scientist_charon_stark_mountain": "hidden team: 015464",
                               "scientist_charon_stark_mountain_second": "hidden team: 329873"}, str(hidden)))
    # Every row carries its difficulty slot (the scorer's reading, or None),
    # and no row carries the retired first scoring system's old fight scale.
    results.append(("each row carries the difficulty slot and no old fight-scale score",
                    all("difficulty" in r and "score" not in r for r in rows), ""))
    d = trainers.detail(root, "leader_roark")
    built = calc_trainers.build_trainer(root, "leader_roark")
    # The moves the tab shows are the file's own, by the calculator's name for
    # each ("Ancient Power"), whatever team the file holds (the Kaizo comb
    # rewrote Roark's on 2026-10-07).
    from . import calc_export
    move_name = calc_export.move_keys(root)
    named = [[move_name.get(mv, mv) for mv in (m.get("moves") or [])]
             for m in trainers.load(root, "leader_roark")["party"]]
    shown = [m["built"]["moves"][:len(n)] for m, n in zip(d["members"], named)]
    results.append(("a team shows what the game builds: Roark's natures, abilities and moves",
                    [m["built"]["nature"] for m in d["members"]] == [s["nature"] for _, s in built]
                    and [m["built"]["ability"] for m in d["members"]] == [s["ability"] for _, s in built]
                    and shown == named and any(named)
                    and d["cap"] == 16 and d["split"] == "Roark",
                    f"{shown[0] if shown else ''}"))
    results.append(("the AI flags listed are the named ones, in bit order",
                    d["all_ai_flags"][0] == "AI_FLAG_BASIC"
                    and not any(f.startswith("AI_FLAG_UNUSED") for f in d["all_ai_flags"]),
                    f"{len(d['all_ai_flags'])} flags"))
    try:
        trainers.load(root, "../x")
        refused = False
    except KeyError:
        refused = True
    results.append(("a stem is a file name, never a path", refused, ""))


def check_listed(results, root):
    """Only trainers the player can battle before the Hall of Fame come up in
    a search (Ian, 2026-12-26, who looked up Byron and found his rematch), and
    the calculator offers the same ones."""
    from ..balance import data as bdata
    from . import alpha
    rows = trainers.listed(root)
    here = {r["stem"] for r in rows}
    results.append(("the list has one Byron, no rematch, nobody without a split, and no team the player never battles",
                    [r["stem"] for r in rows if "byron" in r["label"].lower()] == ["leader_byron"]
                    and not [s for s in here if "rematch" in s] and all(r["split"] in trainers.split_order() for r in rows)
                    and not here & {"camper_drew", "picnicker_cheyenne", "beauty_lindsay", "dummy_051", "dummy_208"},
                    f"{len(rows)} of {len(trainers.stems(root))} files"))
    bosses = {c[len("TRAINER_"):].lower() for f in bdata.fights()["fights"] for c in f["trainers"]}
    alphas = {r["trainer_id"][len("TRAINER_"):].lower() for r in alpha.ordinary(root) if r["split"] != "Post"}
    pairs = {s for p in trainers.pair_rows(root) for s in p["stems"]}
    results.append(("it holds every story boss, every trainer of the Alpha tab and both sides of every pair",
                    bosses | alphas | pairs <= here, f"missing {sorted((bosses | alphas | pairs) - here)[:3]}"))
    ids = calc_trainers._tables(root)["ids"]
    offered = {}
    for by in calc_trainers.all_sets(root).values():
        for name, s in by.items():
            offered.setdefault(s["tr_id"], set()).add(name.split(" Slot")[0])
    results.append(("the calculator offers the same trainers and the Test Trainer, each under one name of its own",
                    set(offered) == {ids["TRAINER_" + s.upper()] for s in here} | {calc_trainers.TEST_ID}
                    and all(len(n) == 1 for n in offered.values())
                    and len({n for names in offered.values() for n in names}) == len(offered), f"{len(offered)} trainers"))
    pal = trainers.pair_detail(root, "dummy_009+dummy_050")
    results.append(("the partner a script names is on the page of the pair they help against (Pal Park)",
                    {t["stem"] for t in pal["partner_teams"]}
                    == {f"dummy_{n:03}" for n in (51, 52, 54, 62, 63, 64)}, ""))


def check_test_trainer(results, root):
    """The Test Trainer (testtrainer.py), through the server: a copy fights as
    its trainer does, an edit is kept unless it has an error, and nothing
    reaches the tree, which main's own check holds."""
    from . import testtrainer
    TEST = testtrainer.STEM
    keys = ("level", "nature", "ability", "gender", "item", "moves", "ivs", "ai")
    differ = []
    for stem in sorted(trainers.fought(root)):
        game = calc_trainers.build_trainer(root, stem)
        copy = calc_trainers.build_trainer(root, TEST, testtrainer._team_of(root, stem))
        if [(n, [s.get(k) for k in keys]) for n, s in game] != [(n, [s.get(k) for k in keys]) for n, s in copy]:
            differ.append(stem)
    results.append(("a team copied to the Test Trainer is the one the game fields, for every trainer",
                    not differ, f"differ: {differ[:3]}"))
    httpd = server.Server(("127.0.0.1", 0), server.Handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def ask(**body):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
        conn.request("POST", "/api/test-trainer", json.dumps(body), {"Content-Type": "application/json"})
        resp = conn.getresponse()
        out = json.loads(resp.read().decode("utf-8"))
        conn.close()
        return resp.status, out
    try:
        first = get(port, "/api/trainers")[1]["test"]
        copied = ask(do="copy", stem="leader_byron")[1]["detail"]
        team = json.loads(json.dumps(copied["data"]))
        team["party"][0]["species"] = "SPECIES_METAGROSS"
        kept = ask(do="keep", data=team)[1]
        bad = json.loads(json.dumps(team))
        bad["party"][0]["level"] = 101
        refused = ask(do="keep", data=bad)[1]
        held = get(port, f"/api/trainer/{TEST}")[1]
        placed = ask(do="place", stem="leader_volkner")[1]
        rainy = ask(do="place", stem="leader_wake")[1]
        tricky = ask(do="place", stem="commander_saturn_galactic_hq")[1]["detail"]
        nobody = ask(do="copy", stem="leader_byron_rematch")[0]     # refused
        back = ask(do="back")[1]["detail"]
    finally:
        httpd.shutdown()
        httpd.server_close()
    results.append(("it starts as Roark's team, and a copy brings the team, the place and its cap",
                    first["test"]["place"] == "leader_roark" and copied["test"]["place"] == "leader_byron"
                    and copied["cap"] == trainers.caps()["Byron"]
                    and [m["species"] for m in copied["data"]["party"]]
                    == [m["species"] for m in trainers.load(root, "leader_byron")["party"]], ""))
    results.append(("an edit is kept at once and the calculator's sets follow; one with an error leaves the last good team",
                    kept["kept"] and "Metagross" in kept["sets"] and not refused["kept"] and refused["findings"]
                    and held["data"]["party"][0]["species"] == "SPECIES_METAGROSS"
                    and held["data"]["party"][0]["level"] <= 100, ""))
    results.append(("another place changes the split and keeps the team, which reads as text; a rematch is no place; "
                    "the team before the copy comes back",
                    placed["detail"]["split"] == "Volkner" and "Metagross" in placed["text"]
                    and "Leader Volkner" in placed["text"] and nobody == 400
                    and back["test"]["place"] == "leader_roark", str(nobody)))
    opens = [[o["kind"] for w in d["weather"] for o in w["opens"]] for d in (rainy["detail"], tricky)]
    results.append(("it opens in the weather and the room of the trainer it stands in for, and its text says so",
                    opens == [["Rain"], ["Trick Room"]] and "Opens in: Rain" in rainy["text"], str(opens)))


def check_sending(results, root):
    """The Test Trainer's team on its way to its branch: once it has been left
    alone, once, and readable from there."""
    from . import testtrainer as X
    testtrainer_file, sent = X.path(), []
    X.stand_in(root, "leader_roark")
    clock = [os.path.getmtime(testtrainer_file)]
    keeper = X.Keeper(sent.append, clock=lambda: clock[0])
    early = keeper.look()
    clock[0] += X.STILL_SECONDS
    went, again = keeper.look(), keeper.look()
    results.append(("a team left alone for a minute is sent, once",
                    not early and went and not again and len(sent) == 1, f"{len(sent)} sent"))
    with tempfile.TemporaryDirectory() as tmp:
        far, near = os.path.join(tmp, "far.git"), os.path.join(tmp, "near")
        subprocess.run(["git", "init", "-q", "--bare", far], check=True)
        subprocess.run(["git", "init", "-q", near], check=True)
        subprocess.run(["git", "-C", near, "remote", "add", "origin", far], check=True)
        real, model.repo_root = model.repo_root, lambda: near
        try:
            none = X.fetched()
            X.send(sent[0])
            X.send(sent[0])
            got = X.fetched()
        finally:
            model.repo_root = real
        commits = subprocess.run(["git", "-C", far, "rev-list", "--count", X.BRANCH], capture_output=True, text=True).stdout.strip()
    results.append(("a cloud thread reads it back from its branch, and the same team is not sent twice",
                    none is None and X.public(got) == sent[0] and commits == "1"
                    and "in the place of Leader Roark" in X.text(root, got), f"{commits} commit"))


def check_move_lists(results, root):
    from . import learnsets
    bidoof = learnsets.lists(root, "SPECIES_BIDOOF", 0, 10)
    results.append(("a Sinnoh line cut from Scarlet and Violet takes Generation 8 from BDSP "
                    "(Bidoof)", bidoof["latest"]["gen"] == 8
                    and "Brilliant Diamond" in bidoof["latest"]["games"]
                    and len(bidoof["latest"]["moves"]) > 20,
                    f"gen {bidoof['latest']['gen']}, {len(bidoof['latest']['moves'])} moves"))
    sinistcha = learnsets.lists(root, "SPECIES_SINISTCHA", 0, 30)
    results.append(("a species added after Generation IV has an empty Generation IV list, and "
                    "Oxide's own list follows Oxide's chain (Sinistcha from Sinistea)",
                    sinistcha["gen4"]["moves"] == [] and sinistcha["latest"]["gen"] == 9
                    and any(e["from"] == "Sinistea" for e in sinistcha["oxide"]), ""))
    politoed = learnsets.lists(root, "SPECIES_POLITOED", 0, 40)
    by_name = lambda lst, n: next((e for e in lst if e["name"] == n), None)
    bubble = by_name(politoed["oxide"], "Bubble")
    results.append(("an earlier stage's move is listed and credited to it (Bubble, as Poliwhirl)",
                    bubble is not None and bubble["from"] == "Poliwhirl"
                    and by_name(politoed["gen4"]["moves"], "Bubble") is not None, ""))
    level_up = [e for e in politoed["oxide"] if e["how"].startswith("Level") and not e["from"]]
    own = [lv for lv, _ in (calc_trainers._raw_species(root, "SPECIES_POLITOED")
                            .get("learnset") or {}).get("by_level") or []]
    results.append(("Oxide's own list stops at the member's level",
                    level_up and max(int(e["how"].split()[1].split(",")[0]) for e in level_up) <= 40
                    and max(own) > 40, f"learns up to {max(own)}"))
    # The lists' order (Ian, 2026-10-29): by level, then by TM number, then
    # tutor and egg; a canon move learned by TM and by level sits with the
    # level-ups, and canon TMs, which carry no number, go by name.
    goth = learnsets.lists(root, "SPECIES_GOTHITELLE", 0, 32)
    hows = [e["how"] for e in goth["oxide"]]
    levels = [int(h.split()[1].rstrip(",")) for h in hows if h.startswith("Level")]
    tms = [int(h.split()[1]) for h in hows if h.startswith("TM ")]
    last_level = max(i for i, h in enumerate(hows) if h.startswith("Level"))
    first_tm = min(i for i, h in enumerate(hows) if h.startswith("TM "))
    gen9 = goth["latest"]["moves"]
    by_tm = [e["name"] for e in gen9 if e["how"] == "TM"]
    charm = next(i for i, e in enumerate(gen9) if e["name"] == "Charm")
    results.append(("the move lists go by level, then TM number, then tutor and egg; a canon move "
                    "also learned by level sits at its level (Gothitelle at 32)",
                    levels == sorted(levels) and tms == sorted(tms) and len(tms) > 5
                    and last_level < first_tm
                    and gen9[charm]["how"].endswith("Level 16")
                    and charm < min(i for i, e in enumerate(gen9) if e["how"] == "TM")
                    and by_tm == sorted(by_tm)
                    and max(i for i, e in enumerate(gen9) if e["how"].startswith("TM"))
                    < min(i for i, e in enumerate(gen9) if e["how"] == "Egg"),
                    f"TMs in order {tms[:6]}"))
    # Level-0 evolution moves (2026-09-28). No species has one yet, so a
    # stand-in: Politoed's learnset with Bounce taught on evolving, and a move
    # it already learns by level also taught on evolving.
    defaults = calc_trainers.default_moves([(0, "MOVE_BOUNCE"), (1, "MOVE_WATER_GUN"),
                                            (5, "MOVE_HYPNOSIS")], 10)
    real_record = learnsets._record
    stand_in = json.loads(json.dumps(calc_trainers._raw_species(root, "SPECIES_POLITOED")))
    by_level = stand_in["learnset"]["by_level"]
    both = next(mv for lv, mv in by_level if 1 < lv <= 40)
    # The pure evolution move must be one Politoed learns at no level (it
    # learns Bounce at 37, which made the first stand-in read as both).
    pure = next(mv for mv in ("MOVE_SPLASH", "MOVE_TELEPORT", "MOVE_METRONOME")
                if mv not in {m for _, m in by_level})
    pure_name = calc_trainers.pokedex.moves(root)[pure]["name"]
    by_level[:0] = [[0, pure], [0, both]]
    learnsets._record = lambda r, sp, form: stand_in if sp == "SPECIES_POLITOED" else real_record(r, sp, form)
    try:
        evo = learnsets.lists(root, "SPECIES_POLITOED", 0, 40)["oxide"]
    finally:
        learnsets._record = real_record
    bounce = by_name(evo, pure_name)
    both_name = (calc_trainers.pokedex.moves(root).get(both) or {}).get("name")
    both_entry = by_name(evo, both_name)
    results.append(("an evolution move (level 0) is never a default move, reads \"On evolving\" in "
                    "the builder's list and sorts first; one also learned by level says both",
                    defaults == ["MOVE_WATER_GUN", "MOVE_HYPNOSIS"]
                    and bounce and bounce["how"] == "On evolving"
                    and evo.index(bounce) < min(i for i, e in enumerate(evo) if e["how"].startswith("Level"))
                    and both_entry and both_entry["how"].startswith("On evolving, level"),
                    f"{bounce and bounce['how']}; {both_entry and both_entry['how']}"))
    ids = learnsets.move_ids(root)
    results.append(("canon moves map to Oxide's, the Generation IV spellings included "
                    "(Faint Attack, Hi Jump Kick)",
                    ids.get("feintattack") == ids.get("faintattack") is not None
                    and ids.get("highjumpkick") is not None, ""))


def check_editor_details(results, root):
    """Ian's asks of 2026-10-29 for the team editor: hover text over a move
    or an ability, natures with their stats, forms by name and shown as the
    game builds them, and a packer that cannot fall behind the game's names."""
    c = trainers.choices(root)
    psybeam, natures = c["move_info"]["MOVE_PSYBEAM"], dict(c["natures"])
    results.append(("the editor gets each move's numbers and description and each ability's "
                    "description, for the hover text",
                    psybeam["power"] == 65 and psybeam["pp"] == 20 and "confused" in psybeam["description"]
                    and c["abilities"]["CUTE_CHARM"].startswith("Contact with the Pok")
                    and "MOVE_NONE" not in c["move_info"], ""))
    results.append(("each nature names the stats it raises and lowers",
                    natures["NATURE_ADAMANT"] == "Adamant (+Atk, -SpA)"
                    and natures["NATURE_TIMID"] == "Timid (+Spe, -Atk)"
                    and natures["NATURE_CALM"] == "Calm (+SpD, -Atk)"
                    and natures["NATURE_HARDY"] == "Hardy (neutral)",
                    natures["NATURE_ADAMANT"]))
    fantina = json.loads(json.dumps(trainers.load(root, "leader_fantina")))
    party = fantina["party"]
    party[0] = dict(party[0], species="SPECIES_ROTOM", form=1, ability=1)
    heat = trainers.detail(root, "leader_fantina", fantina)["members"][0]
    party[0]["form"] = 0
    base = trainers.detail(root, "leader_fantina", fantina)["members"][0]
    results.append(("a form is named in the editor and shown with its own types and stats "
                    "(Rotom Heat is Electric and Fire)",
                    c["form_names"]["SPECIES_ROTOM"] == ["Base", "Heat", "Wash", "Frost", "Fan", "Mow"]
                    and heat["types"] == ["ELECTRIC", "FIRE"] and heat["form_folder"] == "heat"
                    and base["types"] == ["ELECTRIC", "GHOST"] and base["form_folder"] is None,
                    f"{heat['types']} against {base['types']}"))
    # The packer is brought up to date before every pack, and its colour codes
    # never reach the page (the stale packer of 2026-10-29).
    import tempfile
    calls, real_run = [], trainers.subprocess.run

    class Done:
        returncode, stdout, stderr = 1, "", "\x1b[1;31merror:\x1b[0m no such target"
    try:
        with tempfile.TemporaryDirectory() as scratch:
            os.makedirs(os.path.join(scratch, "build"))
            open(os.path.join(scratch, "build", "build.ninja"), "w").close()
            trainers.subprocess.run = lambda cmd, **kw: calls.append(cmd) or Done()
            message = trainers.refresh_packer(scratch)
    except AttributeError as exc:
        message = str(exc)
    finally:
        trainers.subprocess.run = real_run
    results.append(("every pack first rebuilds the packer and its header with ninja, and a "
                    "failure's message carries no colour codes",
                    calls and calls[0][0] == "ninja" and "tools/dataproc/trainerproc" in calls[0]
                    and "generated/trainers.h" in calls[0] and "\x1b" not in message
                    and "no such target" in message, message))


def check_lint(results, root):
    roark = trainers.load(root, "leader_roark")
    clean = trainers.lint(root, roark)

    def with_member(**change):
        d = json.loads(json.dumps(roark))
        d["party"][0].update(change)
        return [f["message"] for f in trainers.lint(root, d) if f["severity"] == "error"]
    choice = json.loads(json.dumps(roark))
    choice["party"][1]["item"] = "ITEM_CHOICE_SCARF"
    lone = dict(json.loads(json.dumps(roark)), double_battle=True)
    lone["party"] = lone["party"][:1]
    mixed = json.loads(json.dumps(roark))
    mixed["party"][2]["moves"] = None
    results.append(("the trainer lint passes Roark and refuses what the packer or the game would "
                    "get wrong", not [f for f in clean if f["severity"] == "error"]
                    and with_member(level=101) and with_member(moves=["MOVE_NOPE"])
                    and with_member(nature="NATURE_COUNT") and with_member(ability=4)
                    and with_member(species="SPECIES_NIDORAN_M", gender="female")
                    and with_member(form=3) and trainers.lint(root, lone)
                    and any("moves or none does" in f["message"] for f in trainers.lint(root, mixed)),
                    ""))
    # A female-only species may be marked female, and a male-only one male
    # (the lint once read FEMALE_ONLY as MALE_ONLY, 2026-10-29).
    results.append(("the lint takes a single-gender species marked with its own gender, and "
                    "refuses the other (Froslass, Tauros)",
                    not with_member(species="SPECIES_FROSLASS", gender="female")
                    and with_member(species="SPECIES_FROSLASS", gender="male")
                    and not with_member(species="SPECIES_TAUROS", gender="male")
                    and with_member(species="SPECIES_TAUROS", gender="female"), ""))
    results.append(("a Choice item is a warning, not an error (Ian, 2026-09-26)",
                    [f["severity"] for f in trainers.lint(root, choice)] == ["warn"], ""))


def check_style(results, root):
    """A save touches only the fields that changed, in the files' own style."""
    party_miss, field_miss = [], []
    folder = trainers.data_dir(root)
    for f in sorted(os.listdir(folder)):
        with open(os.path.join(folder, f), encoding="utf-8") as fh:
            text = fh.read()
        data = json.loads(text)
        vs, ve, indent = trainers.jsonstyle._find_key(text, ["party"])
        if data["party"] and trainers.dump_party(data["party"], indent) != text[vs:ve]:
            party_miss.append(f)
        t = text
        for key in trainers.HEADER_EDITS:
            t = trainers._replace(t, [key], data[key])
        for i, m in enumerate(data["party"]):
            for key, val in m.items():
                t = trainers._replace(t, ["party", i, key], val)
        if t != text:
            field_miss.append(f)
    results.append(("rewriting a whole party reproduces every file's party byte for byte",
                    not party_miss, ", ".join(party_miss[:4])))
    # A file that writes its AI flags on one line, against the files' usual
    # style, is rewritten in that style only when its flags are edited (Jack
    # and Zach did until the Kaizo comb, 2026-10-07; whichever do now).
    one_line = {f for f in os.listdir(folder)
                if re.search(r'"ai_flags": \[[^\n\]]*"AI_FLAG',
                             open(os.path.join(folder, f), encoding="utf-8").read())}
    results.append(("rewriting any field with its own value leaves every file as it was, bar "
                    "those that write their AI flags on one line",
                    set(field_miss) == one_line,
                    f"{', '.join(field_miss[:4]) or 'none'} against {', '.join(sorted(one_line)) or 'none'}"))
    # Two members swapped in the team builder (Ian, 2026-10-29) take their own
    # fields along, a named nature on one and none on the other included, and
    # swapping them back gives the file as it was.
    def parties():
        for f in sorted(os.listdir(folder)):
            if f.endswith(".json"):
                with open(os.path.join(folder, f), encoding="utf-8") as fh:
                    yield f[:-5], json.load(fh)["party"]
    stem = next(s for s, p in parties() if len(p) >= 2 and p[0]["species"] != p[1]["species"]
                and not any("nature" in m for m in p[:2]))
    with open(os.path.join(folder, stem + ".json"), encoding="utf-8") as fh:
        text = fh.read()
    named = json.loads(text)
    named["party"][0]["nature"] = "NATURE_TIMID"
    text1, _ = trainers.edit_text(text, named)
    swapped = json.loads(text1)
    swapped["party"][0], swapped["party"][1] = swapped["party"][1], swapped["party"][0]
    try:
        text2, changed = trainers.edit_text(text1, swapped)
        back, _ = trainers.edit_text(text2, json.loads(text1))
        ok = (changed == ["party: reordered"] and json.loads(text2) == swapped
              and "nature" in json.loads(text2)["party"][1] and back == text1)
        note = f"{stem}: {changed}"
    except trainers.SaveRefused as exc:
        ok, note = False, f"{stem}: {exc}"
    results.append(("swapping two members writes the party in its new order, each member's own "
                    "fields going with it, and swapping back restores the file", ok, note))


def _save_case(root, folder):
    """(stem, member index): a trainer the save check can edit as it means
    to, whatever the teams hold (the Kaizo comb rewrote them on 2026-10-07):
    its first member can drop a level, a member has an IV scale and no
    named nature yet, its AI flags sit one to a line, and its file passes
    the lint as it is. Roark first, when he fits."""
    names = sorted(f[:-5] for f in os.listdir(folder) if f.endswith(".json"))
    for stem in ["leader_roark"] + names:
        text = open(os.path.join(folder, stem + ".json"), encoding="utf-8").read()
        d = json.loads(text)
        party = d.get("party") or []
        idx = next((i for i, m in enumerate(party) if "iv_scale" in m and not m.get("nature")), None)
        if (party and idx is not None and party[0].get("level", 1) > 1 and d.get("ai_flags")
                and not re.search(r'"ai_flags": \[[^\n\]]*"AI_FLAG', text)
                and not any(f["severity"] == "error" for f in trainers.lint(root, d))):
            return stem, idx
    return None, None


def check_save(results, root):
    """Saving, on a scratch copy of the trainers: never the tree's own files."""
    import shutil
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        folder = os.path.join(tmp, "data")
        shutil.copytree(trainers.data_dir(root), folder)
        registry = os.path.join(tmp, "trainers_diverged.json")
        stem, idx = _save_case(root, folder)
        path = os.path.join(folder, stem + ".json")
        with open(path, encoding="utf-8") as f:
            before = f.read()
        d = json.loads(before)
        d["party"][0]["level"] -= 1
        d["party"][idx]["nature"] = "NATURE_ADAMANT"
        flag = next(f for f in ("AI_FLAG_RISKY", "AI_FLAG_PRIORITIZE_EXTREMES", "AI_FLAG_CHECK_HP")
                    if f not in d["ai_flags"])
        d["ai_flags"] = d["ai_flags"] + [flag]
        out = trainers.save(root, stem, d, folder=folder, registry=registry)
        with open(path, encoding="utf-8") as f:
            after = f.read()
        import difflib
        diff = [l for l in difflib.unified_diff(before.splitlines(), after.splitlines(),
                                                lineterm="", n=0)
                if l[:1] in "+-" and not l.startswith(("+++", "---"))]
        lost = [l[1:] for l in diff if l.startswith("-")]
        gained = [l[1:] for l in diff if l.startswith("+")]
        with open(registry, encoding="utf-8") as f:
            reg = json.load(f)
        # The named nature goes in on the line after its member's IV scale.
        lines = after.splitlines()
        at = next((i for i, l in enumerate(lines) if l.strip().startswith('"nature": "NATURE_ADAMANT"')
                   and l in gained), None)
        results.append(("a save writes only what changed: a level, a named nature after the IV "
                        "scale, an AI flag; it packs, and registers the trainer",
                        len(lost) == 2 and len(gained) == 4
                        and at is not None and '"iv_scale"' in lines[at - 1]
                        and out["packer"] in ("packed", None)
                        and set(reg[stem]) == {"party", "ai_flags"},
                        f"{stem}: -{len(lost)} +{len(gained)}, {out['packer']}"))
        bad = json.loads(after)
        bad["party"][0]["level"] = 101
        try:
            trainers.save(root, stem, bad, folder=folder, registry=registry)
            refused = False
        except trainers.SaveRefused:
            refused = True
        # A packer refusal puts the file back as it was.
        real_check = trainers.pack_check
        trainers.pack_check = lambda _root, _folder: (False, "refused on purpose")
        try:
            again = json.loads(after)
            again["party"][0]["level"] -= 1
            trainers.save(root, stem, again, folder=folder, registry=registry)
            restored = False
        except trainers.SaveRefused:
            with open(path, encoding="utf-8") as f:
                restored = f.read() == after
        finally:
            trainers.pack_check = real_check
        results.append(("a save the lint refuses writes nothing, and one the packer refuses is "
                        "put back", refused and restored, ""))


def check_importer(results, root):
    """The base ROM importer leaves a registered trainer's fields alone, the
    header fields included, which it did not before 2026-09-27."""
    import tempfile
    sys.path.insert(0, os.path.join(root, "tools", "oxide"))
    import import_base_rom as ib
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "builder_probe.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write(json.dumps({"name": "X", "class": "TRAINER_CLASS_YOUNGSTER", "items": [],
                                "ai_flags": ["AI_FLAG_BASIC"], "double_battle": False,
                                "party": []}, indent=4))
        vanilla = {"class": "TRAINER_CLASS_YOUNGSTER", "items": [],
                   "ai_flags": ["AI_FLAG_BASIC", "AI_FLAG_EXPERT"], "double_battle": False}
        base = dict(vanilla, ai_flags=["AI_FLAG_EXPERT"])
        free = ib.apply_trainer_diff(path, base, [], vanilla, [], True, [])
        ib.TRAINERS_DIVERGED["builder_probe"] = {"ai_flags": "a test"}
        try:
            kept = not ib.apply_trainer_diff(path, base, [], vanilla, [], True, [])
        finally:
            del ib.TRAINERS_DIVERGED["builder_probe"]
    results.append(("the importer would carry the base ROM's AI flags back, and leaves them "
                    "alone once the trainer is registered", free and kept, ""))
    results.append(("the importer reads the builder's registry beside it",
                    ib.TRAINERS_DIVERGED_FILE.endswith(os.path.join("tools", "oxide",
                                                                    "trainers_diverged.json"))
                    and trainers.registry_path(root) == ib.TRAINERS_DIVERGED_FILE
                    or bool(os.environ.get("OXIDE_TRAINERS_REGISTRY")), ""))


def post(port, path, data):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
    conn.request("POST", path, json.dumps({"data": data}), {"Content-Type": "application/json"})
    resp = conn.getresponse()
    body = json.loads(resp.read().decode("utf-8") or "{}")
    conn.close()
    return resp.status, body


def check_edit_routes(results, root):
    """/preview and a save through the server, pointed at a scratch copy by
    OXIDE_TRAINERS_DIR, as a test server is."""
    import shutil
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        folder = os.path.join(tmp, "data")
        shutil.copytree(trainers.data_dir(root), folder)
        keep = {k: os.environ.get(k) for k in ("OXIDE_TRAINERS_DIR", "OXIDE_TRAINERS_REGISTRY")}
        os.environ["OXIDE_TRAINERS_DIR"] = folder
        os.environ["OXIDE_TRAINERS_REGISTRY"] = os.path.join(tmp, "trainers_diverged.json")
        httpd = server.Server(("127.0.0.1", 0), server.Handler)
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            d = trainers.load(root, "leader_roark")
            d["party"][1]["nature"] = "NATURE_ADAMANT"
            preview = post(port, "/api/trainer/leader_roark/preview", d)
            strong = json.loads(json.dumps(d))
            strong["party"][3]["level"] = 30
            harder = post(port, "/api/trainer/leader_roark/preview", strong)
            post_trainer = get(port, "/api/trainer/cameraman_tevin_rematch_1")
            bad = json.loads(json.dumps(d))
            bad["party"][0]["level"] = 0
            refused = post(port, "/api/trainer/leader_roark", bad)
            saved = post(port, "/api/trainer/leader_roark", d)
        finally:
            httpd.shutdown()
            httpd.server_close()
            for k, v in keep.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        with open(os.path.join(folder, "leader_roark.json"), encoding="utf-8") as f:
            written = json.load(f)
    results.append(("/preview rebuilds an unsaved team (Geodude Adamant) and writes nothing",
                    preview[0] == 200 and preview[1]["detail"]["members"][1]["built"]["nature"]
                    == "Adamant", str(preview[0])))
    results.append(("a save through the server refuses a lint error with its findings (409) and "
                    "writes a good team", refused[0] == 409 and refused[1]["findings"]
                    and saved[0] == 200 and written["party"][1].get("nature") == "NATURE_ADAMANT",
                    f"{refused[0]} {saved[0]}"))
    results.append(("a stronger unsaved team previews too (its fourth member at 30), and a Post trainer "
                    "with no cap opens; no preview or team carries the retired estimate",
                    harder[0] == 200 and harder[1]["detail"]["members"][3]["file"]["level"] == 30
                    and post_trainer[0] == 200 and post_trainer[1].get("cap") is None
                    and "estimate" not in preview[1] and "estimate" not in post_trainer[1],
                    f"{harder[0]} {post_trainer[0]}"))


SOMNU, MOIRA = "galactic_grunt_lake_verity_3", "galactic_grunt_lake_verity_4"
LAKE_PAIR = f"{SOMNU}+{MOIRA}"


def check_pairs(results, root):
    """Two trainers fought as one double (Ian, 2026-09-28), from the balance
    track's finder: a row per pair, both teams in one view, and a save that
    writes both or neither, on a scratch copy of the trainers."""
    import shutil
    import tempfile
    entries = trainers.pair_entries()
    rows = trainers.pair_rows(root)
    files = set(trainers.stems(root))
    unmatched = sorted({st for p in entries for st in p["stems"] if st not in files})
    results.append(("every pair the finder names has a row, so the tab and the scores agree "
                    "on which trainers fight together",
                    len(rows) == len(entries) and not unmatched,
                    f"{len(rows)} rows for {len(entries)} pairs"
                    + (f"; no file for {', '.join(unmatched[:4])}" if unmatched else "")))
    find = lambda *names: next((r for r in rows if all(n in r["label"] for n in names)), None)
    # Officers Tyche and Hermes are met twice since Ian named the Veilstone
    # pair after them (2026-10-29), so the Spear Pillar row is found by its file.
    tyche = next((r for r in rows if "galactic_grunt_spear_pillar_1" in r["stems"]), None)
    somnu, maya = find("Somnu", "Moira"), find("Maya", "Dennis")
    results.append(("Ian's three pairs are one row each: Tyche and Hermes (scripted), Somnu and "
                    "Moira (eye contact, Candice's split), Maya and Dennis (Maylene's split)",
                    tyche and tyche["how"] == "scripted" and somnu and somnu["how"] == "eye contact"
                    and somnu["split"] == "Candice" and maya and maya["split"] == "Maylene"
                    and all(len(r["parties"]) == 2 and all(r["parties"]) for r in (tyche, somnu, maya)),
                    ", ".join(r["label"] for r in (tyche, somnu, maya) if r)))
    ashlee = [r for r in rows if "ranger_ashlee" in r["stems"]]
    tag = next((r for r in rows if r["how"] == "tag" and "jubilife" in r["key"]), None)
    results.append(("a trainer in two pairs is in both rows (Ranger Ashlee), and a tag battle "
                    "names the partner beside the player (Dawn or Lucas at Jubilife)",
                    len(ashlee) == 2 and tag and any("Dawn" in n for n in tag["partners"])
                    and any("Lucas" in n for n in tag["partners"]),
                    f"{len(ashlee)} rows for Ashlee"))
    # A partner walks with the player through five caves, and their doubles
    # start by eye contact. Ian read Stark Mountain's pairs as his six against
    # eight (2026-12-24) because only a tag battle named the partner.
    walked = [r for r in rows if r["how"] == "eye contact" and r["partners"]]
    abel = trainers.pair_detail(root, "ace_trainer_abel+ace_trainer_monique")
    with open(os.path.join(os.path.dirname(trainers.__file__), "ui", "index.html"), encoding="utf-8") as f:
        page = f.read()
    how = page[page.index("function pairHow(p)"):page.index("function trainerRow(")]
    results.append(("a pair met beside a partner names the partner and shows their team, in a cave "
                    "as in a tag battle (Buck in Stark Mountain)",
                    len(walked) >= 20 and any("Buck" in n for n in abel["partners"])
                    and [t["stem"] for t in abel["partner_teams"]] == ["buck_stark_mountain"]
                    and len(abel["partner_teams"][0]["party"]) >= 3
                    and how.count("beside you") == 2 and 'class="tag partner"' in page
                    and not trainers.pair_detail(root, LAKE_PAIR)["partner_teams"],
                    f"{len(walked)} eye contact pairs beside a partner"))
    d = trainers.pair_detail(root, LAKE_PAIR)
    results.append(("a pair's view holds both teams, each with its members",
                    [s["stem"] for s in d["sides"]] == [SOMNU, MOIRA]
                    and all(s["members"] for s in d["sides"])
                    and d["split"] == "Candice", str([len(s["members"]) for s in d["sides"]])))

    with tempfile.TemporaryDirectory() as tmp:
        folder = os.path.join(tmp, "data")
        shutil.copytree(trainers.data_dir(root), folder)
        registry = os.path.join(tmp, "trainers_diverged.json")
        read = lambda st: open(os.path.join(folder, st + ".json"), encoding="utf-8").read()
        somnu_before, moira_before = read(SOMNU), read(MOIRA)
        moira = json.loads(moira_before)
        moira["party"][0]["level"] = moira["party"][0]["level"] + 1
        out = trainers.pair_save(root, LAKE_PAIR, {MOIRA: moira}, folder=folder, registry=registry)
        with open(registry, encoding="utf-8") as f:
            reg = json.load(f)
        results.append(("saving one side of a pair writes that trainer's file only",
                        read(SOMNU) == somnu_before and read(MOIRA) != moira_before
                        and set(out) == {MOIRA} and set(reg) == {MOIRA}, str(list(reg))))
        moira_saved = read(MOIRA)
        bad = json.loads(somnu_before)
        bad["party"][0]["level"] = 0
        again = json.loads(moira_saved)
        again["party"][0]["level"] = again["party"][0]["level"] + 1
        try:
            trainers.pair_save(root, LAKE_PAIR, {SOMNU: bad, MOIRA: again}, folder=folder, registry=registry)
            lint_refused = None
        except trainers.SaveRefused as exc:
            lint_refused = exc
        results.append(("a lint error on one side writes neither team, and its findings name "
                        "their side", lint_refused is not None and read(SOMNU) == somnu_before
                        and read(MOIRA) == moira_saved
                        and any(f.get("stem") == SOMNU for f in lint_refused.findings), ""))
        # The packer refuses the second side after the first was written: the
        # first is put back, file and registry, so nothing is half-saved.
        real_check, calls = trainers.pack_check, []

        def second_refused(_root, _folder):
            calls.append(1)
            return (False, "refused on purpose") if len(calls) == 2 else (True, "")
        trainers.pack_check = second_refused
        reg_before = open(registry, encoding="utf-8").read()
        good_somnu = json.loads(somnu_before)
        good_somnu["party"][0]["level"] = good_somnu["party"][0]["level"] + 1
        try:
            trainers.pair_save(root, LAKE_PAIR, {SOMNU: good_somnu, MOIRA: again},
                               folder=folder, registry=registry)
            packer_refused = False
        except trainers.SaveRefused:
            packer_refused = True
        finally:
            trainers.pack_check = real_check
        results.append(("when the packer refuses the second side, the first is put back, file "
                        "and registry", packer_refused and len(calls) == 2
                        and read(SOMNU) == somnu_before and read(MOIRA) == moira_saved
                        and open(registry, encoding="utf-8").read() == reg_before, ""))
        try:
            trainers.pair_save(root, LAKE_PAIR, {"leader_roark": moira}, folder=folder, registry=registry)
            stray = False
        except trainers.SaveRefused:
            stray = True
        results.append(("a pair refuses an edit to a trainer outside it", stray, ""))

    # The routes, against a scratch copy as a test server is.
    with tempfile.TemporaryDirectory() as tmp:
        folder = os.path.join(tmp, "data")
        shutil.copytree(trainers.data_dir(root), folder)
        keep = {k: os.environ.get(k) for k in ("OXIDE_TRAINERS_DIR", "OXIDE_TRAINERS_REGISTRY")}
        os.environ["OXIDE_TRAINERS_DIR"] = folder
        os.environ["OXIDE_TRAINERS_REGISTRY"] = os.path.join(tmp, "trainers_diverged.json")
        httpd = server.Server(("127.0.0.1", 0), server.Handler)
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            listing = get(port, "/api/trainers")
            one = get(port, "/api/pair/" + LAKE_PAIR)
            # The page encodes the key, so "+" arrives as %2B.
            encoded = get(port, "/api/pair/" + LAKE_PAIR.replace("+", "%2B"))
            missing = get(port, "/api/pair/no_such+pair")
            moira = trainers.load(root, MOIRA)
            moira["party"][0]["level"] += 1
            preview = post(port, f"/api/pair/{LAKE_PAIR}/preview", {MOIRA: moira})
            bad = json.loads(json.dumps(moira))
            bad["party"][0]["level"] = 0
            refused = post(port, f"/api/pair/{LAKE_PAIR}", {SOMNU: trainers.load(root, SOMNU), MOIRA: bad})
            saved = post(port, f"/api/pair/{LAKE_PAIR}", {MOIRA: moira})
        finally:
            httpd.shutdown()
            httpd.server_close()
            for k, v in keep.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
    results.append(("the routes: /api/trainers lists the pairs, /api/pair/<key> is both teams (an "
                    "unknown pair a 404), /preview rebuilds one side, and a save refuses a lint "
                    "error (409) and writes a good one",
                    listing[0] == 200 and len(listing[1].get("pairs") or []) == len(rows)
                    and one[0] == 200 and len(one[1]["sides"]) == 2 and missing[0] == 404
                    and encoded[0] == 200
                    and preview[0] == 200 and list(preview[1]["sides"]) == [MOIRA]
                    and refused[0] == 409 and saved[0] == 200
                    and list(saved[1]["changed"]) == [MOIRA],
                    f"{one[0]} {missing[0]} {preview[0]} {refused[0]} {saved[0]}"))


def check_routes(results):
    httpd = server.Server(("127.0.0.1", 0), server.Handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        listing = get(port, "/api/trainers")
        one = get(port, "/api/trainer/leader_roark")
        missing = get(port, "/api/trainer/no_such_trainer")
        lists = get(port, "/api/trainer-moves?species=SPECIES_NOSEPASS&level=15")
        bad = get(port, "/api/trainer-moves?species=SPECIES_NOPE")
        sprites = {}
        for form in ("", "?form=heat", "?form=nope"):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
            conn.request("GET", "/api/sprite/rotom/male_front" + form)
            resp = conn.getresponse()
            sprites[form] = (resp.status, resp.read())
            conn.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
    results.append(("a form's sprite is its own sheet, and an unknown form falls back to the "
                    "species' (Rotom Heat)",
                    all(s == 200 for s, _ in sprites.values())
                    and sprites["?form=heat"][1] != sprites[""][1]
                    and sprites["?form=nope"][1] == sprites[""][1],
                    " ".join(str(s) for s, _ in sprites.values())))
    results.append(("/api/trainers lists them in split order's terms, and /api/trainer/<stem> "
                    "is one team; an unknown stem is a 404",
                    listing[0] == 200 and listing[1]["splits"][0] == "Roark"
                    and listing[1]["caps"]["Roark"] == 16
                    and one[0] == 200
                    and len(one[1]["members"]) == len(trainers.load(model.repo_root(), "leader_roark")["party"])
                    and missing[0] == 404, f"{listing[0]} {one[0]} {missing[0]}"))
    results.append(("/api/trainer-moves gives the three lists apart; an unknown species is a 404",
                    lists[0] == 200 and {"oxide", "gen4", "latest"} <= set(lists[1])
                    and lists[1]["level"] == 15 and bad[0] == 404, f"{lists[0]} {bad[0]}"))


def main():
    results = []
    root = model.repo_root()
    scratch = tempfile.TemporaryDirectory()          # never the Test Trainer Ian has
    os.environ["OXIDEX_TEST_TRAINER"] = os.path.join(scratch.name, "test-trainer.json")
    before = subprocess.run(["git", "status", "--porcelain"], cwd=root,
                            capture_output=True, text=True).stdout
    check_read(results, root)
    check_listed(results, root)
    check_test_trainer(results, root)
    check_sending(results, root)
    check_difficulty(results, root)
    check_ratings(results, root)
    check_move_lists(results, root)
    check_editor_details(results, root)
    check_lint(results, root)
    check_style(results, root)
    check_save(results, root)
    check_importer(results, root)
    check_edit_routes(results, root)
    check_pairs(results, root)
    check_routes(results)
    after = subprocess.run(["git", "status", "--porcelain"], cwd=root,
                           capture_output=True, text=True).stdout
    results.append(("nothing in the checkout changed", before == after, ""))

    width = max(len(l) for l, _, _ in results)
    failed = 0
    for label, ok, note in results:
        failed += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {label:{width}}  {note}")
    print(f"\n{len(results) - failed}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
