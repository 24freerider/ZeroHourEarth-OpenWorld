"""The real buildings from afar (12/12/2026, the owner: these special buildings are to be seen always - zoomed out too, and where
they stand outside the classic playing field).

A real building (landmarks.py, realbuildings.py) is a game object only near the camera, and the zoomed-out view draws no objects
at all. So each gets a second, light body: the same walls and roofs without what a kilometre hides (cornices, crosses), every
material one colour - the mean of its texture - and the windows of a wall one small repeating picture of its kind. The game draws
all of a place's together: a draw a kind of wall, instead of some 1500 (engine GXFarBuildings.cpp).

landmarks.make() writes a building's light body beside its models (ZL<code>F.far); payload() puts a place's together.

The message (zlib over it, the raw size before): <4sHHHHIII> 'GXFB', version, kinds, the pictures' side, buildings, parts,
corners, indices; the pictures (side * side RGBA, 128 = the part's own colour); a building <QddfffI> its object's id, x, y
(absolute world units), the height its foot stands at, how far it reaches, how high, 0; a part <HBB3B3BHIIII> building, 0 the
whole one / 1 the ruin, kind, its colour, its colour burnt, 0, first corner, corners, first index, indices; a corner
<3h3bB2h> x, y, z from the foot (1/8 world unit), normal (127 = 1), 0, u, v (1/64, down); u16 indices into the part's corners.
Parts lie kind by kind. Little-endian throughout.

Plain Python, numpy and Pillow: the same on every platform the server runs on.
"""
import json
import math
import os
import struct
import zlib

import numpy as np
from PIL import Image

import landmarks

VERSION = 1
PIC = 64
GRAIN = 8.0             # steps a world unit
KINDS = ['plain', 'lattice'] + sorted(landmarks.WINDOWED)
SMALL, THIN, TALL = 1.0, 0.8, 8.0       # m2, m, m: what is smaller or thinner goes, but not what is thin and tall (a mast)
CORNER = np.dtype([('p', '<i2', 3), ('n', 'i1', 3), ('o', 'u1'), ('t', '<i2', 2)])
PART = struct.Struct('<HBB3B3BHIIII')
BUILDING = struct.Struct('<QddfffI')
HEAD = struct.Struct('<4sHHHHIII')
_means, _pictures = {}, None


def mean(art, mat, dead):
    """The colour a material has from afar: its texture's mean (of what is not a hole)."""
    key = (mat, dead)
    if key not in _means:
        try:
            with Image.open(os.path.join(art, 'Textures', landmarks.texture_name(mat, dead))) as f:
                im = f.convert('RGBA')
        except OSError:
            im = landmarks.texture(*mat)
            im = (landmarks.burnt(im, zlib.crc32(mat[0].encode())) if dead and mat[0] != 'rubble' else im).convert('RGBA')
        a = np.asarray(im, np.float32)
        solid = a[..., 3:] > 96
        _means[key] = [int(round(float(v))) for v in (a[..., :3] * solid).sum((0, 1)) / max(1.0, float(solid.sum()))]
    return _means[key]


def pictures():
    """A kind of wall's windows, PIC x PIC RGBA: 128 where it is as bright as the wall is on the whole."""
    global _pictures
    if _pictures is None:
        out = [np.full((PIC, PIC, 4), (128, 128, 128, 255), np.uint8)]
        for kind in KINDS[1:]:
            im = landmarks.texture(kind, '#6f8ca0' if kind == 'glass' else '#b8b0a4').convert('RGBA')
            a = np.asarray(im, np.float32)
            solid = a[..., 3:] > 96
            m = (a[..., :3] * solid).sum((0, 1)) / max(1.0, float(solid.sum()))
            rgb = np.where(solid, a[..., :3] / m * 128.0, 128.0).clip(0, 255).astype(np.uint8)
            small = np.asarray(Image.fromarray(rgb).resize((PIC, PIC), Image.BOX))
            alpha = np.asarray(Image.fromarray((solid[..., 0] * 255).astype(np.uint8)).resize((PIC, PIC), Image.BOX))
            out.append(np.dstack([small, alpha]))
        _pictures = b''.join(a.tobytes() for a in out)
    return _pictures


def light(art, model, ruin):
    """A model's light body: [(kind, colour, burnt colour, corners, indices)], a ruin's a little lighter still."""
    small, thin = (6.0, 2.2) if ruin else (SMALL, THIN)
    out = []
    for mat, (verts, tris) in sorted(model.parts.items()):
        if not tris or mat[0] == 'bronze':
            continue
        v, t = np.array(verts, np.float64), np.array(tris, np.int64)
        a, b, c = v[t[:, 0], :3], v[t[:, 1], :3], v[t[:, 2], :3]
        area = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2
        longest = np.maximum(np.maximum(np.linalg.norm(b - a, axis=1), np.linalg.norm(c - b, axis=1)), np.linalg.norm(a - c, axis=1))
        z = np.stack([a[:, 2], b[:, 2], c[:, 2]])
        keep = (area > small) & ((2 * area > thin * longest) | (z.max(0) - z.min(0) > TALL))
        if not ruin and mat[0] != 'plaster':                # (a roof is cut into triangles, slivers too: without them it has cracks)
            keep |= (v[t[:, 0], 5] > .2) & (area > .1)
        keep &= z.max(0) > -.5
        if not keep.any():
            continue
        t = t[keep]
        kind = KINDS.index(mat[0]) if mat[0] in KINDS else 0
        q = np.zeros((len(v), 8), np.int32)
        q[:, :3] = np.round(v[:, :3] * landmarks.UPM * GRAIN).clip(-32767, 32767)
        q[:, 3:6] = np.round(v[:, 3:6] * 127)
        if kind:                                            # whole pictures off, a face at a time: 1/64 steps reach 500 of them
            uv = v[:, 6:8].copy()
            for k in range(2):                              # (Model.face: a face is a fan round its first corner, its corners its own)
                face, low = np.full(len(v), np.inf), np.zeros(len(v))
                np.minimum.at(face, t[:, 0], np.floor(uv[t, k].min(1)))
                for j in range(3):
                    low[t[:, j]] = face[t[:, 0]]
                uv[:, k] -= low
            q[:, 6:8] = np.round(uv * (64, -64)).clip(-32767, 32767)
        q, back = np.unique(q, axis=0, return_inverse=True)
        t = back.reshape(-1)[t]
        for start in range(0, len(t), 20000):               # (a part's corners have 16 bit numbers)
            used, piece = np.unique(t[start:start + 20000], return_inverse=True)
            corners = np.zeros(len(used), CORNER)
            corners['p'], corners['n'], corners['t'] = q[used, :3], q[used, 3:6], q[used, 6:8]
            out.append((kind, mean(art, mat, ruin), mean(art, mat, True), corners, piece.reshape(-1).astype('<u2')))
    return out


def pack(art, whole, heap):
    """The file of one building."""
    parts, blobs = [], []
    for variant, model in enumerate((whole, heap)):
        for kind, colour, dead, corners, index in light(art, model, bool(variant)):
            parts.append([variant, kind, colour, dead, len(corners), len(index)])
            blobs += [corners.tobytes(), index.tobytes()]
    return zlib.compress(json.dumps(dict(v=VERSION, parts=parts)).encode('ascii') + b'\n' + b''.join(blobs), 6)


def unpack(data):
    raw = zlib.decompress(data)
    end = raw.index(b'\n')
    head, p, out = json.loads(raw[:end]), end + 1, []
    if head['v'] != VERSION:
        raise ValueError('a light body of another version')
    for variant, kind, colour, dead, nv, ni in head['parts']:
        corners = np.frombuffer(raw, CORNER, nv, p)
        p += nv * CORNER.itemsize
        out.append((variant, kind, colour, dead, corners, np.frombuffer(raw, '<u2', ni, p)))
        p += ni * 2
    return out


def turned(corners, angle):
    """The corners as the building stands in the world."""
    c, s = math.cos(angle), math.sin(angle)
    out = corners.copy()
    for name, most in (('p', 32767), ('n', 127)):
        x, y = corners[name][:, 0].astype(np.float32), corners[name][:, 1].astype(np.float32)
        out[name][:, 0] = np.round(x * c - y * s).clip(-most, most)
        out[name][:, 1] = np.round(x * s + y * c).clip(-most, most)
    return out


def assemble(root, places, ground):
    """places: [(code, id, x, y, angle)], ground: the height each one's foot stands at -> the message before zlib."""
    art = os.path.join(root, 'game', 'Art', 'W3D')
    buildings, parts = [], []
    for (code, oid, x, y, angle), z in zip(places, ground):
        try:
            with open(os.path.join(art, f'ZL{code}F.far'), 'rb') as f:
                mine = unpack(f.read())
        except (OSError, ValueError, KeyError, zlib.error):
            continue
        reach = high = 0.0
        for variant, kind, colour, dead, corners, index in mine:
            corners = turned(corners, angle)
            if not variant:
                p = corners['p'].astype(np.float32) / GRAIN
                reach, high = max(reach, float(np.hypot(p[:, 0], p[:, 1]).max())), max(high, float(p[:, 2].max()))
            parts.append((kind, len(buildings), variant, colour, dead, corners, index))
        buildings.append(BUILDING.pack(oid, x, y, float(z), reach, high, 0))
    parts.sort(key=lambda p: p[:3])
    heads, nv, ni = [], 0, 0
    for kind, b, variant, colour, dead, corners, index in parts:
        heads.append(PART.pack(b, variant, kind, *colour, *dead, 0, nv, len(corners), ni, len(index)))
        nv, ni = nv + len(corners), ni + len(index)
    return b''.join([HEAD.pack(b'GXFB', VERSION, len(KINDS), PIC, len(buildings), len(parts), nv, ni), pictures(), *buildings, *heads,
                     *(p[5].tobytes() for p in parts), *(p[6].tobytes() for p in parts)])


def payload(session, root, step):
    """R_BUILDINGS: u32 raw size, zlib(the message). step: the cells between the samples of the horizon's finest grid - the
    ground they are seen on."""
    places = [(lm['name'][len('EARTH_LM_'):], (zlib.crc32(lm['name'].encode()) << 8 | 0xFD) & 0xFFFFFFFFFFFFFFFF, lm['x'], lm['y'], lm['angle'])
              for lm in session.gen.landmarks]
    ground = session.far.ground([p[2] for p in places], [p[3] for p in places], step) if places else []
    raw = assemble(root, places, ground)
    return struct.pack('<I', len(raw)) + zlib.compress(raw, 3)
