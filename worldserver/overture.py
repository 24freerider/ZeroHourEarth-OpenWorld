"""OVERTURE MAPS BUILDINGS (12/12/2026, the owner: "find one place that has the most of them, read it for the location"). One
file for the whole Earth: 2.5 thousand million buildings and 4.5 million building PARTS with their heights, roof shapes,
colours and materials. HANDOFF/LANDMARKS.md.

The file (PMTiles 3, ~180 GB) lies on Overture's public storage; only the pieces of the place asked for are read (HTTP
ranges), once, and kept in the cache for good:
    <cache>/overture/index.json             which release, and where its directories are
    <cache>/overture/dir/<release>/*.bin    its directories (a few KB each)
    <cache>/overture/14/<x>/<y>.mvt.gz      the tiles (z14: ~1.6 km in Europe)
(c) OpenStreetMap contributors, Overture Maps Foundation; Open Database License (ODbL).

    tile(x, y)  -> bytes of the vector tile, b'' = nothing there, None = no answer now
"""
import gzip
import json
import struct
import threading
import time

CATALOG = 'https://stac.overturemaps.org/catalog.json'
FILE = 'https://overturemaps-extras-us-west-2.s3.amazonaws.com/tiles/{release}/buildings.pmtiles'
KNOWN = '2026-11-18.0'          # the release this was written with: tried when the catalogue does not answer
Z = 14
ASK_AGAIN = 30 * 86400.0        # s after which the catalogue is asked for a newer release
HEAD = 16384


def tile_id(z, x, y):
    """PMTiles' number of a tile: all the tiles of the lower zooms, then along the Hilbert curve."""
    base = ((1 << (2 * z)) - 1) // 3
    n, d, s = 1 << z, 0, (1 << z) // 2
    while s > 0:
        rx, ry = 1 if x & s else 0, 1 if y & s else 0
        d += s * s * ((3 * rx) ^ ry)
        if ry == 0:
            if rx == 1:
                x, y = n - 1 - x, n - 1 - y
            x, y = y, x
        s //= 2
    return base + d


def directory(raw):
    """-> [(tile id, run length, length, offset)]; run length 0: a directory of its own."""
    raw = gzip.decompress(raw) if raw[:2] == b'\x1f\x8b' else raw
    i = 0

    def number():
        nonlocal i
        v = shift = 0
        while True:
            c = raw[i]
            i += 1
            v |= (c & 0x7F) << shift
            if c < 0x80:
                return v
            shift += 7
    n = number()
    ids, at = [], 0
    for _ in range(n):
        at += number()
        ids.append(at)
    runs = [number() for _ in range(n)]
    lengths = [number() for _ in range(n)]
    offsets = []
    for k in range(n):
        v = number()
        offsets.append(offsets[-1] + lengths[k - 1] if v == 0 and k else v - 1)
    return list(zip(ids, runs, lengths, offsets))


class Buildings:
    def __init__(self, cache, net, log=print):
        self.cache, self.net, self.log = cache, net, log
        self.lock = threading.Lock()
        self.index = None
        self.dirs = {}
        self.silent = 0.0                       # when it last did not answer

    def _range(self, url, start, length, timeout=25):
        for attempt in range(3):
            status, data = self.net.get(url, timeout=timeout, headers={'Range': f'bytes={start}-{start + length - 1}'})
            if status == 206 and len(data) == length:
                return data
            if status in (403, 404, 416):
                return None
            time.sleep(0.4 * (attempt + 1))
        return None

    def _open(self):
        """The release in use: the one of the last time, a newer one when that is a month old or gone."""
        if self.index is not None:
            return self.index
        kept = None
        try:
            kept = json.loads(self.cache.read('overture', 'index.json') or b'null')
        except ValueError:
            pass
        if kept and time.time() - kept['asked'] < ASK_AGAIN:
            self.index = kept
            return kept
        names = []
        status, data = self.net.get(CATALOG, timeout=15)
        if status == 200:
            try:
                names = sorted((li['href'].rstrip('/').split('/')[-2] for li in json.loads(data)['links'] if li.get('rel') == 'child'),
                               reverse=True)
            except (ValueError, KeyError, IndexError):
                pass
        for release in names + [KNOWN]:
            url = FILE.format(release=release)
            head = self._range(url, 0, HEAD)
            if head is None or head[:7] != b'PMTiles' or head[7] != 3:
                continue
            root, root_n, _, _, leaf, _, tiles, _ = struct.unpack_from('<8Q', head, 8)
            self.index = dict(release=release, url=url, leaf=leaf, tiles=tiles, asked=time.time())
            self.cache.write(head[root:root + root_n], 'overture', 'dir', release, 'root.bin')
            self.cache.write(json.dumps(self.index).encode(), 'overture', 'index.json')
            self.log(f'overture: the buildings of release {release}')
            return self.index
        if kept:                                # (nobody answered: the old one may still do)
            self.index = kept
        return self.index

    def _dir(self, ix, name, start, length):
        if name in self.dirs:
            return self.dirs[name]
        raw = self.cache.read('overture', 'dir', ix['release'], name)
        if raw is None and length:
            raw = self._range(ix['url'], start, length)
            if raw is not None:
                self.cache.write(raw, 'overture', 'dir', ix['release'], name)
        if raw is None:
            return None
        self.dirs[name] = directory(raw)
        return self.dirs[name]

    def _find(self, ix, tid):
        """-> (offset, length) of a tile, (0, 0) = it has none, None = no answer."""
        d = self._dir(ix, 'root.bin', 0, 0)
        for _ in range(4):
            if d is None:
                return None
            lo, hi = 0, len(d) - 1
            while lo < hi:                      # the last one that begins at or before it
                mid = (lo + hi + 1) // 2
                lo, hi = (mid, hi) if d[mid][0] <= tid else (lo, mid - 1)
            if not d or d[lo][0] > tid:
                return 0, 0
            first, run, length, offset = d[lo]
            if run:
                return (ix['tiles'] + offset, length) if tid < first + run else (0, 0)
            d = self._dir(ix, f'{offset}.bin', ix['leaf'] + offset, length)
        return None

    def tile(self, x, y):
        name = ('overture', Z, x, f'{y}.mvt.gz')
        data = self.cache.read(*name)
        if data is None:
            if time.time() - self.silent < 60.0:
                return None
            with self.lock:
                ix = self._open()
                at = self._find(ix, tile_id(Z, x, y)) if ix else None
            if at is None:
                self.silent = time.time()
                self.log('overture: no answer')
                return None
            data = self._range(ix['url'], *at, timeout=40) if at[1] else b''
            if data is None:
                return None
            self.cache.write(data, *name)
        return gzip.decompress(data) if data[:2] == b'\x1f\x8b' else data
