"""The barbed wire's model (12/12/2026, the owner: "add a barbed-wire fence, and put it on the WALL too").

The game has a coil of concertina wire that no object of its uses: PMBarbwire2 (W3DZH.big). It lies along its Y axis; the
engine lays a fence along an object's X (Pathfinder::classifyFence), so the wire would stand across its own line. This
writes a copy turned a quarter round, named ZHEWire, into the staged game: game/Art/W3D/ZHEWire.w3d (the engine reads
loose files there). Made from the player's own installed game - nothing of EA's is in the repository or the package.
structures.ini's EARTH_Wire and EARTH_WireWall draw it.

    python wireart.py               write it (again) and print its box
"""
import math
import os
import struct

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE, NAME = 'PMBARBWIRE2', 'ZHEWIRE'
TARGET = os.path.join('Art', 'W3D', 'ZHEWire.w3d')
VERSION = 1             # what this makes of it: a file of an older one is written again (its stamp is beside it)

# the W3D chunks that matter (w3d_file.h)
HIERARCHY, HIERARCHY_HEADER, PIVOTS = 0x100, 0x101, 0x102
MESH, MESH_VERTICES, MESH_HEADER = 0x000, 0x002, 0x01F
HLOD, HLOD_HEADER, HLOD_LOD, HLOD_SUB_OBJECT = 0x700, 0x701, 0x702, 0x704
PIVOT_SIZE = 60         # name[16], parent, translation, euler angles, quaternion (x y z w)


def read_entry(big, name):
    """A file out of a .big archive by its base name, None when it is not there. Only the archive's index and the file
    are read (W3DZH.big is large)."""
    with open(big, 'rb') as f:
        head = f.read(16)
        if len(head) < 16 or head[:4] not in (b'BIGF', b'BIG4'):
            return None
        count, index_end = struct.unpack('>II', head[8:16])
        index = f.read(max(0, min(index_end, 64 << 20) - 16))
        p = 0
        for _ in range(count):
            if p + 8 >= len(index):
                return None
            off, size = struct.unpack_from('>II', index, p)
            e = index.find(b'\0', p + 8)
            if e < 0:
                return None
            path = index[p + 8:e].decode('latin1').replace('/', '\\').lower()
            p = e + 1
            if path.rsplit('\\', 1)[-1] == name.lower():
                f.seek(off)
                data = f.read(size)
                return data if len(data) == size else None
    return None


def find_source(game_dirs):
    """The game's own model, from the first of its folders' archives that has it."""
    for d in game_dirs:
        if not d or not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            if fn.lower().endswith('.big') and 'w3d' in fn.lower():
                data = read_entry(os.path.join(d, fn), SOURCE + '.w3d')
                if data:
                    return data
    return None


def _renamed(field):
    """A fixed-size name field with the model's new name in place of its old one (PMBARBWIRE2.PLANE01: its mesh kept)."""
    old = field.split(b'\0', 1)[0].decode('latin1')
    if old.upper() != SOURCE and not old.upper().startswith(SOURCE + '.'):
        return field
    return (NAME + old[len(SOURCE):]).encode('latin1').ljust(len(field), b'\0')


def _turn(q, t):
    """A pivot's rotation and place turned -90 degrees about Z: what lay along Y lies along X."""
    s = math.sqrt(0.5)
    ax, ay, az, aw = 0.0, 0.0, -s, s
    bx, by, bz, bw = q
    return ((aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
             aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz),
            (t[1], -t[0], t[2]))


def turned(data):
    """The model renamed and turned. Every field keeps its size, so no chunk's length changes."""
    out = bytearray(data)

    def name_at(at, size):
        out[at:at + size] = _renamed(bytes(out[at:at + size]))

    def walk(p, end):
        while p + 8 <= end:
            kind, size = struct.unpack_from('<II', out, p)
            size &= 0x7fffffff
            at = p + 8
            if at + size > end:
                raise ValueError('a chunk past the end of its parent')
            if kind in (HIERARCHY, MESH, HLOD, HLOD_LOD):
                walk(at, at + size)
            elif kind == HIERARCHY_HEADER:
                name_at(at + 4, 16)
            elif kind == MESH_HEADER:
                name_at(at + 24, 16)            # (its container's)
            elif kind == HLOD_HEADER:
                name_at(at + 8, 16)
                name_at(at + 24, 16)            # (its hierarchy's)
            elif kind == HLOD_SUB_OBJECT:
                name_at(at + 4, 32)
            elif kind == PIVOTS:
                for k in range(at, at + size - PIVOT_SIZE + 1, PIVOT_SIZE):
                    if struct.unpack_from('<i', out, k + 16)[0] != 0:
                        continue                # (the root stays; only what hangs on it turns)
                    t, q = struct.unpack_from('<3f', out, k + 20), struct.unpack_from('<4f', out, k + 44)
                    q, t = _turn(q, t)
                    struct.pack_into('<3f', out, k + 20, *t)
                    struct.pack_into('<4f', out, k + 44, *q)
            p = at + size
    walk(0, len(out))
    return bytes(out)


def box(data):
    """The model's box as it stands in the game: ((x0, x1), (y0, y1), (z0, z1)), its names - a check of the file."""
    pivots, bones, meshes, names = [], {}, {}, set()

    def walk(p, end, mesh):
        while p + 8 <= end:
            kind, size = struct.unpack_from('<II', data, p)
            size &= 0x7fffffff
            at = p + 8

            def text(o, n):
                return data[at + o:at + o + n].split(b'\0', 1)[0].decode('latin1')
            if kind in (HIERARCHY, HLOD, HLOD_LOD):
                walk(at, at + size, None)
            elif kind == MESH:
                walk(at, at + size, {})
            elif kind == MESH_HEADER:
                mesh['name'] = text(24, 16) + '.' + text(8, 16)
                names.add(text(24, 16))
            elif kind == MESH_VERTICES:
                mesh['v'] = [struct.unpack_from('<3f', data, k) for k in range(at, at + size, 12)]
            elif kind == HIERARCHY_HEADER:
                names.add(text(4, 16))
            elif kind == HLOD_HEADER:
                names.update((text(8, 16), text(24, 16)))
            elif kind == HLOD_SUB_OBJECT:
                bones[text(4, 32)] = struct.unpack_from('<I', data, at)[0]
            elif kind == PIVOTS:
                for k in range(at, at + size, PIVOT_SIZE):
                    pivots.append((struct.unpack_from('<3f', data, k + 20), struct.unpack_from('<4f', data, k + 44)))
            if mesh and 'name' in mesh and 'v' in mesh:
                meshes[mesh['name']] = mesh['v']
            p = at + size
    walk(0, len(data), None)
    points = []
    for name, bone in bones.items():
        t, (x, y, z, w) = pivots[bone]
        for v in meshes[name]:
            points.append((
                t[0] + (1 - 2 * (y * y + z * z)) * v[0] + 2 * (x * y - z * w) * v[1] + 2 * (x * z + y * w) * v[2],
                t[1] + 2 * (x * y + z * w) * v[0] + (1 - 2 * (x * x + z * z)) * v[1] + 2 * (y * z - x * w) * v[2],
                t[2] + 2 * (x * z - y * w) * v[0] + 2 * (y * z + x * w) * v[1] + (1 - 2 * (x * x + y * y)) * v[2]))
    return tuple((min(p[a] for p in points), max(p[a] for p in points)) for a in range(3)), names


def ensure(root, game_dirs, log=print, force=False):
    """game/Art/W3D/ZHEWire.w3d is there and of this version: written when it is not. Without it the wire works the same,
    only nothing is drawn - so a game that lacks the model is said, not refused. Returns whether it is there."""
    game = os.path.join(root, 'game')
    if not os.path.isdir(game):
        return False
    path = os.path.join(game, TARGET)
    stamp = path + '.version'
    try:
        with open(stamp, encoding='ascii') as f:
            if not force and f.read().strip() == str(VERSION) and os.path.isfile(path):
                return True
    except OSError:
        pass
    try:
        source = find_source(game_dirs)
        if source is None:
            log(f'barbed wire: the game has no {SOURCE}.w3d - the wire will not be drawn')
            return False
        os.makedirs(os.path.dirname(path), exist_ok=True)
        part = path + '.part'
        with open(part, 'wb') as f:
            f.write(turned(source))
        os.replace(part, path)
        with open(stamp, 'w', encoding='ascii') as f:
            f.write(str(VERSION))
        log(f'barbed wire: its model written to {path}')
        return True
    except (OSError, ValueError, struct.error) as ex:
        log(f'barbed wire: its model could not be written ({ex!r})')
        return False


if __name__ == '__main__':
    from world import load_config
    ROOT = os.path.normpath(os.path.join(HERE, '..'))
    if ensure(ROOT, load_config(ROOT)['game_dirs'], force=True):
        with open(os.path.join(ROOT, 'game', TARGET), 'rb') as fh:
            (bx, by, bz), found = box(fh.read())
        print('x %.1f..%.1f  y %.1f..%.1f  z %.1f..%.1f  names %s' % (*bx, *by, *bz, sorted(found)))
