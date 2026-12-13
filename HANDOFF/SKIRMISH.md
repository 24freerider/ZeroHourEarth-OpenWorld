# Režim SKIRMISH (12. 12. 2026)

Stav: **etapa A (prototyp) funguje, majiteľ ju vyskúšal 12. 12. (výsledok nižšie). Etapa B (menu EARTH SKIRMISH) je schválená, naprogramovaná a nasadená 12. 12., v hre ešte netestovaná.** Zápas proti pôvodnej skirmish AI zo Zero Hour na skutočnom mieste na Zemi.

## Rozhodnutia majiteľa (12. 12.)
1. **Aréna:** malá 1,1 km (okno 7), stredná 1,8 km (okno 11, predvolená), veľká 2,1 km (okno 13). Základne asi 600 m / 900 m / 1,3 km od seba.
2. **Miesto základne:** server nájde v okolí 3 až 4 vhodné miesta, hráč si vyberie svoje, súper dostane jedno zo zvyšných. Ak sa tam základňa nezmestí, server arénu posunie na najbližšie vhodné miesto a napíše to. Domy sa kvôli základni nebúrajú.
3. **Zásoby:** každá základňa má vlastný sklad hneď vedľa. Ďalšie sklady a technické budovy stoja na skutočných miestach (priemysel, prístavy, nemocnice) a bojuje sa o ne.
4. **Mesto medzi základňami:** začať dedinou alebo malým mestom, veľké mestá až keď to bude fungovať.
5. **Po zápase:** jednorazový zápas, výsledok a štatistika. Neskôr by výhra mohla v CONQUEST obsadiť celé mesto.

Nastavenia v menu: armáda (USA, Čína, GLA a 9 generálov), 1 až 3 súperi s armádou, obtiažnosťou a tímom, peniaze, štart, aréna, superzbrane, technické budovy, hmla vojny, spôsob víťazstva.

## Namerané
- Pôvodné mapy: základne zvyčajne 1 500 až 2 500 jednotiek od seba (375 až 625 m), mapy 270 až 630 políčok.
- Rýchlosť: Crusader 30, Humvee 60, pechota 20 jednotiek/s. Na 900 m: tank 2 min, pechota 3 min.
- Plán základne AI: najviac asi 640 × 670 jednotiek medzi stredmi budov. Generátor máp preto rovná plochu aspoň 1 040 × 1 040 jednotiek (260 × 260 m).
- V `AIData.ini` (hra aj komunitný patch) má plán základne všetkých 12 armád.

## Čo už existuje
- `generator/g_bases.py`: výber plošín (`build_pad_points`), zarovnanie (`flatten_build_pad`), štartovacie body (`write_start_waypoints`), cesty útoku Center / Flank / Backdoor (`build_ai_paths`), sklad pri základni (`starting_supply_spot`).
- `generator/g_output.py`: oblasti `InnerPerimeter<N>` / `OuterPerimeter<N>` (`build_script_areas`). Bez nich AI len stavia a neútočí.
- Pevné okno: `GXWorldSettings::lockedWindow()` (dnes len FRONTLINE).
- Mapa pre okno sa zapisuje pri otvorení miesta: `server.py _open` → `worldmap.ensure`.

## Ako hra zápas spúšťa
- World Exploration sa dnes spúšťa cez `setupGameStart` ako jeden hráč. Skirmish AI (`AISkirmishPlayer`) vznikne len v `GAME_SKIRMISH`, kde `GameLogic::startNewGame` robí hráčov zo slotov `TheSkirmishGameInfo`.
- `SidesList::prepareForMP_or_Skirmish` nechá civilistov a AI dá `SkirmishScripts.scb`, ak mapa nemá vlastné skripty. Naša mapa ich nemá.
- Štartovacie miesta sa čítajú z načítanej mapy (`populateRandomStartPosition`), nie z MapCache.
- **Poradie:** veliteľské centrá sa postavia (`placeNetworkBuildingsForPlayer`) a AI si rozloží základňu (`ThePlayerList->newMap`) skôr, než `GXWorldStream::onMapLoaded` položí terén. Mapa zápasu preto musí mať skutočné výšky už v súbore, inak by základne stáli na rovine vo výške `ZBASE`.

## Prototyp A: ako funguje
Spustenie: `Play OpenWorld - test skirmish.cmd` (nastaví `ZHE_SKIRMISH=1`), potom World Exploration, hľadať miesto, START. Hráč je USA, súper stredná AI Číny, každý 10 000 $, okno 11 (iné okno z menu ako 7 až 13 sa zmení na 11). Ďalšie premenné: `ZHE_SKIRMISH_AI`, `ZHE_SKIRMISH_MONEY`, `ZHE_SKIRMISH_ARMY`, `ZHE_SKIRMISH_ENEMY`.

1. Hra pošle OPEN s `LAYER_SKIRMISH = 128` (protokol 13). Starší server: hlásenie namiesto zápasu.
2. `worldserver/skirmish.py prepare()`: prečíta okolie (okno + 8 chunkov, potom okno + 24), nájde rovné suché štvorce 260 × 260 m bez domov, vyberie dvojicu (vzdialenosť, rovina, blízkosť miesta, zástavba medzi nimi) a tri cesty útoku po skutočných uliciach. Voľba sa uloží do `state/<mriežka>/skirmish_v*.json`, aby opätovné pripojenie našlo ten istý zápas. Po zmene výberu zvýšiť `VERSION` v `skirmish.py`.
3. `Match.patch()` zarovná plošiny a odstráni z nich stromy len v chunkoch poslaných do tohto zápasu. Uložený svet sa nemení, preto `GEN_VERSION` ostáva.
4. `worldmap.build_match()` zapíše `WorldExploration<N>S` so skutočnými výškami, štartmi, skladmi, cestami a oblasťami.
5. `GXWorldExploreMenu.cpp prepareSkirmish()` naplní `TheSkirmishGameInfo`; `MainMenu.cpp doGameStart()` po zhasnutí menu spustí `GAME_SKIRMISH`.
6. `GXSkirmish.cpp` nič v hre nemení, len každých 30 s zapíše `[GXSKIRMISH]` do `game\userdata\generals-stderr.log`: budovy, jednotky, peniaze, zárobok, uviaznuté jednotky, vzdialenosť AI od základne hráča, čas snímky.

Tlačidlo Restart je v streamovanom svete vypnuté (aj v bežnom World Exploration): koniec hry zavrie spojenie so serverom a reštart by načítal len holú mapu.

### Overené bez hry
| Miesto | Základne od seba | Cesta | Posun arény | Poznámka |
|---|---|---|---|---|
| Poltár | 1240 m | 1655 m | 711 m | mesto medzi základňami, útoky ulicami |
| Donovaly | 948 m | 1076 m | 1497 m | až druhé, širšie hľadanie |
| Baška (Chorvátsko) | 722 m | 862 m | 1370 m | polia pri dedine |
| Bratislava, centrum | 920 m | 1018 m | 2212 m | v centre niet miesta, aréna je v lese pri Dunaji |

Prvé hľadanie na novom mieste trvá 20 až 110 s (čítanie chunkov), z uložených chunkov 3 až 20 s, uložená voľba asi 1 s. Server: mapa sa s chunkmi zhoduje presne (rozdiel výšok 0,0000), na plošine hráča nezostal žiadny objekt.

### Test majiteľa (12. 12., základne 956 m od seba)
AI postavila za 2:35 sedem budov, zarobila do konca 7 500 $ a mala 9 vozidiel a 12 vojakov na ceste. Majiteľ ju zničil v čase 4:05, takže príchod útoku k základni hráča ešte **nie je overený**. Uviazol dočasne 1 tank. Snímka 11 až 16 ms v priemere, 95 % pod 21 ms. Logický krok: medián 0,35 ms, 95 % pod 0,8 ms (celý záznam).

### Čo má ukázať test v hre
Úspech: AI do 10 minút postaví aspoň 8 budov, zarába a jej útok príde po ceste k základni hráča (`THE AI'S ATTACK IS AT THE PLAYER'S BASE`). Najväčšia neznáma: tanky uviaznuté v uliciach (`stuck`) a čas hľadania ciest (`[ZHELOGIC]`).

### Známe medzery prototypu
- Mapa je celá odkrytá (predvolené nastavenie World Exploration), hmla vojny príde v etape B.
- Záznam zápasu (replay) sa nedá prehrať: nemá streamovaný svet.
- Zápas sa nedá uložiť, rovnako ako celé World Exploration.
- Ponúkané ďalšie miesta (`sites`) sa zatiaľ nepoužívajú, sú pripravené pre etapu B.

## Etapy
- **A. Prototyp:** jeden súper, miesta vyberie server sám, bez nového menu (spúšťa sa testovacou premennou).
- **B.** Záložka SKIRMISH, výber základne na mape, armády, peniaze, superzbrane.
- **C.** Sklady a technické budovy na skutočných miestach.
- **D.** Viac súperov, tímy, víťazstvo držaním mesta.

## Etapa B: ako je spravená (12. 12.)
- `GXEarthSkirmish.h/.cpp`: tlačidlo EARTH SKIRMISH v SOLO PLAY, vlastné nastavenia `EarthSkirmish.ini`, obrazovka SELECT PLACE (hľadanie, veľkosť, klikanie štartov, SUGGEST STARTS), čakanie na server, záznam do `TheMapCache`, náhľad cez `gxMapPreviewOf` (`MapUtil`).
- `SkirmishGameOptionsMenu.cpp`: háky, ktoré platia len v režime Zeme. Obyčajný skirmish sa nemení.
- `GXWorldStream::openMatch`: čaká na celú arénu, radar ju ukazuje celú. `startAsPerson` dá hráčovi jedno ľahké vozidlo armády (Humvee / Gattling Tank / Technical) a spustí `GXUnitView`.
- Protokol servera 14, skúšky servera: Poltár okno 13 so 4 hráčmi a Bratislava okno 11 s 2 hráčmi prešli.
- **Overené v hre (12. 12.):** tlačidlo, obrazovka, PLAY, V počas zápasu, viac AI. Majiteľ potvrdil, že AI stavajú. **Ešte overiť:** START AS a príchod útoku AI po ceste k základni hráča.
- Režim skirmishu v menu WORLD EXPLORATION (prototyp A) je teraz nadbytočný. Odstrániť až po teste majiteľa.

## 2 až 12 hráčov, arény do 5 km, posúvanie mapy (12. 12., build 36 – 44)
- **Arény:** 1,1 / 1,8 / 2,1 / 2,7 a nové 3,4 / 4,0 / 5,0 km (okná 21, 25, 31). Hráčov je 2 až 12 (`kMostStarts`, `skirmish.MOST`).
- **Posúvanie mapy v SELECT PLACE:** ťahaním prázdneho miesta mapy (ľavým tlačidlom alebo prstom, pravým odkiaľkoľvek) sa aréna posunie po krajine o celé chunky (160 m). Štarty ostanú na svojich miestach na Zemi, tie mimo arény vypadnú. Ťahanie štartu ho presúva ako predtým, obyčajný klik pridá nový. Testuje sa cez `ZHE_MENUPAN=25,15` (stotiny strany).
- **Server:** cesty medzi základňami sa rátajú na všetkých procesoch naraz (`LivePool.share`), výsledok je rovnaký ako po jednom. `skirmish.VERSION` 5, uložené voľby sa raz prerátajú.
- **Zápas 4,0 km s 12 hráčmi (Sliač, 4K):** svet pripravený za 44 s, 60 krokov logiky za sekundu bez spomalenia, 60 – 68 FPS, 95 % snímok do 21 – 32 ms. Všetkých 11 AI stavalo (7 – 9 budov za 4 minúty), zarábalo a bojovalo. Uviaznuté 0 až 4 jednotky na armádu.
- **Zápas 5,0 km s 12 hráčmi (Sliač, 4K):** svet pripravený za 35 s, 60 krokov logiky za sekundu, 70 – 86 FPS z bežnej výšky, asi 52 FPS z 1,2 km, keď je vidno celú arénu. Ak na PC zároveň pracuje iný náročný program, bolo to z výšky len 20 FPS (hru brzdí procesor, nie grafika).
- Uložený zápas (miesto, veľkosť, 12 hráčov) sa po reštarte hry načíta správne.
- **Koľko z 12 štartov sa zmestí a ako dlho trvá príprava:**

| Miesto | 2,7 km | 4,0 km | 5,0 km |
|---|---|---|---|
| Sliač | 12 | 12 | 12 |
| Poltár | 12 (11 s) | 12 (30 s) | 12 (54 s) |
| Donovaly | 3 (32 s) | 5 (41 s) | 9 (63 s) |
| Bratislava, centrum | 0 | 5 (67 s) | 11 (68 s) |

- Čas je pre miesto, ktoré server ešte nečítal. Druhý raz je to niekoľko sekúnd. V husto zastavanom centre je lepšie mapu posunúť na okraj mesta.
- **Obmedzenie:** 4 až 5 km s 12 hráčmi je pre silné PC. Na slabších strojoch a iPade ostať pri 1,1 až 2,7 km a menej hráčoch. Netestované na nich nič.

## Etapa B: pôvodný plán (12. 12., schválený)
Náčrt: `HANDOFF/skirmish-menu-nacrt.png`. Majiteľ chce samostatné menu ako pôvodný skirmish, náhľad mapy, klikanie štartov (počet štartov = počet hráčov), výber vlastného štartu a pohľad 1. a 3. osoby.
1. Tlačidlo EARTH SKIRMISH v SOLO PLAY otvorí pôvodnú obrazovku `SkirmishGameOptionsMenu` v režime Zeme (hráči, farby, armády, tímy, peniaze, rýchlosť ostávajú), s vlastným súborom nastavení, aby sa neprepísal bežný skirmish.
2. SELECT MAP v tomto režime otvorí vlastnú obrazovku namiesto `SkirmishMapSelectMenu`: hľadanie miesta, veľkosť arény 7 / 11 / 13 / 17, obrázok arény, klikanie štartov.
3. Server (protokol 14): obrázok arény s plochou, kde sa základňa zmestí, kontrola a prichytenie štartov, zápas pre 2 až 8 základní (`Match` a `build_match` už len rátajú s dvoma v `choose()` a `_routes`). Ku každej základni vedú cesty Center / Flank / Backdoor od každej inej.
4. Do `TheMapCache` sa vloží záznam zápasu (počet hráčov, štarty, rozmer), aby pôvodná obrazovka kreslila čísla a strážila počet hráčov. Obrázok cez textúru ako v `GXConquestMap.cpp` (nie `getMapPreviewImage`, ten drží obrázky podľa mena).
5. START AS: veliteľ / 3. osoba / 1. osoba (`GXUnitView`, kláves V), hmla vojny.

Koľko základní sa zmestí (aspoň 450 m od seba, bez búrania domov):
| Miesto | 1,1 km | 1,8 km | 2,1 km | 2,7 km |
|---|---|---|---|---|
| Poltár | 4 | 6 | 9 | 14 |
| Baška | 2 | 3 | 4 | 6 |
| Donovaly | 2 | 2 | 3 | 5 |
| Bratislava | 1 | 2 | 2 | 4 |

## Obmedzenia
- 1. a 3. osoba potrebuje klávesnicu a myš, na dotyk (iPad) zatiaľ nie je.
- Počas zápasu sa svet neposúva.
- Na miestach základní sú viditeľne zarovnané plošiny.
- Výkon hľadania ciest AI v meste ešte nie je zmeraný.
- Len jeden hráč proti AI. Návrh multiplayeru je nižšie.
- Mapu zápasu zapisuje world server do priečinka hry. iPad ju musí dostať rovnako ako dnešné mapy.

## Multiplayer
Presný plán prvej časti je v [MULTIPLAYER.md](MULTIPLAYER.md) (12. 12., čaká na schválenie, bez kódu). Nahrádza starší návrh, ktorý tu bol. V dvoch veciach sa mýlil: kontrola zhody (CRC) v multiplayeri vypnutá nie je a iPad môže hostiť uloženú arénu.

## Okraj arény (12. 12., build 50, v hre overené)
Majiteľ: keď je základňa pri kraji, satelitná snímka ležala cez cesty a kazila dojem. Svet teraz pokračuje za hranicu ihriska.
- `skirmish.MARGIN = 3`: na každej strane arény je 480 m skutočného sveta (terén, stromy, domy, cesty, voda). Okno mapy je teda 19 pri aréne 13, 23 pri 17 a 37 pri 31. Menu a štarty ostávajú v rozmeroch arény.
- Prvých 160 m za hranicou je čistých. Satelitná snímka sa primiešava až v zvyšných 320 m (`GXHorizon::setEdgeBand`).
- Za hranicu sa nedá ísť ani stavať (`Pathfinder::gxSetPlayArea`, `pastArena`). Kamera ide po hranicu, radar ukazuje presne arénu.
- Domy za hranicou sú len modely bez herných objektov (`farModelsOn`), takže nestoja výkon logiky. Výnimka je hmla „Map black“, tam sú to objekty.
- Kúsky okolo arény si server pripravuje na pozadí, kým je hráč v menu (`server._arena_round`).
- **Cena:** dlhšia príprava nového miesta a väčší balík (pozri tabuľku v MULTIPLAYER.md).

### Cesty v hustom meste (build 50)
Jeden typ cesty mal jednu dvojicu bufferov so stropom 65 535 indexov. Centrum Bratislavy ho prekročilo aj bez okraja (okno 13: chodníky asi 119 000, hlavné cesty asi 80 000), takže časť ulíc by sa nekreslila. `W3DRoadBuffer::loadStreamRoadsInParts` teraz použije toľko dvojíc, koľko treba. Pôvodných máp sa to netýka. Kontrola: `drop_max` v riadkoch `[GXROADS]` má byť 0. Overené v hre 12. 12. (Bratislava, okno 13): 22 776 kusov ciest, nevynechaný žiadny.

### Plynulosť s okrajom (1600 × 900, PC majiteľa)
Poltár: bežne 143 snímok za sekundu, v nízkom pohľade cez celé mesto asi 54. Bratislava: z bežnej výšky 87 až 113, v pohľade na celé mesto asi 42. Logika stále 60 krokov za sekundu. Porovnanie toho istého pohľadu bez okraja zmerané nie je.

### Mosty (build 52; v prieskume sveta overené v hre 12. 12., v aréne ešte nie)
Majiteľ: v Bratislave chýbal most cez Dunaj. Hľadanie ciest má len 12 vrstiev pre mosty a vyberalo sa 12 najbližších k stredu mapy. V centre Bratislavy je 99 mostov, takže miesta obsadili lávky a nadjazdy. `GXWorldStream::rebuildBridges`:
- V aréne idú prvé mosty cez vodu od najdlhšieho, potom ostatné široké aspoň 3 m, potom lávky. Most sa postaví celý alebo vôbec. Mimo ihriska nikdy. Poradie v skupine je vzdialenosť krát počet úsekov, lebo zakrivený most berie vrstvu za každý úsek.
- Výpočet mimo hry (Bratislava, okno 13): prvý je Most SNP (489 m, 282 m nad vodou), spolu sa dá prejsť po 9 mostoch.
- Výber v aréne nezávisí od kamery, takže je rovnaký u všetkých hráčov.
- Ostatné mosty (spolu najviac 200) sa kreslia ako modely bez herného objektu (`streamSetBridgeModels`). Jednotka po nich nejde, ide popod ne po zemi.
- **Obmedzenie ostáva:** prejsť sa dá najviac po 12 rovných úsekoch mostov. V meste s množstvom kanálov (Benátky, Amsterdam) budú niektoré mosty len na pohľad.
- **AI:** `skirmish.py` pri trasách počíta s každým mostom ako s prejazdným. Ak by jediná cesta viedla po moste, ktorý je len na pohľad, AI ňou neprejde. Zatiaľ neriešené.
- **Buffery:** 136 úsekov z centra Bratislavy potrebuje 62 693 vrcholov a 95 883 indexov, do pôvodného buffera (12 000 a 24 000) by sa nezmestili a zvyšok by potichu chýbal. `W3DBridgeBuffer` má preto až 16 dvojíc bufferov, ktoré vznikajú podľa potreby (Bratislava 6). Pôvodné mapy používajú len prvú. Mosty mimo záberu sa nekreslia.
- Záznam: `[GXBRIDGES]` (počet bufferov a nevykreslených mostov, má byť 0) a počet modelov v `world applied`.

## Uložené arény (12. 12., build 50, v hre overené)
- **SAVE ARENA** v EARTH SKIRMISH uloží arénu medzi vlastné mapy hráča: `<používateľ>\Maps\Earth <miesto> <veľkosť> <štarty>p <kód>\` s `.map`, `map.ini`, `.tga` a `.gxa` (celý svet). Tlačidlo sa potom volá ARENA SAVED.
- Uložená aréna sa hrá bez world servera. Vtedy za jej okrajom nie je vzdialená krajina ani satelitné farby. Keď server beží, sú tam ako inokedy.
- V SELECT PLACE je pod nájdenými miestami zelenou. Štarty sa na nej meniť nedajú. Iná veľkosť alebo SUGGEST spraví z jej miesta novú arénu (na to server treba).
- V obyčajnom SKIRMISH je v zozname vlastných máp. Hmla, denná doba a START AS sa vezmú z posledného nastavenia EARTH SKIRMISH.
- Podrobnosti a formát: `HANDOFF/MULTIPLAYER.md`, krok 1.

## Návrh: DESIGN MATCH zo zamknutej oblasti (13. 12., na ďalšie kolo, bez kódu)
Majiteľ: v World Exploration si zamknem mapu, jednoducho vyberiem štarty, počkám na LOADING, kým sa pripravia cesty pre jednotky, a hrám
skirmish. „Napr. skirmish“ znamená, že neskôr môžu pribudnúť ďalšie režimy.

**Priebeh**
1. Pri stave AREA LOCKED (`GXWorldStream::lockOffered`, `m_lockOn`) pribudne tlačidlo **DESIGN MATCH**.
2. Klik do sveta položí štart 1, 2, 3... (najviac 8), klik na štart ho zmaže. SUGGEST STARTS ich navrhne. Zelený kruh: základňa sa tu
   zmestí, červený: nezmestí. Kontrola a prichytenie sú hotové na serveri (`M_STARTS`).
3. Malý panel: ktorý štart som ja, armáda, obtiažnosť AI, peniaze, START AS. Predvolené hodnoty z `EarthSkirmish.ini`, takže stačí PLAY.
4. PLAY: LOADING a zápas sa načíta cestou EARTH SKIRMISH (`GXEarthSkirmish`, `skirmish.Match`) na tom istom mieste.

**Prečo nové načítanie a nie zápas priamo v bežiacom svete:** strany, AI, jej trasy a plochy základní vznikajú pri načítaní mapy. Väčšina je
hotová, chýba vstup zo sveta, klikanie štartov v teréne a prenos stredu a veľkosti.

**Obmedzenia**
- Zápas začne s čistým svetom: zničené domy a postavené jednotky z prieskumu sa neprenesú.
- Aréna je štvorec s veľkosťou z ponuky EARTH SKIRMISH; použije sa najbližšia k zamknutej oblasti (hranicu ukázať pred PLAY).
- Počet základní závisí od miesta (tabuľka vyššie). V hustom meste sa ich zmestí málo.
- Prvá príprava miesta trvá dlhšie. Kreslenie štartov nesmie čakať na server v hlavnej slučke.

**Overiť pred kódom:** rozmer zamknutej oblasti oproti ponuke veľkostí, návrat zo zápasu na to isté miesto v prieskume.
