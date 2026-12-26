#!/usr/bin/env python3
"""Draw tall grass on a map, over the tiles that already behave as tall grass.

Platinum Oxide project. The grass patches that replaced the gift clowns
(2026-09-27) and the towns' water-only tables (2026-12-25) were made by tile
behaviour alone (mapperm.py), so wild Pokemon came out of a bare lawn. This
puts the routes' grass picture on them (Ian, 2026-12-25).

The ground is part of a map's 3D model, the NSBMD inside
res/field/maps/data/map_data_NNN.bin, and it is a flat tiling: every tile of
ground belongs to one textured surface. So the grass is laid as the routes
have it, never as a second sheet on top, which would flicker against the lawn
and hide the player's shadow:
  - the patch's tiles are cut out of the ground surfaces at the height the
    player walks at, and what is left of a cut square is split into rectangles;
  - one material and one shape are added for the grass. The material is a copy
    of the lawn's own, so it takes the map's light and fog, pointed at the
    texture `nectgr` and the palette `nectgrass`, which must be in the
    map's texture set.
Tiles, walls, props and heights are not touched, and neither is any surface
that does not lie under the patch.

`draw` takes the tiles from tools/oxide/land_data_diverged.json (the registry
mapperm.py writes) and records there what it cut. verify_narcs.py --land-data
repeats the same work on the base ROM's map and wants the same bytes, so
nothing but the grass can have changed.

    python3 tools/oxide/mapgrass.py draw MAP_HEADER_SANDGEM_TOWN map_data_007
    python3 tools/oxide/mapgrass.py check

A map can be drawn only once. To change a drawn patch, take the map's file
from before the drawing out of git, set the tiles with mapperm.py, delete the
entry's "drawn" block and draw again.
"""

import argparse
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import maprender as mr  # noqa: E402

TEXTURE, PALETTE = "nectgr", "nectgrass"
GRASS = "TILE_BEHAVIOR_TALL_GRASS"
UNIT = 256  # a sixteenth of a model unit: 4096 is 1.0
# The game reads a map's model into a buffer of this size (MAP_MODEL_FILE_SIZE
# in src/overlay005/loaded_map_buffers.c).
MODEL_BUFFER = 0xF000
UP = (0x21, 0x1FF << 10)  # lit by a normal pointing straight up


def pad4(b, fill=b"\0"):
    return b + fill * (-len(b) % 4)


# ------------------------------------------------------------ name dictionaries
def _bit(name, b):
    return (name[b >> 3] >> (b & 7)) & 1


def name_tree(names):
    """The search tree in front of a dictionary: a Patricia tree over the
    128 bits of each name, numbered from the top, left branch first."""
    nodes = [[127, 0, 0, 0, bytes(16)]]

    def descend(name, stop):
        p, x = 0, nodes[0][1]
        while nodes[p][0] > nodes[x][0] and nodes[x][0] > stop:
            p, x = x, nodes[x][1 + _bit(name, nodes[x][0])]
        return p, x

    for i, name in enumerate(names):
        near = nodes[descend(name, -1)[1]][4]
        if near == name:
            raise ValueError(f"{name}: twice in one dictionary")
        b = next(b for b in range(127, -1, -1) if _bit(near, b) != _bit(name, b))
        p, x = descend(name, b)
        k = len(nodes)
        nodes.append([b, x, k, i, name] if _bit(name, b) else [b, k, x, i, name])
        nodes[p][1 if p == 0 else 1 + _bit(name, nodes[p][0])] = k
    order, stack = [0], [(0, nodes[0][1])]
    while stack:
        parent, k = stack.pop()
        if nodes[parent][0] > nodes[k][0]:
            order.append(k)
            stack += [(k, nodes[k][2]), (k, nodes[k][1])]
    number = {old: new for new, old in enumerate(order)}
    out = b""
    for old in order:
        b, left, right, i, _name = nodes[old]
        out += bytes([b, number[left], number[right] if old else 0, i])
    return out


def read_names(b, off):
    """[(16-byte name, entry bytes)] and the dictionary's size in bytes."""
    _rev, n, size, _dummy, ofs = struct.unpack_from("<BBHHH", b, off)
    e = off + ofs
    unit, names = struct.unpack_from("<HH", b, e)
    return [(b[e + names + 16 * i:e + names + 16 * i + 16], b[e + 4 + unit * i:e + 4 + unit * (i + 1)])
            for i in range(n)], size


def write_names(entries):
    n, unit = len(entries), len(entries[0][1])
    tree = name_tree([name for name, _ in entries])
    body = struct.pack("<HH", unit, 4 + unit * n) + b"".join(e for _, e in entries) + b"".join(k for k, _ in entries)
    return struct.pack("<BBHHH", 0, n, 8 + len(tree) + len(body), 8, 8 + len(tree)) + tree + body


# ------------------------------------------------------------ the model file
class ModelFile:
    """An NSBMD with one model, taken apart so a material and a shape can be
    added. build() of an untouched one gives the same bytes back."""

    def __init__(self, b):
        self.b = b
        self.mdl0 = mr.blocks(b)[b"MDL0"]
        models, _ = read_names(b, self.mdl0 + 8)
        self.mo = self.mdl0 + struct.unpack("<I", models[0][1])[0]
        size, sbc, mat, shp, evp = struct.unpack_from("<5I", b, self.mo)
        if len(models) != 1 or evp != size or self.mo + size != len(b):
            raise ValueError("not a plain one-model map file")
        self.head = b[self.mo + 20:self.mo + sbc]  # counts, bounds and nodes
        self.sbc = b[self.mo + sbc:self.mo + mat]
        base = self.mo + mat
        ofs_tex, ofs_pal = struct.unpack_from("<HH", b, base)
        mats, _ = read_names(b, base + 4)
        self.materials = []
        for name, e in mats:
            o = base + struct.unpack("<I", e)[0]
            self.materials.append((name, b[o:o + struct.unpack_from("<H", b, o + 2)[0]]))
        self.uses = []  # for textures, then palettes: [(name, materials using it)]
        for ofs in (ofs_tex, ofs_pal):
            rows = []
            for name, e in read_names(b, base + ofs)[0]:
                at, count, _bound = struct.unpack("<HBB", e)
                rows.append((name, list(b[base + at:base + at + count])))
            self.uses.append(rows)
        base = self.mo + shp
        self.shapes = []
        for name, e in read_names(b, base)[0]:
            o = base + struct.unpack("<I", e)[0]
            tag, size, flag, at, length = struct.unpack_from("<HHIII", b, o)
            self.shapes.append((name, (tag, size, flag), b[o + at:o + at + length]))

    def build(self):
        def dict_size(n, unit):
            return 8 + 4 * (n + 1) + 4 + n * unit + 16 * n

        n = len(self.materials)
        tex, pal = self.uses
        o_tex = 4 + dict_size(n, 4)
        o_pal = o_tex + dict_size(len(tex), 4)
        at = o_pal + dict_size(len(pal), 4)
        lists, rows = b"", []
        for uses in (tex, pal):
            row = []
            for name, users in uses:
                row.append((name, struct.pack("<HBB", at + len(lists), len(users), 0)))
                lists += bytes(users)
            rows.append(row)
        lists = pad4(lists)
        at += len(lists)
        entries, data = [], b""
        for name, m in self.materials:
            entries.append((name, struct.pack("<I", at + len(data))))
            data += m
        mat = (struct.pack("<HH", o_tex, o_pal) + write_names(entries) + write_names(rows[0])
               + write_names(rows[1]) + lists + data)

        heads = dict_size(len(self.shapes), 4)
        entries, head, lists = [], b"", b""
        for i, (name, (tag, size, flag), dl) in enumerate(self.shapes):
            o = heads + 16 * i
            entries.append((name, struct.pack("<I", o)))
            head += struct.pack("<HHIII", tag, size, flag, heads + 16 * len(self.shapes) + len(lists) - o, len(dl))
            lists += dl
        shp = write_names(entries) + head + lists

        sbc = pad4(self.sbc)
        o_sbc = 20 + len(self.head)
        o_mat = o_sbc + len(sbc)
        o_shp = o_mat + len(mat)
        size = o_shp + len(shp)
        out = bytearray(self.b[:self.mo]) + struct.pack("<5I", size, o_sbc, o_mat, o_shp, size)
        out += self.head + sbc + mat + shp
        struct.pack_into("<I", out, 8, len(out))
        struct.pack_into("<I", out, self.mdl0 + 4, len(out) - self.mdl0)
        return bytes(out)

    def users(self, shape):
        """Materials drawn with this shape."""
        return [m for m, s in mr.Model._sbc(self.sbc) if s == shape]


# ------------------------------------------------------------ display lists
def s10(v):
    return v - 0x400 if v & 0x200 else v


def s16(v):
    return v - 0x10000 if v & 0x8000 else v


def read_groups(dl):
    """A display list as [(primitive, [vertex])], a vertex being
    ((x, y, z), (s, t), light) in the DS's own whole numbers. The light is the
    last command that set the corner's colour: 0x20, a colour as such, or 0x21,
    a normal for the map's lights to work on."""
    groups, v, st, light, i = [], [0, 0, 0], (0, 0), None, 0
    sizes = {0x00: 0, 0x20: 1, 0x21: 1, 0x22: 1, 0x23: 2, 0x24: 1, 0x25: 1, 0x26: 1, 0x27: 1, 0x28: 1, 0x40: 1, 0x41: 0}
    while i + 4 <= len(dl):
        cmds = dl[i:i + 4]
        i += 4
        for c in cmds:
            if c not in sizes:
                raise ValueError(f"display list command {c:#x} is not handled")
            p = struct.unpack_from(f"<{sizes[c]}I", dl, i)
            i += 4 * len(p)
            if c == 0x40:
                groups.append((p[0], []))
            elif c in (0x20, 0x21):
                light = (c, p[0])
            elif c == 0x22:
                st = (s16(p[0] & 0xFFFF), s16(p[0] >> 16))
            elif 0x23 <= c <= 0x28:
                lo, hi = s16(p[0] & 0xFFFF), s16(p[0] >> 16)
                parts = [s10((p[0] >> k) & 0x3FF) for k in (0, 10, 20)]
                if c == 0x23:
                    v = [lo, hi, s16(p[1] & 0xFFFF)]
                elif c == 0x24:
                    v = [q * 64 for q in parts]
                elif c == 0x25:
                    v = [lo, hi, v[2]]
                elif c == 0x26:
                    v = [lo, v[1], hi]
                elif c == 0x27:
                    v = [v[0], lo, hi]
                else:
                    v = [a + q for a, q in zip(v, parts)]
                groups[-1][1].append((tuple(v), st, light))
    return groups


def write_groups(groups):
    cmds = []
    st = light = pos = None
    for prim, verts in groups:
        cmds.append((0x40, (prim,)))
        for p, t, n in verts:
            if n is not None and n != light:
                cmds.append((n[0], n[1:]))
            if t != st:
                cmds.append((0x22, ((t[0] & 0xFFFF) | (t[1] & 0xFFFF) << 16,)))
            if all(q % 64 == 0 and -512 <= q // 64 < 512 for q in p):
                cmds.append((0x24, (sum((q // 64 & 0x3FF) << k for q, k in zip(p, (0, 10, 20))),)))
            elif pos and p[1] == pos[1]:
                cmds.append((0x26, ((p[0] & 0xFFFF) | (p[2] & 0xFFFF) << 16,)))
            else:
                cmds.append((0x23, ((p[0] & 0xFFFF) | (p[1] & 0xFFFF) << 16, p[2] & 0xFFFF)))
            st, light, pos = t, n, p
        cmds.append((0x41, ()))
    while len(cmds) % 4:
        cmds.append((0, ()))
    out = b""
    for k in range(0, len(cmds), 4):
        out += bytes(c for c, _ in cmds[k:k + 4])
        for _, params in cmds[k:k + 4]:
            out += struct.pack(f"<{len(params)}I", *params)
    return out


def faces(prim, verts):
    """The separate triangles and squares of one primitive group."""
    if prim == 0:
        return [verts[k:k + 3] for k in range(0, len(verts), 3)]
    if prim == 1:
        return [verts[k:k + 4] for k in range(0, len(verts), 4)]
    if prim == 2:
        return [[verts[k + (k & 1)], verts[k + 1 - (k & 1)], verts[k + 2]] for k in range(len(verts) - 2)]
    return [[verts[k], verts[k + 1], verts[k + 3], verts[k + 2]] for k in range(0, len(verts) - 3, 2)]


def rectangles(cells):
    """Cover a set of (x, z) cells with rectangles (x0, z0, x1, z1), exclusive."""
    left, out = set(cells), []
    while left:
        x0, z0 = min(left, key=lambda c: (c[1], c[0]))
        x1 = x0
        while (x1, z0) in left:
            x1 += 1
        z1 = z0
        while all((x, z1) in left for x in range(x0, x1)):
            z1 += 1
        left -= {(x, z) for x in range(x0, x1) for z in range(z0, z1)}
        out.append((x0, z0, x1, z1))
    return out


def cut_face(face, patch, tile):
    """What is left of a flat face once the patch's tiles are cut out of it:
    None if the patch does not touch it, else a list of rectangles. `tile` is a
    tile's side in vertex units, and the patch is in tiles from the middle."""
    xs, zs = [v[0][0] for v in face], [v[0][2] for v in face]
    x0, x1, z0, z1 = min(xs), max(xs), min(zs), max(zs)
    hit = {(x, z) for x, z in patch if x * tile < x1 and (x + 1) * tile > x0 and z * tile < z1 and (z + 1) * tile > z0}
    if not hit:
        return None
    corners = {(v[0][0], v[0][2]): v for v in face}
    if len(face) != 4 or set(corners) != {(x0, z0), (x1, z0), (x0, z1), (x1, z1)}:
        raise ValueError(f"a face under the patch is not a rectangle: {face}")
    if len({v[2] for v in face}) != 1:
        raise ValueError("a face under the patch is not evenly lit")
    # the grid of the face's own edges and the tile edges inside it
    gx = sorted({x0, x1} | {k * tile for x, _ in hit for k in (x, x + 1) if x0 < k * tile < x1})
    gz = sorted({z0, z1} | {k * tile for _, z in hit for k in (z, z + 1) if z0 < k * tile < z1})
    keep = {(i, j) for i in range(len(gx) - 1) for j in range(len(gz) - 1)
            if (gx[i] // tile, gz[j] // tile) not in hit}

    def corner(x, z):
        u, w = (x - x0) / (x1 - x0), (z - z0) / (z1 - z0)
        st = [corners[x0, z0][1][k] * (1 - u) * (1 - w) + corners[x1, z0][1][k] * u * (1 - w)
              + corners[x0, z1][1][k] * (1 - u) * w + corners[x1, z1][1][k] * u * w for k in (0, 1)]
        return ((x, face[0][0][1], z), (round(st[0]), round(st[1])), face[0][2])

    out = []
    for i0, j0, i1, j1 in rectangles(keep):
        ex, ez = {x0: gx[i0], x1: gx[i1]}, {z0: gz[j0], z1: gz[j1]}
        out.append([corner(ex[v[0][0]], ez[v[0][2]]) for v in face])  # same turning order
    return out


# ------------------------------------------------------------ laying the grass
def lay(model, tiles, height, also=()):
    """The model with grass on `tiles` (chunk-local x, z), and what was cut.
    `height` is the ground's in world units. `also` names materials cut at any
    height, for a layer that stands above the ground, such as flowers."""
    f = ModelFile(model)
    if f.build() != model:
        raise ValueError("the model does not survive being taken apart")
    if any(name.rstrip(b"\0").decode() == TEXTURE for name, _ in f.uses[0]):
        raise ValueError("this map already has drawn grass")
    scale = struct.unpack_from("<i", f.head, 8)[0] / 4096.0  # world units to a model unit
    tile, y = round(4096 * mr.TILE / scale), round(4096 * height / scale)
    patch = {(x - 16, z - 16) for x, z in tiles}
    cut, source, change = {}, None, [0, 0, 0]  # vertices, triangles, squares
    for k, (name, head, dl) in enumerate(f.shapes):
        mats = f.users(k)
        label = f.materials[mats[0]][0].rstrip(b"\0").decode() if mats else ""
        groups, new, area = read_groups(dl), [], 0
        for prim, verts in groups:
            split, touched = [], False
            for face in faces(prim, verts):
                flat = len({v[0][1] for v in face}) == 1
                left = None
                if (flat and face[0][0][1] == y) or label in also:
                    left = cut_face(face, patch, tile)
                if left is None:
                    split.append(face)
                    continue
                touched = True

                def size(q):
                    return ((max(v[0][0] for v in q) - min(v[0][0] for v in q))
                            * (max(v[0][2] for v in q) - min(v[0][2] for v in q)))
                area += size(face) - sum(size(q) for q in left)
                split += left
            if not touched:
                new.append((prim, verts))
                continue
            change[0] -= len(verts)
            change[1 if prim in (0, 2) else 2] -= len(faces(prim, verts))
            for p, corners in ((0, 3), (1, 4)):
                some = [q for q in split if len(q) == corners]
                if some:
                    new.append((p, [v for q in some for v in q]))
                    change[0] += corners * len(some)
                    change[1 + p] += len(some)
        if area:
            cut[label] = area / tile / tile
            # four empty commands stand in for a surface wholly under the patch
            f.shapes[k] = (name, head, write_groups(new) or bytes(4))
            if label not in also and (source is None or cut[label] > cut[source[0]]):
                source = (label, mats[0], head)
    ground = sum(v for k, v in cut.items() if k not in also)
    if source is None or ground != len(tiles):
        raise ValueError(f"the ground at height {height} covers {ground} of the patch's {len(tiles)} tiles: {cut}")

    material = bytearray(f.materials[source[1]][1])
    if len(material) != 44:
        raise ValueError(f"{source[0]} has more to it than a plain ground material")
    struct.pack_into("<I", material, 20, 3 << 16)  # repeat both ways, no mirroring
    struct.pack_into("<HHii", material, 32, 16, 16, 4096, 4096)
    f.materials.append((TEXTURE.encode().ljust(16, b"\0"), bytes(material)))
    new = len(f.materials) - 1
    f.uses[0].append((TEXTURE.encode().ljust(16, b"\0"), [new]))
    f.uses[1].append((PALETTE.encode().ljust(16, b"\0"), [new]))
    verts = []
    for x0, z0, x1, z1 in rectangles(patch):
        for x, z in ((x0, z1), (x1, z1), (x1, z0), (x0, z0)):
            verts.append(((x * tile, y, z * tile), ((x - x0) * 256, (z - z0) * 256), UP))
    f.shapes.append((b"oxide_grass".ljust(16, b"\0"), source[2], write_groups([(1, verts)])))
    change[0] += len(verts)
    change[2] += len(verts) // 4

    # draw it last, before the two closing commands
    end = f.sbc.rstrip(b"\0")
    if end[-2:] != b"\x2b\x01":
        raise ValueError("the drawing order does not end as expected")
    f.sbc = end[:-2] + bytes([0x04, new, 0x05, len(f.shapes) - 1]) + end[-2:]
    head = bytearray(f.head)
    head[4], head[5] = len(f.materials), len(f.shapes)
    v, polys, tris, quads = struct.unpack_from("<4H", head, 16)
    struct.pack_into("<4H", head, 16, v + change[0], polys + change[1] + change[2], tris + change[1], quads + change[2])
    f.head = bytes(head)
    out = f.build()
    if len(out) > MODEL_BUFFER:
        raise ValueError(f"the model is {len(out)} bytes and the game's buffer holds {MODEL_BUFFER}")
    return out, cut


def lay_member(data, entry):
    """A whole map_data member with its registry entry's grass drawn."""
    perm, props, model, _bdhc = struct.unpack_from("<4I", data, 0)
    at = 16 + perm + props
    drawn = entry["drawn"]
    new, cut = lay(data[at:at + model], grass_tiles(entry), drawn["height"], drawn.get("also_cut", ()))
    out = bytearray(data[:at]) + new + data[at + model:]
    struct.pack_into("<I", out, 8, len(new))
    return bytes(out), cut


def grass_tiles(entry):
    return sorted(tuple(int(v) for v in t.split(",")) for t, c in entry["tiles"].items() if c["to"] == GRASS)


def walk_height(data, lx, lz):
    """The height the player stands at on a tile, from the map's height plates."""
    perm, props, model, _bdhc = struct.unpack_from("<4I", data, 0)
    b = data[16 + perm + props + model:]
    points, normals, consts, plates = struct.unpack_from("<4H", b, 4)
    o_n = 16 + 8 * points
    o_c = o_n + 12 * normals
    o_p = o_c + 4 * consts
    x, z = (lx - 16) * 16 + 8, (lz - 16) * 16 + 8
    found = set()
    for k in range(plates):
        a, c, n, d = struct.unpack_from("<4H", b, o_p + 8 * k)
        ax, az = (v / 4096 for v in struct.unpack_from("<2i", b, 16 + 8 * a))
        cx, cz = (v / 4096 for v in struct.unpack_from("<2i", b, 16 + 8 * c))
        if min(ax, cx) <= x < max(ax, cx) and min(az, cz) <= z < max(az, cz):
            nx, ny, nz = struct.unpack_from("<3i", b, o_n + 12 * n)
            found.add(-(struct.unpack_from("<i", b, o_c + 4 * d)[0] + nx * x + nz * z) / ny)
    if len(found) != 1:
        raise ValueError(f"tile {lx},{lz} has {len(found)} heights: {sorted(found)}")
    return found.pop()


# ------------------------------------------------------------ commands
def draw(a):
    import mapperm
    reg = mapperm.load_registry()
    entry = reg.get(a.map) or sys.exit(f"{a.map}: no tiles of its own in the registry; set them with mapperm.py")
    path = os.path.join(mr.ROOT, "res", "field", "maps", "data", a.map + ".bin")
    with open(path, "rb") as f:
        data = f.read()
    if int(a.map[-3:]) not in {n for _, _, n in mr.chunks_of(a.header, mr.header_fields(a.header))[0]}:
        sys.exit(f"{a.map} is not a part of {a.header}")
    area = mr.load_json(f"res/field/area_data/{mr.header_fields(a.header)['areaDataArchiveID']}.json")
    with open(os.path.join(mr.ROOT, "res/field/maps/texture_sets", area["mapTextureSet"] + ".nsbtx"), "rb") as f:
        textures = mr.TextureSet(f.read())
    if TEXTURE not in textures.textures or PALETTE not in textures.palettes:
        sys.exit(f"{area['mapTextureSet']} does not hold the grass picture")
    heights = {walk_height(data, x, z) for x, z in grass_tiles(entry)}
    if len(heights) != 1:
        sys.exit(f"{a.map}: the patch is not level, {sorted(heights)}")
    entry["drawn"] = {"height": int(heights.pop())}
    if a.also_cut:
        entry["drawn"]["also_cut"] = a.also_cut
    new, cut = lay_member(data, entry)
    print(f"{a.map}: {len(grass_tiles(entry))} tiles of grass at height {entry['drawn']['height']}, "
          f"cut out of {', '.join(f'{k} ({v:g})' for k, v in cut.items())}; {len(data)} to {len(new)} bytes")
    if not a.dry_run:
        with open(path, "wb") as f:
            f.write(new)
        mapperm.save_registry(reg)


def surfaces(data):
    """{chunk-local tile: textures of the flat faces over its middle, by height}."""
    m = mr.Model(mr.split_land(data)[2])
    out = {}
    for mi, si in m.draws:
        for pos, _st in m.triangles(m.shapes[si]):
            p = [[c * m.pos_scale for c in v] for v in pos]
            if len({v[1] for v in p}) != 1:
                continue
            x0, x1 = min(v[0] for v in p), max(v[0] for v in p)
            z0, z1 = min(v[2] for v in p), max(v[2] for v in p)
            for x in range(max(0, int(x0 // 16) + 16), min(32, int(x1 // 16) + 17)):
                for z in range(max(0, int(z0 // 16) + 16), min(32, int(z1 // 16) + 17)):
                    # a point off the diagonals, so one triangle of a square holds it
                    cx, cz = (x - 16) * 16 + 8.3, (z - 16) * 16 + 7.6
                    side = [(p[i][0] - cx) * (p[(i + 1) % 3][2] - cz) - (p[(i + 1) % 3][0] - cx) * (p[i][2] - cz)
                            for i in range(3)]
                    if all(s > 0 for s in side) or all(s < 0 for s in side):
                        out.setdefault((x, z), {}).setdefault(p[0][1], []).append(m.materials[mi]["tex"])
    return out


def check(_a):
    """Every drawn map shows grass on exactly the tiles that behave as grass."""
    import mapperm
    bad = 0
    for name, entry in sorted(mapperm.load_registry().items()):
        if "drawn" not in entry:
            continue
        with open(os.path.join(mr.ROOT, "res", "field", "maps", "data", name + ".bin"), "rb") as f:
            data = f.read()
        by_name, _ = mapperm.behaviours()
        behaves = {(x, z) for x in range(32) for z in range(32) if mapperm.read_tile(data, x, z) & 0xFF == by_name[GRASS]}
        height, faults = entry["drawn"]["height"], []
        seen = surfaces(data)
        shown = {t for t, by_height in seen.items() if any(TEXTURE in v for v in by_height.values())}
        if shown != behaves:
            faults.append(f"grass is drawn on {len(shown)} tiles and works on {len(behaves)}")
        for t in sorted(shown):
            if seen[t].get(height) != [TEXTURE]:
                faults.append(f"tile {t} has {seen[t].get(height)} at the ground's height")
            if walk_height(data, *t) != height:
                faults.append(f"tile {t} is drawn at {height} and walked at {walk_height(data, *t)}")
        bad += bool(faults)
        print(f"{name}: " + ("; ".join(faults[:4]) if faults else f"{len(shown)} tiles, drawn and working alike"))
    sys.exit(1 if bad else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("draw", help="lay the grass on one map file's registered tiles")
    d.add_argument("header", help="the MAP_HEADER_* the map file belongs to")
    d.add_argument("map", help="map_data_NNN")
    d.add_argument("--also-cut", action="append", metavar="MATERIAL",
                   help="a layer standing above the ground to cut too, such as flowers")
    d.add_argument("--dry-run", action="store_true")
    sub.add_parser("check", help="drawn grass and working grass are the same tiles on every drawn map")
    a = ap.parse_args()
    (draw if a.cmd == "draw" else check)(a)


if __name__ == "__main__":
    main()
