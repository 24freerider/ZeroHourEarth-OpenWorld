# Nočná práca 4. 12. 2026: generovanie veľkých miest

Mení sa iba Python world server a generátor. Engine sa v noci nemenil, nič nie je commitnuté.
`GEN_VERSION` je zvýšený z 25 na 27, takže staré chunky sa pregenerujú samé.

## Čo sa zmenilo

1. **Staré mestá v Európe** (`chunkgen.py`, `gconst.py`)
   - Nová trieda `oldtown` s doteraz nepoužitými modelmi hry: hrazdené a meštianske domy `CBGerbl01`–`06`,
     barokové `GermanTownHouse1`/`2`, `GreekHouse1`, `GreekShop` a `GermanPub02`.
   - Dom dostane `oldtown`, keď:
     - stojí v starej štvrti, teda v mriežke 150 m s aspoň 6 budovami, z ktorých aspoň 25 % má nepravidelný pôdorys;
     - je pristavaný k susedovi alebo má nepravidelný tvar;
     - má 60–3000 m² a výšku 6–36 m.
   - Slučovanie panelových sekcií je prísnejšie, takže nespojí domy rôznej veľkosti a výšky do jedného „paneláka“.
   - V uličnom rade má každý dom vlastný model, preto ulica nie je jeden model dookola.
   - V hustom meste sa berú iba modely vlastného regiónu: žiadna `MidEastCathedral` ani `GrassHut` v Paríži.
2. **Výškové budovy nad 50 m** (`gconst.py`, `chunkgen.py`): nová trieda `tower`.
   - Používa kancelárske veže a výškové budovy hry: `EuroHighrise`, `CivilianHighrise01`/`02`, `AsianOffice01`/`02`,
     `AsianBank` a `MogadishuHighrise`.
   - Predtým to boli ležaté panelové bloky.
3. **Žiadne latríny a chatrče v zastavanom meste** (`worlddata.py`, `chunkgen.py`)
   - Nový príznak dlaždice `urban`: aspoň 28 % plochy je zastavanej, bez ohľadu na počet budov.
   - Manhattan doteraz nebol „hustý“, lebo má málo veľkých blokov.
   - V `urban` dlaždici sa neumiestni kôlňa, a ani výšková budova nedostane latrínu ako náhradný model.
   - Dediny a predmestia sú bez zmeny.

## Pred a po (5×5 chunkov okolo spawnu)

| Miesto | Pred | Po |
|---|---|---|
| Bratislava, Staré Mesto | 844 z 1128 budov boli panelové modely | ~120 panelov, zvyšok pestré meštianske domy |
| New York, Manhattan | 309 latrín (`Outhouse02`) a 65 chatrčí (`Shack`) | 0 latrín a 0 chatrčí, pribudli veže |
| Viedeň | prevažne panely | `GreekHouse1`, `CBGerbl*` a `GermanTownHall` vedú, panelov ~90 |
| Petržalka | panely | panely: sídlisko ostáva sídliskom, a to je správne |

Čas generovania ostal 110–220 ms na chunk.

## Ako to vrátiť

- **Celé naraz**, skopíruj pôvodné súbory späť:
  ```powershell
  Copy-Item HANDOFF\night-2026-12-04\before\chunkgen.py worldserver\chunkgen.py
  Copy-Item HANDOFF\night-2026-12-04\before\worlddata.py worldserver\worlddata.py
  Copy-Item HANDOFF\night-2026-12-04\before\gconst.py generator\gconst.py
  ```
  `GEN_VERSION` sa tým vráti na 25. Chunky vo vyrovnávacej pamäti pre v25 sú zo starého kódu, takže sedia.
- **Po súboroch**: `01-chunkgen.diff`, `02-gconst.diff` a `03-worlddata.diff` sú rozdiely oproti `before/`.
  Spätne sa dajú použiť cez `git apply -R` po úprave ciest v hlavičke. Jednoduchšie je skopírovať súbor z `before/`.
- **Iba jednu vec**, každá zmena je v kóde označená komentárom `(04/12/2026, night)`:
  - bez starých miest: v `gconst.py` zmaž riadok `'oldtown': [...]` v štýle `eu`;
  - bez veží: v `gconst.py` zmaž riadky `'tower': [...]`;
  - bez zákazu kôlní: v `chunkgen.py` zmaž dva bloky s `urban`.

  Potom zvýš `GEN_VERSION`.

# Deň 4. 12. 2026: voda a tunely (`GEN_VERSION` 28)

4. **Rovné pásy v riekach** (`chunkgen.py`: `_water`, nová funkcia `_block_levels`)
   - Výškové dáta nad vodou šumia o 2–3 m. Kúsky rieky tak dostávali vyššiu hladinu a ich okraje trčali cez
     rieku ako rovné pásy so schodíkmi.
   - Teraz má plocha typu `river`/`canal` jednu hladinu na chunk.
   - Každý blok 8×8 buniek má jednu hladinu.
   - Malé zdvihnuté kúsky klesnú na hladinu okolia.
   - Rybníky a nádrže nad riekou si vlastnú hladinu nechajú.
5. **Cesty cez otvorenú vodu bez mosta sa odrežú** (`_dry_roads`), breh v šírke 2 buniek ostáva.
6. **Tunely** (`worlddata.py`, `chunkgen.py`: `_tunnel_portals`)
   - Tunelové úseky železníc a ciest (nie chodníkov ani obslužných ciest) sa čítajú zvlášť.
   - Na konci, kde nadväzujú na otvorenú trať alebo cestu, stojí portál hry `TrainTunnel`: ústie smerom k trati,
     skala nad tunelom.
   - Dnu sa nedá ísť: vlak alebo jednotka zastane pri ústí.

**Vrátiť iba túto dennú časť:** skopíruj `before\chunkgen.v27.py` do `worldserver\chunkgen.py`.
Pri `worlddata.py` vráť zmeny s komentárom `(04/12/2026) ... tunnel`, alebo vráť celý súbor z `before\worlddata.py`
(tým sa vráti aj nočné `urban`). Potom zvýš `GEN_VERSION`.

# Deň 4. 12. 2026: plynulosť (engine, nie je commitnuté)

7. **Cesty sa neprestavujú zbytočne** (`GXWorldStream.cpp`)
   - Prestavba všetkých ciest mesta trvá 70–165 ms na hlavnom vlákne.
   - Pri dobehnutí chunku sa prestavia, iba keď chunk leží v okruhu kreslených ciest (`kRoadRing`).
   - Pri pohybe kamery sa prestavia, až keď kamera prejde 3 chunky od poslednej prestavby (`kRoadMoveChunks`), nie pri
     každom chunku.
   - **Vrátenie:** `kRoadMoveChunks = 1` a podmienku `lateRoads` nahradiť `TRUE`.
8. **Meranie kreslenia** (`ZHE_DRAWLOG=1`, `Common/GXDrawCost.h`)
   - Raz za sekundu zapíše riadok `[ZHEDRAW]` s časom na display, logic, scene, terrain, roads, trees, water a horizon.
   - Bez premennej nerobí nič.

Meranie v Prahe (kamera sa sama posúva rýchlosťou 250 jednotiek za sekundu, ~60 s):

| Stav | Sekania nad 100 ms | Z toho prestavby ciest | Priemer |
|---|---|---|---|
| Pred úpravou | 36 | 22 | ~55 FPS |
| Po úprave | 13 | 6 | ~59 FPS |

- Kreslenie stojí ~14 ms CPU na snímku a logika ~2 ms.
- Ostáva prestavba ciest na pomocnom vlákne: väčší zásah do `W3DRoadBuffer`.
- Ostáva pathfinder pri posune okna, ~63 ms.

9. **Rovné pásy cez krajinu, „dva body cesty spojené k sebe“** (`W3DRoadBuffer.cpp`: `miter`, engine)
   - Príčina: kód EA spája okraje dvoch nadväzujúcich úsekov cesty v priesečníku ich nekonečných priamok.
     Pri takmer rovnobežných úsekoch alebo ostrom zalomení leží priesečník až kilometre ďaleko a pás cesty sa doň
     natiahol. Vznikol tak sivý pás so zvislými pruhmi natiahnutej textúry.
   - Oprava: priesečník ďalej ako 4 polšírky cesty od spoločného bodu sa nepoužije, úseky si nechajú vlastné
     kolmé konce.
   - Kontrola: po každom poskladaní ciest sa zapíše `[GXROADS] odd segment` pre každý úsek dlhší ako 1500 jednotiek
     alebo s vrcholom ďaleko od vlastných bodov.
   - Praha, rovnaká trasa: pred opravou 40 takých úsekov, po nej 0.
   - **Vrátenie:** v `miter` zmaž `&& nearJoint(pInt1)` (2×).

10. **Budovy už na okrajoch nemiznú** (engine: `GXWorldStream.cpp`, `GXWorldStream.h`, `GXWorldExploreMenu.cpp`,
    `Drawable.h`, `GameClient.cpp`)
    - Do 5 chunkov od kamery sú budovy skutočné herné objekty ako doteraz: dajú sa obsadiť a zničiť.
    - Ďalej, až po okraj oblasti, stojí iba model budovy (`Drawable` bez objektu):
      - bez logiky, hľadania ciest a tieňa a neukladá sa;
      - modely pribúdajú od najbližších, najviac 9000 (`kFarModelsMax`) a 48 za snímku.
    - Keď kamera príde, model sa v tej istej snímke vymení za skutočnú budovu. Keď odíde, model sa vráti.
      Zničená budova je aj z diaľky ruina.
    - Nový stav `DRAWABLE_STATUS_GX_STILL`: taký model sa aktualizuje iba na prvých 3 snímkach, potom sa už iba kreslí.
    - Menu, tlačidlo BUILDINGS: OFF / NEAR / WHOLE AREA (predvolené). Pre test `ZHE_FARBUILDINGS=0`.
      V čiernom svete (`VIEW_BLACK`) sa modely nekreslia, lebo by ukázali neprezreté miesta.
    - Praha, stojaca kamera, 9000 modelov: čas procesora na kreslenie +~0,5 ms (13,0–14,5 ms oproti 12,5–14,1 ms).
      Celkový čas snímky meranie nevie porovnať, lebo ho rušila iná záťaž počítača.
    - **Vrátenie:** v menu zvoliť NEAR, alebo v kóde zmeniť predvolené `buildingMode` na `BUILDINGS_NEAR`.

11. **Tmavé steny cez svahy, „stĺp“ zeme pod domom** (server: `worldserver/chunkgen.py`, `GEN_VERSION` 29)
    - Príčina: server zarovnával zem pod budovami a pod cestami.
      - Pod budovou zarovnával na výšku jej stredu, pri dlhej budove na svahu až o 16,5 m.
      - Pod cestou zarovnával na veľmi vyhladenú výšku, až o 11,5 m. Krajnica mala iba 1–3 bunky.
      - Na strmom svahu (Petřín) tak vznikali zvislé steny. Kreslia sa tmavo, preto vyzerali ako čierne pásy.
    - Výškové dáta sú čisté: profil cez Petřínsku rozhľadňu žiadnu vežu neukazuje.
    - Oprava:
      - Pad budovy pohne zemou najviac o 2,5 m (`PAD_STEP`). Na strmom svahu stojí dom trochu zapustený do svahu.
      - Lôžko cesty je najviac 2 m od skutočnej zeme v strede cesty (`ROAD_STEP`).
      - Krajnica sa rozširuje podľa výšky schodu, až o 6 buniek (`SHOULDER_GRADE` 0,5, `SHOULDER_MORE`).
      - Kde sa stretnú lôžka dvoch ciest (serpentíny), ich výšky sa miešajú podľa váhy. Predtým zvíťazila
        silnejšia cesta a medzi nimi ostal schod.
    - Meranie: 9 chunkov Petřína, nové bunky strmšie ako 45°.

      | | pady | cesty |
      |---|---|---|
      | pred opravou | 538 | 654 |
      | po oprave | 89 | 171 |

    - Generovanie je pomalšie o ~10 % (16 chunkov za 2,0 s oproti 1,8 s), iba na serveri. Čas snímky v hre sa nemení.
    - **Vrátenie:** `PAD_STEP` a `ROAD_STEP` = 1000, `SHOULDER_MORE` = 0.

12. **Ostrá hranica k horizontu** (engine: `GXWorldStream.cpp`: `placeFarModel`)
    - Príčina: vzdialené modely z bodu 10 stáli v plnej výške až po okraj oblasti. Pás na okraji (`GXHorizon`) však
      prelína do horizontu iba zem, a tak budovy kreslili cez krajinu ostrú čiaru.
    - Oprava: v posledných 2,5 chunkoch pred okrajom (`kFarSinkChunks`) sa model plynule zapúšťa do zeme o svoju
      výšku. Pri okraji je celý pod zemou.
    - Pri posune okna sa zapustenie počíta nanovo (`moveFarModels`). Model nemá logiku, takže to nič nestojí.
    - **Vrátenie:** `kFarSinkChunks = 0`.

13. **Strely v prvej osobe nevyletujú z hlavne viditeľnej zbrane** (engine: `Weapon.cpp` (hook `g_gxFireFX`),
    `GXUnitView.cpp` (`fireFX`))
    - Príčina: FireFX zbrane (záblesk, stopovka, nábojnice) sa robí na kosti zbrane modelu vojaka. V prvej osobe je
      model skrytý a obrázok zbrane kreslí HUD, takže efekt vychádzal z miesta mimo obrazu.
    - Oprava: v prvej osobe pre hraného pešiaka sa FX robí na lúči cez pixel ústia hlavne HUD (`kMuzzleDepth` 9 jednotiek
      pred okom), otočený k cieľu. Častice sú zmenšené (`kMuzzleFXScale` 0,12), lebo sú pri oku.
    - Overené (`logs\fp13-*.png`): 2D záblesk sedí na hlavni, stopovka letí od hlavne k cieľu, malý 3D odlesk je
      kúsok pred hlavňou na línii výstrelu.
    - **Vrátenie:** `g_gxFireFX = nullptr` (riadok v `GXUnitView::update`).

14. **Záseky pri prestavbe ciest** (engine: `GXWorldStream.cpp` (`collectRoads`), `W3DRoadBuffer.cpp`, `BaseHeightMap.cpp`)
    - Príčina: graf ciest (spoje, oblúky, križovatky) a vrcholy sa po každom posune stavali na hernom vlákne, 125–275 ms.
    - Oprava:
      - Graf stavia vlákno ciest (`W3DRoadBuffer::makeStreamGraph`, bez textúr). Hra si ho iba prevezme
        (`adoptStreamGraph`).
      - Vrcholy sa počítajú postupne, 3 ms za snímku (`preloadStreamGraphSome`, `kRoadPreloadMs`).
      - Výsledok starého okna sa zahodí (`m_roadEpoch`).
    - Meranie (Praha, okno 17, posun 600 j/s, 180 s):
      - záseky ≥200 ms klesli z 13 na 0;
      - najdlhší krok ciest klesol z 275 ms na 8,5 ms.
    - Overené (`logs\road4-*.png`): cesty sa po posune kreslia.

15. **Minimapa: 50 ms dvakrát pri každom posune** (engine: `GXWorldStream.cpp` (`composeMinimap`))
    - Príčina: voda, budovy a hlavne cesty (pečiatky kruhov) sa do obrázka 1024×1024 miešali na hernom vlákne.
    - Oprava: každý kus je príkaz v zozname v pôvodnom poradí. Príkazy sa roztriedia do pásov po 32 riadkoch a pásy sa
      kreslia paralelne (`gxParallelForEach`, multiplatformový pool enginu). Výsledok je pixel po pixeli rovnaký.
    - Meranie: 48–57 ms → 15–21 ms.

16. **Celý pathfinder pri každej zmene sady mostov** (engine: `AIPathfind.cpp` (`gxRebuildBridgeLayers`,
    `gxAllocateLayers`), `GXWorldStream.cpp` (`m_pathsFull`))
    - Príčina: nová sada mostov spúšťala celú prestavbu (30–45 ms, v Prahe 1–3× na posun). Most pritom mení iba
      prepojenia na nájazdoch.
    - Oprava: ak sa zmenili iba mosty, robí sa iba toto (~15 ms):
      - zrušia sa staré prepojenia;
      - vrstvy mostov dostanú bunky a klasifikujú sa;
      - prepočítajú sa zóny.
    - **Chyba nájdená popri tom:** mosty, ktoré pridal stream (`streamSetBridges`), nemali bunky vrstvy. `allocateCells`
      sa volala iba pri načítaní mapy, takže pathfinder cez ne neviedol žiadnu cestu. Teraz ich dostanú
      (`gxAllocateLayers`, aj pri plnej prestavbe).
    - Overené: Humvee prešiel cez Most Legií (`logs\drv9-*.png`).

17. **Posun okna: zničenie vzdialených modelov** (engine: `GXWorldStream.cpp` (`retireFarModels`, `flushFarDoomed`))
    - Príčina: modely chunkov, ktoré vypadli z okna, sa ničili naraz: 13–31 ms, s rastúcim počtom modelov viac.
    - Oprava: pri posune sa iba skryjú a ničia sa postupne, s limitom ~1,5 ms na snímku.
    - Meranie: pás posunu 23–41 ms → 11 ms; celý posun 80–98 ms → 62–72 ms.

18. **Nástroje merania**
    - `ZHE_DRAWLOG=1` vypisuje aj `[ZHESPIKE]`: rozpis jednej pomalej snímky (prah `ZHE_DRAWSPIKE`, 60 ms) vrátane
      `client` (`GameClient::update`).
    - `ZHE_TRACE` vypisuje rozpis pásu posunu (`shift strip`) a vrstiev mostov.
    - `tools\run-test.ps1` berie aj absolútnu cestu v `-Shot`. Predtým skript na nej spadol a hru nezastavil.

19. **Pathfinder pri posune: prekážky sa prenášajú, nekreslia celé nanovo** (engine: `AIPathfind.cpp`
    (`rebuildAfterWorldShift`, `gxRebuildIncremental`, `gxResetCells`, `gxNoteFootprint`), `AIPathfind.h`)
    - Postup: každá bunka prevezme, čo z nej footprinty urobili tam, kde bola pred posunom. Zem aj objekty sa posunuli
      o rovnaký celý počet buniek.
    - Nanovo sa zakreslia iba footprinty do 3 buniek od toho, čo je nové:
      - pás, ktorý prišiel, a okraj, ktorý odišiel;
      - nový terén (krátery, neskoré chunky: `gxUpdateTerrainRegion`);
      - mosty;
      - budova, ktorá zmizla, pribudla, pohla sa inak než okno alebo sa zrútila.
    - Každý footprint sa pamätá s polohou (`m_gxFoot`).
    - Medzi dvoma prestavbami sa označia ploty (nemajú prechod zúžení, výsledok závisí od poradia) a odobraté budovy.
      Pri prestavbe sa ich okolie prekreslí v poradí zoznamu objektov, presne ako pri plnej prestavbe.
    - `ZHE_PFCHECK=1`: po prenesenej prestavbe urobí aj plnú a vypíše bunky, v ktorých sa líšia. Praha: 1–9 buniek
      priechodných inak z 1,18 milióna (zaokrúhlenie polohy pri rasterizácii).
    - `ZHE_PFINCR=0`: plná prestavba ako predtým.
    - Meranie (Praha, okno 17): footprinty 19–27 ms → 5–7 ms (zakreslí sa ~700–900 z ~3100–3500 objektov). Logika
      posunu ~75 ms → ~62 ms.
    - Pri otočke kamery (návrat okna, objekty sa vracajú z parkoviska) sa prekreslí väčšina, ~31 ms.
    - Pamäť navyše: ~5 B na bunku (~6 MB pri okne 17).

20. **Atómovka dopadne tam, kam bola namierená, aj keď sa okno posunie** (engine: `UpdateModule.h`
    (`ProjectileUpdateInterface::gxShiftWorld`), `NeutronMissileUpdate.cpp`, `DumbProjectileBehavior.cpp`,
    `GXWorldStream.cpp` (`shiftWorld`))
    - Príčina: raketa si drží cieľ v súradniciach okna. Posun pohne zemou aj objektmi, cieľ však ostal, takže raketa
      dopadla o šírku posunu vedľa.
    - Oprava: pri posune sa posunie aj cieľ rakety, bod nad ním a červený kruh dopadu. Granáty a delostrelecké strely
      (`DumbProjectileBehavior`) majú teraz posunutú aj dráhu.
    - Overené: `ZHE_TESTSKYNUKE=10`, Praha, posun 300 j/s. Výstrel na 10495, dva posuny po 3840, dopad 2815, teda to
      isté miesto na zemi.
    - Navádzané rakety (`MissileAIUpdate`) na bod nie sú upravené. Väčšinou mieria na objekt, ten sa posúva sám.
21. **Stopy boja: spálená zem, pne, minimapa, a vo FrontLine krátery a vraky** (engine: `Weapon.h/.cpp`
    (`g_gxImpact`), `LifetimeUpdate.h/.cpp` (`g_gxKeepHulk`), `BaseHeightMap.h/.cpp` (`gxShiftScorches`),
    `GXWorldStream.cpp` (`impactHit`, `digDent`, `keepHulk`, `stumpData`, `composeMinimap`))
    - Výbušný zásah zeme (náboj, raketa, bomba, mína, Molotov) nechá spálenú stopu hry, ktorej veľkosť zodpovedá dosahu
      zbrane. Guľky, plamene, lasery a lúč ju nenechajú.
    - Hra drží 500 stôp; najstaršie miznú.
    - Pri posune sa stopy posunú so zemou. Predtým sa mazali alebo zostali na mieste okna.
    - Strom zvalený vlnou atómovky nechá spálený peň (`TreeBurnedStump`, community patch), a to aj po znovunačítaní.
    - Atómovka na minimape: červený pulz (radarová udalosť, 8 s) a trvalá čierna škvrna.
    - Len vo FrontLine (`lockedWindow()`):
      - Výbuch s dosahom ≥20 j vyhĺbi jamu (15–45 j, hĺbka 2,5–7 j; najviac 4 za sekundu). Pathfinder ju neprepočíta,
        lebo je plytká.
      - Vraky (`KINDOF_HULK`) ostanú stáť, najviac 150 naraz. Najstarší sa potom zaborí.
    - `ZHE_MARKS=0` vypne stopy, jamy aj vraky (pomôcka na testy).
    - Test FrontLine (Poltár, 400 jednotiek, 220 s):
      - Za 220 s pribudlo 200 stôp, 7 jám a 22 vrakov.
      - Snímka trvala v priemere 26 ms pri zapnutých stopách a 29 ms pri vypnutých. Rozdiel je v rozptyle meraní.
      - Záseky „whole pathfinder“ (60–90 ms) sú rovnako aj bez stôp. Prichádzajú z FrontLine, nie z tejto zmeny.
22. **Udalosti na mape** (engine: nový `GXMapEvents.h/.cpp`, `GXWorldStream.h` (`mapEvents`, `mapEventsOn()`,
    `enemyMap()`, `enemyMapArmy()`), `GXWorldStream.cpp`, `GXWorldExploreMenu.cpp` (WORLD: EVENTS), `CMakeLists.txt`)
    - Každých pár minút vznikne 0,6–1,6 km od hráča jedna z troch udalostí:
      - **Zostrelený pilot:** prvý tam = posádka sa pridá, +$500. Keď ho hliadka zajme, je to prehra.
      - **Nepriateľský konvoj:** zničiť nákladiaky do 5 min (+$1000). Inak prejdú.
      - **SCUD:** zničiť do 3 min (+$1500). Inak vystrelí na najbližšiu jednotku hráča.
    - Ohlásenie: radarový pulz, riadok hore (vzdialenosť, smer, čas) a značka nad miestom.
    - Výhra dá peniaze a XP blízkym jednotkám a zníži hrozbu. Prehra hrozbu zvýši (0–6), takže nepriateľ prinesie viac.
      Keď hráč odíde a miesto vypadne z okna, udalosť je prehratá a jej jednotky zmiznú, aj tie zaparkované.
    - Voľba WORLD → EVENTS: OFF / RARE (6–9 min) / NORMAL (3–5) / FREQUENT (1,5–2,5, naraz dve).
    - Nie vo FrontLine a nie v zombie režime (jeho mapa nemá stranu Enemy).
    - Voľný prieskum s udalosťami ide na variante mapy „CA“ (strana Enemy). Server ju pri prvom spustení s inou veľkosťou
      okna vyrobí, čo raz trvá dlhšie.
    - Pomôcky na testy: `ZHE_EVENTS=0..3`, `ZHE_EVENTS_FIRST=<s>`, `ZHE_EVENTS_KIND=pilot|convoy|scud`.
    - Overené (Poltár, voľný prieskum):
      - Pilota hliadka zajme.
      - Konvoj ide ~10 m/s a dôjde za ~150 s.
      - SCUD vystrelí na dozér 1,5 km ďaleko.
      - Výhry (hráč bojuje) automaticky overené nie sú.

23. **Zemné práce dózera** (engine: nový `GXTerrainWork.h/.cpp`; hostiteľ v `GXWorldStream.cpp` – `terrainRead`,
    `terrainWrite`, `terrainFinish`; hook `gxWorldTerrainInput` v `GameClient.cpp`; Q/E a nápoveda v `GXUnitView.cpp`).
    - **RTS:** keď je vybraný dózer (USA, Čína) alebo robotník GLA, nad pravou časťou ovládacieho panela sa objaví
      vlastný pásik TERRAIN s tlačidlami LEVEL, RAMP a X. Tlačidlá stavieb na paneli ostanú, kde boli.
      - LEVEL: ťahom sa označí obdĺžnik. Zarovná sa na výšku bodu, kde ťah začal, a okraje (3 bunky) prejdú do terénu.
      - RAMP: ťah z A do B. Rampa má 12,5 m na šírku, najviac 160 m na dĺžku a najviac 45 % sklon.
      - Shift zaradí úlohu do frontu. Pravé tlačidlo alebo Esc nástroj zruší. X zastaví zemné práce vybraných jednotiek.
      - Úloha sa odmietne pri vode, pod budovou alebo v nenačítanom teréne. Náhľad je zelený, alebo červený s dôvodom.
      - Dózer robí 60 j výšky za sekundu, robotník 24 (40 %). Robí sa tam, kde jednotky stoja, a jednotky samé chodia
        k bunkám, kde ostáva najviac práce. Nad miestom je obrys a percentá.
      - Na konci sa bunky zmenia na holú hlinu (`DirtMediumType1`, okraj je roztrhaný), stromy padnú a cesty sa
        prekreslia.
      - Pathfinder sa obnoví každé 2 s a na konci (`gxUpdateTerrainRegion`).
      - Rozkaz hráča (`getLastCommandSource()==CMD_FROM_PLAYER`) jednotku z úlohy uvoľní.
    - **RTS – DIG a WALL (6. 12.):**
      - DIG: ťah A→B vytvorí zákop 5 m široký s rovným dnom a násypom na ľavom boku. Krátky ťah vykope okrúhlu jamu
        s nízkym prstencom.
      - WALL: ťah A→B navŕši strmý val. Od výšky ~2,5 m je pre pathfinder zrázom (`PATHFIND_CLIFF_SLOPE_LIMIT_F`
        9,8 j na bunku), takže ho vozidlá neprejdú.
      - Koliesko počas ťahu nastaví výšku: LEVEL ±5 m od miesta začiatku ťahu (tým sa robí aj vyvýšená plocha), DIG
        hĺbku 0,5–5 m (predvolene 2 m), WALL výšku 1–5 m (predvolene 3 m).
    - **V-režim (radlica), prerobený 6. 12.:** dózer kreslí jazdou.
      - Prvá verzia s nákladom a sypaním podľa vlastníka „len ničí pozemok“, tak sa nahradila.
      - R prepína nástroj: UP → LEVEL → RAMP → TRENCH → WALL → UP. Q/E menia výšku o 0,5 m na jedno stlačenie (pri DIG:
        E hlbšie; pri RAMP sklon ±5 %).
      - RAMP: prejazd strmým kopcom, zem pod radlicou sa zrezáva alebo navŕši na zvolený sklon od pásov.
      - Dózer vo V-režime jazdí ručne (`GXUnitView`: W/S pozdĺž trupu, A/D otáčanie, `setPosition` bez pathfindera),
        takže prejde aj zrázom, ktorý si sám urobil. Zastaví ho len voda, budova alebo vozidlo.
      - Radlica reže len pri držanom ľavom tlačidle (`g_gxBladeHeld` v `GXUnitView.cpp`); s pusteným sa jazdí bez
        zmeny terénu. Test `blade` to obchádza.
      - Šírka: Ctrl + koliesko alebo Z / X, 0,5× – 3× (LEVEL/RAMP 4 – 24 m, zákop 2,5 – 15 m, val 4 – 24 m), každý nástroj
        svoju (`m_bladeWidth`).
      - Cesty a chodníky nad upravenou zemou miznú: bunky z `terrainFinish` idú do `m_earthCut` a `buildRoadSegments`
        z nich vyreže úseky (`RoadJob::cut`), podobne ako krátery. Prestavba ciest pri radlici každé ~2 s (na vlákne).
      - Stromy padajú v celom dosahu radlice (vzdialenosť od jej čiary + šírka kmeňa), takže sa dá stavať aj v lese.
      - LEVEL: rovný pás vo výške značky (zem pod pásmi pri zvolení LEVEL) s plynulými svahmi po bokoch.
      - TRENCH a WALL vznikajú vedľa dózera, naľavo.
      - Každá bunka si pamätá pôvodnú výšku, takže opakovaná jazda dá ten istý tvar.
      - Bunka sa zmení najviac o 3 j za prechod. Ukazovateľ je vľavo dole a okraje pásu sú vyznačené na zemi pred
        dózerom.
    - Rýchlosť (6. 12.): dózer 180 j/s, robotník 72 j/s, dosah 4,5 bunky (pôvodne 60 / 24 / 3,5). Úloha LEVEL
      26×50 buniek: z ~4 min na ~1 min; testovacia úloha LEVEL hotová za 31 s.
    - Náklady: zápis pod radlicou 0,00 ms; prepis s pathfinderom a hlinou každé 2 s 0,2–0,6 ms; úloha LEVEL 425
      buniek 0,07 ms.
    - Obmedzenia:
      - Bunka má 2,5 m, preto sú okraje hrubé.
      - Úpravy sa pamätajú len počas hry (`GXWorldStream::m_earthEdits`, `m_earthFelled`): chunk, ktorý vypadne a
        príde znova, dostane späť výšky aj hlinu (`earthRestore` v `applyTerrain` pred krátermi) a zvalené stromy sa
        nenakreslia (`earthFelledTree` v `rebuildTrees`). Po reštarte hry zmiznú – uloženie na world server ešte nie je.
        Pamäť: celý chunk (výšky + zem) na každý upravený chunk; obnova je overená len kompiláciou, nie testom.
      - Hlina sa v RTS úlohách nebilancuje.
      - Robotník GLA vo V-režime (lopata) ešte nie je.
      - iPad nemá dotykové ovládanie.
    - Pomôcky na testy: `ZHE_EARTHWORKS=0` (vypnuté), `ZHE_EARTHTEST=level|ramp|blade` (`blade` s `ZHE_UNITVIEW=1`, `ZHE_UNITVIEW_FLY=30` a `run-test.ps1 -Place`: LEVEL 20–26 s, RAMP 26–32, WALL 32–38, DIG 38–44 s).
24. **Krátery z bitky** (FrontLine a každý režim s pevným oknom; `GXWorldSettings::battleCraters`, `cratersOn()`;
    menu FRONTLINE: BATTLE CRATERS, `ZHE_FLCRATERS=0|1`). Nahrádza staré plytké jamky (`digDent`, max 4/s, zvyšok zahodený).
    - Každý výbuch na zemi (strela, raketa, bomba, mína) ide do fronty `m_battleQueue`, nič sa nezahodí (strop 512).
      Hĺbi sa 6 za logický snímok (`battleCratersUpdate`).
    - Polomer 8 + 0,6 × dosah zbrane (strela tanku ~4 m naprieč, delostrelectvo 10 – 15 m, bomba do ~28 m), hĺbka
      pätina polomeru, 0,5 – 1,75 m.
    - Na vlastníkovo želanie („nie 5 m, hladšie, 6 rakiet King Raptora na jedno miesto robí ostrú jamu“): miska sa
      kladie voči pôvodnej zemi (`m_battleOrig`), zásah do kráteru ho prehĺbi len o 15 %, spolu najviac 1,75 m, okraj
      najviac 0,5 m; po vyhĺbení jeden krok vyhladenia.
    - Čierna stopa (`addScorch`) sa kladie až po vyhĺbení, v tej istej snímke, takže leží na novej zemi. Hlina
      (`DirtMediumType1`, ako okraj atómovky; predtým `DirtMediumType2`) sa zapíše hneď len do buniek kráteru (`streamWriteGround` 1×1 + `streamBlendGround` na jeho
      obdĺžnik, nie celý chunk) a nakreslí sa s výškami v tej istej prestavbe (`m_terrainNow` obíde 0,25 s dávkovanie).
    - Pri budovách sa kráter stráca (15 j od pôdorysu). Jednotky ostávajú na zemi.
    - Čierna stopa pokryje kráter (1,3 × jeho polomer, najviac 70 j). Vrakov ostáva vo FrontLine 600 (predtým 150),
      potom najstarší zapadnú. Čiernych stôp hra drží najviac 500 (jej vlastný strop), hlina pod nimi ostáva.
    - Vraky väčšiny tankov (`DeadCrusaderHulk` a pod.) majú vo fyzike `KillWhenRestingOnGround = YES`: fyzika ich
      zabila hneď po dopade a zapadli pod zem skôr, než prišiel `LifetimeUpdate`. `PhysicsUpdate.cpp` sa teraz pýta aj
      `g_gxKeepHulk`; `keepHulk` je opakovateľný (`m_keptSet`). Pozor: vrak nemá vlastné telo, `InactiveBody` ho od zrodu označí za mŕtveho (`isEffectivelyDead`), preto sa to nesmie kontrolovať; najstaršie zabité nad strop sú v `m_hulksLetGo`.
    - Veľké krátery (polomer ≥ 14 j) prerušia cesty (`m_earthCut`) a zvalia stromy. Hlboké (≥ 6 j) idú raz za
      sekundu do pathfindera.
    - Cena: hĺbenie najviac ~0,6 ms za snímku (`ZHE_CRATERLOG=1`). Čas snímky v troch behoch (400 jednotiek, 220 s)
      kolísal 38 – 66 ms aj bez kráterov, rozhoduje kreslenie. Vizuálne v teste nepotvrdené (kamera mimo boja).

Čo ostáva (Praha, okno 17, posun 300 j/s; záseky ≥200 ms žiadne):
- **Posun okna 62–72 ms** (raz za ~2–3 s pri rýchlom posune).
  - Najväčšia časť je pathfinder: ~35 ms, z toho footprinty 15–30 ms a zóny 12 ms. Ďalšie je pás terénu 11 ms a
    posun výšok 8 ms. Zvyšok logiky po posune pridá 15–25 ms.
  - Footprinty sa už prenášajú (bod 19). Zostávajú zóny ~12 ms a zvyšok logiky po posune.
- **Bežná snímka v Prahe s oknom 17:** ~22–25 ms. Je obmedzená kreslením: scéna ~30 ms v ťažkých snímkach, stromy a
  voda po posune.

25. **Ikony jednotiek len zblízka, bez „wall hacku“ v pohľade z jednotky** (6. 12., `W3DView.cpp`, `W3DScene.cpp`)
    - Zdravie, „Building: x %“, „Lv“, popisky: nie vo vzdialenom pohľade a na orbite (viseli nad zemeguľou) a nie nad
      `kIconsMaxHeight` = 1500 j (~375 m) RTS kamery. Z kamery jednotky (`gxCameraEye`) sa výška RTS kamery neberie.
    - Siluety jednotiek za budovami (`m_enableBehindBuildingMarkers`) sú v pohľade z jednotky (1. aj 3. osoba) vypnuté,
      v RTS ostávajú.

26. **SATELLITE FROM 2,6 / 4,5 km** (6. 12., WORLD záložka; `GXWorldSettings::farViewHigh`, `GXHorizon::setFarViewHigh`)
    - Vysoká: vzdialený pohľad 12 000–18 000 j namiesto 6 000–10 500. Najdrahšia snímka hry (celé okno v detaile). iPad
      predvolene nízka, ostatné vysoká. `ZHE_FARVIEW_HIGH=0|1`.
27. **Atómovka: hlina až po čiernej stope** – VRÁTENÉ na žiadosť majiteľa (výsledok sa mu nepáčil); `groundAt` ostáva 0 (hlina hneď), rýchlosť stopy a padanie stromov pôvodné. (6. 12.) – `Crater::groundAt`: výšky hneď, hlina (`craterChunk`, poradie cez
    `Chunk::cratersGroundDone`) až keď je čierna stopa celá + `kCraterGroundHold` 2 s (`craterGround` prepíše chunky).
28. **FrontLine: odpoveď na zásah** (6. 12., `GXFrontLine::onDamaged`) – nie len zďaleka: každý zásah, na ktorý jednotka
    už neútočí (`isAttacking`); s ňou až 5 susedov do 150 m, pauza 4 s.
29. **FrontLine: dostrel a dohľad 1,5×** (6. 12.) – `GXUnitLevels::setRangeScale` (bonus RANGE; zbrane s dosahom
    ≥ 600 j – delostrelectvo, superzbrane – ostávajú), `GXFrontLine::widenSight` (vision aj shroud raz na jednotku).
    Neoverené: výkon pri 400+ jednotkách (hľadanie cieľov ~2,25× plochy), rakety s krátkym palivom.
30. **Stromy UNLIMITED až po okraj okna** (6. 12., `W3DTreeBuffer.h`: `GX_TREE_MAX_TREES` 64 000, `GX_TREE_MAX_BUFFERS` 48;
    iPad 32 000 / 12; `m_areaPartition` Int; `rebuildTrees`: za `kTreesFullRing` riedenie, len ak sa nezmestia).
    - Poltar, okno 25: 61 783 stromov (zmestia sa celé), z RTS kamery ~20 800 viditeľných.
    - Meranie 1600×900: 32 bufferov ~18 ms/snímka (3 638 stromov nenakreslených), 48 bufferov ~20–22 ms, všetky.
31. **Atómovka, druhé kolo** (5. 12.; logika výbuchu a vĺn nezmenená).
    - Hríbik (`skynuke.ini`): klobúk 1900 (bolo 1300), obláčiky ~35 % väčšie, 40 s; ohnivá guľa 8 s; base surge rýchlejší
      a hustejší. `LightPulse` (oranžové svetlo na zemi 2,5 s). `GEN_VERSION` 30.
    - Spálená zem sa maľuje s vlnou: `GXWorldStream::craterGroundStep` (každý 2. snímok pás medzi minulým a súčasným
      dosahom, 60 jednotiek za okrajom čiernej stopy; blend po dlaždiciach 32, prekreslenie po 64). `Crater::groundPainted`
      nahradil `groundAt`; zóny vytiahnuté do `craterZoneClasses` / `craterCellClass` / `craterZoneRank`.
    - Čierna stopa (`BaseHeightMap.cpp`): mriežka 96 buniek pre najnovšiu (staršie 64/48/32 podľa miesta - 16-bitový
      index buffer, `Draw_Triangles` má `unsigned short`), výška len v polovici bunky - prilieha ku kopcom.
    - Biely záblesk: `ScriptEngine::gxFlash` (fade obrazovky ako CAMERA_FADE_ADD), sila podľa vzdialenosti pohľadu
      (plná do 4 km, nič od 20 km a z vesmíru).
    - Test Poltár 1600×900: bez nových hitchov počas maľovania; po výbuchu ~28 ms/snímka (častice; ranné meranie 35–40 ms).
    - Oprava (majiteľ: „maľovanie stále rýchlejšie ako tlaková vlna“): čierna stopa rástla ~1520 j/s s náskokom 0,25 s.
      Teraz stopa aj hlina idú presne s vlnou ničenia (`craterWaveReach`: 210 + 1050·(t − 0,25)), hlina 120 j za ňou.
      Klobúk hríbika: rodí sa z ohnivej gule, vyletí nahor a von a zabrzdí (damping 0,992) na ~3,3 km. `GEN_VERSION` 31.
      Stromy padajú stále podľa pôvodného vzorca 1050·(t + 0,25), teda ~470 j pred vlnou (nemenené).
    - Klobúk znížený na ~1,5 km (širší, plochý, drift 0,2), stĺp do ~1,6 km (drift 2,6) - z hernej kamery ho vidno.
    - Radiácia: 23 malých mlák `EARTH_RadiationPatch` (110 j, 20 dmg / 0,75 s, vzhľad hernej strednej mláky, +8 j nad
      zemou) namiesto 9 veľkých - veľká rovná mláka sa v miske krátera strácala pod jej stenami.
    - Spätný vietor (video majiteľa): `EARTH_NukeInflow` - od 3 s tmavý prach pri zemi ~2,2 km okolo sa 12 s ťahá k stĺpu.
      `GEN_VERSION` 32.
    - VRÁTENÉ (majiteľ: „vôbec nie podľa mojich predstáv, včera bola atómovka najzaujímavejšia, mala aj prstenec“):
      `skynuke.ini` je znova presne včerajší (z `gamedata/Maps/WorldExploration17/map.ini`, 4. 12. 13:56) - klobúk,
      stĺp, ohnivá guľa, prstenec, 9 pôvodných mlák; preč sú malé mláky (oranžové aditívne svetlo im svietilo na budovy
      zo všetkých strán), spätný vietor, LightPulse. Dnešná verzia ini v scratchpade `skynuke_dnes_zalohy.ini`.
      Engine ostáva: stopa a hlina s vlnou, jemná stopa, biely záblesk. `GEN_VERSION` 33.
    - Na včerajšom základe (majiteľ: klobúk vysoko, stĺp hrubý, klobúk ani prstenec nevidno): klobúk drift 1,5 (bol 5) -
      ~150 m pri zrode, ~800 m na konci; stĺp tenší (kruh 220, obláčiky 20-30, drift 2,5); nový `EARTH_NukeCollar` -
      žiariaci prstenec pod klobúkom (aditívny, 450 j, stúpa s ním). `GEN_VERSION` 34.
    - Test majiteľa: prvý odpal bez klobúka (FPS 13 - LOD a limit častíc preriedili klobúk, ktorý sa rodí za 0,5 s),
      prstenec zubatý (EXCloud01 aditívne = štvorce). Klobúk, stĺp, prstenec, ohnivá guľa: `ALWAYS_RENDER`; prstenec
      na `EXexplo03.tga`; stĺp drift 3 a 900 snímok (~900 m, dosiahne klobúk). `GEN_VERSION` 35.
      Limit: ALWAYS_RENDER obchádza limit častíc aj na slabých strojoch (iPad) - ~1000 častíc navyše na pár desiatok s.
32. **Pohľad z jednotky bez cudzích ikon; HUD zbraní podľa zbrane** (5. 12., `W3DView.cpp`, `GXUnitView.cpp`)
    - Kým je aktívny pohľad z jednotky (`gxCameraEye`), `drawIconUI` sa nekreslí nikomu: level, „Building“, zdravie, žlté
      čiarky munície. Vlastné zbrane sú na HUD vpravo dole.
    - Riadky HUD lietadla sa volajú podľa zbrane (MISSILES / ROCKETS / BOMBS / GUN, terciárna s [F]) - Raptorove rakety
      boli „GUN“.

## 33. SATELLITE FROM 4.5 km had no effect (5. 12.)
- Cause: the world's camera ceiling is 5400 units (~1.35 km). Past it the wheel only raises the orbit (GXHorizon::orbitWheel), and the
  near scene stays at the ceiling. With the far view starting at 12000 (3 km), several wheel notches changed nothing on screen.
  The log confirmed it: "far view fading in at 12350".
- Fix (GXWorldStream.cpp): `worldCeiling(settings)` returns 18000 (4.5 km, the far view whole) for SATELLITE FROM 4.5 KM outside the
  conquest, and 5400 otherwise. Free camera: max(8000, that).
- Limit: from 1.35 to 4.5 km the near world is drawn whole (all chunks, buildings, trees): heavier frame time. That is why it is the
  setting, with 2.6 km (default, iPad) unchanged.

## 34. Mushroom over the satellite view, and the black wedges (5. 12.)
- Particles over the far view: `GXHorizon::drawParticles` (doParticles + sorting flush).
  - In the full far view, `drawFarView` draws them before the clouds, except from space.
  - During the fade, the scene leaves them out (`setParticlesLate`, W3DScene checks it before `DoParticles`), and W3DView draws
    them after `drawFarViewOver`, so the overlay does not cover them.
  - The owner confirmed the mushroom shows.
- W3DView `getDesiredTerrainDrawSize`: in World Exploration (`GXHorizon::isActive()`) the terrain is drawn whole, because the
  square was centred ahead of the pivot.
  - Not via `m_drawEntireTerrain`: that also sets a 100k far plane and the water sky.
  - It does NOT fix the dark wedges outside the window at the bottom corners during the fade (logs\farnuke1 n-90, n-100).
- Diagnostics:
  - New test aid `ZHE_LEVELTINT=1`: level 0 red, level 1 blue, the rest green.
  - Full far view (logs\tint1): no holes.
  - The wedges appear only while fading (scene + overlay).
  - `ZHE_CAMHEIGHT` does not hold the camera, and `ZHE_FARFADE=0.5` at the start was inside clouds (logs\tint2). We need a test aid
    that holds the camera height.

## 35. Čierne kliny pri oddialení (05. 12. 2026) – stav pre pokračovanie

- **Opravené (bočné kliny):** `gxDrawUnderworldFloor` (W3DScene.cpp) kreslil hĺbkovú podlahu ±200 km v z = -100. Vzdialená
  krajina sa kreslí na najvzdialenejšiu hĺbku (viewport z 1..1), preto ju podlaha všade v dosahu far plane zablokovala.
  Keď je `GXHorizon::isActive()`, podlaha pokrýva iba rozsah mapy (`TheTerrainLogic->getExtent`). Otestované: kliny po stranách zmizli.
- **Ešte otvorené (tmavý pás pod južným okrajom mapy):** hĺbku tam zapisuje niečo v `HeightMapRenderObjClass::Render` ZA
  `renderHorizonEdge`: prechod shroudu (`renderTerrainPass` s `Peek_Additional_Pass(0)`), `drawWaypoints` alebo `renderBibs`.
  Najpravdepodobnejšie shroud. Bisekcia (ZHE_FARDBG): 11 pred terénom OK, 12 po hlavnom prechode OK, 13 pred shroudom OK,
  10 po teréne + podlahe ZLE, 7 (vymazanie Z pred far land) OK. Ďalší krok: test 14 hneď za shroud prechodom; potom opraviť
  (napr. shroud prechod bez zápisu hĺbky, alebo far land kresliť skôr). Pozor: kliny boli vidno aj vo FrontLine.
- **Testovacie pomôcky na odstránenie po oprave:** ZHE_FARDBG 3/5/6/7/9/10/11/12/13 (W3DWater.cpp, HeightMap.cpp,
  W3DScene.cpp, GXHorizon.cpp), ZHE_HOLDHEIGHT (GXWorldStream.cpp), ZHE_LEVELTINT. Bez env premenných nerobia nič.
- Test: `ZHE_FARVIEW_HIGH=1 ZHE_HOLDHEIGHT=14500 ZHE_CLOUDS=0`, run-test Poltar, Window 25, snímka 95 s. Výsledky: `logs\fixd*`.
- **Čaká:** vizuálny test plynulého záblesku atómovky (ZHE_TESTSKYNUKE), návrh lepšej oranžovej žiary, plán úprav terénu
  (TERRAIN/LEVEL/RAMP/DIG/WALL) pre FrontLine. Nič z tohto nie je commitnuté.

## 36. Atómovka NASÁVANIE, život nad zameranou jednotkou vo V (07. 12. 2026)

- Menu pred hrou, záložka FRONTLINE: tlačidlo `NUKE: CLASSIC / SUCTION` (`GXWorldSettings::nukeStyle`, env `ZHE_NUKESTYLE`).
  Platí v každom režime. `skyNukeUpdate` pri dopade zahrá `EARTH_FX_SkyNukeClassic` alebo `EARTH_FX_SkyNukeSuction`
  pri `g_gxFXScale` 5. `EARTH_FX_SkyNuke` má teraz len spoločné časti (záblesk, vlny, prízemná vlna, radiácia).
- Nasávanie (skynuke.ini, `EARTH_NukeS*`, všetko ALWAYS_RENDER, bez limitu): ohnivá guľa, oheň meniaci sa na dym,
  plný klobúk (nie dutý), široký stĺp (polomer 450), prstenec dymu 1,8 km nasávaný ku stĺpu, oranžová žiara zeme.
  Majiteľ: „uchvatné“, ale stred klobúka bol prázdny a stĺp úzky – opravené (`IsHollow = No`, stĺp širší). Netestované
  po poslednom zjemnení žiary zeme (bola biela). Na päte stĺpa bol vidieť tmavý guľatý chumáč – treba overiť.
- Horiace budovy: `hurtAroundBlast` podpáli každú tretiu zasiahnutú budovu v bližšej polovici pásma, najviac 12 na výbuch
  (`EARTH_BuildingFire` = FirestormSmall + dym, 40–70 s). V teste nebolo vidno, či vznikli – overiť.
- Režim V: nad jednotkou pod zameriavačom (alebo zamknutým cieľom lietadla) je pás života, meno a body života, drží 1 s.
- GEN_VERSION 39.
- **Otvorené:** „kocka“ po dopade rakety vo V (majiteľov obrázok: dym s rovnými hranami za tankom) – nepreskúmané.
  Spodný pás pri oddialení (bod 35).

## 37. Atómovka: rozplynutie klobúka, ohnivá vlna, oheň ako z Inferna, prepínač v DEV (7. 12.)

- **Prepínač NUKE: CLASSIC / SUCTION** sa presunul zo záložky FRONTLINE do záložky **DEV** (`GXWorldExploreMenu.cpp`, `at(3)`).
- **Klobúk prestal odlietať do neba.** Predtým stúpal konštantnou rýchlosťou (drift Z 1,8 × 2400 snímok, asi 4900 jednotiek).
  - Teraz stúpa tlmenou rýchlosťou (`VelCylindricalNormal 0.5–0.6`, ×5 cez GXFXScale, tlmenie 0.998) s malým driftom Z 0.2. Vrchol je asi 2600 jednotiek.
  - Stĺp je nastavený rovnako (tlmenie 0.997, drift Z 0.9), takže končí pod klobúkom.
  - Vietor ťahá klobúk na východ (drift X 0.35). Farba klobúka bledne do sivej a klobúk žije 3000 snímok.
  - Po 20 s sa okolo klobúka zrodí široký bledý závoj `EARTH_NukeSCapVeil`, ktorý sa rozplýva.
- **Ohnivá vlna** (pre obe atómovky v `EARTH_FX_SkyNuke`):
  - prstenec `EARTH_NukeFireRing` z textúry EXFireRing.tga, položený na zemi a rastúci až na veľkosť dosahu výbuchu;
  - stena plameňov `EARTH_NukeFireWave`: 280 častíc, smer von, asi 25 jednotiek za snímku so spomaľovaním;
  - za stenou dym `EARTH_NukeFireWaveSmoke`.
- **Oheň ako z Inferna a MiGov.** Retailový FireFieldSmall (overené v INIZH.big) používa InfernoCannonFire, InfernoCannonFlare a InfernoCannonRing.
  - Nové systémy `EARTH_NapalmBurn` a `EARTH_NapalmGlow` sú ich kópie, ktoré horia stále (`SystemLifetime 0`). Zapália sa s oneskorením 1,5–3 s.
  - `EARTH_BuildingFire` ich používa namiesto FirestormSmall (to bola len slabá iskra).
  - Nový objekt `EARTH_NukeGroundFire`: engine ich položí 18 po výbuchu na špirálu so zlatým uhlom, bez náhody (`skyNukeUpdate`). Horia 30–60 s a sú doplnené do zoznamu na zarovnanie k zemi po vyhĺbení krátera.
- Vtok dymu je svetlejší a pôsobí ako prach, takže zhora už nie je čierny kotúč.
- `GEN_VERSION` 40. Nič z toho zatiaľ nebolo vizuálne otestované.

## 38. Guľomet lietadla bez zamknutého cieľa nedával poškodenie (7. 12.)

- **Príčina:** Lietadlo vo V strieľalo bez zamknutia cieľa pravým tlačidlom len do bodu (`if (airborne) target = locked;`). Comanche20mmCannonWeapon nemá projektil a jeho `PrimaryDamageRadius` je 0, čo znamená, že zasiahne iba zamýšľanú obeť. Výstrel do bodu preto nikomu neublížil.
- **Oprava** (`GXUnitView.cpp`): Pri zbrani bez projektilu lietadlo bez zamknutia strieľa na jednotku pod zameriavačom. Ak pod ním žiadna nie je, strieľa na najbližšieho živého nepriateľa do 30 jednotiek od miesta, kde zameriavač mieri na zem.
  - Rakety letia naďalej do bodu.
- Netestované v hre.

## 39. Atómovka: prachový opar (7. 12.)

- `EARTH_NukeDustHaze` (skynuke.ini, v `EARTH_FX_SkyNuke`, oneskorenie 900 ms): nízky okrový opar nad celou oblasťou výbuchu (polomer 1900). Asi 270 veľkých obláčikov, ktoré žijú 80 s.
  - Vietor ho unáša, postupne bledne do sivej a rozplynie sa.
  - Priorita AREA_EFFECT, takže hra môže obláčiky preriediť a frame time nezaťaží.
- GEN_VERSION 41. Netestované.

## 40. Atómovka: zvuková vlna – kupola, výbuch pri príchode vlny, otras a zvlnenie obrazu (7. 12.)

- **Kupola `EARTH_NukeSoundDome`** (skynuke.ini, v `EARTH_FX_SkyNuke`): jeden výbuch 500 slabých bledých obláčikov na dutej guli, iba nad zemou.
  - Rozpína sa rýchlosťou 9.34 × GXFXScale 5, teda 46,7 jednotky za snímku (1400 za sekundu).
  - Obláčiky rastú spolu s kupolou, takže zostáva celistvá. Za 200 snímok (asi 2,3 km) zoslabne.
- **Zvuk a otrasy:** Zo `EARTH_FX_SkyNuke` som odstránil `Sound ExplosionNeutron` a `ViewShake`, takže ich už nespúšťa záblesk.
  - `GXWorldStream::soundWavesUpdate` sleduje vlnu (`m_soundWaves`, plní ju `nukeDetonated`) rýchlosťou 1400 jednotiek za sekundu herného času. Spomalenie ju preto natiahne rovnako ako ostatné efekty.
  - Keď vlna dorazí k oku (`get3DCameraPosition`), zaznie ExplosionNeutron pri poslucháčovi s hlasitosťou 0,25–1 podľa vzdialenosti a kamera sa zatrasie: SEVERE do 4000, STRONG do 9000, NORMAL do 16000, inak SUBTLE.
  - Nastane aj zvlnenie obrazu. Nad 25 000 jednotiek alebo pri pohľade z vesmíru sa nedeje nič; z výšky tam znie vlastné dunenie `gxAudioDistantBlast`.
- **Zvlnenie** (`W3DWorldSeam::rippleArm` a `ripple`): využíva šev medzi svetom a HUD, ten istý, cez ktorý ide upscaler.
  - Od dopadu sa svet na 40 s kreslí cez šev aj pri vypnutom upscaleri, pri 100 % a s bilineárnym skladaním. Stojí to jednu kópiu celej obrazovky navyše. Ciele sa tak vytvoria už pri dopade, nie v snímke, keď zvlnenie začne.
  - Pri príchode vlny sa svet kreslí na mriežke 48 × 27, ktorej UV posúva pás so sínusovou vlnou. Pás prebehne obrazovkou smerom od výbuchu za 0,9 s reálneho času. Amplitúda je asi 7 px pri 1080 riadkoch, zmenšená podľa vzdialenosti, a v závere slabne.
  - HUD sa nevlní. Pri aktívnom skriptovom filtri pohľadu sa zvlnenie neukáže, lebo šev je vtedy obídený.
  - Funguje na všetkých zariadeniach (klasické aj natívne), lebo kreslí rovnakým `DrawPrimitiveUP` ako bilineárne skladanie.
- GEN_VERSION 42. Netestované v hre.

## 41. Atómovka po teste majiteľa (7. 12.): tenší stĺp, dym pri zemi, budovy horia ako po MiGoch

- **Stĺp bol príliš hrubý.** Moja zmena z bodu 37 (SizeRate 1,5–2 a útlm 0,995) nafúkla obláčiky asi na 1750 jednotiek, a preto vznikla hnedá „banka“. Nové hodnoty: Size 30–40, SizeRate 0,5–0,7, útlm 0,99, polomer 250 (ColumnFire 110).
- **Dym a prach ostávajú pri zemi.**
  - `EARTH_NukeDustHaze` už nestúpa: drift Z 0, žije 3600 snímok.
  - Nový `EARTH_NukeGroundSmoke` (v `EARTH_FX_SkyNuke`, oneskorenie 1500 ms): tmavý dym sa valí po zemi od výbuchu von. Žije asi 2 minúty a postupne bledne. Priorita AREA_EFFECT.
- **Biely kotúč na zemi:** `EARTH_NukeSGroundGlow` mal naraz okolo 800 aditívnych sprajtov, ktoré sa sčítali do bielej. Teraz má asi desatinu a tmavšie farby.
- **Budovy horia ako po MiGoch** („červený plameň, nie modrý“). Overené v INIZH.big:
  - MiG napalm (NapalmMissileWeapon) vytvára FireFieldSmall, teda Inferno oheň. Black Napalm vytvára FireFieldUpgradedSmall, ktorý je modrý.
  - Červený vysoký plameň patrí ohnivej búrke MiGov: FireStormMain plus FireStormMainEmbers.
  - Nový `EARTH_BuildingFirestorm` je jej menšia, trvalá kópia a `EARTH_BuildingFire` ho teraz používa spolu s NapalmBurn a dymom.
  - `EARTH_NapalmGlow` je červenší.
- GEN_VERSION 44. Netestované.

## 42. Prach mizol za pár sekúnd, ohne vyzerali ako nepriehľadná hmota (7. 12., test majiteľa)

- **Príčina:** Hra má limit častíc `MaxParticleCount 2500` (`ParticleSys.cpp:2048`). Nad ním `removeOldestParticles` maže najstaršie častice s nižšou prioritou. Prach a dym s prioritou AREA_EFFECT boli práve tie najstaršie, kým asi 3000 častíc nasávania (ALWAYS_RENDER, mimo limitu) tlačilo počet nad limit.
- **Oprava:**
  - `EARTH_NukeDustHaze` a `EARTH_NukeGroundSmoke` majú prioritu ALWAYS_RENDER. Prach žije 4500 snímok.
  - Ohne majú prioritu CRITICAL a sú menšie a redšie, aby sa nezlievali do jednej hmoty: NapalmBurn s 2 časticami za snímku, veľkosť 15–40; BuildingFirestorm s 1 časticou za snímku, veľkosť 25–55, tmavšia farba.
  - Budova horí 90–150 s.
- **Engine** (`hurtAroundBlast`):
  - Horí každá tretia zasiahnutá budova v celom dosahu, najviac 14.
  - Každá dostane dva ohne posunuté po svojom pôdoryse (±45 % hlavného a ±30 % vedľajšieho polomeru).
- GEN_VERSION 47. Netestované.

## 43. Atómovka bez limitov (7. 12., majiteľ: „odstráň všetky tieto limity pri atómovke“)

- Všetky vlastné systémy `EARTH_*` v skynuke.ini majú prioritu ALWAYS_RENDER. Zmenené: BaseSurge, Flare, NapalmBurn, NapalmGlow, BuildingFirestorm.
- Pôvodné systémy hry, ktoré atómovka používa, sú skopírované ako `EARTH_U_<meno>` s prioritou ALWAYS_RENDER a odkazy na ne sú prepísané. Ide o vlny NukeBlastWave, NukeShockwave a NukeShockwaveInverted, ďalej NukeRadiationInitial, NukeMushroomRing, ohne a dym kráterov a budov (FireFactionLarge, Smoldering*) a FireStormMainEmbers. Tieto častice sa nepočítajú do limitu 2500 a hra ich nikdy nepreriedi.
- Engine: horiacich budov už nie je najviac 14. Horí každá tretia zasiahnutá budova v celom dosahu. 18 ohňov na zemi zostáva.
- Cena: najdrahšie chvíle hry. Na slabom stroji (iPad) pri atómovke klesne frame time. Majiteľ to vedome chcel.
- GEN_VERSION 48. Netestované.

## 44. Atómovka nižšie a klobúk bez „pečiatky“ (7. 12., test majiteľa)

- **Nižší hríb:** Vrchol klobúka je asi 1700 jednotiek, predtým asi 2600. Klobúk má VelCylindricalNormal 0,30–0,36 a drift Z 0,10. Stĺp má VelOutwardOther 0,35–0,40 a drift Z 0,5. Závoj je o 250 nižšie.
- **Klobúk:** Obláčiky sú menšie (konečná veľkosť asi 700, predtým asi 1500) a je ich 130.
  - Pribudol druhý klobúk `EARTH_NukeSCapB` s textúrou EXSmokNew1 a 140 menšími obláčikmi s väčším rozptylom farieb, aby sa jedna textúra neopakovala ako pečiatka.
  - Obláčiky sa otáčajú rýchlejšie.
- **Prach je hustejší:** alfa 0,5 a 4 obláčiky v jednej dávke.
- **Otvorené:** Majiteľ píše, že „pôvodné oblaky z hry sú ako textúra na jedno kopyto“. Môže myslieť tiene oblakov na zemi, ktoré používajú TSCloudMed.tga ako dlaždicu (`GXHorizon::cloudShadowFor`), alebo dym klobúka. Treba to s ním overiť.
- **Otvorené:** Majiteľ píše, že častice „miznú“, a nie je jasné, ktoré. Prach a dym sú už ALWAYS_RENDER s životnosťou 150 s.
- GEN_VERSION 49. Netestované.

## 45. Tiene oblakov na zemi bez pôvodnej mapy hry (7. 12.)

- Majiteľ potvrdil, že mu vadia tiene oblakov na zemi, ktoré pôsobia ako jedna opakovaná textúra.
- Príčina: pôvodná mapa oblakov hry (TSCloudMed.tga, posúvaná dlaždica) sa kreslila popri vlastných tieňoch modu.
- Oprava: `BaseHeightMapRenderObjClass::useCloud()` v `BaseHeightMap.cpp` vracia FALSE, keď platí `GXHorizon::isActive()`.
- Zostávajú len tiene modu z reálnych oblakov (`GXHorizon::cloudShadowFor`). Pri zemi nie sú žiadne, lebo tak si to majiteľ skôr vybral.
- Skompilované, nestagované (hra bežala).

## 46. Nasávanie nižšie a širšie, zvuk a otras pri zvukovej vlne (7. 12., test majiteľa)

- Majiteľ: „nasávanie príliš vysoké, nižšie a viac zo šírky, začiatok efektu super“.
  - `EARTH_NukeSInflow`: polomer 2800 (predtým 1800), VelOutward -1,56 až -2,05, takže dym končí 300 až 900 od päty stĺpa. Predtým sa nakopil v strede do vysokej gule.
  - Drift Z 0,04 (predtým 0,30), VelOutwardOther 0,01–0,03.
  - Menšie obláčiky (Size 28–40, SizeRate 0,6–0,9), 12 v jednej dávke.
- Majiteľ: „nech viac zatrasie obrazom a v momente, keď zatrasie, nech už počuť výbuch“.
  - Príčina zvuku: ExplosionNeutron hral na zemi pod pohľadom, no poslucháč je v open worlde v kamere. Útlm vzdialenosti (`gxDistanceGain`) z neho veľa zobral.
  - Oprava zvuku: hrá priamo v pozícii poslucháča s hlasitosťou 0,5 + 0,5 · blízkosť.
  - Otras: starý `shake` je o stupeň silnejší (SEVERE do 9000, STRONG do 16000, inak NORMAL).
  - Navyše `Add_Camera_Shake` (otáčanie kamery) s výkonom 0,3 + 1,2 · blízkosť stupňa a trvaním 1,5 až 3 s. Starý otras posúval kameru len o pár jednotiek, z výšky nebol vidieť.
- GEN_VERSION 51 (letiskovej session som oznámil, že ďalšie číslo je 52 alebo vyššie). Skompilované, nestagované (hra bežala). Netestované.

## 47. Prechod na Vanguard 0.9.92 a upratanie (7. 12.)

- Engine je na vetve `openworld-092` (zlúčenie `95d22c4`, jeden konflikt v hlavičkách `W3DScene.cpp`: ponechané obe). Podrobnosti sú v `port\PORTING.md`. Nainštalovaný Vanguard je 0.9.92. Skompilované a stagované, v hre netestované.
- Majiteľ zmazal (do Koša) staré nainštalované kópie `Desktop\Zero Hour Earth - Open World` (0.9.74) a `... 0.9.91` a starý `Programs\GeneralsX`. Zástupcovia na ploche ukazujú na hlavný priečinok a na `Programs\GeneralsVanguard`.

## 48. Cache z 15 GB na 2,4 GB (7. 12.)

- **Chunky:** každé zvýšenie GEN_VERSION nechalo staré verzie na disku navždy (5,78 GB z 5,83). Nové `prune_stale` vo `world.py` pri otvorení miesta (na vlákne, pred `prune_chunks`) zmaže chunky starších verzií GEN_VERSION aj satelitné obrázky starších verzií SAT_VERSION. Stiahnuté zdroje (výšky, OSM, dlaždice) ostávajú.
- **Satelit:** poskladané obrázky horizontu sa ukladajú ako JPEG v kvalite 92 s farbami 4:4:4 (`satellite.py`, `_encode`), nie zlib. SAT_VERSION je 2.
  - Obrázok 2048×2048 má namiesto 9,3 MB len 1,5 MB.
  - Načítanie trvá o 6 ms dlhšie (36 ms namiesto 30 ms) a beží v Pythone mimo hry.
  - PSNR je 43 dB, okom nerozoznateľné.
  - Glóbus ostáva zlib (jeden súbor).
- 1393 existujúcich obrázkov som previedol na JPEG, takže sa neskladajú znova.
- GEN_VERSION 52 (letiskovej session som oznámil, že ďalšie číslo je 53 alebo vyššie).

## 49. Stĺp sa odtrhol od zeme, prach a dym mizli rýchlo (7. 12., test majiteľa)

- **Príčina:** `EARTH_NukeSColumn` mal prívod častíc len 30 s (SystemLifetime 900 pri 30 Hz), každá častica žije 50 s a stúpa (asi 1400 jednotiek). Po skončení prívodu pätu stĺpa už nič nedopĺňalo a stĺp odletel, kým klobúk žil ešte 100 s.
- **Oprava:**
  - Stĺp: prívod 70 s. Častica bledne od 20 s svojho života (alfa 0,62), takže päta sa po skončení prívodu rozplynie.
  - Nasávanie: prívod 50 s (predtým 18 s), dávka každé 4 snímky. Naraz je ich rovnako ako predtým.
  - Prach `EARTH_NukeDustHaze`: prívod 40 s (predtým 12 s), častica žije 3 minúty, naraz asi 800.
  - Dym pri zemi `EARTH_NukeGroundSmoke`: prívod 80 s (predtým 30 s), častica žije 2,5 minúty, naraz asi 750.
- **Cena:** asi 1500 veľkých priehľadných obláčikov pri zemi na niekoľko minút. Pri pohľade zblízka to stojí čas GPU (prekresľovanie). Na iPade a slabých strojoch klesne počet snímok.
- GEN_VERSION 53. Netestované.

## 50. Realistickejší rozpad hríba (7. 12., test majiteľa)

- Na obrázku majiteľa stĺp na konci končil tmavou guľou vo vzduchu.
- **Príčina:** Najmladšie obláčiky (päta stĺpa a po skončení prívodu posledné obláčiky) boli plne nepriehľadné už po 1 s.
- **Stĺp:**
  - Obláčik naberá plnú hustotu 5 s (alfa 0,80 pri 150), takže päta je mäkký prechod a nevznikne guľa.
  - Starnutím zosivie do farby prachu (84, 79, 74).
  - Vietor ho nakláňa za klobúkom (drift X 0,25 a Y 0,10).
- **Klobúk (`EARTH_NukeSCap` a `EARTH_NukeSCapB`):** Od 40 s rednie (alfa 0,66 pri 1200) a na konci zbledne do sivohnedého oparu (150, 142, 134).
- GEN_VERSION 54. Netestované.

## 51. Moaré na vzdialených poliach vyhladené mipmapami (7. 12.)

- **Príčina:** Atlas textúr terénu mal len 3 úrovne mipmáp (64, 32 a 16 px na dlaždicu). Ďalšie úrovne by box filter zlial so susednými triedami, keď 4-pixelový okraj klesne pod texel. Vzdialená zem pri plochom uhle preto brala príliš ostrú úroveň a jemná textúra poľa sa zmenila na vlny (moaré). Anizotropia 16× z `dxvk.conf` to nerieši.
- **Oprava** (`TerrainTex.cpp`, `gxAtlasClassMips`):
  - Farebný atlas aj atlas tieňovania (shade) majú celú reťaz mipmáp.
  - Od 3. úrovne má každý texel v bloku triedy a v jej okraji priemer vlastnej opakovanej textúry triedy, nikdy suseda. Počíta sa ako periodická pyramída zo summed-area table a vzorkuje bilineárne s opakovaním.
  - Texely mimo tried ostávajú z box filtra.
- **Cena:** Len pri načítaní (čas píše `[GXATLAS] class mips ... ms` v logu) a pri preklade tieňovania (je zahrnutý v `ms` riadku `[GXGROUND]`). Počas kreslenia nič, pamäť asi +0,4 %. Funguje na všetkých platformách (štandardné mipmapy D3D8).
- **Riziko:** Na najmenších úrovniach môže hranica dvoch tried presakovať najviac o polovicu texelu.
- Skompilované a stagované, v hre netestované.

## 52. Pripomienky majiteľa k atómovke (zbierajú sa, začať až na jeho pokyn)

1. Spálená zem nesmie predbehnúť oheň na zemi. Na jeho obrázku sa tmavý spálený kruh šíri ďalej ako ohnivý kruh a ohnivá vlna.
2. Poradie fáz: stĺp a nasávanie dymu hore majú prísť na rad až vtedy, keď oheň na zemi dohasína. Do stĺpa sa má vťahovať aj okraj, teda prstenec tmavého dymu pri zemi. Na obrázkoch majiteľa (00:25:06 až 00:25:27) visí ohnivá guľa pod klobúkom bez stĺpa, pri zemi je tmavý prstenec dymu a klobúk sa nakoniec odtrhne nad ním.
3. Úvodný záblesk a ohnivá vlna: vyšší oheň (vysoké plamene ohnivej vlny, `EARTH_NukeFireWave` a fireball pri zemi) má trvať o trochu dlhšie a dôjsť ďalej. Má sa rozplynúť do stratena zhruba na hrane vymaľovanej spálenej zeme. Na obrázkoch majiteľa (00:24:51 až 00:24:54) sa plamene rozpadnú na tenký prstenec ďaleko pred hranou spálenej zeme.

## 53. Atómovka: oheň pred spálenou zemou, stĺp až po ohnivej vlne (7. 12.)

Rieši body 1 až 3 z položky 52. Zmenil sa len `worldserver/skynuke.ini`, engine nie. GEN_VERSION 55.

- **Ohnivá vlna (`EARTH_NukeFireWave`):**
  - Bez tlmenia rýchlosti (damping 1,00), rýchlosť 3,6 až 8,0, teda najrýchlejšie plamene 40 jednotiek za snímku (~1200/s).
  - Čelo tak ide tesne pred čiernou škvrnou (`craterWaveReach` v GXWorldStream: 1050/s) a pomalšie plamene vypĺňajú disk za ním.
  - Prívod 1/3 s (SystemLifetime 10), život 82 snímok (2,7 s), všetko zmizne na hrane škvrny (~2860).
  - Vyššie plamene: veľkosť 28 až 42, stúpanie Z 0,40, štart 150 ms.
- **Dym za ohňom (`EARTH_NukeFireWaveSmoke`):** rýchlosť 5,4 až 6,2, damping 0,990, dôjde po hranu (~2800), štart 250 ms.
- **Ohnivý prstenec (`EARTH_NukeFireRing`):** rastie rovnomerne (SizeRate 14, bez tlmenia) s čelom ohňa a zmizne pri hrane, štart 150 ms.
- **Poradie fáz:**
  - Stĺp, oheň v stĺpe a nasávanie (`EARTH_FX_SkyNukeSuction`) štartujú až v 3,8 až 4 s, keď ohnivá vlna dohasína na hrane. Predtým štartovali v 0,5 až 0,8 s.
  - Stĺp stúpa rýchlejšie (VelOutwardOther 1,7 až 1,9, damping 0,995) a ku klobúku dorastie asi za 10 s.
  - Prstenec dymu pri zemi (`EARTH_NukeGroundSmoke`) vzniká od 4 s okolo hrany škvrny (polomer 2400) a ťahá sa dovnútra k päte stĺpa.
- **Poznámka:** Škvrnu, stromy a poškodenie budov ženie v engine rovnaké tempo 1050/s. Nemenil som ho, prispôsobil sa oheň.
- Netestované.

## 54. Oheň späť bližšie, spálená zem ide za ohňom (8. 12., test majiteľa)

- **Majiteľ k položke 53:** Oheň na zemi išiel príliš ďaleko, ďalej než spálená zem, nič tam nezničil a predbehol tlakovú vlnu. Predtým to bolo lepšie, len spálená zem prišla skôr, ako mala.
- **Ohnivá vlna (`EARTH_NukeFireWave`):**
  - Takmer pôvodná: prívod 4 snímky, 70 v dávke, veľkosť 24 až 36, štart 500 ms.
  - Najrýchlejšie plamene 32 jednotiek za snímku (VelOutward 5,0 až 6,4), teda pomalšie než tlaková vlna (35). Tlmenie 0,99, život 180 snímok.
  - Čelo ohňa je asi 1500 v 2 s a asi 2200 v 4 s. Zmizne pri hrane spálenej zeme (~2800) v 6 s života.
- **Dym za ohňom:** VelOutward 4,4 až 5,4, tlmenie 0,99, dôjde asi do 2600, štart 550 ms. **Ohnivý prstenec:** vrátený na pôvodný.
- **Engine (`GXWorldStream.cpp`):** Pribudlo `craterBurnReach(t)`, teda kam siaha čierna škvrna a spálená zem. Je to menšie z tlakovej vlny (`craterWaveReach`) a čela ohňa mínus 150.
  - Čelo ohňa sa počíta podľa vzorca: 120 + 3200 · (1 − 0,99^(30 · (t − 0,5))).
  - Používa ho `craterMarkRadius` aj `craterGroundStep`.
  - Stromy a poškodenie budov idú ďalej s tlakovou vlnou.
  - **Pri zmene VelOutward, VelocityDamping alebo oneskorenia ohnivej vlny treba zmeniť aj vzorec.**
- Stĺp a nasávanie zostali od 4 s (z položky 53).
- GEN_VERSION 56. Letiskovej session som oznámil, že ďalšie číslo je 57 alebo vyššie. Skompilované a stagované, netestované.

## 55. Odsávanie predvolené, dlhší dym pri zemi, neskoršia fáza dymu (8. 12., test majiteľa)

- **Majiteľ:** „daj suction ako predvolený“. Na jeho obrázku (klasický hríb) visí klobúk bez stĺpa a pri zemi leží plochý tmavý dym.
- **Predvolený štýl:** `GXWorldSettings::nukeStyle` je teraz `NUKE_SUCTION` v `GXWorldStream.h`. V ňom stĺp vzniká od 4 s.
- **Dym pri zemi (`EARTH_NukeGroundSmoke`):** Prívod trvá 2 minúty (SystemLifetime 3600) a obláčik žije 3,3 minúty (Lifetime 6000).
- **Nová neskoršia fáza** (iba v `EARTH_FX_SkyNukeSuction`):
  - `EARTH_NukeSCoreSmoke` (od 45 s, 3 minúty): menší dym v strede, tenší stĺp. Stúpa pomalšie (asi 1000 hore) a vietor ho ohýba.
  - `EARTH_NukeSInflowLate` (od 50 s, keď končí prvé nasávanie, 2 minúty): dym od hrany spálenej zeme (2400) sa ťahá po zemi do stredu. Je tenší a pomalší.
- **Cena:** Pribudne asi 500 obláčikov dymu pri zemi a asi 1500 v neskorej fáze, všetky ALWAYS_RENDER. Prekresľovanie pri veľkých priesvitných obláčikoch zaťaží slabý stroj (iPad).
- GEN_VERSION 57. Letiskovej session som oznámil, že ďalšie číslo je 58 alebo vyššie.
- Skompilované, nestagované (hra bežala). Netestované.

## 56. Stĺp pod klobúkom, nie nad ním (8. 12., obrázok majiteľa)

- **Obrázok majiteľa:** Klobúk visí bez stĺpa a nad ním je hnedá hrča.
- **Príčina:** V položke 53 som stĺp zrýchlil (VelOutwardOther 1,7 až 1,9, tlmenie 0,995, drift Z 0,6). Obláčiky tak vyleteli až do asi 2700, kým klobúk je asi na 1100. Navyše naberali hustotu až 5 s, takže päta stĺpa bola priesvitná.
- **Oprava `EARTH_NukeSColumn`:**
  - VelOutwardOther 1,15 až 1,25, tlmenie 0,99, drift Z 0,5.
  - Obláčik vystúpi asi do 600 za 10 s a potom stúpa s klobúkom, na konci života je asi na 1350.
  - Hustý je už po 1,5 s (Alpha2 0,75 pri 45).
- **`EARTH_NukeSColumnFire`:** Rovnako, do asi 600.
- **`EARTH_NukeSCoreSmoke`:** Tlmenie 0,99 a drift Z 0,3, končí asi na 1040, teda pod klobúkom.
- GEN_VERSION 58. Netestované.

## 57. Ohnivý záblesk len po hranu vymaľovanej zeme (8. 12., majiteľ)

- **Majiteľ:** „ohnivý záblesk nedaj až tak ďaleko, max na hranicu, kde sa vymaľuje textúra výbuchu“.
- **Hranica textúry:** Vymaľovaná zem siaha do `kCraterGroundReach` 1,65 polomeru krátera. Pri atómovke z neba je to asi 1,65 × 1058 ≈ 1750.
- **Ohnivá vlna:** VelOutward 3,6 až 4,6 a tlmenie 0,985. Plamene dôjdu asi do 1550, s polovičnou šírkou plameňa asi do 1740. Posledné 2 s života dohasínajú pri hrane.
- **Dym za ohňom:** VelOutward 3,4 až 4,4 a tlmenie 0,985, dôjde najviac asi do 1500.
- **Engine:** `craterBurnReach` nahradil `craterFireEdge(t)`, teda vonkajší okraj ohnivej vlny podľa vzorca 310 + 1533 · (1 − 0,985^n), kde n = 30 · (t − 0,5) a n je najviac 180.
  - Vymaľovaná zem ide 120 za týmto okrajom (`craterGroundStep`).
  - Tmavý okraj čiernej škvrny (0,69 jej polomeru) je na okraji ohňa. Po konci ohňa v 6,5 s škvrna dorastie tempom tlakovej vlny do plnej veľkosti.
  - Nikdy nejde pred tlakovou vlnou.
- GEN_VERSION 59. Letiskovej session som oznámil, že ďalšie číslo je 60 alebo vyššie.
- Skompilované, netestované.

## 58. Tmavá guľa nad klobúkom (8. 12., obrázok majiteľa)

- **Stav:** Stĺp je už vidieť od zeme a končí v klobúku. Vysoko nad klobúkom však visí tmavá guľa.
- **Príčina:** Dym ohnivej gule (`EARTH_NukeSFireSmoke`) stúpal s driftom Z 2,5 za snímku počas celých 50 s života, teda asi do 3700. Klobúk je asi na 1100.
- **Oprava:** Tlmenie 0,99, VelCylindricalNormal 1,4 až 1,8 (7 až 9 za snímku, asymptoticky asi 800 hore), VelCylindricalRadial 0,1 až 0,2 a drift Z 0,3. Na konci života je dym asi na 1200, teda v klobúku.
- GEN_VERSION 60. Netestované.

## 59. Vymaľovaná zem pod ohňom, menší ohnivý prstenec na zemi (8. 12., majiteľ)

- **Majiteľ:** Vysoký oheň ide s hranicou textúry, ale textúra sa vygeneruje o chvíľu neskôr a „zjaví sa“. Má sa objaviť, kým je tam ešte oheň, alebo tam má byť skôr dym. Ohnivý prstenec na zemi zmenšiť a zosynchronizovať.
- **Ohnivá vlna:** VelOutward 4,6 až 5,9 a tlmenie 0,98. Plamene sú pri hrane skôr (90 % dosahu za 4 s) a posledné asi 2 s horia na hrane, kým sa pod nimi dokresľuje zem.
- **Engine:**
  - `craterFireEdge` = 310 + 1475 · (1 − 0,98^n).
  - Vymaľovaná zem ide 60 za okrajom ohňa (`kGroundBehind`, predtým 120).
  - Po konci ohňa (6,5 s) dokreslí zvyšok tempom tlakovej vlny. Predtým `to` nikdy nedosiahol `kCraterGroundReach`, takže posledný pás sa zjavil až neskôr.
- **Ohnivý prstenec na zemi (`EARTH_NukeFireRing`):** SizeRate 9,4, tlmenie 0,98, život 180. Je asi o pätinu menší (asi 1200) a rastie a dohasína spolu s plameňmi.
- **Dym za ohňom:** VelOutward 3,8 až 5,0 a tlmenie 0,98, do 4 s je asi na 1250, nad dokresľovanou zemou.
- GEN_VERSION 61. Letiskovej session som oznámil, že ďalšie číslo je 62 alebo vyššie.
- Skompilované, netestované.

## 60. GitHub a inštalátor s vlastným Pythonom (6. 12.)

- **GitHub (majiteľ zmazal staré repá a vytvoril nové):**
  - `24freerider/ZeroHourEarth-OpenWorld`: nová história bez e-mailu majiteľa. Stará história je len lokálna vetva `old-main` a nikdy sa nepushuje.
  - `24freerider/GeneralsVanguard`: nový fork Vanguardu 0.9.92 s vetvou `openworld-092`.
  - Release `v2026.12.06` vytvára a nahráva GitHub CLI (`C:\Program Files\GitHub CLI\gh.exe`, prihlásené).
- **Vlastný Python:** Majiteľ mal na druhom PC Python, no stará verzia hlásila „Python missing“.
  - `build-installer.ps1` pribalí embeddable Python z python.org v rovnakej verzii ako vývojový venv (3.15.2, stiahnutý do `cache\python`). K nemu dá presné balíky z `pip freeze` do `python\Lib\site-packages`.
  - Súbor `._pth` obsahuje `..\worldserver` a `..\generator`.
  - `Install.ps1` ho skopíruje (robocopy /PURGE) a nič neinštaluje. `Play OpenWorld.cmd` ho uprednostní pred `.venv`.
  - Zip má 43 MB.
- **Test:** Čistá inštalácia do dočasného priečinka. Server s PATH bez Pythonu naštartoval a načítal dáta hry. Hra z tej inštalácie nebola spustená.
- **Platformy:** Riešenie je len pre Windows x64. Na iPade nemôže bežať druhý proces vôbec, preto by mod na iPade vyžadoval prepis servera do C++.

## 61. Vulkan (natívny renderer) je predvolený (6. 12., test majiteľa)
- **Meranie na FrontLine Sliač** (`logs\perf-20261206-1342.txt` classic, `logs\perf-20261206-1359-native.txt` native):
  - zaťaženie hlavného vlákna (busy90) kleslo z ~91 ms na ~21 ms, lebo príkazy pre GPU nahráva vlastné vlákno;
  - sekundy pod 15 FPS klesli z 19 na 2, najhoršia sekunda z 227 ms na 71 ms;
  - medián FPS vyšiel nižší (28 oproti 35), ale behy neboli rovnaké: v natívnom bolo viac logiky a menej letu vysoko.
- Majiteľ: „prišlo mi to oproti classic hneď hladšie“. Natívny renderer nemal ani jednu chybu zariadenia či prezentácie obrazu.
- **Engine:** `kGxRendererKeyDefault = GXRENDERER_NATIVE` v `GXRendererKey.h` (commit 9054c56). Linux a iOS build natívny renderer nemajú a zostanú pri classic. Zariadenie, ktoré nenaštartuje, prepne na classic samo.
- **Inštalátor:** raz prepíše `GXRenderer` v skopírovanom Options.ini na `native` a zapíše značku `userdata\zhe-renderer-native.done`, aby neskoršia voľba hráča zostala.
- **Návrat:** `GXRenderer = classic` v `game\userdata\Options.ini`. Je to aj v README.
- **Majiteľov Options.ini** je prepnutý. Záloha je `Options.ini.bak-classic`.
- **Prvé spustenie** natívneho renderera trvá asi o 25 s dlhšie, kým si pripraví shadery.

## 62. Výkon logiky, mriežky na poliach, spomalenie, krátery všade (6. 12.)
- **Meranie logiky:** nové `ZHE_LOGICPROF=1` (`GXLogicCost.h`, `GameLogic::update`). Každú sekundu vypíše riadky `[ZHELOGIC]`:
  - rozpis kroku logiky (stream, scripts, modules, ai, partition, destroy);
  - 10 najdrahších modulov a 10 najdrahších typov objektov.
  - Zapína ho spúšťač `Play OpenWorld - test vykonu.cmd`.
- **Prázdne domy spia** (`GarrisonContain::gxCanSleepEmpty`, `gxWakeForActivity`, `OpenContain::addToContain`, `onObjectWantsToEnterOrExit`):
  - Prázdny dom bez čakajúcich, bez zatvárajúcich sa dverí a bez záblesku streľby vráti `UPDATE_SLEEP_FOREVER`. Zobudí ho, keď niekto vchádza alebo chce vojsť; pred zobudením dobehne `monitorConditionChanges`.
  - Platí len vo World Exploration (bez multiplayeru a bez CRC).
  - FrontLine Sliač: GarrisonContain 2,5 → 0,08 ms, logika 9,5 → 4,6 ms na krok, krokov logiky 38 → 60 za s, FPS medián 14,9 → 22,7.
- **Mriežky na poliach** (spôsobila ich položka 51):
  - Mriežka atlasu má krok 72 texelov (64 + 8). Od mip úrovne 4 sa texel delí medzi okraje dvoch tried, takže šev každej dlaždice nabral farbu suseda. Na vzdialených poliach to dávalo čiaru pri každom opakovaní dlaždice, viditeľnú v smere pohľadu (anizotropia).
  - Pokus: `kGxAtlasLevels` = 4 (úrovne 0 až 3). Majiteľov test ukázal, že čiary ostali.
  - Stav: `kGxAtlasLevels` = 3, teda presne ako pred položkou 51. Čiary by mali zmiznúť, ale vrátilo sa moaré v diaľke.
    Treba ho riešiť inak a overiť v hre, napríklad posunom LOD, slabnutím detailu do priemernej farby triedy podľa
    vzdialenosti v pixel shaderi, alebo väčším okrajom `TILE_OFFSET`.
- **Spomalenie** (`GXUnitView::slowMotion`): Shift + pravé tlačidlo v lietadle spomalí logiku na 1/3, nábeh aj návrat za 0,25 s reálneho času. Používa časovú mierku logiky z FramePacer. Spomalenie z atómovky má prednosť.
- **Krátery všade:**
  - Prepínač CRATERS sa presunul do záložky DEV. `cratersOn()` už nevyžaduje pevné okno.
  - Pri posune sa prepočíta front kráterov a bunky pre pathfinder.
  - Hlina kráteru sa ukladá cez `earthSave`, takže chunk prinesený späť ju má.
  - Bežné skirmish mapy krátery nemajú.
- **Vulkan je predvolený** (položka 61, commit 9054c56).
- Netestované v hre: krátery pri posune sveta, mriežky po oprave, spomalenie, posádky v uspávaných domoch a atómovka do mesta.

## 63. Mriežky nespôsobila položka 51; drobné vzdialené modely sa nekreslia (11. 12.)
- **Mriežky:** majiteľov test ukázal, že ostali aj s pôvodnými 3 mip úrovňami, takže položka 51 nie je príčina.
  - Podozrenie: anizotropia 16× (`d3d9.samplerAnisotropy`), ktorú DXVK vnucuje aj samplerom terénu. Čiary sú len vodorovné, teda pozdĺž pohľadu.
  - Pri šikmom pohľade berie 16 vzoriek pozdĺž pohľadu, preskočí 4-texelový okraj triedy v atlase a siahne do suseda.
  - Overenie bez kódu: v Nastaveniach prepnúť filtrovanie na trilineárne. Ak čiary zmiznú, oprava je obmedziť anizotropiu len pre zem (napr. 4×).
  - `kGxAtlasLevels` ostáva 3; moaré sa vrátilo.
- **Drobné vzdialené modely** (`GxTinyCull` vo `W3DScene.cpp`, `RTS3DScene::Visibility_Check`):
  - Model, ktorého obalová guľa by mala na obrazovke polomer pod 1 px (`ZHE_SMALLCULLPX`), sa nekreslí. Ide o domy, ploty a rekvizity pozorované z výšky.
  - Vybrané jednotky sa kreslia vždy, rovnako modely bez drawable (terén, horizont).
  - Platí len vo World Exploration. Prepína sa v DEV záložke tlačidlom SKIP TINY FAR OBJECTS (`GXWorldSettings::smallCull`, predvolene zapnuté) alebo cez `ZHE_SMALLCULL=0|1`.
  - Cena: jedna štvorcová vzdialenosť na viditeľný model.
  - `ZHE_DRAWLOG=1` pridá riadok `[ZHECULL] tiny=… of=…` (priemer za snímku).
  - Dôvod: 6. 12. išlo okolo 4 900 draw calls na snímku.
- Netestované v hre: tlačidlo, úspora a to, či niečo dôležité nemizne.
- **Výsledok testu z 11. 12.** (`logs\perf-20261211-1534.txt`): pri 1 px sa vynechalo len 0 až 388 z 1 700 až 11 300 modelov za snímku, teda do 3,5 %. Snímka mala medián 57 ms.
  - Pri hranici 1 px skoro nič neubudne. Treba vyskúšať `ZHE_SMALLCULLPX=2` až `3`, alebo zvoliť iný prístup (vzdialenosť podľa druhu objektu).
- **Test čiar:** `game\userdata\Options.ini` má `TextureFilter = Trilinear` a `GXTextureFilterPicked = yes` (záloha je `Options.ini.bak-aniso`). Po teste treba zálohu vrátiť.

## 64. Sneh a skaly v horách podľa satelitu (11. 12.)
- Majiteľ chcel mať Alpy a Everest pokryté snehom a skalami podľa satelitu, nie podľa OSM.
- Zdroj: ESA WorldCover (ročný súhrn, 10 m), ktorý sa už sťahoval pre stromy.
  - Trieda 70 (sneh a ľad) dáva `SnowType5`, na svahu nad 0,75 `RocksMediumType1Snow` a nad 1,1 `CliffMediumType15snow`.
  - Trieda 60 (holá zem) nad 1 200 m n. m. dáva `RocksMediumType1`.
  - Platí len na prírodnej zemi (`NATURAL_GROUND`), bez stromov.
  - Nové triedy sú `chunkgen._snow_and_rock`, indexy 15 až 17. Textúry sú z `Terrain.big` hry a majú 256 px (`GROUND_CLASS_TILES` = 4×4 dlaždice).
- `worldmap.py`:
  - nové triedy berú veľkosť z `GROUND_CLASS_TILES`;
  - `ensure()` pregeneruje mapu, ktorej paleta nie je aktuálny `GROUND_CLASSES` (`palette_current`). Všetkých 23 máp je pregenerovaných.
- Engine: poradie prelínania (`kOrder` v `GXWorldStream.cpp`) je zasnežený útes 12, zasnežená skala 22, sneh 65.
- `GEN_VERSION` je 63 (letisková session to vie).
- Offline test (bez švov):

  | Miesto | Výsledok |
  |---|---|
  | Jungfraujoch | 71 % sneh, 10 % zasnežená skala, 17 % zasnežený útes |
  | Everest | 27 / 29 / 43 % |
  | Dolomity, Sella | 75 % skala |
  | Lauterbrunnen (les) | bez zmeny |

- Netestované v hre.

## 65. Veže cudzieho terénu v Tatrách: uložená zem sa prenášala do ďalšej hry (11. 12.)
- **Čo majiteľ videl:** v Tatrách (49.15, 20.0) stáli vysoké obdĺžnikové bloky s poliami navrchu, pri nich čierne diery a pukliny na okraji okna.
- **Príčina:** `m_earthEdits` (chunky upravené dozérom a krátermi, `earthSave`) sa ukladal podľa čísla chunku a nikdy sa nemazal.
  - Nová hra na inom mieste preto dostala na rovnaké čísla chunkov zem aj výšky z predchádzajúcej hry (Banská Bystrica, iná `elev0`).
  - Log: hneď po `session at 49.15,20.00` sa objavilo 92× `earthworks: chunk … streamed in again`.
  - Od položky 62 to bolo oveľa častejšie, lebo `earthSave` ukladá aj každý kráter.
- **Oprava:** `dropChunks()` maže `m_earthEdits`. Volá sa pri každej novej hre, zrušení aj odpojení.
- Zostavené a nainštalované (11. 12., 18:41). Treba overiť, či čierne miesta pri strmých horách zmizli s blokmi, alebo idú od horizontu.

## 66. Sivá horská skala a snehové fľaky zo satelitnej fotky (11. 12., majiteľ: „sniežik tam, kde je bielšia textúra“)
- **Zistenie:** v Tatrách je väčšina bielej plochy na satelite (EOX Sentinel-2 2023, leto) svetlá žula a suť. Skutočný sneh je len v zatienených kotloch, okolo 0,1–0,3 % pixelov.
  - Hory zblízka pôsobili hnedo, lebo skala bola púštny štrk `RocksMediumType1`.
- **Sivá skala:** nad 1 200 m (`BARE_ROCK_ABOVE_M`) je skala `RocksType2` (sivá suť, `G_MROCK`) a útes `CliffMediumType9` (sivá stena, `G_MCLIFF`).
  - Týka sa holej zeme z WorldCover aj skaly a útesu zo sklonu.
  - Engine `kOrder`: sivý útes 11, sivá suť 21.
- **Sneh zo satelitu:** `satellite.SnowTiles`. Používa tie isté dlaždice z14 ako horizont (`cache/sat/2023/14/x/y.jpg`, približne 9 KB jedna).
  - Pixel je sneh, keď je jasný (lum > 175), neutrálny (max − min < 40) a nie teplý (b ≥ r − 4). Osamelý pixel sa zahodí (väčšina 3 × 3). Okraje sú vyhladené bilineárne.
  - Pýta sa len pre bunky nad 1 400 m (`SAT_SNOW_ABOVE_M`), kde WorldCover hlási bez dát, kroviny, trávu, holú zem, sneh alebo mach (`SAT_SNOW_COVER`).
  - Nečaká. Chýbajúca dlaždica sa stiahne na pozadí (4 vlákna) a chunk ostane neúplný, ako pri WorldCover. Celé Vysoké Tatry sú asi 400 dlaždíc (3–4 MB).
  - Prah je odskúšaný na fotkách:

    | Miesto | Sneh |
    |---|---|
    | Tatry | 0,1 % |
    | Sella (vápenec) | 2,4 % |
    | Triglav | 4,5 % |
    | Jungfrau | 35 % |

- Paleta má 20 tried. `GEN_VERSION` je 64. Všetkých 23 základných máp je pregenerovaných a skopírovaných do `game/Maps`. Engine je zostavený a nainštalovaný.
- Offline test (chunky 5 × 5, švy v poriadku):

  | Miesto | Výsledok |
  |---|---|
  | Tatry 49.180, 20.088 | suť 59 %, sivá stena 39 %, sneh 0,6 % |
  | Tatry 49.166, 20.134 | suť 41 %, sivá stena 57 %, sneh 1 % |
  | Jungfrau | sneh 73 %, zasnežená skala 8,5 %, zasnežený útes 17 % |
  | Sella | suť 74 %, sivá stena 22 %, sneh 2,9 % |
  | Banská Bystrica | bez zmeny |

  - Jeden objekt na hrane chunku sa v Banskej Bystrici líši medzi generovaním po jednom a po oblasti. Je to starší jav, so snehom ani zemou nesúvisí.
- Netestované v hre.
- Licencia: satelitná fotka je CC BY-NC-SA (nekomerčne), rovnako ako horizont.

## 67. Satelitné polia: farba poľa zo satelitu, zblízka zrno textúry (11. 12., prepínač v DEV)
- **Majiteľov nápad:** na poliach satelitná fotka namiesto textúry, zblízka textúra, prepínač v DEV.
- **Princíp:** farba zo satelitu × detail textúry, ako v leteckých simulátoroch. Žiadny nový shader ani nové sťahovanie.
  - Druhý prechod remastrovanej zeme (MULT) násobí zem vrstvou „macro variation“ (`t3`, premietaná podľa polohy vo svete).
  - Keď je prepínač zapnutý, `t3` je farebná mapa 1024 × 1024 (`TerrainTex.cpp`, `GXGround_Sat*`, 4 mipy):
    - na poli `macro' = satelit / (2 × priemer textúry poľa)`, takže výsledok je textúra × satelit / priemer: farba poľa zo satelitu a zrno z textúry;
    - inde je to hodnota samotnej macro variation (`GXGround_MacroAt`), teda bez zmeny.
  - Mapa sa opakuje každých 1024 texelov (1 bunka na texel, pri okne 25 chunkov 2 bunky). Okno sa do nej vždy zmestí.
    - Chunk sa zapíše raz, keď príde (`satFieldChunk`, 24 chunkov za snímku). Posun okna mení len posun mapy (`GXGround_SatOrigin`).
  - Satelit: obrázok úrovne 0 horizontu (2048 px na ~10 km, 5 m/px, Sentinel-2 má 10 m), len kompletný. Bez horizontu sa použije minimapa.
  - Pole je trieda `SandType1` (chunkgen `G_FARM`). Jej priemernú farbu dáva `streamTextureClassColor`.
- **Prepínač:** DEV, „SATELLITE FIELDS“ (`satFields`, predvolene zapnutý), premenná `ZHE_SATFIELDS=0|1`.
- **Limity:**
  - Funguje len s remastrovanou zemou (predvolená).
  - Keď guvernér vzhľadu v ťažkej bitke prepne na krok 1 (`MULT_LITE`), polia majú na chvíľu pôvodnú farbu.
  - Kráter na poli ešte nesie farbu poľa (zafarbenie popola).
  - Satelit má zapečené tiene kopcov, svah poľa môže byť trochu dvakrát tieňovaný.
- Výkon: jedna textúra namiesto inej v tom istom prechode, zápis chunku asi 1 000–4 000 texelov. Pamäť 4 MB a mipy. Rovnaké na všetkých platformách.
- Zostavené a nainštalované (11. 12., 19:59). Netestované v hre.

## 68. Stromy až po okraj okna (11. 12., majiteľ: „v diaľke nevidno stromy“, okno 4 × 4 km)
- **Príčina:** režim TREES: OPTIMIZED kreslil najviac 12 000 stromov a bral ich od kamery. Okno ich malo 27 321, takže od ~1 km ďalej bolo holo.
- **Oprava** (`GXWorldStream.cpp` `rebuildTrees`, `GXWorldStream.h`):
  - Na PC je predvolený **UNLIMITED** (`kTreesUnlimitedDefault`), na iPade ostáva OPTIMIZED.
  - OPTIMIZED už stromy neodstrihne. Vzdialené chunky rovnomerne preriedi, toľko, koľko treba (každý tretí a viac).
  - Preriedený strom je o 12 % väčší za každý krok riedenia, najviac 1,4×, aby les z diaľky ostal zapojený.
- Limit: viac stromov stojí GPU aj CPU (kopírovanie do bufra). Treba zmerať FPS v teste výkonu.

## 69. Príprava sveta pred vstupom do hry (11. 12., majiteľ: „aby to predpripravilo a písalo, čo robí“)
- **Hra čaká na celé okno:** všetky chunky musia byť kompletné (nekompletné si pýta znova každých 8 s) a horizont hotový.
  - **START NOW** (tlačidlo START sa premenuje) pustí do hry, len čo je v pamäti stred (9 × 9 chunkov). Zvyšok dôjde počas hry ako doteraz.
  - Poistky: najviac 180 s od stredu, alebo 45 s bez pokroku (napr. nedostupný Overpass).
  - `ZHE_FULLPREP=0` vráti pôvodné správanie.
- **Protokol 12** (`server.py`):
  - `WARM` (17): hra pošle presne tie mriežky a satelitné snímky horizontu, ktoré si po štarte vypýta. Server ich spraví hneď a podrží, kým si o ne hra nepovie.
  - `STATUS` (115): server každú pol sekundu hlási, čo robí (chunky v práci a čakajúce, ktorá úroveň horizontu a snímok).
  - `WARM` s n = 0: hra je v hre, správy STATUS prestanú.
- **Text v menu:** „Preparing the world: 412 of 625 chunks (37 wait for map data), horizon 7 of 10. Now: the satellite picture 20 km round (2048 px)“. Pred automatickým štartom ukáže odpočet.
- **Načítavacia obrazovka:** riadok vľavo hore (`GXLoadScreenWorldLine`, `LoadScreen.cpp`) ukazuje kroky vkladania sveta: „Laying the ground: 300 of 625“, mosty a cesty jednotiek, terén, farby, cesty, horizont, budovy, stromy. Pás postupu ide 93 → 99.
- Log „world applied“ má rozpis časov (chunks, bridges and paths, drawn terrain, look, town). Dôvod: 625 chunkov raz trvalo 1,6 s, inokedy 228 chunkov 6,6 s, takže zdržanie nie je v samotných chunkoch. Zrýchlenie až podľa nameraného rozpisu.
- **Test bez hry** (`preptest.py`, okno 9 × 9, Banská Bystrica):
  - Horizont so satelitom pre 5 úrovní pripravený za 9,2 s, súbežne s chunkami.
  - Celé okno za 11 s.
  - Horizont po štarte prišiel za 3–13 ms (predtým sekundy).
  - Po `WARM 0` neprišla žiadna STATUS správa.
- Starý server s novou hrou: príprava funguje, len bez horizontu a textu servera. Nový server so starou hrou: STATUS sa neposiela.
- Výstup chunkov sa nezmenil, `GEN_VERSION` ostáva 64.

## 70. Výška korún lesa na horizonte (11. 12.)
- `GXHorizon.cpp` `buildVertices`: zalesnená vzorka horizontu (WorldCover 10, mangrovy 95) je vyššia o 20 m, vynásobené podielom stromov v okolí (1-2-1).
- Hrebene majú hrubý obrys korún, okraj lesa schod. Z diaľky to vyzerá ako les, nie zamat.
- ~~`ZHE_CANOPY=0` funkciu vypne.~~ **Od 12. 12. je predvolene vypnutá, zapína ju `ZHE_CANOPY=1`.** Dôvod (majiteľ: „lesy v pozadí sú zlé, ničia dojem a bugujú výhľad“): zdvihnutý horizont vytŕčal pri švíku nad kopce okna. Boli z toho tmavozelené plachty s ostrou hranou. Výkon: nič, mení len výšky vrcholov na pracovnom vlákne.
- **Bod B (sprajty stromov 2–5 km) ešte nie:** horizont sa kreslí bez hĺbky, poradím krúžkov. Stromy by sa museli prekladať s krúžkami terénu, inak by presvitali cez kopce. To je ~250 draw callov namiesto 1–2. Čaká na rozhodnutie majiteľa.

## 71. Dózer: režim STRUCTURES (11. 12.)
- Nad pásom TERRAIN je druhý riadok **STRUCTURES**. Ukáže sa, keď je vybraný dózer alebo robotník.
- Obsahuje 7 civilných budov hry: TOWER $400, WATCHTOWER $300, BUNKER $600, SANDBAGS $50, TENT $150, HANGAR $1000 a WATER TOWER $200.
- Tlačidlo ukáže meno a cenu. Ak chýbajú peniaze, je sivé a cena červená. Popis s dobou stavby sa ukáže pri myši.
- Klik vloží budovu na kurzor ako tlačidlo príkazového panela (`placeBuildAvailable`). Dózer ju postaví: peniaze, čas, pokračovanie po prerušení aj predaj.
- **Definície:** `worldserver/structures.ini` → `worldmap.COMMON_INI` → map.ini každého variantu. Sú to prekrytia (ObjectReskin + Object `EARTH_Struct*`), takže herné INI a jeho CRC ostávajú nezmenené.
  - Vlastnosti: KindOf STRUCTURE, BuildCost, BuildTime, VisionRange, väčšie HP tam, kde mal civilný model 1 HP.
  - Príkazové sady: Vystúpiť pre každého obyvateľa, Evakuovať, Stop, Predať.
- **Engine:** `BuildAssistant::isPossibleToMakeUnit` vo World Exploration dovolí dózeru (KINDOF_DOZER) postaviť `EARTH_Struct*`, aj keď ich jeho príkazová sada nemá. Predpoklady, limity a peniaze platia ako pri každej stavbe. Iné mapy fungujú ako predtým.
- Riadok v `GXTerrainWork`: `buildRect`, `drawBuildRow`, `placeStructure`. Pri viacerých vybraných jednotkách ostane vybraný len stavajúci dózer, lebo logika stavia s jediným objektom výberu.
- **Posun okna (`parkObjects`) opravuje tri chyby, ktoré platili pre všetky jednotky:**
  - Budova alebo transport mimo okna sa zničí a neskôr vytvorí znova. Doteraz sa pritom zničila aj posádka. Teraz sa posádka uloží (`ParkedUnit::riders`) a po návrate je znova vo vnútri.
  - Nedokončená budova sa doteraz vrátila hotová s 1 HP. Teraz sa vráti ako lešenie s rovnakým percentom a ľubovoľný dózer ju dostavia.
  - Predávaná budova sa už neparkuje. Predaj dobehne mimo mapy a peniaze prídu.
- **Limity:**
  - Civilné modely nemajú stavebnú animáciu, budova sa ukáže celá a rastú jej len HP.
  - Vrecia s pieskom sa kladú po kuse. LINEBUILD engine stavia naraz a zadarmo, preto sa nepoužil. Ťahanie múru by potrebovalo vlastnú frontu stavieb.
- Výstup chunkov sa nezmenil, `GEN_VERSION` ostáva 64. Všetkých 23 map.ini sa pregeneruje pri ďalšom otvorení, lebo `structures.ini` je novší.

## 72. Dózer: režim ROAD – cesty hráča (12. 12.)
- **Tlačidlo ROAD:** pás TERRAIN má piate tlačidlo ROAD.
  - Prvý klik: GRAVEL, nová štrková cesta.
  - Druhý klik: ASPHALT, vyasfaltuje vlastnú štrkovú cestu.
  - Tretí klik nástroj odloží.
  - Koliesko myši nástroj neberie: ostáva kamere, aby sa dala klikať dlhá trasa.
- **GRAVEL:** trasa sa klikne bod po bode.
  - Klik znova na posledný bod alebo Enter cestu postaví. Pravé tlačidlo vráti posledný bod. Shift zaradí stavbu do fronty.
  - Konce trasy sa do 8 m prichytia na cestu: najprv na koniec hráčovho úseku, inak na cestu sveta (`terrainRoadSnap`, bez železníc a mostov).
  - Rohy sa zaoblia na 15 m, po krokoch najviac 9°. Stavač ciest kreslí zatáčku pod 27° hladko.
  - Náhľad: zelená = terén ostáva, žltá = výkop alebo násyp, červená = viac ako 6 m.
  - Trasa sa odmietne pri červenom úseku, cez vodu (mosty ešte nie), cez budovu a nad 1,5 km. Ploty a kríky (CLEARED_BY_BUILD) trasu neblokujú, pri stavbe zmiznú.
  - **Profil telesa:** priemer najvyššieho profilu, ktorý nikde nie je nad terénom, a najnižšieho, ktorý nikde nie je pod ním, oba so stúpaním najviac 12 %. Takže stúpanie ostáva do 12 % a výkop sa zhruba vyrovná s násypom. Konce sú na úrovni terénu.
  - **Úseky:** cesta sa delí na úseky asi 30 m. Úsek sa zaplatí, keď sa začne ($15 za 10 m). Bez peňazí čaká s hlásením. Nedokončený úsek peniaze vráti.
  - **Postup úseku:** najprv teleso (bunky ako pri LEVEL a RAMP, svahy tým širšie, čím hlbší výkop alebo násyp). Potom dózer jazdí sem a tam a kladie štrk rýchlosťou 2,5 m/s (robotník 40 %). Nakoniec sa úsek nakreslí.
- **ASPHALT:** klik na vlastnú štrkovú cestu. Vyasfaltuje sa celá, po úsekoch od konca bližšie k dózeru, za $30 za 10 m, rýchlosťou 1,5 m/s.
- **V (radlica):** kláves R pridáva po WALL aj ROAD.
  - Teleso sa robí ako pri RAMP, so stúpaním 12 % (Q / E mení o 2 %).
  - Stopa dózera: bod každých 6 m, na rovinke sa len posúva.
  - Každých 30 m sa položí úsek štrku za $15 za 10 m. Bez peňazí sa teleso vykope, ale štrk nepoloží. Po pustení tlačidla sa položí zvyšok.
- **Kreslenie:**
  - Cesty hráča sú v `GXWorldStream::m_playerRoads` v absolútnych súradniciach. `rebuildRoads` ich pridá k cestám sveta ako GravelRoad a TwoLane, aj keď sú cesty sveta vypnuté.
  - Krátery a výkopy ich prerušia ako cesty sveta.
  - Teleso vlastnej cesty cesty neprerušuje (`terrainFinish(..., cut = FALSE)`).
  - Nový úsek zmaže stopy výkopov pod sebou (`fresh`), takže starší pad z LEVEL ho neprerušuje.
- **Rýchlosť:** `GXWorldStreamInterface::roadSurfaceAt` číta tabuľku buniek: 4/5 šírky textúry, bez výkopov a kráterov.
  - `Locomotor::locoUpdate_moveTowardsPosition` z nej nastaví `m_gxRoadScale`:

    | Pohon | Štrk | Asfalt |
    |---|---|---|
    | Kolesá | ×1,25 | ×1,40 |
    | Pásy, vznášadlo | ×1,10 | ×1,15 |
    | Pechota | ×1,05 | ×1,10 |

  - Platí pre jednotky všetkých strán, len vo World Exploration a len na cestách hráča.
  - Mimo WE a mimo ciest je násobok 1. Nie je v CRC ani v uložení.
- **Len pre jednu hru:** server ani uloženie o cestách hráča nevedia, `dropChunks` ich zmaže.
  - **Oprava:** `m_earthCut` a `m_earthFelled` sa doteraz nemazali medzi hrami. Pri ďalšej hre na inom mieste preto chýbali cesty a stromy tam, kde v minulej hre boli terénne úpravy.
- **Výkon:**
  - Náhľad trasy sa počíta každých 5 snímok, do 600 vzoriek.
  - Tabuľka buniek sa prestavuje len pri zmene.
  - V Locomotore je jedno vyhľadanie na idúcu pozemnú jednotku.
  - Prekresľovanie ciest beží na pracovnom vlákne ako doteraz.
- **Stav:** build a staging prešli (11. 12. 23:57). Výstup servera sa nemení, `GEN_VERSION` ostáva 64.
- **Test majiteľa (12. 12., radlica vo V, 2 cesty, asfalt):** „cesty nie sú pekné, sú nad terénom, terén pod nimi musí byť hladký a cesta dokonale naviazaná“. Príčiny:
  - `W3DRoadBuffer` (`loadFloat4PtSection`) dáva vrcholu výšku `getMaxCellHeight`, teda najvyšší zo 4 rohov políčka. Potom celý prierez stĺpca zrovná na maximum. Teleso bolo rovné len o 4 jednotky širšie než cesta (polovica 17,5 + 4), takže rohy políčok pod okrajom cesty siahali do svahu a dvíhali celú cestu.
  - Radlica ROAD robila teleso ako RAMP podľa výšky dózera v každej snímke, takže bolo hrbolaté.
  - Celý výkop sa farbil hlinou s rozstrapkaným okrajom.
- **Oprava (12. 12.):**
  - `roadBedHalf` = polovica širšej cesty + 1,5 políčka (32,5 jednotky). To pokryje rohy políčok aj pri ceste šikmo k mriežke.
  - **Radlica:** pri každom úseku `GXTerrainWork::gradeRoad` dorovná teleso:
    - stanice každú polovicu políčka;
    - výška stanice = priemer terénu naprieč telesom, aby výkop vyvážil násyp;
    - 3× kĺzavý priemer na 25 m;
    - stúpanie radlice (Q/E) cez obálky U a L;
    - začiatok pripnutý na výšku konca predošlého úseku, koniec na terén, ak sa napája na cestu;
    - naprieč rovné, svahy zmäkčené do krajiny;
    - zapíše sa naraz a jednotky ostanú na zemi.
  - **Klikaná trasa:** hotové teleso sa zapíše presne na cieľ, bez zvyšku `kDone`.
  - **Hlina:** výkop cesty sa už nefarbí (`terrainFinish` farbí len pri `cut`). Položený úsek dostane rovný pás hliny len pod cestou: `paintRoadBand` → `GXTerrainHost::terrainPaint` → `GXWorldStream::paintDirt(..., ragged = FALSE)`.
  - Zostáva: na stúpaní pláva cesta najviac stúpanie × políčko (pri 12 % ~0,3 m). Tak je to v `getMaxCellHeight` aj pri cestách sveta.
  - Build prešiel. Staging čaká, kým majiteľ zavrie hru. **V hre netestované.**

## 73. Ostnatý drôt: WALL + WIRE a riadok STRUCTURES (12. 12.)
Majiteľ: „niektoré štruktúry sa mi nepáčia (páči sa mi bunker a guard tower) … pridaj ostnatý plot a aj uprav Wall“; „výška 0 = plot na zemi, vyvýšený = zdvihne sa aj terén a neprejdú ani tanky“.
- **Riadok STRUCTURES:** TOWER, BUNKER, BARBED WIRE. Definície ostatných piatich v `structures.ini` ostávajú, lebo odparkované kusy sa obnovujú podľa mena.
- **WALL v páse TERRAIN:** klik = WALL+WIRE, ďalší klik = holý WALL, ďalší = vypnúť. Koliesko mení výšku, s drôtom od 0.
  - BARBED WIRE v riadku STRUCTURES je ten istý nástroj s výškou 0.
  - Radlica (V): R ide LEVEL → RAMP → DIG → WALL + WIRE → WALL → ROAD. S drôtom ide Q/E až na 0.
- **Objekty (`worldserver/structures.ini`), oba odvodené z `ChainLinkFence01`:**
  - `EARTH_Wire` (výška 0): plot pre pathfinder. Pechota ho obchádza, Humvee, tank aj dozér ho zvalcujú (`ToppleUpdate`).
  - `EARTH_WireWall` (výška od 0,5 m): `STRUCTURE` bez `FenceWidth`, prekážka pre všetkých, nedá sa zvalcovať.
  - Oba majú 200 hp a nie sú na radare.
  - **Pasca:** `classifyFence` kladie plot od `FenceXOffset` pred stredom, nie okolo stredu. Preto `FenceXOffset = 15.5`, inak by bola polovica kusu priechodná.
- **Model (`worldserver/wireart.py`):** hra má nepoužitý `PMBarbwire2`, ale leží pozdĺž osi Y. Skript ho prečíta z hry majiteľa, otočí o 90° a zapíše `game/Art/W3D/ZHEWire.w3d`. Volá ho `server.py` pri otvorení sveta. V repozitári ani v balíku nie je nič od EA.
- **Stavba (`GXTerrainWork::wireWork`):** kusy po 28 jednotiek (7 m), $25 za kus pri položení.
  - Na múre sa kus položí, keď je zem pod ním v polovici výšky, a zvyšok sa vezie s ňou (`settleWire` ho aj nakloní podľa svahu).
  - Bez peňazí stavba čaká (WIRE - WAITING FOR $25).
  - Posádka stojí vedľa čiary, aby drôt nezvalcovala. Jednotka na mieste kusu má 12 s na odchod.
  - Múr cez starší drôt na zemi: starý kus sa zdvihne zadarmo.
- **Streamovanie:** drôt sa parkuje ako jednotky a po návrate znova blokuje cestu. Nepočíta sa ako jednotka na mape, ako obranca mesta ani ako držanie mesta.
- **Obmedzenia:**
  - Vlastné vozidlá zvalcujú aj vlastný drôt na zemi a vlastná pechota ho musí obísť. Brána zatiaľ nie je.
  - Vyvýšený drôt je pre hru stavba, nepriateľ naň môže strieľať.
  - Model zapisuje server do `game/`. Klient na iPade ho potrebuje skopírovať tak ako mapy.
- **Stav:** build a staging prešli (12. 12. 2:00). Výstup chunkov sa nemení, `GEN_VERSION` ostáva 64. **V hre netestované.** Testovacia pomôcka: `ZHE_EARTHTEST=wall` alebo `wire`.

## 74. Dózer: zamŕzanie na strmom teréne a rýchlejšie úpravy (12. 12.)
Majiteľ: „fixni dózer, aby rýchlejšie staval plošinu, rampu v automatickom režime, má problém, keď je terén strmý, a akoby zamrzne“.
- **Príčiny (z kódu):**
  - Dózer rezal všetko v dosahu rovno na cieľ. Na svahu tak ostal v jame so stenami nad 9,8 jednotky na políčko, čo je pre pathfinder útes, aj s políčkami vedľa neho.
  - Stále dostával príkaz ísť na políčko s najväčším zvyškom, aj keď sa tam nedalo dôjsť, a to v každom kroku znova.
  - Zem pod ním klesala rýchlejšie, než padá. Hra ho brala ako vo vzduchu, kde nejazdí.
  - Zóny pathfindera sa po zmene terénu prepočítajú až do 10 s.
- **Oprava (`GXTerrainWork.cpp`):**
  - `benchRoom`: medzi susednými políčkami nikdy nevznikne schod nad 9 jednotiek, okrem tvaru samotnej úlohy. Dózer má vždy cestu von.
  - `pickSpot`: ide tam, kde je najviac zeme na čas cesty, a len kam sa podľa pathfindera dostane (`clientSafeQuickDoesPathExist`). Nový príkaz najviac raz za sekundu.
  - **Poistka:** ak 2 s nemá čo robiť v dosahu a nehýbe sa, pracuje na najbližších políčkach odtiaľ, kde stojí, do 100 m od úlohy. Úloha sa tak vždy dokončí. Ďalej než 100 m: IT CANNOT GET THERE.
  - `standing` a `settle`: kto stojí na zemi, sa zistí pred zápisom terénu a potom sa naň položí.
  - Múr a priekopa sa robia zvonka. To isté čakanie má aj kladenie povrchu cesty.
  - `AIPathfind.cpp` `gxUpdateTerrainRegion`: zóny sa opravia aj od políčok pred zmenenou oblasťou.
- **Rýchlosť:** výkon dózera 180 → 900, robotníka 72 → 360, dosah 4,5 → 8 políčok (20 m). Posledné drobné zvyšky (do 1,5 %) sa dorovnajú naraz, plošina je presne rovná.
- **Simulácia mimo hry (nový postup, 1 dózer):** plošina 60 × 40 m na svahu 50 % za 38 s, na svahu 80 % za 56 s; 100 × 75 m na svahu 50 % za 69 s; strmá rampa 125 m za 33 s. Na prudšom svahu (130 %, skúšané ešte s dosahom 6,5) pracoval takmer stále z miesta, ale dokončil.
- **Výkon:** zápis terénu je po dózeroch, nie jeden spoločný obdĺžnik. Zápis nad 3 ms sa loguje (`earthworks: write …`).
- **Stav:** v tom istom builde ako 73. **V hre netestované.**

## 75. SKIRMISH proti AI na skutočnom mieste, prototyp A (12. 12.)
Návrh, postup, namerané hodnoty a čo overiť v hre: `HANDOFF\SKIRMISH.md`. Nové súbory: `worldserver/skirmish.py`, `GXSkirmish.h/.cpp`, `Play OpenWorld - test skirmish.cmd`. Zmenené: `server.py` (protokol 13), `worldmap.py`, `GXWorldStream.h/.cpp`, `GXWorldExploreMenu.cpp`, `MainMenu.cpp`, `QuitMenu.cpp` (Restart je v streamovanom svete vypnutý). V hre ešte nevyskúšané.

## 76. EARTH SKIRMISH: vlastné menu (12. 12.)
Etapa B, podrobnosti v `HANDOFF\SKIRMISH.md`. Nové súbory `GXEarthSkirmish.h/.cpp`.

## 77. RoadCraft v 3. osobe: plynulé cesty, ASCEND / FLAT / DESCEND, asfalt, LEVEL od kliknutia (12. 12.)
- **Príčina schodov:** čepeľ merala rampu aj cestu v každom kroku od výšky, v ktorej práve stál dózer, a ten stál na tom, čo sám vyrezal. Kusy cesty sa navyše vyhladzovali každý zvlášť.
- **Oprava (`GXTerrainWork.cpp`):** čepeľ kladie jednu výškovú čiaru od miesta, kde sa stlačí tlačidlo (`bladeBegin`, `bladeAdvance`, `trackZ`). Sklon sa mení postupne (`kGradeTurn`), zem sa reže presne na čiaru a `gradeRoad` berie tú istú čiaru, takže kusy na seba nadväzujú. Pri cúvaní sa nereže.
- **Ovládanie ROAD a RAMP:** Q stúpa, E klesá (ROAD po 2 % do ±20 %, RAMP po 5 % do ±40 %), držanie opakuje, F prepína FLAT a ALONG THE LAND (predvolené, ROAD najviac 12 %, RAMP 20 %). Biele čiary pred čepeľou ukazujú nastavený sklon.
- **G** (ROAD): štrk / asfalt. Nová asfaltová cesta 45 $ za 10 m. Jazda s asfaltom po vlastnej štrkovej ceste ju vyasfaltuje za 30 $.
- **LEVEL:** značka je výška zeme pod dózerom pri stlačení tlačidla. Q / E posun od nej platí pre jeden záber, potom sa vynuluje. Rovnako v lište TERRAIN po každej úlohe.
- **Strategický pohľad (trasa ROAD):** výškový profil trasy sa trikrát vyhladí (25 m), bez zlomov.
- **Simulácia mimo hry** (kopec 28 %): zmena sklonu na 1,35 m najviac 37 % pred opravou, pod 1 % po nej.

## 78. LOCK AREA: zamknutá oblasť v World Exploration (12. 12.)
- Tlačidlo vpravo hore (aj na dotyk) alebo Ctrl+L. Okno sveta sa neposúva, mesto, cesty a stromy ostávajú položené okolo miesta zamknutia (`focusChunk` vracia stred zámku) a kamera ostáva v oblasti 1,4 × 1,4 km (`kLockReach`).
- Pri zamknutí sa mesto raz donačíta do 7 chunkov (`kLockRing`), po pár objektoch za snímku. Blízko okraja okna sa svet najprv raz posunie.
- Jednotka hraná cez V môže z oblasti odísť, zámok sa vtedy sám uvoľní.
- Nie je v dobývaní, na FrontLine s pevným bojiskom ani v skirmishi (tam okno stojí stále).

## 79. Kopce s hlinou a zeleňou, piesok v púšťach (`GEN_VERSION` 65, 12. 12.)
- **Kopce (`chunkgen._hillside`):** doteraz bola od sklonu 37° všade skala a nad 1200 m všetko, čo WorldCover vidí ako holé. Teraz rozhoduje zeleň zo satelitnej snímky (`SnowTiles.greenness`, nad 1400 m) alebo z WorldCover, sklon a tvar: hrebene sú skalnaté, žľaby hlinité a zelené. Nad 62° ostáva len skala. Rysy: skala 96 % → 58 %, tráva 1 % → 15 %, hlina 1 % → 26 %.
- **Púšte (`chunkgen._desert`):** doteraz bola bez nakreslenej duny v mape všade tráva. Teraz je piesok tam, kde WorldCover vidí holú zem alebo zástavbu a aspoň ~45 % otvorenej krajiny naokolo (6 km, v mestách 24 km) je holé. Polia, parky a lesy ostávajú zelené, namiesto listnáčov sú palmy z hry.
- Púšť sa skúma len do 36° šírky a v strednej Ázii, Veľkej panve a Patagónii (`DESERT_BOXES`). Kras na Jadrane ostáva skalnatý.
- Vzdialená krajina: holá zem je pod 36° piesková (`makeHorizonLook`).
- **Overené mimo hry:** Rysy a Poltár z dát na disku, púšť na umelom krajinnom pokryve. Hranice chunkov sedia. Skutočná púšť (Dubaj, Káhira) ešte nie.

**Stav 76 – 79:** build a nasadenie prešli (12. 12.), **v hre netestované, necommitnuté.**

## 80. Po prvom zápase EARTH SKIRMISH: AI, krátery, odzoomovanie, farba zeme (12. 12.)
- **AI nestavali a hra sa správala ako multiplayer.** Mapa zápasu mala len strany America / China / GLA. AI s generálom (napr. Toxin) tak nedostala skript a hra z nej spravila človeka bez mozgu (`Player::initFromDict`, `forceHuman`). Preto odmietal aj DEBUG. `worldmap.add_generals` zapíše do mapy zápasu všetkých 12 armád. Mapa zápasu sa píše pri každom zápase nanovo, `GEN_VERSION` ostáva 65.
  - Rovnakú medzeru má šablóna generátora máp (`generator/template.map`), tam ešte neopravené.
- **Krátery:** stopa výbuchu sa delila podľa inej uhlopriečky bunky než zem (`BaseHeightMap::updateScorches`), takže cez ňu zem presvitala po kúskoch. Hlina je už len pod veľkými krátermi (polomer od 14) a ako súvislá škvrna, nie náhodné políčka (`digCrater`).
- **Čierny štvorec pod mapou pri odzoomovaní:** Vanguard kreslí pod svetom neviditeľnú podlahu vo výške -100 (`gxDrawUnderworldFloor`, len hĺbka). Sliač stojí 4000 jednotiek nad ňou, takže zboku trčala popri mape a vzdialená krajina sa cez ňu nenakreslila. Vo World Exploration už nie je. Kosti, ktoré skrývala, sa nekreslia vôbec (`MeshClass::GxFloorZ`, 100 m pod najnižšou zemou okna).
- **Okraj mapy:** hmla vojny sa na posledných 400 m vytráca do stratena (`W3DShroud::gxEdgeLift`), lebo krajina za mapou žiadnu nemá. Mení sa len kreslená textúra, viditeľnosť jednotiek nie.
- **Plynulé približovanie:** kolieskom sa kamera hýbe kriticky tlmenou pružinou na logaritme výšky (`W3DView::zoomCameraToDesiredHeight`). Predtým sa pri každom cvaknutí rozbehla naplno a do ďalšieho skoro zastala.
- **Satelitná farba na celej zemi:** rovnaká farebná mapa ako pri poliach teraz farbí aj trávu (70 %), piesok (60 %), hlinu a skaly (40 %). Dlažba, asfalt a sneh nie. Žiadny ďalší prechod ani textúra. Prepínač v DEV sa volá SATELLITE GROUND.
- **Regulátor kvality** (`GXLookGovernor`) pri nízkom FPS vypínal vrstvu s touto farbou a o chvíľu ju zapínal. Kým je satelitná farba zapnutá, zem necháva na plnej kvalite (okrem iPadu a iPhonu).
- **Namerané v tom zápase (4K, AA 8x, 144 Hz):** pri pohľade z výšky sú snímky 13,9 alebo 20,8 ms, čiže 2 alebo 3 obnovenia monitora. To striedanie je trhanie, ktoré kód kamery neopraví. Skúsiť AA 4x.

**Stav 80:** nasadené a hrané (12. 12.). Majiteľ potvrdil, že AI stavajú. Krátery a farbu zeme ešte nepotvrdil. Necommitnuté.

## 81. Plynulý zoom cez mraky, 12 hráčov, arény do 5 km, rýchle náboje (12. 12., build 33 – 44)
- **Prečo zoom trhal (zmerané):** kamera a „orbita“ nad stropom kamery mali každá svoj krok a svoje tempo, a prechod do vzdialeného pohľadu bežal podľa času, nie podľa výšky. Von: 1,1 s státia na 1950 – 1982 m a skok 3,8×. Dnu: skok 1,5× a 1,7 s státia.
- **Teraz:** jeden zoom od zeme po vesmír (`GXHorizon::zoomWheel`, `zoomStep`): kritická pružina na logaritme celej výšky, krok kolieska plynule rastie 1,1 → 1,4. Prechod je priamou funkciou výšky. Scéna, vzdialená krajina, častice a mraky sa kreslia tou istou zdvihnutou kamerou (`raisedCamera`). Mraky v prechode sú tri vrstvy, ktoré idú proti oku. Namerané po oprave: **0 skokov, 0 ms státia** vo vnútri pohybu, oboma smermi.
- Zoom sa už nezastaví ani počas posúvania mapy (`m_gxWheelZoom`).
- **Tieň mrakov na okraji mapy:** na mape bol bez oparu, v krajine za ňou v opare, preto mapa končila tmavou rovnou hranou. Tieň na mape teraz dostáva ten istý opar (`drawGroundShadows`).
- **Rada „AA 4x“ zo sekcie 80 neplatí:** AA 8x, 4x aj 0 majú v 4K rovnaké časy snímok (13 – 20 ms počas letu kamery).
- **EARTH SKIRMISH pre 2 až 12 hráčov, arény 3,4 / 4,0 / 5,0 km** (21, 25, 31 chunkov). Mapa vo výbere miesta sa dá posúvať ťahaním. Podrobnosti a čísla: `HANDOFF/SKIRMISH.md`.
- **Starý svetový server ostával bežať po úprave** a hra ho potichu používala ďalej. Nový server si teraz pri štarte starý vystrieda, ak naň nie je pripojená hra (správa 30 RELIEVE, `server.py`). Na Windows už dva servery nemôžu mať jeden port naraz.
- **Náboje hranej jednotky:** stopa guľometu letela 600 jednotiek za sekundu (150 m/s, pohľad zhora a dostrel 50 m). V 1. a 3. osobe teraz letí najmenej 1000 m/s a do 600 m je v cieli za 0,1 s (`g_gxBulletShots`, `gxShotPace` vo `FXList.cpp`). Stopa je žltá, hrubšia a do 25 m dlhá, lebo pôvodná sivá čiara sa pri tej rýchlosti stratila (hrdinské jednotky majú svoju farbu). Platí pre všetky zbrane bez vlastnej strely (Comanche, Humvee, Gattling, pechota), aj pre okamih zásahu. Rakety a granáty sa nemenia, pohľad zhora tiež nie.
- **Testovač `tools/gametest.py`:** spustí hru bez myši, otvorí miesto alebo celé menu EARTH SKIRMISH (`--earth --window 25 --players 12`), točí kolieskom (`--zoom`), fotí okno a vypíše plynulosť. Pracuje s kópiou nastavení. Keď v teste niekto hrá, hru nechá bežať. `--burst "20 60"` odfotí od 20. sekundy 60 snímok tesne za sebou (na pohyb a strely).
- **Vzorkovač `tools/sampleprof.py`** (Windows): ukáže, v ktorých funkciách trávi bežiaca hra čas hlavného vlákna.
- **Satelitná farba chýbala na 5 km aréne** (majiteľ: „prečo je len textúra“): okno 31 sa nezmestilo do mapy farieb 1024 a vrstva sa celá vypla. Okno 31 má teraz mapu 2048 (o 16 MB pamäte GPU viac, `kSatMapBig`). Keby sa okno nezmestilo, nastavenie hráča ostáva zapnuté.
- **Voda sa pri každom kuse hladiny pýtala ovládača na typ grafickej karty** (`W3DShaderManager::getChipset`). Teraz raz pre zariadenie: pohľad na celých 5 km 47 → 52 FPS.

**Stav 81:** build 44 nasadený a prešiel testami v hre (12. 12.). Necommitnuté.

## Plán do budúcnosti (majiteľov nápad, 6. 12.): stavanie základne z výšky
- Zo strategickej výšky (10 až 20 km) klikom založiť predsunutú základňu. Dorazí Chinookom alebo zhozom a dozer ju postaví (stojí čas aj peniaze).
- Mimo okna sveta je základňa len značka s jednoduchou simuláciou (produkcia, územie, sila). Pri priblížení sa zhmotní do skutočných objektov, podobne ako dnes parkované jednotky.
- Server vyberie vhodné miesto: nie mesto, voda ani strmý svah, ideálne pri cestách a letiskách. Prepojiť s územím obcí z dobývania.
- Začať až keď bude hra zblízka vyladená.
