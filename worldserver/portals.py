"""Resolve tile fragments before the road bed is drawn. XY in units, DEM in metres."""
import math
import numpy as np

from overpasses import RAIL, crossings


def resolve(data, terrain, upm):
    """Return real entrances, and restore the lower road of open flyovers."""
    tunnels = [r for r in data.tunnels if len(r.pts) >= 2]
    if not tunnels:
        return []
    bridges = [r for r in data.roads if r.bridge]
    ends = {}
    tol = 1.6 * upm

    def key(p):
        return math.floor(p[0] / tol), math.floor(p[1] / tol)

    for inside, roads in ((True, tunnels), (False, data.roads)):
        for road in roads:
            if road.bridge or len(road.pts) < 2:
                continue
            for line in (road.pts, road.pts[::-1]):
                ends.setdefault(key(line[0]), []).append((inside, road, line))

    def onward(road, line):
        """A continuous tube takes precedence over a street at a tile seam."""
        p, d = line[-1], line[-1] - line[-2]
        ix, iy = key(p)
        best, score = None, (False, .55)
        for x in range(ix-1, ix+2):
            for y in range(iy-1, iy+2):
                for inside, other, q in ends.get((x, y), ()):
                    if other is road or (other.kind in RAIL) != (road.kind in RAIL):
                        continue
                    if other.kind in ('footway', 'pedestrian', 'path', 'path_paved', 'parking_aisle'):
                        continue
                    if np.linalg.norm(q[0] - p) > tol:
                        continue
                    v = q[1] - q[0]
                    dot = float(d @ v) / max(math.hypot(*v) * math.hypot(*d), 1e-6)
                    if dot > .55 and (inside, dot) > score:
                        best, score = (inside, other, q), (inside, dot)
        return best

    mouths, restored = [], set()
    for road in tunnels:
        if road.bridge or id(road) in restored:
            continue
        rail = road.kind in RAIL
        for line in (road.pts, road.pts[::-1]):
            entry = onward(road, line[::-1])
            if entry is None or entry[0]:
                continue
            segments, seen = [line], {id(road)}
            tail = onward(road, line)
            while tail and tail[0] and id(tail[1]) not in seen:
                _, nxt, q = tail
                seen.add(id(nxt))
                segments.append(q[1:])
                tail = onward(nxt, q)
            p = np.concatenate(segments)
            s = np.r_[0., np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))] / upm
            length = s[-1]
            if length < 1:
                continue
            # Use original heights, not the artificial approaches of the flyover.
            dist = np.linspace(0, min(length, 100.), 21)
            sample = np.column_stack([np.interp(dist, s, a) for a in p.T])
            z = terrain(sample)
            cover = z - z[0] - dist * .035
            if length <= 100 and tail and not tail[0] and max(z - np.linspace(z[0], z[-1], len(z))) < 4:
                lo, hi = p.min(axis=0), p.max(axis=0)
                if any(b.bbox[0] <= hi[0] and b.bbox[1] <= hi[1] and b.bbox[2] >= lo[0]
                       and b.bbox[3] >= lo[1] and crossings(p, b.pts) for b in bridges):
                    restored.update(seen)
                    break
            # Require sustained cover into the hill, not a single terrain spike.
            if length < 25 or np.count_nonzero(cover > (5 if rail else 4)) < 4:
                continue
            if not rail and (road.width < 5 * upm or road.kind == 'service'):
                continue
            x, y = p[0]
            if any(r == rail and math.hypot(x-a, y-b) < 2*upm for a, b, _, r, _ in mouths):
                continue
            dx, dy = sample[3] - sample[0]
            mouths.append((float(x), float(y), math.atan2(-dy, -dx), rail, entry[1].rtype))
    data.roads.extend(r for r in tunnels if id(r) in restored)
    return mouths
