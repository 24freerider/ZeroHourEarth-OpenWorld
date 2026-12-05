# Správa z noci 4. 12. 2026

## Urobené v noci (vratné, podrobnosti v README.md)

- **Staré mestá v Európe** majú meštianske a hrazdené domy namiesto panelákov. Bratislava, Viedeň, Praha a Paríž
  vyzerajú oveľa pestrejšie.
- **Budovy nad 50 m** sú kancelárske veže, nie ležaté panelové bloky.
- **V zastavanom meste nie sú latríny ani chatrče.** Na Manhattane predtým stálo 309 latrín.
- `GEN_VERSION` je 27.

Overené generátorom mimo hry: počty modelov pred a po, čas na chunk sa nezmenil.
**V hre to overené nie je.** Okolo 02:25 začali byť snímky obrazovky čierne, monitor asi zaspal, a nastavenia
napájania som nemenil. Treba sa v hre pozrieť na Bratislavu (Staré Mesto), Viedeň a New York.

## Hotové večer (pred nocou), v hre tiež ešte neoverené

- Levely 1–10 (BFME), odznak „Lv N“, riadok levelu v pohľade jednotky a náboje navyše pri leveli.
- Rakety z lietadiel po jednej na klik.
- Pohľad z kokpitu pre stíhačky a zameriavač pre bombardéry.
- Oprava `bombers.ini` a záblesk atómovky pri zemi.

## Návrhy (neurobené, čakajú na tvoje áno)

1. **Plynulosť:** najprv zmerať rozpis času kreslenia a jedno prepočítanie pathfindera. Potom batching budov, LOD
   a práca na viacerých jadrách cez SDL3 vlákna (generovanie, dekódovanie terénu). Herná logika musí ostať
   deterministická na jednom vlákne, inak sa rozbije multiplayer a replaye.
2. **HD satelit blízko:** vyššia úroveň dlaždíc v okruhu bojiska (`satellite.py`, `GXHorizon.cpp`). Stojí to VRAM;
   pre teba (24 GB) bohate, pre iPad by to chcelo preset.
3. **Tráva v kráteri:** asi vrstva textúry terénu kreslená cez spáleninu. Treba nájsť poradie kreslenia.
4. **Oporné múry:** strmé zárezy, napríklad Staromestská v Bratislave, sú skutočné, ale vyzerajú ako kaňon.
   Návrh: na strmom svahu pri ceste položiť múr alebo betónový svah.
5. **Mestá ďalej:**
   - Slovenské mestečká majú stále veľa `Shack`, napríklad pri Zvolene 158. Treba ich nahradiť rodinnými
     domami (`GermanCotage`, `Chalet`), keď je dlaždica obytná.
   - Pre ázijské a blízkovýchodné centrá doplniť podobnú logiku ako `oldtown`.
6. **FrontLine okraj („aj okraj“):** stále neviem, čo presne ti na okraji vadí. Pošli prosím snímku alebo popis.
