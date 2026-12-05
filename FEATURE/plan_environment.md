# Plán: prostredie a pocit z objavovania (príprava, 15. 11. 2026)

Vlastník chce najprv rozvíjať prostredie a dobrý pocit z objavovania sveta. Tento súbor je príprava, kód zatiaľ
nevznikol. Platia pravidlá z `CLAUDE.md`: plán pred kódom a vopred upozorniť na obmedzenia, čiže platformy
Vanguardu (Windows, Linux, macOS, iPad) a čas snímky.

## 1. Úrovne detailu na diaľku – horizont (priorita 1)

**Stav (zistené 20. 11. 2026):** dnešný „horizont“ nie je terén. Je to plochý farebný kužeľ pod úrovňou očí
(`skyBelowHorizonLand` vo `Water\W3DWater.cpp`), kreslený hneď po oblohe v hĺbke 1,0 (viewport `MinZ = MaxZ = 1`),
takže sa ukáže len tam, kde nič iné nie je. Farby `g_gxHorizonGround` a `g_gxHorizonHaze` nastavuje
`GXWorldStream::refreshRadar` ako priemer farieb okna. `W3DTerrainBackground.cpp` s tým nesúvisí, je to plochá
verzia bežného terénu. Kreslený terén navyše nesiaha po okraj okna: jeho veľkosť určuje výška kamery
(`W3DView::getDesiredTerrainDrawSize`), takže medzi okrajom kresleného terénu a okrajom okna je dnes tiež len
farba.

### Presný plán (na schválenie)

**Prečo tento spôsob kreslenia:** horizont sa nakreslí v tom istom prechode ako dnešný kužeľ, po oblohe, v hĺbke 1,0,
bez zápisu hĺbky. Skutočný terén ho preto vždy zakryje a medzi sebou sa jeho kúsky zoradia maliarovým poradím, teda
odzadu dopredu po prstencoch okolo kamery. Pri výškovej mape to dáva správne zakrývanie. Nemení sa projekcia ani
hĺbkový buffer, takže nehrozí strata presnosti hĺbky pri 40 km. Ide len cez `DX8Wrapper` a `Renderer::Set_Viewport`,
rovnako ako obloha, ktorá už beží na DX8 wrapperi aj na Vulkane.

**Dáta (server, Python):**
- Nová správa `M_FARTERRAIN = 9` / `R_FARTERRAIN = 107`, protokol 3 → 4 (klient aj server naraz).
- Požiadavka: stredový chunk (zaokrúhlený na krok úrovne), krok v chunkoch, počet vzoriek `n`.
- Odpoveď (zlib): `u16 n, f32 krok, f32 výšky[n*n]` v herných jednotkách (rovnaký prepočet ako chunky),
  `u8 trieda[n*n]`.
- Úrovne:
  - **LOD0:** krok 1 chunk (160 m), 129 × 129 vzoriek, ±10 km.
  - **LOD1:** krok 4 chunky (640 m), 129 × 129 vzoriek, ±41 km, s dierou na mieste LOD0.
- Výšky: `Dem.sample` na nízkom zoome (`zoom_for(160 m)` ≈ z9–10, na celé ±41 km stačí pár dlaždíc).
- Farby: **ESA WorldCover z prehľadovej úrovne COG** (IFD 3–4, 75–150 m/px). Celé 3°×3° je len 9 dlaždíc
  po 1024 px, hlavička je už v cache. Prednačítanie WorldCover pre chunky (10 m) ostáva vypnuté.
- Uloženie na disk do `cache\far\`, aby to fungovalo aj bez internetu (súvisí s bodom 2).
- Výstup chunkov sa nemení, takže `GEN_VERSION` netreba zvyšovať, len protokol.

**Hra (C++):**
- Kedy sa pýta: pri štarte sveta a keď sa stred okna pohne o viac než 16 chunkov (2,5 km) od stredu LOD0,
  resp. 32 chunkov pri LOD1. Medzitým sa pri posune sveta mesh len posunie (translácia vo world matici).
- Zostavenie meshu na pracovnom vlákne (`std::thread`, ako cesty):
  - vrcholy z mriežky;
  - farba vrcholu = priemerná farba hernej textúry pre danú triedu, aby ďaleká zem ladila s blízkou;
  - tieňovanie podľa sklonu a smeru slnka zo svetiel mapy;
  - opar podľa vzdialenosti (ďaleké hory zmodrajú), bez hernej hmly;
  - zakrivenie Zeme (pokles d²/2R, pri 40 km asi 125 m).
- Na hlavnom vlákne sa len raz za prepočítanie nahrá statický vertex a index buffer (~33 tisíc vrcholov,
  ~64 tisíc trojuholníkov, asi 1 MB).
- Poradie indexov (prstence od kamery, odzadu dopredu) sa prepočíta na vlákne, keď kamera prejde do inej
  160 m bunky.
- Kreslenie: ukazovateľ na funkciu `g_gxFarTerrainDraw`, volaný v `W3DWater` hneď po `skyBelowHorizonBlack`.
  Dve volania kreslenia, vzdialená rovina orezu len pre tento prechod ~170 000 jednotiek (hĺbka je aj tak 1,0).
- Spoj s kresleným terénom: LOD0 pokrýva aj samotné okno, takže medzera medzi kresleným terénom a okrajom okna
  sa vyplní hrubou verziou toho istého miesta. Hrubý terén sa v okne zníži o pár metrov, aby nevytŕčal za hranou
  kresleného terénu.
- Vypínač: v menu `HORIZON: ON/OFF`, premenná `ZHE_HORIZON=0`.

**Postup implementácie (každý krok samostatne testovateľný):**
1. Server: `Far.build` + správa + cache + `testclient.py` (overenie bez hry, obrázok výšok a farieb do `logs\`).
2. Hra: požiadavka a príjem, mesh na vlákne, kreslenie LOD0.
3. LOD1 s dierou a spojom (bez T-spojov: okrajové vrcholy LOD0 sa dopočítajú z LOD1).
4. Opar, zakrivenie, slnko, menu, meranie FPS v 4K s 8× AA (`ZHE_FPSLOG=1`).

**Rozhodnutia vlastníka (20. 11. 2026):** farby z WorldCover, v čiernom svete horizont vypnutý, implementovať
kroky 1–4.

**Stav implementácie (20. 11. 2026, NEtestované v hre):**
- Server: `worldserver\farterrain.py`, `WorldCover` číta prehľadové úrovne, protokol 4, cache `cache\far\`. Overené
  v Pythone pre Poltár: LOD0 1,6 s, LOD1 1,1 s, ~57 KB na správu, obrázky `logs\horizon-step1.png` a `-step4.png`.
- Engine (`openworld-074`, build prešiel): `GXHorizon.h/.cpp` (mesh na vlákne, poradie odzadu dopredu, kreslenie
  v `W3DWater` po oblohe), požiadavky a paleta v `GXWorldStream` (`updateHorizon`, `makeHorizonLook`), prepínač
  v menu „Horizon (land to 40 km)“ a `ZHE_HORIZON=0|1`, zdroj WorldCover uvedený v `README.md`.
- Odchýlky od plánu:
  - LOD0 a LOD1 sa prekrývajú o jednu bunku LOD1 namiesto dopočítania okrajov (bez T-spojov).
  - Hrubý terén v okne sa neznižuje, lebo skutočný terén ho aj tak vždy zakryje.
  - Poradie indexov sa prepočítava na hlavnom vlákne, keď kamera prejde do inej bunky (asi 0,3 ms).

**Obmedzenia a otázky na vlastníka:**
- **Zdroj farieb:** WorldCover (CC BY 4.0, treba uviesť zdroj v README/credits) alebo OSM vektorové dlaždice
  z nízkeho zoomu (bez nového zdroja, ale hrubšie triedy a viac dlaždíc). Odporúčam WorldCover.
- **Dosah:** ±41 km pri LOD1. Ďalej ostáva dnešný farebný kužeľ.
- **Čierny svet (`VIEW_BLACK`):** horizont by prezradil neprebádané miesta. Návrh: v tomto režime vypnutý.
- **Denný cyklus (neskôr):** farby sú zapečené vo vrcholoch. Zmena svetla bude znamenať prepočet na vlákne
  (lacné), nie nový dopyt na server.
- **Vzdialené objekty** (mestá, lesy ako 3D) sa nekreslia, horizont je len zafarbený terén.
- **GPU:** odhad je malý, ale v 4K s 8× AA treba zmerať. Maliarovo poradie kreslí niektoré pixely 2–3×.

**Cieľ:** za oknom 4 km vidieť skutočné hory a údolia do 20–40 km, zjednodušené, bez objektov.

**Návrh:**
- **Server:** nová správa `M_FARTERRAIN` / `R_FARTERRAIN`. Pošle hrubú výškovú mriežku okolia (napríklad
  1 vzorka = 160 m, teda 1 chunk; 256×256 vzoriek = 40 km) a pre každú vzorku farbu (les, pole, voda, mesto)
  z dát, ktoré server už má (DEM, krajinná pokrývka).
- **Hra:** samostatný mesh horizontu, prstenec za oknom.
  - Dvojica alebo trojica úrovní detailu (napríklad 160 m vzorky do 10 km, 640 m do 40 km).
  - Kreslí sa pred hmlou, bez logiky, bez pathfindera, len vizuál.
  - Pri posune sveta sa len posunie.
  - Hrana k oknu sa pripojí na okraj okna, aby nebol schod.
- **Hmla podľa vzdialenosti:** vzdialené hory zmodrajú, čo dáva hĺbku.
- **Obmedzenia:**
  - Mesh treba kresliť cez render vrstvu Vanguardu (DX8 wrapper / Vulkan), aby fungoval na všetkých platformách.
  - Zostavovať ho na pozadí, nie v hernej slučke.
  - Sledovať GPU v 4K: vlastník hrá v 4K s 8× AA.

### Plynulý prechod do diaľky (20. 11. 2026, schválené vlastníkom, zostavené, netestované v hre)

Vlastník chcel, aby pri pohľade do diaľky nebolo vidno hranicu, a hmlu nastaviteľnú a vypínateľnú.
1. **Hmla** (TIME & LOOK: HAZE ON/OFF a posuvník sily) je hmla scény engine, jedna krivka pre všetko: modely,
   zem (vynútená hmla v `ShaderClass`), horizont. Stromy hmlu nemajú (ich vertex shader ju nepíše).
2. **Švy medzi úrovňami horizontu:** vonkajšia osmina jemnejšej úrovne sa ohne na hrubšiu (výška aj farba).
3. **Okraj vykreslenej zeme:** posledných 240 m zeme sa prelína do farieb horizontu na tom mieste
   (`renderHorizonEdge`).

## 2. Offline cache sveta (priorita 2)

**Stav:** server už ukladá všetko do `cache\`: DEM dlaždice, vektorové dlaždice, Overpass, chunky podľa
`GEN_VERSION`. Chýba len predbežné stiahnutie a režim bez internetu.

**Návrh:**
- **`worldserver\prefetch.py`** (Python, multiplatformový): `prefetch.py --place "Poltár" --radius-km 15`, alebo
  hranica okresu z OSM.
  - Stiahne DEM, vektorové dlaždice z14 a Overpass dopyty (ihriská, námestia) pre celú oblasť.
  - Voliteľne rovno vygeneruje chunky do cache.
  - Ukazuje priebeh, veľkosť a odhad času a dá sa prerušiť a obnoviť.
- **Server `--offline`:** nič nesťahuje. Chýbajúce dáta znamenajú chunk „bez údajov“ (plochý alebo prázdny),
  hra nespadne.
- **Hra / menu:** tlačidlo „Stiahnuť okolie na offline“ pri výbere miesta a indikátor, či je miesto v cache.
- **Obmedzenia:**
  - Veľkosť na disku (odhad stovky MB na okres, overiť).
  - Licencie a podmienky zdrojov dát (OSM ODbL je OK; VersaTiles a DEM servery majú limity na hromadné
    sťahovanie, treba šetrné tempo).
  - Pri zmene `GEN_VERSION` sa chunky prepočítajú zo surových dát, tie ostanú.

## 3. Ďalšie nápady pre prostredie a objavovanie

1. **Denný a nočný cyklus** podľa skutočného času a polohy (slnko podľa zemepisnej šírky), v noci svietia lampy
   a okná.
2. **Reálne počasie** z online predpovede (dážď, sneh, hmla, vietor v stromoch) a pri offline režime posledné
   známe počasie.
3. **Ročné obdobia:** zimné textúry, sneh na strechách, zamrznuté jazerá, jesenné farby lesa.
4. **Názvy miest a ulíc** z OSM nad terénom a na minimape (obce, rieky, vrchy s výškou).
5. **Body záujmu a „objavené miesta“:** hrady, vrcholy, vyhliadky, prehrady. Pri prvom príchode krátka
   tabuľka s názvom a zápis do denníka objavov.
6. **Vyhliadky:** na vrchole kopca sa kamera vzdiali a ukáže panorámu. S horizontom to bude pôsobiť silno.
7. **Okolité zvuky podľa miesta:** les (vtáky), mesto (doprava), rieka (šum), diaľnica, kostolné zvony.
8. **Fotorežim:** skryté rozhranie, voľná kamera, uloženie obrázka.
9. **Záložky a rýchly presun** medzi obľúbenými miestami.
10. **Hustota a pestrosť vegetácie podľa krajinnej pokrývky:** ESA WorldCover je hotový, ale vypnutý pre
    pomalosť. Zapnúť ho s offline cache, kde rýchlosť nevadí.
11. **Voda pôsobiaca živo:** vlny na veľkých jazerách, vodopády na schodoch potoka.

## Navrhované poradie

1. Horizont (bod 1): najväčší vizuálny efekt pre objavovanie.
2. Offline cache (bod 2): rýchlejšie načítanie aj bez internetu, a umožní zapnúť WorldCover (nápad 10).
3. Deň a noc a počasie (nápady 1 a 2).
4. Názvy, body záujmu a vyhliadky (nápady 4, 5, 6).

**Predpoklad pre všetko:** najprv dokončiť plynulosť, teda vkladanie chunkov mimo hernej slučky. Inak každý
nový obsah zhorší sekanie.
