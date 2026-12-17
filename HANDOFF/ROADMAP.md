# Čo robíme ďalej

Jediný zoznam s poradím (13. 12. 2026, po vydaní 2026.12.13.2 na Vanguarde 0.9.95). Podrobnosti sú v odkázaných dokumentoch.
Pravidlo: jedno kolo = jedna vec, vyskúšať v hre, vydať. Nový nápad ide do časti „Neskôr“, kým ho majiteľ nepresunie vyššie.

## Hotové v poslednom vydaní
- Domy v skutočnom tvare zblízka aj zdiaľky, opravené tiene, skrývanie názvov.
- Slávne stavby, SIGHTS a TRAVEL, EARTH SKIRMISH, ukladanie arén.
- Mosty a nadjazdy, prvá verzia (ChatGPT).

## Vydanie 2026.12.17 (na test na notebooku)
- Elektrické vedenia z OpenStreetMap (`worldserver/power.ini`, `powerart.py`, engine `GXPowerLines`): stožiare 25 / 35 / 45 m, drevené
  stĺpy, betónové stĺpy s lampou na dedinských uliciach, laná medzi nimi, prípojka do rodinných domov (nie do garáží).
- Fáza 3: stožiar sa dá zničiť, laná zo zničeného stožiara, stĺpa alebo domu spadnú na zem s iskrami. Prepínač POWER LINES v DEV.
  V hre ešte neoverené: pád lán. Protokol 23, GEN_VERSION 82.
- Križovatky a nájazdy zo servera (GEN 77/78), čaká na pohľad majiteľa.

## Kde skončil ChatGPT
Jeho práca je celá uložená, na GitHube a vo vydaní. Nič rozrobené mimo gitu neostalo.
- **Hotové:** mostovky s piliermi a zábradlím, nadjazdy vo viacerých úrovniach, oddelené smery, betónové vstupy do tunelov.
- **Nedokončené:** schod asi 4,9 m na krátkom nadjazde, prepadávanie cez cestu (príčina neznáma), overenie na skutočnej mape a meranie FPS.
- **Len návrh:** prejazd tunelom (`TUNNELS.md`), skutočný model Mosta SNP (`BRIDGES.md`, časť 10).

## Kolo 1: chyby, ktoré kazia hru
1. Diaľnice, mosty a križovatky: jedna výška pre celý most, plynulé napojenia, prepadávanie (`BRIDGES.md`, časť 11). Kroky A a B hotové,
   viadukt pri Kriváni videný v hre. C a D (cesty na zemi, križovatky) zostavené a videné v hre 16. 12. 2026: jednoduché
   križovatky lepšie, zložité (Hodžovo nám.) zlé - 7 odbočovacích ramien a súbežné pásy, každé ako plná cesta s čiarou.
   **Hotové 17. 12. 2026 (GEN 78, len server, v hre zatiaľ nevidené):** odbočovacie ramená jeden pruh (4,5 m,
   `worlddata.LINK_WIDTH_M`) a pod hlavnou cestou, časť ramena na hlavnej ceste sa nekreslí (`chunkgen._tuck_links`);
   medzery medzi pásmi vo veľkej križovatke vyplní asfalt terénu (`_roads`, `JUNCTION_*`); podjazd na rovine (Suché mýto)
   dostane zárez 6 m hlboký s rampou 60 m a betónový portál (`_underpass_cuts`, `_trench`, `UNDERPASS_*`), samotná rúra sa
   nekreslí. Dlaždice ciest (versatiles) nemajú počet pruhov, preto šírka ostáva podľa triedy.
   **Neskôr (možnosť B/C): vlastné cesty z pruhov OSM.** Server z `lanes`, `oneway`, `lanes:forward`,
   `turn:lanes` spočíta plochu asfaltu (cesta = pruhy × šírka pruhu, križovatka = jedna plocha) a značenie (deliace čiary,
   plná medzi smermi, stopčiary pred križovatkou, neskôr šípky a priechody). Engine ju kreslí ako vlastnú sieť na teréne
   (ako mostovky), staré kúsky ciest ostanú neviditeľné pre premávku. Textúry asfaltu a čiar vlastné (Python), nie z hry.
   Na to sa napoja mosty, diaľnice, nadjazdy, podjazdy a tunely (Hodžovo nám. má podjazd Suché mýto, 95 m).
   Pokrytie v Bratislave (Overpass cache): `lanes` má 100 % primary, secondary, motorway, 99 % tertiary.
   Náčrt: `tools/dev/lanes_preview.py`, obrázky `logs/kriz1/hodzovo-*.png`. Ďalší krok: kreslenie v engine.
2. Pobrežia: rovná hladina, bez pásov dna a bez hranice v diaľke (`KNOWN_ISSUES.md`, posledná časť).
3. EARTH SKIRMISH: overiť na Vanguarde 0.9.95.

## Kolo 2: hranie
4. DESIGN MATCH: zápas zo zamknutej oblasti (`SKIRMISH.md`, posledná časť).
5. Nové domy a ich tiene aj v EARTH SKIRMISH. Uložená aréna musí niesť aj modely slávnych stavieb (`.gxa`).

## Kolo 3: vzhľad budov
6. Prepínač budov v DEV menu: skutočné tvary / kombinácia s modelmi zo Zero Hour (`KNOWN_ISSUES.md`, posledná časť).
7. Skutočné výšky a strechy na Slovensku z laserových dát ÚGKK SR (CC BY 4.0, `LANDMARKS.md`).
8. Hotové modely slávnych stavieb: prevodník z glTF, začať Bratislavským hradom a 3dmr.eu. Most SNP s UFO vymodelovať.

## Kolo 4: veľké veci
9. Multiplayer, kroky 2 až 5 (`MULTIPLAYER.md`). Najprv musí byť hotový bod 5.
10. Prejazd tunelmi (`TUNNELS.md`).

## Neskôr, menšie
- Slávne mosty v skutočnej podobe (Golden Gate, Brooklyn, Tower Bridge): `BRIDGES.md`, typy mostov. Pýtal sa majiteľ 13. 12. 2026, miesto v poradí ešte neurčil.
- Jednotky za domami nemajú farebný obrys.
- FPS pri pohľade na celé veľké mesto.
- Kostoly zdiaľky, drobné chyby slávnych stavieb, šírka Karlovho mosta.
- Viac ako 12 prejazdných úsekov mostov naraz (limit hľadania ciest).

## Čaká na majiteľa alebo na iných
- Snímka a názov miesta, keď sa prepadne cez cestu (urýchli bod 1).
- Písomný súhlas EUROSENSE k modelu Bratislavy. Dovtedy sa z neho nič nepoužíva.
- Google: malá šanca, nič od neho nezávisí.
