# Tunely v Open World

Návrh z 13. 12. 2026. Zatiaľ bez zmien v hre.

## Čo uvidí hráč

Cestný tunel má betónový portál, bočné oporné múry, krajnice, osvetlený začiatok
vozovky a tmavé vnútro. Železničný má vyšší klenutý otvor a koľaje. Pri dvoch
rúrach zostanú dva samostatné vstupy. Skala nad nimi aj cesta na povrchu ostávajú
na pôvodnej výške. Pri výbere jednotky vnútri sa na mape ukáže jej poloha a smer.

Jednotka vojde dnu, pokračuje po osi tunela vlastnou rýchlosťou a vyjde na druhej
strane. Napríklad prejazd 600 m rýchlosťou 15 m/s trvá 40 sekúnd bez čakania.
Vlak mizne a vychádza po vagónoch. Pri zablokovanom výjazde vozidlá zastavia
s rozstupmi vnútri, nehromadia sa na jednom bode.

## Z čoho vychádzame

- `worldserver/worlddata.py` už ukladá podzemné cesty a železnice do `tunnels`.
- `_tunnel_portals()` v `chunkgen.py` dáva na oba druhy vstupov objekt
  `TrainTunnel`. Vstupy do 25 m zlučuje, čo môže skryť druhú rúru.
- `GXWorldStream::trainRails` sleduje otvorené trate. Vstup do tunela zatiaľ
  nemá pokračovanie. Príznak `m_isTunneling` v `AIPathfind.cpp` rieši štart
  jednotky v prekážke. Na prejazd pod kopcom treba samostatné spojenie.

## Poradie realizácie

1. **Trasa a portály.** V Pythone spojiť úseky cez hranice dielov podľa polohy,
   smeru a druhu dopravy. Vstup vytvoriť len pri napojení na povrch. Každej rúre
   prideliť stále ID a ukladať po častiach os, staničenie, šírku a výšky vstupov.
   Výšku vnútri odhadnúť medzi vstupmi, ak chýbajú merania. Neznámy smer premávky
   neodvodzovať len z poradia bodov. V novej voliteľnej sekcii za BRG1 posielať
   dáta iba kompatibilnému klientovi. Zvýšiť protokol a GEN_VERSION. Starý portál
   nahradiť až po úspešnom vytvorení nového.
2. **Pohyb.** Pri vyhľadávaní trasy porovnať obchádzku s cestou cez dvojicu
   portálov. Do ceny zahrnúť cestu k vstupu, čas v tuneli, čakanie aj cestu od
   výjazdu. Tunel nemá zaberať žiadnu z 12 vrstiev mostov. Vnútri sledovať ID rúry,
   smer, pruh, vzdialenosť po osi a rozstupy. Oddeliť podzemné kolízie od povrchu.
   Vlak viesť tou istou osou s odstupom každého vozňa od rušňa.
3. **Posun okna.** Trasu obsadeného tunela držať v súradniciach sveta aj po
   odložení dielu, bez držania celej krajiny v pamäti. Výjazd pripraviť vopred.
   Pri chýbajúcom pokračovaní nevytvoriť falošný výjazd. Pri uložení zachovať
   stav jazdy a pri návrate overiť voľné miesto na výstupe.

## Overenie pred nasadením

Najprv syntetické dáta bez siete. Skúsiť zákrutu cez viac dielov, dve blízke
rúry, trať pod cestou, chýbajúci diel a presun okna počas prejazdu. V hre po súhlase
overiť dlhý vlak, protismer, plný výjazd, príkaz počas jazdy a premávku nad tunelom.

Geometriu pripravovať pri prijatí dát, v simulácii aktualizovať iba obsadené rúry.
Použiť vrstvy enginu na Windows, Linuxe, macOS aj iPade. Pred nasadením zmerať čas
snímky a pamäť. Otvorenou otázkou ostáva správanie kamery pri pohľade priamo
do tunela, keďže výšková mapa vie na každom mieste reprezentovať iba jeden povrch.
