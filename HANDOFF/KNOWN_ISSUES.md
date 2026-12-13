# Known issues, untested work, next steps (as of 14. 11. 2026, evening)

The full state is in `history/session_dropoff.md`, section 00.

## Top priority

- **Hitches of about 0.5 s while the world streams in.** The world is applied on the game loop, as the Vanguard
  author also noted. Measured with `ZHE_FPSLOG=1` and `[ZHEHITCH]`:
  - A hitched frame is 360–600 ms.
  - The mod's logic takes only 40–50 ms of it, or 160–230 ms when the pathfinder is rebuilt
    (`rebuildAfterWorldShift`).
  - About 320 ms is the whole drawn terrain rebuilt after each late chunk (`streamTerrainChanged` →
    `staticLightingChanged`).
  - **Done 20. 11. 2026 (engine `openworld-074`, built, NOT yet tested in the game):**
    - late chunks are written in until 2.5 ms of the frame is spent (`kApplyBudgetMs`, at least 1, at most
      `kLatePerFrame`); buildings are created until 2 ms (`kCreateBudgetMs`);
    - the drawn terrain is rebuilt only for the chunk's cells (`streamTerrainRegionChanged`, clamped to the map:
      the likely cause of the old exit at world start was a rectangle past the map's edge). `ZHE_PARTIALTERRAIN=0`
      brings back the whole rebuild, to isolate a crash;
    - the pathfinder takes a late chunk in place (`Pathfinder::gxUpdateTerrainRegion`); the whole rebuild runs only
      after a shift, a crater, or when the set of bridges changes, and it is cheaper now (one zone pass after all
      footprints; `updateZonesForModify` walks only the zone blocks it touches);
    - the road pieces (welding, crater cuts) are made on a worker thread (`std::thread`, all platforms);
    - `[ZHEHITCH]` (with `ZHE_FPSLOG=1`) logs every frame over 100 ms with its breakdown.
  - Still on the game loop: the shift itself (terrain scroll, the whole drawn terrain and pathfinder), the ground
    blend per chunk, trees and radar rebuilds. Measure with `[ZHEHITCH]` first.
  - The crater/nuke WIP from 20. 11. is on the engine branch `wip-craters` (`27b1fc3`), not on `openworld-074`.
- **Windows only.** Vanguard runs on Windows, Linux, macOS and iPad.
  - `GXWorldStreamNet.cpp` uses winsock and Win32 key state: move it to SDL3.
  - The installer and launcher are PowerShell / .cmd: move them to Python.
  - `worldserver/world.py` has Windows game paths.

## Life in the world, 20. 11. 2026 evening (tested in the game, Poltar, 1920x1080; phase 2 items 2 and 3)

- **Traffic** (WORLD tab TRAFFIC, `ZHE_TRAFFIC`): up to 40 civilian cars on the carriageways (right-hand lane)
  and 36 pedestrians on footways, paths and street edges round the camera; born out of sight, gone far behind or
  stuck; never parked; relaid on the roads after a shift. `GXWorldStream.cpp` TRAFFIC.
- **A train** (with the traffic): engine + 4-7 cars moved by us along the streamed rails at 70 km/h; stops where
  the rails known end; `RailroadBehavior` sleeps in World Exploration. `ZHE_LOOKTRAIN=1` follows it (RTS camera).
- **Ambient sounds** (WORLD tab AMBIENT SOUNDS, `ZHE_AMBIENCE`): river / lake / meadow / dogs / owl / wind
  objects where they fit round the camera. **Not listened to yet.**
- **Radar dots** (phase 2 item 1): the player's units parked off the window, or off the radar's shown part, as
  dots in the player's colour held on the radar's edge (`gxRadarStreamDots`, W3DRadar.cpp).
- Watch: whether civilian cars and people are attacked by zombies or the player's units (they are PlyrCivilian);
  traffic jams at junctions (cars use the game's locomotors and collide); the engine's facing (it looked right).

## Smoothness work, 20. 11. 2026 evening (tested in the game, Poltar, 4 km window, 1920x1080)

Measured with `ZHE_FPSLOG=1 ZHE_HITCHMS=35 ZHE_TRACE=1` and `run-test.ps1 -FreeCam -Pan 0 -PanSpeed 600`:
- A 15-20 ms logic tick every 200 frames (a 37 ms frame every ~3 s, even standing still): the solo replay
  CRC walking ~4,000 objects. Off in World Exploration (`GameLogic.cpp`). Gone.
- The whole pathfinder (60-90 ms) about once a second while roaming: the bridge set's signature depended on the
  order of distance. Now order-free, and the set is kept while it serves (`kBridgeNearChunks`). Gone.
- A late chunk rebuilt all the window's water (~30 ms): now it adds only its own (`addChunkWater`,
  `streamWaterAdded`). Gone.
- A shift of the 4 km window: ~750 ms -> ~250-270 ms. `streamBlendGround` keeps its table of blends (strip
  115 -> 16 ms); the pathfinder classifies the strip on threads (180 -> 45 ms); the drawn terrain is worked out on
  threads straight into its locked buffers (310 -> ~55 ms).
- Still in a shift: pathfinder ~100 ms (zones ~40 single-threaded, classify ~45), water ~25 ms (rebuilt whole),
  scroll ~18 ms, radar ~8 ms, drawn terrain ~55 ms. A shift comes every 10 chunks of travel (1.6 km).
- Next candidates: incremental water on a shift (move the triggers, add the strip's), the zone pass.
- Not measured in 4K with 8x AA.

## Haze and seamless horizon (20. 11. 2026 evening; tested in the game at 1920x1080)

- **Haze** (TIME & LOOK: HAZE ON / OFF and a strength slider; `GXWorldSettings::haze` / `hazeStrength`,
  `ZHE_HAZE=off|0..100`): the tactical scene's fog (the engine's linear vertex fog), clear at the eye and all haze at
  150 km (strength 0) .. 8 km (100); default 40 = 46 km. One curve for everything:
  - meshes (buildings, units, particles) are fogged by the scene as W3D always could;
  - the terrain's own passes get it through `ShaderClass::Set_Force_Fog` (HeightMap::Render, up to the shroud pass);
    the REMASTERED ground's multiply pass fogs toward grey / white (TerrainTex.cpp `GXGround_MultBegin`);
  - the horizon is fogged at draw time (no baked haze any more).
  - The colour follows the time of day (darker at night).
  - **Not fogged: trees** - their vertex shader writes no fog (`gx_cs_trees.vert` out_Fog = 0 would make them solid
    haze), so they keep a FOG_DISABLE shader. Far trees may stand out at a high strength.
- **Level seams**: the outer eighth of each finer horizon level is bent (height and colour) onto the next coarser level
  on the worker (`bendOnto`); a new coarser grid re-sends the finer one.
- **Edge of the drawn ground**: `HeightMapRenderObjClass::renderHorizonEdge` draws the outer 240 m band of the ground
  once more in level 0's colours (a 256² texture, texel = vertex), more toward the edge (a mask texture), lifted 1.5 m
  toward the eye so roads are covered; only tiles reaching into the band. Buildings and trees in the band are not
  faded (only hazed).
- To check in the game: the look at 1920x1080 and 4K with 8× AA, `[ZHEFPS]`; night (haze colour); grey / black world
  (the shroud still darkens hazed ground); water reflections; the frame cost of the edge pass.

## Horizon, time of day, menu (20. 11. 2026, tested in the game at 1920x1080; engine `cca088e`)

- Horizon: 3 levels (80 m / 320 m / 1.28 km), drawn after the scene in `W3DView::drawView`. The protocol 4
  step is in terrain cells (`farterrain.py` FAR_VERSION 2). Not measured in 4K with 8× AA yet.
- Time of day: a menu choice applied at the world's start (`GXWorldSettings::timeOfDay`, `ZHE_TIMEOFDAY`).
  No cycle while playing: each light change rebuilds the whole drawn terrain (~0.3 s).
- Menu: tabs WORLD / HUMVEE (with zombie mode) / TIME & LOOK / DEVELOPER, retail-look controls.

## Horizon (first version, 20. 11. 2026)

- Far land to ~40 km: `GXHorizon.cpp`, server `farterrain.py` (protocol 4, M_FARTERRAIN 9 / R_FARTERRAIN 107).
  The plan and its state are in `FEATURE\plan_environment.md` section 1.
- Test: the world server must be the new one (protocol 4), otherwise the horizon stays off. `ZHE_HORIZON=0` turns
  it off. Watch `[WORLD] horizon level` lines and `[ZHEFPS]` in 4K with 8× AA.
- Risks: the static buffers after a device reset (alt-tab / resolution change); the seam between level 0 and
  level 1; colours from the textures' average colour.

## Work in progress (not committed; saved in `port/wip/2026-11-14-nuke-hitchlog-partialterrain.diff`)

- **Nuke lands elsewhere after a world shift.** The fix is written but untested:
  `NeutronMissileUpdate::gxShiftTarget`, called from `shiftWorld`.
- **The `[ZHEHITCH]` frame-cost log.**
- **Partial terrain refresh** (`streamTerrainRegionChanged`). **With it, the game exited at world start in the test,
  with no crash log.** Find out why before using it.

## Untested in the game (built, not yet played)

- **The installer's Python auto-install** (0.1.1) on a PC without Python.
- **Crater, three zones** (0067a7f, GEN 23): ash, burnt soil and scorched grass with ragged edges, and scorch patches
  around the rim.
- **Fresh world every run**: the server keeps destroyed ids in memory per OPEN only.
- **Ruins stay within a run** (34a003b); roads and bridges are cleared in the crater; the wheel zooms after
  Ctrl+F9 and back.
- Whether the nuke missile really launches from the Humvee.

## Engine work, step 1 (21. 11. 2026, engine `4258aae`)

- `GXParallel.h` moved to `GameEngine/Include/Common` (simulation-side use rules in its header); terrain `updateBlock`
  and the pathfinder's classify run on it. No speed change (measured).
- Measured at Poltar (4 km window, 600 u/s glide): between shifts avg 7 ms, p95 8-11 ms, new chunks cheap. A shift:
  ~260-280 ms frame = logic ~180 ms (pathfinder ~100: classify ~45 on 8 threads, zones ~43 single, reset ~9; water ~27;
  scroll ~18; strip ~16; radar ~8) + drawn terrain ~56 ms on 8 threads. Also a ~63 ms frame with no logic work every
  ~10 s (not found yet; near horizon / road log lines).
- A background job queue was planned but has no user today: new chunks already cost little. The shift is the hitch.
- **Ring world, layer 1 done (engine `b528259`)**: the drawn terrain slides with a shift (ring origin + vertex shift,
  `HeightMapRenderObjClass::streamShiftDrawn`), only the strip is written; WE skips the per-cell shore scan in
  `doPartialUpdate`. A shift's frame ~260-280 -> ~210-237 ms. Not checked: retail skirmish map (shift stays 0 there by
  design), grey/black world (shroud over the shifted tiles), dynamic lights after a shift, 4K.
- **Next layers (approved plan, not started; the owner paused the project 21. 11. 2026):** pathfinder zones only for
  the strip (~43 ms) and cells in a ring (~15 ms); water areas moved, not remade (~27 ms); heights scrolled on the pool
  (~18 ms); radar image scrolled (~8 ms); then a 2-chunk shift step instead of 10. Target ~25-35 ms per shift.

## Animations and health bars on high ground (fixed 20. 11. 2026, engine `ff1532a`)

- Cause: `W3DView::getAxisAlignedViewRegion` projected the screen onto z = 0; the streamed ground is ~4,000 up, so units
  on screen fell outside the walked box - no client update (animations, turret) and no post-draw (health bars,
  construction percent). Now three planes round the ground under the look-at. Tested at Poltar (dozer, power plant,
  zombie-mode Humvee, a glide away and back). `ZHE_UITRACE=1` logs `[UIGATE]` / `[UIANIM]`.
- Likely also the "frozen Humvee turret" below (the turret is posed in the client update); not looked at on screen
  closely - check in play.

## Open bugs

- **Veža Humvee pri jazde šípkami – 25/11/2026 už sa NEOPAKUJE.** [TURRET] má vlastný test snímky (predtým sa
  takmer nevypisoval). Test (zombie, ZHE_TESTARROWS=1, Poltár): logika 0 bez cieľa, s cieľom -1.47 / -2.72 / 2.30 …
  a [TURRETDRAW] má presne ten istý uhol aj na kosti (kosť − trup = uhol logiky) pri točiacom sa trupe. Veža sa
  teda otáča aj na obrazovke; bez nepriateľa v dosahu stojí rovno (to je správne). Pôvodný záznam nižšie.
- Zombie: Humvee v tomto teste zničený za 31 s s 0 zabitiami (šípky ho hnali rovno do vlny) – vyváženie, majiteľ.
- (pôvodné) **The Humvee turret looks frozen while arrow-driving.** The logic aims it (`aiAttackObject` on the nearest enemy,
  `gxWakeUp`), but it does not turn on screen.
  - Diagnostics:
    - `[TURRET]`, logic side, in `driveWithKeys`. Broken: it sits in an every-10-frames block and tests
      `frame % 30`, so it rarely fires. Give it its own counter.
    - `[TURRETDRAW]`, draw side, in `W3DModelDraw.cpp`.
  - Suspect: 47f06c6 draws the camera-locked unit in the normal scene pass instead of `renderSpecificDrawables`.
    In 164bf14 the turret turned, but the Humvee had no shadow.
- The Humvee's shadow: status unclear after 47f06c6.

## Planned: phase 2 (approved by the owner; items 2 and 3 done 20. 11. 2026, see "Life in the world")

1. **Minimap dots** in the player's colour for groups of the player's own units, including units parked outside the
   window (`m_parkedUnits`). Units outside the shown area get a dot clamped to the edge. Hook from GXWorldStream into
   `W3DRadar::draw`.
2. **Traffic**: up to 40 cars on the window's road network (`aiFollowPath` over short pieces) and up to 30
   pedestrians (`MogadishuMale/FemaleCivilian`) on sidewalks. Traffic is never parked: it vanishes outside the window.
3. **A moving train**: kinematic, along `rail`, about 70 km/h. In stream mode `RailroadBehavior` must be bypassed;
   otherwise it snaps to the player's start waypoint.

## Zombie mode: areas (22. 11. 2026, engine `6df880a`, step 1 of 4)

- 1 km grid areas; the Humvee's area locks with quota = its buildings (15..400), zombies from any house of it, the units
  held inside, cleared = $1/building + repair; radar frames; HUD. No traffic in the run; the arrows crush cars.
  Test aids: `ZHE_ZAREA=<m>`, `ZHE_ZQUOTA=<n>`.
- Not seen in a test: an area cleared, the arrows' wall, a car crushed.
- Balance: the Humvee (240 HP) dies fast to terrorists in a small area (one test: 44 s, 4 kills).
- Step 2 done (`7aeb328`): waves (15 + 5/level, 2 s apart, break 20 s), level = areas cleared + 1; no train in the run.
- Step 3 done (`fe03d79`): nuke $2000 (`g_gxSpecialPowerGate`), menu DIFFICULTY / AREA / NUKE, nuke FX x3
  (`GXFXScale`, `g_gxFXScale`), blast 6000 -> 150 at the edge (`worldserver/zombie/humvee_shop.ini`, not in git -
  the server rewrites the Z map's map.ini when it is newer). The menu's new buttons not seen in a picture.
- Next: 4. new kinds (killable infected civilians on the Zombies side, a bigger brute), first-sight notices.
  No ranged zombies (owner).

## Zombie mode: towns instead of areas (23. 11. 2026; replaces the areas above)

- The owner did not like the locked areas. Now a TOWN holds as many zombies as it has residents (half on easy): the
  world server's new message TOWN (protocol 5, `server.py`, `sources.Population.town`) joins the GHS-POP 1 km cells of
  50+ residents round a point (a city: 8 km blocks; a farm: its own cell) and names the opened place's town. The game
  asks it for each 250 m square round the Humvee; zombies come only from houses whose town has some left; any death by
  a hit counts (player's or own bomb), aging out / taken away gives it back. Kept for the run only (owner). Poltar:
  5536 residents in 11 km2 - tested: the HUD's "Poltar: 5532 zombies left of 5536" after 4 kills.
- No lock, no radar frames, the AREA button hidden. Level = 1 + kills / 250. Waves faster (owner: more zombies): 30 +
  10/level (max 100), 2 (3 from level 4) every 0.6 s, break 8 s.
- Kinds (`worldserver/zombie/zombie_tiers.ini`): EARTH_Infected{Male,Female}0{1,2} (ObjectReskin of the civilians + an
  override: 60 HP, speed 18, bite 12 SMALL_ARMS / 1.5 s; no attack animation in the civilians' models), 75 % at level 1;
  the brute scale 1.8; the first of each kind announced on the HUD.
- The arrows knock down fences / hedges / walls (ToppleUpdate, not structures) - tested: 7 chain-link pieces down.
  Trees were never walls (drawn only; W3DTreeBuffer topples them under a vehicle).
- Fallback: a square with no population data after 20 s (offline, older server): 3 zombies a building.
- Balance: a Humvee left standing dies in ~38 s (4 kills) - a bomber gets through. Owner to judge.
- Not tested: a town cleared (bonus 100 + quota/10, repair), the fallback, easy/hard.

## Conquest mode (23. 11. 2026, engine `e2f527f` + next; GXConquest.cpp)

- Menu tab CONQUEST (seen in a picture): mode, army USA/China/GLA, enemy GLA/China/USA/mixed, difficulty, start
  base+$5000 / squad+$2000, region 10/15/25 km, counterattacks, enemy cap slider. Conquest forces the RTS camera, no
  zombies. Base map variants `WorldExploration<N>C<A|C|G>` (worldmap.py; Explorer of that faction + Enemy side).
- Towns: server REGION (protocol 6, `sources.places`): Shortbread place_labels at zoom 10 (name, kind, population),
  the biggest 24 of 300+ within the radius; the one at the start is the player's. Poltar 15 km: 24 towns.
- Garrison made when the window first reaches a town (3 + sqrt(people)/4 by difficulty; bigger kinds in bigger towns;
  a quarter of infantry into houses); towns of 2000+ get unpowered defences (GLA stinger / tunnel, China bunker,
  USA fire base, the last two manned). Reinforcement: one unit every 2 min while short and not entered.
- Capture: no enemy within radius + a player unit in the middle half for 20 s. Income 50 + people/20 a minute.
- Counterattacks: warned 60 s ahead; real in the window, reckoned outside (parked units + militia people/500 vs size).
- Tested at Poltar: base start, squad start (China), Breznicka garrisoned/captured, Kalinovo (China, 15 units +
  bunker) held off a 12-unit squad, a counterattack of 7 from Kalinovo arrived at Breznicka in the window.
- Also: saves disabled in World Exploration; radar frames clipped to the radar; parked buildings re-block the
  pathfinder; parked units keep their goal (attack-move on, also past the window: `m_farGoals`); walkers only among
  houses. Test aids: ZHE_CONQUEST/CARMY/CENEMY/CSTART/CREGION/CDIFF, ZHE_CTEST=1|2, ZHE_CATTACK=<s>, ZHE_MENUHOLD=1.
- Later the same day (`ef5e1ef`, `e824867`): town names drawn over the towns (owner colour, seconds while changing
  hands); a general's point for the first capture of a 2000+ town (2 for 10000+); a stinger site's own soldiers do not
  hold a town. Victory tested (5 km, easy: 3/3 towns, "won", clock stopped).
- Test squad (ZHE_CTEST=2) beat Kalinovo down to its stinger site, then its last rangers stood idle by it: the site
  was not taken, so a general's point was not seen. Worth a manual try.
- Not tested: defeat, mixed enemies, GLA army, 25 km, a reckoned loss.
- Seen in tests (not investigated): some houses in Breznicka's middle drawn nearly black.
- No enemy AI beyond garrisons/counterattacks (owner agreed): the enemy builds nothing.

## Zombie mode, delivery 3 (not started)

Verify the shop; bounty (`Player::setCashBounty` 10 %); HUD polish; a highscore table.

## Ideas parked by the owner

- ESA WorldCover land cover: implemented in `sources.WorldCover`, switched off because it was too slow
  (`Session` → `self.data.landcover`).
- A mega nuke plus a NUKE CONFIG panel: built in 8c0c093, **reverted** (d595c19) at the owner's request. Kept in
  history, if wanted again.

## Dobývanie krajiny – 24/11/2026 večer (382732a, 60e5f45, 5a82947, eb2b518)

- Nepriateľské obce majú základne (kasárne, sklad, továreň, elektráreň), väčšie posádky (4 + sqrt(ľudia)/2,5), obranu
  od 800 ľudí a blokády na cestách von z obce (vrecia, sudy, stráže, Quad Cannon / Gattling / Humvee, pri GLA Stinger).
  Posily chodia len z kasární. Protiútoky: tanky, rebeli, technicals.
- Posledných ≤ 3 nepriateľov v obci označí nápis „V ENEMY V“.
- MAPA OKRESU (GXConquestMap.cpp): prelína sa pri stúpaní kamery (1800 → 2700, vyššie kamera nejde, koliesko
  zväčšuje mapu), M ju pripne. Územia obcí, armády (aj zaparkované), šípka protiútoku, klik = kamera tam, pravý klik =
  pošli vybrané jednotky. Armády mimo okna pochodujú po mape a zastavia pred nepriateľskou obcou; boj je skutočný, keď
  tam príde kamera.
- Obrázok kraja kreslí svetový server (regionmap.py, protokol 7) a posiela ho cez spojenie; treba nový server.

Obmedzenia / neoverené:
- Rekvizity blokád (vrecia, sudy) patria neutrálnemu hráčovi; parkUnitsOutside parkuje všetko okrem budov sveta, takže
  sa vrátia s oknom (v hre neoverené).
- Jednotka s ďalekým cieľom, ktorá cestou bojuje, cieľ stratí (staré správanie farGoals).
- Rýchlosť pochodu mimo okna je pevná (22 / 40 jednotiek za s), nie podľa typu jednotky.
- Klik a pravý klik na mape som neskúšal myšou (bez -ClickAt); vyslanie cez test ZHE_CMAP=3 a pripnutie áno.
- Blokády pri čínskych a amerických obciach, Gattling a Patriot na elektrine – neoverené v hre.

## Predpripravený kraj a hromadný Overpass – 24/11/2026 noc

- PREBAKE (worldserver/prebake.py, protokol 7, M 13 / R 111): dobývanie po načítaní obcí požiada o 25 × 25 km okolo
  štartu (~24 600 dielov, ~400 MB, raz – čo je na disku, sa preskočí). Pomocné procesy (jadrá − 2, najviac 4, nižšia
  priorita, numpy po 1 vlákne) generujú bloky 8 × 8 od štartu von. HUD: „preparing the region N %“.
- Overpass (ihriská, námestia) pýta iba hlavný proces; pomocné procesy čítajú len disk (OsmExtras.offline). Diel bez
  odpovede Overpass je neúplný a neukladá sa (pôvodné pravidlo) – dorobí sa v ďalšom prechode alebo pri návšteve.
- OsmExtras.bulk: jeden dopyt na druh za štvorec 8 × 8 dlaždíc namiesto dvoch za dlaždicu. Overpass je teraz pomalý
  (aj malý dopyt ~40 s v rade), takže toto je hlavné zrýchlenie; používa ho aj bežné otvorenie miesta (2 km okolo).
- Mapa: po kliku zostane hore (pohľad na kraj, blikajúci rámček cieľa), kým nie je zem na mieste (najviac 12 s).
- Blokády: pri každom vjazde asfaltovej cesty (bez asfaltu: vedľajšie cesty, jedna na smer), najviac 8, v rámci
  stropu nepriateľa; robia sa, keď má okno celý okraj obce (nie spolu s posádkou).

Obmedzenie: keď Overpass neodpovedá, predpríprava neuloží nové diely v neprebádaných miestach (sú neúplné). Riešenie
by bolo uložiť diel bez ihrísk (navždy) – to je rozhodnutie pre majiteľa, neurobil som ho.

### Pochod armád a mapa – doplnené 24/11/2026 o 23:15 (3263b84, 47a4796)
- Overené v hre: oddiel 11 jednotiek poslaný na Brezničku došiel k okraju okna, bol odložený, pochodoval po mape,
  zastavil pred obcou; po skoku kamery sa všetkých 11 vrátilo do hry a bojovalo (posádka 15 GLA, 3 blokády).
- Ďaleký cieľ sa už nestráca pri boji ani pri zastavení na okraji (predtým sa armáda „rozsypala“).
- Mapa: protiútok ako červený žetón pochodujúci po šípke (veľkosť a sekundy), blokády ako červené krížiky.
- Čínsky nepriateľ (armáda GLA): Kalinovo so War Factory, elektrárňou, Gattling Cannon, 23 jednotkami, 5 blokádami.
- Predpríprava: pomocné procesy sa teraz samy ukončia, keď zanikne server (predtým zostali bežať a brali hre FPS).
  Bez čakania na Overpass ~30 dielov/s (4 procesy); 25 km Poltár: 19 300 / 24 800 za ~15 min práce, zvyšok čaká na
  Overpass (zlyhaný štvorec sa delí na polovice).

## Jadro World Explorera – 25/11/2026
- Skok kamery (klik na mape, ďaleký lookAt): okno sa presunie jedným krokom, keď sú všetky diely v pamäti
  (predtým po jednom dieli, 80+ krokov) – Rimavská Baňa 14 km: 1,1 s namiesto 12+ s (3fc7f3d).
- Linux / macOS / iOS: BSD sockety pre spojenie so serverom, UTF-8 vlastným kódom, klávesy World Explorera zo správ
  enginu (predtým GetAsyncKeyState, mimo Windows nič). Na Windows overené; Linux / macOS NESKOMPILOVANÉ (f975f07).
- Čierne domy: farba tieňa v základných mapách bola 0x80000000 (čierna). World Exploration nastaví 0x7fa0a0a0
  (predvolená enginu). Pozor: generator/template.map má rovnakú – generované mapy by mali rovnaký problém (aa78ee8).
- Overpass (server, mimo gitu): dlaždica, na ktorú Overpass neodpovie 3× (5 min od seba), sa uloží ako „žiadne
  ihriská / námestia“ ({"gave_up": čas}) – diely sa potom uložia natrvalo. Ihriská tam chýbajú.
- Prebake (server): hromadné dopyty Overpass po štvorcoch 8 × 8 dlaždíc, zlyhaný štvorec sa delí na polovice;
  pomocné procesy čakajú na svoje dlaždice (žiadna zbytočná práca) a skončia, keď zanikne server.
- Server (mimo gitu): limit vyrovnávacej pamäte dielov chunk_cache_gb = 8 GB (config.json); pri prekročení sa
  zmažú celé najdlhšie nepoužité miesta, aktuálne nikdy (world.prune_chunks, vlákno pri otvorení miesta).
- Server (mimo gitu): obec bez počtu obyvateľov v OSM dostane odhad z GHS-POP – dedina (OSM kind village) obyvateľov
  svojej 1 km bunky, mesto podiel svojho sídla (delia si ho obce bez údaja). Overené umelým vynulovaním pri Poltári
  (Vidiná 1596 / skutočne 1837, Kalinovo 697 / 2311 – rozťahané dediny podhodnotí). Len kde OSM údaj chýba.
- Veľký skok kamery: jeden posun ~92 ms (z toho 47 ms prestavba hľadania cesty), schovaný pod mapou.

### Mapa okresu – výkon a detail – 25/11/2026 večer (644a677, b808d48)
- Plne zobrazená mapa (navrchu alebo pripnutá) je nepriehľadná a 3D scéna sa pod ňou nekreslí
  (GXConquest::mapCoversScreen v W3DView::draw; len keď sa mapa kreslila v posledných 250 ms). Kamera navrchu,
  Poltár: 61 -> 144 fps (strop). ZHE_MAPDRAW3D=1 kreslí scénu aj tak (porovnanie), ZHE_CMAP=6 dá kameru navrch.
- Územia obcí na mape: mriežka sa pamätá, kým sa pohľad nehýbe, odmocnina len keď obec môže vyhrať.
- Protokol 8: ostrý detail mapy. Priblížená mapa (kamera navrchu ukáže ~1,6 km) si pýta obrázok 2 × 2 km okolo stredu
  z dlaždíc z14 (budovy, všetky ulice v skutočnej šírke, 2048 px ~ 2 m/px, server 0,3 s). Nový pri posune stredu o
  štvrtinu, jeden naraz, najviac raz za 1,5 s. Server (mimo gitu): regionmap.render(centre=, half_m=), server.py
  PROTOCOL 8. GEN_VERSION som nezvýšil – diely sveta sa nezmenili (zvýšenie by zahodilo predpripravený kraj).
- Pamäť: detail je textúra 2048² X8R8G8B8 = 16 MB navyše (iPad: v poriadku, ale treba pamätať).
- Pochod mimo okna podľa skutočnej rýchlosti jednotky (rýchlosť lokomotora pri zaparkovaní × 0,75, 8–90 j/s;
  Humvee 60 -> 45), namiesto pevných 22 / 40 (c6f3860). Pomalé jednotky v teste do 260 s k okraju nedošli – celý
  pochod s pechotou a tankami neoverený.

### Premávka a pochod – 25/11/2026 večer (ab1c499, 3bf45b1)
- CHYBA OPRAVENÁ: civilné autá premávky prechádzali hráčovu pechotu (neutrálne auto nie je spojenec, SquishCollide).
  V teste zahynuli 3 z 11 vojakov oddielu (TourBus, CarEuroVan1). Teraz g_gxNoSquishBy: auto premávky (nie chodec)
  neprejde nikoho; iné mapy bez zmeny. Vlak prechádza ďalej.
- Pochod po mape: jednotka vnútri nepriateľskej obce (obsadenej protiútokom, kým oddiel odchádzal – Poltár v teste)
  idúca preč k cieľu inde pokračuje; predtým tam mohla čakať navždy.
- OVERENÉ (ZHE_CMAP=5, oddiel, Poltár → Breznička 4,1 km): všetkých 9 (2 Humvee, 2 Crusader, 4 pešiaci, dozér
  nepočítaný) prišlo k Brezničke, potom skok kamery. Pechota je pomalá: ~5 min cez okno, ~8 min po mape (20 j/s × 0,75).
  ZHE_MARCHX=N zrýchli pochod po mape (pomôcka testu).
- Hra: kým bol oddiel preč, protiútok (5 z Brezničky) obsadil prázdny domov – v okne, kde sa domobrana nerátala
  (mimo okna áno: 1 na 500 ľudí, najviac 10). OPRAVENÉ (8d42a89): protiútok v okne postaví toľko
  hráčovej základnej pechoty (Ranger / Redguard / Rebel) v strede obce, mínus tú domobranu, čo ešte žije. Overené:
  5 GLA na Poltár, 10 Rangerov, Poltár ubránený. Obmedzenie: domobrana, ktorá odíde s oknom (zaparkuje sa), sa už
  nepočíta ako domobrana – pri ďalšom protiútoku v okne sa obec vyzbrojí znova (malá výhoda hráča).
- OVERENÉ 25/11: armáda GLA proti zmiešanému nepriateľovi (10 km, základňa, ZHE_CTEST=1): obce USA / Čína / GLA,
  Breznička (USA) dobytá, protiútok na ňu zrátaný a ubránený (10 proti 7). Prehra stále neoverená.
- Veža Humvee: pozri „Open bugs“ – už sa neopakuje.

### Posun okna – hľadanie ciest rýchlejšie – 25/11/2026 noc (7c5586c, 0fbd2ac)
- Posun okna (4 km, Poltár, kamera 300 j/s) trval ~165 ms logiky, z toho ~95 ms hľadanie ciest. Obraz sa netrhá
  (kreslenie beží oddelene), ale jednotky na ten čas stoja.
- Zóny: dva celomapové prechody a nulovanie buniek idú po stĺpcoch (pamäť je po stĺpcoch) – výsledok bit po bite rovnaký
  (spájanie vždy ponechá najnižšiu zónu). Zóny 40 -> 28 ms, nulovanie 9 -> 5 ms.
- Triedenie terénu: test vody raz na roh namiesto 4× (roh zdieľajú 4 bunky). 42 -> 11,5 ms, štart 100 -> 30 ms.
  ZHE_PFCHECK=1 porovná každú bunku s pôvodným classifyMapCell: 0 rozdielov.
- Spolu: hľadanie ciest pri posune ~95 -> ~52 ms, posun ~165 -> ~125 ms. ZHE_TRACE vypíše aj časti calculateZones.
- Ďalej (b730f33, a41e5e8, 08dff59): mäkký okraj vody – výška vody raz na roh (18–28 -> 8–14 ms, ZHE_SHORECHECK=1
  porovná s pôvodným: zhodné); posun výšok po riadkoch + memmove (16,5 -> 11 ms, ZHE_SCROLLCHECK=1: 0 rozdielov);
  radar – farba pixelu terénu raz namiesto 9× (8 -> 2,8 ms, rovnaký obraz).
- SPOLU posun okna 4 km: ~165 ms -> ~97 ms logiky. Zostáva: zóny 28 (prvý prechod 13 – poradie určuje čísla zón),
  pás 16 (z toho prechody textúr 8 – tabuľka tried nepomohla, vrátené), triedenie ciest 11,5, posun výšok 11 ms.
  Skúšané a zahodené: koše vo vodných plochách dielu (pomalšie).
- Všetky zmeny poradia v spoločnom kóde enginu (zóny, útesy, radar) dávajú bit po bite rovnaký výsledok aj na
  bežných mapách (dôvod v commitoch).

### Dobývanie – 25/11/2026 noc (fd47b5d, 22f1029)
- CHYBA OPRAVENÁ: kamera RTS dávala hráčovi vždy americký dozér („prieskumník“), aj za Čínu / GLA – dalo sa stavať
  americké. V dobývaní je to teraz staviteľ armády (ChinaVehicleDozer / GLAInfantryWorker). Overené: GLA, robotník
  s ponukou GLA.
- MAPA: klik na štvorček armády ju vyberie (jednotky v hre aj zaparkované v tom km štvorci, ostatné sa odvyberú),
  pravý klik ju pošle. Vzdialenú armádu tak netreba navštíviť kamerou. Klik mimo štvorčekov: kamera ako doteraz.
  Test ZHE_CMAP=7: 2 Humvee čakajúce pri Brezničke vybraté z mapy a poslané domov – prišli.
  Neoverené myšou (bez -ClickAt): presnosť zásahu štvorčeka (13 px).
- Dlhý test 25 km, ťažká, Čína proti zmiešanému, 10 min: bez chýb, 144 fps, 3 s so snímkou > 50 ms (skok kamery).
  Kalinovo (35 GLA + obrana) odolalo 9 testovacím oddielom po 12 – na ťažkej obtiažnosti v poriadku?
- Posily nepriateľskej obce (2b54d94): „chýba jej posádka“ porovnávalo všetko nepriateľské v obci (aj budovy, obranu,
  posádky bunkrov) s počtom vyrobených JEDNOTIEK – obec s 5 budovami prestala dopĺňať pri 5 chýbajúcich. Teraz jednotky
  proti jednotkám; posila sa zapíše do logu („reinforced“). V teste nevidené (testovací oddiel stál v obci).
- Civilné domy obsadené nepriateľskou pechotou patria nepriateľovi a držia obec (GermanTownHouse2 v zozname) – treba
  ich vyčistiť. Je to zámer?
### Základňa vo vrecku a domy – 25/11/2026 noc (858889d, 0f86103; majiteľ: „čo najzaživnejšie“)
- VRECKO: hráčove budovy, od ktorých odíde okno, sa už neparkujú (zrušiť a postaviť znova), ale žijú ďalej ~100 km mimo
  mapy (engine OFF_MAP: nikto na mape na ne nevidí a ony na mapu nestrieľajú), mimo hľadania ciest a posunu okna.
  Výroba, vylepšenia, elektrina, odpočet schopností generála a jednotky v budovách pokračujú.
  - Mapa: domček pri obci = základňa preč. Klik vyberá výrobné budovy po jednej; dolný panel stavia ako doma.
  - Vyrobená jednotka sa objaví na mape pri svojej budove (zaparkovaná armáda – vybrať a poslať).
  - S oknom sa budovy vrátia na svoje miesto. Kamera poslaná do vrecka (klávesa, udalosť radaru) sa vráti do okna.
  - Radar ukazuje základňu na okraji. Pri prepočítanom protiútoku obranná budova vo vrecku = 3 obrancovia;
    stratená obec = jej budovy vo vrecku zničené.
  - Ťažba odhadom: zásobovacie centrum vo vrecku platí $100/min za zaparkovaného zberača do 3 km (najviac 8).
  - Test ZHE_CMAP=8 (overené: veliteľstvo vo vrecku, výber z mapy, dozér objednaný cez príkaz panelu – $1000 strhnuté,
    vyrobený a vonku pri základni, potom všetko späť na mieste).
  - NEOVERENÉ: ťažba odhadom (štart nemá zásobovacie centrum), letisko a lietadlá, superzbrane z vrecka, klávesa
    „vyber veliteľstvo“ (návrat kamery je v logu „pocket: the camera was sent into the pocket“).
- DOMY SA VZDÁVAJÚ: keď v obci nie je vonku žiadny nepriateľ, len vojaci v domoch, a hráč je v obci – po 40/60/90 s
  (ľahká/normálna/ťažká) sa vzdajú: každý druhý dom prebehne k hráčovi (vojaci aj dom), ostatní zložia zbrane; $50
  za každého. HUD: „N of them in houses“ a odpočet. Overené: Hrnčiarska Ves, 2 v domoch, 1 prebehol, 1 sa vzdal,
  obec hráčova. (Vojaci v domoch nie sú v hľadaní okolia – počítajú sa cez dom.)
### VEĽKÝ UPDATE: skutočné strategické miesta + živý nepriateľ – 26/11/2026 noc (9416221, 24c2a77, ďalší)
- SERVER (mimo gitu): protokol 9, správa SITES (14 / 112), nový worldserver/sites.py. Jeden dopyt Overpass na kraj
  (elektrárne, letiská, vojenské areály, závody, nemocnice, vysielače, stanice), uložený na disk natrvalo. Kým Overpass
  neodpovie (často trvá 2–4 min alebo vôbec), slúžia dlaždice z14 (letiská, závody/lomy, nemocnice, veže, stanice –
  BEZ elektrární a kasární); Overpass sa pýta na pozadí pre ďalšiu hru. TREBA NOVÝ SERVER.
- HRA: miesto = ďalšie „miesto“ kraja ako obec (posádka a budovy podľa druhu, dobytie, mapa: kosoštvorec vo farbe
  majiteľa so značkou druhu; mená na mape len priblížené alebo pod myšou). Účinky pre držiteľa:
  elektráreň (≥ ako nepriateľ) = nepriateľova sieť vypnutá (sabotáž energie: jeho napájaná obrana zhasne);
  letisko = výsadok 4 vojakov hneď a každé 3 min + generálsky bod; vojenská základňa = 2 tanky hneď a každé 4 min +
  bod; závod $220/min; nemocnica lieči jednotky okolo (v okne aj zaparkované); vysielač = všetky nepriateľské
  armády na mape + rezervy v HUD; stanica = armády na mape o 25 % rýchlejšie (najviac 50 %).
- NEPRIATEĽSKÝ VELITEĽ (nahrádza skriptované protiútoky): rezervy rastú podľa toho, čo drží; každých 45–100 s
  (obtiažnosť) pošle armádu – posily do svojho ohrozeného miesta, inak útok na najslabšie hráčovo miesto. Armády sú
  zaparkované nepriateľské jednotky pochodujúce po mape (~28 j/s); okno ich urobí skutočnými, kde ich stretne.
  Mimo okna: stret s hráčovou armádou do 1,5 km → obe stoja a bojujú v kolách (1/8 sily súpera za 5 s); príchod
  k hráčovmu miestu → útok prepočtom (sila vs. zaparkovaní + domobrana + obrana vo vrecku). Mapa: červené armády so
  šípkou k cieľu, viditeľné do 4 km od hráčových miest a armád (s vysielačom všade).
- Domobrana sa ozbrojí vždy, keď je nepriateľ v hráčovej obci v okne (raz za 3 min).
- OVERENÉ: miesta z dlaždíc aj z Overpass (3 elektrárne, základňa), pochod a vstup armád do okna, boje v poli v kolách,
  výsadok a tanky (ZHE_CGIVESITES=1), HUD s rezervami, 9-min. hra: hráč dobyl stanicu, veliteľ ju dobyl späť; 7 ms/snímka.
- Útok prepočtom na nebránené miesto mimo okna OVERENÝ (stanica Breznička 3:0, Zlatno 16:0 – zvyšok armády posádkou).
  Varovanie „nepriateľská armáda 2 km od X“ (raz za 20 s).
- NEOVERENÉ: vypnutie
  nepriateľskej elektriny (vizuálne), liečenie nemocnicou. Test pomôcky: ZHE_CATTACK=<s> (prvý ťah veliteľa),
  ZHE_CGIVESITES=1, ZHE_MARCHX=<n>.
- ZÁSOBOVACIE LÍNIE (3e49f82): miesto je zásobované, ak ho reťaz miest toho istého majiteľa (každé do
  7 km od ďalšieho) spája so srdcom (hráč: domov, po jeho strate najbližšie miesto; nepriateľ: vojenské základne
  a najväčšia obec). Odrezané hráčove platí polovicu; odrezané nepriateľské nedáva zálohy ani posily. Mapa: žltý
  blikajúci rámček, „CUT OFF“. Overené: pád stanice Breznička odrezal 14 miest, príjem $2291 -> $1316.
- (Výroba v základni, keď je kamera pri fronte: vyriešené vreckom, 858889d.)

### Budovy v jednom kuse, mená stavieb, LOADING v oblakoch – 13/12/2026 (zostavené, v hre NEOVERENÉ)

- Server overený mimo hry (Petržalka, Staré Mesto, New York, Bratislava, Paríž, Spiš); engine je len zostavený.
- Jednodielne budovy nemajú tieň a v skirmishi sa ešte nepoužívajú (arény majú vlastné súbory).
- Mená ukazujú len miesta do 18 km; na vzdialené slávne miesta slúži TRAVEL.
- Mosty: urobí ich ChatGPT podľa odovzdávacieho dokumentu, ktorý sa napíše po teste majiteľa.

### 13/12/2026, build 68: not tried in the game yet
- All houses as bodies near too, their stencil shadows (cost in a big city, flicker where the camera passes a shadow's edge), the new walls,
  the NAMES switch. With the shadow map on (GX, off by default) the houses cast no shadow.
- Units behind these houses have no coloured outline: the houses are not among the scene's occluders.

### 13/12/2026, after the release: what the owner wants next
1. **Torn shadows on the houses: fixed, seen in the game on 13/12/2026 (Vanguard 0.9.95).** `Drawable::draw` switched the shadow of the unseen game
   models on again every frame (stealth look); their detailed volumes fell on the bodies. Solid houses have no shadow of the model now.
2. **Falling through a road** and the bridges: `BRIDGES.md`, part 10.
3. **Coasts.** Strips and squares of the sea bed show over the water, along lines and in rows (the tiles' or chunks' edges?), and the near
   water ends in a straight line against the far one. The sea should be one flat sheet; nobody explores the ocean, so its bed may simply
   lie well under the water everywhere away from the shore. Look at the water areas at tile edges and the bed's height in `chunkgen.py`.
4. **A switch in the DEV menu: which buildings.** (a) real bodies, as now; (b) the game's own models where one fits the footprint (one
   model, one house, never a row of them), real bodies elsewhere. The chunk's maker picks (`chunkgen._chunk_buildings`: one model, nl = nw = 1,
   its sides within some 15 % of the rectangle's), so it is an option of the session with a cache name of its own (`world.cache_parts`),
   and changing it loads the place anew. Skirmish stays as it is. To settle with the owner: how close a footprint must be.
