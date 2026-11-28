"""Curated decade x city visual glossary for 1950-1990 Turkish settings."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class EraProfile:
    city_key: str
    decade: int
    vehicles: str
    clothing: str
    architecture: str
    colors_and_photo: str
    not_yet_built: tuple[str, ...]
    negative_items: tuple[str, ...]
    notes_en: str
    notes_tr: str


@dataclass(frozen=True)
class SettingPack:
    setting_key: str
    decade: int
    is_indoor: bool
    props_and_textures: str
    lighting_hint: str
    negative_items: tuple[str, ...]
    notes_en: str
    notes_tr: str


GLOSSARY: dict[tuple[str, int], EraProfile] = {
    ("istanbul", 1950): EraProfile(
        city_key="istanbul",
        decade=1950,
        vehicles="red-and-cream street trams, 1940s-50s American Chevrolet/Plymouth sedans, wooden Şehir Hatları steam ferries",
        clothing="tailored wool coats, fedoras and flat caps, knee-length pleated skirts, leather briefcases",
        architecture="stone and neoclassical Beyoğlu facades, hand-painted timber shopfronts, cobblestone avenues",
        colors_and_photo="black-and-white silver gelatin print or muted hand-tinted tones, soft contrast",
        not_yet_built=("Bosphorus Bridge", "AKM glass cultural center", "Taksim metro entrance"),
        negative_items=("modern buses", "plastic signs", "digital billboards", "modern cars"),
        notes_en="1950s Istanbul: red-cream street trams, early American sedans, steam ferries, wool coats and hats, hand-painted shop signs, silver-gelatin film look.",
        notes_tr="1950'ler İstanbul: kırmızı-krem tramvaylar, Amerikan dolmuş/taksiler, buharlı vapurlar, yün paltolar ve şapkalar, boyalı ahşap tabelalar.",
    ),
    ("istanbul", 1960): EraProfile(
        city_key="istanbul",
        decade=1960,
        vehicles="1950s American Chevrolet/Bel Air dolmuş taxis, Leyland/Büssing city buses, Şehir Hatları steam ferries, early Anadol (late 1960s)",
        clothing="slim-cut wool suits, trench coats, A-line dresses, headscarves or neat waves, leather satchels",
        architecture="stone apartment blocks, hand-painted tin and wooden shop signs, wrought-iron balconies, cobblestone side streets",
        colors_and_photo="muted Kodachrome warm reds and ochres or classic black-and-white print",
        not_yet_built=(
            "Bosphorus Bridge (pre-1973)",
            "AKM glass cultural center (pre-1969)",
            "Taksim metro",
        ),
        negative_items=(
            "modern buses",
            "plastic backlit signs",
            "glass skyscrapers",
            "Bosphorus Bridge",
        ),
        notes_en="1960s Istanbul: vintage Chevrolet/Plymouth dolmuş taxis, Leyland city buses, steam ferries, tailored coats, hand-painted tin signs, no Bosphorus Bridge or modern glass towers.",
        notes_tr="1960'lar İstanbul: Amerikan Chevrolet dolmuşlar, Leyland belediye otobüsleri, buharlı vapurlar, el boyaması teneke tabelalar, Boğaz Köprüsü ve cam gökdelenler yok.",
    ),
    ("istanbul", 1970): EraProfile(
        city_key="istanbul",
        decade=1970,
        vehicles="Anadol A1 sedans, Murat 124 (1971+), Renault 12, Magirus minibuses, IETT buses",
        clothing="wide-collar shirts, flared trousers, knit cardigans, patterned midi skirts, thick-rimmed glasses",
        architecture="concrete-and-mosaic apartment facades, painted metal shop awnings, Bosphorus Bridge (after 1973)",
        colors_and_photo="warm faded Kodacolor print with subtle orange/amber cast",
        not_yet_built=("Fatih Sultan Mehmet Bridge", "modern tramway T1", "glass shopping malls"),
        negative_items=("modern SUVs", "LED street signs", "split AC units", "smartphones"),
        notes_en="1970s Istanbul: Anadol, Murat 124 and Renault 12 cars, Magirus minibuses, wide-collar knitwear, mosaic-tiled apartments, faded warm Kodacolor tones.",
        notes_tr="1970'ler İstanbul: Anadol, Murat 124 ve Renault 12 otomobiller, Magirus minibüsler, geniş yaka kazaklar, mozaik cepheli apartmanlar.",
    ),
    ("istanbul", 1980): EraProfile(
        city_key="istanbul",
        decade=1980,
        vehicles="Tofaş Şahin/Doğan, Renault 12 Toros, Ikarus red-white IETT buses, yellow-and-black taxis",
        clothing="denim jackets, padded-shoulder coats, knit sweaters, casual leather shoes",
        architecture="dense brick/concrete apartments, neon tube shop signs, street simit carts",
        colors_and_photo="1980s 35mm print with slight flash falloff and warm film grain",
        not_yet_built=("Marmaray", "Taksim pedestrian tunnel", "modern glass malls"),
        negative_items=("smartphones", "modern LED billboards", "electric scooters", "2000s cars"),
        notes_en="1980s Istanbul: Tofaş Şahin and Renault 12 taxis, Ikarus IETT buses, denim and knitwear, early neon shop signs, 35mm print grain.",
        notes_tr="1980'ler İstanbul: Tofaş Şahin ve Renault 12 araçlar, Ikarus İETT otobüsleri, kot ceket ve triko kazaklar, 35mm fotoğraf dokusu.",
    ),
    ("istanbul", 1990): EraProfile(
        city_key="istanbul",
        decade=1990,
        vehicles="Tofaş Kartal/Şahin, Renault Broadway, Ford Transit minibuses, double-decker IETT buses",
        clothing="oversized wool sweaters, windbreakers, high-waist denim, leather jackets",
        architecture="mid-rise urban blocks, early plastic-faced shop awnings, payphone booths",
        colors_and_photo="1990s disposable/35mm consumer color print with soft saturation",
        not_yet_built=("Marmaray", "modern metrobus", "LED digital billboards"),
        negative_items=("smartphones", "flat-screen TVs", "modern electric cars"),
        notes_en="1990s Istanbul: Tofaş and Renault Broadway cars, payphone booths, oversized sweaters and windbreakers, 1990s 35mm color print.",
        notes_tr="1990'lar İstanbul: Tofaş ve Renault Broadway araçlar, ankesörlü telefon kulübeleri, bol kazaklar, 90'lar 35mm renkli baskı.",
    ),
    ("ankara", 1950): EraProfile(
        city_key="ankara",
        decade=1950,
        vehicles="1940s-50s American sedans, early city buses, trolleybuses",
        clothing="formal wool overcoats, felt hats, tailored skirts, polished leather shoes",
        architecture="Ankara stone (andesite) Republic-era ministries, wide tree-lined boulevards, Ulus squares",
        colors_and_photo="silver-gelatin black-and-white print with soft architectural tones",
        not_yet_built=("Atakule (pre-1989)", "Kocatepe Mosque (pre-1987)", "Ankara metro"),
        negative_items=("glass skyscrapers", "Atakule", "modern buses", "plastic signs"),
        notes_en="1950s Ankara: pinkish-grey Ankara stone facades, wide boulevards, trolleybuses, wool coats and felt hats, no Atakule or modern towers.",
        notes_tr="1950'ler Ankara: Ankara taşı kamu binaları, geniş ağaçlı bulvarlar, troleybüsler, yün paltolar ve fötr şapkalar.",
    ),
    ("ankara", 1960): EraProfile(
        city_key="ankara",
        decade=1960,
        vehicles="trolleybuses with overhead wires, 1950s-60s American sedans, municipal buses",
        clothing="belted trench coats, modest dresses, wool suits, leather briefcases",
        architecture="early modernist Kızılay blocks, Ankara stone facades, painted metal signage",
        colors_and_photo="muted 1960s print or black-and-white architectural street look",
        not_yet_built=("Atakule (pre-1989)", "Kocatepe Mosque", "Ankara metro", "shopping malls"),
        negative_items=("Atakule", "Kocatepe Mosque", "modern glass towers", "plastic signs"),
        notes_en="1960s Ankara: Kızılay/Ulus boulevards with trolleybus wires, Ankara stone and early modernist facades, vintage sedans, no Atakule or metro.",
        notes_tr="1960'lar Ankara: Kızılay ve Ulus bulvarlarında troleybüs telleri, Ankara taşı cepheler, klasik sedanlar; Atakule ve metro yok.",
    ),
    ("ankara", 1970): EraProfile(
        city_key="ankara",
        decade=1970,
        vehicles="Anadol, Murat 124, Renault 12, municipal buses, late trolleybuses",
        clothing="turtlenecks, corduroy jackets, wool coats, patterned scarves",
        architecture="mid-rise concrete apartments, Kızılay passages, stone sidewalks",
        colors_and_photo="warm faded 1970s color print",
        not_yet_built=("Atakule (pre-1989)", "Ankara metro (pre-1997)"),
        negative_items=("Atakule", "modern SUVs", "LED billboards"),
        notes_en="1970s Ankara: Anadol and Murat 124 cars, mid-rise Kızılay blocks, wool coats and turtlenecks, warm faded 1970s print.",
        notes_tr="1970'ler Ankara: Anadol ve Murat 124 arabalar, Kızılay pasajları, balıkçı yaka kazaklar ve yün paltolar.",
    ),
    ("ankara", 1980): EraProfile(
        city_key="ankara",
        decade=1980,
        vehicles="Tofaş Şahin/Serçe, Renault 12, EGO red-cream buses",
        clothing="knit sweaters, wool overcoats, casual trousers",
        architecture="multi-story brick-concrete apartments, Kızılay pedestrian corners",
        colors_and_photo="35mm 1980s color print with subtle grain",
        not_yet_built=("Ankara metro (pre-1997)", "modern AVMs"),
        negative_items=("smartphones", "modern glass malls", "2000s cars"),
        notes_en="1980s Ankara: EGO buses, Tofaş and Renault 12 sedans, multi-story apartments, knitwear and coats.",
        notes_tr="1980'ler Ankara: EGO otobüsleri, Tofaş ve Renault 12 araçlar, çok katlı apartmanlar.",
    ),
    ("ankara", 1990): EraProfile(
        city_key="ankara",
        decade=1990,
        vehicles="Tofaş, Renault Broadway, EGO buses",
        clothing="windbreakers, oversized sweaters, denim",
        architecture="urban apartment blocks, Atakule visible in Çankaya skyline, payphones",
        colors_and_photo="1990s 35mm print",
        not_yet_built=("modern high-speed rail station", "LED screens"),
        negative_items=("smartphones", "electric scooters", "modern SUVs"),
        notes_en="1990s Ankara: Tofaş/Renault sedans, Atakule era skyline, payphones, 1990s 35mm film look.",
        notes_tr="1990'lar Ankara: Tofaş/Renault araçlar, Atakule silüeti, ankesörlü telefonlar, 90'lar renkli baskı.",
    ),
    ("izmir", 1950): EraProfile(
        city_key="izmir",
        decade=1950,
        vehicles="horse-drawn fayton carriages along Kordon, 1940s-50s sedans, bay passenger ferries",
        clothing="linen shirts, light summer dresses, straw hats, tailored jackets",
        architecture="two-story Levantine/neoclassical seafront houses, palm-lined Kordon promenade",
        colors_and_photo="soft black-and-white or sun-faded early print",
        not_yet_built=("high-rise Kordon apartments", "modern tram", "Konak Pier mall"),
        negative_items=("high-rise concrete towers", "modern cars", "plastic chairs"),
        notes_en="1950s İzmir: horse-drawn faytons on palm-lined Kordon, low-rise Levantine seafront houses, bay ferries, light summer attire.",
        notes_tr="1950'ler İzmir: Kordon boyunda faytonlar, iki katlı Levanten evleri, körfez vapurları, yazlık keten giysiler.",
    ),
    ("izmir", 1960): EraProfile(
        city_key="izmir",
        decade=1960,
        vehicles="fayton carriages, 1950s-60s sedans, ESHOT buses, wooden bay ferries",
        clothing="short-sleeve collared shirts, floral summer dresses, sunglasses, sandals",
        architecture="Kordon waterfront facades, Clock Tower square, painted wooden shutters",
        colors_and_photo="warm sunlit Kodachrome print",
        not_yet_built=("modern Konak Pier steel-glass roof", "İzmir metro", "modern tram"),
        negative_items=("modern tramway", "glass skyscrapers", "plastic monoblock chairs"),
        notes_en="1960s İzmir: Konak Clock Tower and Kordon promenade with faytons, wooden shutters, bay ferries, sunlit Kodachrome warmth.",
        notes_tr="1960'lar İzmir: Konak Saat Kulesi ve Kordon'da faytonlar, ahşap panjurlu evler, körfez vapurları.",
    ),
    ("izmir", 1970): EraProfile(
        city_key="izmir",
        decade=1970,
        vehicles="Anadol, Murat 124, late faytons, ESHOT buses",
        clothing="patterned shirts, sundresses, flared trousers, straw bags",
        architecture="mid-rise Kordon apartments with balconies, seaside tea gardens with wooden chairs",
        colors_and_photo="faded 1970s Kodacolor coastal print",
        not_yet_built=("İzmir metro", "modern tram"),
        negative_items=("modern SUVs", "plastic chairs", "LED signs"),
        notes_en="1970s İzmir: Kordon seaside balconies, wooden tea-garden chairs, Anadol and Murat 124 cars, faded sunny 1970s print.",
        notes_tr="1970'ler İzmir: Kordon balkonları, ahşap çay bahçesi sandalyeleri, Anadol ve Murat 124 araçlar.",
    ),
    ("izmir", 1980): EraProfile(
        city_key="izmir",
        decade=1980,
        vehicles="Tofaş, Renault 12, ESHOT buses, bay ferries",
        clothing="casual cotton shirts, denim, summer cardigans",
        architecture="dense Kordon/Alsancak apartments, waterfront promenade",
        colors_and_photo="1980s 35mm print",
        not_yet_built=("İzmir metro", "modern Konak tram"),
        negative_items=("smartphones", "modern glass malls", "2000s cars"),
        notes_en="1980s İzmir: Alsancak/Kordon apartments, bay ferries, Tofaş and Renault 12 cars, 1980s 35mm print.",
        notes_tr="1980'ler İzmir: Alsancak ve Kordon apartmanları, körfez vapurları, Tofaş/Renault 12.",
    ),
    ("izmir", 1990): EraProfile(
        city_key="izmir",
        decade=1990,
        vehicles="Tofaş, Renault Broadway, ESHOT buses",
        clothing="relaxed 1990s summer tees, denim shorts/jeans",
        architecture="seafront promenade, Kordon grass/stone edge, payphones",
        colors_and_photo="1990s 35mm consumer print",
        not_yet_built=("modern tram", "electric scooters"),
        negative_items=("smartphones", "modern SUVs"),
        notes_en="1990s İzmir: Kordon seafront, Tofaş and Renault Broadway cars, 1990s summer clothing and 35mm print.",
        notes_tr="1990'lar İzmir: Kordon sahili, Tofaş/Renault Broadway araçlar, 90'lar yazlık giyim.",
    ),
    ("anadolu", 1950): EraProfile(
        city_key="anadolu",
        decade=1950,
        vehicles="horse-drawn carts, occasional Bedford/Austin trucks, early tractors",
        clothing="wool vests, cloth flat caps (kasket), patterned cotton headscarves, shalwar/wool trousers",
        architecture="stone and timber-frame Anatolian town houses, cobblestone market square, small tea house",
        colors_and_photo="black-and-white silver gelatin print with soft natural light",
        not_yet_built=("multi-story concrete blocks", "asphalt highways", "plastic awnings"),
        negative_items=("modern cars", "concrete apartment towers", "plastic chairs", "billboards"),
        notes_en="1950s Anatolian town: stone/timber houses, cobblestone bazaar, horse carts, wool vests and cloth caps, black-and-white print.",
        notes_tr="1950'ler Anadolu kasabası: taş ve ahşap evler, arnavut kaldırımlı çarşı, at arabaları, yün yelek ve kasketler.",
    ),
    ("anadolu", 1960): EraProfile(
        city_key="anadolu",
        decade=1960,
        vehicles="Bedford/Magirus intercity buses, Massey Ferguson/Fordson tractors, horse carts",
        clothing="cloth caps, knit cardigans, cotton floral dresses and headscarves, rubber/leather shoes",
        architecture="whitewashed mudbrick/stone houses, tiled roofs, wooden tea-house stools, hand-painted shop signs",
        colors_and_photo="muted 1960s print or classic black-and-white",
        not_yet_built=("modern concrete blocks", "plastic tables/chairs", "neon signs"),
        negative_items=(
            "modern buses",
            "plastic monoblock chairs",
            "asphalt multi-lane roads",
            "neon signs",
        ),
        notes_en="1960s Anatolian town: whitewashed stone/mudbrick houses, wooden tea-house stools, Bedford buses and tractors, hand-painted signs.",
        notes_tr="1960'lar Anadolu kasabası: kireç badanalı taş/kerpiç evler, ahşap kahvehane tabureleri, Bedford otobüsler ve traktörler.",
    ),
    ("anadolu", 1970): EraProfile(
        city_key="anadolu",
        decade=1970,
        vehicles="Magirus minibuses, Murat 124, Anadol, tractors with wooden trailers",
        clothing="knit sweaters, cloth caps, patterned headscarves, corduroy trousers",
        architecture="two-story stone/brick houses, town square fountain, painted tin awnings",
        colors_and_photo="warm faded 1970s print",
        not_yet_built=("modern shopping centers", "LED signs"),
        negative_items=("modern SUVs", "plastic chairs", "LED billboards"),
        notes_en="1970s Anatolian town: town square fountain, Magirus minibuses, tractors, brick/stone houses, faded 1970s print.",
        notes_tr="1970'ler Anadolu kasabası: meydan çeşmesi, Magirus minibüsler, traktörler, tuğla/taş evler.",
    ),
    ("anadolu", 1980): EraProfile(
        city_key="anadolu",
        decade=1980,
        vehicles="Renault 12 Toros, Tofaş, Mercedes 302 intercity buses, tractors",
        clothing="knit cardigans, denim, cloth caps, wool shawls",
        architecture="low-rise brick apartments beside older timber/stone houses, small bazaar",
        colors_and_photo="1980s 35mm print",
        not_yet_built=("modern glass facades", "LED billboards"),
        negative_items=("smartphones", "modern SUVs", "plastic LED signs"),
        notes_en="1980s Anatolian town: Renault 12 Toros and Mercedes 302 buses, low-rise town bazaar, knitwear and 35mm print.",
        notes_tr="1980'ler Anadolu kasabası: Renault 12 Toros, Mercedes 302 otobüsler, kasaba çarşısı.",
    ),
    ("anadolu", 1990): EraProfile(
        city_key="anadolu",
        decade=1990,
        vehicles="Renault Toros, Tofaş Şahin, Ford Transit minibuses",
        clothing="windbreakers, knit sweaters, headscarves",
        architecture="small town concrete/brick storefronts, payphone booth in square",
        colors_and_photo="1990s 35mm print",
        not_yet_built=("modern digital billboards", "smartphones"),
        negative_items=("smartphones", "modern electric cars"),
        notes_en="1990s Anatolian town: Renault Toros and Tofaş cars, payphone booth in town square, 1990s 35mm print.",
        notes_tr="1990'lar Anadolu kasabası: Renault Toros ve Tofaş araçlar, meydanda ankesörlü telefon.",
    ),
}

DISTRICT_NOTES: dict[tuple[str, int], tuple[str, str, tuple[str, ...]]] = {
    (
        "taksim",
        1950,
    ): (
        "Taksim Square: Republic Monument, open roundabout with red-cream trams and classic taxis, no large glass cultural center on the east side.",
        "Taksim Meydanı: Cumhuriyet Anıtı, kırmızı-krem tramvaylar ve klasik taksiler; AKM binası henüz yok.",
        ("AKM cultural center", "Taksim metro entrance"),
    ),
    (
        "taksim",
        1960,
    ): (
        "1960s Taksim Square & Beyoğlu: Republic Monument, American Chevrolet dolmuş queues, Leyland buses, stone facades without plastic signs; AKM glass facade not yet open until 1969.",
        "1960'lar Taksim Meydanı: Cumhuriyet Anıtı, Amerikan dolmuş kuyrukları, Leyland otobüsler, taş cepheler; plastik tabela yok, AKM 1969 öncesi henüz açık değil.",
        ("AKM glass facade (pre-1969)", "Taksim metro entrance", "modern Gezi Parkı barriers"),
    ),
    (
        "taksim",
        1970,
    ): (
        "1970s Taksim Square: Republic Monument, AKM modernist building, Murat 124 and Anadol taxis, painted metal shopfronts.",
        "1970'ler Taksim Meydanı: Cumhuriyet Anıtı, AKM binası, Murat 124 ve Anadol taksiler, boyalı metal tabelalar.",
        ("Taksim metro entrance", "nostalgic 1990s tram restoration"),
    ),
    (
        "taksim",
        1980,
    ): (
        "1980s Taksim Square & İstiklal: Republic Monument, AKM facade, Tofaş Şahin and yellow-black taxis, red-white Ikarus buses, early neon shopfronts.",
        "1980'ler Taksim Meydanı: Cumhuriyet Anıtı, AKM cephesi, Tofaş Şahin taksiler, kırmızı-beyaz Ikarus otobüsler.",
        ("Taksim metro entrance", "modern pedestrian tunnel"),
    ),
    (
        "taksim",
        1990,
    ): (
        "1990s Taksim Square & İstiklal: Republic Monument, restored red nostalgic tram on İstiklal, AKM facade, payphone booths, 1990s Tofaş taxis.",
        "1990'lar Taksim Meydanı: Cumhuriyet Anıtı, İstiklal'de kırmızı nostaljik tramvay, ankesörlü telefonlar, Tofaş taksiler.",
        ("Taksim pedestrian tunnel", "modern LED billboards"),
    ),
    (
        "kadikoy",
        1960,
    ): (
        "1960s Kadıköy Pier & Moda: Şehir Hatları steam ferry docking at the tiled pier, Chevrolet dolmuş taxis, cobblestone market lanes.",
        "1960'lar Kadıköy İskelesi ve Moda: çinili iskeleye yanaşan buharlı vapur, Chevrolet dolmuşlar, arnavut kaldırımlı sokaklar.",
        ("Kadıköy metro station", "modern Marmaray entrance"),
    ),
    (
        "kadikoy",
        1970,
    ): (
        "1970s Kadıköy Pier & Çarşı: white-and-black funnel Şehir Hatları passenger ferry at the tiled pier, Anadol and Murat 124 dolmuş taxis, painted metal awnings.",
        "1970'ler Kadıköy İskelesi: beyaz-siyah bacalı Şehir Hatları vapuru, Anadol ve Murat 124 dolmuşlar, boyalı tenteler.",
        ("Kadıköy metro station", "modern Marmaray entrance"),
    ),
    (
        "kadikoy",
        1980,
    ): (
        "1980s Kadıköy Pier & Bahariye: passenger ferry at Kadıköy pier, Tofaş Şahin taxis, Ikarus IETT buses, dense brick/mosaic market streets.",
        "1980'ler Kadıköy İskelesi: iskelede vapurlar, Tofaş Şahin taksiler, Ikarus İETT otobüsleri, Bahariye çarşı sokakları.",
        ("Kadıköy metro station", "modern tram T3"),
    ),
    (
        "kadikoy",
        1990,
    ): (
        "1990s Kadıköy Pier & Moda: Şehir Hatları ferry, Tofaş/Renault taxis, payphone booths, simit carts along the stone promenade.",
        "1990'lar Kadıköy İskelesi: Şehir Hatları vapurları, Tofaş/Renault taksiler, ankesörlü telefonlar, sahilde simit arabaları.",
        ("Kadıköy metro station", "modern Marmaray entrance"),
    ),
    (
        "besiktas",
        1960,
    ): (
        "1960s Beşiktaş Pier & Çarşı: wooden and stone ferry pier with steam ferry, plane trees along Dolmabahçe road, Chevrolet dolmuş taxis.",
        "1960'lar Beşiktaş İskelesi: buharlı vapur iskelesi, Dolmabahçe yolunda çınar ağaçları, klasik Amerikan dolmuşlar.",
        ("Bosphorus Bridge", "modern glass towers"),
    ),
    (
        "besiktas",
        1970,
    ): (
        "1970s Beşiktaş Pier & Abbasağa: Şehir Hatları ferry, Murat 124 and Magirus minibuses, stone market lanes with painted wooden awnings.",
        "1970'ler Beşiktaş: Şehir Hatları vapuru, Murat 124 ve Magirus minibüsler, çarşıda boyalı tenteler.",
        ("modern metrobus", "glass shopping malls"),
    ),
    (
        "besiktas",
        1980,
    ): (
        "1980s Beşiktaş & Yıldız: Tofaş Şahin dolmuşes, red-white Ikarus buses, stone campus/park walls, simit carts near the pier.",
        "1980'ler Beşiktaş: Tofaş Şahin dolmuşlar, kırmızı-beyaz Ikarus otobüsler, taş duvarlar, iskele önünde simitçiler.",
        ("modern glass malls", "LED street billboards"),
    ),
    (
        "besiktas",
        1990,
    ): (
        "1990s Beşiktaş & Bosphorus coast: ferry pier, Tofaş/Renault Broadway cars, payphones, leafy park slopes overlooking the Bosphorus.",
        "1990'lar Beşiktaş ve Boğaz sırtları: vapur iskelesi, Tofaş/Renault araçlar, ankesörlü telefonlar, Boğaz manzaralı ağaçlı yamaçlar.",
        ("modern LED billboards", "Marmaray"),
    ),
    (
        "uskudar",
        1960,
    ): (
        "1960s Üsküdar Pier & Salacak: Şehir Hatları steam ferry, historic stone mosque courtyard, timber houses, wooden tea-garden chairs by the water.",
        "1960'lar Üsküdar İskelesi ve Salacak: buharlı vapur, taş cami avlusu, ahşap evler, sahilde tahta çay bahçesi sandalyeleri.",
        ("Bosphorus Bridge", "Marmaray station"),
    ),
    (
        "uskudar",
        1970,
    ): (
        "1970s Üsküdar Square & Salacak: passenger ferries, Maiden's Tower in the Bosphorus haze, Magirus minibuses, faded Kodacolor tones.",
        "1970'ler Üsküdar: yolcu vapurları, Boğaz pusunda Kız Kulesi, Magirus minibüsler.",
        ("Marmaray station", "modern glass ferry terminal"),
    ),
    (
        "uskudar",
        1980,
    ): (
        "1980s Üsküdar Pier: Tofaş and Renault 12 taxis, Ikarus buses, stone waterfront promenade facing Maiden's Tower.",
        "1980'ler Üsküdar İskelesi: Tofaş ve Renault 12 taksiler, Ikarus otobüsler, Kız Kulesi'ne bakan taş sahil.",
        ("Marmaray station", "modern LED billboards"),
    ),
    (
        "eminonu",
        1960,
    ): (
        "1960s Eminönü & Galata Bridge: pontoon Galata Bridge with steam ferries belching soft coal smoke, horse carts and Chevrolet taxis, stone spice bazaar.",
        "1960'lar Eminönü ve Galata Köprüsü: duba köprü, buharlı vapurlar, at arabaları ve klasik taksiler, Mısır Çarşısı taş cephesi.",
        ("modern tramway T1", "modern Galata Bridge"),
    ),
    (
        "eminonu",
        1970,
    ): (
        "1970s Eminönü & Karaköy: pontoon Galata Bridge, Şehir Hatları ferries, wooden fishing boats, Anadol/Murat 124 traffic, painted metal awnings.",
        "1970'ler Eminönü ve Karaköy: eski Galata Köprüsü, Şehir Hatları vapurları, ahşap balıkçı tekneleri, Anadol/Murat 124 araçlar.",
        ("modern tramway T1", "modern glass malls"),
    ),
    (
        "eminonu",
        1980,
    ): (
        "1980s Eminönü & Karaköy: crowded stone waterfront, floating fish-bread boats, Tofaş taxis, Ikarus buses, hand-painted market signs.",
        "1980'ler Eminönü: kalabalık taş rıhtım, balıkçı tekneleri, Tofaş taksiler, Ikarus otobüsler.",
        ("modern tramway T1", "LED billboards"),
    ),
    (
        "beyoglu",
        1960,
    ): (
        "1960s Beyoğlu & İstiklal: ornate 19th-century stone facades, wrought-iron balconies, tailored coats, vintage cinema marquees with hand-painted posters.",
        "1960'lar Beyoğlu ve İstiklal: taş cepheli tarihi binalar, ferforje balkonlar, şık paltolar, el boyaması sinema afişleri.",
        ("modern glass storefronts", "LED screens"),
    ),
    (
        "beyoglu",
        1970,
    ): (
        "1970s Beyoğlu & İstiklal: cobblestone avenue open to Murat 124/Anadol cars, patisseries, mosaic passageways, warm Kodacolor print.",
        "1970'ler Beyoğlu: araç trafiğine açık İstiklal Caddesi, Murat 124 ve Anadol arabalar, eski pastaneler ve pasajlar.",
        ("modern nostalgic tramway", "LED storefronts"),
    ),
    (
        "beyoglu",
        1980,
    ): (
        "1980s Beyoğlu & İstiklal: stone facades, vintage neon cinema tubes, denim and wool coats, 35mm print grain.",
        "1980'ler Beyoğlu: taş cepheler, eski neon sinema tabelaları, kot ve yün paltolar.",
        ("LED billboards", "modern glass malls"),
    ),
    (
        "kizilay",
        1960,
    ): (
        "1960s Kızılay Square: Güvenpark monument, trolleybuses with overhead wires, low-rise Ankara stone buildings.",
        "1960'lar Kızılay Meydanı: Güvenpark anıtı, troleybüs hatları, alçak katlı Ankara taşı binalar.",
        ("Kızılay metro", "modern glass shopping mall"),
    ),
    (
        "kizilay",
        1970,
    ): (
        "1970s Kızılay & Atatürk Boulevard: Güvenpark trees, Anadol and Murat 124 sedans, mid-rise Ankara stone and concrete facades, wide stone sidewalks.",
        "1970'ler Kızılay: Güvenpark ağaçları, Anadol ve Murat 124 araçlar, Ankara taşı cepheler, geniş kaldırımlar.",
        ("Kızılay metro", "modern glass shopping mall"),
    ),
    (
        "kizilay",
        1980,
    ): (
        "1980s Kızılay Square: EGO red-cream buses, Tofaş Şahin taxis, multi-story passages, wool coats and turtlenecks.",
        "1980'ler Kızılay: kırmızı-krem EGO otobüsleri, Tofaş Şahin taksiler, Kızılay pasajları.",
        ("Kızılay metro", "LED billboards"),
    ),
    (
        "kizilay",
        1990,
    ): (
        "1990s Kızılay & Çankaya: EGO buses, Tofaş/Renault sedans, payphone booths, Atakule on the distant horizon.",
        "1990'lar Kızılay: EGO otobüsleri, Tofaş/Renault araçlar, ankesörlü telefonlar, uzakta Atakule.",
        ("modern LED billboards", "modern AVMs"),
    ),
    (
        "kordon",
        1960,
    ): (
        "1960s İzmir Kordon: palm-lined stone promenade, horse-drawn fayton carriages, two-story Levantine waterfront houses.",
        "1960'lar İzmir Kordon: palmiyeli taş sahil yolu, faytonlar, iki katlı Levanten evleri.",
        ("modern Kordon green park fill", "modern tram"),
    ),
    (
        "kordon",
        1970,
    ): (
        "1970s İzmir Kordon: mid-rise seafront balconies, wooden tea-garden chairs, palm trees, Anadol cars and late faytons.",
        "1970'ler İzmir Kordon: deniz gören balkonlar, ahşap çay bahçesi sandalyeleri, palmiyeler, Anadol arabalar.",
        ("modern Kordon green park fill", "modern tram"),
    ),
    (
        "kordon",
        1980,
    ): (
        "1980s İzmir Kordon & Alsancak: waterfront apartment blocks, bay ferries on the gulf, Tofaş and Renault 12 cars.",
        "1980'ler İzmir Kordon: sahil apartmanları, körfezde vapurlar, Tofaş ve Renault 12 araçlar.",
        ("modern tram", "electric scooters"),
    ),
    (
        "kordon",
        1990,
    ): (
        "1990s İzmir Kordon: palm-lined promenade, seaside benches, bay ferries, 1990s summer tees and 35mm film grain.",
        "1990'lar İzmir Kordon: palmiyeli sahil, banklar, körfez vapurları, 90'lar 35mm renkli baskı.",
        ("modern tram", "electric scooters"),
    ),
}

_ISTANBUL_MARKERS = (
    "istanbul",
    "taksim",
    "beyoğlu",
    "beyoglu",
    "kadıköy",
    "kadikoy",
    "moda",
    "üsküdar",
    "uskudar",
    "beşiktaş",
    "besiktas",
    "eminönü",
    "eminonu",
    "karaköy",
    "karakoy",
    "boğaz",
    "bogaz",
    "galata",
    "bakırköy",
    "bakirkoy",
    "adalar",
    "büyükada",
    "istiklal",
    "salacak",
)
_ANKARA_MARKERS = ("ankara", "kızılay", "kizilay", "ulus", "çankaya", "cankaya", "bahçelievler")
_IZMIR_MARKERS = ("izmir", "i̇zmir", "konak", "kordon", "alsancak", "karşıyaka", "karsiyaka")

_DISTRICT_KEYS = {
    "taksim": ("taksim",),
    "kadikoy": ("kadıköy", "kadikoy", "moda"),
    "besiktas": ("beşiktaş", "besiktas", "boğaziçi", "bogazici"),
    "uskudar": ("üsküdar", "uskudar", "salacak"),
    "eminonu": ("eminönü", "eminonu", "karaköy", "karakoy", "galata"),
    "beyoglu": ("beyoğlu", "beyoglu", "istiklal"),
    "kizilay": ("kızılay", "kizilay"),
    "kordon": ("kordon", "alsancak"),
}


def _norm_tr(text: str) -> str:
    return unicodedata.normalize("NFC", text).replace("İ", "i").replace("I", "ı").lower()


def detect_city_key(place: str) -> str:
    """Map a place string to one of istanbul, ankara, izmir, or anadolu."""
    low = _norm_tr(place)
    if any(m in low for m in _ISTANBUL_MARKERS):
        return "istanbul"
    if any(m in low for m in _ANKARA_MARKERS):
        return "ankara"
    if any(m in low for m in _IZMIR_MARKERS):
        return "izmir"
    return "anadolu"


def nearest_decade(year: int | None) -> int | None:
    """Clamp/round a year to a supported glossary decade (1950..1990)."""
    if year is None:
        return None
    if year < 1945:
        return None
    if year <= 1959:
        return 1950
    if year <= 1969:
        return 1960
    if year <= 1979:
        return 1970
    if year <= 1989:
        return 1980
    if year <= 1999:
        return 1990
    return None


def lookup_era_profile(
    place: str, year: int | None
) -> tuple[EraProfile | None, str, str, tuple[str, ...]]:
    """Return (EraProfile, district_en, district_tr, district_not_yet_built)."""
    decade = nearest_decade(year)
    if decade is None:
        return None, "", "", ()

    city_key = detect_city_key(place)
    profile = GLOSSARY.get((city_key, decade))

    low = _norm_tr(place)
    extra_en, extra_tr = "", ""
    extra_nyb: tuple[str, ...] = ()
    for d_key, markers in _DISTRICT_KEYS.items():
        if any(m in low for m in markers):
            hit = DISTRICT_NOTES.get((d_key, decade))
            if hit:
                extra_en, extra_tr, extra_nyb = hit
                break
    return profile, extra_en, extra_tr, extra_nyb


_SETTING_TEMPLATES: dict[str, dict[str, Any]] = {
    "indoor_home": {
        "is_indoor": True,
        "lighting": "warm tungsten ceiling lamp or soft window daylight with gentle interior shadows",
        "negatives": (
            "flat-screen TVs",
            "smartphones",
            "LED strip lights",
            "modern plastic gadgets",
            "split AC units",
        ),
        "decades": {
            1950: (
                "wood-and-coal cast-iron stove (soba) with tin chimney pipe, hand-crocheted lace doilies (dantel), low cushioned sedir sofa, woven Anatolian kilim, copper tray, sheer cotton curtains, tabletop tube radio",
                "1950s Turkish home interior: cast-iron soba stove, lace doilies, low sedir, woven kilim, wooden tube radio, sheer curtains, warm domestic light.",
                "1950'ler Türk evi içi: döküm soba, dantel örtüler, sedir, kilim, ahşap radyo, tül perdeler.",
            ),
            1960: (
                "cast-iron coal stove (soba) with kettle on top, wooden walnut sideboard, crocheted lace covers, wool-carpeted floor, floral basma curtains, thin-waisted tea glasses on a metal tray",
                "1960s Turkish home interior: cast-iron soba stove with kettle, wooden sideboard, lace covers, wool carpet, floral curtains, thin-waisted tea glasses.",
                "1960'lar Türk evi içi: üzerinde çaydanlık olan soba, ceviz büfe, dantel örtüler, yün halı, ince belli çay bardakları.",
            ),
            1970: (
                "enamel or cast-iron stove (soba) with stovepipe, crocheted lace doilies on armchair rests, patterned wool rug, sheer lace curtains, wooden radio or early CRT box television, thin-waisted tea glasses",
                "1970s Turkish home interior: enamel soba stove with stovepipe, lace doilies, patterned wool rug, sheer lace curtains, thin-waisted tea glasses, warm nostalgic light.",
                "1970'ler Türk evi içi: emaye soba ve borusu, koltuklarda dantel örtüler, desenli halı, tül perde, ince belli çay bardakları.",
            ),
            1980: (
                "living room with velvet/plush sofa, crocheted lace runner on coffee table, wood-veneer cabinet with CRT box television, patterned carpet, lace curtains, porcelain tea service",
                "1980s Turkish home interior: plush sofa with lace runner, wood-veneer cabinet with CRT television, patterned carpet, sheer curtains, warm indoor glow.",
                "1980'ler Türk evi içi: dantel örtülü sehpa, tüplü televizyonlu vitrin, desenli halı, tül perde.",
            ),
            1990: (
                "90s Turkish apartment living room, floral-patterned sofa, CRT television in wooden unit, tulle curtains, woven carpet, glass tea service on tray",
                "1990s Turkish home interior: patterned sofa, wooden TV cabinet with CRT television, tulle curtains, woven carpet, thin-waisted tea glasses.",
                "1990'lar Türk evi içi: desenli koltuk, ahşap TV ünitesi ve tüplü televizyon, tül perde, ince belli çay bardakları.",
            ),
        },
    },
    "teahouse_cafe": {
        "is_indoor": False,
        "lighting": "dappled plane-tree shade with warm late-afternoon sunlight",
        "negatives": (
            "plastic monoblock chairs",
            "LED menu boards",
            "disposable paper coffee cups",
        ),
        "decades": {
            1950: (
                "low wooden rush-seated stools, small round tables, brass samovar, thin-waisted tea glasses in metal saucers, plane-tree shade",
                "1950s Turkish teahouse (kahvehane): low wooden stools, brass samovar, thin-waisted tea glasses, plane-tree shade.",
                "1950'ler çay bahçesi/kahvehane: hasır alçak tabureler, pirinç semaver, ince belli çay bardakları, çınar gölgesi.",
            ),
            1960: (
                "wooden folding chairs and marble-top round tables, aluminum tea trays, thin-waisted glass teacups, shaded courtyard",
                "1960s Turkish tea garden: wooden folding chairs, marble-top tables, aluminum tea trays, thin-waisted tea glasses.",
                "1960'lar çay bahçesi: ahşap katlanır sandalyeler, mermer masalar, alüminyum tepsiler, ince belli çay bardakları.",
            ),
            1970: (
                "painted tubular metal and wooden-slat garden chairs, small square tables, thin-waisted tea glasses, backgammon boards, plane-tree shade",
                "1970s Turkish tea garden: wooden-slat garden chairs, thin-waisted tea glasses, backgammon boards, dappled tree shade.",
                "1970'ler çay bahçesi: ahşap çıtalı bahçe sandalyeleri, ince belli çay bardakları, tavla, çınar gölgesi.",
            ),
            1980: (
                "wrought-iron and wooden garden chairs, metal tea trays, thin-waisted tea glasses, weathered outdoor awnings",
                "1980s Turkish tea garden: wrought-iron and wood chairs, metal tea trays, thin-waisted tea glasses, shaded awnings.",
                "1980'ler çay bahçesi: demir-ahşap sandalyeler, metal çay tepsileri, ince belli bardaklar.",
            ),
            1990: (
                "outdoor wooden/metal tea garden tables, thin-waisted tea glasses, striped fabric awnings, mature shade trees",
                "1990s Turkish tea garden: outdoor wooden/metal tables, thin-waisted tea glasses, striped awnings, shade trees.",
                "1990'lar çay bahçesi: açık hava masaları, ince belli çay bardakları, çizgili tenteler.",
            ),
        },
    },
    "coastal_pier": {
        "is_indoor": False,
        "lighting": "crisp coastal daylight reflecting off gentle sea ripples",
        "negatives": ("modern glass ferry terminals", "Marmaray signs", "jet skis"),
        "decades": {
            1950: (
                "timber and stone ferry pier, black-and-white funnel steam ferry, cast-iron mooring bollards, wooden waiting benches, seagulls",
                "1950s Turkish ferry pier: timber-stone pier, coal-fired steam ferry, cast-iron bollards, wooden benches, seagulls.",
                "1950'ler vapur iskelesi: taş-ahşap iskele, dumanlı buharlı vapur, demir babalar, tahta banklar.",
            ),
            1960: (
                "tiled Ottoman-revival pier facade, Şehir Hatları steam ferry with white hull and black-banded funnel, wooden deck benches, cast-iron bollards",
                "1960s Turkish ferry pier: tiled pier building, white-and-black funnel Şehir Hatları steam ferry, wooden benches, sea spray.",
                "1960'lar vapur iskelesi: çinili iskele binası, Şehir Hatları buharlı vapuru, ahşap banklar.",
            ),
            1970: (
                "tiled ferry pier, Şehir Hatları passenger ferry mooring with thick hemp ropes, wooden benches, simit vendor cart, gentle waves",
                "1970s Turkish ferry pier: tiled pier, Şehir Hatları ferry with hemp mooring ropes, wooden benches, simit cart, sea haze.",
                "1970'ler vapur iskelesi: çinili iskele, halat atan Şehir Hatları vapuru, tahta banklar, simit arabası.",
            ),
            1980: (
                "weathered stone pier, white Şehir Hatları passenger ferry, painted iron railings, wooden waiting benches, seagulls overhead",
                "1980s Turkish ferry pier: stone pier, white Şehir Hatları ferry, iron railings, wooden benches, coastal haze.",
                "1980'ler vapur iskelesi: taş rıhtım, beyaz Şehir Hatları vapuru, demir korkuluklar, martılar.",
            ),
            1990: (
                "stone waterfront pier, classic Şehir Hatları ferry, painted railings, simit vendor, coastal breeze",
                "1990s Turkish ferry pier: stone pier, classic passenger ferry, painted railings, simit cart, sea breeze.",
                "1990'lar vapur iskelesi: taş iskele, klasik yolcu vapuru, simitçi, deniz esintisi.",
            ),
        },
    },
    "street_bazaar": {
        "is_indoor": False,
        "lighting": "natural street daylight with soft building shadows",
        "negatives": ("LED shop signs", "neon digital screens", "modern glass malls"),
        "decades": {
            1950: (
                "cobblestone lane, timber and stone shopfronts, wooden produce crates, brass balance scales, hand-painted weathered blank awnings",
                "1950s Turkish bazaar street: cobblestone lane, timber-stone shops, wooden crates, brass scales, weathered blank awnings.",
                "1950'ler çarşı sokağı: arnavut kaldırımı, ahşap-taş dükkanlar, tahta kasalar, pirinç terazi.",
            ),
            1960: (
                "cobblestone market street, painted metal shutters, wooden crates of fruit, canvas awnings, hand-painted unreadable shopfront silhouettes",
                "1960s Turkish bazaar street: cobblestone lane, painted shutters, wooden produce crates, canvas awnings.",
                "1960'lar çarşı sokağı: arnavut kaldırımı, boyalı kepenkler, tahta meyve kasaları, bez tenteler.",
            ),
            1970: (
                "stone-paved market street, striped canvas shop awnings, mosaic apartment upper floors, wooden crates, classic neighborhood grocery feel",
                "1970s Turkish neighborhood bazaar: stone street, striped canvas awnings, mosaic facades, wooden crates.",
                "1970'ler mahalle çarşısı: taş sokak, çizgili bez tenteler, mozaik cepheler, tahta kasalar.",
            ),
            1980: (
                "busy neighborhood shopping lane, painted metal shop awnings, stacked produce crates, brick-and-plaster upper floors",
                "1980s Turkish bazaar lane: painted shop awnings, produce crates, brick-and-plaster facades, 35mm print tone.",
                "1980'ler çarşı sokağı: boyalı tenteler, manav kasaları, tuğla-sıva cepheler.",
            ),
            1990: (
                "lively neighborhood street, small grocery awnings, payphone booth on corner, concrete/brick storefronts",
                "1990s Turkish neighborhood street: small shop awnings, corner payphone booth, brick storefronts.",
                "1990'lar mahalle caddesi: bakkal tenteleri, köşede ankesörlü telefon, tuğla dükkanlar.",
            ),
        },
    },
    "village_rural": {
        "is_indoor": False,
        "lighting": "clear rural daylight with crisp natural shadows",
        "negatives": ("multi-story concrete apartments", "asphalt highways", "plastic chairs"),
        "decades": {
            1950: (
                "whitewashed stone and mudbrick (kerpiç) courtyard, clay barrel-tile roofs, weathered timber gate, stone village fountain, dirt lane",
                "1950s Anatolian village: whitewashed stone/mudbrick houses, clay-tile roofs, timber gate, stone fountain, dirt lane.",
                "1950'ler Anadolu köyü: kireç badanalı taş/kerpiç evler, kiremit çatılar, ahşap avlu kapısı, köy çeşmesi.",
            ),
            1960: (
                "whitewashed stone/mudbrick village courtyard, wooden hay cart, stone fountain (çeşme), poplar trees, clay-tiled roofs",
                "1960s Anatolian village: whitewashed courtyard, wooden cart, stone fountain, poplar trees, clay roofs.",
                "1960'lar Anadolu köyü: badanalı avlu, kağnı/at arabası, taş çeşme, kavak ağaçları.",
            ),
            1970: (
                "stone and brick village courtyard, clay-tile roofs, vintage tractor or wooden trailer in distance, stone fountain, poplar trees",
                "1970s Anatolian village: stone/brick courtyard, clay roofs, distant tractor, stone fountain, poplar trees.",
                "1970'ler Anadolu köyü: taş/tuğla avlu, kiremit çatılar, uzakta traktör, köy çeşmesi.",
            ),
            1980: (
                "two-story village stone/brick house, courtyard garden, wooden veranda, clay-tile roof, quiet rural lane",
                "1980s Anatolian village: two-story stone/brick house, wooden veranda, courtyard garden, rural lane.",
                "1980'ler Anadolu köyü: iki katlı taş/tuğla ev, ahşap sundurma, bahçeli avlu.",
            ),
            1990: (
                "Anatolian village courtyard, stone/plaster house, fruit trees, wooden bench by the garden gate, rural hills",
                "1990s Anatolian village: stone/plaster house courtyard, fruit trees, wooden garden bench, rural hills.",
                "1990'lar Anadolu köyü: taş/sıvalı avlu, meyve ağaçları, bahçe kapısında tahta bank.",
            ),
        },
    },
    "school_campus": {
        "is_indoor": False,
        "lighting": "bright morning schoolyard daylight",
        "negatives": ("smartphones", "modern backpacks with neon logos", "whiteboards"),
        "decades": {
            1950: (
                "stone school building steps, gravel courtyard, students in dark cotton smocks (önlük) with white collars, leather satchels",
                "1950s Turkish schoolyard: stone steps, gravel yard, dark school smocks with white collars, leather satchels.",
                "1950'ler okul bahçesi: taş okul merdivenleri, çakıl avlu, beyaz yakalı siyah önlükler, deri çantalar.",
            ),
            1960: (
                "stone/plaster school facade, courtyard trees, dark cotton school smocks with crisp white collars, canvas/leather satchels",
                "1960s Turkish schoolyard: stone/plaster school, dark smocks with white collars, leather satchels, courtyard trees.",
                "1960'lar okul bahçesi: taş/sıvalı okul, siyah önlük ve beyaz yaka, deri okul çantaları.",
            ),
            1970: (
                "concrete and stone schoolyard, dark navy/black school smocks with white collars, wooden courtyard benches, canvas satchels",
                "1970s Turkish schoolyard: concrete/stone yard, dark school smocks with white collars, wooden benches.",
                "1970'ler okul bahçesi: taş/beton avlu, siyah/lacivert önlükler, tahta banklar.",
            ),
            1980: (
                "school courtyard, blue/black school smocks or navy blazers, worn stone steps, canvas bookbags",
                "1980s Turkish schoolyard: courtyard steps, blue/black school smocks or navy blazers, canvas bookbags.",
                "1980'ler okul bahçesi: okul merdivenleri, mavi/siyah önlük veya lacivert ceketler, bez çantalar.",
            ),
            1990: (
                "Turkish schoolyard or university lawn, navy school uniforms or 90s sweaters, stone campus steps, mature trees",
                "1990s Turkish school/campus: navy uniforms or 90s knitwear, stone steps, leafy courtyard.",
                "1990'lar okul/kampüs: lacivert okul kıyafetleri veya 90'lar kazakları, taş basamaklar.",
            ),
        },
    },
    "park_garden": {
        "is_indoor": False,
        "lighting": "soft golden afternoon sunlight filtering through tree leaves",
        "negatives": ("modern plastic playground slides", "electric scooters", "smartphones"),
        "decades": {
            1950: (
                "gravel park path, cast-iron and wooden-slat benches, mature plane trees, wrought-iron park railings",
                "1950s Turkish public park: gravel paths, cast-iron wood benches, mature plane trees, wrought-iron railings.",
                "1950'ler park/bahçe: çakıl yollar, döküm demir ahşap banklar, ulu çınarlar, ferforje korkuluklar.",
            ),
            1960: (
                "tree-lined gravel promenade, cast-iron wooden benches, stone fountain basin, dappled afternoon light",
                "1960s Turkish park: gravel promenade, cast-iron wood benches, stone fountain, dappled sunlight.",
                "1960'lar park/bahçe: ağaçlı çakıl yol, döküm banklar, taş havuz, süzülen gün ışığı.",
            ),
            1970: (
                "leafy park lawn, wooden-slat benches, stone paths, dappled golden-hour sun through plane and linden trees",
                "1970s Turkish park: leafy lawn, wooden-slat benches, stone paths, golden-hour light through plane trees.",
                "1970'ler park/bahçe: ağaçlıklı çimenlik, tahta banklar, taş yollar, altın saat ışığı.",
            ),
            1980: (
                "shady neighborhood park, wooden-slat benches, paved stone walkways, mature trees",
                "1980s Turkish park: wooden benches, stone walkways, mature shade trees, 35mm print warmth.",
                "1980'ler park/bahçe: gölgeli mahalle parkı, tahta banklar, taş yürüyüş yolları.",
            ),
            1990: (
                "green campus or city park lawn, wooden benches, stone paths, sunlit trees",
                "1990s Turkish park/lawn: green grass, wooden benches, stone paths, warm afternoon sunlight.",
                "1990'lar park/çimenlik: yeşil çimler, tahta banklar, güneşli ağaçlar.",
            ),
        },
    },
    "train_station": {
        "is_indoor": False,
        "lighting": "soft directional daylight under the station platform canopy",
        "negatives": ("modern high-speed trains", "digital departure LED boards", "smartphones"),
        "decades": {
            1950: (
                "stone station facade, riveted steel platform canopy, steam locomotive with soft coal smoke, wooden benches, leather suitcases",
                "1950s Turkish train station: stone station building, iron canopy, steam locomotive, wooden benches, leather suitcases.",
                "1950'ler tren garı: taş gar binası, peron saçağı, buharlı lokomotif, tahta banklar, deri bavullar.",
            ),
            1960: (
                "stone station platform, overhanging iron canopy, olive-green steel passenger carriages, wooden benches, leather suitcases",
                "1960s Turkish train station: stone platform, iron canopy, vintage green passenger carriages, wooden benches.",
                "1960'lar tren garı: taş peron, demir saçak, yeşil vagonlar, tahta banklar, deri valizler.",
            ),
            1970: (
                "concrete/stone railway platform, diesel locomotive and TCDD passenger cars, wooden platform benches, vintage luggage",
                "1970s Turkish train station: stone platform, vintage TCDD passenger carriages, wooden benches, period luggage.",
                "1970'ler tren garı: taş peron, klasik TCDD vagonları, tahta peron bankları.",
            ),
            1980: (
                "station platform with overhanging roof, blue-and-white/green TCDD passenger cars, wooden benches",
                "1980s Turkish train station: covered platform, vintage TCDD passenger cars, wooden benches.",
                "1980'ler tren garı: üstü kapalı peron, klasik TCDD vagonları, tahta banklar.",
            ),
            1990: (
                "railway platform, suburban/intercity TCDD train cars, stone station building, payphone on platform",
                "1990s Turkish train station: railway platform, 1990s TCDD train cars, stone station building.",
                "1990'lar tren garı: tren peronu, 90'lar TCDD vagonları, taş gar binası.",
            ),
        },
    },
}

SETTING_ATLAS: dict[tuple[str, int], SettingPack] = {
    (s_key, decade): SettingPack(
        setting_key=s_key,
        decade=decade,
        is_indoor=bool(spec["is_indoor"]),
        props_and_textures=props,
        lighting_hint=str(spec["lighting"]),
        negative_items=tuple(spec["negatives"]),
        notes_en=notes_en,
        notes_tr=notes_tr,
    )
    for s_key, spec in _SETTING_TEMPLATES.items()
    for decade, (props, notes_en, notes_tr) in spec["decades"].items()
}

# Indoor home triggers are evaluated BEFORE village_rural so "köy evinde soba başında"
# maps to indoor_home rather than outdoor village_rural.
_SETTING_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "indoor_home",
        re.compile(
            r"\b(?:soba\w*|salon\w*|mutfa[kğ]\w*|odada|odamda|odasında|oda|evde|evimiz\w*|"
            r"evin\s+içi\w*|köy\s+evi\w*|apartman\s+dairesi\w*|sedir\w*|yatak\s+odası\w*|"
            r"sofra\s+başında|oturma\s+odası\w*)\b"
        ),
    ),
    (
        "coastal_pier",
        re.compile(
            r"\b(?:iskele\w*|vapur\w*|feribot\w*|liman\w*|rıhtım\w*|boğaz\s+kenarı\w*|sahil\s+kenarı\w*)\b"
        ),
    ),
    (
        "teahouse_cafe",
        re.compile(
            r"\b(?:çay\s+bahçesi\w*|kahvehane\w*|kıraathane\w*|pastane\w*|lokanta\w*|çay\s+ocağı\w*)\b"
        ),
    ),
    (
        "train_station",
        re.compile(r"\b(?:tren\s+gar\w*|gar|istasyon\w*|tren\w*|peron\w*)\b"),
    ),
    (
        "school_campus",
        re.compile(
            r"\b(?:okul\w*|ilkokul\w*|ortaokul\w*|lise\w*|üniversite\w*|kampüs\w*|sınıf\w*)\b"
        ),
    ),
    (
        "village_rural",
        re.compile(r"\b(?:köy\w*|tarla\w*|harman\w*|avlu\w*|yayla\w*|bağ|bağda|bağı|kasaba\w*)\b"),
    ),
    (
        "street_bazaar",
        re.compile(
            r"\b(?:çarşı\w*|pazar\w*|bakkal\w*|manav\w*|pasaj\w*|dükkan\w*|meydan\w*|cadde\w*|soka[kğ]\w*)\b"
        ),
    ),
    (
        "park_garden",
        re.compile(r"\b(?:park\w*|çimlerde|çimler\w*|koru\w*|piknik\w*|bahçede)\b"),
    ),
)


def detect_setting_key(text: str) -> str | None:
    """Classify a Turkish/English scene description into a deterministic setting archetype."""
    if not text:
        return None
    low = _norm_tr(text)
    for key, pat in _SETTING_PATTERNS:
        if pat.search(low):
            return key
    return None


def lookup_setting_pack(text: str, year: int | None) -> SettingPack | None:
    """Return the SettingPack matching the detected setting archetype and decade."""
    decade = nearest_decade(year)
    if decade is None:
        return None
    setting_key = detect_setting_key(text)
    if not setting_key:
        return None
    return SETTING_ATLAS.get((setting_key, decade))
