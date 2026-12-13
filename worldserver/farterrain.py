"""THE HORIZON: the land far around the streamed window, coarse - heights and what covers the ground - for the game to
draw past the window's edge (protocol 4: M_FARTERRAIN 9 -> R_FARTERRAIN 107, server.py).

A grid of n x n samples `step` terrain cells apart (64 cells = one chunk = 160 m), centred on the south-west corner of
chunk (ccx, ccy) of the session's grid: sample (i, j) is vertex (ccx * N + (i - h) * step, ccy * N + (j - h) * step),
h = (n - 1) // 2, so its world units are the chunks' own and the game places it without any projection of its own.

    heights  world z (the chunks' own conversion, ChunkGenerator.z_of) - the elevation model at a zoom whose pixels are
             about half a step, so a sample is an average of the land around it, not one rock
    cover    ESA WorldCover 2021 classes (10 trees, 20 shrubs, 30 grass, 40 crops, 50 built up, 60 bare, 70 snow,
             80 water, 90 wetland, 95 mangroves, 100 moss, 0 no data / sea, 255 not known yet), read from the files'
             overviews: 75-300 m pixels, a handful of small pieces for tens of kilometres

Nothing here waits on the game; one grid takes a second or so once the pieces are on disk (cache/far keeps finished
grids, so a place opened again - or offline - has its horizon at once)."""
import math
import struct
import time
import zlib

import numpy as np

FAR_VERSION = 2                 # bump when a grid for the same request comes out different (invalidates cache/far)
                                # 2: the step is in terrain cells, not chunks
MAX_SAMPLES = 257               # a side
WAIT_COVER = 25.0               # s a request waits for land-cover pieces still on their way, then goes incomplete
WORLDCOVER_PIXEL_M = 9.26       # level 0 pixel (1/12000 degree of latitude)


class FarTerrain:
    def __init__(self, session):
        self.s = session
        self.world = session.world
        self.log = session.log

    def _cache_parts(self, ccx, ccy, step, n):
        g = self.s.grid
        return ('far', g.key, f'v{FAR_VERSION}_e{int(self.s.elev0)}', f's{step}_n{n}_{ccx}_{ccy}.bin')

    def build(self, ccx, ccy, step, n):
        """(heights float32 n*n rows south to north, cover uint8 n*n, complete). Complete grids are kept on disk."""
        n = max(3, min(MAX_SAMPLES, int(n)))
        step = max(1, int(step))
        parts = self._cache_parts(ccx, ccy, step, n)
        raw = self.world.cache.read(*parts)
        if raw is not None:
            try:
                data = zlib.decompress(raw)
                if len(data) == n * n * 5:
                    return (np.frombuffer(data[:n * n * 4], np.float32).copy(),
                            np.frombuffer(data[n * n * 4:], np.uint8).copy(), True)
            except zlib.error:
                pass
        t0 = time.perf_counter()
        g = self.s.grid
        h = (n - 1) // 2
        cell_units = g.chunk_units / g.n
        k = (np.arange(n) - h) * step * cell_units
        x = (ccx * g.chunk_units + k)[None, :].repeat(n, 0)
        y = (ccy * g.chunk_units + k)[:, None].repeat(n, 1)
        lat, lon = g.from_units(x.ravel(), y.ravel())
        step_m = step * cell_units / g.upm
        dem = self.world.dem
        z = dem.zoom_for(g.lat0, step_m * 0.5)
        # Dem.sample takes at most 400 tiles a call: rows of the grid at a time keep it well under on any zoom
        elev = np.empty(n * n, np.float32)
        rows = max(1, n // 4)
        for r0 in range(0, n, rows):
            a, b = r0 * n, min(n, r0 + rows) * n
            elev[a:b] = dem.sample(lat[a:b], lon[a:b], z)
        heights = self.s.gen.z_of(elev).astype(np.float32)
        # land cover: the overview whose pixels are about half a step (level 3 = 75 m for 160 m, 5 = 300 m for 640 m)
        level = int(max(0, min(6, math.floor(math.log2(max(step_m * 0.5, WORLDCOVER_PIXEL_M) / WORLDCOVER_PIXEL_M)))))
        lc = self.world.landcover
        unknown = lc.UNKNOWN
        cover, missing = lc.sample(lat, lon, level, unknown=unknown)
        waited = time.perf_counter()
        while missing and not self.world.net.offline and time.perf_counter() - waited < WAIT_COVER:
            time.sleep(0.5)
            cover, missing = lc.sample(lat, lon, level, unknown=unknown)
        complete = not missing
        if complete:
            self.world.cache.write(zlib.compress(heights.tobytes() + cover.tobytes(), 6), *parts)
        self.log(f'horizon {n}x{n} every {step} cell(s) ({step_m:.0f} m) around chunk {ccx},{ccy}: DEM z{z}, land cover level {level}, '
                 f'{1000 * (time.perf_counter() - t0):.0f} ms{"" if complete else " (land cover incomplete)"}')
        return heights, cover, complete

    def ground(self, xs, ys, step):
        """The height of the grids of this step at these world units, as the game draws them: two triangles a cell, the diagonal from
        its south-west corner (their samples lie on one lattice, whatever chunk a grid is round)."""
        g = self.s.grid
        size = max(1, int(step)) * g.chunk_units / g.n
        x, y = np.asarray(xs, np.float64) / size, np.asarray(ys, np.float64) / size
        i, j = np.floor(x), np.floor(y)
        fx, fy = x - i, y - j
        lat, lon = g.from_units(np.concatenate([i, i + 1, i, i + 1]) * size, np.concatenate([j, j, j + 1, j + 1]) * size)
        dem = self.world.dem
        z = dem.zoom_for(g.lat0, size / g.upm * 0.5)
        elev = np.concatenate([dem.sample(lat[k:k + 200], lon[k:k + 200], z) for k in range(0, len(lat), 200)])
        a, b, c, d = np.asarray(self.s.gen.z_of(elev), np.float64).reshape(4, -1)
        return np.where(fx >= fy, a + fx * (b - a) + fy * (d - b), a + fy * (c - a) + fx * (d - c))

    def payload(self, ccx, ccy, step, n):
        """R_FARTERRAIN: i32 ccx, i32 ccy, u16 step, u16 n, u8 complete, u32 raw size, zlib(f32 heights[n*n],
        u8 cover[n*n])."""
        heights, cover, complete = self.build(ccx, ccy, step, n)
        n = int(round(math.sqrt(len(cover))))
        raw = heights.tobytes() + cover.tobytes()
        return struct.pack('<iiHHBI', ccx, ccy, step, n, 1 if complete else 0, len(raw)) + zlib.compress(raw, 6)
