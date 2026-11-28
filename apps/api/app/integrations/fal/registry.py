"""Tek model listesi. Endpoint ID'leri başka hiçbir yerde yazılmaz.

Her rol için en ucuz yeterli model seçildi: keşif ucuz modelle, düzeltme güçlü modelle yapılır.
Fiyatlar fal fiyat listesinden (Kasım 2026); `estimate` maliyet panelini besler.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Model:
    role: str
    endpoint: str
    why: str
    price: str


LLM = Model("llm", "openrouter/router", "Anı kartı, dönem notları, anlatım metni", "~$0.01 / çağrı")
VISION = Model(
    "vision",
    "openrouter/router/vision",
    "Temizlenmiş fotoğraf ve video karelerini okur",
    "~$0.01 / çağrı",
)
STT = Model(
    "stt", "fal-ai/wizper", "Ses kaydını Türkçe yazıya döker (onay gerekir)", "$0.00111 / sn işlem"
)
DRAFT = Model(
    "draft",
    "google/nano-banana-2.1",
    "Ekonomik ana görsel üretimi (taslak turu)",
    "~$0.04 / görsel",
)
REFINE = Model(
    "refine",
    "google/nano-banana-2.1/edit",
    "Seçilen görseli kompozisyonu bozmadan sözlü geri bildirimle düzeltir",
    "~$0.04 / görsel",
)
# Kıyas (#8, docs/fal-models.md): Turbo, H3 Max ile aynı kalitede, yarı fiyatına ve daha hızlı.
VIDEO = Model(
    "video",
    "minimax/h3-max-turbo/image-to-video",
    "Seçilen kareyi yavaş, rüya gibi kısa bir videoya çevirir",
    "$0.01875 / sn",
)
AMBIENT = Model(
    "ambient",
    "fal-ai/mmaudio-v2",
    "Videoya uygun ortam sesi (dalga, martı, kalabalık)",
    "$0.001 / sn",
)
AMBIENT_AUDIO = Model(
    "ambient_audio",
    "elevenlabs/sound-effects/v3",
    "Anı anlatımından görsel olmadan döngüsel ortam sesi üretir (ElevenLabs SFX v3)",
    "$0.002 / sn",
)
MUSIC = Model(
    "music", "fal-ai/minimax-music/v2.6", "Döneme uygun enstrümantal müzik", "$0.15 / parça"
)
MUSIC_FALLBACK = Model(
    "music_fallback",
    "fal-ai/stable-audio-25/text-to-audio",
    "Müzik modeli kesintideyse yedek",
    "$0.20 / parça",
)
TTS = Model(
    "tts", "fal-ai/minimax/speech-2.8-turbo", "Sakin Türkçe anlatıcı sesi", "$0.06 / 1000 karakter"
)

ALL = [LLM, VISION, STT, DRAFT, REFINE, VIDEO, AMBIENT, AMBIENT_AUDIO, MUSIC, MUSIC_FALLBACK, TTS]


@dataclass(frozen=True)
class Candidate:
    """Model kıyası (#8) için text-to-image adayı. `size` girdinin boyut alanını ve değerini verir."""

    model: Model
    size: tuple[str, str]
    cost: float  # görsel başına tahmini $


IMAGE_CANDIDATES = [
    Candidate(DRAFT, ("image_size", "landscape_16_9"), 0.005),
    Candidate(
        Model("t2i", "google/nano-banana-2.1", "Fal Agent önerisi: ekonomik ana görsel", "~$0.04"),
        ("aspect_ratio", "16:9"),
        0.04,
    ),
    Candidate(
        Model("t2i", "fal-ai/nano-banana-pro", "Fal Agent önerisi: ana görsel", "$0.15 / görsel"),
        ("aspect_ratio", "16:9"),
        0.15,
    ),
    Candidate(
        Model("t2i", "krea/v2/large/text-to-image", "Fal Agent önerisi: sanatsal ton", "?"),
        ("aspect_ratio", "16:9"),
        0.03,
    ),
    Candidate(
        Model("t2i", "fal-ai/krea-2/turbo", "Krea 2'nin hızlı açık sürümü", "$0.008 / MP"),
        ("image_size", "landscape_16_9"),
        0.008,
    ),
    Candidate(
        Model(
            "t2i", "bytedance/seedream/v5/flash/text-to-image", "Hızlı ve ucuz", "$0.027 / görsel"
        ),
        ("image_size", "landscape_16_9"),
        0.027,
    ),
]

VIDEO_SECONDS = 6
STORY_CLIP_SECONDS = 10


def estimate(role: str, **kw: float) -> float:
    match role:
        case "llm" | "vision":
            return 0.01
        case "stt":
            return 0.00111 * kw.get("seconds", 30)
        case "draft":
            return 0.04 * kw.get("count", 1)
        case "refine":
            return 0.04 * kw.get("count", 1)
        case "video":
            return 0.01875 * (kw.get("seconds", VIDEO_SECONDS) + 0.6)
        case "ambient":
            return 0.001 * (VIDEO_SECONDS + 1)
        case "ambient_audio":
            return 0.002 * kw.get("seconds", 15)
        case "music":
            return 0.15
        case "music_fallback":
            return 0.2
        case "tts":
            return 0.06 * kw.get("chars", 200) / 1000
    return 0.0


# ---------- #8 kıyas adayları: düzeltme, video, ses ----------
# Her aday: (Model, sabit girdi alanları, tahmini $ maliyet). Değişken alanları script ekler.

EDIT_CANDIDATES = [
    (REFINE, {"aspect_ratio": "16:9", "output_format": "jpeg"}, 0.04),
    (
        Model("edit", "fal-ai/flux-2/edit", "FLUX.2 edit", "$0.012 / MP"),
        {"image_size": "landscape_16_9", "output_format": "jpeg"},
        0.02,
    ),
    (
        Model(
            "edit", "bytedance/seedream/v5/flash/edit", "Seedream 5 Flash edit", "$0.027 / görsel"
        ),
        {"image_size": "auto_1K"},
        0.027,
    ),
]

VIDEO_CANDIDATES = [
    (VIDEO, {"resolution": "768P", "prompt_expansion_mode": "disabled"}, 0.01875 * 6.6),
    (
        Model(
            "video", "minimax/h3-max/image-to-video", "H3 Max (Fal Agent önerisi)", "$0.0375 / sn"
        ),
        {"resolution": "768P", "prompt_expansion_mode": "disabled"},
        0.0375 * 6.6,
    ),
    (
        Model("video", "fal-ai/ltx-2.3/image-to-video/fast", "LTX 2.3 Fast", "$0.06 / sn"),
        {"resolution": "1080p", "generate_audio": False},
        0.06 * 6,
    ),
]

AMBIENT_CANDIDATES = [
    (
        Model("ambient", "fal-ai/mmaudio-v2/text-to-audio", "MMAudio metinden ses", "$0.001 / sn"),
        {"duration": 8},
        0.008,
    ),
    (
        Model(
            "ambient",
            "fal-ai/stable-audio-3/small/sfx/text-to-audio",
            "Stable Audio 3 SFX",
            "$0.02",
        ),
        {"duration": 8},
        0.021,
    ),
]

MUSIC_CANDIDATES = [
    (MUSIC, {"is_instrumental": True}, 0.15),
    (MUSIC_FALLBACK, {"seconds_total": 30}, 0.2),
    (
        Model("music", "fal-ai/elevenlabs/music", "ElevenLabs Music", "$0.60 / dk"),
        {"force_instrumental": True, "music_length_ms": 30000},
        0.3,
    ),
]

TTS_CANDIDATES = [
    (TTS, {}, 0.01),
    (
        Model(
            "tts", "fal-ai/minimax/speech-2.8-hd", "MiniMax Speech 2.8 HD", "$0.10 / 1000 karakter"
        ),
        {},
        0.02,
    ),
]

STT_CANDIDATES = [
    (STT, {"language": "tr", "task": "transcribe"}, 0.02),
    (
        Model(
            "stt",
            "fal-ai/elevenlabs/speech-to-text/scribe-v2",
            "ElevenLabs Scribe v2",
            "$0.008 / dk",
        ),
        {"language_code": "tur", "diarize": False, "tag_audio_events": False},
        0.01,
    ),
]
