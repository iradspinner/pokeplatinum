"""The short checks, one entry each: where to stand, what to do, what to see.

`do` is a line of moves, played in order:

    up, down, left, right   a step, up*3 for three; a key's name presses it
    wait, tick              two seconds, a sixth of one
    #x,y                    tap the bottom screen
    @x,z and %x,z           walk there; walk out by that door or stair
    talk, no, play          A until free; talk and turn it down; talk and battle until free
    &NAME?                  walk up to that object, turn the pages with B and say no
    &NAME, &NAME+, ~NAME    walk up to that object and talk, and battle if it comes to that;
                            across a counter; the same with the battle at its own pace
    linger                  the battle at its own pace, from where it stands
    save, reload            save; off and on again
    !name                   keep the screen under that name

Then `says` must have been said and `never` must not, `beats` are the trainers
fought in order, `met` some of them in any, `gets` what the bag gained, `ends` the map stood on, and
`party_is` is {slot: {field: value}} as the OxiDex reads the party afterwards
(`moves+` for a move among the four). `absent` and `there` name objects.
`after` ({late: first}) wants the late line never said before the first.
"""
from tools.oxide.savemaker import save as writer
from tools.oxide.savemaker.road import Road

STRONG = ("SPECIES_TURTWIG", 0, "strong")
SCENES = {}


def scene(name, save, do, says=(), never=(), after=None, beats=None, gets=None, ends=None, sets=(), party_is=None, boxes=None, absent=None, there=(), at=None, met=(), **more):
    SCENES[name] = (save, do, dict(says=says, never=never, met=met, after=after or {}, beats=beats, gets=gets or {}, ends=ends, sets=sets, party=party_is or {}, boxes=boxes or {}, absent=absent, there=there, at=at), more)


def act(game, header, do):
    for word in do.split():
        word, _, times = word.partition("*")
        for _ in range(int(times or 1)):
            if word == "play":
                game.fight(shots=True)
            elif word == "linger":          # the battle in front of you at its own pace, nobody brought down or healed
                game.fight(hurry=False, shots=True)
            elif word == "talk":
                game.talk()
            elif word == "no":              # B turns the pages and says no
                game.press("a", after=40)
                game.talk(key="b")
            elif word in ("save", "reload"):
                getattr(game, word)()
            elif word == "wait":
                game.run(120)
            elif word == "tick":            # a short wait, to follow an animation
                game.run(10)
            elif word in ("up", "down", "left", "right"):
                game.step(word)
            elif word[0] == "!":            # keep this screen for a person to look at
                game.snaps[word[1:]] = game.emu.screenshot().convert("RGB")
            elif word[0] == "#":            # a tap on the bottom screen
                game.touch(*map(int, word[1:].split(",")))
            elif word[0] == "%":
                Road(game, game.header().upper(), "Barry").leave({tuple(map(int, word[1:].split(",")))})
                game.settle(300)
            elif word[0] == "~":            # meets somebody and fights at the battle's own pace
                Road(game, game.header().upper(), "Barry").meet(word[1:])
                game.fight(hurry=False, shots=True)
            elif word[0] in "&@":
                road = Road(game, game.header().upper(), "Barry")
                if word[-1] == "?":
                    road.meet(word[1:-1], refuse=True)
                elif word[0] == "@":
                    road.travel({tuple(map(int, word[1:].split(",")))})
                else:
                    road.meet(word[1:].rstrip("+"), counter=word.endswith("+"))
                    game.fight(shots=True)
                    game.run(60)                # the map stands still for a moment before a win's last words
                    game.fight(shots=True)
            else:
                game.press(word, after=40)
        game.listen()
        game.watch()
        game.shot()


def judge(game, header, do, want):
    before = {item: game.count(item) for item in want["gets"]}
    act(game, header, do)
    fought = game.fought
    found = [(f"says: {w}", game.said(w)) for w in want["says"]]
    found += [(f"never says: {w}", not game.said(w)) for w in want["never"]]
    for late, first in want["after"].items():       # never, or only once something else was said
        told = [next((i for i, h in enumerate(game.heard) if w in h), None) for w in (first, late)]
        found.append((f"{late} only after {first}, heard at {told[1]} and {told[0]}", told[1] is None or told[0] is not None and told[0] < told[1]))
    if want["beats"] is not None:
        found.append((f"battles: {' '.join(want['beats']) or 'none'}, seen {' '.join(fought) or 'none'}", fought == list(want["beats"])))
    found += [(f"{foe} battles, seen {' '.join(fought)}", foe in fought) for foe in want["met"]]
    for item, gain in want["gets"].items():
        now = game.count(item) - before[item]
        found.append((f"{gain} {item}, seen {now}", now == gain))
    found += [(f"{flag} is set", bool(game.flag(flag))) for flag in want["sets"]]
    seen = game.look() if want["party"] or want["boxes"] else {}
    team, stored = seen.get("party"), {m["slot"]: m["species"] for m in seen.get("boxes", [])}
    found += [(f"{slot} holds {who}, seen {stored}", stored.get(slot) == who) for slot, who in want["boxes"].items()]
    for slot, fields in want["party"].items():
        for field, value in fields.items():
            now = team[slot][field.rstrip("+")] if slot < len(team) else None
            found.append((f"party {slot}: {field} {value}, seen {now}", value in (now or ()) if field[-1] == "+" else now == value))
    if want["absent"] is not None:
        events = Road(game, header, "Barry").events["object_events"]
        here = {e["id"].replace("LOCALID_", "") for i, e in enumerate(events) if i in game.objects()}
        found += [(f"{who} is not there", who not in here) for who in want["absent"]]
        found += [(f"{who} is there", who in here) for who in want["there"]]
    if want["at"]:
        found.append((f"ends at {want['at']}, seen {game.where()[1:]}", game.where()[1:] == want["at"]))
    if want["ends"]:
        found.append((f"ends on {want['ends']}", game.header() == want["ends"]))
    if not all(held for _, held in found):
        found.append((f"stood at {game.where()}, last heard: " + " / ".join(h for h in game.heard if len(h) > 14)[-600:], False))
    return found


# -- gifts and trainers' prizes ----------------------------------------------
scene("BrightPowder from Dallas", ("maylene@route_209", "route_203", 215, 757, "up"), "&YOUNGSTER_DALLAS &YOUNGSTER_DALLAS",
      beats=["TRAINER_YOUNGSTER_DALLAS"], gets={"ITEM_BRIGHTPOWDER": 1})
scene("Focus Band from Colin", ("gardenia@jubilife_city", "oreburgh_mine_b2f", 15, 2, "down"), "&WORKER_COLIN &WORKER_COLIN",
      gets={"ITEM_FOCUS_BAND": 1})
scene("Flame Orb from Trey", ("volkner@route_222_gate_to_sunyshore_city", "route_222", 755, 782, "left"),
      "&RICH_BOY_TREY &RICH_BOY_TREY", beats=["TRAINER_RICH_BOY_TREY"], gets={"ITEM_FLAME_ORB": 1})
scene("Toxic Orb from Clayton", ("cynthia", "victory_road_2f", 23, 27, "down"), "&VETERAN_CLAYTON &VETERAN_CLAYTON",
      beats=["TRAINER_VETERAN_CLAYTON"], gets={"ITEM_TOXIC_ORB": 1})
# The hiker's words change only once his boots are found, and he pays for them once.
scene("the hiker's boots lost on Route 217", ("candice", "route_217_west_house", 4, 7, "up"),
      "&HIKER !lost %4,8 &ITEM_HM08 !boots %293,311 &HIKER !found &HIKER",
      says=["run home in my socks", "could stop me", "You found my boots?"], after={"You found my boots?": "could stop me"},
      gets={"ITEM_HEAVY_DUTY_BOOTS": 1, "ITEM_ICICLE_PLATE": 1})
scene("TM64 from Jose, and no Ability Patch", ("volkner", "route_228", 777, 330, "up"), "&ACE_TRAINER_JOSE &ACE_TRAINER_JOSE",
      beats=["TRAINER_ACE_TRAINER_JOSE"], gets={"ITEM_ABILITY_PATCH": 0, "ITEM_TM64": 1})
# Evan and Mary float side by side, so one tile brings both, and each prize still comes. Haley and
# Sheltin swim up and down, so it is chance who is met first and whether Evan and Mary fight one by one
# or as a pair. The prizes are the check, since only a win gives them.
scene("the Dragon Scale and DeepSeaScale from Evan and Mary", ("byron", "route_213", 663, 836, "down"), "&SWIMMER_MARY &SWIMMER_MARY",
      gets={"ITEM_DRAGON_SCALE": 1, "ITEM_DEEPSEASCALE": 1})
scene("the DeepSeaTooth from Sheltin", ("byron", "route_213", 663, 836, "down"), "&SWIMMER_SHELTIN*4",
      gets={"ITEM_DEEPSEATOOTH": 1})
scene("the two Brine TMs on Route 210", ("byron@celestic_town", "route_210_north", 570, 537, "up"), "&BLACK_BELT &BLACK_BELT",
      says=["How does Defog work?"], gets={"ITEM_TM55": 2}, undo=["FLAG_UNUSED_0x03CE"])
scene("the Lum Berry in Eterna's flats", ("fantina@cycle_shop", "eterna_city_condominiums_2f", 8, 5, "down"),
      "&EXPERT_F &EXPERT_F", gets={"ITEM_LUM_BERRY": 1})
scene("the Defog HMs in Floaroma", ("gardenia@route_205_south", "floaroma_town_middle_house", 4, 7, "up"),
      "&TWIN &TWIN", gets={"ITEM_HM05": 2})
scene("the Quick Claw in Jubilife", ("gardenia@route_204_south", "jubilife_city_condominiums_1f", 4, 7, "up"),
      "&BEAUTY &BEAUTY", gets={"ITEM_QUICK_CLAW": 1})
scene("the Sitrus Berry in Veilstone", ("wake@route_214", "veilstone_city", 688, 625, "up"), "&ROUGHNECK_2 &ROUGHNECK_2",
      says=["take this Berry"], gets={"ITEM_SITRUS_BERRY": 1}, undo=["FLAG_RECEIVED_VEILSTONE_CITY_TM63"])
scene("the Silk Scarf on Route 221", ("byron@canalave_city", "route_221_house", 4, 7, "up"), "&EXPERT_M",
      gets={"ITEM_SILK_SCARF": 1}, undo=[("VAR_ROUTE_221_HOUSE_REWARD_INDEX", 2), ("VAR_DAILY_RANDOM_LEVEL", 100)])
scene("the Chilan Berry on Route 203", ("gardenia@jubilife_city", "route_203", 215, 757, "up"), "&ITEM_CHILAN_BERRY",
      gets={"ITEM_CHILAN_BERRY": 1})
scene("the third Ability Capsule", ("cynthia", "victory_road_2f", 42, 12, "right"), "&ITEM_ABILITY_CAPSULE",
      gets={"ITEM_ABILITY_CAPSULE": 1})
scene("the Rock Tomb man at Oreburgh Gate", ("gardenia@jubilife_city", "oreburgh_gate_1f", 6, 22, "right"), "right play &HIKER",
      gets={"ITEM_TM86": 0})

# -- the optional bosses -----------------------------------------------------
scene("Argenta asks, battles and pays once", ("byron@canalave_city", "pal_park_lobby", 3, 5, "left"),
      "&HALL_MATRON_ARGENTA &HALL_MATRON_ARGENTA", beats=["TRAINER_DUMMY_086"], gets={"ITEM_BOTTLE_CAP": 3},
      says=["I came to see the", "over so quickly", "Raise each one with care"], undo=["TRAINER_DUMMY_086", "FLAG_UNUSED_0x054D"])
scene("Argenta says not today", ("byron@canalave_city", "pal_park_lobby", 3, 5, "left"), "left no",
      beats=[], says=["Not today?"], undo=["TRAINER_DUMMY_086", "FLAG_UNUSED_0x054D"])
scene("Thorton asks, battles and gives a starter", ("byron@iron_island", "fuego_ironworks_building", 31, 20, "up"),
      "&FACTORY_HEAD_THORTON &FACTORY_HEAD_THORTON", beats=["TRAINER_DUMMY_077"],
      says=["Beat me, and you can pick one", "So, the CINDERACE it is?"])
scene("Thorton keeps the gift from a full party", ("byron@iron_island", "fuego_ironworks_building", 31, 20, "up"),
      "&FACTORY_HEAD_THORTON", says=["full"], party=[("SPECIES_MEWTWO", ["MOVE_ERUPTION", "MOVE_HEAT_WAVE", "MOVE_EARTH_POWER"],
      "ABILITY_MOLD_BREAKER")] * 6, level=100)
scene("Dahlia's battle opens the prize counter and gives a Mint", ("wake@pastoria_city_gym", "game_corner", 5, 10, "up"),
      "&ARCADE_STAR_DAHLIA &ARCADE_STAR_DAHLIA", says=["The prize counter next door trades only", "Defense and Sp. Def stats are swapped"])
scene("the prize counter points to Dahlia", ("wake@pastoria_city_gym", "veilstone_city_prize_exchange", 4, 7, "up"), "&RECEPTIONIST+", says=["Dahlia"])
scene("Darach stops you, battles and gives the egg", ("wake@pastoria_city_gym", "pokemon_mansion", 33, 15, "up"),
      "up play up*3 &MAID_TROPHY_GARDEN", beats=["TRAINER_DUMMY_008"], says=["Hold, please! I am Darach", "Egg"])
scene("the maids' knockout", ("wake@pastoria_city_gym", "pokemon_mansion", 3, 7, "left"), "&MAID_FAR_WEST &MAID_FAR_WEST",
      gets={"ITEM_ABILITY_CAPSULE": 1})
scene("Rocco by the coins clerk", ("wake@route_214", "game_corner", 5, 10, "up"), "&ROUGHNECK_ROCCO &ROUGHNECK_ROCCO",
      beats=["TRAINER_GAME_CORNER_CHALLENGER"])

# -- gone with their split (docs/oxide/expiring-fights.md): the badge takes them, unless they were beaten first --
COUNTER = ("veilstone_city_prize_exchange", 4, 7, "up")
LOOK = "@4,6 up a wait*3 a wait*3 b wait*3 b wait*3 b wait*2"      # A at the open menu would buy, so B backs out
scene("Dahlia is gone after Wake", ("wake", "game_corner", 5, 10, "up"), "", absent=["ARCADE_STAR_DAHLIA"], there=["ROUGHNECK_ROCCO"])
scene("Dahlia stays with her Mint if beaten first", ("wake", "game_corner", 5, 10, "up"), "&ARCADE_STAR_DAHLIA", says=["Your last spin, it waits for you!"], beats=[],
      undo=[("TRAINER_DUMMY_007", 1)])
scene("the prize counter opens without Dahlia after Wake", ("wake", *COUNTER), LOOK, says=["tour has moved on", "exchange"], never=["waits inside the Game Corner"])
scene("the prize counter for a player who beat Dahlia", ("wake", *COUNTER), LOOK, says=["exchange"], never=["tour has moved on"], undo=[("TRAINER_DUMMY_007", 1)])
scene("Darach is gone after Wake and the aisle is open", ("wake", "pokemon_mansion", 33, 15, "up"), "up*4", at=(33, 11), beats=[], absent=["DARACH", "CAITLIN"],
      never=["Hold, please!"], there=["MAID_FAR_WEST"])
scene("Darach stays with the Egg if beaten first", ("wake", "pokemon_mansion", 33, 15, "up"), "&DARACH", says=["I have kept the Egg for you."], beats=[],
      undo=[("TRAINER_DUMMY_008", 1), ("VAR_POKEMON_MANSION_DARACH_STATE", 1)], party=["SPECIES_SNORLAX"])
scene("the maids' knockout is over after Wake", ("wake", "pokemon_mansion", 3, 7, "left"), "&MAID_FAR_WEST", says=["over for the season"], beats=[], never=["Would you like to try?"])
scene("the maids' Capsule waits past Wake", ("wake", "pokemon_mansion", 3, 7, "left"), "&MAID_FAR_WEST", says=["asked me to keep this"], beats=[], gets={"ITEM_ABILITY_CAPSULE": 1},
      undo=[("TRAINER_LADY_CELESTE", 1)])
scene("Thorton is gone after Byron", ("byron", "fuego_ironworks_building", 31, 20, "up"), "", absent=["FACTORY_HEAD_THORTON"], there=["MR_FUEGO"])
scene("Thorton stays with the rental if beaten first", ("byron", "fuego_ironworks_building", 31, 20, "up"), "&FACTORY_HEAD_THORTON", says=["I kept your rental"], beats=[],
      undo=[("TRAINER_DUMMY_077", 1)])
scene("Argenta is gone after Byron", ("byron", "pal_park_lobby", 3, 5, "left"), "", absent=["HALL_MATRON_ARGENTA"], there=["POKEFAN_M"], undo=["TRAINER_DUMMY_086", "FLAG_UNUSED_0x054D"])
scene("Argenta stays with her gift if beaten first", ("byron", "pal_park_lobby", 3, 5, "left"), "&HALL_MATRON_ARGENTA", says=["I kept my gift for you."], beats=[],
      gets={"ITEM_BOTTLE_CAP": 3}, undo=[("TRAINER_DUMMY_086", 1), "FLAG_UNUSED_0x054D"])
scene("Argenta never comes if the double waits for Byron", ("byron", "pal_park_lobby", 7, 18, "up"), "up play @2,5", absent=["HALL_MATRON_ARGENTA"],
      undo=["TRAINER_DUMMY_086", "TRAINER_DUMMY_009", "TRAINER_DUMMY_050", ("VAR_PAL_PARK_LOBBY_STATE", 1)], party="strong")
DINERS = ["GENTLEMAN_LEONARDO", "SOCIALITE_REBECCA", "RICH_BOY_ROMAN", "LADY_KYLIE", "COLLECTOR_EUGINE", "AROMA_LADY_ALISON", "VETERAN_EMANUEL", "LASS_BLYTHE",
          "SCIENTIST_EMILIO", "BREEDER_KAYLEE"]
scene("the meals end after Volkner", ("volkner", "restaurant", 9, 11, "up"), "&WAITER", says=["has come to its end", "special is another matter"], beats=[], absent=DINERS,
      there=["CHEF_BASIL", "WAITRESS_ROSEMARY"])
scene("the chef still cooks after Volkner", ("volkner", "restaurant", 5, 10, "down"), "&CHEF_BASIL &CHEF_BASIL", beats=["TRAINER_DUMMY_363", "TRAINER_DUMMY_364"], gets={"ITEM_LEFTOVERS": 1})
scene("the waiter after Volkner and the special", ("volkner", "restaurant", 9, 11, "up"), "&WAITER", says=["You had the chef’s special"], never=["Ask for it at"], undo=[("FLAG_UNUSED_0x03D6", 1)])
scene("the meal's Mint waits past Volkner", ("volkner", "restaurant", 9, 11, "up"), "&WAITER", beats=[], there=DINERS, absent=[],
      gets={"ITEM_NAUGHTY_MINT": 1}, undo=[("VAR_UNUSED_0x40AF", 45), ("FLAG_UNUSED_0x03D4", 1), ("TRAINER_VETERAN_EMANUEL", 1)])

# The seven prizes of trainers who are passing through: asked, turned down, won, gone, and kept back by a full Bag.
_PASSING = (
    # name, who is spoken to, map, tile, before their boss, after, trainers, prizes, the prize's flag, what they say
    ("Dolly", "IDOL_DOLLY", "route_205_north", (264, 531), "gardenia@eterna_city", "gardenia", ("155",), ("ITEM_EVIOLITE",), "0x0163",
     ("Forever Young", "gets a new winner", "Cut! Cut!", "goes to the star"), "Stage fright?", "I kept your"),
    ("Jo and Hank", "COWGIRL_JO", "route_229", (803, 437), "stark", "cyrus 3", ("156", "157"), ("ITEM_ASSAULT_VEST",), "0x02D9",
     ("Step right up!", "sky’s split open", "MILTANK", "DUBWOOL", "many a time"), "No shame in that", "right here"),
    ("Janus", "SCIENTIST_JANUS", "route_228", (782, 330), "stark", "cyrus 3", ("150",), ("ITEM_ABILITY_PATCH",), "0x0976",
     ("You didn’t see me", "Once Cyrus is finished", "DRIFBLIM", "never"), "Then walk on", "I still have the"),
    ("Nima and Blaise", "BATTLE_GIRL_NIMA", "route_225", (637, 337), "stark", "cyrus 3", ("151", "152"), ("ITEM_TM21", "ITEM_TM70"), "0x0095",
     ("Breathe in. Breathe out.", "IF it calms!", "CHIMECHO", "MEGANIUM", "TAKE", "number 1 of 6"), "Another day, then", "kept your two TMs"),
    ("Percy", "GENTLEMAN_PERCY", "sunyshore_city", (857, 787), "volkner@sunyshore_city_gym_room_1", "volkner", ("149",), ("ITEM_WEAKNESS_POLICY",), "0x02CE",
     ("door-to-door insurance", "until the lights", "TORTERRA", "No forms and no fees"), "Do sleep on it", "signed and sealed"),
)
for _name, _who, _map, _at, _before, _after, _slots, _prizes, _flag, _says, _no, _kept in _PASSING:
    _team, _gifts = [f"TRAINER_DUMMY_{t}" for t in _slots], {i: 1 for i in _prizes}
    scene(f"{_name}: the battle and the prize, once", (_before, _map, *_at, "up"), f"!spot &{_who} !after &{_who}", beats=_team, says=_says, gets=_gifts, party="strong", undo=[*_team, f"FLAG_UNUSED_{_flag}"])
    scene(f"{_name}: turned down", (_before, _map, *_at, "up"), f"&{_who}?", beats=[], says=[_no], gets={i: 0 for i in _prizes}, undo=[*_team, f"FLAG_UNUSED_{_flag}"])
    scene(f"{_name}: gone after the boss", (_after, _map, *_at, "up"), "!spot", absent=[_who], beats=[])
    scene(f"{_name}: gone after the boss once paid", (_after, _map, *_at, "up"), "", absent=[_who], undo=[(t, 1) for t in _team] + [(f"FLAG_UNUSED_{_flag}", 1)])
    scene(f"{_name}: waits with a prize the Bag refused", (_after, _map, *_at, "up"), f"&{_who}", beats=[], says=[_kept], gets=_gifts, undo=[(t, 1) for t in _team] + [f"FLAG_UNUSED_{_flag}"])
CIRCUS = ("route_222", 785, 788, "up")
_BINGO, _ORSINO = "TRAINER_DUMMY_158", "TRAINER_DUMMY_165"
_FRESH = [_BINGO, _ORSINO, "FLAG_UNUSED_0x02D7", "FLAG_UNUSED_0x02D6"]
scene("the circus: both acts back to back", ("volkner@sunyshore_city_gym_room_1", *CIRCUS), "!spot &BINGO !after &ORSINO &BINGO", beats=[_BINGO, _ORSINO], party="strong",
      says=["Last nights by the sea!", "with no rest in between!", "Eject Button is yours", "The second act begins at once", "It is", "A Red", "The curtain is down", "What a show!"],
      after={"The second act begins at once": "Eject Button is yours"}, gets={"ITEM_EJECT_BUTTON": 1, "ITEM_RED_CARD": 1},
      undo=_FRESH)
scene("the circus: Orsino waits his turn", ("volkner@sunyshore_city_gym_room_1", *CIRCUS), "&ORSINO &BINGO?", beats=[], says=["The first act is Bingo’s", "The tent stays up until"], undo=_FRESH)
scene("the circus: Orsino asks again after a loss", ("volkner@sunyshore_city_gym_room_1", *CIRCUS), "&BINGO &ORSINO", beats=[_ORSINO], party="strong",
      says=["still waiting", "You never saw the second act", "A Red"], gets={"ITEM_EJECT_BUTTON": 0, "ITEM_RED_CARD": 1}, undo=[(_BINGO, 1), _ORSINO, ("FLAG_UNUSED_0x02D7", 1), "FLAG_UNUSED_0x02D6"])
scene("the circus: gone after Volkner", ("volkner", *CIRCUS), "!spot", absent=["BINGO", "ORSINO"], beats=[])
scene("the circus: gone after Volkner once paid", ("volkner", *CIRCUS), "", absent=["BINGO", "ORSINO"],
      undo=[(_BINGO, 1), (_ORSINO, 1), ("FLAG_UNUSED_0x02D7", 1), ("FLAG_UNUSED_0x02D6", 1)])
scene("the circus: waits with prizes the Bag refused", ("volkner", *CIRCUS), "&BINGO &ORSINO", beats=[], gets={"ITEM_EJECT_BUTTON": 1, "ITEM_RED_CARD": 1},
      undo=[(_BINGO, 1), (_ORSINO, 1), "FLAG_UNUSED_0x02D7", "FLAG_UNUSED_0x02D6"])
scene("Dolly's cameraman", ("gardenia@eterna_city", "route_205_north", 264, 531, "up"), "&CAMERAMAN", beats=[], says=["We’re filming Dolly here until"], undo=["TRAINER_DUMMY_155"])

# -- the Seven Stars ---------------------------------------------------------
scene("the restaurant is closed before Rowan's report", ("spear pillar", "restaurant", 9, 11, "up"), "play",
      says=["We are closed for now"], ends="valor_lakefront")
scene("a meal at the restaurant", ("volkner@route_222", "restaurant", 9, 11, "up"), "&WAITER &WAITER",
      says=["five dishes in five flavors", "Its Mint raises Attack"])
scene("the chef's special", ("volkner@route_222", "restaurant", 5, 10, "down"), "&CHEF_BASIL &CHEF_BASIL",
      gets={"ITEM_LEFTOVERS": 1})

# -- the story ---------------------------------------------------------------
scene("Saturn's button names the way on", ("saturn 2@galactic_hq_control_room", "galactic_hq_control_room", 8, 12, "up"),
      "&SATURN @8,6 up talk", beats=["TRAINER_COMMANDER_SATURN_GALACTIC_HQ"],
      says=["Stark Mountain. Mars and Jupiter went along", "There’s a ferry from Snowpoint City"], absent=["SATURN", "CHARON"])
scene("nobody of Team Galactic stays on Mt. Coronet", ("volkner", "mt_coronet_6f", 10, 13, "down"), "wait", absent=["GALACTIC_GRUNT", "OBJECT_2"])
scene("Barry on Route 209", ("maylene@route_209_gate_to_hearthome_city", "route_209_gate_to_hearthome_city", 3, 7, "right"),
      "right*2 play right*3", beats=["TRAINER_RIVAL_ROUTE_209_TURTWIG"], says=["sent out STARAPTOR", "sent out SERPERIOR"])
scene("Tyche and Hermes in Veilstone", ("maylene@veilstone_city/2", "veilstone_city", 700, 597, "left"), "play &COUNTERPART play",
      says=["Tyche:", "Hermes:", "And make ourselves scarce"])
scene("Barry at Canalave's library", ("byron@canalave_city/4", "canalave_city", 38, 722, "up"), "&RIVAL_LIBRARY",
      says=["come with me to the library"], absent=["RIVAL_LIBRARY"])
for _way, _at in (("west", (880, 558)), ("east", (881, 558))):
    scene(f"Palmer turns you back, {_way} tile", ("cynthia", "route_224", *_at, "up"), "up play", beats=[])
scene("Palmer asks first, gives the Patch once and opens the road", ("cynthia", "route_224", 879, 558, "up"),
      "&TOWER_TYCOON_PALMER &TOWER_TYCOON_PALMER @881,558 up*4", beats=["TRAINER_DUMMY_125"], says=["The road north is open!"],
      gets={"ITEM_ABILITY_PATCH": 1}, at=(881, 554), party="strong")
scene("the storage key's grunt", ("saturn 2@veilstone_city", "veilstone_city", 721, 595, "up"), "&GRUNT_M_STORAGE_KEY",
      says=["I don’t know anything about any Storage Key!", "The Storage Key for entering the Team Galactic hideout, I have right here."],
      sets=["FLAG_AGREED_WITH_LOOKER_TO_ENTER_HIDEOUT"])
scene("Looker opens HQ's door in the warehouse", ("saturn 2@veilstone_city_galactic_warehouse", "veilstone_city_galactic_warehouse", 8, 10, "up"), "up*2 play %13,3",
      ends="galactic_hq_b2f", absent=[])
scene("the grunt on HQ's B1F", ("saturn 2@galactic_hq_b1f", "galactic_hq_b1f", 4, 7, "right"), "play",
      says=["They finally gave me some Pokémon!"])
scene("Lucas in Victory Road for a girl", ("barry 6@victory_road_1f", "victory_road_1f", 15, 78, "up"), "up play",
      beats=["TRAINER_DUMMY_782"], says=["Lucas"], gender=1)
# Which of his two teams a save has is the lowest bit of the trainer's secret number (ScrCmd_GetHiddenTeam).
for _secret, _team in ((32454, "DIALGA"), (32455, "PALKIA")):
    scene(f"Cyrus in the Distortion World, with {_team.title()}", ("cyrus 3@distortion_world_b7f#5", "distortion_world_b7f", 85, 78, "up"), "play up*2 play up*4 a play",
          says=["DUSKNOIR", _team, "Now let\u2019s go meet GIRATINA"], edit=lambda made, level, trainer, secret=_secret: made.word(writer.PLAYER, "PlayerSave.info.id", 25097 | secret << 16))
# Charon's six places are the next six bits of it (src/trainer_data.c), and Nima, Blaise and five Ace Trainers read the digits out.
CHARON = (("NIHILEGO", 0, "FERROTHORN", 3), ("ARTICUNO", 1, "PORYGON2", 2), ("STARMIE", 5, "NINETALES", 9),
          ("MACHAMP", 4, "GRAPPLOCT", 8), ("VOLCARONA", 6, "REGIROCK", 7), ("METAGROSS", 4, "MOLTRES", 3))
CODE_HOLDERS = (("QUINN", "route_225"), ("SAUL", "route_227"), ("MIKAYLA", "route_227"), ("JOSE", "route_228"), ("SANDRA", "route_229"))


def secret_id(bits):
    return lambda made, level, trainer: made.word(writer.PLAYER, "PlayerSave.info.id", 25097 | bits << 17)


for _bits in (0b000000, 0b111111, 0b101010, 0b010101, 0b110010):
    _six = [CHARON[i][2 * (_bits >> i & 1)] for i in range(6)]
    _not = [CHARON[i][2 - 2 * (_bits >> i & 1)] for i in range(6)]
    _code = "".join(str(CHARON[i][1 + 2 * (_bits >> i & 1)]) for i in range(6))
    scene(f"Charon with the code {_code}", ("stark@stark_mountain_room_3", "stark_mountain_room_3", 7, 16, "up"), "play up play",
          beats=["TRAINER_SCIENTIST_CHARON_STARK_MOUNTAIN"], says=["let me check your sums!", *_six, "My sums! All of them wrong!"], never=[f"sent out {x}" for x in _not],
          edit=secret_id(_bits))
for _place, (_who, _map) in enumerate(CODE_HOLDERS, 1):            # Nima and Blaise give the first, below
    _x, _z = {"QUINN": (624, 365), "SAUL": (755, 308), "MIKAYLA": (751, 295), "JOSE": (777, 330), "SANDRA": (820, 420)}[_who]
    scene(f"{_who.title()} gives a digit of Charon's code", ("volkner", _map, _x, _z, "up"), f"&ACE_TRAINER_{_who} &ACE_TRAINER_{_who}",
          beats=[f"TRAINER_ACE_TRAINER_{_who}"], says=[f"number {_place + 1} of 6: {CHARON[_place][1 + 2 * (_place % 2)]}"], edit=secret_id(0b101010))
for _who in ("ARTICUNO", "CRESSELIA", "PHEROMOSA"):
    scene(f"Acuity Cavern holds {_who.title()}", ("volkner", "acuity_cavern", 14, 12, "up"), "&UXIE", says=[f"{_who} disappeared deep into its cavern..."],
          undo=[("VAR_LEGENDARY_POOL_ACUITY_SPECIES", "SPECIES_" + _who)])
scene("Verity Cavern is empty while the roamers are off", ("volkner", "verity_cavern", 12, 15, "up"), "", absent=["MESPRIT"])
scene("the tutor of the last moves takes Cinderace", ("volkner", "route_228_north_house", 4, 4, "up"), "&EXPERT_M &EXPERT_M",
      says=["CINDERACE", "not bonded strongly enough"], never=["can’t learn a move"], party=["SPECIES_CINDERACE"] * 2)
scene("Mindy's trade", ("candice", "snowpoint_city_west_house", 4, 7, "up"), "&MINDY &MINDY", says=["SUICUNE", "Is SUICUNE seeing lots of new places"], never=["Give it back"], party=["SPECIES_SNOVER"] * 2)
scene("Oreburgh's trade", ("gardenia", "oreburgh_city_north_house_1f", 11, 8, "up"), "&SCHOOL_KID_F &SCHOOL_KID_F", says=["for my VULLABY?", "Be nice to my VULLABY!"],
      never=["MACHOP", "DITTO"], party=["SPECIES_BIDOOF"] * 2)
scene("Eterna's trade", ("fantina", "eterna_city_condominiums_1f", 5, 6, "up"), "&NINJA_BOY &NINJA_BOY", says=["for my POPPLIO?", "balloons out of water", "Is that POPPLIO I traded you"],
      never=["BUIZEL", "CHATOT"], party=["SPECIES_BIDOOF"] * 2)
scene("the Meister's trade", ("volkner", "route_226_house", 4, 7, "up"), "&MEISTER &MEISTER", says=["MELOETTA"], party=["SPECIES_FINNEON"] * 2)
scene("Canalave's trade", ("byron", "canalave_city", 41, 756, "up"), "&QUAY_SAILOR &QUAY_SAILOR",
      says=["None of my crew has slept in days", "is watching me", "Would you trade one for my CHATOT?", "Not a peep!", "slept like logs"],
      never=["no TENTACOOL"], party=["SPECIES_TENTACOOL"] * 2, party_is={0: {"species": "SPECIES_CHATOT", "ability": "Punk Rock", "item": "Chesto Berry"}})
scene("Canalave's trade refuses another Pokemon", ("byron", "canalave_city", 41, 756, "up"), "&QUAY_SAILOR", says=["no TENTACOOL"],
      never=["Not a peep!"], party=["SPECIES_TENTACRUEL"] * 2, party_is={0: {"species": "SPECIES_TENTACRUEL"}})
scene("Canalave's trade turned down", ("byron", "canalave_city", 41, 756, "up"), "no", says=["another night with my"],
      never=["Not a peep!", "no TENTACOOL"], party=["SPECIES_TENTACOOL"] * 2, party_is={0: {"species": "SPECIES_TENTACOOL"}})
# What the base ROM added and Ian took out (2026-12-25). Each person's tile is free to walk onto.
for _map, _x, _z in (("twinleaf_town", 117, 870), ("twinleaf_town", 106, 880), ("route_201", 118, 848), ("route_201", 119, 848),
                     ("oreburgh_city", 285, 757), ("eterna_city", 315, 563), ("hearthome_city", 501, 698), ("veilstone_city", 686, 612),
                     ("pastoria_city", 587, 828), ("canalave_city", 41, 732), ("snowpoint_city", 369, 223), ("sunyshore_city", 843, 748),
                     ("pokemon_league", 851, 561), ("mt_coronet_outside_south", 45, 13),
                     ("resort_area", 821, 454), ("stark_mountain_room_1", 32, 25), ("turnback_cave_giratina_room", 13, 15),
                     ("battleground", 6, 8), ("hearthome_city_pokemon_fan_club", 8, 4)):
    scene(f"nobody at {_x},{_z} in {_map}", ("hall of fame", _map, _x, _z + 1, "up"), "up", at=(_x, _z))
scene("nobody at 9,12 in mt_coronet_outside_north", ("hall of fame", "mt_coronet_outside_north", 10, 12, "left"), "left", at=(9, 12))
for _who, _map, _x, _z in (("ROARK", "oreburgh_city_gym", 6, 3), ("GARDENIA", "eterna_city_gym", 12, 3), ("FANTINA", "hearthome_city_gym_leader_room", 5, 10),
                           ("MAYLENE", "veilstone_city_gym", 13, 4), ("CRASHER_WAKE", "pastoria_city_gym", 14, 4), ("BYRON", "canalave_city_gym", 17, 3),
                           ("CANDICE", "snowpoint_city_gym", 12, 3), ("VOLKNER", "sunyshore_city_gym_room_3", 12, 3)):
    scene(f"no rematch and no Happiny beside {_who.replace('_', ' ').title()}", ("hall of fame", _map, _x, _z + 1, "up"), f"up &{_who}", beats=[])
scene("the Battleground is shut before the League", ("volkner", "survival_area", 652, 339, "up"), "up*2 play", ends="survival_area")

# -- field moves by badge, with nobody in the party who knows them ------------
PLAIN = ["SPECIES_LUCARIO", "SPECIES_GARDEVOIR"]
for _move, _used, _before, _after, _map, _x, _z, _face, _line in (
        ("Rock Smash", "used Rock Smash!", "roark@oreburgh_city", "gardenia", "oreburgh_gate_1f", 11, 24, "down", "may be able to smash it"),
        ("Cut", "used Cut!", "gardenia@eterna_city_gym", "fantina", "eterna_city", 314, 515, "left", "can be cut"),
        ("Strength", "used Strength!", "byron@canalave_city_gym", "candice", "victory_road_2f", 9, 17, "up", "may be able to push it aside"),
        ("Surf", "used Surf!", "byron@celestic_town_cave", "candice", "route_219", 171, 878, "down", None),
        ("Rock Climb", "used Rock Climb!", "candice@snowpoint_city_gym", "saturn 2", "acuity_lakefront", 310, 242, "up", None)):
    scene(f"{_move} before its badge", (_before, _map, _x, _z, _face), "talk", says=[_line] if _line else [], never=[_used],
          party=PLAIN)
    scene(f"{_move} after its badge", (_after, _map, _x, _z, _face), "talk wait", says=[_used], party=PLAIN)

# -- early gifts, by who gives them ------------------------------------------
scene("Roark gives Toxic", ("roark@oreburgh_city_gym/2", "oreburgh_city_gym", 5, 5, "up"), "&ROARK", gets={"ITEM_TM06": 1}, undo=["TRAINER_LEADER_ROARK", "BADGE_ID_COAL"])
scene("Gardenia gives two Secret Powers", ("fantina@eterna_city_gym", "eterna_city_gym", 11, 5, "up"), "&GARDENIA", gets={"ITEM_TM43": 2},
      undo=["TRAINER_LEADER_GARDENIA", "BADGE_ID_FOREST"])
scene("Theodore's two TMs", ("fantina@hearthome_city", "route_206", 303, 620, "down"), "&HIKER_THEODORE &HIKER_THEODORE",
      gets={"ITEM_TM03": 1, "ITEM_TM28": 1})

# -- places and rules --------------------------------------------------------
scene("Diego and Tori share one battle and hide an Ice Stone", ("fantina@hearthome_city", "wayward_cave_1f", 4, 16, "up"),
      "up*2 play &ITEM_REVIVE", gets={"ITEM_ICE_STONE": 1}, beats=["TRAINER_CAMPER_DIEGO", "TRAINER_PICNICKER_TORI"])

# Mira's rescue (Ian, 2026-12-25): she fights, then asks, then follows past four pairs in Team Galactic's hands.
CAVE, WAY_OUT = "fantina@hearthome_city", [f"TRAINER_DUMMY_{n}" for n in (411, 424, 413, 429, 511, 198, 199, 200)]
scene("Mira is led out past Team Galactic", (CAVE, "wayward_cave_1f", 72, 15, "up"), "&MIRA @41,52 &BOREAS @41,53 play",
      beats=["TRAINER_MIRA_WAYWARD_CAVE", *WAY_OUT], says=["You’re one of them", "I counted eight", "never forget a face", "There’s the exit"],
      sets=["FLAG_TRAVELED_WITH_MIRA"], absent=["MIRA"])
scene("Mira is gone after Fantina", ("maylene@route_209", "wayward_cave_1f", 72, 15, "up"), "", absent=["MIRA", "BOREAS"])
SCIENTIST, SAVED = (CAVE, "route_207", 334, 711, "up"), dict(undo=[("FLAG_TRAVELED_WITH_MIRA", 1), "FLAG_UNK_0x0A8C"])
STONES = "FIRE WATER THUNDER LEAF MOON SUN SHINY DUSK DAWN ICE OVAL".split()
for _i in (0, 6, 9, 10):
    _item = "ITEM_THUNDERSTONE" if STONES[_i] == "THUNDER" else f"ITEM_{STONES[_i]}_STONE"
    scene(f"the scientist pays with the {STONES[_i].title()} Stone", SCIENTIST, "a wait*2 a wait*2 a wait*2 !menu " + "down " * _i + "wait !low a wait*2 !sure a talk talk",
          says=["Which stone would you like?", f"The {STONES[_i].title()} Stone?", "I’m glad you helped her!"], gets={_item: 1}, sets=["FLAG_UNK_0x0A8C"], **SAVED)
scene("the scientist lets the player think", SCIENTIST, "a wait*2 a wait*2 a wait*2 b wait*2 talk", says=["Take all the time you need."],
      never=["I’m glad you helped her!"], **SAVED)
scene("the scientist asks for help before Fantina", SCIENTIST, "talk", says=["choose any one of them"], undo=["FLAG_TRAVELED_WITH_MIRA"])
scene("Mira got out by herself after Fantina", ("maylene@route_209", *SCIENTIST[1:]), "talk", says=["got out by herself"], undo=["FLAG_TRAVELED_WITH_MIRA"])

# -- Galactic HQ's mandatory fights ------------------------------------------
for _name, _save, _do, _who in (
        ("Phobos and Deimos in HQ's lobby", ("saturn 2@galactic_hq_2f", "galactic_hq_1f", 22, 20, "up"), "up talk up*5 play", (116, 117)),
        ("Fredrick on HQ's 1F", ("saturn 2@galactic_hq_2f", "galactic_hq_1f", 20, 7, "right"), "@26,6", "TRAINER_SCIENTIST_FREDRICK"),
        ("Darrius on HQ's 2F", ("saturn 2@galactic_hq_3f", "galactic_hq_2f", 9, 12, "down"), "@20,14", "TRAINER_SCIENTIST_DARRIUS"),
        ("Boreas and Laverna on HQ's 4F", ("saturn 2@galactic_hq_4f", "galactic_hq_4f", 8, 17, "up"), "up*2 play", (118, 122)),
        ("Argo on HQ's 4F", ("saturn 2@galactic_hq_laboratory", "galactic_hq_4f", 5, 9, "up"), "@20,6", (123,)),
        ("Oskar in HQ's laboratory", ("saturn 2@galactic_hq_control_room", "galactic_hq_laboratory", 3, 10, "right"), "@15,11", (115,)),
        ("Hesperid in HQ's laboratory", ("saturn 2@galactic_hq_control_room", "galactic_hq_laboratory", 36, 8, "up"), "@36,2", (124,)),
        ("Gunnar above Acuity Lakefront's wall", ("saturn 2@acuity_lakefront", "acuity_lakefront", 310, 234, "up"), "@309,230", (109,))):
    scene(_name, _save, _do, beats=[_who] if isinstance(_who, str) else [f"TRAINER_DUMMY_{n}" for n in _who],
          bag={"ITEM_GALACTIC_KEY": 1})
scene("the Ability Capsule on HQ's 3F", ("saturn 2@galactic_hq_4f", "galactic_hq_3f", 27, 21, "up"), "up talk up*3 &ITEM_ABILITY_CAPSULE",
      gets={"ITEM_ABILITY_CAPSULE": 1}, bag={"ITEM_GALACTIC_KEY": 1})

# -- Rotom waits for Maylene and the night (Ian, 2026-12-25) -----------------
scene("the delivery man before Maylene", ("maylene@veilstone_city", "veilstone_store_4f", 11, 12, "up"), "talk",
      says=["oddest job was a TV set"], never=["switches itself on"])
scene("the fourth floor sells nothing", ("wake", "veilstone_store_4f", 5, 5, "left"), "&CASHIER_F+ &CASHIER_M+",
      says=["only on display"])
scene("the delivery man after Maylene", ("maylene", "veilstone_store_4f", 11, 12, "up"), "talk", says=["switches itself on"])

# The menus. A bag's one item stands first in its pocket, and the Pocket PC is on Y.
TOWN = ("roark", "oreburgh_city", 300, 752, "up")
BAG, POCKET_PC = "x wait down*2 a wait*2 ", dict(bag={"ITEM_VS_SEEKER": 1, "ITEM_RARE_CANDY": 3}, register="ITEM_VS_SEEKER")
MEDICINE, MACHINES = "right wait ", "right*3 wait "
EVOLVE = "wait*9 " + "a wait*2 " * 9
for _mon, _into in (("KOFFING", "GALARIAN_WEEZING"), ("PONYTA", "GALARIAN_RAPIDASH")):
    scene(f"a Moon Stone on {_mon.title()}", TOWN, BAG + "a wait a wait*2 a " + EVOLVE,
          party_is={0: {"species": "SPECIES_" + _into}}, bag={"ITEM_MOON_STONE": 1}, party=["SPECIES_" + _mon, "SPECIES_LITTEN"], level=20)
for _mon, _level, _into, _more in (
        ("KOFFING", 34, "WEEZING", {}), ("PONYTA", 39, "RAPIDASH", {}), ("NACLI", 23, "NACLSTACK", {"moves+": "Salt Cure"}),
        ("SWADLOON", 29, "LEAVANNY", {"moves+": "Slash"}), ("LITTEN", 15, "TORRACAT", {"ability": "Intimidate"})):
    scene(f"a Rare Candy makes {_mon.title()} evolve", TOWN, BAG + MEDICINE + "a wait a wait*2 a wait*3 a wait*2 " + EVOLVE,
          party_is={0: {"species": "SPECIES_" + _into, "level": _level + 1, **_more}}, bag={"ITEM_RARE_CANDY": 1}, level=_level,
          party=[("SPECIES_" + _mon, ["MOVE_TACKLE"], "ABILITY_INTIMIDATE" if _mon == "LITTEN" else None)])
scene("Skitty evolves by levelling up knowing Charm", TOWN, BAG + MEDICINE + "a wait a wait*2 a wait*3 a wait*2 " + EVOLVE,
      party_is={0: {"species": "SPECIES_DELCATTY", "level": 26}}, bag={"ITEM_RARE_CANDY": 1}, level=25, party=[("SPECIES_SKITTY", ["MOVE_CHARM"], None)])
scene("Skitty without Charm stays Skitty", TOWN, BAG + MEDICINE + "a wait a wait*2 a wait*3 a wait*2 " + EVOLVE,
      party_is={0: {"species": "SPECIES_SKITTY", "level": 27}}, bag={"ITEM_RARE_CANDY": 1}, level=26, party=[("SPECIES_SKITTY", ["MOVE_TACKLE"], None)])
scene("Rare Candies past the cap", ("roark", "jubilife_city", 170, 750, "down"), BAG + MEDICINE + "a wait a wait*2 a wait*3 a wait*2 a wait*2 a wait*2 a wait*3 a wait*2 a wait*2",
      party_is={0: {"level": 28}}, bag={"ITEM_RARE_CANDY": 5}, level=26, party=["SPECIES_SNORLAX"])
scene("a TM is used up", TOWN, BAG + MACHINES + "a wait a wait*2 !teach a wait*3 a wait*2", gets={"ITEM_TM26": -1},
      party_is={0: {"moves+": "Earthquake"}}, bag={"ITEM_TM26": 2}, party=[("SPECIES_GEODUDE", ["MOVE_TACKLE"], None)])
scene("the last copy of an HM is used up", TOWN, BAG + MACHINES + "a wait a wait*2 !teach a wait*3 a wait*2", gets={"ITEM_HM04": -1},
      party_is={0: {"moves+": "Strength"}}, bag={"ITEM_HM04": 1}, party=[("SPECIES_MACHOP", ["MOVE_TACKLE"], None)])
scene("the Pocket PC heals", TOWN, "y wait*2 a wait down a wait*4 a wait*2", says=["Your Pokémon are now back to health!"],
      party_is={0: {"hp": (97, 97)}, 1: {"hp": (77, 77)}}, party=[("SPECIES_GARCHOMP", None, None, 20, 8), ("SPECIES_LUCARIO", None, None, 0)], **POCKET_PC)
scene("R opens the Pocket PC, unregistered", TOWN, "r wait*2 a wait down a wait*4 a wait*2", says=["Your Pokémon are now back to health!"],
      party="strong", bag={"ITEM_VS_SEEKER": 1})
scene("R does nothing without the Pocket PC", TOWN, "r wait*2 !after down*2", never=["PC"], party="strong", bag={"ITEM_POTION": 1}, at=(300, 753))
# Repels are counted until Jupiter: one on Route 203, one on Route 205, one in Eterna City, none in a shop.
for _map, _save, _do in (("Route 205", ("roark", "route_205_south", 203, 600, "down"), "down*2 !ball a wait*2 a wait"),
                         ("Eterna City", ("gardenia", "eterna_city", 312, 562, "down"), "@317,557 down !ball a wait*2 a wait")):
    scene(f"a Repel in {_map}", _save, _do, says=["Repel"], gets={"ITEM_REPEL": 1}, party="strong")
scene("no Repel in a mart", ("cynthia", "eterna_city_mart", 5, 5, "left"), "a wait*2 a wait*3 b wait*2 b wait*2 b wait*2",
      says=["Escape Rope"], never=["Repel"], party="strong")
# Rowan's assistant steps in front of whoever comes past once Jupiter is beaten, and L works the switch he gives.
GATE, SHARED = "route_206_cycling_road_north_gate", ("FLAG_RECEIVED_ROUTE_206_CYCLING_ROAD_NORTH_GATE_EXP_SHARE", 1)
for _x in (6, 7, 8):
    scene(f"the Repel switch on the way south, column {_x}", ("fantina@cycle_shop", GATE, _x, 2, "down"), "down !met wait*6 talk l wait !on a wait l wait !off a wait left" + " down" * 3,
          says=["received a Repel Switch!", "The Repel Switch is on.", "The Repel Switch is off."], sets=["FLAG_RECEIVED_REPEL_SWITCH"], undo=[SHARED] if _x == 7 else [], party="strong")
scene("the Repel switch by talking to him", ("fantina@cycle_shop", GATE, 6, 5, "up"), "talk talk", says=["received a Repel Switch!", "how many Pokémon have you met?"], sets=["FLAG_RECEIVED_REPEL_SWITCH"], party="strong")
scene("no Repel switch before Jupiter", ("gardenia", GATE, 7, 2, "down"), "down wait l wait a", never=["Repel"], there=["SCIENTIST_M"], absent=[], party="strong")
scene("he leaves once he has given both", ("maylene", GATE, 7, 2, "down"), "down wait", never=["Repel"], absent=["SCIENTIST_M"], undo=[SHARED, ("FLAG_RECEIVED_REPEL_SWITCH", 1)], party="strong")
scene("the Pocket PC fills the Rare Candies", TOWN, "y wait*2 a wait down*2 a wait*2 a wait", says=["Your Rare Candy stock was filled to 999."],
      gets={"ITEM_RARE_CANDY": 996}, **POCKET_PC)
scene("a deposit in BOX 30", TOWN, "y wait*2 a wait a wait*2 a wait a wait*2 a wait a wait*2 l wait a wait*2 b wait down a wait*2 b wait*2 b wait*2 b wait*2",
      says=["BOX30"], boxes={"box 30 slot 1": "SPECIES_KOFFING"}, party=["SPECIES_KOFFING", "SPECIES_PONYTA"], **POCKET_PC)
for _i, (_pick, _barry) in enumerate((("TURTWIG", "CHIMCHAR"), ("SCORBUNNY", "PIPLUP"), ("PIPLUP", "TURTWIG"))):
    scene(f"{_pick.title()} from the briefcase", ("roark@route_201/1", "route_201", 110, 858, "up"),
          "up play left a wait*4 a wait*3 " + "right wait " * _i + "a wait*3 a wait*2 play", says=[_pick, f"I’m picking this {_barry}!"],
          party_is={0: {"species": "SPECIES_" + _pick, "met_location": "Rowan’s Briefcase"}}, party=[])

scene("Palmer takes no for an answer", ("cynthia", "route_224", 879, 558, "up"), "@880,558 up no &TOWER_TYCOON_PALMER", beats=["TRAINER_DUMMY_125"])
scene("Argenta waits for the Pal Park double", ("byron@pal_park_lobby", "pal_park_lobby", 7, 18, "up"), "", there=["POKEFAN_M", "YOUNGSTER"],
      absent=["HALL_MATRON_ARGENTA"])
scene("Argenta comes with the double's win", ("byron@pal_park_lobby", "pal_park_lobby", 7, 18, "up"), "up play @2,5", there=["HALL_MATRON_ARGENTA"], absent=[])
for _room, _x, _to in (("Trophy Garden", 33, "trophy_garden"), ("office", 48, "pokemon_mansion_office"), ("maids' middle room", 21, "pokemon_mansion_maids_room")):
    scene(f"after Darach, the {_room}", ("cynthia", "pokemon_mansion", 33, 14, "up"), f"@{_x},{3 if _x == 33 else 6} up*2 wait*3", ends=_to)
FLY = "x wait down wait a wait*3 a wait*2 down wait a wait*4 "         # the first in the party flies, field moves by badge
scene("Cynthia, the Hall of Fame and the reload", ("cynthia@pokemon_league_champion_room", "pokemon_league_champion_room", 8, 13, "up"),
      "play*4 %8,4 %6,10 " + FLY + "right wait right wait up wait a wait*5 %177,842 @12,4 up a wait*2 a wait down*4 a wait*2 down*3 a wait*3 a wait*2 b wait*3",
      beats=["TRAINER_CHAMPION_CYNTHIA"], says=["Satoru Iwata", "Sandgem Town", "Hall of Fame", "OT/"], never=["corrupted"], ends="sandgem_town_pokecenter_1f")
scene("Flint's room starts in harsh sun", ("cynthia@pokemon_league_flint_room", "pokemon_league_flint_room", 8, 9, "up"), "wait !ash ~FLINT",
      beats=["TRAINER_ELITE_FOUR_FLINT"], says=["The sunlight turned harsh!"], never=["Drought"])
# The step from a map's weather to the battle; selftest/weather.py opens every fight past it.
scene("Route 215's rain follows into its battles", ("maylene@route_215", "route_215", 604, 594, "right"), "wait ~BLACK_BELT_DEREK",
      met=["TRAINER_BLACK_BELT_DEREK"], says=["It started to rain!", "Rain continues to fall."])
scene("Buck's sun replaces Stefan's sandstorm", ("stark@stark_mountain_room_2", "stark_mountain_room_2", 11, 36, "right"), "wait ~ACE_TRAINER_STEFAN",
      met=["TRAINER_ACE_TRAINER_STEFAN", "TRAINER_ACE_TRAINER_JASMIN"], says=["TORKOAL", "whipped up a sandstorm", "intensified the sun’s rays", "The sunlight is strong."],
      after={"intensified the sun’s rays": "whipped up a sandstorm"},
      undo=[("VAR_PARTNER_TRAINER_ID", 611), ("FLAG_HAS_PARTNER", 1), ("VAR_STARK_MOUNTAIN_ROOM_2_FOLLOWER_BUCK_STATE", 1), ("FLAG_TALKED_TO_STARK_MOUNTAIN_ROOM_2_BUCK", 1)])
scene("Dig out of a cave", ("gardenia", "oreburgh_city", 282, 775, "down"), "wait x wait down a wait*2 a wait down a wait*8", ends="oreburgh_city",
      party=[("SPECIES_GARCHOMP", ["MOVE_DIG", "MOVE_TACKLE"], None)])

# -- the gauntlets: in by the door, the Pocket PC and the way back refuse, and past the end it opens --
PC = " y wait*2 a wait a wait*2 b wait*2 b wait b wait*2 "
SHUT = ["You can’t use that here yet!", "There’s no turning back now!"]
OPEN = SHUT + ["Tester booted up the PC."]
ON_Y = dict(party="strong", bag={"ITEM_VS_SEEKER": 1}, register="ITEM_VS_SEEKER")
scene("the Eterna building's section", ("fantina@team_galactic_eterna_building_1f", "eterna_city", 305, 520, "up"),
      "%305,519" + PC + "%11,15 talk", says=SHUT, **ON_Y)
scene("the end of the Eterna building's section", ("fantina@team_galactic_eterna_building_2f", "team_galactic_eterna_building_2f", 8, 4, "down"),
      "%20,3" + PC, says=OPEN[-1:], ends="team_galactic_eterna_building_3f", **ON_Y)
scene("Galactic HQ's basement section", ("saturn 2@galactic_hq_b2f", "veilstone_city_galactic_warehouse", 13, 5, "up"),
      "%13,3" + PC + "left wait talk", says=SHUT, ends="galactic_hq_b2f", **ON_Y)
scene("the way out of HQ's basement with the key", ("saturn 2@galactic_hq_b2f", "veilstone_city_galactic_warehouse", 13, 5, "up"),
      "%13,3 wait &GRUNT_M %3,16", ends="veilstone_city_galactic_warehouse", never=SHUT, party="strong", bag={"ITEM_GALACTIC_KEY": 1})
scene("Galactic HQ's tower section", ("saturn 2@galactic_hq_2f", "galactic_hq_1f", 19, 16, "up"),
      "%19,14" + PC + "%10,11 talk", says=SHUT, ends="galactic_hq_2f", party="strong", bag={"ITEM_VS_SEEKER": 1, "ITEM_GALACTIC_KEY": 1}, register="ITEM_VS_SEEKER")
scene("Mt. Coronet's tunnel section", ("candice@mt_coronet_1f_tunnel_room", "mt_coronet_1f_north_room_1", 21, 60, "down"),
      "%21,61" + PC + "up*3 wait talk", says=SHUT, ends="mt_coronet_1f_tunnel_room", **ON_Y)
scene("Mt. Coronet's upper section", ("spear pillar@mt_coronet_3f", "mt_coronet_2f", 11, 6, "up"),
      "%11,4" + PC + "left wait talk", says=SHUT, ends="mt_coronet_3f", **ON_Y)
scene("Victory Road's section", ("barry 6@victory_road_1f", "pokemon_league", 851, 598, "up"),
      "%851,597 play" + PC + "down*4 wait talk", says=SHUT, ends="victory_road_1f", **ON_Y)

# -- Barry and Dawn answer each starter --------------------------------------
# On Route 203 Youngster Rory's eye is on the tile before Barry's.
for _pick, _theirs, _hers in (("SCORBUNNY", "Piplup", ""), ("PIPLUP", "Turtwig", "")):
    scene(f"Barry on Route 203 against {_pick.title()}", ("roark@route_203", "route_203", 194, 758, "right"), "right play right play",
          beats=["TRAINER_DUMMY_495", f"TRAINER_RIVAL_ROUTE_203_{'CHIMCHAR' if _pick == 'SCORBUNNY' else _pick}"], starter="SPECIES_" + _pick)
for _pick, _name in (("TURTWIG", "TURTWIG"), ("SCORBUNNY", "CHIMCHAR")):
    scene(f"Barry in Pastoria against {_pick.title()}", ("wake@pastoria_city", "pastoria_city", 589, 830, "up"), "up*2 play",
          beats=[f"TRAINER_RIVAL_PASTORIA_CITY_{_name}"], undo=[("VAR_PASTORIA_CITY_STATE", 1), ("FLAG_HIDE_PASTORIA_CITY_RIVAL", 1)], starter="SPECIES_" + _pick)

# -- eggs, drops and the rest of the ordinary road ---------------------------
scene("BOX 30 through a save", TOWN, "y wait*2 a wait a wait*2 a wait a wait*2 a wait a wait*2 l wait a wait*2 b wait down a wait*2 b wait*2 b wait*3 b wait*3 b wait*2 save reload wait*3",
      boxes={"box 30 slot 1": "SPECIES_KOFFING"}, party=["SPECIES_KOFFING", "SPECIES_PONYTA"], **POCKET_PC)
for _where, _save in (("a cave", ("gardenia", "oreburgh_mine_b1f", 16, 18, "up")), ("a building", ("gardenia", "jubilife_tv_1f", 9, 15, "up")),
                      ("the Great Marsh", ("byron", "great_marsh_1", 57, 35, "up")), ("the Distortion World", ("cyrus 3@distortion_world_b7f#5", "distortion_world_b7f", 85, 78, "up"))):
    scene(f"the Pocket PC in {_where}", _save, ("play " if "Dist" in _where else "") + "y wait*2 a wait a wait*2 a wait*2 b wait*2 b wait b wait*2 up*2",
          says=["Tester booted up the PC.", "Withdraw Pokémon"], **POCKET_PC)
scene("the Pocket PC outside Aaron's room", ("cynthia", "pokemon_league_north_pokecenter_1f", 11, 5, "up"), "y wait*2 a wait a wait*2 a wait*2 b wait*2 b wait b wait*2",
      says=["Tester booted up the PC.", "Withdraw Pokémon"], **POCKET_PC)
scene("the Hidden Power APP", TOWN, "y wait*2 a wait down*3 a wait*2 down a wait*2 a wait*3 a wait*2 a wait*2 a wait*2", party=["SPECIES_KOFFING"],
      says=["Hidden Power is the"], **POCKET_PC)
scene("a TM bought once", ("cynthia", "veilstone_store_3f", 5, 4, "left"), "a wait*2 a wait*2 a wait*2 a wait*2 a wait*2 a wait*2",
      says=["You put away the"], **POCKET_PC)

# -- the boxes, on a Center's PC and on the Pocket PC, and levels past the cap --
STORAGE = "y wait*2 a wait a wait*2 a wait "
BOX_30 = STORAGE + "down*2 a wait*3 l wait up a wait "
TWO = ["SPECIES_KOFFING", "SPECIES_PONYTA"]
CENTER = ("roark", "oreburgh_city_pokecenter_1f", 12, 4, "up")
for _row, _what in enumerate(("Deposit", "Withdraw", "Move")):
    for _pc, _save, _open, _more in (("a Center's PC", CENTER, "a wait*2 a wait a wait*2 ", {}), ("the Pocket PC", TOWN, "y wait*2 a wait a wait*2 ", POCKET_PC)):
        scene(f"{_what} opened and left with B on {_pc}", _save, _open + "a wait " + "down " * _row + "a wait*4 b wait*2 b wait*2 b wait*2 b wait*2 b wait down*2",
              says=[f"{_what} Pokémon", "Continue Box operations?"], at=(_save[2], _save[3] + (1 if _save is TOWN else 2)), party=TWO, **_more)
scene("Deposit left by the on-screen exit", CENTER, "a wait*2 a wait a wait*2 a wait a wait*3 up wait a wait*3 b wait*2 b wait*2 b wait*2 b wait down*2",
      says=["Continue Box operations?"], at=(12, 6), party=TWO)
scene("BOX 30's name", TOWN, BOX_30 + "down*2 a wait*4 a*4 wait start wait a wait*4", says=["Box name?", "BOX30AAA"], **POCKET_PC)
scene("BOX 30's wallpaper", TOWN, BOX_30 + "down a wait a wait a wait*2", says=["Please pick a theme.", "Pick the wallpaper."], **POCKET_PC)
scene("a level 16 Pokemon passes the cap", ("roark@oreburgh_city_gym", "oreburgh_city_gym", 5, 5, "up"), "&ROARK", beats=["TRAINER_LEADER_ROARK"],
      party_is={0: {"level": 18}}, level=16, quick=True, party=["SPECIES_GROTLE"])
scene("a level past the cap survives the boxes", ("roark@oreburgh_city_gym", "oreburgh_city", 300, 752, "up"),
      STORAGE + "a wait*3 a wait a wait*2 a wait*3 b wait*2 b wait*2 down wait a wait*3 a wait a wait*3 b wait*2 b wait*2 b wait*2 b wait",
      party_is={1: {"species": "SPECIES_KOFFING", "level": 19}}, level=19, party=TWO, **POCKET_PC)

# -- field moves in the party menu, by badge ---------------------------------
for _after, _have, _not in (("gardenia", [], ["Fly", "Surf", "Defog"]), ("fantina", ["Defog"], ["Fly", "Surf"]), ("maylene", ["Defog", "Fly"], ["Surf"]),
                            ("wake", ["Defog", "Fly"], ["Surf"]), ("byron", ["Defog", "Fly", "Surf"], [])):     # Surf waits on Cyrus in Celestic Town too
    scene(f"the party menu after {_after.title()}", (_after, "oreburgh_city", 300, 752, "up"), "x wait down a wait*3 a wait*2", says=["SWITCH", *_have], never=_not,
          party=[("SPECIES_KOFFING", ["MOVE_TACKLE"], None)])
scene("Waterfall up and down", ("volkner", "mt_coronet_4f_rooms_1_and_2", 23, 24, "left"), "@17,11 wait @17,20 wait up*2", says=["Would you like to use Waterfall?"], at=(17, 18))

# -- places, and what the game writes down about them ------------------------
JOURNAL = dict(bag={"ITEM_JOURNAL": 1}, register="ITEM_JOURNAL")
scene("Ironworks Hall's name", ("cynthia", "fuego_ironworks_outside", 169, 588, "up"), "%169,587 wait*2 %26,26 wait*2 y wait*3",
      says=["Ironworks Hall", "Fuego Ironworks", "Got through Ironworks Hall."], **JOURNAL)
scene("the Lost Tower's name", ("fantina", "route_209", 568, 681, "up"), "%568,680 wait*2 %4,3 wait %11,3 wait %7,14 wait*2 y wait*3",
      says=["Lost Tower", "Route 209", "Departed from Lost Tower."], **JOURNAL)
scene("Riley's double and his Egg", ("byron@iron_island_b2f_left_room", "iron_island_b2f_left_room", 37, 3, "left"),
      "@35,3 play @28,22 play @21,41 play @21,41 play*3", says=["I have a Pokémon Egg here", "Let’s meet again!"],
      beats=["TRAINER_" + t for t in ("BLACK_BELT_KENDAL", "BATTLE_GIRL_TYLER", "WORKER_BRENDON", "WORKER_QUENTIN", "ACE_TRAINER_JONAH", "ACE_TRAINER_BRENDA",
                                      "GALACTIC_GRUNT_IRON_ISLAND_1", "GALACTIC_GRUNT_IRON_ISLAND_2")],
      party_is={3: {"level": 1}}, party="strong")
for _how, _met, _words, _not in (("know the player from Wayward Cave", ("TRAINER_DUMMY_199", 1), ["From that cave", "nightmares", "twice now"], "We’re Team Galactic!"),
                                ("have never met the player", "TRAINER_DUMMY_199", ["We’re Team Galactic!", "Your combination"], "twice now")):
    scene(f"Boreas and Laverna {_how}", ("byron@iron_island_b2f_left_room", "iron_island_b2f_left_room", 37, 3, "left"),
          "@35,3 play @28,22 play @21,41 play @21,41 play*3", says=_words, never=[_not], undo=[_met], party="strong")

# -- one save, one Mint: the draw is made at the start of the game (45: the third of a dish's four, Dahlia's fifth) --
scene("the meal's Mint is the save's own", ("volkner@route_222", "restaurant", 9, 11, "up"), "&WAITER &WAITER", gets={"ITEM_NAUGHTY_MINT": 1},
      undo=[("VAR_UNUSED_0x40AF", 45)])
scene("Dahlia's Mint is the save's own", ("wake@pastoria_city_gym", "game_corner", 5, 10, "up"), "&ARCADE_STAR_DAHLIA &ARCADE_STAR_DAHLIA", gets={"ITEM_BOLD_MINT": 1},
      undo=[("VAR_UNUSED_0x40AF", 45)])

# -- the way to Palmer: Marley's room, whose boulders are pushed by hand and whose last pair stands over the water --
STRENGTH = "up a wait a wait a wait*2 a wait*3 a wait*2 " + "up wait " * 4
PUSH = "right wait right wait "
PAIRS = ("ACE_TRAINER_MICAH ACE_TRAINER_BRANDI PSYCHIC_DESIREE PSYCHIC_LANDON BLACK_BELT_EDDIE VETERAN_TERRELL BIRD_KEEPER_AUTUMN DRAGON_TAMER_JOE "
         "PSYCHIC_DEANDRE PSYCHIC_KENDRA BLACK_BELT_WILLIE VETERAN_BRENDEN ACE_TRAINER_ARTHUR ACE_TRAINER_CLARICE").split()
MARLEY = ("cynthia", "victory_road_1f_room_2", 3, 57, "right")
scene("Marley asks first and takes no for an answer", MARLEY, "right*3 no right*3 play*2", says=["I’ll wait.", "You came back.", "decided to go with Marley!"],
      beats=["TRAINER_MARLEY_VICTORY_ROAD_OPPONENT"], gets={"ITEM_JOLLY_MINT": 1}, party="strong")
scene("Marley wins", MARLEY, "right*3 linger*2", never=["It’s a Mint"], beats=["TRAINER_MARLEY_VICTORY_ROAD_OPPONENT"], says=["blacked out"], party=["SPECIES_MAGIKARP"])
# Which Mint it is comes from the trainer's secret number (ScrCmd_GetSaveRoll), so a reset gives the same one.
for _secret, _mint in ((32455, "TIMID"), (32457, "HASTY"), (32454, "JOLLY"), (32456, "NAIVE")):
    scene(f"Marley gives the save's own {_mint.title()} Mint", MARLEY, "right*3 play*2", gets={f"ITEM_{_mint}_MINT": 1}, party="strong",
          edit=lambda made, level, trainer, secret=_secret: made.word(writer.PLAYER, "PlayerSave.info.id", 25097 | secret << 16))
scene("Marley and the seven pairs before Palmer", ("cynthia", "victory_road_1f_room_2", 3, 57, "right"),
      "@6,57 play @6,52 " + STRENGTH + "@10,46 play @6,32 up " + PUSH + "@7,29 @6,28 " + PUSH + "@6,25 " + PUSH + "@7,14 play @16,11 play @20,11 " + PUSH
      + "@28,11 play @37,17 play @46,24 play @52,19 wait play @43,57 play %56,13 wait",
      says=["decided to go with Marley!"], beats=["TRAINER_MARLEY_VICTORY_ROAD_OPPONENT"] + ["TRAINER_" + p for p in PAIRS], ends="victory_road_1f_room_3", party="strong")

# Shaymin's Sky Forme needs the flower, and daylight, but no longer an event's mark (Pokemon_CanShayminSkyForm).
FLOWER = dict(bag={"ITEM_GRACIDEA": 1}, register="ITEM_GRACIDEA", party=["SPECIES_SHAYMIN"])
scene("the Gracidea by day", ("cynthia", "route_224", 879, 560, "up"), "y wait*2 a wait*4 a wait*2 b wait*2", party_is={0: {"form": 1}}, **FLOWER)
scene("the Gracidea by night", ("cynthia", "route_224", 879, 560, "up"), "y wait*2 a wait*4 a wait*2 b wait*2", party_is={0: {"form": 0}}, **FLOWER)
scene("the road up Route 224", ("cynthia", "route_224", 881, 554, "up"), "@903,497 play", says=["Over here."], undo=[("TRAINER_DUMMY_125", 1)], party="strong",
      met=["TRAINER_VETERAN_ARMANDO", "TRAINER_ACE_TRAINER_JAMIE", "TRAINER_DRAGON_TAMER_HAYDEN"])

# -- the early givers ---------------------------------------------------------
scene("the first walk into Sandgem and Rowan's lab", ("roark@sandgem_town", "route_201", 152, 845, "right"), "right*13 play*3", says=["Pokédex"],
      ends="sandgem_town_pokemon_research_lab")
scene("Rowan's Roost in Sandgem", ("roark@sandgem_town", "sandgem_town", 163, 845, "right"), "right play*2 %7,15 play*2", says=["Roost"], gets={"ITEM_TM51": 1, "ITEM_VS_SEEKER": 1})
scene("the Oreburgh Gate man's TM", ("roark@oreburgh_gate_1f", "oreburgh_gate_1f", 6, 22, "right"), "right play", gets={"ITEM_TM90": 1})
scene("the Oreburgh Gate man sees the Coal Badge", ("gardenia", "oreburgh_gate_1f", 7, 22, "up"), "&HIKER", says=["City\u2019s Gym Badge!", "smash small boulders"])
scene("Cynthia's two Brick Breaks in Eterna", ("gardenia@eterna_city_gym", "eterna_city", 303, 522, "right"), "right play", says=["Brick Break"], gets={"ITEM_TM31": 2},
      undo=[("VAR_ETERNA_CITY_STATE", 1)])
scene("Fantina's two Strengths", ("fantina@hearthome_city_gym_leader_room", "hearthome_city_gym_leader_room", 4, 12, "up"), "&FANTINA", says=["Strength", "level cap is now set to 39"], never=["move tutors"],
      beats=["TRAINER_LEADER_FANTINA"], gets={"ITEM_HM04": 2})
scene("the Route 204 teacher's Lum Berry", ("fantina", "route_204_north", 191, 678, "up"), "&ACE_TRAINER_F &ACE_TRAINER_F", gets={"ITEM_LUM_BERRY": 1},
      undo=["FLAG_RECEIVED_ROUTE_204_NORTH_TM78"])

# -- the bosses at their own pace, against a bystander: do they do what they were built for? --
def bystander(species, *moves, count=1, item=None):
    return [(species, ["MOVE_" + m for m in moves], None, None, 0, item)] * count


ROARK = ("roark@oreburgh_city_gym/2", "oreburgh_city_gym", 5, 5, "up")
UNBEATEN = dict(undo=["TRAINER_LEADER_ROARK", "BADGE_ID_COAL"])
scene("Roark lays rocks, salts and heals", ROARK, "~ROARK", says=["Leader Roark sent out NACLSTACK!", "NACLSTACK used Stealth Rock!", "is being salt cured!", "NACLSTACK used Recover!", "CRANIDOS has Mold Breaker!"],
      party=bystander("SPECIES_SCIZOR", "FALSE_SWIPE"), level=30, **UNBEATEN)
scene("Roark's Lileep drinks a Water move", ROARK, "~ROARK", says=["Storm Drain raised its Sp. Atk!"], party=bystander("SPECIES_VAPOREON", "WATER_GUN", count=3), level=22, **UNBEATEN)
scene("Hesperid and Argo below the peak", ("spear pillar@mt_coronet_6f", "mt_coronet_6f", 10, 23, "up"), "@7,6 wait", says=["Back into the rock with us..."],
      beats=["TRAINER_GALACTIC_GRUNT_MT_CORONET_6F", "TRAINER_DUMMY_834"], party="strong")
for _after, _line in (("fantina", "The road ahead is badly chewed up"), ("maylene", "Go on through, and mind your step!")):
    scene(f"Route 214's policeman after {_after.title()}", (_after, "route_214_gate_to_veilstone_city", 5, 2, "down"), "&POLICEMAN", says=[_line])
for _stone, _into in (("ICE", "ALOLAN_NINETALES"), ("FIRE", "NINETALES")):
    scene(f"{'an Ice' if _stone == 'ICE' else 'a Fire'} Stone on Vulpix", TOWN, BAG + "a wait a wait*2 a " + EVOLVE, party_is={0: {"species": "SPECIES_" + _into}},
          bag={f"ITEM_{_stone}_STONE": 1}, party=["SPECIES_VULPIX", "SPECIES_LITTEN"], level=20)
for _orb, _line in (("FLAME", "got a burn from the Flame Orb!"), ("TOXIC", "badly poisoned by the Toxic Orb!")):
    scene(f"a held {_orb.title()} Orb", ROARK, "~ROARK", says=[_line], party=bystander("SPECIES_STARAPTOR", "BODY_SLAM", item=f"ITEM_{_orb}_ORB"), level=40, **UNBEATEN)
scene("the Lum Berry on Route 215", ("maylene@route_215", "route_215", 661, 588, "up"), "&ITEM_TM34", gets={"ITEM_LUM_BERRY": 1}, party="strong")
scene("the Survival Area's Black Belt", ("candice", "survival_area_south_house", 8, 6, "up"), "&BLACK_BELT &BLACK_BELT", gets={"ITEM_TM25": 1})
scene("the fossil man after Cycling Road", ("fantina", "mining_museum", 6, 4, "up"), "a wait*3 a wait*3 a wait*3 a wait*3 a wait*3", says=["Shall I turn it into a Pokémon?"], bag={"ITEM_SKULL_FOSSIL": 1})
for _open, _line in ((6, "no time to rest now!"), (0, "bed")):      # the section's number in gauntlet.c, or none open
    scene(f"the bed in HQ's tower{'' if _open else ' afterwards'}", ("saturn 2@galactic_hq_2f", "galactic_hq_2f", 41, 4, "left"), "a wait*2 a wait", says=[_line],
          undo=[("VAR_GAUNTLET_SECTION", _open)])
scene("Dawn on Route 202", ("roark@route_202", "route_202", 181, 827, "left"), "left play", says=["Trainer Dawn sent out"], beats=["TRAINER_DUMMY_787"], party="strong")
scene("Thief takes nothing from a trainer", ROARK, "~ROARK", says=["used Thief!"], never=["stole"], party_is={0: {"item": None}}, party=bystander("SPECIES_SNORLAX", "THIEF"), level=25, **UNBEATEN)
scene("Trick fails on a trainer", ROARK, "~ROARK", says=["used Trick!", "But it failed!"], never=["switched items"], party=bystander("SPECIES_ALAKAZAM", "TRICK", item="ITEM_ORAN_BERRY"), level=60, **UNBEATEN)
scene("Gardenia fights in the sun", ("fantina@eterna_city_gym", "eterna_city_gym", 11, 5, "up"), "~GARDENIA",
      says=["Leader Gardenia sent out SOLROCK!", "Drought intensified the sun", "CHERRIM transformed!"], never=["The sunlight faded"], party=bystander("SPECIES_SNORLAX", "BODY_SLAM", count=3), level=38,
      undo=["TRAINER_LEADER_GARDENIA", "BADGE_ID_FOREST"])
scene("Dawn at Mt. Coronet's mouth", ("fantina@route_207", "route_207", 339, 713, "right"), "right linger", says=["sent out UMBREON!", "UMBREON used Foul Play!", "sent out MONFERNO!"], never=["used Payback"],
      party=bystander("SPECIES_SNORLAX", "BODY_SLAM", count=6), level=36, starter="SPECIES_PIPLUP")
scene("Saturn at HQ", ("saturn 2@galactic_hq_control_room", "galactic_hq_control_room", 8, 12, "up"), "~SATURN",
      says=["Commander Saturn sent out UXIE!", "The dimensions became distorted!", "sent out WAILORD!", "sent out STAKATAKA!", "sent out RHYPERIOR!", "sent out DHELMISE!"], never=["The twisted dimensions"],
      party=bystander("SPECIES_SNORLAX", "BODY_SLAM", count=6), level=66)
scene("Thorton's Trick Room never ends", ("byron@iron_island", "fuego_ironworks_building", 31, 20, "up"), "~FACTORY_HEAD_THORTON",
      says=["The dimensions became distorted!", "SNORLAX used Trick Room!", "But it failed!", "Not making me happy at all, losing."], never=["The twisted dimensions"], party=bystander("SPECIES_SNORLAX", "TRICK_ROOM", "SPLASH", count=3), level=90)
scene("Mars and Jupiter beside Barry", ("spear pillar@spear_pillar", "spear_pillar", 31, 33, "up"), "up linger",
      says=["Commander Mars sent out SLAKING! Commander Jupiter sent out WEEZING!", "sent out DRAGONITE!"], after={"loafing around": "WEEZING fainted!"}, party=bystander("SPECIES_SNORLAX", "BODY_SLAM", count=6), level=72,
      undo=[("VAR_SPEAR_PILLAR_STATE", 1)])
scene("Volkner and Flint against you and Barry", ("fight area tag@fight_area", "fight_area", 651, 428, "up"), "~RIVAL",
      says=["TORKOAL\u2019s Drought intensified the sun", "RAICHU used Fake Out!", "sent out INFERNAPE!", "used SolarBeam!"], party=bystander("SPECIES_SNORLAX", "BODY_SLAM", count=6), level=75)

# -- the last walks ----------------------------------------------------------
for _pick, _trainer, _team in (("PIPLUP", "TURTWIG", ("GRENINJA", "TURTONATOR")), ("SCORBUNNY", "CHIMCHAR", ("SERPERIOR", "TURTONATOR"))):
    scene(f"Barry on Route 209 against {_pick.title()}", ("maylene@route_209_gate_to_hearthome_city", "route_209_gate_to_hearthome_city", 3, 7, "right"),
          "right*2 play right*3", starter="SPECIES_" + _pick, says=["sent out STARAPTOR"] + [f"sent out {m}" for m in _team])
scene("Eterna City to Route 205 and back", ("fantina@eterna_city", "eterna_city", 291, 533, "left"), "left*10 wait !west right*10 wait !east", ends="eterna_city", at=(291, 533), beats=[])
scene("Route 212 South to Pastoria and back", ("wake@pastoria_city", "route_212_south", 572, 848, "right"), "right*10 wait !east left*10 wait !west", ends="route_212_south", at=(572, 848), beats=[])
scene("the King's Rock hidden in Pastoria", ("wake@pastoria_city", "pastoria_city", 582, 857, "right"), "talk", gets={"ITEM_KINGS_ROCK": 1})


def three_fell(made, level, trainer):
    made.party([writer.pokemon("SPECIES_STARAPTOR", level, trainer)] + [writer.pokemon(f"SPECIES_{m}", level, trainer, i, hp=0, fallen=True, met=16 + i) for i, m in enumerate(("BIBAREL", "LUXRAY", "KOFFING"), 1)])


scene("the spin machine stays dark without a loss", ("maylene@veilstone_city/2", "game_corner", 5, 10, "up"), "&SPIN_MACHINE_WORKER", says=["only lights up for a Trainer who’s lost Pokémon"],
      undo=[("FLAG_NUZLOCKE_RULES", 1)])
scene("the spin machine lights up after three", ("maylene@veilstone_city/2", "game_corner", 5, 10, "up"), "&SPIN_MACHINE_WORKER play", party=None, edit=three_fell, undo=[("FLAG_NUZLOCKE_RULES", 1)],
      says=["the old machine lit up!", "Would you like to spin now?", "It stopped on", "Tester received", "Funny old thing."])
scene("the Underground has no bag, so no Pocket PC", ("byron", "oreburgh_city", 300, 752, "up"), "y wait*3 a wait*2 a wait*2 a wait*8 a*30 b*8 wait x wait*2 !menu b wait", says=["Sinnoh’s Underground!", "TREASURES", "GO UP"],
      never=["booted up the PC"], bag={"ITEM_EXPLORER_KIT": 1, "ITEM_VS_SEEKER": 1}, register="ITEM_EXPLORER_KIT")
for _when, _stop in (("before", "maylene@route_209"), ("after", "wake@veilstone_city")):
    scene(f"the Hallowed Tower stays shut {_when} Maylene", (_stop, "route_209", 566, 715, "up"), "talk wait talk", says=["The stone tower has been restored!", "many years ago."],
          never=["Yulaaah!"], beats=[], bag={"ITEM_ODD_KEYSTONE": 1}, undo=[("VAR_HALLOWED_TOWER_STATE", 0)])
