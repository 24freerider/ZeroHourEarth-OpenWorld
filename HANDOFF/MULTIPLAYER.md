# EARTH SKIRMISH pre viac hráčov: plán prvej časti

Stav 12. 12. 2026: majiteľ plán aj s obmedzeniami schválil. **Krok 1 je hotový a overený aj v hre (build 50, 12. 12.).** Kroky 2 až 5 nezačali.

## Čo hráč dostane
Viac ľudí (a AI) hrá proti sebe na skutočnom mieste na Zemi, v pevnej aréne ako dnes v EARTH SKIRMISH.

1. Hostiteľ otvorí **MULTIPLAYER > NETWORK**, založí hru a v miestnosti klikne na nové tlačidlo **SELECT PLACE** vedľa výberu mapy. Otvorí sa ten istý výber miesta, veľkosti a štartov ako v EARTH SKIRMISH.
2. Aréna sa pripraví a uloží ako obyčajná vlastná mapa, napríklad „EARTH Poltár 2.7 km“. Ostatní hneď vidia jej názov, obrázok a štarty.
3. Hostiteľ stlačí START. Kto mapu nemá, dostane ju. Potom sa miestnosť vráti a druhý START spustí zápas. Takto Vanguard posiela vlastné mapy už dnes.
4. Uložená aréna zostane v zozname máp a dá sa hrať znova aj bez world servera.

Online hra (MULTIPLAYER > ONLINE) použije to isté, ale až keď bude LAN overená.

## Hlavné rozhodnutie: aréna je obyčajná vlastná mapa s balíkom sveta
Priečinok vlastnej mapy dostane k `.map`, `map.ini` a obrázku jeden súbor navyše, `.gxa`: balík s celým svetom arény (výšky, zem, cesty, voda, domy, stromy, štarty). V zápase hra číta svet z balíka, nie zo servera.

Prečo takto:
- Všetci majú bajt po bajte rovnaký svet a celý ešte pred štartom.
- Prenos, kontrola „kto mapu nemá“ a návrat do miestnosti už vo Vanguarde sú (`FileTransfer.cpp`, `GameInfo.cpp`, `LANAPICallbacks.cpp`).
- Ostatní hráči na zápas nepotrebujú Python ani world server. Platí to aj pre iPad.
- Uloženú arénu môže hostiť aj iPad. Pripraviť novú vie len počítač s world serverom.

### Veľkosť (zmerané na hotových balíkoch, krok 1)
| Aréna | Balík `.gxa` (celý svet, mapa aj obrázok) | Priečinok na disku, s rozbalenou `.map` |
|---|---|---|
| 2,1 km, Poltár, 4 štarty | 3,9 MB | 22 MB |
| 2,7 km, Poltár, 5 štartov | 5,8 MB | 32 MB |
| 5,0 km, Poltár, 8 štartov | 11,7 MB | 80 MB |

Od verzie 2 je v balíku aj 480 m sveta za hranicou arény na každej strane (pozri SKIRMISH.md, „Okraj arény“). Bez neho mala aréna 2,1 km 2,0 MB a 5,0 km 8,3 MB. Posielať sa bude len balík, `.map` sa z neho rozbalí. Arény v meste s okrajom nie sú zmerané.

### Odhad pred krokom 1 (nahradený tabuľkou vyššie)
| Aréna | Svet, dnešné balenie | Svet, lepšie balenie | Podkladová mapa navyše | Spolu |
|---|---|---|---|---|
| 2,7 km, vidiek | 4,2 MB | 2,3–2,7 MB | 1,9–3,2 MB | asi 4–6 MB |
| 2,7 km, Bratislava | 6,7 MB | 4,8–5,6 MB | 1,9–3,2 MB | asi 7–9 MB |
| 5,0 km, vidiek | 15,1 MB | 8,5–9,8 MB | 6,6–10,8 MB | asi 15–21 MB |

Nižšie číslo je LZMA, vyššie zlib. Engine má zlib, LZMA nie, takže treba rátať s vyšším. 5,0 km v meste nie je zmerané, odhad je okolo 30 MB.

Vanguard dnes pošle mapu najviac 5 MB a na súbor dáva 1 minútu. Balík preto potrebuje vlastný strop a čas podľa veľkosti. Rýchlosť prenosu cez herné spojenie ešte nepoznám, zmeria sa v kroku 3.

## Čo dnes rozbije zhodu medzi počítačmi
Vanguard posiela len príkazy hráčov. Každý počítač musí spočítať presne to isté, inak sa zápas rozíde.

| Miesto | Problém | Riešenie |
|---|---|---|
| `GXWorldStream::logicUpdateBody` | Kúsky sveta, mosty a hľadanie ciest sa menia podľa hodín a kamery | V MP celý svet pri načítaní, potom žiadne dodávanie |
| `battleCratersUpdate`, `battleFlush` | Krátery hlásia hľadaniu ciest raz za sekundu podľa hodín | Podľa počtu krokov hry |
| `digCrater` | `cosf` počíta každý systém trochu inak | Funkcie `Sin`/`Cos` enginu |
| `applyWorldLook`, `m_shroudReapplyAt` | Hmla sa nastaví len miestnemu hráčovi | Rovnako pre všetkých hráčov |
| `GXUnitLevels.cpp:56` | Levely do 10 má len „môj“ hráč, ostatní do 5 | Všetci ľudia do 10, AI do 5 |
| `rebuildBridges` | Bez okna sa mosty nepostavia | Oddeliť herný most od kreslenia |
| `trafficUpdate`, `trainUpdate`, `ambienceUpdate` | Autá, vlaky a zvuky okolia sú herné objekty okolo kamery | V MP vypnuté |
| `GXUnitView`, `GXTerrainWork`, `GXMapEvents`, LOCK, kufor, atómovka z dozéra | Menia svet priamo, nie príkazom | V MP vypnuté |
| `simsourcedigest_watcher.cmake` | Kontrola zhody verzií nepozná naše súbory. Dve rôzne verzie modu by sa tvárili ako rovnaké | Pridať `GXWorldStream`, `GXUnitLevels`, `GXSkirmish` a verziu balíka |

**Oprava staršieho tvrdenia:** kontrola zhody (CRC) v multiplayeri vypnutá nie je. `GameLogic.cpp:4690` ju vypína len pre hru jedného hráča. V MP beží každých 200 krokov (asi 3,3 s). Pri asi 4000 objektoch stála 15–20 ms, takže môže byť vidieť krátke trhnutie. Zmeria sa v kroku 2.

## Kroky
Po každom kroku je kontrola. Ďalší krok začne, až keď prejde.

### 0. Commit hotovej práce
V `engine\` je 51 necommitnutých zmien, aj z iných sedení. Najprv ich potvrdiť a commitnúť, aby sa dalo vrátiť.

### 1. Balík a hranie z neho
- `worldserver\arenapack.py` (nový): zo zápasu (`skirmish.Match`) zapíše priečinok mapy s `.map`, `map.ini`, obrázkom a `.gxa`. Balík má verziu, rozmery, štarty a kontrolný súčet. Neúplnú arénu (chýbajúce mapové dáta) odmietne.
- `worldserver\server.py`: nová správa „zabaľ arénu“, protokol 15.
- `engine\...\GXArenaPack.cpp/.h` (nové): čítanie balíka cez súborový systém enginu, bez Windows funkcií.
- `GXWorldStream.cpp`: druhý zdroj kúskov popri serveri. `onMapLoaded` dnes spozná svet podľa názvu mapy, po novom aj podľa `.gxa`.
- **Kontrola:** tá istá aréna zo servera a z balíka má rovnaké výšky, objekty, cesty a mosty (porovná sa súčet). Arénu pustí aj EARTH SKIRMISH pre jedného hráča.

**Ako je krok 1 spravený (12. 12., build 48 až 50):**
- `arenapack.py` (formát je opísaný na jeho začiatku, `VERSION` 2: hlavička má okno arény a šírku okraja, kúsky sú z celej mapy), správy `PACK` 20 / `R_PACK` 118 a `LOOK` 21 v `server.py` (protokol 16, OPENED končí šírkou okraja). LOOK povie serveru len miesto, aby k aréne z balíka poslal horizont a satelit.
- `GXArenaPack.h/.cpp` (`Core/GameEngineDevice`): čítanie a zápis cez `TheFileSystem`. Súbor môže prísť od cudzieho hráča, preto sa kontroluje súčet, každá veľkosť, celková rozbalená veľkosť (300 MB), názov priečinka aj každé číslo (žiadne NaN ani nekonečno).
- `GXWorldStream::enterPacked()`: volá sa z `onMapLoaded`, keď má mapa vedľa seba `.gxa`. Všetky kúsky sveta sú v pamäti hneď, zo servera sa nič nežiada. V sieťovej hre je to do kroku 2 vypnuté: mapa sa hrá bez sveta.
- `gxMapTitleOf` (`MapUtil`): uložená aréna je v zozname máp ako „Poltár, 2.7 km (4)“ a jej rozmer je len ihrisko, bez okraja.
- **Názov priečinka nesmie mať bodku.** Hľadanie podpriečinkov vo Windows (`Win32LocalFileSystem`, vzor `*.`) taký priečinok vynechá a aréna by nebola v zozname. Preto „Earth Poltar 2100m 4p 5c50“.
- EARTH SKIRMISH: tlačidlo **SAVE ARENA** pod SELECT PLACE, uložené arény v zozname SELECT PLACE zelenou ako „SAVED: …“. Idú hrať aj bez servera, aj z obyčajného SKIRMISH.
- `GXWorldStream::logWorldSum()`: každý skirmish na konci načítania zapíše riadok `the world's sum`: krajina, cesty, voda, veci, zem v hre, mosty, objekty. Dve hry toho istého zápasu ho musia mať rovnaký.

**Overené bez hry (formát 2):** tri arény (361, 529 a 1369 kúskov) prečítané kódom hry sú bajt po bajte rovnaké ako zo servera, aj ich `.map` a `map.ini`. To isté platí pre balík poslaný cez skutočné spojenie oproti kúskom, ktoré server posiela do hry (0 rozdielov z 361). 290 poškodených alebo podvrhnutých súborov: žiadny pád ani čítanie mimo pamäte (AddressSanitizer).

**Overené v hre (build 50, Poltár, okno 13, 4 hráči):** zápas zo servera, z uloženej arény a z uloženej arény bez servera má rovnaký súčet (krajina, cesty, voda, 37 632 vecí, zem, 12 mostov, 4379 objektov). Uloženie trvá 0,1 s, balík 3,5 MB, bez servera je svet pripravený za 8 s. Od buildu 52 sa inak vyberajú mosty, súčet mostov sa preto porovnáva len medzi hrami toho istého buildu.

**Ako to zopakovať:**
```
python tools/gametest.py --earth --window 13 --players 4 --place "Poltár" --seconds 40 --out logs/served
python tools/gametest.py --earth --window 13 --players 4 --place "Poltár" --pack --seconds 40 --out logs/packed
python tools/gametest.py --sums logs/served logs/packed
python tools/gametest.py --earth --place saved --keep --no-server --seconds 40 --out logs/packed
python tools/gametest.py --sums logs/served logs/packed
```

### 2. Rovnaký výpočet na každom počítači
- `GXWorldSettings`: nový príznak spoločného zápasu. Vypne všetko z tabuľky vyššie a obíde hodiny aj kameru.
- Opravy kráterov, hmly, levelov, mostov a digestu podľa tabuľky.
- **Kontrola:** dve hry na jednom počítači cez `-headless -lanhost` a `-lanjoin`, bez okna a bez myši, s AI a s boom. Bez okna si hra zapisuje CRC každého kroku, takže sa nájde prvý rozdielny krok. Skript `tools\mptest.py`.
- Potom jedna hra s oknom a jedna bez neho, s inou kamerou a s umelým spomalením.
- **Rozhodnutie:** ak sa zhoda nepodarí udržať 20 minút, zastavím a poviem prečo. Lobby sa dovtedy nerobí.

### 3. Prenos
- `ConnectionManager.cpp`: typ `.gxa` s vlastným stropom 40 MB a kontrolou obsahu.
- `FileTransfer.cpp`, `MapUtil.cpp`: `.gxa` medzi súbormi mapy, čas podľa veľkosti, prijatý `.map` sa rozbalí z balíka, lebo má 14 MB a viac.
- `GameInfo.cpp` (`GetMapDataHash`): súčet balíka sa porovná s hostiteľom. Kto má iný, dostane ho znova.
- **Kontrola:** prenos medzi dvoma hrami, prerušený prenos, poškodený súbor, starší balík toho istého miesta.

### 4. Miestnosť
- `GXEarthSkirmish.cpp`: výber miesta oddeliť od obrazovky skirmishu, aby ho vedela otvoriť aj sieťová miestnosť.
- `LanGameOptionsMenu.cpp`: tlačidlo SELECT PLACE len pre hostiteľa, postup prípravy, názov a obrázok pre všetkých. Hmlu a čas dňa volí hostiteľ a pošlú sa v nastaveniach hry.
- **Kontrola:** dve hry s oknom na jednom počítači, štarty, tímy, AI, odchod hráča, odveta na tej istej mape.

### 5. Skutočný test
Dva počítače v sieti, celý zápas. Toto musí spraviť majiteľ, ja druhý počítač nemám.

## Čo v prvej časti nebude
- **V (prvá a tretia osoba) a START AS.** Riadenie jednotky dnes mení hru priamo. Muselo by ísť cez sieťové príkazy, to patrí do druhej časti.
- RoadCraft, LEVEL, WALL, vlastné štruktúry a zemné práce dozérov. Základňa sa stavia podľa bežných pravidiel hry.
- Autá, vlaky, zvuky okolia, udalosti na mape, LOCK AREA, DEBUG.
- Spoločný WORLD EXPLORATION. Nie je plánovaný vôbec.

## Obmedzenia
- **Rovnaká verzia modu u všetkých.** Po kroku 2 hra rozdielnu verziu odmietne sama.
- **Linux, macOS a iPad:** kód bude prenosný, ale dnes staviame a skúšame len Windows. Zápas medzi systémami bude neoverený, kým preň nebude build a test.
- **iPad** vie hostiť len uloženú arénu.
- **Najpomalší počítač brzdí všetkých.** Preto na začiatok arény 1,1 až 2,7 km. Na vidieku sa aj do 2,7 km zmestí 12 hráčov (Poltár). Väčšie sa povolia po zmeraní.
- **Online:** hra ide cez relay, ktorý nie je náš, a jeho limity nepoznám. Najprv teda LAN.
- **Bez world servera** hráč neuvidí vzdialený horizont a satelitné farby. Na hru to nemá vplyv.

## Riziká
1. Nájdenie všetkých rozdielov vo výpočte (krok 2) je najväčšia neznáma. Preto je pred lobby.
2. Nevyskúšané: či náš svet funguje v hre bez okna. Ak nie, testy pôjdu s dvoma oknami a budú pomalšie.
3. Zhoda medzi Windows a inými systémami závisí aj od Vanguardu. Jeho kontrola matematiky na to dnes len upozorní.
