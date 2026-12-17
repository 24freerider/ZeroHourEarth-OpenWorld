"""Writes the base maps of World Exploration, one per window size:

    gamedata/Maps/WorldExploration/WorldExploration.map            the 7 x 7 window (its old name)
    gamedata/Maps/WorldExploration<N>/WorldExploration<N>.map      every other odd N x N window

The game loads one small map and then replaces its ground with what the world server streams. It holds only what
streaming cannot bring: the size of the window (window_chunks * chunk_cells vertices a side, no border), the palette
of ground textures (in the order of chunkgen.GROUND_CLASSES), lighting, and the players - one human (the explorer)
and the civilians who own the buildings.

Its HeightMapData chunk is version 5 (float samples), which only the open-world engine reads.

    python worldmap.py                 the presets (5, 7, 9, 11, 13); tools/stage-game.ps1 copies gamedata/ into the game
    python worldmap.py --window 15     one size
The world server writes a missing size itself when the game asks for it (ensure()), into gamedata/ and game/.
"""
import argparse
import math
import os
import shutil
import struct
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'generator'))
sys.path.insert(0, HERE)
import mapio                                            # noqa: E402
import chunkgen                                         # noqa: E402
import landmarks                                        # noqa: E402
from world import load_config                           # noqa: E402

MAP_NAME = 'WorldExploration'
HEIGHT_FORMAT_F32 = 2
PRESETS = (5, 7, 9, 11, 13, 25)
_lock = threading.Lock()


CONQUEST_ARMIES = {'A': 'FactionAmerica', 'C': 'FactionChina', 'G': 'FactionGLA'}

# (12/12/2026) A skirmish's armies past the template's own three. The game hangs Data/Scripts/SkirmishScripts.scb on the sides
# called Skirmish<side> that the MAP holds: an AI whose army has none gets no brain and counts as a human player
# (Player::initFromDict) - it never builds, and with a "second human" in the match the debug menu refuses the cheats.
GENERALS = ('AmericaAirForceGeneral', 'AmericaLaserGeneral', 'AmericaSuperWeaponGeneral',
            'ChinaTankGeneral', 'ChinaNukeGeneral', 'ChinaInfantryGeneral',
            'GLADemolitionGeneral', 'GLAToxinGeneral', 'GLAStealthGeneral')


def map_name(window, zombie=False, conquest='', skirmish=False):
    """The zombie run has its own variant (<name><N>Z): the Zombies side, and a map.ini - the Humvee shop and the
    zombie types (worldserver/zombie/) - that changes nothing outside this map. The conquest mode one per army
    (<name><N>CA / CC / CG): the player of that faction and the Enemy side. A skirmish's (<name><N>S) is written for every
    match (build_match)."""
    if skirmish:
        return f'{MAP_NAME}{window}S'
    if conquest:
        return f'{MAP_NAME}{window}C{conquest}'
    if zombie:
        return f'{MAP_NAME}{window}Z'
    return MAP_NAME if window == 7 else f'{MAP_NAME}{window}'


def map_path(root, window, base='gamedata', zombie=False, conquest='', skirmish=False):
    name = map_name(window, zombie, conquest, skirmish)
    return os.path.join(root, base, 'Maps', name, name + '.map')


ZOMBIE_INI = ('humvee_shop.ini', 'zombie_tiers.ini')
# every variant's map.ini (28/11/2026): the nuke from the sky (a superweapon of the player's)
# (04/12/2026: and the bombers and support planes the player flies - bombers.ini)
# (05/12/2026: and the aircraft parked on the airfields' aprons - airfield.ini, chunkgen._airfield_spots)
# (11/12/2026: and the civilian buildings a dozer makes - structures.ini, GXTerrainWork's STRUCTURES row)
# (12/12/2026: the real buildings are the place's own - put_buildings)
COMMON_INI = ('skynuke.ini', 'bombers.ini', 'airfield.ini', 'structures.ini', 'power.ini')     # (17/12/2026) power lines


def ini_sources(zombie=False, conquest=''):
    """The files a variant's map.ini is made of."""
    files = [os.path.join(HERE, fn) for fn in COMMON_INI]
    if zombie and not conquest:
        files += [os.path.join(HERE, 'zombie', fn) for fn in ZOMBIE_INI]
    return files


def map_ini(zombie=False, conquest=''):
    """A variant's map.ini: the nuke from the sky; the zombie variant also the Humvee shop and the zombie types (Zero
    Hour Earth v0.54.1, zombie/LICENSE.txt)."""
    parts = []
    for path in ini_sources(zombie, conquest):
        with open(path, encoding='utf-8') as f:
            parts.append(f.read().replace('\r\n', '\n'))
    return '\n\n'.join(parts).replace('\n', '\r\n').encode('latin1', 'replace')


def dos(text):
    return text.replace('\n', '\r\n').encode('latin1', 'replace')


def _read(path):
    try:
        with open(path, 'rb') as f:
            return f.read()
    except OSError:
        return None


def zombie_map_ini():
    """The zombie variant's map.ini (kept for callers of the old name)."""
    return map_ini(zombie=True)


def height_chunk_v5(w, h, border, z, samples=None):
    """HeightMapData version 5: width, height, border, boundaries, sample count, format, scale, offset, samples (all at
    z, or a h x w array)."""
    n = w * h
    out = struct.pack('<III', w, h, border)
    out += struct.pack('<I', 1) + struct.pack('<II', w - 2 * border, h - 2 * border)
    out += struct.pack('<I', n)
    out += struct.pack('<Iff', HEIGHT_FORMAT_F32, 1.0, 0.0)
    if samples is not None:
        if samples.shape != (h, w):
            raise ValueError(f'the heights are {samples.shape}, the map {h} x {w}')
        return out + samples.astype('<f4').tobytes()
    out += struct.pack(f'<{n}f', *([float(z)] * n))
    return out


def key(m, name, t):
    return (m.sid(name) << 8) | t


def sides_chunk(m, zombie=False, conquest=''):
    """SidesList: the neutral side, the explorer (human, USA) and the civilians, one team each; the zombie run also
    the Zombies (a computer player, GLA, red), enemies of the explorer both ways; the conquest mode the explorer of
    its army and the Enemy (a computer player, red) instead."""
    def side(name, display, faction, human, color=None, enemies=''):
        d = [(key(m, 'playerName', 3), name), (key(m, 'playerIsHuman', 0), 1 if human else 0),
             (key(m, 'playerDisplayName', 4), display.encode('utf-16le')), (key(m, 'playerFaction', 3), faction),
             (key(m, 'playerEnemies', 3), enemies), (key(m, 'playerAllies', 3), '')]
        if color is not None:
            d.append((key(m, 'playerColor', 1), color))
        return d

    sides = [side('', 'Neutral', '', False),
             side('Explorer', 'Explorer', CONQUEST_ARMIES.get(conquest, 'FactionAmerica'), True, -16776961 + 0x0000FF00 * 0,
                  enemies='Enemy' if conquest else 'Zombies' if zombie else ''),
             side('PlyrCivilian', 'Civilians', 'FactionCivilian', False)]
    teams = [[(key(m, 'teamName', 3), 'team'), (key(m, 'teamOwner', 3), ''), (key(m, 'teamIsSingleton', 0), 1)],
             [(key(m, 'teamName', 3), 'teamExplorer'), (key(m, 'teamOwner', 3), 'Explorer'), (key(m, 'teamIsSingleton', 0), 1)],
             [(key(m, 'teamName', 3), 'teamPlyrCivilian'), (key(m, 'teamOwner', 3), 'PlyrCivilian'), (key(m, 'teamIsSingleton', 0), 1)]]
    if conquest:
        sides.append(side('Enemy', 'Enemy', 'FactionGLA', False, -65536, enemies='Explorer'))	# 0xFFFF0000: red
        teams.append([(key(m, 'teamName', 3), 'teamEnemy'), (key(m, 'teamOwner', 3), 'Enemy'),
                      (key(m, 'teamIsSingleton', 0), 1)])
    elif zombie:
        sides.append(side('Zombies', 'Zombies', 'FactionGLA', False, -65536, enemies='Explorer'))	# 0xFFFF0000: red
        teams.append([(key(m, 'teamName', 3), 'teamZombies'), (key(m, 'teamOwner', 3), 'Zombies'),
                      (key(m, 'teamIsSingleton', 0), 1)])
    out = [struct.pack('<I', len(sides))]
    for d in sides:
        out.append(mapio.write_dict(d) + struct.pack('<I', 0))            # no build list
    out.append(struct.pack('<I', len(teams)))
    for d in teams:
        out.append(mapio.write_dict(d))
    # one empty script list per side
    lists = b''.join(mapio._chunk(m, 'ScriptList', 1, b'') for _ in sides)
    out.append(mapio._chunk(m, 'PlayerScriptsList', 1, lists))
    return b''.join(out)


def add_generals(m):
    """The sides of the nine generals added to the template's (the civilians, SkirmishAmerica / China / GLA)."""
    mapio.write_sides(m, [dict(name='Skirmish' + g, display='Skirmish' + g, faction='Faction' + g) for g in GENERALS], {})


def waypoint_links(points):
    """The WaypointsList chunk of these paths: each a list of waypoint ids, linked one after the other."""
    links = [(a, b) for ids in points for a, b in zip(ids[:-1], ids[1:])]
    return struct.pack('<I', len(links)) + b''.join(struct.pack('<II', a, b) for a, b in links)


def match_parts(m, proto, match):
    """(12/12/2026) What a skirmish's map has that the others do not (skirmish.Match): -> (objects, the WaypointsList
    chunk, the PolygonTriggers chunk). The names are the skirmish AI's own: Player_<n>_Start; the attack paths
    Center / Flank / Backdoor<n> towards player n's base; InnerPerimeter<n> and OuterPerimeter<n> round it."""
    ox, oy = match.corner()
    size = match.side * match.g.n * 10.0
    bases = match.d['bases']

    def put(name, x, y, angle, uid, more=()):
        """An object at world x, y; its z is above the ground: 0."""
        props = [(key(m, 'uniqueID', 3), uid), (key(m, 'objectName', 3), uid), (key(m, 'objectInitialHealth', 1), 100),
                 (key(m, 'objectEnabled', 0), 1), (key(m, 'objectIndestructible', 0), 0),
                 (key(m, 'objectUnsellable', 0), 0), (key(m, 'objectPowered', 0), 1),
                 (key(m, 'objectRecruitableAI', 0), 1), (key(m, 'objectTargetable', 0), 0),
                 (key(m, 'originalOwner', 3), 'team')]
        return mapio.MapObject(proto.ver, min(max(x - ox, 20.0), size - 20.0), min(max(y - oy, 20.0), size - 20.0), 0.0,
                               angle % (2 * math.pi), proto.flags, name, props + list(more))

    ids = []

    def waypoint(name, x, y, label=None):
        ids.append(len(ids) + 1)
        more = [(key(m, 'waypointID', 1), ids[-1]), (key(m, 'waypointName', 3), name)]
        if label is not None:
            more += [(key(m, 'waypointPathLabel1', 3), label), (key(m, 'waypointPathBiDirectional', 0), 0)]
        objects.append(put('*Waypoints/Waypoint', x, y, 0.0, name, more))
        return ids[-1]

    objects = []
    waypoint('InitialCameraPosition', bases[0]['x'], bases[0]['y'])
    for i, b in enumerate(bases, 1):
        waypoint(f'Player_{i}_Start', b['x'], b['y'])
    # a path from every other base to each: branches of one label (the AI's units join the nearest point of it), one that
    # meets another going on along it
    paths = []
    for label, ways in sorted(match.d['paths'].items()):
        branch = []
        for w, way in enumerate(ways):
            branch.append([waypoint(f'ZHE_{label}_{w}_{k}', x, y, label) for k, (x, y) in enumerate(way['points'])])
            if way['join'] is not None:
                paths.append(branch[w] + [branch[way['join'][0]][way['join'][1]]])
            else:
                paths.append(branch[w])
    areas = []
    for i, b in enumerate(bases, 1):
        dock, pile = b['dock'], b['pile']
        objects.append(put('SupplyDock', dock[0], dock[1], dock[2], f'ZHE_Supply_{i}'))
        objects.append(put('SupplyPileSmall', pile[0], pile[1], dock[2], f'ZHE_SupplyPile_{i}'))
        for name, r in ((f'InnerPerimeter{i}', 0.55), (f'OuterPerimeter{i}', 1.1)):
            r *= 2 * b['zones'][0][2]                       # of the base's level square
            areas.append((name, b['z'], [(b['x'] - ox + r * math.cos(k * math.pi / 8), b['y'] - oy + r * math.sin(k * math.pi / 8))
                                         for k in range(16)]))
    out = [struct.pack('<I', len(areas))]
    for k, (name, z, poly) in enumerate(areas, 1):
        out.append(mapio._wstr(name) + mapio._wstr('') + struct.pack('<IBBII', k, 0, 0, 0, len(poly)))
        for x, y in poly:
            out.append(struct.pack('<iii', int(min(max(x, 1), size - 1)), int(min(max(y, 1), size - 1)), int(round(z))))
    return objects, waypoint_links(paths), b''.join(out)


def build(root, window=None, chunk_cells=None, log=print, zombie=False, conquest='', match=None, buildings=()):
    """Write the base map of a window x window window into gamedata/ (zombie: the zombie run's variant, with its
    map.ini; match: a skirmish's own, see build_match); returns its path."""
    cfg = load_config(root)
    window = int(window or cfg['window_chunks'])
    if window < 3 or window % 2 == 0:
        raise ValueError(f'the window must be odd and at least 3, not {window}')
    size = (window if match is None else match.side) * int(chunk_cells or cfg['chunk_cells'])
    m = mapio.MapFile.read(os.path.join(HERE, '..', 'generator', 'template.map'))
    tail = mapio.BlendTail.parse(m.blend.tail, m.height.w, m.height.h)
    names = [c[4] for c in tail.classes]
    if names != chunkgen.GROUND_CLASSES[:len(names)]:
        raise SystemExit(f'template.map palette {names} does not start chunkgen.GROUND_CLASSES')
    # the classes past the template's palette (the map generator does the same): 128 px textures, 2 x 2 tiles, or
    # as chunkgen.GROUND_CLASS_TILES says (the snow: 256 px, 4 x 4)
    for extra in chunkgen.GROUND_CLASSES[len(names):]:
        nxt = max(c[0] + c[1] for c in tail.classes)
        side = chunkgen.GROUND_CLASS_TILES.get(extra, 2)
        tail.classes.append((nxt, side * side, side, 0, extra))
    tail.num_bitmap_tiles = max(c[0] + c[1] for c in tail.classes)
    names = [c[4] for c in tail.classes]

    # ground: every cell grass (class 0), no blends, no cliffs
    xs = [x for _ in range(size) for x in range(size)]
    ys = [y for y in range(size) for _ in range(size)]
    cls0 = tail.classes[0]
    tiles = [int(mapio.tile_index(cls0, x, y)) for x, y in zip(xs, ys)]
    zeros = [0] * (size * size)
    tail.cliff_state = bytes(((size + 7) // 8) * size)
    tail.blends, tail.cliffs = [], []
    m.blend = mapio.BlendTile(size, size, tiles, list(zeros), list(zeros), list(zeros), tail.dump())
    # version 7+ of BlendTileData stores the flip state before the tail; the template is version 8
    m.height = None                                    # written by hand below (version 5)

    # objects: only the camera start, in the middle of the window
    proto = next(o for o in m.objects if o.name == '*Waypoints/Waypoint')
    centre = size * 10.0 / 2
    props = []
    for k, v in proto.props:
        nm = next(n for n, i in m.strings if i == k >> 8)
        if nm in ('waypointPathLabel1', 'waypointPathBiDirectional'):
            continue
        if nm == 'waypointName' or nm == 'objectName' or nm == 'uniqueID':
            v = 'InitialCameraPosition'
        if nm == 'waypointID':
            v = 1
        props.append((k, v))
    m.objects = [mapio.MapObject(proto.ver, centre, centre, 0.0, 0.0, proto.flags, proto.name, props)]

    if match is not None:
        # a skirmish: the template's own sides (the civilians, and SkirmishAmerica / China / GLA, which the game's skirmish
        # scripts are hung on) and the nine generals', and the real ground - the game puts the command centres down before
        # the chunks' is laid
        add_generals(m)
        m.objects, links, areas = match_parts(m, proto, match)
        heights = height_chunk_v5(size, size, 0, 0.0, match.heights())
        chunks = {'HeightMapData': heights, 'WaypointsList': links, 'PolygonTriggers': areas}
    else:
        chunks = {'HeightMapData': height_chunk_v5(size, size, 0, chunkgen.ZBASE), 'SidesList': sides_chunk(m, zombie, conquest)}
    for c in m.chunks:
        if c[0] in chunks:
            c[2] = chunks[c[0]]
        if c[0] == 'HeightMapData':
            c[1] = 5
    path = map_path(root, window, zombie=zombie, conquest=conquest, skirmish=match is not None)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    m.write(path)
    with open(os.path.join(os.path.dirname(path), 'map.ini'), 'wb') as f:
        f.write(map_ini(zombie, conquest) + dos(landmarks.objects_ini(buildings)))
    log(f'{path}: {window} x {window} chunks' + ('' if match is None else f' in {match.side} x {match.side}') + f', {size} x {size} vertices, '
        + (f'ground z {chunkgen.ZBASE:.0f}, ' if match is None else f'{len(m.objects)} waypoints and supplies, ') +
        f'{len(names)} ground textures, {os.path.getsize(path) / 1024:.0f} KB')
    return path


def palette_current(path):
    """(11/12/2026) Does the base map hold every ground texture of chunkgen.GROUND_CLASSES, in order? A map made
    before a texture was added (the snow) is made again: a chunk's ground past its palette would not draw."""
    try:
        m = mapio.MapFile.read(path)
        tail = mapio.BlendTail.parse(m.blend.tail, m.height.w, m.height.h)
        return [c[4] for c in tail.classes] == chunkgen.GROUND_CLASSES
    except Exception:
        return False


def ensure(root, window, chunk_cells=None, log=print, zombie=False, conquest=''):
    """The base map of this window exists in gamedata/ and in the staged game/ folder: write / copy what is missing.
    A variant's map.ini is written again whenever it is not what its sources (ini_sources) make. Returns a description of
    what was done, '' when both were there."""
    with _lock:
        done = []
        src = map_path(root, window, zombie=zombie, conquest=conquest)
        ini = os.path.join(os.path.dirname(src), 'map.ini')
        stale = os.path.isfile(src) and (not os.path.isfile(ini) or _read(ini) != map_ini(zombie, conquest) or not palette_current(src))
        if not os.path.isfile(src) or stale:
            build(root, window, chunk_cells, log, zombie, conquest)
            done.append('generated')
        game = os.path.join(root, 'game')
        dst = map_path(root, window, 'game', zombie, conquest)
        dst_ini = os.path.join(os.path.dirname(dst), 'map.ini')
        if os.path.isdir(game) and (not os.path.isfile(dst) or not os.path.isfile(dst_ini) or 'generated' in done):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
            shutil.copyfile(ini, dst_ini)
            done.append(f'copied to {dst}')
        return ', '.join(done)


def put_buildings(root, window, buildings, zombie=False, conquest=''):
    """(12/12/2026) The real buildings of the place that is being opened (landmarks.objects_ini) into the map.ini beside the staged
    map of this window, and their names into its map.str: the map itself is every place's, these two are the place's."""
    with _lock:
        folder = os.path.dirname(map_path(root, window, 'game', zombie, conquest))
        if os.path.isdir(folder):
            for name, data in (('map.ini', map_ini(zombie, conquest) + dos(landmarks.objects_ini(buildings))),
                               ('map.str', dos(landmarks.strings(buildings)))):
                path = os.path.join(folder, name)
                if _read(path) != data:
                    with open(path, 'wb') as f:
                        f.write(data)


def build_match(root, match, log=print, buildings=()):
    """(12/12/2026) The base map of one skirmish (skirmish.Match), written for it into gamedata/ and the staged game/:
    the real ground with the two sites level, the starts, the supplies, the attack paths and the areas of the AI's scripts.
    Named by the arena's size; the map itself is as much bigger as the land round it (skirmish.MARGIN)."""
    with _lock:
        src = build(root, match.window, match.g.n, log, match=match, buildings=buildings)
        with open(os.path.join(os.path.dirname(src), 'map.str'), 'wb') as f:
            f.write(dos(landmarks.strings(buildings)))
        if os.path.isdir(os.path.join(root, 'game')):
            dst = map_path(root, match.window, 'game', skirmish=True)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
            for name in ('map.ini', 'map.str'):
                shutil.copyfile(os.path.join(os.path.dirname(src), name), os.path.join(os.path.dirname(dst), name))
            return dst
        return src


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--window', type=int, default=0, help='one odd window size (default: the presets)')
    ap.add_argument('--zombie', action='store_true', help='the zombie run\'s variant')
    a = ap.parse_args()
    root = os.path.normpath(os.path.join(HERE, '..'))
    for w in ([a.window] if a.window else PRESETS):
        build(root, w, zombie=a.zombie)
