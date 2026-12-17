# SKIRMISH vo World Exploration (17/12/2026): naprogramované (engine fe92ea8), v hre ešte nevyskúšané

Majiteľ schválil: v zamknutej oblasti (LOCK) tlačidlo SKIRMISH pod TRAVEL, štarty sa klikajú priamo do 3D terénu,
PLAY = krátke nové nahratie, po zápase späť do sveta na to isté miesto. Aréna má veľkosť z menu EARTH SKIRMISH
(`EarthWindow` v EarthSkirmish.ini, predvolene 13).

## Zistené (overené v kóde)
- Server: M_ARENA / M_STARTS bežia na vlastnom vlákne aj počas sveta (vlastná session + LivePool pre to isté miesto).
  `skirmish.Arena.x0 = cx0 * chunk_units` a štarty sú vzhľadom na roh arény. Kotva siete je `snap_anchor(lat, lon)`,
  takže sieť arény sedí so sieťou sveta, ak sa pýta s `m_openPlace`. **M_CLOSE posielať nesmie** (zavrie aj svet).
- Engine `GXWorldStream::askArena` dnes odmieta, keď `m_active`: túto podmienku treba pustiť.
- Súradnice: hra má pôvod v rohu okna, takže x v hre = (absCx - m_winCx) * 640 + lokálne.
  Stred arény: `cx0 = m_winCx + m_lockCx - W/2` (rovnako pre cy0).
- Vzory: tlačidlo `drawTravel` / `travelButtonAt` / `lockInput` (~11377–11872), čiara po zemi v `drawLock`,
  odchod zo sveta pri `m_travelGo` (~7401), klik na zem `TheTacticalView->screenToTerrain`.
- Automatický lobby + ButtonStart už existuje: `autoStep` / `autoSlots` v GXEarthSkirmish.cpp (premenná `s_auto`).
  Po zápase sa lobby znova otvorí (`lobbyOpening`).

## Kroky
1. GXWorldStream.h: `Int GXEarthSkirmishWindow();`,
   `void GXEarthSkirmishFromWorld(place, window, cx0, cy0, starts, mine, ai, Bool lobby);`,
   `void GXWorldExploreReturn(const GXWorldPlace &);`
2. GXEarthSkirmish.cpp: odložený zápas zo sveta.
   - `mainMenuUpdate` volá `choose(TRUE)` a push lobby.
   - `lobbyOpening` prepíše `s_choice`.
   - `lobbyUpdate` počká na READY, potom spraví to isté ako autoSlots (AI podľa voľby) a ButtonStart.
     Pri MORE OPTIONS zostane v lobby.
   - Po zápase (návrat do lobby) ButtonBack a `GXWorldExploreReturn`.
3. GXWorldExploreMenu.cpp: `GXWorldExploreReturn` otvorí obrazovku, vyhľadá miesto (najbližšie lat/lon) a spustí ho (vzor `s_auto` 2→3).
4. GXWorldStream.cpp: tlačidlo SKIRMISH, keď `m_lockOn`, a režim návrhu:
   - pri vstupe askArena(ARENA_STAYS, here) a navrhnuté štarty;
   - klik na zem štart pridá, klik na štart ho zmaže; po každej zmene checkStarts;
   - na zemi hranica arény a štvorce základní (zelené / červené) s číslami;
   - panel: STARTS N, SUGGEST, YOUR START, AI, PLAY, MORE OPTIONS, CANCEL;
   - vypnutie LOCK ukončí návrh;
   - PLAY volá GXEarthSkirmishFromWorld a odchod ako TRAVEL, bez Reopen.
5. Build (BelowNormal), stage, graphify update. Spustiť hru len so súhlasom.

Obmedzenie, ktoré treba povedať majiteľovi: kamera v zamknutej oblasti dosiahne 1,4 km, aréna môže byť väčšia,
takže štarty pri jej okraji sa dajú dať len cez SUGGEST alebo klikom na viditeľnú zem.
