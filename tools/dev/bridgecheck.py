"""The bridges the world server makes round a place, with no game: python -X utf8 tools/dev/bridgecheck.py <lat> <lon> [chunks a side, 7]

A line a bridge (chunkgen._bridges' bridge_specs): its middle, length, width, the deck over the ground at its ends and at most,
its Roads.ini bridge; then how many pieces of them the chunks carry."""
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.join(ROOT, 'worldserver'), os.path.join(ROOT, 'generator')]


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    import chunkgen
    from world import World
    lat, lon = float(sys.argv[1]), float(sys.argv[2])
    side = int(sys.argv[3]) if len(sys.argv) > 3 else 7
    specs = []
    owner = next(c for c in vars(chunkgen).values() if isinstance(c, type) and '_bridges' in vars(c))
    plain = owner._bridges

    def kept(self):
        plain(self)
        specs.extend((s, self.H.copy(), self) for s in self.bridge_specs)

    owner._bridges = kept
    s = World(ROOT, lambda *a: None).open(lat, lon, dict(buildings=True, trees=True, solid=True,
                                                        bridge_models=True, overpasses=True, road_profiles=True))
    upm = s.grid.upm
    size = s.grid.chunk_units
    x, y = s.grid.to_units(lat, lon)
    made = s.gen.generate(int(x // size) - side // 2, int(y // size) - side // 2, side, side)
    for b, ground, region in sorted(specs, key=lambda q: -len(q[0]['pts'])):
        p, z = b['pts'], b['z']
        under = chunkgen.bilinear(ground, region.fx(p[:, 0]), region.fy(p[:, 1]))
        over = z - under                                    # (the region's heights are metres, its x and y world units)
        la, lo = s.grid.from_units(*p[len(p) // 2])
        print(f"{la:.5f} {lo:.5f}  {np.hypot(*np.diff(p, axis=0).T).sum() / upm:6.0f} m long {b['width'] / upm:5.1f} m wide  "
              f"over the ground {over[0]:.1f} / {over.max():.1f} / {over[-1]:.1f} m  {b['rtype']} {b['tmpl'] or ''} "
              f"BRG1 {b['bid']} style {b['style']} piers {np.count_nonzero((b['support'] & 3) == 1)}")
    pieces = sum(int(r['flags']) & chunkgen.ROAD_FLAG_BRIDGE for c in made.values() for r in chunkgen.parse(c)['roads'])
    print(f'{len(specs)} bridges, {pieces} pieces in {len(made)} chunks (GEN_VERSION {chunkgen.GEN_VERSION})', flush=True)
    os._exit(0)                                             # (the server's background threads)


if __name__ == '__main__':
    main()
