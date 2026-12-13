# Skutočné budovy

Stav 12. 12. 2026: **skutočné budovy celého sveta, slávne miesta v menu a tlačidlo TRAVEL sú naprogramované a pripravené v hre. Budovy v hre stoja a dajú sa zničiť, majú len veľa HP (povedal majiteľ).**
**Vidno ich stále, aj mimo okna a v oddialenom pohľade (build 59). Mimo okna overené v hre (`logs/fb1`, Bratislava), oddialený pohľad nad satelitnou snímkou ešte nie.**
Necommitnuté. Protokol 17. `GEN_VERSION` 67, `landmarks.VERSION` 3, `realbuildings.VERSION` 1.

Majiteľ: „cely svet“, „nájsť jednoduchý spôsob, čo bude tieto budovy automaticky dávať... pre danú lokalitu to len načíta a automaticky prerobí, aby to bolo funkčné“, „nech sa do nich dá aj dostať“, „stačí spraviť ruiny, keď budú zbúrané“.

## Ako to funguje
1. **Zdroj: Overture Maps, vrstva buildings** (`worldserver/overture.py`). Jeden súbor PMTiles pre celú Zem (2,5 miliardy budov, 4,5 milióna ich častí s výškou a tvarom strechy), čítajú sa z neho len dlaždice okolia. Licencia ODbL, © OpenStreetMap contributors, Overture Maps Foundation. Nové vydanie si server pozrie raz za 30 dní.
2. **Výber** (`worldserver/realbuildings.py`, `around`): v okruhu asi 5,5 km od kotvy miesta najviac 300 budov (`real_buildings` v nastavení servera, 0 = vypnuté). Vyberá podľa častí, výšky, druhu, mena a veľkosti. Hradom a palácom bez výšky ju odhadne `guess` podľa mena a pôdorysu (väčšina slovenských). Zoznam je v `cache/landmarks/`.
3. **Modely** (`worldserver/landmarks.py`, `ensure`): z pôdorysov a výšok spraví `.w3d` s múrmi, oknami podľa druhu budovy, strechou a farbou, vyhorenú verziu `E` a ruinu `R` (`rubble`: sutina a zvyšky vlastných múrov). Robia to procesy LivePool pri otvorení miesta. Na disku najviac 900 MB, potom idú preč najstaršie (`prune`).
4. **Objekty hry**: `worldmap.put_buildings` zapíše `map.ini` a `map.str` (mená) pre otvorené miesto. Vzor je `EuroHighrise` cez `ObjectReskin` a `ReplaceModule`. Vojaci môžu dnu (GarrisonContain vzoru, strieľajú z bodov `FIREPOINT01..40` pri oknách), okrem pomníkov, pyramíd a oceľových veží.
5. **Svet** (`chunkgen.py`): na pôdoryse skutočnej budovy sa nepostaví bežný dom. Terén ostáva vo svahu, budova má základ 8 m pod zemou (`DEEP`). Zoznam budov je v mene priečinka chunkov (`_b<crc>`).
6. **Ako sa tam dostať**: prázdne hľadanie v menu vráti 58 slávnych miest (`worldserver/famous.py`), menu ich ukáže hneď po otvorení. V hre je pod LOCK AREA tlačidlo **TRAVEL**: dve kliknutia do 4 sekúnd ukončia svet a menu s miestami sa otvorí samo. V conqueste a v skirmishi nie je.

## Vidno ich stále (mimo okna a zhora)
Majiteľ: „aby tieto špeciálne budovy bolo vidno vždy na svete, aj v oddialenom režime a zároveň aj keď sú mimo klasického herného poľa“

- **Server** (`worldserver/farmodels.py`): pri výrobe modelov uloží ku každej budove súbor `ZL<kód>F.far`, ľahkú verziu modelu a ruiny. Farba časti je priemer jej textúry, okná sú jeden z 13 malých obrázkov. Hra si po štarte vypýta všetky budovy miesta naraz (`M_BUILDINGS` 22, odpoveď `R_BUILDINGS` 119, 3 až 4 MB, 0,5 až 4 s na vlákne servera).
- **Hra** (`GXFarBuildings.cpp`, čítanie správy v `GXFarBuildingsFile.h`): celé mesto v niekoľkých statických bufferoch, asi 20 vykresľovacích volaní. Svetlo sa spočíta raz na pracovnom vlákne. Herná logika sa nemení.
- **Blízky pohľad**: kreslí len budovy, ktoré práve nie sú herným objektom. V okne s hĺbkou scény, mimo okna cez stencil: vlastná ďaleká rovina, hĺbka ďalekej krajiny (`GXHorizon::drawLandDepth`), potom sa hĺbka vráti. Ďaleká rovina scény sa zväčšiť nesmie, podľa nej sa počítajú tiene.
- **Oddialený pohľad**: všetky budovy nad satelitnou snímkou, nabiehajú spolu s ňou a miznú medzi 15 a 35 km výšky.
- **Stav**: `GXWorldStream::updateFarBuildings` každý 4. snímok zistí, čo je objekt, čo horí (od `BODY_REALLYDAMAGED`) a čo je ruina.
- Vypnutie na porovnanie: `ZHE_FARBUILDINGS=0`, `=2` ich strieda po 4 sekundách (meranie FPS v jednej skúške). Výpis počtov: `ZHE_TRACE=1`.
- iPad kreslí 120 najznámejších budov namiesto 300 (`kMost`).

`GameLogic::loadMapINI` načíta `map.str` pred `map.ini`, inak by meno budovy bolo „MISSING“.

Ručne spravených ostáva päť bratislavských (`landmarks.json`: Hrad, Slavín, Rozhlas, Modrý kostolík, UFO), Eiffelova veža má vlastnú funkciu.

## Overené mimo hry
- Server s testovacím klientom: Paríž otvorený prvýkrát za 25 s, druhýkrát za 8 s, Nitra za 6 s. Každá budova v chunkoch má objekt aj model.
- 49 chunkov s budovami trvá rovnako dlho ako bez nich (Bratislava 7,0 a 7,1 s, Paríž 6,1 a 6,3, New York 5,8 a 6,0, Praha 6,1 a 6,2).
- Súbory `.w3d` sa dajú prečítať späť, žiadna textúra nechýba. 20 000 až 170 000 trojuholníkov na 300 budov.
- Z 58 slávnych miest má 53 hlavnú stavbu do 160 m, ostatných päť je medzi dvoma stavbami.
- Uložená aréna v Bratislave (`arenapack.py --check`): zhodná. V Prahe sa nedala vyskúšať, lebo Overpass neodpovedal.

- Pohľad z diaľky: Bratislava 305 budov (213 mimo okna), Paríž 300 (271 mimo okna). Všetky, čo sú v okne, sedia s hernými objektmi (id aj poloha). Engine správu prečíta a 1200 schválne pokazených správ ho nezhodilo (samostatný test s AddressSanitizerom).

## Neoverené (treba hru)
Oddialený pohľad (budovy nad satelitnou snímkou, prechod do neho), dym pred vzdialenými budovami, koľko FPS stoja (v `logs/fb1` nad celým mestom z výšky 14 000 jednotiek 25 až 31 FPS, bez porovnania), vojaci v budovách, mená pri ukázaní myšou, menu s miestami, TRAVEL.

## Obmedzenia
- Fasáda, okná a často aj farba sú odhad podľa druhu budovy, nie fotografia. Tvar a výška sú len také presné, ako ich niekto zakreslil (opera v Sydney výšky nemá, ostáva bežným domom).
- Ďalej ako 5,5 km od kotvy miesta sú len bežné domy. Pomôže TRAVEL na nové miesto.
- Z diaľky vidno len skutočné budovy do asi 5,5 km od kotvy (veľké aj do 8,6 km), bežné domy za oknom nie. Tieň z diaľky nevrhajú.
- Vzdialené budovy stoja na neohnutej Zemi: na 8 km sú oproti krajine o 5 m vyššie, čo je menej ako pixel.
- Prvé otvorenie nového miesta potrebuje internet a 10 až 25 s navyše.
- `.gxa` modely neobsahuje. Na inom počítači by budovy arény nebolo vidno. Treba doriešiť pred multiplayerom (krok D). Mená v uloženej aréne nie sú (`arenapack.nameless`).
- Linux, macOS, iPad: formát je rovnaký a kód v Pythone beží na počítači so serverom, overené je to len na Windows.

## Chyby prototypu Bratislavy, ktoré ostávajú
- Pri UFO stoja dva bežné domy tesne pri nohách pylónu. Portály tunelov stoja na moste a pred ním.
- Medzi petržalským nájazdom a Mostom SNP je asi 23 m zeme bez cesty.
- UFO sa dá zničiť, most pod ním však ostane.

## Všetky domy podľa skutočného tvaru (zisťované 12. 12. 2026, návrh)
Majiteľ: „vieme takto spraviť všetky štruktúry?“
- Zmerané vo svete 17 × 17 (2,7 × 2,7 km): centrum Bratislavy 5 980 domov, skutočnú výšku má 51 %, spolu asi 143 000 trojuholníkov. Okolie Sliača 4 848 domov, výšku má 10 %, 99 000 trojuholníkov. Samotné trojuholníky teda nie sú problém.
- Samostatný `.w3d` na každý dom by bol problém (tisíce modelov a vykresľovacích volaní). Treba spájať domy jedného chunku do spoločného buffera, ako to robia cesty a mosty (`W3DRoadBuffer`, `W3DBridgeBuffer`), a hernému objektu nechať len kolíziu a výdrž. Je to práca v engine, na všetkých platformách rovnaká.
- Ostáva vyriešiť: zničený dom (vyňať z buffera, rumovisko), pechota v domoch, fasády, vlastné výšky tam, kde ich mapa nemá.
- Výšky na Slovensku: klasifikované mračná bodov ÚGKK SR (LLS), CC BY 4.0, trieda budovy.

### Cudzie modely miest
- „Nitra za volantom“ (Babylon.js), „Habovka 3D“ a „Městem za volantem“ (Three.js) sú webové hry. Verejnú knižnicu objektov od hráčov som nenašiel. Použiť sa dá len to, na čo dá autor licenciu alebo súhlas.
- 3D model budov mesta Bratislava (2021, LOD3) je na data.bratislava.sk len ako aplikácia s licenciou **CC BY-NC-ND**. V popise mesto píše, že slúži len na účely mesta a **vlastníkom je EUROSENSE s.r.o.** Súhlas mesta teda nestačí, treba aj súhlas EUROSENSE.
- Mestské časti (ArcGIS Online, 12. 12. 2026): Staré Mesto (LOD3 2019, model 2021) © EUROSENSE, Nové Mesto (LOD2 2021) © SURVEYE, s.r.o. Všetko „strešné modely“, samostatné textúry v metadátach nie sú.
- Bez písomného súhlasu majiteľa práv a súborov priamo od neho sa z modelu nič nepoužíva.
- Na použitie v mode treba písomne povoliť: úpravu a prevod, šírenie v hre na stiahnutie, videá, prípadný zárobok. Najlepšie CC BY 4.0. Formát: CityGML, OBJ, FBX, glTF alebo multipatch GDB so súradnicovým systémom.
- Web hry používajú zvyčajne glTF/GLB, jeden prevodník `gltf2w3d.py` by preto stačil pre všetky.

## Odkiaľ modely
| Zdroj | Pokrytie | Licencia | Použiť |
|---|---|---|---|
| OpenStreetMap, časti budov (`building:part`: pôdorys, výška, tvar strechy, farba) | celý svet, kde to niekto zakreslil | ODbL, uvedenie zdroja (OSM už uvádzame) | **áno, hlavný zdroj** |
| Hotové modely z webu (napr. Sketchfab) | jednotlivé slávne stavby | len CC BY a CC0 | **áno, ručne vybrané** |
| 3D Model Repository (3dmr.eu) | 132 stavieb označených v OSM na celom svete: Eiffelovka, Big Ben, Empire State, Hagia Sofia, Socha slobody. Okolo Bratislavy nič | licenciu treba overiť pri každom modeli | áno, po kontrole |
| Vlastné modely, generované skriptom v Pythone | čo inde nie je | naše | áno, napr. pylón s UFO |
| Google Earth / Google 3D Tiles | všetko | podmienky zakazujú vyberanie a použitie offline | **nie** |
| Modely „len na nekomerčné použitie“ (CC BY-NC) | – | problém, ak sa na mode alebo videu zarába | nie |

### Zmerané pre centrum Bratislavy (3,3 × 4,5 km)
- 1 955 častí budov, 1 887 z nich má výšku alebo počet poschodí, 345 má farbu.
- 265 budov má záznam vo Wikidate (teda sú niečím známe), 47 z nich je zložených z viacerých častí. Najlepšie: Slavín (21 častí, 37 m), Slovenský rozhlas (20, obrátená pyramída 67,5 m), Národná banka (10, 111,6 m), Kostol Nanebovzatia Panny Márie (29), SND (29), Modrý kostolík (5, 36,8 m), Aupark Tower (96 m).
- Bratislavský hrad má v OSM 14 častí s výškami a bielou farbou, dá sa teda poskladať automaticky. Záloha: hotový model na Sketchfabe, CC BY, 4 653 trojuholníkov, 4 textúry (autori tomhotovy a Samuel Šutka): https://sketchfab.com/3d-models/bratislava-castle-0dd9e6273a0d4c5aa7ddcb4342801c68 . Stiahnutie vyžaduje prihlásenie, musí ho spraviť majiteľ. Podobu treba skontrolovať.
- UFO a Most SNP: voľný model, ktorý by sa dal použiť, som nenašiel. Pylón treba vymodelovať skriptom.
