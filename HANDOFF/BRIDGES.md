# Mosty – odovzdávací dokument pre ChatGPT

Stav k 13. 12. 2026. Úloha: **vlastné modely mostov podľa skutočného tvaru**. Robí ju ChatGPT, majiteľ testuje v hre.
Tento dokument stačí na začatie. Ostatné dokumenty otváraj, len keď na ne odkazuje.

## 1. Pravidlá majiteľa

- Odpovedaj po slovensky, stručne.
- **Hru ani `tools\run-test.ps1` nespúšťaj bez jeho súhlasu.** Hrá v druhom okne a test hýbe skutočnou myšou.
- Pred kódom mu ukáž krátky plán a počkaj na „áno“.
- Po každej zmene výstupu servera zvýš `GEN_VERSION` v `worldserver\chunkgen.py` (teraz **69**).
- Každé obmedzenie povedz vopred: beží to na Windows, Linuxe, macOS aj iPade. Nástroje píš v Pythone, v engine používaj
  jeho vlastné vrstvy, nie Win32.
- Nová služba alebo sťahovanie súboru potrebuje jeho súhlas (názov, zdroj, veľkosť, licencia).
- 3D model Bratislavy od firiem (EUROSENSE a podobné) nepouži, kým nie je písomný súhlas.

### Git
Východisko je verzia na GitHube z 13. 12. 2026. Sú to dva repozitáre:
- mód `24freerider/ZeroHourEarth-OpenWorld`, vetva `main` (server, nástroje, dokumenty),
- engine `24freerider/GeneralsVanguard`, vetva **`openworld-095`** (podpriečinok `engine\`, je to submodul). Vetva `main` je cudzí
  pôvodný engine bez nášho módu, z nej nevychádzaj.

Pracuj v oboch na vlastnej vetve **`bridges`**. Do `main` ani `openworld-095` nič neposielaj, pull request do pôvodného
`wh1ter0se69/GeneralsVanguard` nikdy neotváraj. V priečinku na disku môžu byť aj novšie zmeny, ktoré ešte nie sú v gite, preto tam
nepouži `git reset`, `git checkout -- <súbor>`, `git restore`, `git stash`, `git clean` ani `git add -A`.

Claude zároveň upravuje domy a názvy stavieb (`houses.py`, `chunkgen.py`, `GXFarHouses.*`, `W3DScene.cpp`, časť `GXWorldStream.cpp`).
Kód mostov preto píš do **nových súborov** a do spoločných pridávaj len krátke volania. `GEN_VERSION` a protokol si vezmi o jedno vyššie,
než je práve v `main`.

## 2. Ako pracovať efektívne: priečinok má 23 GB, potrebuješ asi 15 súborov

| Priečinok | Veľkosť | Čo s ním |
|---|---|---|
| `dist\` | 8,0 GB | staré inštalátory, **nečítať** |
| `logs\` | 4,8 GB | snímky a záznamy, **nečítať** |
| `game\` | 3,8 GB | spustiteľná hra; len `game\userdata\generals-stderr.log`, posledné riadky |
| `cache\` | 3,1 GB | stiahnuté mapy (38 000 súborov), **nečítať** |
| `engine\build\` | 3,0 GB | výstup prekladu, **nečítať** |
| `gamedata\`, `tools\vcpkg\` | 1,8 GB | dáta hry a knižnice, **nečítať** |
| `graphify-out\` | 0,6 GB | len cez príkaz `graphify`, súbory **neotvárať** |
| `engine\` bez `build` | 0,2 GB | zdrojový kód |
| `worldserver\*.py` | 0,9 MB | celý server |

**Hľadanie**
- Hľadaj cez `rg` a vždy zadaj priečinok: `rg -n "rebuildBridges" engine\Core engine\GeneralsMD`. `rg` vynecháva, čo je
  v `.gitignore`, teda nepoužívaj `--no-ignore`. `Get-ChildItem -Recurse` z koreňa prejde 90 000 súborov, nerob to.
- `engine\Generals\` je stará verzia hry bez Zero Hour. Nás sa netýka.
- Mapa kódu, ak je nainštalovaný `graphify`: `graphify explain "W3DBridgeBuffer"`, `graphify path "A" "B"`.
  Po dokončení zmien raz `graphify update .`.

**Čítanie**
- `GXWorldStream.cpp` má 12 000 riadkov (600 KB), `AIPathfind.cpp` 14 500 a `chunkgen.py` 4 000. **Nikdy ich nečítaj celé.**
  Nájdi funkciu podľa mena a čítaj 50 až 250 riadkov. Čísla riadkov sa menia, mená nie.
- Z výpisu prekladu a testov si vypíš len chyby, nie celý súbor.

**Práca po kúskoch**
- Jedna úloha = jedna fáza z časti 6. Po každej nechaj stav, ktorý sa dá preložiť a hrať.
- Serverovú časť skúšaj sama, bez hry (časť 7). Trvá to sekundy, preklad engine minúty.
- Na konci každej fázy pripíš do časti 9, čo je hotové, čo overené a čo nie. Ďalší rozhovor potom nemusí nič zisťovať znova.

**Spôsoby práce**
- **Codex priamo v priečinku** (odporúčané): vidí všetko, vie preložiť a nasadiť.
- **Codex v cloude alebo ChatGPT s pripojeným GitHubom:** oba repozitáre, vetvy podľa časti 1. Kód napíše, serverovú časť
  vyskúša, ale hra sa tam nepreloží ani nespustí (chýbajú jej súbory). Preklad a test ostávajú na počítači majiteľa.
- **ChatGPT bez GitHubu:** malý balík `dist\chatgpt\mosty.zip` (nový vyrobí `worldserver\.venv\Scripts\python.exe tools\chatgpt_pack.py`).
  Výsledok si vypýtaj ako patch.

## 3. Jednotky

1 bunka = 10 jednotiek = 2,5 m, teda **4 jednotky = 1 m** (`grid.upm`). Diel sveta (chunk) = 64 buniek = 640 jednotiek = 160 m.
Okno má 17 alebo 25 dielov. Súradnice dielu sú od jeho juhozápadného rohu, os y je na sever. Výška v hotovom diele je v jednotkách, vnútri
`chunkgen.py` (`self.H`, `bridge_specs['z']`) v **metroch**.

## 4. Ako mosty fungujú dnes

**Server, `worldserver\chunkgen.py`**
- `_bridges()` spojí časti mosta z OSM do jedného, zistí šírku z obrysu `man_made=bridge`, výšku podľa toho, čo most
  križuje (cesta 6,5 m, železnica 7,5 m, veľká rieka 8 m), a nasype nábrežia. Krátky most nad potokom zmení na cestu.
- Výsledok je `self.bridge_specs`: `pts` (os mosta po 5 m), `z` (výška mostovky v každom bode, **v metroch**), `width`, `rtype`, `rank`,
  `tmpl`. **To je takmer všetko, čo vlastný model potrebuje.**
- `_chunk_roads()` os rozreže po dieloch a pošle ju ako cestu s príznakom `ROAD_FLAG_BRIDGE`.
- `deck_mask` drží pod mostom voľné miesto. Používajú ju domy aj rekvizity.

**Engine**
- `GXWorldStream::rebuildBridges` (`GXWorldStream.cpp`) kúsky spojí a rozreže na rovné úseky (`W3DStreamBridge`).
- Najviac **12 úsekov** je skutočnými mostami hry, po ktorých jednotky prejdú. Hľadanie ciest má totiž len toľko vrstiev
  (`PathfindLayerEnum` v `GameType.h`, `kMaxBridges`). Zvyšok do 200 je len model bez prejazdu.
- `BaseHeightMapRenderObjClass::streamSetBridges` ich stavia, `streamSetBridgeModels` robí tie bez prejazdu.
- Kreslí ich `W3DBridgeBuffer`: model hry natiahnutý na dĺžku a šírku. Preto každý most vyzerá rovnako.
- Zničenie: `BridgeBehavior.cpp`, `TerrainLogic::updateBridgeDamageStates`, `Pathfinder::changeBridgeState`.

**Známe nedostatky**
- Šírka vždy nesedí: Karlov most vychádza 5,0 m široký, v skutočnosti má asi 9,5 m. Dĺžka zahŕňa aj nájazdy.
- Kreslia sa len v načítanom okne. Z pohľadu zhora na vzdialenú krajinu mosty chýbajú.
- `streamSetBridges` pri každom posune okna všetky mosty zmaže a postaví znova. **Zničený most sa tak podľa kódu vráti celý.**
  V hre to overené nie je.
- Most SNP má vlastný pylón a laná v `landmarks.py` (`ufo()`), mostovka je z hry. Nový model ho nesmie zdvojiť.

## 5. Navrhnuté riešenie

**Model si kreslí mod, prejazd nechá hre.** Skutočný most hry ostane, ale neviditeľný: drží vrstvu hľadania ciest, zdravie
a zničenie. Nad ním sa nakreslí vlastné teleso podľa skutočnej osi, výšky a šírky. Rovnako to už funguje pri veľkých
budovách (13. 12. 2026), ber ich ako vzor:

| Vzor | Kde |
|---|---|
| teleso zo servera, zápis a čítanie | `worldserver\houses.py` (`body`, `section`, `parse`) |
| kreslenie po blokoch 4 × 4 dielov, jeden obrázok, jedno volanie | `GXFarHouses.h/.cpp` |
| stav „spadol“ zachovaný pri posune okna | `GXWorldStream::lookForFallen`, `depopulate` |

**Typ mosta** urči v tomto poradí:
1. ručný zoznam slávnych mostov (Golden Gate, Brooklyn Bridge, Tower Bridge, Reťazový most, Karlov most…),
2. údaj `bridge:structure` z OSM, ak ho zdroj má. Dlaždice, ktoré server číta, ho nemajú. Overpass projekt už používa, ale
   most nesmie na jeho odpoveď čakať,
3. odhad z dĺžky hlavného poľa a šírky: do 40 m nosník, 40 až 150 m nosník na pilieroch, nad veľkou riekou oblúk alebo
   priehradový, nad 300 m zavesený alebo visutý. Lávka ostáva tenká. Odhad nech je pre ten istý most vždy rovnaký.

**Z čoho sa teleso skladá:** mostovka s hrúbkou, vozovka, zábradlie, piliere až po zem či dno, opory na koncoch. Podľa typu
oblúk, priehradovina alebo pylóny s lanami. Piliere nestavaj do cesty, ktorá ide popod most: križovania pozná `_bridges()`.

**Dáta:** nový súbor `worldserver\bridges.py` a nová časť dielu `BRG1`.
- Most leží vo viacerých dieloch. Pošli ho **celý** z dielu, v ktorom má stred, a daj mu stále číslo z polohy ako domom.
- Daj ju **za** `HSE1`, na koniec dielu. Pozor: `houses.parse` aj `GXFarHouses::read` dnes čítajú „až do konca“, preto im
  treba najprv vrátiť dĺžku prečítanej časti. Over aj `chunkgen.parse` a `arenapack.py`.
- Zvýš `GEN_VERSION` aj protokol na 20 (`server.PROTOCOL` a `kProtocol`). Časť posielaj len hre s protokolom 20 a viac.

## 6. Fázy

1. **Teleso zblízka:** `bridges.py`, `BRG1`, nový `GXBridges.h/.cpp`, starý model skrytý. Stačia nosník a piliere.
   *Hotové, keď:* tank prejde po moste a mostovka sedí s jeho kolesami do 0,3 m.
2. **Typy:** oblúk, priehradový, zavesený, visutý, kamenný; ručný zoznam slávnych.
3. **Zničenie:** pole spadne, ostanú piliere a trosky, prejazd sa zavrie a **po posune okna to ostane**. Na server ide
   rovnaká správa ako pri budove (`M_DESTROYED`).
4. **Z diaľky:** mosty aj mimo okna, ako `GXFarBuildings`, hlavne cez veľké rieky.

### Otázky pre majiteľa pred fázou 1
- **Prejazd len po 12 úsekoch naraz.** Viac vrstiev znamená zásah do hľadania ciest a viac pamäte. Odporúčanie: nechať 12
  a namiesto toho spájať skoro rovné úseky jedného mosta.
- **Zakrivený most:** vrstva hry je rovný obdĺžnik. Teleso môže byť oblé, jednotky pôjdu po krátkych rovných úsekoch.
- Majú byť vlastné mosty aj v režime skirmish? Výmena mostov tam mení uložené arény.

## 7. Skúšanie bez hry

Mosty na jednom mieste (koľko, aké dlhé, široké, vysoké a či sú celé):
```
worldserver\.venv\Scripts\python.exe -X utf8 tools\dev\bridgecheck.py 48.1385 17.1045
```
Skúšobné miesta: Bratislava 48.1385 17.1045 (Dunaj), New York 40.7061 -73.9969 (Brooklyn Bridge), Praha 50.0865 14.4114
(Karlov most), Budapešť 47.4989 19.0437 (Reťazový most). Predtým ich otvor raz pomaly: prvé otvorenie sťahuje mapy.

Preklad a nasadenie (hra nesmie bežať):
```
powershell -ExecutionPolicy Bypass -File tools\build-engine.ps1 *> logs\build.txt
powershell -ExecutionPolicy Bypass -File tools\stage-game.ps1 -SkipPatch
```
Z `logs\build.txt` čítaj len riadky s `error` a `FAILED`. Nový `.cpp` pridaj do `engine\Core\GameEngineDevice\CMakeLists.txt`
vedľa `GXFarHouses.cpp`. `far` a `near` nepoužívaj ako mená premenných, vo Windows sú to makrá.

V hre, **po súhlase majiteľa**: premenná `ZHE_LOOKBRIDGE=1` začne nad najbližším mostom, `ZHE_TRACE=1` vypíše mosty do záznamu,
`ZHE_FPSLOG=1` časy snímok. Cieľ: najviac +0,3 ms na snímku v Bratislave.

## 8. Zoznam súborov k úlohe

- Server: `worldserver\chunkgen.py`, `houses.py`, `worlddata.py`, `landmarks.py`, `server.py`, `arenapack.py`
- Engine, `engine\Core\GameEngineDevice\…\GameClient\`: `GXWorldStream.cpp`, `GXFarHouses.h/.cpp`, `GXFarBuildings.h/.cpp`,
  `GXHorizon.cpp` (`drawArmedFarLand`), `BaseHeightMap.h/.cpp`
- Engine, `engine\GeneralsMD\Code\…`: `W3DBridgeBuffer.h/.cpp`, `TerrainLogic.h/.cpp`, `BridgeBehavior.h/.cpp`
- Hľadanie ciest: `engine\Core\GameEngine\…\AIPathfind.h/.cpp`, `GameType.h`

## 9. Priebeh (dopĺňaj)

- 13. 12. 2026: dokument, balík a `bridgecheck.py` pripravené, kód je na GitHube. Mosty nezačaté.
- 13. 12. 2026, prvý test majiteľa: veľké budovy v jednom kuse a názvy stavieb v hre fungujú. Claude ešte opravuje malé domy,
  fasády (paneláky so sklom, Aupark ako panelák) a skrývanie názvov.
- 13. 12. 2026, fáza 1 rozpracovaná lokálne. Protokol 20 a GEN_VERSION 71. Open World dostáva za HSE1 sekciu BRG1.
  Stredný diel drží celý most, ostatné úseky naň odkazujú cez ID. GXBridges skladá vlastnú geometriu v pôvodnom
  W3DBridgeBuffer. Pri chýbajúcom modeli zostáva pôvodné zobrazenie. Most SNP využíva os z landmarks.py, zachováva
  existujúce UFO a laná, hlavné pole je bez pilierov. Skirmish a limit 12 prejazdných úsekov ostali zachované.
  Offline testy v tools/dev/test_bridges.py a samostatný preklad GXBridges.cpp s tools/dev/bridge_mesh_test.cpp prešli.
  Skúšobný profil SNP je syntetický. Zostáva preklad celého enginu, reálna mapa, prejazd tanku do 0,3 m a meranie
  do +0,3 ms na snímku. Hra ani sťahovanie neboli spustené. Návrh tunelov je v TUNNELS.md.
- 13. 12. 2026, nadjazdy. Protokol 21, GEN_VERSION 73. Nové štýly BRG1 sú 4 pre diaľnice, 5 pre rampy
  a 6 pre ostatné nadjazdy. Protokol 20 dostane pôvodné štýly. Skirmish ostáva bez BRG1.
  `worldserver/overpasses.py` rozdeľuje vozovky a pri krížení používa údaj `layer`. Ak chýba, podľa voľby
  majiteľa odhaduje poradie z výšok a sklonu prístupových ciest. Pri zhode rozhodne typ, šírka a poloha.
  Pri výjazde sú otvory vo zvodidlách uložené v bitoch 2 a 3 poľa support. V engine sa výška viaže na ID
  mostovky, takže sa pri rovnakých XY nepreberie výška inej úrovne.
  Prešlo 15 offline testov v `tools/dev/test_bridges.py` aj samostatný test C++ v `tools/dev/bridge_mesh_test.cpp`.
  `bridgecheck.py` po súhlase so sťahovaním vypíše aj ID, štýl a počet pilierov. Na skutočnej mape treba
  skontrolovať poradie úrovní, napojenie rámp, prejazdy nad aj pod mostom a čas snímky. Limit 12 prejazdných
  úsekov môže na veľkej križovatke nechať časť vetiev iba vykreslenú. Celý engine ani hra neboli spustené.
- 13. 12. 2026, ďalší test majiteľa. Protokol 22, GEN_VERSION 75. Engine preložený a nasadený cez stage-game -SkipPatch,
  hra nespustená. Prešlo 22 offline testov a samostatný bridge_mesh_test.cpp vrátane UV vozovky. Zmeny lokálne bez commitu.
  Nové road_profiles oddeľujú smery, používajú šírku a textúru TwoLane/TwoLaneDarkDotted, spájajú úseky pri pylóne SNP,
  filtrujú budovy pri oboch nohách UFO. Halám sa odhaduje účel podľa pôdorysu. portals.py overuje terén a nadväznosť,
  GXRoadPortal je vizuálny betónový vstup, prejazd vnútrom tunela ešte nie je implementovaný.
  Pokračovať po teste majiteľa. Zostáva výškový schod na krátkom nadjazde. V TestRoadProfiles.profile vytvoriť primary
  (301,277) až (356,277), rovné nájazdy z x=0 a po x=1200, pod ním residential na x=328.5. Ochrana spodnej cesty
  v _embankment bráni zdvihnutiu nájazdov, rozdiel cca 4.9 m. Skúsiť predĺžiť most po osi nájazdov až za ochranný pás.
  Reálnu mapu, polohu stĺpov a výkon ešte overiť. Bez súhlasu nič nesťahovať ani nespúšťať hru.

## 10. Spätná väzba majiteľa na pokračovanie – 13. 12. 2026

1. **Priorita – prepadnutie cez cestu.** Majiteľ hlási „prepadol som sa cez cestu“. Presné miesto a príčina zatiaľ
   nie sú známe. Pri ďalšom teste zistiť polohu a smer jazdy. Porovnať výšku viditeľnej vozovky s prejazdnou vrstvou,
   najmä na styku nájazdu s mostom, na hranici dielov a po posune mapy. Overiť, či úsek neostal iba vykreslený
   po vyčerpaní 12 prejazdných úsekov. Súvis s výškovým schodom z bodu 9 zatiaľ nie je potvrdený.
2. **Hotové modely skutočných mostov.** Majiteľ chce pri ďalšej práci vyhľadať existujúci 3D model konkrétneho
   mosta, začať Mostom SNP. Ak je dostupný vhodný model, overiť licenciu na úpravy a šírenie v móde. Pred stiahnutím
   uviesť majiteľovi názov, zdroj, veľkosť a licenciu a vyžiadať súhlas podľa bodu 1. Potom model stiahnuť,
   optimalizovať pre podporované platformy a zaradiť do hry. Zosúladiť mierku, orientáciu, výšku vozovky a prejazdnú
   vrstvu. Pri SNP zabrániť dvojitému vykresleniu pylóna, lán a UFO. Overiť prejazd v oboch smeroch aj po posune mapy.

## 11. Príčina schodov a plán opravy (13. 12. 2026, kroky A a B hotové, C až E čakajú)

Majiteľ poslal snímky diaľnice pri Kriváni: úseky viaduktu na seba výškovo nenadväzujú, konce visia vo vzduchu, časť viaduktu je pôvodný
kamenný most. Všetko má jednu príčinu, zistenú čítaním kódu (v hre ani na dátach Kriváňa ešte nemeranú):

- `_Region` vidí okolo kúska sveta len `MARGIN` = 72 buniek (180 m). `_bridges()` si z ciest, ktoré doň zasahujú, poskladá most a konce
  položí na zem (`za`, `zb`). Dlhší viadukt má preto v každom regióne iné konce, a teda iné výšky. Body mimo regiónu navyše čítajú výšku
  z jeho okraja (`ci`, `cj` sú orezané).
- `bridges.describe` ráta ID aj vlastníka z koncov mosta. Susedné regióny tak dajú tomu istému mostu iné ID, odkaz nenájde telo a engine
  nakreslí náhradný kamenný most. To isté sa stane, keď je stredný diel dlhého mosta mimo okna.
- Mostovka sleduje terén (`need = ground + 1`), preto sa vlní cez každý hrb. `need` je zastropované na 25 m nad zemou.
- Reťaz sa trhá aj tam, kde sa mení `layer`.
- Vrstva pre jednotky vzniká z tých istých výšok a má strop 12 úsekov, čo je pravdepodobne príčina prepadnutia.

**Ako to rieši BeamNG.Earth** (github.com/TecnaGamer/BeamNG.Earth, MIT, `server/structures.py`, `server/roadsys.py`): celá reťaz nadväzujúcich mostov
sa vypočíta raz, má jedného vlastníka a výsledok si berú všetky dlaždice. Opory sú pripnuté k príjazdovej ceste, svetlé výšky sú podmienky,
dvojica smerov dostane na koncoch spoločnú výšku. Preberáme postup, nie kód (je v Ruste a viazaný na ich dáta). Ak by sa prevzal kód,
treba uviesť licenciu MIT a autora.

### Kroky (po každom sa dá hrať)
- **A. Jedna výška pre celý most.** Nový `worldserver/corridors.py`: zo surových dlaždíc poskladá celú reťaz mostných úsekov cez hranice regiónov
  aj dlaždíc, aj cez zmenu `layer`, a k nej 300 m príjazdu na oboch stranách. Výšky berie z DEM, nie z regiónu. Profil: opory na zemi, medzi nimi
  čo najrovnejšia čiara, svetlé výšky ako dolná hranica, sklon najviac 5 % (diaľnica) a 8 % (rampa), plynulé zaoblenie. Paralelné smery spolu.
  Výsledok drží vyrovnávacia pamäť podľa ID reťaze. `_bridges()` z neho len číta.
- **B. Telo po častiach.** Dlhý most sa rozdelí v pilieroch na diely asi 300 m s vlastným ID a vlastníkom podľa celej reťaze. Žiadny náhradný
  kamenný most pri diaľnici, a žiadny voľný koniec.
- **C. Cesty na zemi.** Diaľnica a hlavné cesty dostanú vlastný vyhladený profil (zárez a násyp) namiesto kopírovania terénu.
- **D. Križovatky.** Cesty v spoločnom bode majú jednu výšku, rampa sa pripája postupne. Mimoúrovňové kríženie sa nespája. Povrchy sa
  v uzle prestanú navzájom prekresľovať.
- **E. Prejazdnosť.** Za sebou idúce rovné úseky použiť ako jednu vrstvu. Zmerať, koľko z 12 vrstiev potom chýba.

### Stav A a B (GEN 76, len server, engine sa nemenil; viadukt pri Kriváni videný v hre, `logs/most1`)
- `corridors.py`: reťaz, výška a rozvetvenia z dlaždíc a DEM. `chunkgen._whole_bridges` a `_whole_decks` z nich čítajú, zem sa prispôsobí mostu
  (`_cut_under`, `_embankment`). Platí len s `road_profiles` (protokol 22), starší protokol a skirmish idú pôvodnou cestou.
- Telo ide do každého kúska sveta, ktorého sa dotýka (`bridges.section`, `shared`), dlhé telá sa režú v pilieroch asi po 480 m.
- Viadukt pri Kriváni (4356 m): schod medzi kusmi 0, predtým 11 úsekov bez tela, teraz 0. Bratislava a križovatka pri Kriváni: schod 0 (predtým do 2,8 m).
- **Kamenné mosty:** most s dlažbou (`street_cobble`), ktorý nejde ponad koľaj, sa posiela bez tela ako `EuropeanBridge`, hra postaví svoj kamenný.
  Sedí na Heidelberg, Regensburg, Würzburg a Karlov most.
- Ostáva: prvé vyrobenie kúska s dlhým mostom trvá až 5 s (namerané na železnici v Bratislave). Pár koncov mosta je inak vysoko než zem
  (rampy a lávka pri Moste SNP do 7 m, diaľnica na Bajkalskej 5 m): patrí ku kroku D.

### Stav C a D (GEN 77 a engine, 13. 12. 2026; zostavené a pripravené v `game\`, v hre zatiaľ nevidené)
- **Príčina pretínania:** pôvodná hra dáva cestu, ktorá na inej končí, navrch (`W3DRoadBuffer::adjustStacking`). Pri streamovanom svete má teraz
  každý druh cesty pevné poradie (`TerrainRoadCollection::worldRoadStacking`, nastavuje `finishStreamRoads`): hlavná navrchu, vedľajšia sa pod ňu zasunie.
- **Šírky:** všetok asfalt sa kreslil 7,9 m široký. Engine má triedy ciest `kWorldRoads` (TerrainRoads.cpp) podľa šírky z mapy, tú istú tabuľku má server
  (`chunkgen.ROAD_CLASSES`, `drawn_width`). Meniť vždy obe naraz.
- Dve cesty rovnakej triedy spája pôvodná hra (dlaždice T, Y, X). Keď sa uhol nehodí, ďalej sa len prekryjú.
- **Výšky na zemi:** cesty prvej až tretej triedy idú po silnejšie vyhladenom teréne (`Emain`). Diaľniciam to nepomohlo, ostali po starom.
- Rampa sa pripojí k mostu aj vtedy, keď spoločný bod v dlaždici chýba (`corridors._off_line`). Pri Moste SNP ostal rozdiel asi 0,7 m.
- Cesta, ktorá končí naprázdno (Bratislava), chýba už v mapových dlaždiciach, napríklad rozostavaný úsek.

### Kontrola bez hry
Profil skutočnej diaľnice pri Kriváni ako obrázok zboku pred a po. Test: ten istý most zo všetkých regiónov má rovnaké ID a výšky na 1 cm,
medzi dielmi je schod 0, sklon v limite, svetlá výška dodržaná. Potom `test_bridges.py` a až nakoniec hra so súhlasom.

### Obmedzenia
- Prvé otvorenie miesta s dlhým mostom bude trvať dlhšie (viac dlaždíc a výšok). Reťaz má strop 12 km. Na FPS to nemá vplyv, počíta server.
- `GEN_VERSION` sa zvýši, všetky miesta sa vyrobia nanovo.
- Strop 12 prejazdných úsekov ostáva. Zvýšenie je zásah do hľadania ciest a pamäte, treba ho schváliť osobitne.
- Výšky vozovky OSM nemá, profil je odhad. Zárezy a násypy zmenia terén v okolí diaľnice.
