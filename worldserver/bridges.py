"""BRG1 (protocol 20). Links refer to the unchanged road array, including in
chunks that only hold a piece of a bridge. Only the midpoint owns the body.
Coordinates are in game units, XY relative to the owning chunk, Z absolute.
"""
import hashlib
import math
import struct

import numpy as np

HEAD = struct.Struct('<4sII')         # tag, links, bodies
LINK = struct.Struct('<IQ')           # road index, bridge id
BODY = struct.Struct('<QffII')        # id, width, units/metre, style, samples
POINT = struct.Struct('<ffffI')       # x, y, deck, foundation, support
ROAD, FOOT, RAIL, SNP, MOTORWAY, RAMP, OVERPASS = range(7)
NONE, PIER, ABUTMENT = range(3)


def pylon_part(b, feet, angle, upm):
    """Reject narrow tower footprints alongside the inclined legs only."""
    if b.area > 230 * upm**2 or 0 < b.height_m < 35:
        return False
    c, s = math.cos(angle), math.sin(angle)
    for i, (x, y) in enumerate(feet):
        sign = -1 if i % 2 else 1
        dx, dy = (b.cx - x) / upm, (b.cy - y) / upm
        along, side = dx*c + dy*s, (-dx*s + dy*c)*sign
        # 13 m back and 12.8 m inwards at the top, as in landmarks.ufo.
        if -19 <= along <= 6 and -6 <= side <= 18 and abs(along + side) < 9:
            return True
    return False


def join_snp(grid, runs, recipe):
    """Keep the deck continuous through the pylon even when its covered
    portion is a gap in the elevated road layer. Only pair aligned ends of
    the same carriageway on opposite sides of the feet, never a quay or ramp.
    """
    a, b = (np.array(grid.to_units(*q)) for q in recipe['axis'])
    axis = (b - a) / np.linalg.norm(b - a)
    normal = np.array([-axis[1], axis[0]])
    centre = a + recipe['feet'] * grid.upm * axis
    south, north = [], []
    for i, (p, members) in enumerate(runs):
        r = members[0]
        if r.link or r.kind not in ('primary', 'secondary', 'trunk', 'motorway'):
            continue
        for end, inner in ((0, 1), (-1, -2)):
            delta = (p[end] - centre) / grid.upm
            x, y = delta @ axis, delta @ normal
            if abs(x) > 42 or abs(y) > 13:
                continue
            d = p[inner] - p[end]
            dot = d @ axis / max(np.linalg.norm(d), 1.e-6)
            if x <= 3 and dot < -.94:
                south.append((i, end, x, y))
            if x >= -3 and dot > .94:
                north.append((i, end, x, y))
    pairs = []
    for i, ei, x, y in south:
        for j, ej, u, v in north:
            if i != j and 0 < u-x <= 55 and abs(y-v) < 3 and abs(y-v) < .3*(u-x):
                pairs.append((abs(y-v), u-x, i, ei, j, ej))
    paired = set()
    result = []
    for _, _, i, ei, j, ej in sorted(pairs):
        if i in paired or j in paired:
            continue
        p, first = runs[i]
        q, last = runs[j]
        result.append((np.vstack((p if ei else p[::-1], q[::-1] if ej else q)), first + last))
        paired.update((i, j))
    return result + [run for i, run in enumerate(runs) if i not in paired]


def on_snp(grid, p, snp_axis):
    a, b = (np.array(grid.to_units(*q)) for q in snp_axis)
    axis = (b - a) / np.linalg.norm(b - a)
    along = (p - a) @ axis / grid.upm
    across = (p - a) @ np.array([-axis[1], axis[0]]) / grid.upm
    inside = along[(abs(across) < 14) & (along > 0) & (along < 300)]
    return len(inside) > 1 and np.ptp(inside) > 70


def describe(grid, spec, kind, lowroads, snp_axis, style_hint=ROAD):
    """Run once per deck, before clipping. Use the same axis as landmarks.ufo."""
    p, width, u = spec['pts'], spec['width'], grid.upm
    ends = sorted(tuple(round(float(v) * 1e6) for v in grid.from_units(*q)) for q in (p[0], p[-1]))
    style = RAIL if kind in ('rail', 'rail_side') else FOOT if width < 4 * u else style_hint
    key = struct.pack('<iiiiB', *ends[0], *ends[1], style)
    # _bridges samples at equal distances, including both ends.
    mid = (p[(len(p) - 1) // 2] + p[len(p) // 2]) * .5
    if style >= MOTORWAY:
        # Two ramps can connect the same pair of junctions along different curves.
        key += struct.pack('<ii', *(round(float(v) * 1e6) for v in grid.from_units(*mid)))
    spec['bid'] = int.from_bytes(hashlib.blake2b(key, digest_size=8).digest(), 'little') or 1
    spec['owner'] = grid.chunk_origin(*grid.chunk_of(*mid))
    a, b = (np.array(grid.to_units(*q)) for q in snp_axis)
    axis = (b - a) / np.linalg.norm(b - a)
    along = (p - a) @ axis / u
    across = (p - a) @ np.array([-axis[1], axis[0]]) / u
    if style in (ROAD, MOTORWAY, OVERPASS) and np.count_nonzero((abs(across) < 14) & (along > 0) & (along < 300)) * 5 > 70 * u:
        style = SNP
    spec['style'] = style
    # Conservative radius around a pier cap. Check even oblique roads and rail
    # lines that run alongside the deck, not just centreline intersections.
    s = np.r_[0., np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    spacing = {FOOT: 32, RAMP: 30, MOTORWAY: 40, OVERPASS: 36}.get(style, 48) * u
    spans = max(1, int(np.ceil(s[-1] / spacing)))
    support = np.zeros(len(p), dtype='<u4')
    support[[0, -1]] = ABUTMENT
    spec['support'] = support
    if spans == 1:
        return
    safe = (s > 9 * u) & (s < s[-1] - 9 * u)
    if style == SNP:
        # Leave the cable-supported river crossing clear. The landmark owns
        # the pylon and stays. Only the landward approaches get ordinary piers.
        safe &= (along < -22) | (along > np.linalg.norm(b - a) / u)
    lo, hi = p.min(axis=0), p.max(axis=0)
    for r in lowroads:
        gap = width * .44 + r.width * .5 + 2 * u
        if (r.bbox[2] < lo[0] - gap or r.bbox[0] > hi[0] + gap or
                r.bbox[3] < lo[1] - gap or r.bbox[1] > hi[1] + gap):
            continue
        for start, end in zip(r.pts, r.pts[1:]):
            d = end - start
            t = np.clip((p - start) @ d / max(float(d @ d), 1e-8), 0, 1)
            delta = p - start - t[:, None] * d
            safe &= (delta * delta).sum(axis=1) > gap * gap
    for at in np.linspace(0, s[-1], spans + 1)[1:-1]:
        candidates = np.flatnonzero(safe & (abs(s - at) <= .32 * s[-1] / spans))
        if len(candidates):
            support[candidates[np.argmin(abs(s[candidates] - at))]] = PIER


def section(region, ox, oy, links):
    out = []
    for b in getattr(region, 'bridge_specs', ()):
        p, u = b['pts'], region.grid.upm
        if b.get('stone'):
            continue                                           # (the game's stone bridge: corridors.py)
        if b.get('shared'):
            # (13/12/2026, corridors.py) the same deck from every region: in each chunk it crosses, so it is there
            # whichever of them the game has (it keeps one of an id)
            size = region.grid.chunk_units
            lo, hi = p.min(axis=0) - b['width'], p.max(axis=0) + b['width']
            if hi[0] < ox or hi[1] < oy or lo[0] > ox + size or lo[1] > oy + size:
                continue
        elif b['owner'] != (ox, oy):
            continue
        points = np.empty((len(p), 5), dtype='<f4')
        points[:, :2] = p - (ox, oy)
        points[:, 2] = region.gen.z_of(b['z'])
        points[:, 3] = region.gen.z_of(b['floor']) if b.get('shared') else region._z_at(*p.T) - u
        points.view('<u4')[:, 4] = b['support']
        out.append(BODY.pack(b['bid'], b['width'], u, b['style'], len(p)) + points.tobytes())
    return HEAD.pack(b'BRG1', len(links), len(out)) + b''.join(LINK.pack(*q) for q in links) + b''.join(out)


def parse(payload, pos, roads):
    if pos == len(payload):
        return [], pos
    tag, links, count = HEAD.unpack_from(payload, pos)
    if tag != b'BRG1':
        raise ValueError('unknown section after HSE1')
    pos += HEAD.size
    for _ in range(links):
        i, bid = LINK.unpack_from(payload, pos)
        if i >= len(roads) or not roads[i]['flags'] & 1 or 'bridge_id' in roads[i] or not bid:
            raise ValueError('invalid bridge link')
        roads[i]['bridge_id'] = bid
        pos += LINK.size
    out = []
    for _ in range(count):
        bid, width, upm, style, n = BODY.unpack_from(payload, pos)
        pos += BODY.size
        if not bid or not 2 <= n <= 100000 or not 0 < width < 10000 or not 0 < upm < 1000 or style > OVERPASS:
            raise ValueError('invalid bridge body')
        points = np.frombuffer(payload, '<f4', n * 5, pos).reshape(n, 5)
        flags = points.view('<u4')[:, 4]
        support = flags & 3
        if not np.isfinite(points[:, :4]).all() or np.any(support > ABUTMENT) or np.any(flags > 15):
            raise ValueError('invalid bridge sample')
        out.append(dict(id=bid, width=width, upm=upm, style=style, pts=points[:, :4], support=support, openings=flags >> 2))
        pos += n * POINT.size
    if pos != len(payload):
        raise ValueError('trailing bytes after BRG1')
    return out, pos
