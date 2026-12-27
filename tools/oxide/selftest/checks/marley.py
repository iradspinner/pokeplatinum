"""Marley to Shaymin: the twelve teams of Victory Road and Route 224 (docs/oxide/marley-build.md).

Each team is read from its own file, so a later change to one is played without a change here.
"""
import json
import os
import re

from engine import mon
from harness import check

DATA = os.path.join(os.path.dirname(__file__), *[os.pardir] * 4, "res", "trainers", "data")
TEAMS = ("marley_victory_road_opponent", "marley_route_224", "riley_route_224", "buck_route_224", "veteran_armando",
         "ace_trainer_jamie", "dragon_tamer_hayden", "black_belt_carl", "ace_trainer_ruben", "psychic_brittney",
         "psychic_maxwell", "ruin_maniac_larry")


def names(constant):
    """What a move or species constant is called in a transcript, bar case, spaces and marks: a regional form has its
    species' own name there."""
    return constant.split("_", 1)[1].replace("HISUIAN_", "").replace("_", "").lower()


def flat(text):
    return re.sub(r"[ .'’-]", "", text.lower())


def brings(stem):
    with open(os.path.join(DATA, stem + ".json"), encoding="utf-8") as f:
        team = json.load(f)

    @check(f"marley/{stem}", f"{team['name']}'s {len(team['party'])} all come out and use their moves")
    def run(t):
        # Six level 100 Mewtwo: move 1 waits, the rest knock out the first few, so each member has time to act.
        # A blow can miss or be lived through, so the longest fights have a few to spare.
        player = [mon("mewtwo", ["splash", "psychic", "ice-beam", "aura-sphere"], level=100, nature="MODEST",
                      ability="pressure", item="life-orb")] * 6
        played = [t.fight(player, [], [2 + i % 3 for i in range(n)] + [1] * 6, ai_foe=True,
                          trainer="TRAINER_" + stem.upper(), seed=seed)
                  for seed, n in enumerate(range(len(team["party"]) + 4), 1)]
        said = [flat("".join(r.transcript())) for r in played]
        for member in team["party"]:
            species = names(member["species"])
            t.ok(any(species in s for s in said), f"{species} comes out")
            used = [names(m) for m in member["moves"] if any(f"{species}used{names(m)}" in s for s in said)]
            t.ok(used, f"{species} used {', '.join(used) or 'none of its moves'}")


for one in TEAMS:
    brings(one)
