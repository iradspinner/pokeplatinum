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
from tools.oxide.savemaker.make import STRONG, make
from tools.oxide.savemaker.play import Game, each
from tools.oxide.savemaker.scenes import BAG, FLY, act

PICTURES = {}


def picture(name, save, do, meet=None, **more):
    """`meet` is (species, there, back): walk there and back until it comes.
    Names that begin with "kit" need the test kit's ROM (OXIDE_BUILD=build-testkit)."""
    PICTURES[name] = (save, do, meet, more)


GRASS = ("roark", "route_201", 118, 853, "left")
PLACE = ("maylene", "oreburgh_city", 300, 752, "up")
PARTY = "x wait down wait a wait*3 "
SUMMARY = PARTY + "a wait*2 a wait*4 "

# -- wild Pokemon on their platforms, and the grass of the towns ---------------
MEADOW = ("roark", "route_203", 233, 748, "up")
for _who, _save, _ways in (("WOOLOO", GRASS, ("left", "right")), ("ROOKIDEE", MEADOW, ("up", "down")), ("FLETCHLING", MEADOW, ("up", "down"))):
    picture(f"on its shadow {_who.lower()}", _save, "!foe wait*3 !both", meet=("SPECIES_" + _who, *_ways), party=["SPECIES_SNORLAX"])
picture("cave backdrop", ("roark", "oreburgh_gate_1f", 12, 20, "down"), "wait*3 !battle", meet=(None, "down", "up"), party=["SPECIES_SNORLAX"])
for _map, _x, _z in (("sandgem_town", 177, 847), ("jubilife_city", 169, 763), ("floaroma_town", 172, 642), ("solaceon_town", 554, 658), ("amity_square", 38, 27),
                     ("verity_lakefront", 88, 847)):
    picture(f"new grass {_map}", ("wake", _map, _x, _z, "up"), "wait*3 !battle", meet=(None, "down", "up"), party=["SPECIES_SNORLAX"])
for _i, _pv in enumerate((0x00000000, 0x001F0000, 0x003F0000)):
    def tinted(made, level, trainer, pv=_pv):
        made.party([writer.pokemon("SPECIES_STARLY", 5, trainer, pv=pv + 25 * 40), writer.pokemon("SPECIES_BIDOOF", 5, trainer, 1, pv=pv + 25 * 40)])
    picture(f"colour variation {_i}", PLACE, SUMMARY + "!summary", edit=tinted)
    picture(f"colour variation wild {_i}", GRASS, "wait*3 !battle", meet=("SPECIES_WOOLOO", "left", "right"), edit=tinted, start=_i * 20)
picture("Alolan Ninetales", ("candice", "route_211_west", 358, 529, "up"), "wait*3 !battle", meet=("SPECIES_ALOLAN_NINETALES", "up", "down"), party=["SPECIES_SNORLAX"])
picture("Sinistea", ("fantina", "route_209_lost_tower_4f", 8, 8, "left"), "wait*3 !battle", meet=("SPECIES_SINISTEA", "left", "right"), party=["SPECIES_SNORLAX"])

# -- people and places --------------------------------------------------------
for _gym, _after, _x, _z in (("canalave", "byron", 16, 26), ("pastoria", "wake", 12, 41), ("snowpoint", "candice", 11, 28), ("veilstone", "maylene", 10, 30), ("sunyshore", "stark", 7, 14)):
    picture(f"Abra in {_gym}", (_after, _gym + "_city_gym" + ("_room_1" if _x == 7 else ""), _x, _z, "up"), f"!beside {'right' if _x == 16 else 'left'} up a wait*2 !asks")
picture("no Abra in Sandgem", ("gardenia", "sandgem_town", 177, 846, "up"), "!town")
for _map, _x, _z in (("floaroma_town_middle_house", 4, 7), ("eterna_city_condominiums_2f", 8, 5), ("jubilife_city_condominiums_1f", 4, 7), ("route_217_west_house", 4, 7)):
    picture(f"gift house {_map}", ("candice", _map, _x, _z, "up"), "!house")

# -- menus ----------------------------------------------------------------------
picture("options", PLACE, "x wait down*5 wait a wait*3 !top down*4 wait !cursor")
for _name, _pv in (("Adamant", 3), ("Timid", 10), ("Hardy", 0)):
    def natured(made, level, trainer, pv=_pv):
        made.party([writer.pokemon("SPECIES_GARCHOMP", 50, trainer, pv=pv)])
    picture(f"nature colours {_name}", PLACE, SUMMARY + "right*2 wait !stats r wait !ivs", edit=natured)
picture("Fairy summary", PLACE, SUMMARY + "!info", party=["SPECIES_CLEFAIRY"])
picture("Fairy dex", PLACE, "x wait a wait*4 !list a wait*4 !page", party=["SPECIES_CLEFAIRY"])
picture("Arceus with the Pixie Plate", PLACE, BAG + "a wait !ask a wait*3 a wait*3 !gave a wait b wait*2 b wait*2 b wait x wait up wait a wait*3 a wait*2 a wait*4 !summary",
        bag={"ITEM_PIXIE_PLATE": 1}, party=[("SPECIES_ARCEUS", ["MOVE_JUDGMENT"])])
picture("Arceus in battle with the Pixie Plate", GRASS, "wait*8 !battle", meet=(None, "left", "right"), party=[("SPECIES_ARCEUS", ["MOVE_JUDGMENT"], None, None, 0, "ITEM_PIXIE_PLATE")])


def app(number):
    """Puts that Poketch app on the bottom screen."""
    def edit(made, level, trainer):
        made.put(writer.POKETCH, made.at["Poketch.appRegistry"] + number, b"\x01")
        made.put(writer.POKETCH, "Poketch.appIndex", bytes([number]))
    return edit


MOVE, FOE = "#118,128 wait ", "#196,40 wait "              # the arrows to the next type of the move and of the foe, from Normal; Fairy is the 17th
picture("move tester", PLACE, "wait " + MOVE * 13 + FOE * 16 + "wait !ghost_on_steel " + MOVE * 2 + "!dark_on_steel " + FOE + MOVE * 17 + "!dragon_on_fairy " + MOVE * 2 + "!steel_on_fairy "
        + MOVE + "!fairy_on_fairy " + "#30,128 wait " * 15 + "#107,40 wait " * 12 + "!water_on_ice", edit=app(15))
RULES = dict(undo=[("FLAG_NUZLOCKE_RULES", 1)])
picture("nuzlocke app", PLACE, "wait !first #200,100 wait !second #200,100 wait !third", edit=app(25), **RULES)
picture("nuzlocke menu", PLACE, "y wait*2 a wait down*3 a wait*2 !misc down*2 a wait*3 !rules a wait*3 !next", bag={"ITEM_VS_SEEKER": 1}, register="ITEM_VS_SEEKER", **RULES)
picture("nuzlocke banner", ("maylene", "jubilife_city", 174, 798, "down"), "down !a down !b down !c down !d wait !e", **RULES)


def fallen(made, level, trainer):
    made.party([writer.pokemon("SPECIES_STARAPTOR", level, trainer), writer.pokemon("SPECIES_LUXRAY", level, trainer, 1, fallen=True)])
    made.box([writer.pokemon("SPECIES_BIBAREL", level, trainer, 2, fallen=True), writer.pokemon("SPECIES_GYARADOS", level, trainer, 3)])


picture("the mark of the fallen", PLACE, PARTY + "!party right wait a wait*2 a wait*4 right wait*2 !memo b wait*3 b wait*2 b wait b wait*2 y wait*2 a wait a wait*2 a wait down*2 a wait*4 !box",
        edit=fallen, bag={"ITEM_VS_SEEKER": 1}, register="ITEM_VS_SEEKER", **RULES)
picture("Move Relearner", ("wake", "pastoria_city_east_house", 8, 5, "up"), "a wait*3 a wait*3 a wait*3 a wait*3 a wait*3 !ask a wait*3 a wait*4 a wait*3 a wait*4 !m1 a wait*4 !m2 down*2 wait !m3 a wait*4 !m4 a wait*4 !m5", bag={"ITEM_HEART_SCALE": 3},
        party=["SPECIES_CORVIKNIGHT"])
NEW = ("ABILITY_SHIELD ABSORB_BULB AIR_BALLOON ASSAULT_VEST BINDING_BAND CELL_BATTERY CLEAR_AMULET COVERT_CLOAK EJECT_BUTTON EVIOLITE FAIRY_FEATHER LOADED_DICE "
       "MIRROR_HERB PIXIE_PLATE PUNCHING_GLOVE RED_CARD RING_TARGET ROCKY_HELMET SAFETY_GOGGLES WEAKNESS_POLICY ICE_STONE HEAVY_DUTY_BOOTS").split()
picture("new held items", PLACE, "x wait down*2 a wait*3 !p0 " + " ".join("down " * 7 + f"wait !p{i}" for i in (1, 2, 3)), bag={"ITEM_" + n: 1 for n in NEW})
CARE = "ABILITY_CAPSULE ABILITY_PATCH BOTTLE_CAP GOLD_BOTTLE_CAP ADAMANT_MINT TIMID_MINT SERIOUS_MINT".split()
picture("new medicine", PLACE, BAG + "!items right wait !medicine down*4 wait !mints", bag={"ITEM_" + n: 1 for n in CARE})
picture("the trade with Mindy", ("candice", "snowpoint_city_west_house", 5, 6, "up"), "a wait*3 a wait*3 a wait*3 a wait*3 !choose a wait*2 a " + " ".join(f"wait*2 !{n}" for n in range(16)),
        party=["SPECIES_SNOVER", "SPECIES_SNORLAX"])


picture("the title", PLACE, "", meet="title")
picture("the Continue screen", PLACE, "", meet="continue")
picture("names in the party", PLACE, PARTY + "!party a wait*2 a wait*4 !summary", party=["SPECIES_ALOLAN_NINETALES", "SPECIES_GALARIAN_WEEZING"])
picture("names in the dex", PLACE, "x wait a wait*4 !list a wait*4 !page", party=["SPECIES_ALOLAN_NINETALES", "SPECIES_GALARIAN_WEEZING"])
# Species names of 11 letters, a letter more than the stored name (src/pokemon.c, UsesSpeciesName)
LONG = ["SPECIES_" + n for n in ("CORVIKNIGHT", "MEOWSCARADA", "POLTEAGEIST", "BLACEPHALON", "FLETCHINDER", "CORVISQUIRE")]
picture("long names in the party", PLACE, PARTY + "!party a wait*2 !choose a wait*4 " + " ".join(f"!{n} down wait*2" for n in range(6)), party=LONG)
picture("long names in the dex", PLACE, "x wait a wait*4 !list a wait*4 !page", party=LONG)
picture("long names in a double battle", ("fantina", "route_209_lost_tower_4f", 4, 6, "down"), "down*2 " + " ".join(f"a wait*2 !{n:02}" for n in range(12)), undo=["TRAINER_YOUNG_COUPLE_MIKE_AND_NAT"], party=LONG)
picture("a long name on a trainer's side", ("fantina", "route_211_west", 367, 526, "up"), "up " + " ".join(f"a wait*2 !{n:02}" for n in range(5)) + " #210,170 wait*3 !party #60,40 wait*2 !choose #60,170 wait*3 !summary", undo=["TRAINER_BIRD_KEEPER_ALEXANDRA"], party=LONG)


def boxed(made, level, trainer):
    made.box([writer.pokemon(m, level, trainer, i) for i, m in enumerate(LONG)])


picture("long names in the PC", PLACE, "y wait*2 a wait a wait*2 a wait down*2 a wait*5 " + " ".join(f"!{n} right wait" for n in range(3)) + " a wait*2 !ask", edit=boxed, bag={"ITEM_VS_SEEKER": 1}, register="ITEM_VS_SEEKER")
picture("a long name from an evolution", PLACE, BAG + "right wait a wait a wait*2 !choose a wait*3 a wait*2 " + " ".join(f"!{n:02} a wait*2" for n in range(16)), bag={"ITEM_RARE_CANDY": 1},
        level=15, party=[("SPECIES_FLETCHLING", ["MOVE_TACKLE"]), "SPECIES_SNORLAX"])
picture("a long name at the Name Rater", ("maylene", "eterna_city_condominiums_1f", 8, 11, "up"), " ".join(f"a wait*2 !{n:02}" for n in range(12)), party=LONG)
picture("the national listing", ("roark", "oreburgh_city", 300, 752, "up"), "x wait a wait*4 !regional select wait*3 !national select wait*3 !back select wait*3 b wait*3 b wait*3 x wait a wait*4 !again", party=["SPECIES_WOOLOO", "SPECIES_BIDOOF"])
picture("the battle style stays SET", PLACE, "x wait down*5 wait a wait*3 " + "down*3 wait !at right wait !right left*2 wait !left")
picture("Meloetta turns", GRASS, "wait*3 !aria a wait a wait*5 !fight a " + " ".join(f"wait !{n}" for n in range(12)), meet=(None, "left", "right"), party=[("SPECIES_MELOETTA", ["MOVE_RELIC_SONG"])], level=8)


def egg(made, level, trainer):
    made.party([writer.pokemon("SPECIES_STARAPTOR", level, trainer), writer.pokemon("SPECIES_HIPPOPOTAS", 1, trainer, 1, egg=True)])


picture("Meloetta after the battle", GRASS, "wait*3 a wait a wait*8 linger wait*2 " + SUMMARY + "!summary", meet=(None, "left", "right"), party=[("SPECIES_MELOETTA", ["MOVE_RELIC_SONG"])], level=8)
picture("the banner after a catch", GRASS, "wait*3 #40,170 wait #190,40 wait #60,40 wait #100,170 wait*14 b wait b wait b wait b wait*2 %111,863 down*6 " + " ".join(f"up !{n}" for n in range(8)), meet=(None, "left", "right"),
        bag={"ITEM_MASTER_BALL": 5}, party=["SPECIES_SNORLAX"], **RULES)
picture("an egg hatches", PLACE, "left right " * 150 + "wait !a wait !b a wait !c wait !d wait !e wait !f wait !g wait !h wait !i b wait*2 !j", edit=egg)
picture("into the contest", ("fantina", "contest_hall_lobby", 27, 6, "up"), " ".join(f"a wait*2 !{n:02}" for n in range(34)), party=[("SPECIES_CORVIKNIGHT", ["MOVE_FLY", "MOVE_ROOST"])])


STORAGE = "y wait*2 a wait a wait*2 a wait down*2 a wait*5 "
for _box in range(12, 16):
    def papered(made, level, trainer, number=_box):
        made.box([writer.pokemon(m, level, trainer, i) for i, m in enumerate(("SPECIES_CORVIKNIGHT", "SPECIES_ALOLAN_NINETALES", "SPECIES_WOOLOO"))])
        made.put(writer.BOXES, "PCBoxes.wallpapers", bytes([number]))
    picture(f"wallpaper {_box + 1}", PLACE, STORAGE + "!box", edit=papered, bag={"ITEM_VS_SEEKER": 1}, register="ITEM_VS_SEEKER")
CARED = dict(party=["SPECIES_STARAPTOR"])
picture("the Ability Capsule", PLACE, BAG + "right wait a wait a wait*2 !choose a wait*3 !ask a wait*3 !done", bag={"ITEM_ABILITY_CAPSULE": 1}, party=["SPECIES_SNORLAX"])
picture("the Ability Patch", PLACE, BAG + "right wait a wait a wait*2 !choose a wait*3 !ask a wait*3 !done", bag={"ITEM_ABILITY_PATCH": 1}, **CARED)
picture("the Adamant Mint", PLACE, BAG + "right wait a wait a wait*2 !choose a wait*3 !ask a wait*3 !done", bag={"ITEM_ADAMANT_MINT": 1}, **CARED)
picture("the Bottle Cap", PLACE, BAG + "a wait a wait*2 !choose a wait*3 !ask a wait*3 !done a wait*3 !more", bag={"ITEM_BOTTLE_CAP": 1}, **CARED)


for _move in ("DIG", "DIVE", "SKY_ATTACK"):
    picture(f"{_move} drawn", GRASS, "wait*6 a wait a wait a " + " ".join(f"tick*2 !{n:02}" for n in range(30)), meet=("SPECIES_WOOLOO", "left", "right"), party=[("SPECIES_MEW", ["MOVE_" + _move])], level=5)
picture("few PP", PLACE, SUMMARY + "right*3 wait !page left wait !other", party=[("SPECIES_MEW", ["MOVE_MINIMIZE", "MOVE_BULK_UP", "MOVE_SCREECH", "MOVE_SPITE"])])
picture("the retypes", PLACE, SUMMARY + " ".join(f"!{n} down wait*2" for n in range(6)),
        party=["SPECIES_" + n for n in ("CHARIZARD", "NINETALES", "ELECTIVIRE", "TYRANITAR", "SCEPTILE", "FLYGON")])



def tinted_team(made, level, trainer):
    """The team that wins any battle, at both ends and the middle of the colour variation."""
    made.party([writer.pokemon(m[0], 100, trainer, i, *m[1:2], ability=m[2] if len(m) > 2 else None, pp=60, pv=0x01000300 + i * 0x101 | (0, 31, 63, 10, 50, 20)[i] << 16)
                for i, m in enumerate(STRONG)])


def long_team(made, level, trainer):
    """The same with two names of 11 letters in it, which the Hall of Fame stores cut to 10."""
    team = [m for m in STRONG[:4]] + [("SPECIES_CORVIKNIGHT",), ("SPECIES_BLACEPHALON",)]
    made.party([writer.pokemon(m[0], 100, trainer, i, *m[1:2], ability=m[2] if len(m) > 2 else None, pp=60) for i, m in enumerate(team)])


FAME = ("cynthia@pokemon_league_champion_room", "pokemon_league_champion_room", 8, 13, "up")
picture("Hall of Fame", FAME, "play*4 %8,4 %6,10 " + SUMMARY + "!s0 down wait*2 !s1 down wait*2 !s2 b wait*2 b wait*2 b wait b wait " + FLY.replace("x wait down", "x wait")
        + "right wait right wait up wait a wait*5 %177,842 @12,4 up a wait*2 a wait down*4 a wait*2 down*3 a wait*3 !p0 down wait !p1 down wait !p2", party="strong", edit=tinted_team)
picture("long names in the Hall of Fame", FAME, "play*4 %8,4 %6,10 " + FLY + "right wait right wait up wait a wait*5 %177,842 @12,4 up a wait*2 a wait down*4 a wait*2 down*3 a wait*3 " + "!p0 down wait "
        + "!p1 down wait !p2 down wait !p3 down wait !p4 down wait !p5", party="strong", edit=long_team)

# -- the test kit's menus --------------------------------------------------------
KIT = ("roark", "twinleaf_town_player_house_2f", 3, 10, "left")
ASK = "a wait*2 "


def kit(name, do, down):
    picture("kit " + name, KIT, ASK + " ".join(f"down*{n} wait !menu{i} a wait*2" for i, n in enumerate(down)) + " " + do, party=["SPECIES_MEW"], level=16)


kit("top menu", "", (19,))
kit("warp", "!warp down*11 wait !last", (20,))
kit("move sets", "!page4", (5, 27, 27, 27))
kit("ice stone", "wait*2 !gives", (18, 26))
kit("hidden gift", "wait*2 !gives b wait*2 b wait*2 b wait " + PARTY + "right wait a wait*2 a wait*4 !info right wait !memo right wait !skills", (13, 20))
kit("hidden wild", "a wait a " + " ".join(f"wait !{n:02}" for n in range(12)), (13, 21))


def take(name, folder):
    save, do, meet, more = PICTURES[name]
    more, start = {k: v for k, v in more.items() if k != "start"}, more.get("start", 0)
    try:
        with Game(make(*save, **more)[0]) as game:
            if meet == "title":
                game.run(300)
                game.press("start")
                game.run(300)
                game.press("a")
                for n in range(8):
                    game.run(100)
                    game.emu.screenshot().convert("RGB").save(os.path.join(folder, f"the_title__{n}.png"))
                return name, []
            if meet == "continue":
                for key in ("start", "a", "start"):
                    game.run(300)
                    game.press(key)
                game.run(300)
                game.emu.screenshot().convert("RGB").save(os.path.join(folder, "the_Continue_screen.png"))
                return name, []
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
    wanted = [n for n in PICTURES if n.startswith("kit ") == (os.environ.get("OXIDE_BUILD") == "build-testkit") and (not args.names or any(p.lower() in n.lower() for p in args.names))]
    bad = 0
    for name, faults in each(take, [(n, args.folder) for n in wanted], args.jobs):
        bad += bool(faults)
        print(f"{'FAIL' if faults else 'ok  '}  {name} {' '.join(map(str, faults))}", flush=True)
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
