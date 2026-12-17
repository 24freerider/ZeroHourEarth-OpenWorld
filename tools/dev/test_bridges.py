"""Offline bridge tests. No world session, map data, downloads or game."""
import struct
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'worldserver'))
import arenapack
import bridges
import chunkgen
import corridors
import houses
import landmarks
import portals
import worlddata
from worldgrid import WorldGrid


def region(custom=True):
    grid = WorldGrid(48.15, 17.1)
    gen = SimpleNamespace(grid=grid, landmarks=[], data=SimpleNamespace(),
                          opt=dict(buildings=False, trees=False, bridge_models=custom),
                          z_of=lambda z: (z - 100.) * grid.upm + 64.)
    r = chunkgen._Region(gen, -64, -64, 385, 193)
    r.H = np.full((r.rh, r.rw), 105.)
    r.E0 = r.H.copy()
    r.cls = np.zeros_like(r.H, dtype=np.uint8)
    r.water_mask = np.zeros_like(r.H, dtype=bool)
    r.stream_mask = r.water_mask.copy()
    r.data = SimpleNamespace(bridges=[])
    r.complete, r.pitch_mask, r.prop_masks, r.water_rects = True, None, {}, {}
    r.roads = [worlddata.Road('primary', np.array([[80., 300.], [1820., 300.]]), True, grid.upm),
               worlddata.Road('rail', np.array([[950., 50.], [950., 600.]]), False, grid.upm)]
    r._bridges()
    return r


def whole(r, ground=lambda x, y: np.full(np.shape(x), 105.)):
    """The map and the elevation corridors.py reads, round the region's roads: one tile that has them all."""
    grid = r.grid
    r.gen.data = SimpleNamespace(_tile_range=lambda *box: [(0, 0)], tile=lambda *k: SimpleNamespace(
        ok=True, roads=r.roads, water=[], waterlines=[]))
    r.gen.dem = SimpleNamespace(sample=lambda lat, lon, z: np.asarray(ground(*grid.to_units(lat, lon)), float))
    r.gen.demz = 0
    r.gen.corridors = corridors.Corridors(r.gen)


def snp(reverse=False):
    r = region()
    grid = r.grid
    axis = landmarks.RECIPES['UFO']['axis']
    a, b = [np.array(grid.to_units(*q)) for q in axis]
    p = np.linspace(a, b, 393)
    spec = dict(pts=p[::-1] if reverse else p, z=np.linspace(111., 114., len(p)), width=28 * grid.upm)
    bridges.describe(grid, spec, 'primary', [], axis)
    r.bridge_specs = [spec]
    return bridges.section(r, *spec['owner'], [(0, spec['bid'])])


def way(kind, points, *, bridge=True, link=False, layer=None):
    return worlddata.Road(kind, np.asarray(points, float), bridge, 4, link, layer)


def interchange(roads, legacy=False):
    r = region()
    r.gen.opt['overpasses'] = not legacy
    r.H[:] = 105.
    r.roads = roads
    r._bridges()
    return r


class TestRoadProfiles(unittest.TestCase):
    def profile(self, roads):
        r = region()
        r.gen.opt.update(overpasses=True, road_profiles=True)
        r.roads = roads
        r.H[:] = 105.
        whole(r)
        r._bridges()
        return r

    def test_long_viaduct_is_the_same_from_every_region(self):
        valley = lambda x, y: 160. - .01 * x - 40. * np.clip(np.minimum(x - 200., 11800. - x) / 400., 0., 1.) + 3. * np.sin(x / 90.)
        ways = [way('motorway', [(x, y), (x + 2400, y)], layer=l) for y in (300, 360) for x, l in ((0, 1), (2400, 2), (4800, None), (7200, 1), (9600, 1))]
        ways += [way('residential', [(5000, 0), (5000, 900)], bridge=False)]
        got = {}
        for gi in (-64, 500, 1000):
            r = region()
            r.gi0, r.x0, r.x1 = gi, gi * 10., (gi + r.rw - 1) * 10.
            r.gen.opt.update(overpasses=True, road_profiles=True)
            # as _Region.gather: only the ways that reach into it (the map has them all)
            r.roads = ways
            whole(r, valley)
            r.gen.data.tile = lambda *k: SimpleNamespace(ok=True, roads=ways, water=[], waterlines=[])
            r.roads = [w for w in ways if w.bbox[2] > r.x0 and w.bbox[0] < r.x1]
            r.H = valley(*np.meshgrid(r.x0 + np.arange(r.rw) * 10., r.y0 + np.arange(r.rh) * 10.))
            r._bridges()
            got[gi] = {s['bid']: s for s in r.bridge_specs}
        first = got[-64]
        self.assertEqual(set(first), set(got[500]))
        self.assertEqual(set(first), set(got[1000]))
        for bid, s in first.items():
            for g in got.values():
                np.testing.assert_array_equal(s['pts'], g[bid]['pts'])
                np.testing.assert_array_equal(s['z'], g[bid]['z'])
        for y in (300, 360):
            row = sorted((s for s in first.values() if abs(s['pts'][0, 1] - y) < 1), key=lambda s: s['pts'][0, 0])
            self.assertGreater(len(row), 3)
            for a, b in zip(row, row[1:]):
                np.testing.assert_array_equal(a['pts'][-1], b['pts'][0])
                self.assertEqual(a['z'][-1], b['z'][0])
            z = np.concatenate([s['z'] for s in row])
            self.assertLess(np.abs(np.diff(z)).max() / (corridors.STEP / 4), .051)
        # both ways of the motorway at one height
        ends = [s['z'][0] for s in first.values() if s['pts'][0, 0] < 1]
        self.assertAlmostEqual(*ends)

    def test_cobbled_bridge_is_the_games_stone_one(self):
        road = lambda kind: [way(kind, [(0, 300), (200, 300)], bridge=False), way(kind, [(200, 300), (900, 300)]),
                             way(kind, [(900, 300), (1800, 300)], bridge=False), way('residential', [(550, 0), (550, 900)], bridge=False)]
        for kind, stone in (('street_cobble', True), ('primary', False)):
            c = chunkgen.parse(self.profile(road(kind)).payload(0, 0))
            deck, = [q for q in c['roads'] if q['flags'] & 1]
            self.assertEqual(deck['type'] == 'EuropeanBridge', stone)
            self.assertEqual(len(c['bridges']), 0 if stone else 1)

    def test_deck_clears_what_it_crosses(self):
        r = self.profile([way('primary', [(0, 300), (200, 300)], bridge=False), way('primary', [(200, 300), (900, 300)]),
                          way('primary', [(900, 300), (1800, 300)], bridge=False),
                          way('rail', [(550, 0), (550, 900)], bridge=False)])
        s, = r.bridge_specs
        k = np.argmin(abs(s['pts'][:, 0] - 550))
        self.assertGreaterEqual(s['z'][k], 105 + corridors.CLEAR_RAIL - .1)
        for i in (0, -1):
            self.assertAlmostEqual(float(r._z_at(*s['pts'][i])), r.gen.z_of(s['z'][i]), delta=.3 * r.grid.upm)

    def test_divided_urban_road_and_real_join(self):
        roads = []
        for y in (257, 307):
            roads.extend([way('primary', [(10, y), (303, y)], bridge=False),
                          way('primary', [(303, y), (893, y)]),
                          way('primary', [(893, y), (1200, y)], bridge=False)])
        roads.append(way('residential', [(550, 50), (550, 480)], bridge=False))
        r = self.profile(roads)
        r.data.bridges = [worlddata.Area('bridge', [np.array([[280, 220], [900, 220], [900, 350], [280, 350]])])]
        r._bridges()
        self.assertEqual(len(r.bridge_specs), 2)
        self.assertEqual(sorted(s['pts'][0, 1] for s in r.bridge_specs), [257, 307])
        for spec in r.bridge_specs:
            self.assertAlmostEqual(spec['width'] - 1.04 * r.grid.upm, 32.0)
            for i in (0, -1):
                self.assertAlmostEqual(float(r._z_at(*spec['pts'][i])), r.gen.z_of(spec['z'][i]), delta=.3*r.grid.upm)
        decks = [s for s in chunkgen.parse(r.payload(0, 0))['roads'] if s['flags'] & 1]
        self.assertEqual([s['flags'] for s in decks], [5, 5])

    def test_short_span_sent_as_ordinary_road(self):
        for length in (14, 62):
            r = self.profile([way('secondary', [(100, 310), (100+length, 310)])])
            lines = chunkgen.parse(r.payload(0, 0))['roads']
            self.assertEqual([(s['type'], s['flags']) for s in lines], [('TwoLaneDarkDotted', 0)])

    def test_pylon_both_feet_only(self):
        r = region()
        r.landmarks = [dict(feet=((0., 0.), (0., 144.)), angle=0., bbox=(0., 0., 0., 144.),
                            found=False, rings=[], L=30., W=20., x=0., y=0.)]
        def part(x, y, height=95):
            return SimpleNamespace(cx=x, cy=y, height_m=height, area=640)
        self.assertTrue(r._in_landmark(part(-21, 20)))
        self.assertTrue(r._in_landmark(part(-21, 124)))
        self.assertFalse(r._in_landmark(part(-21, 124, 9)))
        self.assertFalse(r._in_landmark(part(-200, 124)))

    def test_snp_gap_between_paired_roads(self):
        recipe = landmarks.RECIPES['UFO']
        grid = WorldGrid(*recipe['axis'][0])
        a, b = (np.array(grid.to_units(*q)) for q in recipe['axis'])
        axis = (b-a) / np.linalg.norm(b-a)
        side = np.array([-axis[1], axis[0]])
        def fragment(x, end, y):
            line = a + grid.upm * (np.array([[x], [end]]) * axis + y * side)
            return way('primary', line)
        roads = [fragment(-110, -28, 5), fragment(320, 3, 5),
                 fragment(-28, -110, -5), fragment(3, 320, -5)]
        runs = bridges.join_snp(grid, [(r.pts, [r]) for r in roads], recipe)
        self.assertEqual(len(runs), 2)
        for line, members in runs:
            self.assertEqual(len(members), 2)
            self.assertAlmostEqual(np.ptp(line @ side), 0)
        r = region()
        r.grid = r.gen.grid = grid
        r.gen.opt.update(overpasses=True, road_profiles=True)
        r.roads = roads
        r.H[:] = 105.
        whole(r)
        r._bridges()
        self.assertEqual(len(r.bridge_specs), 1)
        deck = r.bridge_specs[0]
        self.assertEqual(deck['style'], bridges.SNP)
        self.assertAlmostEqual(deck['width'], 28 * grid.upm)
        self.assertLess(np.abs(deck['pts'] @ side).max(), .01)

    def test_halls_and_confirmed_residential_use(self):
        r = region()
        r.data.pois, r.context, r.air = [], {}, []
        b = worlddata.Building(np.array([[0, 0], [400, 0], [400, 200], [0, 200]], float), 10)
        self.assertEqual(r._classify(b, 400, 200), 'industrial')
        def facade(use, cls='apt'):
            record = houses.body(b, (200, 100, 400, 200, 0), cls, 1, 0, 0, 0, 4, 'eu', 1, None,
                                 known_as=(use, 0, '', ''))
            return houses.HOUSE.unpack_from(record)[4]
        self.assertEqual(facade(''), houses.METAL)
        self.assertEqual(facade('works'), houses.METAL)
        self.assertEqual(facade('trade'), houses.MALL)
        self.assertEqual(facade('', 'shop'), houses.MALL)
        self.assertEqual(facade('flats'), houses.PANEL)
        self.assertFalse(houses.hall_shape(2100, 140, 15, 11))

    def bore(self, y=250, kind='primary'):
        def segment(x, end):
            return way(kind, [(x, y), (end, y)], bridge=False)
        return SimpleNamespace(roads=[segment(0, 100), segment(500, 600)],
                               tunnels=[segment(100, 270), segment(500, 270)])

    @staticmethod
    def hill(p):
        return np.maximum(0., 18. - np.abs(p[:, 0] - 300.) * .09)

    def test_slope_and_tube_seams(self):
        data = self.bore()
        other = self.bore(294)
        data.tunnels.extend(other.tunnels)
        data.roads.extend(other.roads)
        mouths = portals.resolve(data, self.hill, 4)
        self.assertCountEqual([m[:2] for m in mouths], [(100, 250), (500, 250), (100, 294), (500, 294)])
        self.assertTrue(all(not m[3] for m in mouths))
        r = self.profile([])
        r.spots, r.mouths, r.context, r.gen.props = [], mouths, {}, {}
        r.wet = r.water_mask
        r._tunnel_portals()
        objects = r._chunk_props(0, 0, 64, lambda s: s)
        self.assertEqual([(o[0], o[7]) for o in objects], [('GXRoadPortal', 31.5)] * 4)
        self.assertEqual(len(portals.resolve(self.bore(kind='rail'), self.hill, 4)), 2)

    def test_no_portals_on_open_crossings(self):
        data = self.bore()
        data.roads.append(way('motorway', [(315, 0), (315, 600)]))
        self.assertFalse(portals.resolve(data, lambda p: np.zeros(len(p)), 4))
        self.assertEqual(len(data.roads), 5)  # two underpass fragments are visible
        data = self.bore()
        data.roads = [way('primary', [(100, 200), (100, 250)], bridge=False)]
        self.assertFalse(portals.resolve(data, self.hill, 4))
        data.roads = [way('primary', [(0, 250), (100, 250)])]
        self.assertFalse(portals.resolve(data, self.hill, 4))
        self.assertFalse(worlddata.active_tag('no'))


class TestInterchange(unittest.TestCase):
    def test_map_attributes_survive_projection(self):
        tile = SimpleNamespace(z=14, raw=lambda x, y: b'fixture')
        data = worlddata.WorldData(WorldGrid(48.15, 17.1), tile, None)
        roads = [(2, [[(30, 70), (350, 70)]], dict(kind='motorway', bridge=True, layer='2', link=True)),
                 (2, [[(50, 25), (50, 150)]], dict(kind='trunk', bridge=True, layer='1'))]
        with patch.object(worlddata, 'has_aero', return_value=False), patch.object(
                worlddata.mvt, 'decode', return_value={'streets': (4096, roads)}):
            decoded = data._decode(8970, 5680).roads
        self.assertEqual([(r.kind, r.link, r.layer) for r in decoded], [('motorway', True, 2), ('trunk', False, 1)])

    def test_exit_at_interior_vertex(self):
        main = way('motorway', [(40, 260), (920, 260), (1800, 260)])
        ramp = way('motorway', [(920, 260), (1100, 310), (1400, 420)], link=True)
        route = way('residential', [(780, 20), (780, 550)], bridge=False)
        r = interchange([ramp, route, main])
        self.assertEqual(len(r.bridge_specs), 2)
        main, ramp = sorted(r.bridge_specs, key=lambda b: b['link'])
        self.assertAlmostEqual(ramp['z'][0], main['z'][len(main['z']) // 2], places=3)
        self.assertEqual(ramp['support'][0] & 3, 0)
        bodies = chunkgen.parse(r.payload(1, 0))['bridges']
        self.assertEqual(len(bodies), 2)
        for b in bodies:
            self.assertTrue(b['openings'].any())
            self.assertTrue((b['openings'] == 0).any())

    def test_split_pair_and_ramp(self):
        roads = [way('motorway', [(40, 260), (1400, 260)]),
                 way('motorway', [(1400, 312), (40, 312)]),
                 way('motorway', [(40, 365), (1000, 365), (1200, 460)], link=True)]
        r = interchange(roads)
        self.assertEqual(len(r.bridge_specs), 3)
        self.assertEqual(len({s['bid'] for s in r.bridge_specs}), 3)
        self.assertCountEqual([s['style'] for s in r.bridge_specs], [bridges.MOTORWAY, bridges.MOTORWAY, bridges.RAMP])
        self.assertEqual(len(interchange(roads, True).bridge_specs), 1)

    def test_short_overpass_across_internal_vertex(self):
        r = interchange([way('secondary', [(260, 300), (300, 300), (340, 300)]),
                         way('rail', [(300, 50), (300, 300), (300, 570)], bridge=False)])
        self.assertEqual(len(r.bridge_specs), 1)
        b = r.bridge_specs[0]
        self.assertEqual(b['style'], bridges.OVERPASS)
        self.assertGreaterEqual(b['z'][8] - 105., 7.5)
        self.assertFalse(r.culvert_ways)

    def test_explicit_layers(self):
        roads = [way('motorway', [(64, 300), (1216, 300)], layer='1'),
                 way('trunk', [(640, -200), (640, 800)], layer='2', link=True)]
        for order in (roads, roads[::-1]):
            r = interchange(order)
            bottom, top = r.bridge_specs
            self.assertEqual(top['style'], bridges.RAMP)
            self.assertGreaterEqual(max(top['z']) - max(bottom['z']), 7.)
            piers = top['pts'][top['support'] == bridges.PIER]
            self.assertGreater(len(piers), 0)
            self.assertTrue(np.all(abs(piers[:, 1] - 300) > bottom['width'] / 2 + 8))

    def test_inferred_from_approach(self):
        r = region()
        r.gen.opt['overpasses'] = True
        r.roads = [way('trunk', [(200, 300), (1400, 300)]),
                   way('motorway', [(640, 20), (640, 580)]),
                   way('trunk', [(100, 300), (200, 300)], bridge=False),
                   way('trunk', [(1400, 300), (1500, 300)], bridge=False)]
        r.H[:] = 105.
        for x in (100, 1500):
            r.H[int(r.fy(300)), int(r.fx(x))] = 103.
        r._bridges()
        low, high = r.bridge_specs
        self.assertEqual(high['kind'], 'trunk')
        self.assertGreaterEqual(max(high['z']) - max(low['z']), 7.)

    def test_fork_and_collinear(self):
        import overpasses
        a = np.array([[10., 50.], [400., 50.]])
        self.assertFalse(overpasses.crossings(a, np.array([[400., 50.], [610., 140.]])))
        self.assertFalse(overpasses.crossings(a, a[::-1]))
        self.assertEqual(len(overpasses.crossings(a, np.array([[0., 20.], [410., 80.]]))), 1)

    def test_wire_styles(self):
        for kind, link, expected in [('motorway', False, bridges.MOTORWAY), ('trunk', True, bridges.RAMP),
                                     ('primary', False, bridges.OVERPASS)]:
            roads = [way(kind, [(80, 300), (1820, 300)], link=link),
                     way('residential', [(950, 10), (950, 600)], bridge=False)]
            r = interchange(roads)
            b = chunkgen.parse(r.payload(1, 0))['bridges'][0]
            self.assertEqual(b['style'], expected)
            self.assertEqual(interchange(roads, True).bridge_specs[0]['style'], bridges.ROAD)


class TestBridges(unittest.TestCase):
    def test_chunks(self):
        r = region()
        chunks = [chunkgen.parse(r.payload(i, 0)) for i in range(3)]
        self.assertEqual([len(c['bridges']) for c in chunks], [0, 1, 0])
        b = chunks[1]['bridges'][0]
        self.assertEqual([road['bridge_id'] for c in chunks for road in c['roads'] if road['flags'] & 1], [b['id']] * 3)
        self.assertEqual(b['pts'][0, 0], 80 - 640)
        self.assertEqual(b['pts'][-1, 0], 1820 - 640)
        np.testing.assert_allclose(b['pts'][:, 2], r.gen.z_of(r.bridge_specs[0]['z']), atol=.001)
        piers = b['pts'][b['support'] == bridges.PIER]
        self.assertGreater(len(piers), 0)
        self.assertTrue(np.all(abs(piers[:, 0] + 640 - 950) > 24))
        self.assertEqual(list(b['support'][[0, -1]]), [2, 2])

    def test_snp(self):
        def read(payload):
            bodies, end = bridges.parse(payload, 0, [dict(flags=1)])
            self.assertEqual(end, len(payload))
            return bodies[0]
        b = read(snp())
        self.assertEqual(b['style'], bridges.SNP)
        self.assertEqual(b['id'], read(snp(True))['id'])
        self.assertFalse(np.any(b['support'] == bridges.PIER))

    def test_old_and_arena(self):
        for custom in (False, True):
            payload = region(custom).payload(1, 0)
            parts = arenapack.split(payload)
            after = arenapack.join(*parts[3:])
            self.assertEqual(arenapack.split(after)[-1], parts[-1])
            parsed = chunkgen.parse(after)
            self.assertEqual(len(parsed['bridges']), int(custom))
            self.assertEqual(parsed['size'], len(after))
            self.assertEqual(b'BRG1' in payload, custom)

    def test_empty_and_legacy_sections(self):
        r = region()
        r.roads, r.bridge_specs = [], []
        payload = r.payload(0, 0)
        for data in (payload, payload[:-bridges.HEAD.size], payload[:-bridges.HEAD.size - 8]):
            parsed = chunkgen.parse(data)
            self.assertEqual(parsed['bridges'], [])
            self.assertEqual(parsed['houses'], [])
            self.assertEqual(parsed['size'], len(data))

    def test_footbridge_and_rail(self):
        r = region()
        for kind, style in [('footway', bridges.FOOT), ('rail', bridges.RAIL)]:
            r.roads[0] = worlddata.Road(kind, r.roads[0].pts, True, r.grid.upm)
            r._bridges()
            body = chunkgen.parse(r.payload(1, 0))['bridges'][0]
            self.assertEqual(body['style'], style)
            self.assertAlmostEqual(body['width'], r.roads[0].width, places=4)

    def test_houses_before_bridge(self):
        h = houses.HOUSE.pack(1, 50., 30., 3, 0, houses.SOLID, 2, 1, 2, 3, 4, 5, 6, 3)
        prefix = struct.pack('<4sI', b'HSE1', 1) + h + struct.pack('<6h3BBff', 0, 0, 8, 0, 0, 8, 0, 1, 2, 1, 4., 5.)
        payload = prefix + snp()
        found, pos = houses.parse_section(payload, 0)
        self.assertEqual(found[0]['boxes'], [[4., 5.]])
        self.assertEqual(pos, len(prefix))
        self.assertEqual(bridges.parse(payload, pos, [dict(flags=1)])[1], len(payload))

    def test_invalid(self):
        data = snp()
        for bad in (data[:-1], data + b'!', data[:36] + struct.pack('<f', np.nan) + data[40:]):
            with self.assertRaises((ValueError, struct.error)):
                bridges.parse(bad, 0, [dict(flags=1)])
        with self.assertRaises(ValueError):
            bridges.parse(data, 0, [dict(flags=0)])


if __name__ == '__main__':
    unittest.main()
