"""The screens a person should look at once, taken from made saves.

    python3 -m tools.oxide.savemaker.pictures folder [name ...]

Each entry plays a scene (scenes.py's moves, where !name keeps the screen) or
finds a wild Pokemon first, and writes folder/<entry>__<name>.png.
"""
import argparse
import os
import sys
import traceback

from tools.oxide.savemaker import save as writer
from tools.oxide.savemaker import wild
from tools.oxide.savemaker.make import make
from tools.oxide.savemaker.play import Game, each
from tools.oxide.savemaker.scenes import BAG, MEDICINE, act

PICTURES = {}


def picture(name, save, do, meet=None, **more):
    """`meet` is (species, there, back): walk there and back until it comes."""
    PICTURES[name] = (save, do, meet, more)


GRASS = ("roark", "route_201", 110, 858, "up")
PLACE = ("maylene", "oreburgh_city", 300, 752, "up")
PARTY = "x wait down wait a wait*3 "
SUMMARY = PARTY + "a wait*2 a wait*4 "

# -- wild Pokemon on their platforms, and the grass of the towns ---------------
for _who, _save in (("WOOLOO", ("roark", "route_202", 166, 814, "up")), ("ROOKIDEE", ("roark", "route_202", 166, 814, "up")),
                    ("FLETCHLING", ("roark", "route_203", 233, 748, "up"))):
    picture(f"on its shadow {_who.lower()}", _save, "!foe wait*3 !both", meet=("SPECIES_" + _who, "up", "down"), party=["SPECIES_SNORLAX"])
for _map, _x, _z in (("sandgem_town", 177, 847), ("jubilife_city", 169, 763), ("floaroma_town", 172, 642), ("solaceon_town", 554, 658), ("amity_square", 38, 27),
                     ("verity_lakefront", 88, 847)):
    picture(f"new grass {_map}", ("wake", _map, _x, _z, "up"), "wait*3 !battle", meet=(None, "down", "up"), party=["SPECIES_SNORLAX"])
for _i, _pv in enumerate((0x00000000, 0x001F0000, 0x003F0000)):
    def tinted(made, level, trainer, pv=_pv):
        made.party([writer.pokemon("SPECIES_STARLY", 5, trainer, pv=pv + 25 * 40), writer.pokemon("SPECIES_BIDOOF", 5, trainer, 1, pv=pv + 25 * 40)])
    picture(f"colour variation {_i}", PLACE, SUMMARY + "!summary", edit=tinted)
    picture(f"colour variation wild {_i}", ("roark", "route_201", 110, 858, "up"), "wait*3 !battle", meet=("SPECIES_STARLY", "up", "down"), edit=tinted, start=_i * 20)
picture("Alolan Ninetales", ("candice", "route_217", 303, 307, "up"), "wait*3 !battle", meet=("SPECIES_ALOLAN_NINETALES", "up", "down"), party=["SPECIES_SNORLAX"])
picture("Sinistea", ("fantina", "route_209_lost_tower_4f", 8, 8, "left"), "wait*3 !battle", meet=("SPECIES_SINISTEA", "left", "right"), party=["SPECIES_SNORLAX"])

# -- people and places --------------------------------------------------------
for _gym, _after, _x, _z in (("canalave", "byron", 16, 26), ("pastoria", "wake", 12, 41), ("snowpoint", "candice", 11, 28), ("veilstone", "maylene", 10, 30)):
    picture(f"Abra in {_gym}", (_after, _gym + "_city_gym", _x, _z, "up"), f"!beside {'right' if _x == 16 else 'left'} up a wait*2 !asks")
picture("no Abra in Sandgem", ("gardenia", "sandgem_town", 177, 846, "up"), "!town")
for _who, _save in (("May", ("resort_area", 821, 455, "up")), ("Steven", ("stark_mountain_room_1", 31, 25, "right")),
                    ("OBJECT_8", ("mt_coronet_outside_north", 10, 12, "left")), ("OBJECT_9", ("mt_coronet_outside_south", 45, 12, "down"))):
    picture(f"the visitor {_who}", ("hall of fame", *_save), "!map a wait*2 !says a wait a wait " + " ".join(f"!{n} wait" for n in range(9)), level=70, undo=[("FLAG_UNK_0x0A66", 1)])   # as Champion
for _map, _x, _z in (("floaroma_town_middle_house", 4, 7), ("eterna_city_condominiums_2f", 8, 5), ("jubilife_city_condominiums_1f", 4, 7), ("route_217_west_house", 4, 7)):
    picture(f"gift house {_map}", ("candice", _map, _x, _z, "up"), "!house")

# -- menus ----------------------------------------------------------------------
picture("options", PLACE, "x wait down*5 wait a wait*3 !top down*4 wait !cursor")
picture("Fairy summary", PLACE, SUMMARY + "!info", party=["SPECIES_CLEFAIRY"])
picture("Fairy dex", PLACE, "x wait a wait*4 !list a wait*4 !page", party=["SPECIES_CLEFAIRY"])
picture("Arceus with the Pixie Plate", PLACE, BAG + "a wait !ask a wait*3 a wait*3 !gave a wait b wait*2 b wait*2 b wait x wait up wait a wait*3 a wait*2 a wait*4 !summary",
        bag={"ITEM_PIXIE_PLATE": 1}, party=[("SPECIES_ARCEUS", ["MOVE_JUDGMENT"])])
picture("Arceus in battle with the Pixie Plate", GRASS, "wait*3 !battle", meet=(None, "up", "down"), party=[("SPECIES_ARCEUS", ["MOVE_JUDGMENT"], None, None, 0, "ITEM_PIXIE_PLATE")])


def app(number):
    """Puts that Poketch app on the bottom screen."""
    def edit(made, level, trainer):
        made.put(writer.POKETCH, made.at["Poketch.appRegistry"] + number, b"\x01")
        made.put(writer.POKETCH, "Poketch.appIndex", bytes([number]))
    return edit


MOVE, FOE = "#118,128 wait ", "#196,40 wait "              # the arrows to the next type of the move and of the foe, from Normal; Fairy is the 17th
picture("move tester", PLACE, "wait " + MOVE * 13 + FOE * 16 + "wait !ghost_on_steel " + MOVE * 2 + "!dark_on_steel " + FOE + MOVE * 17 + "!dragon_on_fairy " + MOVE * 2 + "!steel_on_fairy "
        + MOVE + "!fairy_on_fairy", edit=app(15))
RULES = dict(undo=[("FLAG_NUZLOCKE_RULES", 1)])
picture("nuzlocke app", PLACE, "wait !first #200,100 wait !second #200,100 wait !third", edit=app(25), **RULES)
picture("nuzlocke menu", PLACE, "y wait*2 a wait down*3 a wait*2 !misc down*2 a wait*3 !rules a wait*3 !next", bag={"ITEM_VS_SEEKER": 1}, register="ITEM_VS_SEEKER", **RULES)
picture("nuzlocke banner", ("maylene", "jubilife_city", 174, 798, "down"), "down !a down !b down !c down !d wait !e", **RULES)


def fallen(made, level, trainer):
    made.party([writer.pokemon("SPECIES_STARAPTOR", level, trainer), writer.pokemon("SPECIES_LUXRAY", level, trainer, 1, fallen=True)])
    made.box([writer.pokemon("SPECIES_BIBAREL", level, trainer, 2, fallen=True), writer.pokemon("SPECIES_GYARADOS", level, trainer, 3)])


picture("the mark of the fallen", PLACE, PARTY + "!party right wait a wait*2 a wait*4 right wait*2 !memo b wait*3 b wait*2 b wait b wait*2 y wait*2 a wait a wait*2 a wait down*2 a wait*4 !box",
        edit=fallen, bag={"ITEM_VS_SEEKER": 1}, register="ITEM_VS_SEEKER", **RULES)
picture("Move Relearner", ("wake", "pastoria_city_east_house", 8, 5, "up"), "a wait*3 a wait*3 a wait*3 a wait*3 a wait*3 !ask a wait*3 a wait*4 a wait*3 a wait*4 !m1 a wait*4 !m2 down*2 wait !m3", bag={"ITEM_HEART_SCALE": 3},
        party=["SPECIES_CORVIKNIGHT"])
NEW = ("ABILITY_SHIELD ABSORB_BULB AIR_BALLOON ASSAULT_VEST BINDING_BAND CELL_BATTERY CLEAR_AMULET COVERT_CLOAK EJECT_BUTTON EVIOLITE FAIRY_FEATHER LOADED_DICE "
       "MIRROR_HERB PIXIE_PLATE PUNCHING_GLOVE RED_CARD RING_TARGET ROCKY_HELMET SAFETY_GOGGLES WEAKNESS_POLICY ICE_STONE").split()
picture("new held items", PLACE, "x wait down*2 a wait*3 !p0 " + " ".join("down " * 7 + f"wait !p{i}" for i in (1, 2, 3)), bag={"ITEM_" + n: 1 for n in NEW})
CARE = "ABILITY_CAPSULE ABILITY_PATCH BOTTLE_CAP GOLD_BOTTLE_CAP ADAMANT_MINT TIMID_MINT SERIOUS_MINT".split()
picture("new medicine", PLACE, BAG + "!items right wait !medicine down*4 wait !mints", bag={"ITEM_" + n: 1 for n in CARE})
picture("the trade with Mindy", ("candice", "snowpoint_city_west_house", 5, 6, "up"), "a wait*3 a wait*3 a wait*3 a wait*3 !choose a wait*2 a " + " ".join(f"wait*2 !{n}" for n in range(16)),
        party=["SPECIES_SNOVER", "SPECIES_SNORLAX"])


def take(name, folder):
    save, do, meet, more = PICTURES[name]
    more, start = {k: v for k, v in more.items() if k != "start"}, more.get("start", 0)
    try:
        with Game(make(*save, **more)[0]) as game:
            game.boot()
            if meet and not wild.find(game, *meet, start=start):
                return name, [f"no {meet[0]} came"]
            act(game, None, do)
            for part, image in game.snaps.items():
                image.save(os.path.join(folder, f"{name.replace(' ', '_')}__{part}.png"))
            return name, []
    except Exception:
        return name, [traceback.format_exc()]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder")
    ap.add_argument("names", nargs="*")
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    args = ap.parse_args()
    os.makedirs(args.folder, exist_ok=True)
    wanted = [n for n in PICTURES if not args.names or any(p.lower() in n.lower() for p in args.names)]
    bad = 0
    for name, faults in each(take, [(n, args.folder) for n in wanted], args.jobs):
        bad += bool(faults)
        print(f"{'FAIL' if faults else 'ok  '}  {name} {' '.join(map(str, faults))}", flush=True)
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
