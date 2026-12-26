#!/usr/bin/env python3
"""The Ball Seals on each boss's ace (Ian, 2026-12-26: "We give their aces seals").

    python3 tools/oxide/ace_seals.py            # write the capsules and the teams
    python3 tools/oxide/ace_seals.py --check    # say what is out of step, write nothing

A trainer's Pokemon comes out of a sealed ball when its "ball_seal" is not 0.
The number picks one of 128 ready-made capsules in res/trainers/ball_capsules.json,
of which the game used the first 27 and number 101. The ones below follow on
from 28, so an entry may change but the order may not: a new one goes last.
(res/prebuilt holds a pl_cb_data.narc too, which never reaches the ROM.)

A capsule is up to eight seals, each placed as "x,y" in pixels from the ball,
y down. The further out a seal sits, the later it goes off: at once inside 19
pixels, then 8, 14 and 20 frames after. The game can show 16 seals at a time.
Pokemon sent out during a battle come one after another, even when all four of
a double battle faint at once, so an ace may use all eight (played 2026-12-26).
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jsonstyle  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TRAINERS = os.path.join(ROOT, "res", "trainers")
FIRST, LAST = 28, 100   # the capsules the game left empty, counted from 1
CENTRE = (190, 70)      # the ball, in the capsule editor's pixels

RIVAL = [f"rival_{place}_%s" for place in ("route_201", "route_203", "route_209", "pastoria_city", "canalave_city", "pokemon_league")]
MARS = ["commander_mars_valley_windworks", "commander_mars_lake_verity", "commander_mars_stark_mountain", "commander_mars_spear_pillar"]
JUPITER = ["commander_jupiter_team_galactic_eterna_building", "commander_jupiter_stark_mountain", "commander_jupiter_spear_pillar"]


def rival(starter):
    return [stem % starter for stem in RIVAL]


def dummies(*numbers):
    return [f"dummy_{n}" for n in numbers]


# name: (the seals, the teams whose last Pokemon carries them, why these)
ACES = {
    "barry_grass": ("LINE_B 0,0; STAR_B -35,0 35,0; FLORA_F -20,-35 20,-35 0,50; PARTY_C -25,35 25,35",
                    rival("piplup"), "always in a rush: streaks and stars, with leaves for the Turtwig line"),
    "barry_fire": ("LINE_B 0,0; STAR_B -35,0 35,0; FIRE_A -20,-35 20,-35 0,50; PARTY_A -25,35 25,35",
                   rival("turtwig"), "the same, with flames for the Chimchar line"),
    "barry_water": ("LINE_B 0,0; STAR_B -35,0 35,0; FOAMY_B -20,-35 20,-35 0,50; PARTY_B -25,35 25,35",
                    rival("chimchar"), "the same, with bubbles for the Piplup line"),
    "lucas_dawn_grass": ("TWINKLE 0,0; HEART_F -35,0 35,0; FLORA_F -20,-35 20,-35 0,50; PARTY_C -25,35 25,35",
                         dummies(788, 791, 793, 800, 780, 783), "a friend's: sparkles and hearts, with leaves"),
    "lucas_dawn_fire": ("TWINKLE 0,0; HEART_F -35,0 35,0; FIRE_A -20,-35 20,-35 0,50; PARTY_A -25,35 25,35",
                        dummies(789, 792, 794, 801, 781, 784), "the same, with flames"),
    "lucas_dawn_water": ("TWINKLE 0,0; HEART_F -35,0 35,0; FOAMY_B -20,-35 20,-35 0,50; PARTY_B -25,35 25,35",
                         dummies(787, 790, 799, 802, 779, 782), "the same, with bubbles"),
    "roark": ("BURST 0,10; SMOKE_D -30,20 30,20; SMOKE_B 0,-30; LINE_A -35,-25 35,-25",
              ["leader_roark"], "a blast in the mine, coal dust and sparks"),
    "mars": ("HEART_D 0,0; HEART_C -30,-20 30,-20 0,40; STAR_C -45,15 45,15",
             MARS, "black hearts, and Team Galactic's blue stars"),
    "gardenia": ("FLORA_A 0,0; FLORA_C -30,0 30,0; FLORA_B -20,-40 20,-40; PARTY_C -25,40 25,40 0,50",
                 ["leader_gardenia"], "Roserade's two bouquets in petals"),
    "jupiter": ("SMOKE_B 0,0; SMOKE_D -30,20 30,20; FOAMY_D 0,-35; STAR_C -45,-10 45,-10",
                JUPITER, "Skuntank's gas, and Galactic's stars"),
    "fantina": ("SONG_E 0,0; TWINKLE -20,-25 20,-25; FIRE_C -40,0 40,0 0,-45; HEART_C -30,35 30,35",
                ["leader_fantina"], "a contest star's stage, lit by ghost lights"),
    "dahlia": ("HEART_B 0,0; PARTY_A -30,-30; PARTY_B 30,-30; PARTY_C -45,10; PARTY_D 45,10; STAR_A -20,40 20,40; SONG_D 0,-45",
               dummies("007"), "a jackpot in the arcade"),
    "maylene": ("LINE_A 0,0 0,40; LINE_B -25,-20 25,-20; FIRE_C -40,20 40,20; STAR_A 0,-45",
                ["leader_maylene"], "a punch landing, and Lucario's aura"),
    "darach": ("FIRE_B 0,10; FIRE_A -35,20 35,20; TWINKLE -25,-30 25,-30 0,-50",
               dummies("008"), "Entei's fire, under the castle's chandeliers"),
    "wake": ("LIQUID 0,10 -35,0 35,0; FOAMY_A 0,-35 0,45; STAR_B -30,-35 30,-35",
             ["leader_wake"], "a splash for a showman"),
    "cyrus_1": ("STAR_D 0,0; STAR_C -30,-20 30,-20 0,40; LINE_D -40,20 40,20",
                ["galactic_boss_cyrus_celestic_town_ruins"], "cold blue stars and nothing else"),
    "cyrus_2": ("STAR_D 0,0; TWINKLE -30,-20 30,-20 0,40; LINE_D -45,0 45,0; STAR_C 0,-45",
                ["galactic_boss_cyrus_galactic_hq"], "the stars again, frozen over for Weavile"),
    "cyrus_3": ("BURST 0,0; STAR_D -30,-20 30,-20 -20,35 20,35; FIRE_A -45,0 45,0; HEART_A 0,-50",
                ["galactic_boss_cyrus_distortion_world", "galactic_boss_cyrus_distortion_world_minds"],
                "the stars catch fire for Gyarados's rage, with one small heart, the feeling he has left"),
    "thorton": ("ELE_B 0,0 -35,-20 35,-20; SMOKE_B -30,30 30,30; LINE_B 0,-45; LINE_C 0,45",
                dummies("077"), "the factory: green current and exhaust"),
    "argenta": ("TWINKLE 0,0 -35,-20 35,-20 0,45; LINE_A -30,30 30,30; PARTY_D 0,-45",
                dummies("086"), "silver, for her name"),
    "byron": ("FIRE_A 0,15; BURST 0,30; FIRE_B 0,45; SMOKE_A -20,20 20,20; SMOKE_C -35,45 35,45",
              ["leader_byron"], "Celesteela's lift-off"),
    "saturn_1": ("SMOKE_B 0,0; FIRE_A -25,10 25,10; FLORA_D -35,-25 35,-25; STAR_C -45,20 45,20",
                 ["commander_saturn_valor_cavern"], "Salazzle's purple smoke and flame, and Galactic's stars"),
    "saturn_2": ("FOAMY_D 0,0 -30,20 30,20; SMOKE_B 0,-30; STAR_C -45,-10 45,-10",
                 ["commander_saturn_galactic_hq"], "Toxicroak's poison bubbling, and Galactic's stars"),
    "candice": ("HEART_A 0,15; TWINKLE 0,0 -35,-20 35,-20; SMOKE_A 0,30; PARTY_D 0,-45 -25,35 25,35",
                ["leader_candice"], "a flurry of snow with a heart in it"),
    "volkner": ("ELE_A 0,0 -35,-15 35,-15; ELE_C 0,-30 -25,35 25,35; LINE_B -20,-42 20,-42",
                ["leader_volkner", "leader_volkner_fight_area"], "the current that blacks out Sunyshore"),
    "flint": ("FIRE_B 0,10; BURST 0,-20; FIRE_A -35,-10 35,-10; FLORA_E -30,35 30,35",
              ["elite_four_flint", "elite_four_flint_fight_area"], "fire, and more fire"),
    "charon": ("MYSTERY 0,-20; ELE_B 0,0; ELE_D -35,20 35,20; SMOKE_B 0,30; STAR_C -45,-10 45,-10",
               ["scientist_charon_stark_mountain", "scientist_charon_stark_mountain_second"],
               "a mad scientist's sparks, and a question mark for his code"),
    "marley": ("FLORA_B 0,0 -35,-20 35,-20; FLORA_A 0,45; FIRE_A -30,25 30,25",
               ["marley_victory_road_opponent"], "the Gracidea's petals around Arcanine's fire"),
    "palmer": ("STAR_B 0,0 -35,-20 35,-20; STAR_A -25,35 25,35; TWINKLE 0,-45 0,45",
               dummies("125"), "gold stars for the Tower Tycoon"),
    "riley": ("LINE_D 0,0 -20,-40 20,-40; FIRE_C -35,0 35,0 0,40",
              ["riley_route_224"], "Lucario's aura in blue flame"),
    "buck": ("STAR_F 0,0 -35,-20 35,-20; FIRE_A -30,30 30,30; SONG_B 0,-45",
             ["buck_route_224"], "his brother's fire, and plenty of noise"),
    "aaron": ("HEART_A 0,15; FLORA_F 0,0 -35,-20 35,-20; PARTY_C 0,-45; FOAMY_D -30,30 30,30",
              ["elite_four_aaron"], "forest leaves, Drapion's poison, and how he feels about bugs"),
    "bertha": ("SMOKE_D 0,0; BURST 0,30; LINE_C -30,-25 30,-25; SMOKE_C -35,30 35,30; SMOKE_A 0,45",
               ["elite_four_bertha"], "a rockfall and its dust"),
    "lucian": ("FIRE_A 0,-10 -20,35 20,35; TWINKLE -30,-25 30,-25; FLORA_D -40,15 40,15; SONG_A 0,-45",
               ["elite_four_lucian"], "Delphox's stage magic, in his purple"),
    "cynthia": ("STAR_B 0,0; HEART_D 0,30; STAR_A -35,-20 35,-20; SONG_D -45,10 45,10; TWINKLE 0,-45 0,50",
                ["champion_cynthia"], "black and gold, and the piano that opens her fight"),
}


def capsule(seals):
    """A capsule as ball_capsules.json has it: a list of seals, each with its place."""
    out = []
    for group in seals.split(";"):
        kind, *places = group.split()
        stem, _, letter = kind.partition("_")
        for place in places:
            x, y = map(int, place.split(","))
            out.append({"id": f"{stem}_SEAL" + (f"_{letter}" if letter else ""), "x": CENTRE[0] + x, "y": CENTRE[1] + y})
    return out


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="change nothing, and fail if anything would change")
    check = ap.parse_args(argv).check
    capsules_file = os.path.join(TRAINERS, "ball_capsules.json")
    book = json.loads(read(capsules_file))
    wanted, changed = {}, []
    for number, (name, (seals, teams, _)) in enumerate(ACES.items(), FIRST):
        made = capsule(seals)
        if number > LAST or len(made) > book["seals_per_capsule"]:
            raise ValueError(f"{name}: no room for capsule {number}, with {len(made)} seals")
        if book["capsules"][number - 1] != made:
            book["capsules"][number - 1] = made
            changed.append(f"capsule {number}, {name}")
            wanted[capsules_file] = json.dumps(book, indent=2)
        for stem in teams:
            path = os.path.join(TRAINERS, "data", stem + ".json")
            text = read(path)
            party = jsonstyle.get_value(text, ["party"])
            for slot, mon in enumerate(party):
                # A team that was put in another order leaves its seals behind.
                seal = number if slot == len(party) - 1 else 0 if FIRST <= mon["ball_seal"] <= LAST else mon["ball_seal"]
                if mon["ball_seal"] != seal:
                    text = wanted[path] = jsonstyle.replace_value(text, ["party", slot, "ball_seal"], seal)
                    changed.append(f"{stem}: {mon['species']} takes capsule {seal}, {name}")
    if not check:
        for path, text in wanted.items():
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(text)
    print("\n".join(changed) or "the aces' seals are all in place")
    return 1 if changed and check else 0


if __name__ == "__main__":
    sys.exit(main())
