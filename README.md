# Zero Hour Earth – Open World

An open world for **Command & Conquer Generals Zero Hour**, running on the
[Generals Vanguard](https://github.com/wh1ter0se69/GeneralsVanguard) engine (formerly GeneralsX).

Pick any place on Earth in **WORLD EXPLORATION** in the main menu. The game streams it around you as you drive:
real terrain, roads, bridges, rivers, buildings, trees and town props, built from elevation data and
OpenStreetMap, with satellite imagery on the far horizon. The world scrolls, so the map never ends.

Game modes:
- **Exploration**: drive or fly anywhere. Each place is built the first time you visit it.
- **Zombie survival**: a Humvee with a shop and a horde coming out of the houses.
- **Conquest** and **Front Line**: battles on real terrain.

There is also a nuke with a real crater and a mushroom cloud.

> **Platform:** the installer and launchers are for **Windows 10/11 (64-bit)** only. Vanguard itself also runs on
> Linux and macOS, but this mod has no installer or launcher for them yet.

---

## Install (players)

### What you need

| | |
|---|---|
| **Zero Hour** | Command & Conquer Generals Zero Hour from Steam, the EA app or CD. No game files are included here: you must own the game. |
| **Generals Vanguard 0.9.92** | Installed with [its own installer](https://github.com/wh1ter0se69/GeneralsVanguard/releases). Use the version named in `VERSION.txt` in the zip. |
| **Python 3.10 or newer** | Runs the world server, which builds the world. If it is missing, the installer offers to install Python 3.12 for your user, without administrator rights. |
| **Internet** | At install time (Python packages) and when you visit a new place: elevation, OpenStreetMap and satellite tiles are downloaded and cached. A place you have already visited also works offline. |
| **Disk space** | About 2.5 GB for the mod. The cache of visited places grows over time and keeps only the current version. |

### Steps

1. Download `ZeroHourEarth-OpenWorld-….zip` from [Releases](../../releases) and unpack it anywhere.
2. Double-click **`Install.cmd`**.
   - The installer finds Vanguard and Zero Hour on its own. If it cannot, it tells you what to pass:
     ```
     Install.cmd -VanguardDir "C:\...\GeneralsVanguard" -ZHDir "D:\Steam\steamapps\common\Command & Conquer Generals - Zero Hour"
     ```
   - It creates the folder **`Zero Hour Earth - Open World`** on your desktop (to put it elsewhere, add
     `-InstallDir "D:\Games\ZHE"`), plus a desktop shortcut.
   - The folder holds a full copy of Vanguard with the mod on top. Your own Vanguard, the game and your profile
     in Documents stay untouched, and a Vanguard update cannot break the mod.
   - It sets up the world server's Python environment (`worldserver\.venv`) on **this** PC.
3. Start **`Play OpenWorld.cmd`** in that folder, or the desktop shortcut, then choose **WORLD EXPLORATION**.

The first visit to a place takes longer while its data is downloaded and built. After that, the place loads from
the cache.

**Update:** unpack the new zip and run its `Install.cmd`. Only what changed is replaced.
**Uninstall:** run `Uninstall.ps1` in the mod folder, or delete the folder.

### Moving to another PC

Do **not** copy the installed folder to another computer. It will not work there:
- the Python environment (`worldserver\.venv`) is bound to the PC and the path it was created on;
- the paths to Vanguard and Zero Hour are written for the first PC;
- the world server starts with the game, so without working Python no place can be built, and it looks as if the
  map data were missing.

Instead, install the release zip on the other PC with `Install.cmd`, as above.

### Troubleshooting

| Problem | What to do |
|---|---|
| The installer does not find Vanguard or Zero Hour | Pass `-VanguardDir` and `-ZHDir`, as above. |
| The world stays empty or the map does not load | The world server is not running. Run `Play OpenWorld.cmd` from the mod folder, not Vanguard's own launcher. Check your internet for a new place. Run `Install.cmd` again to rebuild the Python environment. |
| Python errors while installing | Install Python 3.12 from [python.org](https://www.python.org/downloads/) with "Add python.exe to PATH" ticked, then run `Install.cmd` again. |
| The first load of a place is slow | This is normal: the data is downloaded and built once, then cached. |
| Low FPS at a nuke | The nuke's smoke and fire are heavy by design. Lower the view range in the World Exploration settings. |

### Slovensky – rýchla inštalácia

1. Potrebuješ Zero Hour (Steam, EA app alebo CD) a **Generals Vanguard 0.9.92** nainštalovaný jeho inštalátorom.
   Python nainštaluje inštalátor sám, ak chýba.
2. Stiahni zip z [Releases](../../releases), rozbaľ ho a dvakrát klikni na **`Install.cmd`**.
3. Na ploche vznikne priečinok **`Zero Hour Earth - Open World`**. Spusti v ňom **`Play OpenWorld.cmd`** a v menu
   zvoľ **WORLD EXPLORATION**.
4. Na iný počítač priečinok **nekopíruj**, lebo prostredie Pythonu a cesty sú viazané na počítač. Na každom PC
   spusti `Install.cmd` zo zipu.
5. Pri prvej návšteve miesta treba internet: výšky, mapy OSM a satelitné snímky sa stiahnu a uložia do cache.

---

## Develop

The engine is a fork of Generals Vanguard, linked here as the `engine` submodule. The mod branch is
**`openworld-092`**, built on Vanguard **v0.9.92**.

```
git clone --recurse-submodules https://github.com/24freerider/ZeroHourEarth-OpenWorld.git
```

| Folder | What it is |
|---|---|
| `engine/` | The Vanguard fork (C++). Build it with `tools\build-engine.ps1` and copy it into `game\` with `tools\stage-game.ps1`. |
| `worldserver/` | The world server (Python). It turns elevation, OSM and satellite data into map chunks and serves them to the game, together with the mod's INI (nuke, aircraft, zombies). |
| `generator/` | The standalone map generator. |
| `tools/` | Build, stage, test and installer scripts (`build-installer.ps1` makes the release zip). |
| `port/` | How to move the mod to the next Vanguard release (`PORTING.md`, `tools\port-to-upstream.ps1`). |
| `HANDOFF/` | Developer documentation: architecture, every engine touchpoint, workflow and known issues. |

Start with **[HANDOFF/README.md](HANDOFF/README.md)**.

Generated data is not in git:
- the base maps (`gamedata/Maps/WorldExploration*`): built with
  `worldserver\.venv\Scripts\python.exe worldserver\worldmap.py`, or written by the world server on first use;
- the weapon pictures (`gamedata/Data/ZeroHourEarth/Weapons`): made with `tools\gen_weapons.py`;
- the cache of visited places.

## Data and credits

- Map data: © OpenStreetMap contributors (ODbL).
- Terrain: VersaTiles, public DEM sources and GHS-POP. All of it is downloaded at play time.
- Horizon imagery: Sentinel-2 cloudless 2023 by EOX IT Services GmbH ([s2maps.eu](https://s2maps.eu)), contains
  modified Copernicus Sentinel data 2023, licensed **CC BY-NC-SA 4.0**. Because of it, **this mod is
  non-commercial and must not be sold.**
- Land cover of the horizon: ESA WorldCover 10 m 2021 v200, © ESA WorldCover project / contains modified Copernicus
  Sentinel data (2021) processed by ESA WorldCover consortium (CC BY 4.0).
- Command & Conquer Generals Zero Hour is EA's. No game files are included.
- The engine is Generals Vanguard and its contributors (GPL-3.0).

## License

[GPL-3.0-or-later](LICENSE.md). The engine has its own license with EA's additional terms (`engine/LICENSE.md`), and
`generator/` keeps its own.
