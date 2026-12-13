"""AN ARENA IN ONE FILE (12/12/2026, HANDOFF/MULTIPLAYER.md): everything a match on a real place needs - the world of its
window, its base map, its starts and its picture - so that it can be played without a world server and sent to the other
players of a multiplayer game, the very same bytes for all of them.

The game writes it beside the map it is the world of, in the player's own maps folder: <name>/<name>.gxa, with the
<name>.map, map.ini and <name>.tga it takes out of it (GXArenaPack.cpp, which reads what is written here).

    'GXAR' u16 version u16 sections u32 crc32 of all that follows
    sections:   4 bytes name, u32 raw size, u32 packed size, zlib(raw)

    HEAD  u32 GEN_VERSION, u32 skirmish.VERSION, f64 lat, f64 lon, string the place, string the folder's name, u16 window,
          i32 cx0, i32 cy0: the arena's, u8 the chunks of the real world round it on each side (skirmish.MARGIN; all that
          follows is of the arena and them), u8 n, n * (f32 x, f32 y) the starts from the arena's corner, the same of their
          supply docks,
          u32 n + OPENED's body (server.py) with the first start as the player's
    SIZE  the chunks, rows from the south: u32 bytes of its head, u32 roads, u32 road points, u32 objects, u32 bytes of water
    CHDR  the chunks' heads: their payloads (chunkgen.py) up to the heights
    HGTS  their heights, exactly: the bits of each as the step from its western neighbour (the first of a row: from the one
          south of it), bytes sorted by their place in the number
    GRND  their ground classes
    ROAD  their roads' 12 bytes each
    LINE  the roads' points: f32 x y z of the middle (all the game takes of a ribbon's point), steps and bytes as HGTS
    OBJS  their objects, 32 bytes each, bytes sorted by their place in the record
    WATR  their water, from its count on
    MAPF  u32 where the map's heights are, u32 how many, then the map without them (they are the chunks')
    MINI  map.ini
    PICT  u16 px, the arena from above: RGB rows from the north, each byte as the step from the pixel before

    python arenapack.py FILE.gxa                                          what is in it
    python arenapack.py --check LAT LON --window 13 --players 4           one made, packed and held against what it was made of
"""
import os
import re
import struct
import sys
import unicodedata
import zlib

import numpy as np

VERSION = 2                 # 2 (12/12/2026): the world round the arena
PICTURE_PX = 512


class Incomplete(ValueError):
    """Some chunks still wait for map data: the arena can not be kept yet."""

    def __init__(self, missing):
        super().__init__(f'{missing} parts of this arena still wait for map data.')
        self.missing = missing


def _planes(a, size):
    """Records of `size` bytes as `size` runs: every first byte, every second one ..."""
    b = np.frombuffer(a, np.uint8)
    return b.reshape(-1, size).T.tobytes()


def _unplanes(b, size):
    return np.frombuffer(b, np.uint8).reshape(size, -1).T.tobytes()


def _steps(h):
    """Heights (n x n float32) as the steps between their bits."""
    b = h.view('<u4')
    d = b.copy()
    d[:, 1:] -= b[:, :-1]
    d[1:, 0] -= b[:-1, 0]
    return d


def _unsteps(d):
    b = d.copy()
    b[:, 0] = np.cumsum(d[:, 0], dtype=np.uint32)
    return np.cumsum(b, axis=1, dtype=np.uint32).astype('<u4').view('<f4')


def split(payload):
    """A chunk's payload as its parts: (cx, cy, head, heights, ground, road heads, road points' middles, objects, water)."""
    cx, cy, n = struct.unpack_from('<iiH', payload, 8)
    p = 20
    count = struct.unpack_from('<I', payload, p)[0]; p += 4
    for _ in range(count):
        p += 2 + struct.unpack_from('<H', payload, p)[0]
    head = payload[:p]
    heights = np.frombuffer(payload, '<f4', n * n, p).reshape(n, n); p += 4 * n * n
    ground = payload[p:p + n * n]; p += n * n
    count = struct.unpack_from('<I', payload, p)[0]; p += 4
    roads, points = [], []
    for _ in range(count):
        pts = struct.unpack_from('<I', payload, p + 8)[0]
        roads.append(payload[p:p + 12]); p += 12
        q = np.frombuffer(payload, '<f4', pts * 7, p).reshape(pts, 7); p += 28 * pts
        points.append((np.float32(0.5) * (q[:, 0:3] + q[:, 3:6])).astype('<f4'))     # (as the game does: parseChunk)
    count = struct.unpack_from('<I', payload, p)[0]; p += 4
    objects = payload[p:p + 32 * count]; p += 32 * count
    return cx, cy, n, head, heights, ground, roads, points, objects, payload[p:]


def join(head, heights, ground, roads, points, objects, water):
    """The payload back: the same but for its ribbons, which are their middle line now (the game sees no difference)."""
    out = [head, heights.astype('<f4').tobytes(), ground, struct.pack('<I', len(roads))]
    for road, pts in zip(roads, points):
        q = np.zeros((len(pts), 7), '<f4')
        q[:, 0:3] = q[:, 3:6] = pts
        out += [road, q.tobytes()]
    return b''.join(out + [struct.pack('<I', len(objects) // 32), objects, water])


def _string(s):
    b = s.encode('utf-8')[:65000]
    return struct.pack('<H', len(b)) + b


def build(head, payloads, map_bytes, ini, rgb):
    """The file's bytes. payloads: every chunk of the map, rows from the south; rgb: the picture, PICTURE_PX a side."""
    missing = sum(1 for p in payloads if p[6] & 1)
    if missing:
        raise Incomplete(missing)
    parts = [split(p) for p in payloads]
    side = round(len(parts) ** 0.5)
    n = parts[0][2]
    if side * side != len(parts) or any((c[0], c[1], c[2]) != (parts[0][0] + k % side, parts[0][1] + k // side, n)
                                        for k, c in enumerate(parts)):
        raise ValueError('the chunks are not a square in order')
    size, roads, points = [], [], []
    for _, _, _, h, _, _, rd, pts, obj, water in parts:
        size.append(struct.pack('<IIIII', len(h), len(rd), sum(len(q) for q in pts), len(obj) // 32, len(water)))
        roads += rd
        points += pts
    line = np.concatenate(points) if points else np.zeros((0, 3), '<f4')
    bits = line.view('<u4')
    step = bits.copy()
    step[1:] -= bits[:-1]
    # the map's heights are the chunks' (worldmap.build_match): found in it, they are left out
    whole = np.vstack([np.hstack([parts[j * side + i][4] for i in range(side)]) for j in range(side)]).astype('<f4').tobytes()
    at = map_bytes.find(whole)
    if at >= 0:
        mapf = struct.pack('<II', at, len(whole) // 4) + map_bytes[:at] + map_bytes[at + len(whole):]
    else:
        mapf = struct.pack('<II', 0, 0) + map_bytes
    pic = np.frombuffer(rgb, np.uint8).reshape(PICTURE_PX, PICTURE_PX, 3)
    d = pic.copy()
    d[:, 1:] -= pic[:, :-1]
    sections = [('HEAD', head), ('SIZE', b''.join(size)), ('CHDR', b''.join(c[3] for c in parts)),
                ('HGTS', _planes(b''.join(_steps(c[4]).astype('<u4').tobytes() for c in parts), 4)),
                ('GRND', b''.join(c[5] for c in parts)), ('ROAD', b''.join(roads)),
                ('LINE', _planes(step.astype('<u4').tobytes(), 12)), ('OBJS', _planes(b''.join(c[8] for c in parts), 32)),
                ('WATR', b''.join(c[9] for c in parts)), ('MAPF', mapf), ('MINI', ini),
                ('PICT', struct.pack('<H', PICTURE_PX) + d.tobytes())]
    body = []
    for name, raw in sections:
        packed = zlib.compress(raw, 9)
        body += [struct.pack('<4sII', name.encode(), len(raw), len(packed)), packed]
    body = b''.join(body)
    return struct.pack('<4sHHI', b'GXAR', VERSION, len(sections), zlib.crc32(body)) + body


def read(data):
    """What build() put in, as the game reads it: a dict of the head's fields, 'payloads', 'map', 'ini', 'picture'."""
    magic, version, count, crc = struct.unpack_from('<4sHHI', data, 0)
    if magic != b'GXAR' or version != VERSION:
        raise ValueError('not an arena of this version')
    if zlib.crc32(data[12:]) != crc:
        raise ValueError('the file is damaged')
    s, sizes, p = {}, {}, 12
    for _ in range(count):
        name, raw, packed = struct.unpack_from('<4sII', data, p); p += 12
        s[name.decode()] = zlib.decompress(data[p:p + packed]); p += packed
        sizes[name.decode()] = (raw, packed)
        if len(s[name.decode()]) != raw:
            raise ValueError(f'{name}: {len(s[name.decode()])} bytes, not {raw}')
    out = dict(sizes=sizes)
    h = s['HEAD']
    out['gen'], out['skirmish'], out['lat'], out['lon'] = struct.unpack_from('<IIdd', h, 0); q = 24
    for key in ('place', 'name'):
        ln = struct.unpack_from('<H', h, q)[0]
        out[key] = h[q + 2:q + 2 + ln].decode('utf-8'); q += 2 + ln
    out['window'], out['cx0'], out['cy0'], out['margin'], k = struct.unpack_from('<HiiBB', h, q); q += 12
    out['starts'] = [struct.unpack_from('<ff', h, q + 8 * i) for i in range(k)]; q += 8 * k
    out['docks'] = [struct.unpack_from('<ff', h, q + 8 * i) for i in range(k)]; q += 8 * k
    ln = struct.unpack_from('<I', h, q)[0]; q += 4
    out['opened'] = h[q:q + ln]
    n = struct.unpack_from('<H', out['opened'], 20)[0]
    cells = n * n
    bits = np.frombuffer(_unplanes(s['HGTS'], 4), '<u4').reshape(-1, n, n)
    line = np.cumsum(np.frombuffer(_unplanes(s['LINE'], 12), '<u4').reshape(-1, 3), axis=0, dtype=np.uint32).astype('<u4').view('<f4')
    objs = _unplanes(s['OBJS'], 32)
    a = dict(CHDR=0, ROAD=0, LINE=0, OBJS=0, WATR=0)
    payloads, grids = [], []
    for c in range(len(bits)):
        hl, nr, npts, no, wl = struct.unpack_from('<IIIII', s['SIZE'], 20 * c)
        roads = [s['ROAD'][a['ROAD'] + 12 * i:a['ROAD'] + 12 * i + 12] for i in range(nr)]; a['ROAD'] += 12 * nr
        points = []
        for r in roads:
            pts = struct.unpack_from('<I', r, 8)[0]
            points.append(line[a['LINE']:a['LINE'] + pts]); a['LINE'] += pts
        grid = _unsteps(bits[c])
        grids.append(grid)
        payloads.append(join(s['CHDR'][a['CHDR']:a['CHDR'] + hl], grid, s['GRND'][c * cells:(c + 1) * cells], roads, points,
                             objs[a['OBJS']:a['OBJS'] + 32 * no], s['WATR'][a['WATR']:a['WATR'] + wl]))
        a['CHDR'] += hl; a['OBJS'] += 32 * no; a['WATR'] += wl
    out['payloads'] = payloads
    at, floats = struct.unpack_from('<II', s['MAPF'], 0)
    rest = s['MAPF'][8:]
    if floats:
        w = out['window'] + 2 * out['margin']
        whole = np.vstack([np.hstack(grids[j * w:(j + 1) * w]) for j in range(w)]).astype('<f4').tobytes()
        rest = rest[:at] + whole + rest[at:]
    out['map'], out['ini'] = rest, s['MINI']
    px = struct.unpack_from('<H', s['PICT'], 0)[0]
    out['px'] = px
    out['picture'] = np.cumsum(np.frombuffer(s['PICT'], np.uint8, px * px * 3, 2).reshape(px, px, 3), axis=1, dtype=np.uint8).tobytes()
    return out


def folder_name(place, window, starts, mpc, chunk_cells, match_key):
    """The map's name: plain letters (it is a file's on every system, and goes to the other players), the size, the
    number of starts, and four letters of its own - two arenas of one town never take each other's place. No dot in it:
    the game's search of the maps passes such a folder by on Windows."""
    first = place.split(',')[0]
    plain = unicodedata.normalize('NFKD', first).encode('ascii', 'ignore').decode()
    plain = ' '.join(''.join(ch if ch.isalnum() or ch == '-' else ' ' for ch in plain).split())[:28].strip(' -')
    metres = round(window * chunk_cells * mpc / 100.0) * 100
    return f'Earth {plain or "arena"} {metres}m {starts}p {zlib.crc32(match_key) & 0xFFFF:04x}'


def nameless(ini):
    """map.ini as an arena keeps it: without the real buildings' names - those are in map.str, which an arena does not have.
    (Their models are not in it either: the server makes them again where the arena is looked round.)"""
    return re.sub(rb'  DisplayName = EARTH:LM_[0-9A-F]+\r?\n', b'', ini)


def pack(session, match, name, lat, lon, opened, map_path, generate=None, log=print, doing=None):
    """The arena of a skirmish.Match as (the map's name, the file's bytes). Incomplete: some map data has not come yet."""
    import chunkgen
    import skirmish
    tell = doing or (lambda text: None)
    w, g = match.side, session.grid
    cx0, cy0 = match.first
    chunks = {}
    for j in range(w):                                      # (the cache holds them all already, nearly always)
        tell(f'gathering the arena: {j * w} of {w * w} parts')
        chunks.update(session.chunks(cx0, cy0 + j, w, 1, generate=generate))
    payloads = [match.patch(cx0 + i, cy0 + j, chunks[(cx0 + i, cy0 + j)]) for j in range(w) for i in range(w)]
    ox, oy = match.origin()
    bases = match.d['bases']
    starts = b''.join(struct.pack('<ff', b['x'] - ox, b['y'] - oy) for b in bases)
    docks = b''.join(struct.pack('<ff', b['dock'][0] - ox, b['dock'][1] - oy) for b in bases)
    tell('packing the arena')
    with open(map_path, 'rb') as f:
        map_bytes = f.read()
    with open(os.path.join(os.path.dirname(map_path), 'map.ini'), 'rb') as f:
        ini = nameless(f.read())
    key = map_bytes + starts + struct.pack('<iiI', match.cx0, match.cy0, chunkgen.GEN_VERSION)
    folder = folder_name(name, match.window, len(bases), g.mpc, g.n, key)
    head = (struct.pack('<IIdd', chunkgen.GEN_VERSION, skirmish.VERSION, lat, lon) + _string(name) + _string(folder)
            + struct.pack('<HiiBB', match.window, match.cx0, match.cy0, skirmish.MARGIN, len(bases)) + starts + docks + struct.pack('<I', len(opened)) + opened)
    data = build(head, payloads, map_bytes, ini, skirmish.preview(match, PICTURE_PX).tobytes())
    log(f'arena packed: "{folder}", {len(payloads)} chunks, {len(data) / 1048576:.1f} MB')
    return folder, data, payloads


def make(root, session, lat, lon, name, window, chunk, starts, opened, generate=None, log=print, doing=None, kept=None,
         share=None):
    """The match of these starts (world units) made as for play, and packed: (the map's name, the file's bytes). opened:
    the function that writes OPENED's body for a match (server.opened)."""
    import skirmish
    import worldmap
    tell = doing or (lambda text: None)
    match = skirmish.prepare(session, lat, lon, window, generate, log, doing, chunk=chunk, starts=starts, kept=kept, share=share)
    if match.g.incomplete:
        raise Incomplete(match.g.incomplete)
    tell('writing the map of the match')
    return pack(session, match, name, lat, lon, opened(match), worldmap.build_match(root, match, log=log, buildings=session.buildings), generate, log, doing)[:2]


def same(a, b):
    """What differs between two payloads of a chunk for the game (its ribbons count by their middle line), '' when nothing."""
    pa, pb = split(a), split(b)
    names = ('cx', 'cy', 'n', 'head', 'heights', 'ground', 'roads', 'points', 'objects', 'water')
    for name, x, y in zip(names, pa, pb):
        if name == 'heights':
            ok = x.tobytes() == y.tobytes()
        elif name == 'points':
            ok = len(x) == len(y) and all(p.tobytes() == q.tobytes() for p, q in zip(x, y))
        else:
            ok = x == y
        if not ok:
            return name
    return ''


def describe(data, log=print):
    d = read(data)
    log(f'"{d["name"]}": {d["place"]} at {d["lat"]:.5f},{d["lon"]:.5f}, {d["window"]} x {d["window"]} chunks from {d["cx0"]},{d["cy0"]} and {d["margin"]} round them, '
        f'{len(d["starts"])} starts, generator {d["gen"]}, {len(data) / 1048576:.2f} MB, the map {len(d["map"]) / 1048576:.1f} MB')
    for k, (raw, packed) in d['sizes'].items():
        log(f'  {k}  {raw / 1024:9.0f} KB -> {packed / 1024:7.0f} KB')
    return d


def check(root, lat, lon, window, players, out, log=print):
    """An arena made, packed, read back and held against what it was made of: every chunk, the map, map.ini."""
    import time
    import prebake
    import server
    import skirmish
    import worldmap
    from world import World
    world, opts = World(root, log), dict(buildings=True, trees=True)
    s = world.open(lat, lon, opts)
    live = prebake.LivePool(root, lat, lon, opts, log)
    try:
        a, starts = skirmish.arena(s, lat, lon, window, live.generate, log, None, None, players, 2)
        if len(starts) < 2 or a.g.incomplete:
            log(f'no arena here: {len(starts)} starts, {a.g.incomplete} chunks incomplete')
            return 1
        m = skirmish.compose(a, starts, log, share=live.share)
        m.surround(s, live.generate)
        path = worldmap.build_match(root, m, log=log, buildings=s.buildings)
        t = time.perf_counter()
        _, data, payloads = pack(s, m, 'Check, Earth', lat, lon, server.opened(s, m, 'Check, Earth', window), path, live.generate, log)
        t1 = time.perf_counter()
    finally:
        live.close()
    d = describe(data, log)
    t2 = time.perf_counter()
    bad = [(k, same(p, q)) for k, (p, q) in enumerate(zip(payloads, d['payloads'])) if same(p, q)]
    with open(path, 'rb') as f:
        whole = f.read()
    with open(os.path.join(os.path.dirname(path), 'map.ini'), 'rb') as f:
        ini = nameless(f.read())
    left_out = struct.unpack_from('<II', zlib.decompress(data[_where(data, 'MAPF'):]), 0)[1]
    fine = not bad and len(payloads) == len(d['payloads']) == m.side ** 2 and whole == d['map'] and ini == d['ini'] and left_out > 0
    log(f'packed in {t1 - t:.1f} s, read back in {t2 - t1:.1f} s; {len(payloads)} chunks, {len(bad)} differ {bad[:5]}; the map '
        f'{"the same" if whole == d["map"] else "DIFFERS"}, map.ini {"the same" if ini == d["ini"] else "DIFFERS"}, '
        f'{left_out} heights of the map taken from the chunks: {"OK" if fine else "FAILED"}')
    broken = bytearray(data)
    broken[len(data) // 2] ^= 1
    try:
        read(bytes(broken))
        log('a damaged file was NOT noticed: FAILED')
        fine = False
    except ValueError as ex:
        log(f'a damaged file is refused: {ex}')
    if out:
        with open(out, 'wb') as f:
            f.write(data)
        log(out)
    return 0 if fine else 1


def _where(data, name):
    """Where a section's packed bytes begin."""
    p = 12
    for _ in range(struct.unpack_from('<H', data, 6)[0]):
        who, _, packed = struct.unpack_from('<4sII', data, p)
        p += 12
        if who.decode() == name:
            return p
        p += packed
    raise KeyError(name)


def main():
    import argparse
    ap = argparse.ArgumentParser(description='An arena in one file: what is in it, or a new one made and checked.')
    ap.add_argument('file', nargs='?')
    ap.add_argument('--check', nargs=2, type=float, metavar=('LAT', 'LON'), help='make an arena here, pack it, read it back')
    ap.add_argument('--window', type=int, default=11)
    ap.add_argument('--players', type=int, default=2)
    ap.add_argument('--out')
    a = ap.parse_args()
    if a.check:
        return check(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), *a.check, a.window, a.players, a.out)
    with open(a.file, 'rb') as f:
        describe(f.read())
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
