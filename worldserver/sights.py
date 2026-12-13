"""THE SIGHTS (13/12/2026, the owner: "orientation by the famous buildings - a click and I am there"): the named real buildings round
the session's anchor and the famous places (famous.py) within reach of a flight of the camera, for the names in the view from above.

R_SIGHTS: u16 n, then n times f64 x, y (world units from the grid's anchor), f32 z (the ground), f32 height (units), u8 rank, string name.
The highest rank first."""
import re
import struct
import unicodedata

import famous

REACH_M = 18000.0       # a flight's length at most (the game's pocket is 25 km west and south of the window)
SAME_M = 400.0
MOST = 60


def words(name):
    plain = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode().lower()
    return {w[:5] for w in re.findall(r'[a-z0-9]{3,}', plain)}


def collect(s):
    """[[x, y, height in metres, rank, name]] of a session."""
    by_code = {'EARTH_LM_' + str(b.get('code')): b for b in s.buildings}
    out, seen = [], set()
    for lm in s.gen.landmarks:
        b = by_code.get(lm['name'])
        name = ((b or {}).get('name') or '').strip()
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        out.append([float(lm['x']), float(lm['y']), float(b['box'][2]), min(90.0, float(b.get('value') or 60.0)), name])
    for place in famous.PLACES:
        x, y = s.grid.to_units(place[1], place[2])
        if max(abs(x), abs(y)) > REACH_M * s.grid.upm:
            continue
        near = [o for o in out if (o[0] - x) ** 2 + (o[1] - y) ** 2 < (SAME_M * s.grid.upm) ** 2]
        if near:
            want = words(place[0])              # (Spis Castle, not a palace in it)
            best = max(near, key=lambda o: (len(want & words(o[4])), o[3]))
            best[3] += 100.0
        else:
            out.append([float(x), float(y), 30.0, 100.0, place[0].split(' - ')[-1].split(',')[0]])
    out.sort(key=lambda o: -o[3])
    return out[:MOST]


def payload(s, step):
    found = collect(s)
    ground = s.far.ground([o[0] for o in found], [o[1] for o in found], step) if found else []
    out = [struct.pack('<H', len(found))]
    for (x, y, high, rank, name), z in zip(found, ground):
        raw = name.encode('utf-8')
        while len(raw) > 60:
            name = name[:-1]
            raw = name.rstrip().encode('utf-8') + b'...'
        out.append(struct.pack('<ddffBH', x, y, float(z), high * s.grid.upm, int(max(0, min(255, rank))), len(raw)) + raw)
    return b''.join(out)
