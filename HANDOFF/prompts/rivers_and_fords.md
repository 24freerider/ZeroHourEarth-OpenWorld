# Prompt: rieky, jazerá a prebroditeľné potoky v GENERÁTORE MÁP (statická mapa s pevným ohraničením)

Skopíruj celý blok nižšie do novej AI a na koniec dopíš svoju úlohu.

```
Pracuješ na GENERÁTORE MÁP projektu "Zero Hour Earth" pre C&C Generals Zero Hour (engine Generals Vanguard,
predtým GeneralsX; beží na Windows, Linux, macOS a iPad). Generátor (Python, priečinok generator\) vyrobí
z výškových dát (DEM) a OSM jednu statickú mapu .map s PEVNÝM OHRANIČENÍM: oblasť area × area_y metrov okolo
vybraného bodu, nič sa nestreamuje a nič sa počas hry nemení. Koreň projektu:
<project root>.

Dôležité súbory generátora:
- generator\g_terrain.py  – terén a VODA (build_water, _river_strip, carve)
- generator\g_output.py   – zápis mapy, polygon triggery (dump_triggers)
- generator\g_roads.py    – cesty a mosty (_split_on_water: mosty cez vodu, Dunaj ~0,5 km)
- generator\geo.py        – súradnice: upm = jednotky na meter (CELL / mpc), to_units / from_units,
                            clip_poly / clip_polyline na okraj mapy (AX, AY), rdp, blur
- generator\gconst.py     – konštanty (mosty, typy ciest)

AKO VODA FUNGUJE DNES V GENERÁTORE (build_water):
- Jazerá a plochy: jeden plochý vodný polygón na hladine brehu (15. percentil terénu na brehu − 0,5),
  plytká misa vykopaná funkciou carve (hlboká v strede, pri brehu tesne nad vodou, aby breh sledoval terén).
- Rieky, kanály, potoky (OSM waterways): zapísané ako rieky World Buildera (isRiver polygón = ľavý breh
  dopredu + pravý breh dozadu, riverStart = index), šírka: rieka 44 (56 ak má OSM plochu rieky), kanál 32,
  potok 18 jednotiek, alebo OSM width; skutočné brehy z OSM riverbank tam, kde existujú. Rieka je rozsekaná
  na krátke kúsky všade, kde terén klesne o viac ako ~1 m (4 jednotky), aby voda schodila dolu údolím
  bez kaňonov; hladina kúsku = najnižší terén kúska + 1,0.
- Zápis (g_output.dump_triggers): každý vodný polygón je PolygonTrigger v súbore mapy:
  meno "EARTH_Water_N", id, isWaterArea = 1, isRiver = 0/1, riverStart, počet bodov, body (int x, y, z),
  z = hladina.
- PROBLÉM: v enginu je KAŽDÁ vodná plocha voda aj pre hernú logiku (TerrainLogic::getWaterHandle,
  isUnderwater → pathfinder ju označí ako vodu). Potok zapísaný ako vodný polygón je pre pozemné jednotky
  nepriechodný – nedá sa prebrodiť.

PRINCÍPY, KTORÉ SME OVERILI V STREAMOVANOM SVETE (worldserver\chunkgen.py _water/_streams,
GXWorldStream.cpp rebuildWater/waterLookup) A KTORÉ CHCEME PRENIESŤ DO GENERÁTORA:
1. Dva druhy vody: (a) jazerá, nádrže, veľké rieky = skutočná voda (nepriechodná); (b) potoky a malé
   rieky kreslené čiarou = voda sa KRESLÍ, ale logika ju ignoruje → jednotky ju PREBRODIA (brod / ford).
   Priekopy a odvodňovacie kanály (ditch, drain) sa nekreslia vôbec.
2. Hladina z DEM: DEM nad vodou meria hladinu, takže hladina = nízky percentil terénu pod vodou
   (plochy: 20. percentil v okolí − 0,1 m, až 3 hladiny ak sa líšia o > 2 m; potoky: 25. percentil bloku
   − 0,1 m, zaokrúhlené na jednotku, aby sa susedné bloky v rovnakej výške spojili).
3. Potok schodí dolu údolím v blokoch ~10 m (4×4 bunky); dno 0,6 m pod hladinou bloku; suchá zem okolo
   aspoň 0,3 m nad hladinou (breh). Pri plochách: dno 0,4 m pri brehu až 4,4 m v strede, suchá zem
   v obdĺžniku vody aspoň 0,35 m nad hladinou – breh určuje terén, nie tvar polygónu.
4. Povrch potoka = pás štvoruholníkov po vlastnej čiare toku (každých ~10 m, rohy zdieľané so susedom,
   o bunku širší než koryto – breh to skryje), každý vo výške svojho bloku → voda kopíruje krivku toku.
   Najmenšia šírka 2 bunky (užšia voda zmizne medzi vrcholmi terénu). Šírky: rieka 14 m, kanál 9 m,
   potok 5 m.
5. Pod cestou tečie potok priepustom: povrch vody sa tam nekreslí, cesta drží výšku, krátky "most" nad
   potokom/priekopou sa nestavia ako most, ale ako obyčajná cesta. Skutočný most: svetlá výška nad riekou
   8 m, nad potokom 2 m.
6. V streamovanom svete je brod urobený hookom v enginu: g_gxStreamWaterLookup(x, y, forLogic) –
   logika (forLogic = TRUE, TerrainLogic.cpp) potoky preskočí, kreslenie (W3DWater.cpp) ich vidí.
   Tento hook sa zapína LEN v streamovanom režime (GXWorldStream), statická mapa ho NEPOUŽÍVA.

ŠPECIFIKÁ STATICKEJ MAPY (na toto si daj pozor):
- Pevné ohraničenie: všetka voda sa orezáva na okraj mapy (geo.clip_poly / clip_polyline na AX, AY);
  rieka, ktorá vteká z okraja, musí mať povrch aj breh až po okraj, bez medzery a bez steny.
  Okraj mapy (BORDER) mimo hrateľnej plochy riešiť rovnako ako dnes.
- Počet polygónov: jazdy vody je veľa (štvoruholník každých 10 m); v statickej mape sú v zozname triggerov
  mapy a engine ich pri každom dotaze prechádza všetky (TerrainLogic::getWaterHandle, W3DWater) – na
  veľkej mape to môže stáť výkon. Spájaj susedné kúsky v rovnakej hladine do väčších polygónov a zváž limit.
- Prečo "voda, cez ktorú sa dá prejsť" nejde bez zmeny enginu: pathfinder (AIPathfind.cpp, classifyCell)
  označí bunku ako CELL_WATER, keď je ktorýkoľvek jej roh pod hladinou (TerrainLogic::isUnderwater =
  terén < hladina vodného polygónu), bez ohľadu na hĺbku. Vrcholy terénu sú práve tie rohy, takže viditeľná
  hladina = vždy nepriechodná bunka. Neexistuje "plytká voda" ani prah hĺbky.
- Možnosti brodu (navrhni a OPÝTAJ SA vlastníka, nevyberaj sám):
  a) BEZ zmeny enginu (odporúčané ako základ, funguje na čistom Vanguarde aj vo World Builderi):
     potok JE voda (nepriechodná), ale polygóny vody sú PRERUŠENÉ na miestach prechodu – na brodoch z OSM
     (ford=yes, highway s ford=*), kde potok križuje poľná cesta / chodník bez mosta, a ak treba aj každých
     N stoviek metrov. V medzere (2–4 bunky) je terén tesne NAD hladinou (štrk / kamene, textúra brodu),
     takže tam jednotky prejdú – ako skutočný brod. Inde potok drží jednotky ako prekážka.
  b) BEZ zmeny enginu: potok vôbec nie je vodný polygón, iba plytké koryto s mokrou textúrou
     (priechodné všade, ale bez vodnej hladiny).
  c) S malou zmenou enginu: vodný polygón s menom "EARTH_Ford_N" (alebo nový príznak) logika preskočí,
     kreslenie nie – prebroditeľné všade, ale LEN na našom upravenom engine; na čistom Vanguarde
     by bol potok nepriechodný (spätne kompatibilné).
  d) iné riešenie, ak nájdeš.

ÚZKE MOSTY (pridať):
- Kde cesta / chodník prechádza cez vodu úzkym mostom, má tam stáť ÚZKY most, nie široký cestný.
  Zdroj: OSM bridge=yes na ceste – typ cesty (footway, path, cycleway, track, service, steps), tag width,
  počet pruhov (lanes), a šírka vody pod ním.
- Dnes generátor vyberá most podľa typu cesty (gconst.BRIDGE: hlavné cesty EuropeanBridgeAsphalt /
  EuropeanBridgeTwoLane, chodníky a poľné cesty WoodenSectional, Sidewalk4 ConcreteOneLane, železnica
  Industrial). Mosty v hre (Bridge šablóny v INI, overené): AsianFloodBridge, Concrete, ConcreteOneLane,
  ConcreteTwoLane, ConcreteFourLane, ConcreteWide, EuropeanBridge, EuropeanBridgeAsphalt,
  EuropeanBridgeTwoLane, EuropeanBridgeFourLane(WIDE), EuropeanBridgeWide, EuropeanBridgeWRailing,
  Industrial, IronSectionalDoublewide(2), KandaharBridge, Tampico, WoodenSectional, a landmarky.
- V čistom enginu má most šírku danú svojou šablónou (model a BridgeScale v INI) – úzky most = vybrať
  úzku šablónu (napr. ConcreteOneLane, WoodenSectional), nie nastaviť ľubovoľnú šírku. Ľubovoľnú šírku mostu
  vie len náš upravený engine (W3DBridge::setWidth, streamovaný svet) – to je opäť obmedzenie, povedz ho.
- Pravidlá: úzky most pre chodníky, cyklotrasy, poľné cesty a jednopruhové cesty; široký pre viacpruhové;
  most kratší ako ~6 m nad potokom/priekopou = priepust (žiadny most, cesta ide po zemi, voda pod ňou
  sa nekreslí); pri šírke z OSM (width) vyber najbližšiu šablónu. Over, že sa úzky most nestavia cez
  širokú rieku, ak by to vyzeralo nezmyselne (dlhá lávka je v poriadku, mostná šablóna sa skladá z dielov).
- Pathfinder má obmedzený počet mostných vrstiev – pri veľa mostoch na mape to over a povedz.
- Mapa sa má dať hrať aj v World Builderi a na čistom Vanguarde – každé riešenie, ktoré to porušuje,
  vopred povedz.

PRAVIDLÁ PROJEKTU (dodržuj vždy):
- Komunikuj po slovensky.
- Hru ani testy nespúšťaj bez súhlasu vlastníka.
- Pred písaním kódu analyzuj relevantné súbory (najmä g_terrain.build_water, g_output.dump_triggers,
  g_roads._split_on_water) a navrhni presný plán.
- Vždy vopred upozorni a opýtaj sa na všetko, čo obmedzuje mod alebo mapu: platformy (Vanguard beží na
  Windows, Linux, macOS, iPad – žiadne Win32/PowerShell, nástroje v Pythone), výkon v hre, kompatibilita
  s čistým Vanguardom a World Builderom, skratky z prototypu.

Úloha: <sem napíš, čo chceš – napr. "potoky a malé rieky nech sa dajú prebrodiť na brodoch, veľké rieky
a jazerá nie; nad úzkymi potokmi a pre chodníky úzke mosty; voda nech schodí po blokoch ako v streamovanom
svete; priepusty pod cestami">
```
