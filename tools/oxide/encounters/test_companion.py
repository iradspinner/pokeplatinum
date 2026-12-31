"""The run companion (companion.py), on made-up runs.

    PYTHONPATH=. python3 -m tools.oxide.encounters.test_companion

Every reading is test_savefile's save handed over as the game's, and the run
file is a temporary one (OXIDEX_COMPANION), as is the folder for the copies of
each fight (OXIDEX_FIGHTS), so nothing touches a real run.
The ratings and notes go to the same scratch folder (OXIDE_ALPHA_DIR).
"""
import contextlib
import datetime
import http.client
import io
import json
import os
import re
import struct
import sys
import tempfile
import threading

from . import alpha
from . import alphanotes
from . import battlelog as B
from . import companion as C
from . import model
from . import savefile as S
from . import server
from . import test_savefile as T
from . import trainers
from .test_battlelog import with_log
from ..balance import required

ROOT = model.repo_root()
V = S._vars_layout()["values"]


def beaten(*constants):
    return [V["TRAINER_DEFEATED_FLAGS_START"] + alpha._trainer_ids(ROOT)[c] for c in constants]


def mon(pid, species="SPECIES_STARLY", level=10, hp=20, item=None):
    """A party record with this much of 20 HP left."""
    raw = bytearray(T.record(pid, T.species_id(species), [T.move_id("MOVE_TACKLE")],
                             T.ability_id("ABILITY_KEEN_EYE"), exp=level ** 3, party_level=level,
                             met=S._tables()["places"].index("Route 201")))
    stats = bytearray(S._decode(bytes(raw[S.BOX_RECORD:]), pid))
    struct.pack_into("<HH", stats, 6, hp, 20)
    raw[S.BOX_RECORD:] = S._decode(bytes(stats), pid)
    return bytes(raw)


def save(party=(), split=0, badges=0, bag=(), log=(), **kw):
    raw = bytearray(T.make_save(list(party) or [mon(1)], kw.pop("boxed", {}), split=split, badges=badges,
                                normal_counters=(1, 0), box_size=T.BOX_SIZE_30, **kw))
    at = S.PARTY_AT + S._entry_body(8 + 6 * S.PARTY_RECORD)
    for i, (item, n) in enumerate(bag):
        struct.pack_into("<HH", raw, at + 4 * i, S._tables()["items"].index(item), n)
    size = T.NORMAL_SIZE - S.FOOTER_SIZE
    raw[size:T.NORMAL_SIZE] = T.footer(bytes(raw[:size]), 0, 1, 1, T.NORMAL_SIZE)
    return with_log(bytes(raw), B.pack_copy(list(log))) if log else bytes(raw)


def reading(data, header="ROUTE_204_SOUTH", at=None, battle=None, torn=False):
    return {"at": "2026-12-22T01:00:00", "save_bytes": data, "torn": torn, "battle": battle,
            "map": {"id": 0, "header": "MAP_HEADER_" + header, "x": (at or (0, 0))[0], "z": (at or (0, 0))[1],
                    "facing": "south", "on_field": at is not None, "event_running": False}}


def fight(ids, party, foe="SPECIES_CRANIDOS"):
    """A battle as livegame gives it, the player's party as `party` records."""
    return {"inBattle": True, "turn": 3, "trainer_ids": ids,
            "player_party": [S.read_mon(m, f"party {i + 1}") for i, m in enumerate(party)],
            "enemyActive": [{"species": T.species_id(foe), "level": 16, "currentHp": 9, "maxHp": 40}]}


class Game:
    """Hands out one reading after another."""

    def __init__(self):
        self.next = None
        self.c = C.Companion(game=lambda: self.next, saved=lambda: None)

    def show(self, *a, **kw):
        self.next = reading(*a, **kw)
        self.c.tick()
        return self.c.view({})


def main():
    results = []
    check = lambda what, ok: results.append((what, bool(ok)))
    folder = tempfile.mkdtemp()
    os.environ["OXIDEX_COMPANION"] = os.path.join(folder, "run.json")
    os.environ["OXIDEX_ITEMS"] = os.path.join(folder, "items.json")
    os.environ["OXIDE_ALPHA_DIR"] = folder
    os.environ["OXIDEX_FIGHTS"] = folder
    ids = alpha._trainer_ids(ROOT)

    # The order file against the tree it is written from.
    fights = C.order()
    listed = {c for f in fights for c in f["constants"]}
    check("every trainer in the order exists", listed <= set(ids))
    check("every story boss is in the order", {k for k in C._story()} == {f["key"] for f in fights if f["kind"] == "boss"})
    check("every win marker is a real badge, flag or variable", all(
        m.get("flag", m.get("var", "VARS_START")) in V and m.get("badge", 0) < 8
        for f in fights if "won" in f for m in f["won"].get("all", [f["won"]])))
    order = {}
    for f in fights:
        for c in f["constants"]:
            order.setdefault(c, f["split"])
    must = {(r[0], r[2]) for r in required.report()[0] if r[4] == "required" and "turns or walks" not in r[5]}
    missing = sorted(c for s, c in must if c not in order)
    check(f"every trainer the story path cannot pass is in the order {missing or ''}", not missing)
    ranks = [C.SPLITS.index(f["split"]) for f in fights]
    check("the splits run in order", ranks == sorted(ranks))
    # A new game sets flags of its own, hiding people the story brings in later.
    with open(os.path.join(ROOT, "res", "field", "scripts", "scripts_init_new_game.s"), encoding="utf-8") as f:
        text = f.read()
    start = [V[n] for n in re.findall(r"^\s*SetFlag (\w+)", text, re.M)]
    started = {n: int(v) for n, v in re.findall(r"^\s*SetVar (VAR_\w+), (\d+)$", text, re.M) if n in V}
    new = [(f["key"], s) for f, s in C.standing(C.Save(save(flags=start, variables=started))) if s != "open"]
    check(f"a new game has won nothing {new or ''}", len(start) > 50 and not new)

    # The next fight moves on by itself.
    g = Game()
    v = g.show(save(variables={"VAR_PLAYER_STARTER": T.species_id("SPECIES_TURTWIG")}))
    check("a new run starts at Barry 1, one team, for the starter chosen",
          v["next"]["key"] == "barry_1" and [t["stem"] for t in v["next"]["teams"]] == ["rival_route_201_turtwig"])
    v = g.show(save(variables={"VAR_FOLLOWER_RIVAL_STATE": 2, "VAR_ROUTE_202_STATE": 1}))
    check("a script's win moves it on", v["next"]["label"] == "Bug Catcher Joey")
    v = g.show(save(variables={"VAR_FOLLOWER_RIVAL_STATE": 2, "VAR_ROUTE_202_STATE": 1},
                    flags=beaten("TRAINER_DUMMY_238")))
    check("a trainer's own flag moves it on", v["next"]["label"] == "Youngster Tristan")
    v = g.show(save(split=1, badges=1))
    check("a badge passes every fight before it, the unseen ones named",
          v["next"]["key"] == "phobos_deimos_1" and "Lass Natalie" in v["passed"])
    # Cyrus 3 has two hidden teams, and a save meets one (Ian, 2026-12-22). The
    # page shows both until a Pokemon that only the real one has comes out.
    cyrus = next(f for f in fights if f["key"] == "cyrus_3")
    ahead = C.fight_view(cyrus, {})
    check("Cyrus 3 shows both hidden teams, as one single battle against six",
          len(ahead["teams"]) == 2 and ahead["hidden"] and not ahead["double"] and ahead["size"] == 6)
    check("a team carries its trainer's AI flags",
          all(t["ai"] and set(t["ai"]) <= set(trainers.ai_flags(C._root())) for t in ahead["teams"]))
    minds = ids["TRAINER_GALACTIC_BOSS_CYRUS_DISTORTION_WORLD_MINDS"]
    seen = [[t["stem"].endswith("_minds") for t in C._in_fight(fight([minds], [], f"SPECIES_{x}"), {})["teams"]]
            for x in ("DUSKNOIR", "GYARADOS", "PALKIA", "GYARADOS")]
    C._in_fight(None, {})
    again = C._in_fight(fight([minds], [], "SPECIES_DUSKNOIR"), {})
    check("the page keeps his team secret until Palkia is out, then shows it to the end",
          seen == [[False, True], [False, True], [True], [True]] and len(again["teams"]) == 2 and again["hidden"])
    C._in_fight(None, {})
    # Charon's six are drawn from two teams place by place (Ian, 2026-12-24),
    # so one Pokemon out never rules the other team out.
    charon = C.fight_view(next(f for f in fights if f["key"] == "charon"), {})
    out = C._in_fight(fight([ids["TRAINER_SCIENTIST_CHARON_STARK_MOUNTAIN"]], [], "SPECIES_NIHILEGO"), {})
    check("Charon shows both halves before the battle and all through it, as one battle against six",
          charon["mixed"] and charon["size"] == 6 and len(charon["teams"]) == len(out["teams"]) == 2 and out["mixed"])
    C._in_fight(None, {})
    table = dict((f["key"], s) for f, s in C.standing(C.Save(save(
        split=8, badges=0x7F, flags=beaten("TRAINER_GALACTIC_GRUNT_MT_CORONET_TUNNEL_ROOM_1")))))
    check("one way up Mt. Coronet drops the other",
          table["TRAINER_GALACTIC_GRUNT_MT_CORONET_3F_1"] == "skipped"
          and table["TRAINER_GALACTIC_GRUNT_MT_CORONET_TUNNEL_ROOM_2"] == "open")
    v = g.show(save(split=12, badges=0xFF, flags=[V[f"FLAG_DEFEATED_{n}"] for n in
                                                 ("AARON", "BERTHA", "FLINT", "LUCIAN", "CYNTHIA")]))
    check("after the Champion no fight is left", v["next"] is None and v["caps"]["next"] is None)

    # The caps.
    v = g.show(save([mon(1, level=21)], split=1, badges=1))
    honour = next(h for h in S.honour_caps() if h["split"] == "Gardenia")
    check("the cap in force is the mini-boss's, then the split's",
          v["caps"]["now"]["cap"] == honour["cap"] and v["caps"]["next"]["cap"] == 26)
    check("a Pokemon over it is marked", v["team"][0]["over"])

    # Faints.
    os.remove(C.run_path()) if os.path.exists(C.run_path()) else None
    g, roark = Game(), ids["TRAINER_LEADER_ROARK"]
    up, down = [mon(1), mon(2)], [mon(1), mon(2, hp=0)]
    g.show(save(up), battle=fight([roark], up))
    v = g.show(save(up), battle=fight([roark], down))
    check("a faint is noted as it happens, with who caused it",
          [(f["personality"], f["against"], f["by"]) for f in v["faints"]] == [(2, "Leader Roark", "Lv 16 Cranidos")])
    check("it is dead in the team and the Fragsheet", v["team"][1]["dead"] and
          next(r for r in v["frags"] if r["personality"] == 2)["dead"] and not v["team"][0]["dead"])
    check("the battle being fought is shown with its team",
          v["battle"]["label"] == "Roark" and v["battle"]["foes"][0]["name"] == "Cranidos"
          and len(v["battle"]["teams"][0]["members"]) == 5 and not v["battle"]["double"])
    one = C._in_fight(fight([ids["TRAINER_LEADER_VOLKNER"]], up), None)
    check("a double against one trainer reads as a double, with its team once",
          one["double"] and [t["label"] for t in one["teams"]] == ["Leader Volkner"])
    record = {"trainer_a": roark, "turns": 9, "player": [T.species_id("SPECIES_STARLY")] * 2,
              "player_pid8": [1, 2], "player_levels": [10, 10], "opponents": [T.species_id("SPECIES_LILEEP")],
              "opponent_levels": [15], "ko_of_opponent": [0], "ko_of_player": [B.NONE, 0]}
    v = g.show(save(down, log=[record]))
    check("the battle log corrects who landed the blow, still one faint",
          [(f["by"], f["sure"]) for f in v["faints"]] == [("Lv 15 Lileep", True)])
    check("the Fragsheet counts the knock-out", [(r["kos"], r["battles"]) for r in v["frags"][:1]] == [(1, 1)])
    v = g.show(save([mon(1), mon(2)], log=[record]))
    check("healing it does not bring it back, and a battle is counted once",
          v["team"][1]["dead"] and len(v["battles"]) == 1)
    again = Game()
    v = again.show(save([mon(1), mon(2)]))
    check("the notes outlive the server and the game's own log", v["team"][1]["dead"] and len(v["battles"]) == 1)
    again.c.spare(2, True)
    check("Ian can say it is not dead", not again.c.view({})["team"][1]["dead"])
    v = again.show(save(down))
    check("and a later faint kills it again", v["team"][1]["dead"])

    # Barry 1, the one fight nothing dies in, then a faint that does count.
    os.remove(C.run_path())
    g, barry = Game(), ids["TRAINER_RIVAL_ROUTE_201_TURTWIG"]
    g.show(save(up), battle=fight([barry], up))
    v = g.show(save(up), battle=fight([barry], down))
    check("a faint in Barry 1 is noted and kills nothing", not v["faints"][0]["counts"] and not v["team"][1]["dead"])
    v = g.show(save(up))
    v = g.show(save(down))
    check("nor as its HP reaches the save data", not v["team"][1]["dead"])
    g.show(save(up), battle=fight([], up))
    v = g.show(save(up), battle=fight([], down))
    check("a later wild faint does", v["team"][1]["dead"] and v["faints"][0]["against"] == "a wild Pokémon")
    v = g.show(save([mon(7)], boxed={(30, 1): mon(8)[:S.BOX_RECORD]}))
    check("a Pokemon in the graveyard box is dead", v["box"][0]["dead"])

    # Readings to be careful with.
    g.next = reading(save([mon(9)]), torn=True)
    g.c.tick()
    check("a torn reading keeps the last party", g.c.view({})["team"][0]["personality"] == 7)
    g.next = None
    g.c.tick()
    v = g.c.view({})
    check("a closed game keeps its last moment up", v["source"] == "closed" and v["team"][0]["personality"] == 7)
    check("nothing at all reads as not ready", Game().c.view({}) == {"source": None, "at": None, "error": None, "ready": False})
    check("and says so in words", "no game answers" in C.text(Game().c.view({})))

    # The items: real rows, laid out by hand so the half-minute build is not needed.
    flags = C.bsplits.flag_values()
    ball = lambda name, header, zone, needs=(): {
        "id": f"flag:{flags[name]}", "item": "ITEM_POTION", "label": name, "how": "ball", "map": header, "zone": zone,
        "flags": [flags[name]], "split": "Roark", "needs": list(needs), "where": "", "table": None, "unsure": False}
    north = "FLAG_OBTAINED_ROUTE_204_NORTH_TM09"
    rows = [ball(north, "ROUTE_204_NORTH", "Route 204"),
            ball("FLAG_OBTAINED_ROUTE_204_SOUTH_SEA_INCENSE", "ROUTE_204_SOUTH", "Route 204", ["Surf"])
            if "FLAG_OBTAINED_ROUTE_204_SOUTH_SEA_INCENSE" in flags else None,
            dict(ball(north, "", "Route 204"), id="shop", how="shop", item="ITEM_ANTIDOTE", flags=[], badges=None)]
    g = Game()
    g.c._items = {"rows": {r["id"]: r for r in rows if r}}
    view = lambda v: {i["id"]: i for i in v["place"]["items"]}
    # School Kid Nani (321) stands on the road itself, so she is beaten before
    # the way to the item opens at all. The ones left are off the road.
    v = view(g.show(save(split=1, badges=1, flags=beaten("TRAINER_DUMMY_321"))))
    here = v[f"flag:{flags[north]}"]
    check("a trainer in the way of an item is named", here["beat_one"] == ["Aroma Lady Taylor", "Twins Liv & Liz"]
          or set(here["beat_one"]) == {"Aroma Lady Taylor", "Twins Liv & Liz"})
    v = view(g.show(save(split=1, badges=1, flags=beaten("TRAINER_DUMMY_321", "TRAINER_AROMA_LADY_TAYLOR"))))
    check("and once one is beaten it is within reach", v[f"flag:{flags[north]}"]["ready"])
    v = view(g.show(save(split=1, badges=1, flags=[flags[north]])))
    check("a picked-up item is taken", v[f"flag:{flags[north]}"]["had"])
    for r in rows[1:2]:
        if r:
            check("a field move he lacks is named with its badge",
                  v[r["id"]]["needs"] == [{"move": "Surf", "badge": "Fen Badge"}])
            v = view(g.show(save(split=5, badges=0x1F)))
            check("and dropped once he has the badge", not v[r["id"]]["needs"])
    g.show(save(bag=[("ITEM_POTION", 1)]))
    v = view(g.show(save(bag=[("ITEM_POTION", 1), ("ITEM_ANTIDOTE", 1)])))
    check("a purchase here is ticked as it lands in the bag", v["shop"]["had"])
    check("the bag reads by name", S.bag(save(bag=[("ITEM_POTION", 3)])) == {"ITEM_POTION": 3})
    v = g.show(save(), header="ROUTE_201")
    check("a capture met here spends the encounter", v["place"]["encounters"][0]["spent"]
          and not g.show(save(), header="ROUTE_202")["place"]["encounters"][0]["spent"])
    text = C.text(v)
    check("the words hold the team, the next fight and the place",
          all(w in text for w in ("TEAM", "NEXT: Barry 1", "PLACE: Route 201", "KNOCK-OUTS", "BOX")))

    # The checks and the notes that came over from the Alpha tab.
    index = C.checks_index()
    bosses = [f for f in fights if f["kind"] == "boss"]
    unrated = [f["key"] for f in bosses if not all(index["rows"].get(c, {}).get("rated") for c in f["constants"])]
    check(f"every story boss has a row to rate {unrated or ''}", bosses and not unrated)
    check("no page shows a check before the checklist is read", g.show(save(), header="ROUTE_201")["place"]["checks"] is None)
    g.c._checks = index
    v = g.show(save(), header="ROUTE_201")
    here = v["place"]["checks"]["here"]
    listed = [c["key"] for z in alpha.build(ROOT)["splits"][0]["zones"] if z["zone"] == "Route 201" for c in z["checks"]]
    check("a place shows the checks the checklist puts there", here and [c["key"] for c in here] == listed
          and all({"first", "rest", "done", "live"} <= set(c) for c in here))
    later = {z: cs for z, cs in index["checks"].items() if cs and all(c["split"] != "Roark" for c in cs)}
    zone = sorted(later)[0]
    ahead = g.c._checks_here(zone, "Roark")["here"]
    check("and none from a split not reached yet", not ahead and g.c._checks_here(zone, alpha.SPLITS[-1])["here"])
    check("the place has a row to write on, under the Alpha tab's key",
          [(n["what"], n["key"]) for n in v["notes"]] == [("This place", "zone:Roark:Route 201")])
    os.remove(C.run_path()) if os.path.exists(C.run_path()) else None
    n, roark = Game(), ids["TRAINER_LEADER_ROARK"]
    n.c._checks = index
    up, down = [mon(1), mon(2)], [mon(1), mon(2, hp=0)]
    v = n.show(save(up), header="OREBURGH_CITY_GYM", battle=fight([roark], up))
    check("a boss being fought can be rated", [(x["what"], x["key"], x["rated"]) for x in v["notes"]][0]
          == ("Fighting now", "roark", True))
    n.show(save(up), header="OREBURGH_CITY_GYM", battle=fight([roark], down))
    record = {"trainer_a": roark, "turns": 9, "player": [T.species_id("SPECIES_STARLY")] * 2,
              "player_pid8": [1, 2], "player_levels": [10, 10], "opponents": [T.species_id("SPECIES_LILEEP")],
              "opponent_levels": [15], "ko_of_opponent": [0], "ko_of_player": [B.NONE, 0]}
    v = n.show(save(down, log=[record]), header="OREBURGH_CITY_GYM")
    last = v["notes"][0]
    check("the fight just fought stays to rate, with who fell in it",
          (last["what"], last["key"], last["result"]) == ("Last fight", "roark", "won")
          and last["fell"] == [{"mon": "Starly", "killer": "Lv 15 Lileep"}])
    alphanotes.record(ROOT, last["key"], {"rating": 7, "note": "close", "death": {
        "mon": "Starly", "killer": "Lv 15 Lileep", "saw": "no"}}, label=last["label"], zone=last["zone"],
        split=last["split"], bridge=False)
    said = n.c.view({})["notes"][0]["entry"]
    check("a note saved under that key comes back on the page",
          said["rating"] == 7 and said["note"] == "close" and said["death"]["saw"] == "no")
    check("and the words carry it", "NOTE, last fight, Roark: rated 7; close" in C.text(n.c.view({})))
    grunt = "TRAINER_GALACTIC_GRUNT_TEAM_GALACTIC_ETERNA_BUILDING_1F_1"
    v = n.show(save(up, split=2, badges=2), header="TEAM_GALACTIC_ETERNA_BUILDING_1F", battle=fight([ids[grunt]], up))
    rows = {x["what"]: x for x in v["notes"]}
    section = index["rows"][grunt]["section"]
    check("a gauntlet trainer brings the section to rate", section and rows["Gauntlet section"]["rated"]
          and rows["Gauntlet section"]["key"] == f"gauntlet:Fantina:{section}" and not rows["Fighting now"]["rated"])
    os.remove(C.run_path()) if os.path.exists(C.run_path()) else None

    # With no game, the save file is read, and dated by when it was written.
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "run.sav")
        with open(path, "wb") as f:
            f.write(save())
        os.utime(path, (1_700_000_000, 1_700_000_000))
        kept = C.Companion(game=lambda: None, saved=lambda: (save(), None, 1, path))
        kept.tick()
        v = kept.view({})
        check("a save read from its file carries the time it was saved", v["source"] == "save" and v["ready"]
              and datetime.datetime.fromisoformat(v["at"]).timestamp() == 1_700_000_000)

        # The text command reads a save from the side and ends. It hung on
        # 2026-12-24, waiting on the refresh of the checks, which never returns.
        said, done = io.StringIO(), []
        def run():
            with contextlib.redirect_stdout(said):
                done.append(C.main(["--save", path]))
        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        worker.join(120)
        check("the text command ends, and prints the run", done == [0] and "TEAM" in said.getvalue())

    # The page and its route.
    with open(os.path.join(server.UI, "live.html"), encoding="utf-8") as f:
        page = f.read()
    check("the page holds no hex colour", not re.search(r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b", page))
    ids_ = re.findall(r'\bid="([\w-]+)"', page.split("<script>\n")[0])
    check("each part of the page is there once, and the two views beside the one that shows both", len(ids_) == len(set(ids_))
          and re.findall(r'data-view="(\w+)"', page.split("<script>\n")[0]) == ["all", "run", "place"])
    mine, server.companion.COMPANION = server.companion.COMPANION, g.c
    httpd = server.Server(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        def ask(method, path, body=None):
            con = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=30)
            con.request(method, path, json.dumps(body) if body else None, {"Content-Type": "application/json"})
            r = con.getresponse()
            return r.status, r.read()
        status, body = ask("GET", "/api/live")
        check("/api/live answers", status == 200 and json.loads(body)["ready"])
        status, body = ask("POST", "/api/live/mark", {"personality": 1, "alive": False})
        check("/api/live/mark marks a Pokemon dead", status == 200 and json.loads(body)["team"][0]["dead"])
        check("/live.html is served", ask("GET", "/live.html")[0] == 200)
        place = next(x for x in json.loads(ask("GET", "/api/live")[1])["notes"] if x["what"] == "This place")
        status, _body = ask("POST", "/api/alpha/feedback", {"key": place["key"], "label": place["label"],
                                                            "zone": place["zone"], "split": place["split"],
                                                            "fields": {"note": "the sign reads wrong"}})
        back = next(x for x in json.loads(ask("GET", "/api/live")[1])["notes"] if x["what"] == "This place")
        check("a note the page posts is kept and shown again", status == 200 and back["entry"]["note"] == "the sign reads wrong")
        check("the page saves through the Alpha tab's store", "/api/alpha/feedback" in page and 'id="checks"' in page
              and 'id="notes"' in page)
    finally:
        httpd.shutdown()
        httpd.server_close()
        server.companion.COMPANION = mine

    for what, ok in results:
        print(("ok    " if ok else "FAIL  ") + what)
    bad = sum(not ok for _w, ok in results)
    print(f"{len(results) - bad} of {len(results)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
