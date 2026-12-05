# Stav projektu – Zero Hour Earth: Open World

Aktualizované: 3. 12. 2026. Pravidlá a architektúru opisujú `CLAUDE.md` a `HANDOFF\*.md`.

## Vetva a commity (`engine\`, vetva `openworld-091`, nič nie je pushnuté)
- `d0cdb6e`: režim FrontLine, nuke z dozéra, hranie za jednu jednotku (V)
- `375bd99`: GLA sa rozrastá stavaním za líniou (Stinger, tunel, fort, kasárne, arms dealer)
- `b3e5b06`: vrstvená obrana GLA HQ (domy, veže, Paláce, ulice, demo pasce, predsunuté body); tankový granát zabíja pešiakov
- **Necommitnuté** (17 súborov): je zostavené a nasadené v `game\` aj v `Zero Hour Earth - Open World 0.9.91\game`, majiteľ to práve skúša v hre. Obsahuje:
  - Hraná jednotka je len hráčova (`g_gxPlayedUnit`): sama si nevyberá ciele, neopláca paľbu, nejde po bedniach a FrontLine ju preskakuje.
  - Rakety hranej jednotky majú palivo 30 s aj po zapálení motora; mieriaci lúč siaha 10 km, zamerávanie 3 km.
  - Kláves **F**: raketový kôš (TERTIARY) bez obmedzenia dostrelu.
  - HUD lietadiel: riadok pre každú zbraň s odpočtom nabíjania.
  - Vrtuľník: WASD dáva cieľ 1,5 s letu dopredu bez brzdenia, takže Shift + koliesko zrýchľuje.
  - Výbuch medzi pešiakmi platí aj pre projektily hranej jednotky (≥15 dmg). S `ZHE_TRACE` sa zapisuje riadok `shell burst`.
  - Zásah z diaľky: jednotka FrontLine zasiahnutá z viac ako 1,4× jej dosahu (min. 60 m) sa so 3 kamarátmi rozbehne na strelca na 25 s (`g_gxOnDamaged`).
  - Minimapa: koliesko nad ňou mení zoom od celého načítaného okna po ~0,8 km (`gxRadarWheel`).

## Dôležité rozhodnutia
- Všetky zmeny pravidiel hry (výbuch granátu, reakcia na zásah, palivo rakiet) platia len v open-world režime cez príznaky z `GXWorldStream`. Skirmish a multiplayer ostávajú pôvodné.
- Hraná jednotka nesmie dostať pohyb od AI. FrontLine ju spozná cez `managed()` a `g_gxPlayedUnit`.
- Pre GLA HQ platí limit 120 mužov v posádkach (kvôli výkonu na slabších platformách).
- Podklady základní sú zo `SandType1`, lebo `DirtMediumType1` sa vykresľuje tmavo.
- Hlinené cesty v HQ sú skutočné cesty hry (`DirtRoad`, `DirtPath1`).

## Známe chyby
- **Stena na okraji v ohraničenom (locked) režime:** dlhá rovná sivá „stena“ je cesta na okraji bojiska. Nuke ju odstráni, v nekonečnom režime sa nevyskytuje. Orezanie ciest ani poistka proti dlhým kusom ju neodstránili. Majiteľ ju zatiaľ akceptoval.
- Zoom minimapy predpokladá, že okno minimapy dostáva správy kolieska (`GWM_WHEEL_*`). V hre to zatiaľ nie je overené.
- Na pozadí môžu visieť staré procesy world servera (`python`) z testov.

## Rozpracované / ďalší krok
1. Počkať na spätnú väzbu majiteľa z hry (Comanche, F, HUD, rýchlosť, reakcia na zásah, minimapa). Potom opraviť alebo commitnúť 17 necommitnutých súborov.
2. Navrhnuté, nezačaté:
   - Ultra profil kvality
   - Balík 1: zem nikoho, vraky, evakuované mesto
   - Balík 2: EVA, front na minimape, oddiel nasleduje hráča, body generála
   - Viacvláknový pathfinder
   - Rozrastanie USA stavaním dozérmi (ako GLA)
   - Počet posádok viazať na profil kvality
