"""Charon in Stark Mountain: the two parties his hidden six are drawn from (docs/oxide/charon-build.md)."""
from engine import mon
from harness import check

FIRST = "TRAINER_SCIENTIST_CHARON_STARK_MOUNTAIN"
SECOND = "TRAINER_SCIENTIST_CHARON_STARK_MOUNTAIN_SECOND"
# The kit's own save decides the draw for FIRST, so the second party is asked for by name, and
# FIRST is only asked to bring one of the two Pokemon of each place.
PLACES = (("Nihilego", "Ferrothorn"), ("Articuno", "Porygon2"), ("Starmie", "Ninetales"), ("Machamp", "Grapploct"),
          ("Volcarona", "Regirock"), ("Metagross", "Moltres"))
STATUS = {"Nihilego": "Stealth Rock", "Ferrothorn": "Stealth Rock", "Articuno": "Calm Mind", "Porygon2": "Thunder Wave",
          "Ninetales": "Nasty Plot", "Machamp": "Bulk Up", "Volcarona": "Quiver Dance", "Regirock": "Curse", "Moltres": "Nasty Plot"}


def runs(t, trainer):
    """Six level 100 Mewtwo against the whole team: move 1 waits, move 2 knocks most of them out."""
    player = [mon("mewtwo", ["splash", "psychic", "ice-beam", "aura-sphere"], level=100, nature="MODEST", ability="pressure")] * 6
    return [t.fight(player, [], [2 + i % 3 for i in range(n)] + [1] * 5, ai_foe=True, trainer=trainer, seed=seed)
            for seed, n in enumerate((0, 1, 2, 3, 4, 5, 6, 7, 8, 9), 1)]


def used(t, played, name):
    if name in STATUS:
        n = sum(bool(r.count(f"{name} used {STATUS[name]}")) for r in played)
        t.ok(n, f"{name} used {STATUS[name]}, in {n} of {len(played)} fights")


@check("charon/second", "Charon's second party brings its six and uses their setup and status moves")
def second(t):
    played = runs(t, SECOND)
    for _, name in PLACES:
        t.ok(any(r.count(name) for r in played), f"{name} comes out")
        used(t, played, name)


@check("charon/drawn", "Charon brings one Pokemon of each pair and never both")
def drawn(t):
    played = runs(t, FIRST)
    for pair in PLACES:
        out = [name for name in pair if any(r.count(name) for r in played)]
        t.ok(len(out) == 1, f"{' or '.join(pair)}: {', '.join(out) or 'neither'} comes out")
        for name in out:
            used(t, played, name)


@check("charon/recover", "Porygon2 and Galarian Articuno heal with Recover once they are hurt")
def recover(t):
    # The AI (vanilla's Expert flag) heals only while it is the slower one, so Porygon2 stops
    # healing against a target it has paralysed. Limber keeps this Mewtwo faster.
    player = mon("mewtwo", ["seismic toss", "splash"], level=62, nature="BOLD", ability="limber")
    for species, moves, item, ability in (
            ("porygon2", ["tri attack", "ice beam", "thunder wave", "recover"], "eviolite", "analytic"),
            ("galarian_articuno", ["freezing glare", "air slash", "calm mind", "recover"], "sitrus berry", "competitive")):
        him = mon(species, moves, level=61, ability=ability, item=item)
        played = [t.fight(player, him, [1] * 5, ai_foe=True, trainer=True, seed=seed) for seed in (11, 22, 33, 44)]
        n = sum(bool(r.count("used Recover")) for r in played)
        t.ok(n, f"{species} used Recover, in {n} of {len(played)} fights")
