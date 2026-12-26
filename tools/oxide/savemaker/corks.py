"""Trainers who fill the way once they have battled.

A trainer who sees the player walks up and stays there until the map is entered
again. Where the path is one tile wide that shuts the player in, or out. For
every trainer the player can meet on foot, this puts them beside the player on
each tile they can see, and compares what the player can still reach with what
could be reached before.

    python3 -m tools.oxide.savemaker.corks [map ...]

It reads the map files only, so it plays nothing.
"""
import sys
from tools.oxide.balance import required, world
from tools.oxide.savemaker import places


def exits(field):
    """{tile: where it leads}: the doors, and the borders of an open map."""
    out = {(w["x"], w["z"]): w["dest_header_id"] for w in world.events(field.header)["warp_events"]}
    if field.tiles.overworld:
        for tile in field.tiles:
            for dx, dz in world.DIRS.values():
                there = field.tiles.owner((tile[0] + dx, tile[1] + dz))
                if there and there != field.header and field.standable(tile):
                    out[tile] = there
    return out


def corks(name, split):
    """[(trainer, seen on, stands on, exits shut, whether any is left)]"""
    field, found = required.Field(name, split), []
    out = exits(field)
    for trainer in field.trainers:
        home = trainer["x"], trainer["z"]
        sight = field.sight(trainer)
        still = not required.moves_or_turns(trainer)
        for seen in sorted(sight):
            # a trainer who never turns sees the player on the first tile of the line they step on
            if still and seen not in field.reach(set(out), frozenset(sight - {seen})):
                continue
            step = [(seen[0] - home[0] > 0) - (seen[0] - home[0] < 0), (seen[1] - home[1] > 0) - (seen[1] - home[1] < 0)]
            stands = seen[0] - step[0], seen[1] - step[1]
            if stands == home or not field.standable(seen):
                continue
            before = field.reach({seen}) & set(out)
            del field.objects[home]
            field.objects[stands] = trainer
            after = field.reach({seen}) & set(out)
            del field.objects[stands]
            field.objects[home] = trainer
            lost = {out[t] for t in before} - {out[t] for t in after}
            if lost:
                found.append((trainer, seen, stands, lost, {out[t] for t in after}))
    return found


def main():
    wanted, shut = {a.lower() for a in sys.argv[1:]}, 0
    for name, (split, _) in places.places().items():
        if wanted and name not in wanted:
            continue
        for trainer, seen, stands, lost, left in corks(name.upper(), split):
            shut += 1
            print(f"{name}: {trainer['script']} sees the player on {seen}, stops on {stands} and shuts the way to "
                  f"{', '.join(sorted(t.lower() for t in lost))}; "
                  + (f"left: {', '.join(sorted(t.lower() for t in left))}" if left else "NO WAY OUT IS LEFT"))
    print(f"{shut} places where a trainer's walk shuts a way")


if __name__ == "__main__":
    main()
