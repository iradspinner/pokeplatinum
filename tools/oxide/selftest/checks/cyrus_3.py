"""Cyrus in the Distortion World: two hidden teams behind one Dusknoir (docs/oxide/cyrus3-build.md)."""
from engine import mon
from harness import check

BLADES = "TRAINER_GALACTIC_BOSS_CYRUS_DISTORTION_WORLD"
MINDS = "TRAINER_GALACTIC_BOSS_CYRUS_DISTORTION_WORLD_MINDS"
TEAMS = {BLADES: ("Dialga", "Tapu Bulu", "Ceruledge", "Nidoking"), MINDS: ("Palkia", "Tapu Fini", "Armarouge", "Nidoqueen")}
STATUS = {BLADES: ("Dusknoir used Will-O-Wisp", "Dusknoir used Pain Split", "Dialga used Thunder Wave", "Tapu Bulu used Bulk Up",
                   "Ceruledge used Swords Dance", "Gyarados used Dragon Dance"),
          MINDS: ("Dusknoir used Will-O-Wisp", "Dusknoir used Pain Split", "Palkia used Roar", "Tapu Fini used Calm Mind",
                  "Tapu Fini used Leech Seed", "Armarouge used Nasty Plot", "Nidoqueen used Toxic Spikes", "Gyarados used Dragon Dance")}


def play(t, trainer, script, seed=1, **kw):
    """Six level 100 Mewtwo against the whole team: move 1 waits, move 2 knocks most of them out."""
    player = [mon("mewtwo", ["splash", "psychic"], level=100, nature="MODEST", ability="pressure", **kw)] * 6
    return t.fight(player, [], script, ai_foe=True, trainer=trainer, seed=seed)


@check("cyrus3/lead", "Cyrus 3's two teams cannot be told apart while Dusknoir is out")
def lead(t):
    end = "-- end of turn 6"  # what the log holds past the last scripted turn varies
    for seed in range(1, 5):
        a, b = ("".join(play(t, trainer, [1] * 6, seed).transcript()).split(end)[0] for trainer in (BLADES, MINDS))
        t.ok(a == b and "DUSKNOIR" in a, f"seed {seed}: six turns against Dusknoir read the same, word for word and hit for hit")


def brings(number, trainer):
    others = TEAMS[MINDS if trainer == BLADES else BLADES]

    @check(number, f"{number[7:].title()}, one of Cyrus 3's hidden teams, brings its six and uses their setup and status moves")
    def run(t):
        # Knock out the first few, then wait, so that each member in turn has time to act.
        runs = [play(t, trainer, [2] * n + [1] * 5, seed) for seed, n in enumerate((0, 1, 2, 3, 4, 5, 6, 7, 8, 9), 1)]
        for name in ("Dusknoir", *TEAMS[trainer], "Gyarados"):
            t.ok(any(r.count(name) for r in runs), f"{name} comes out")
        for name in others:
            t.ok(not any(r.count(name) for r in runs), f"{name} does not")
        for used in STATUS[trainer]:
            t.ok(any(r.count(used) for r in runs), f"{used}, in {sum(bool(r.count(used)) for r in runs)} of {len(runs)} fights")


brings("cyrus3/blades", BLADES)
brings("cyrus3/minds", MINDS)
