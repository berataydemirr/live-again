"""Curated decade x city visual glossary for 1950-1990 Turkish settings."""

from __future__ import annotations

from dataclasses import dataclass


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
        "kadikoy",
        1960,
    ): (
        "1960s Kadıköy Pier & Moda: Şehir Hatları steam ferry docking at the tiled pier, Chevrolet dolmuş taxis, cobblestone market lanes.",
        "1960'lar Kadıköy İskelesi ve Moda: çinili iskeleye yanaşan buharlı vapur, Chevrolet dolmuşlar, arnavut kaldırımlı sokaklar.",
        ("Kadıköy metro station", "modern Marmaray entrance"),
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
        "kordon",
        1960,
    ): (
        "1960s İzmir Kordon: palm-lined stone promenade, horse-drawn fayton carriages, two-story Levantine waterfront houses.",
        "1960'lar İzmir Kordon: palmiyeli taş sahil yolu, faytonlar, iki katlı Levanten evleri.",
        ("modern Kordon green park fill", "modern tram"),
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
)
_ANKARA_MARKERS = ("ankara", "kızılay", "kizilay", "ulus", "çankaya", "cankaya", "bahçelievler")
_IZMIR_MARKERS = ("izmir", "i̇zmir", "konak", "kordon", "alsancak", "karşıyaka", "karsiyaka")

_DISTRICT_KEYS = {
    "taksim": ("taksim",),
    "kadikoy": ("kadıköy", "kadikoy", "moda"),
    "kizilay": ("kızılay", "kizilay"),
    "kordon": ("kordon", "alsancak"),
}


def _norm_tr(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower()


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
