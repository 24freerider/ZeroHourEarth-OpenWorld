"""Protocol 21: separate carriageways, ramps and the order of stacked decks.
All XY distances below are in grid units. Heights are metres, like _Region.H.
"""
from types import SimpleNamespace

import numpy as np

FAST = ('motorway', 'trunk')
RAIL = ('rail', 'rail_side')


def compatible(a, b):
    """Do not weld a ramp to the through route at a fork or a level change."""
    return (a.link == b.link and (a.kind in RAIL) == (b.kind in RAIL)
            and (a.layer is None or b.layer is None or a.layer == b.layer))


def separate(a, b):
    """A motorway pair has independent axes even when the median is narrow."""
    return (not compatible(a, b) or a.link or b.link or a.kind in FAST or b.kind in FAST)


def crossings(p, q):
    """Include internal shared vertices and oblique flyovers. An endpoint
    shared by two roads is a junction. Collinear overlaps are not crossings.
    """
    starts = q[:-1]
    d = np.diff(q, axis=0)
    lengths = np.linalg.norm(d, axis=1)
    lo, hi = np.minimum(starts, q[1:]), np.maximum(starts, q[1:])
    # Cut the candidate list once before testing the segments in detail.
    left, right = lo.min(axis=0), hi.max(axis=0)
    hits = []
    candidates = ((np.maximum(p[:-1], p[1:]) >= left) & (np.minimum(p[:-1], p[1:]) <= right)).all(axis=1)
    for i in np.flatnonzero(candidates):
        a, v = p[i], p[i+1] - p[i]
        den = v[0] * d[:, 1] - v[1] * d[:, 0]
        ok = abs(den) > .05 * np.hypot(*v) * lengths
        if not ok.any():
            continue
        delta = starts - a
        den = np.where(ok, den, 1.)
        t = (delta[:, 0] * d[:, 1] - delta[:, 1] * d[:, 0]) / den
        u = (delta[:, 0] * v[1] - delta[:, 1] * v[0]) / den
        for k in np.flatnonzero(ok & (t >= -1e-7) & (t <= 1.0000001) & (u >= -1e-7) & (u <= 1.0000001)):
            x = a + t[k] * v
            if (min(np.linalg.norm(x - p[e]) for e in (0, -1)) < 4 and
                    min(np.linalg.norm(x - q[e]) for e in (0, -1)) < 4):
                continue
            if not any(np.linalg.norm(x - hit) < 1 for hit in hits):
                hits.append(x)
    return hits


def _approach(p, roads, ground, upm):
    """Project the grade of the best aligned connecting road towards each end."""
    scores = []
    for tip, inner in ((p[0], p[1]), (p[-1], p[-2])):
        outward = tip - inner
        outward = outward / max(np.linalg.norm(outward), 1.e-6)
        height = ground(tip)
        best, grade = .65, 0.
        for r in roads.get(tuple(np.rint(tip / upm)), ()):
            q = r.pts
            if np.linalg.norm(q[-1] - tip) < np.linalg.norm(q[0] - tip):
                q = q[::-1]
            dist = np.linalg.norm(q - tip, axis=1)
            k = int(np.argmax(dist >= 25 * upm)) if dist.max() >= 25 * upm else len(q) - 1
            if dist[k] < 4 * upm:
                continue
            direction = (q[k] - tip) / dist[k]
            score = direction @ outward
            if score <= best:
                continue
            best = score
            reach = min(25., dist[k] / upm)
            grade = np.clip((height - ground(tip + direction * reach * upm)) / reach, -.08, .08)
        scores.append(height + grade * 25)
    return sum(scores) * .5


def order(decks, lowroads, ground, upm):
    """Build the lower deck first. Explicit layers outrank approach height.
    Ties are deterministic even if the input roads arrive in a different order.
    """
    doors = {}
    for road in lowroads:
        for tip in (road.pts[0], road.pts[-1]):
            doors.setdefault(tuple(np.rint(tip / upm)), []).append(road)
    def score(deck):
        p, members, width = deck
        layer = next((r.layer for r in members if r.layer is not None), 1)
        ends = sorted((tuple(p[0]), tuple(p[-1])))
        return layer, _approach(p, doors, ground, upm), int(members[0].link), width, ends
    return sorted(decks, key=score)


def junctions(decks, upm):
    """A ramp endpoint coinciding with a vertex on a through road is a fork.
    Record it for both decks before sorting out vertical crossings.
    """
    ramps = {}
    for line, members, _ in decks:
        if members[0].link:
            for end in (0, -1):
                ramps.setdefault(tuple(np.rint(line[end] / upm)), []).append((line, members[0], end))
    joins = {}
    if not ramps:
        return joins
    for line, members, _ in decks:
        main = members[0]
        if main.link or main.kind not in FAST + ('primary', 'secondary', 'tertiary'):
            continue
        for i, point in enumerate(line):
            for ramp, road, end in ramps.get(tuple(np.rint(point / upm)), ()):
                if main.layer is not None and road.layer is not None and main.layer != road.layer:
                    continue
                if np.linalg.norm(point - ramp[end]) > upm:
                    continue
                joins.setdefault(id(ramp), []).append((end, id(line), point))
                tip = 0 if i == 0 else -1 if i == len(line)-1 else None
                joins.setdefault(id(line), []).append((tip, id(ramp), point))
    return joins


def connect(specs, joins, upm):
    """Match the two profiles at an exit and leave an opening in both barriers.
    Bits 2 and 3 of the BRG1 support word mark the left and right openings.
    """
    by_line = {id(s['line']): s for s in specs}
    for ramp in specs:
        if not ramp['link']:
            continue
        for end, through, tip in joins.get(id(ramp['line']), ()):
            main = by_line.get(through)
            if main is None:
                continue
            p, q = ramp['pts'], main['pts']
            j = int(np.argmin(np.sum((q - tip)**2, axis=1)))
            run = np.r_[0., np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
            run = abs(run - run[end])
            delta = main['z'][j] - ramp['z'][end]
            blend = min(run.max(), max(20., abs(delta) / .04) * upm)
            ramp['z'] += delta * np.maximum(0., 1 - run / max(blend, 1.e-6))
            ramp['support'][end] = 0
            if j in (0, len(q)-1):
                main['support'][j] = 0
            # Only the edges inside the other ribbon have their barriers removed.
            reach = 10 * (ramp['width'] + main['width'])
            for a, b in ((ramp, main), (main, ramp)):
                axis = a['pts']
                k = np.flatnonzero(np.sum((axis - tip)**2, axis=1) < reach**2)
                other = b['pts'][np.sum((b['pts'] - tip)**2, axis=1) < reach**2]
                if not len(other):
                    continue
                v = np.gradient(axis, axis=0)[k]
                norm = np.column_stack((-v[:, 1], v[:, 0])) / np.maximum(np.linalg.norm(v, axis=1)[:, None], 1.e-6)
                for sign, flag in ((1, 4), (-1, 8)):
                    edge = axis[k] + sign * .5 * a['width'] * norm
                    for start in range(0, len(k), 64):
                        dist = np.sum((edge[start:start+64, None] - other)**2, axis=2)
                        mask = dist.min(axis=1) < (.5 * b['width'] + .25 * upm)**2
                        a['support'][k[start:start+64][mask]] |= flag


def lower_decks(pts, built, joins, upm):
    """Treat already profiled, intersecting decks as obstacles, never as terrain."""
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    result = []
    for spec in built:
        bounds = spec['bounds']
        if bounds[0] > hi[0] or bounds[1] > hi[1] or bounds[2] < lo[0] or bounds[3] < lo[1]:
            continue
        # A shared end at a fork is not a grade separation.
        hits = crossings(pts, spec['line'])
        for _, other, tip in joins.get(id(pts), ()):
            if other == id(spec['line']):
                hits = [x for x in hits if np.linalg.norm(x - tip) > 2 * upm]
        if not hits:
            continue
        result.append(SimpleNamespace(pts=spec['line'], width=spec['width'], spec=spec, hits=hits,
                                      kind=spec['kind'], bbox=bounds))
    return result


def raise_above(need, xs, ys, ss, k, road, width, clearance, upm):
    """Hold the clearance across the actual width, also at oblique crossings."""
    p = road.spec['pts']
    j = int(np.argmin((p[:, 0] - xs[k])**2 + (p[:, 1] - ys[k])**2))
    a, b = max(0, k-1), min(len(xs)-1, k+1)
    t = np.array([xs[b] - xs[a], ys[b] - ys[a]])
    v = p[min(j+1, len(p)-1)] - p[max(0, j-1)]
    sine = abs(t[0]*v[1] - t[1]*v[0]) / max(np.linalg.norm(t)*np.linalg.norm(v), 1e-6)
    reach = (.5 * (road.width + width) + upm) / max(.05, sine)
    nearby = np.sum((p - p[j])**2, axis=1) <= reach**2
    keep = abs(ss - ss[k]) <= reach
    need[keep] = np.maximum(need[keep], np.max(road.spec['z'][nearby]) + clearance)
