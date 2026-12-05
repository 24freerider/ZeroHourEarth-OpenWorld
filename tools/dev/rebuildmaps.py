"""Rebuild every World Exploration base map in gamedata/Maps (a new ground class) and copy it to game/Maps."""
import os, re, shutil, sys
root = os.path.abspath(sys.argv[1])
sys.path.insert(0, os.path.join(root, 'worldserver'))
import worldmap  # noqa: E402

maps = os.path.join(root, 'gamedata', 'Maps')
for name in sorted(os.listdir(maps)):
    # (04/12/2026: the conquest / FrontLine variants too - "C" and the army, A / C / G: they kept an old map.ini)
    m = re.fullmatch(r'WorldExploration(\d*)(Z?)(?:C([ACG]))?', name)
    if not m:
        continue
    window = int(m.group(1)) if m.group(1) else 7
    zombie = m.group(2) == 'Z'
    conquest = m.group(3) or ''
    src = worldmap.build(root, window, log=lambda s: None, zombie=zombie, conquest=conquest)
    dst = worldmap.map_path(root, window, 'game', zombie, conquest)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(src, dst)
    # every variant has a map.ini now (the nuke from the sky; the zombie one the Humvee shop too)
    shutil.copyfile(os.path.join(os.path.dirname(src), 'map.ini'), os.path.join(os.path.dirname(dst), 'map.ini'))
    print(name, 'rebuilt and copied')
