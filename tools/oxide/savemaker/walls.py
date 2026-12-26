"""Trainers who shut the road by walking up to the player.

    python3 -m tools.oxide.savemaker.walls

A trainer who sees the player walks up to them and stays there, beaten, until
the map is left. In a passage one tile wide that seals it. For every tile a
trainer can see, this moves the trainer up to a player standing on it and asks
the field model (balance/required.py) which ways off the map are lost, or
which of the places in GOALS.

It found PI Carlos on Route 214 and the first grunt in drained Lake Valor.
"""
import sys

from tools.oxide.balance import required, world

# Read and left alone.
KNOWN = {
    ("ROUTE_212_NORTH", "TRAINER_POLICEMAN_CALEB"): "vanilla's own: a dead-end nook beside the beat he walks",
    ("ROUTE_214", "TRAINER_PI_CARLOS"): "leaving the map and coming back clears it, so it stays (Ian, 2026-12-24)",
    ("LAKE_VALOR_DRAINED", "TRAINER_GALACTIC_GRUNT_LAKE_VALOR_1"): "left in, as Carlos",
}


# Places on a map the player has to reach, as an exit is.
GOALS = {"ROUTE_224": {(908, 492): "the stone tablet"}}


def exits(field):
    """{tile: the way off the map it is, or the place to reach}."""
    out = {(w["x"], w["z"]): w["dest_header_id"].replace("MAP_HEADER_", "") for w in world.events(field.header)["warp_events"]}
    out.update(GOALS.get(field.header, {}))
    if field.tiles.overworld:
        for _, name, *ends in required.CROSSINGS:
            for part in "|".join(ends).split("|") if name == field.header else []:
                if not part.startswith("@"):
                    out.update({tile: part for tile in field.tiles.touching(part)})
    return out


def walled(header, split):
    """[(script, where the player stood, exits lost, exits kept)]."""
    field, out = required.Field(header, split), []
    ways = exits(field)
    for t in field.trainers:
        home = (t["x"], t["z"])
        for d in required.facing(t):
            dx, dz = world.DIRS[d]
            line = [(home[0] + k * dx, home[1] + k * dz) for k in range(1, (t.get("data") or [0])[0] + 1)]
            seen = field.sight(t)
            for beside, tile in zip(line, line[1:]):
                if tile not in seen:
                    break
                # Only a tile where he can first catch sight of the player.
                fresh = required.moves_or_turns(t) or tile in field.reach(ways, frozenset(seen - {tile}))
                if not fresh or not field.standable(tile):
                    continue
                before = {ways[x] for x in field.reach([tile]) if x in ways}
                there = field.objects.pop(home)
                field.objects[beside] = there
                after = {ways[x] for x in field.reach([tile]) if x in ways}
                del field.objects[beside]
                field.objects[home] = there
                if after != before:
                    out.append((t["script"], tile, sorted(before - after), sorted(after)))
    return out


def main():
    bad = 0
    maps = {name: split for split, name, _, _ in required.CROSSINGS}
    with open("generated/map_headers.txt") as f:
        for name in (line.strip().replace("MAP_HEADER_", "") for line in f):
            try:
                world.events(name)
                maps.setdefault(name, "Barry")
            except (KeyError, OSError):
                continue
    for name, split in maps.items():
        try:
            found = walled(name, split)
        except (KeyError, OSError):
            continue
        for script, tile, lost, kept in found:
            why = KNOWN.get((name, script))
            bad += not why
            print(f"{'known' if why else 'FAIL '}  {name}: {script} seals the player at {tile} off from "
                  f"{', '.join(lost)}; left: {', '.join(kept) or 'nothing'}{'. ' + why if why else ''}")
    print("no trainer shuts a road" if not bad else f"{bad} found")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
