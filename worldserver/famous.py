"""FAMOUS PLACES (12/12/2026, the owner: "the cities of the world - and a way to get into them"): the World Exploration menu shows
them before anything is searched for (an empty search, server.py). The player starts on the road nearest to a spot a little
south of the sight, the camera looking north at it.

(what the menu says, latitude, longitude of the sight, metres south of it)
"""
import math

PLACES = [
    ('Bratislava, Slovakia - UFO bridge and the Castle', 48.1390, 17.1042, 350), ('Kosice, Slovakia - St Elisabeth Cathedral', 48.7203, 21.2581, 120),
    ('Nitra, Slovakia - the Castle', 48.3179, 18.0869, 260), ('Trencin, Slovakia - the Castle', 48.8943, 18.0448, 200),
    ('Bojnice, Slovakia - the Castle', 48.7800, 18.5775, 150), ('Zvolen, Slovakia - the Castle', 48.5733, 19.1270, 160),
    ('Spis Castle, Slovakia', 49.0000, 20.7686, 400), ('Orava Castle, Slovakia', 49.2617, 19.3586, 220),
    ('Prague, Czechia - the Castle and St Vitus', 50.0908, 14.4005, 380), ('Prague, Czechia - Old Town and Tyn Church', 50.0877, 14.4225, 150),
    ('Brno, Czechia - Cathedral of St Peter and Paul', 49.1911, 16.6075, 180), ('Vienna, Austria - St Stephen\'s Cathedral', 48.2085, 16.3731, 200),
    ('Budapest, Hungary - Parliament', 47.5071, 19.0457, 250), ('Warsaw, Poland - Palace of Culture', 52.2319, 21.0067, 300),
    ('Krakow, Poland - Wawel Castle', 50.0545, 19.9355, 250), ('Berlin, Germany - Reichstag and Brandenburg Gate', 52.5175, 13.3770, 250),
    ('Berlin, Germany - TV Tower', 52.5208, 13.4094, 350), ('Cologne, Germany - Cathedral', 50.9413, 6.9583, 250),
    ('Munich, Germany - Frauenkirche', 48.1386, 11.5736, 200), ('Paris, France - Eiffel Tower', 48.8583, 2.2945, 450),
    ('Paris, France - Notre-Dame', 48.8530, 2.3499, 220), ('Paris, France - Arc de Triomphe', 48.8738, 2.2950, 200),
    ('London, England - Big Ben and Westminster', 51.5000, -0.1246, 250), ('London, England - Tower Bridge', 51.5055, -0.0754, 260),
    ('London, England - St Paul\'s Cathedral', 51.5138, -0.0984, 220), ('Rome, Italy - Colosseum', 41.8902, 12.4922, 220),
    ('Vatican - St Peter\'s Basilica', 41.9022, 12.4550, 250), ('Pisa, Italy - Leaning Tower', 43.7230, 10.3966, 150),
    ('Barcelona, Spain - Sagrada Familia', 41.4036, 2.1744, 220), ('Madrid, Spain - Royal Palace', 40.4180, -3.7143, 250),
    ('Athens, Greece - Acropolis', 37.9715, 23.7266, 250), ('Istanbul, Turkey - Hagia Sophia and the Blue Mosque', 41.0070, 28.9785, 300),
    ('Moscow, Russia - St Basil\'s and the Kremlin', 55.7525, 37.6231, 200), ('Kyiv, Ukraine - St Sophia\'s Cathedral', 50.4529, 30.5143, 200),
    ('Giza, Egypt - the Pyramids', 29.9775, 31.1330, 500), ('Baghdad, Iraq - Swords of Qadisiyah', 33.3058, 44.3872, 250),
    ('Dubai, UAE - Burj Khalifa', 25.1972, 55.2744, 500), ('Mecca, Saudi Arabia - Clock Tower', 21.4189, 39.8262, 400),
    ('Agra, India - Taj Mahal', 27.1751, 78.0421, 350), ('Beijing, China - Tiananmen Square', 39.9010, 116.3915, 300),
    ('Shanghai, China - Oriental Pearl and Pudong', 31.2397, 121.4998, 450), ('Hong Kong - Central', 22.2850, 114.1590, 250),
    ('Taipei, Taiwan - Taipei 101', 25.0337, 121.5645, 400), ('Tokyo, Japan - Skytree', 35.7101, 139.8107, 450),
    ('Kuala Lumpur, Malaysia - Petronas Towers', 3.1579, 101.7117, 400), ('Singapore - Marina Bay', 1.2836, 103.8590, 400),
    ('Sydney, Australia - Harbour and the City', -33.8610, 151.2110, 300), ('New York, USA - Empire State Building', 40.7484, -73.9857, 400),
    ('New York, USA - Wall Street', 40.7100, -74.0110, 350), ('New York, USA - Chrysler Building', 40.7516, -73.9754, 350),
    ('Washington, USA - the Capitol', 38.8899, -77.0091, 300), ('Washington, USA - the White House', 38.8977, -77.0365, 250),
    ('Chicago, USA - Willis Tower', 41.8789, -87.6359, 400), ('Las Vegas, USA - the Strip', 36.1125, -115.1730, 250),
    ('San Francisco, USA - Downtown', 37.7952, -122.4028, 300), ('Toronto, Canada - CN Tower', 43.6426, -79.3871, 450),
    ('Rio de Janeiro, Brazil - Centro', -22.9068, -43.1790, 250), ('Mexico City, Mexico - Zocalo', 19.4340, -99.1332, 200),
]


def places():
    """[(lat, lon, name, kind)], as a search answers."""
    return [(lat - south / 111320.0, lon, name, 'famous') for name, lat, lon, south in PLACES]
