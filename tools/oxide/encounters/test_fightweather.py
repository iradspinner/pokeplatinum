"""The weather or room each fight opens in (fightweather.py).

    PYTHONPATH=. python3 -m tools.oxide.encounters.test_fightweather

The list is worked out from the engine's own code, so these hold the parts it
reads by their shape: a renamed table or a new case in the engine would
otherwise empty the list without a word. Whether the game agrees is
selftest/weather.py's to say, which opens every fight in the ROM.
"""
import os
import re
import sys

from . import fightweather as fw
from . import model
from . import trainers
from ..balance import splits as bsplits


def kinds(w):
    return [o["kind"] for o in w["opens"]]


def check_engine_shapes(results, root):
    code = fw._read(root, "src", "battle", "battle_lib.c")
    rooms = fw.room_trainers(root)
    listed = sum(len([c for c in re.findall(r"^\s*(TRAINER_\w+),", body, re.M) if c != "TRAINER_NONE"])
                 for body in re.findall(r"\bsPermanent\w+Trainers\[\] = \{(.*?)\};", code, re.S))
    results.append(("every permanent room's list in the engine is read", listed == sum(map(len, rooms.values())) > 0, str(rooms)))
    results.append(("the four weather abilities are read from the switch-in step", fw.weather_abilities(root)
                    == {"Drizzle": "Rain", "Drought": "Sun", "Sand Stream": "Sand", "Snow Warning": "Hail"},
                    str(fw.weather_abilities(root))))
    # The battle's own switch from the map's weather, against the table the
    # list uses. HARSH_SUN and TRICK_ROOM are the two no map header can carry.
    step = code[code.index("case SWITCH_IN_CHECK_STATE_FIELD_WEATHER:"):]
    step = step[:step.index("case SWITCH_IN_CHECK_STATE_", 10)]
    cases = set(re.findall(r"case (OVERWORLD_WEATHER_\w+):", step)) - {"OVERWORLD_WEATHER_HARSH_SUN", "OVERWORLD_WEATHER_TRICK_ROOM"}
    results.append(("the map weathers the battle knows are the ones the list knows", cases == set(bsplits.BATTLE_WEATHER),
                    str(cases ^ set(bsplits.BATTLE_WEATHER))))
    days = fw._calendar()
    results.append(("the calendar's five places add up to a leap year each",
                    len(days) == 5 and all(sum(map(len, by.values())) == 366 for by in days.values()),
                    str({k: sum(map(len, v.values())) for k, v in days.items()})))


def check_fights(results, root):
    """One of each kind of source, and the ways they meet."""
    for label, stems, want, why in (
            ("a place: Wake's Gym", ["leader_wake"], ["Rain"], "place"),
            ("a room of the battle's own: Flint's", ["elite_four_flint"], ["Sun"], "place"),
            ("a lead: Gardenia's Solrock", ["leader_gardenia"], ["Sun"], "ability"),
            ("the fight itself: Saturn at Galactic HQ", ["commander_saturn_galactic_hq"], ["Trick Room"], "fight"),
            ("nothing: Byron", ["leader_byron"], [], None),
            ("the slower of two leads: Buck's Torkoal after Stefan's Tyranitar",
             ["ace_trainer_stefan", "ace_trainer_jasmin"], ["Sun"], "ability")):
        w = fw.opening(root, stems)
        results.append((f"opens as it should, {label}", kinds(w) == want and all(o["from"] == why for o in w["opens"]), fw.text(w)))
    janus = fw.opening(root, ["dummy_150"])
    results.append(("a lead's weather replaces the place's", kinds(janus) == ["Hail"] and janus["over"]["kind"] == "Sand", fw.text(janus)))
    edward = fw.opening(root, ["skier_edward"])
    results.append(("a lead whose weather is up already changes nothing", [o["from"] for o in edward["opens"]] == ["place"], fw.text(edward)))
    coast = fw.place("ROUTE_213")
    results.append(("a place with rain on some days only is not called rainy", coast["kind"] is None and coast["days"][0]["kind"] == "Rain", ""))
    unsaved = trainers.load(root, "leader_byron")
    unsaved = dict(unsaved, party=[dict(unsaved["party"][0], species="SPECIES_TORKOAL", form=0, ability=3)] + unsaved["party"][1:])
    results.append(("an unsaved edit shows what it would bring", kinds(fw.trainer(root, "leader_byron", unsaved)) == ["Sun"], ""))


def check_page(results, root):
    """What the pages are sent, and that they can draw every kind."""
    rows = {r["stem"]: r for r in trainers.summary(root)}
    results.append(("the Trainers tab's rows carry it", kinds(rows["leader_wake"]["weather"]) == ["Rain"], ""))
    # Abel is only ever met beside Monique, and his row shows that fight's.
    results.append(("a trainer met only in a pair shows the pair's", kinds(rows["ace_trainer_abel"]["weather"]) == ["Sun"], ""))
    results.append(("a trainer's page has a line for each way of meeting them",
                    [w["beside"] for w in trainers.detail(root, "ace_trainer_kassandra")["weather"]] == [[], ["Ace Trainer Keenan"]], ""))
    pair = next(p for p in trainers.pair_rows(root) if "ace_trainer_stefan" in p["stems"])
    results.append(("a pair's row and page carry it", kinds(pair["weather"]) == kinds(trainers.pair_detail(root, pair["key"])["weather"]) == ["Sun"], ""))
    js = fw._read(root, "tools", "oxide", "encounters", "ui", "weather.js")
    drawn = set(re.findall(r"^  (\w+): \[\"", js, re.M))
    results.append(("weather.js draws every weather", set(fw.NAMES) == drawn, str(drawn ^ set(fw.NAMES))))
    pages = [fw._read(root, "tools", "oxide", "encounters", "ui", p) for p in ("index.html", "live.html")]
    results.append(("both pages load it", all('src="weather.js"' in p for p in pages), ""))


def main():
    results, root = [], model.repo_root()
    for check in (check_engine_shapes, check_fights, check_page):
        check(results, root)
    width = max(len(label) for label, _, _ in results)
    for label, ok, note in results:
        print(f"  {'ok  ' if ok else 'FAIL'}  {label:{width}}  {note[:160]}")
    failed = sum(not ok for _, ok, _ in results)
    print(f"\n{len(results) - failed}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
