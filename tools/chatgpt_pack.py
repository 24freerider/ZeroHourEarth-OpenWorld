"""A small zip of the sources one task needs, for an assistant that cannot open the project's folder (ChatGPT in the browser):
python tools/chatgpt_pack.py -> dist/chatgpt/mosty.zip (the bridges, HANDOFF/BRIDGES.md)

The sources as they are on the disk, with what is not committed yet. No game data, no maps, no caches, no settings. A file with
an e-mail address of a private mailbox or the name of this computer's user in it is left out and named."""
import getpass
import glob
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEVICE, GAME = 'engine/Core/GameEngineDevice', 'engine/GeneralsMD/Code/GameEngine'
FILES = [
    'AGENTS.md', 'HANDOFF/BRIDGES.md', 'HANDOFF/ARCHITECTURE.md', 'HANDOFF/LANDMARKS.md', 'HANDOFF/WORKFLOW.md',
    'worldserver/*.py', 'worldserver/*.ini', 'worldserver/landmarks.json', 'worldserver/requirements.txt', 'generator/*.py',
    'tools/build-engine.ps1', 'tools/stage-game.ps1', 'tools/gametest.py', 'tools/dev/bridgecheck.py',
    DEVICE + '/CMakeLists.txt',
    DEVICE + '/Include/W3DDevice/GameClient/GXFar*.h', DEVICE + '/Source/W3DDevice/GameClient/GXFar*.cpp',
    DEVICE + '/Include/W3DDevice/GameClient/GXHorizon.h', DEVICE + '/Source/W3DDevice/GameClient/GXHorizon.cpp',
    DEVICE + '/Source/W3DDevice/GameClient/GXWorldStream.cpp', GAME + '/Include/GameClient/GXWorldStream.h',
    DEVICE + '/Include/W3DDevice/GameClient/BaseHeightMap.h', DEVICE + '/Source/W3DDevice/GameClient/BaseHeightMap.cpp',
    'engine/GeneralsMD/Code/GameEngineDevice/Include/W3DDevice/GameClient/W3DBridgeBuffer.h',
    'engine/GeneralsMD/Code/GameEngineDevice/Source/W3DDevice/GameClient/W3DBridgeBuffer.cpp',
    GAME + '/Include/GameLogic/TerrainLogic.h', GAME + '/Source/GameLogic/Map/TerrainLogic.cpp',
    GAME + '/Include/GameLogic/Module/Bridge*.h', GAME + '/Source/GameLogic/Object/Behavior/Bridge*.cpp',
    'engine/Core/GameEngine/Include/Common/GameType.h', 'engine/Core/GameEngine/Include/GameLogic/AIPathfind.h',
    'engine/Core/GameEngine/Source/GameLogic/AI/AIPathfind.cpp',
]
PRIVATE = re.compile(rb'[\w.+-]+@(?:gmail|outlook|hotmail|yahoo|azet|zoznam|centrum|post)\.\w+' +
                     (rb'|\b' + re.escape(getpass.getuser().encode('utf-8')) + rb'\b' if len(getpass.getuser()) > 3 else b''), re.I)


def main():
    out = os.path.join(ROOT, 'dist', 'chatgpt', 'mosty.zip')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    total, kept, left, missing = 0, 0, [], []
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for pattern in FILES:
            found = sorted(glob.glob(os.path.join(ROOT, pattern)))
            if not found:
                missing.append(pattern)
            for path in found:
                name = os.path.relpath(path, ROOT).replace('\\', '/')
                with open(path, 'rb') as f:
                    data = f.read()
                hit = PRIVATE.search(data)
                if hit:
                    left.append(name)
                    continue
                z.writestr(name, data)
                total, kept = total + len(data), kept + 1
    print(f'{out}: {kept} files, {total / 1e6:.1f} MB, zipped {os.path.getsize(out) / 1e6:.2f} MB')
    if left:
        print('left out, private data in them:', ', '.join(left))
    if missing:
        print('NOT FOUND:', ', '.join(missing))
    return 1 if missing or left else 0


if __name__ == '__main__':
    sys.exit(main())
