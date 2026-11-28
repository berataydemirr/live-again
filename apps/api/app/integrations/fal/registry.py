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
    "fal-ai/flux-2/flash",
    "4 hızlı taslak: hangi yön tutuyor, ucuza görülür",
    "$0.005 / MP",
)
REFINE = Model(
    "refine",
    "google/nano-banana-2.1/edit",
    "Seçilen taslağı kompozisyonu bozmadan sözlü geri bildirimle düzeltir",
    "~$0.04 / görsel",
)
VIDEO = Model(
    "video",
    "minimax/h3-max-turbo/image-to-video",
    "Seçilen kareyi yavaş, rüya gibi bir plana çevirir",
    "$0.01875 / sn",
)
AMBIENT = Model(
    "ambient",
    "fal-ai/mmaudio-v2",
    "Videoya uygun ortam sesi (dalga, martı, kalabalık)",
    "$0.001 / sn",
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

ALL = [LLM, VISION, STT, DRAFT, REFINE, VIDEO, AMBIENT, MUSIC, MUSIC_FALLBACK, TTS]

VIDEO_SECONDS = 6
DRAFT_MP = 1.0


def estimate(role: str, **kw: float) -> float:
    match role:
        case "llm" | "vision":
            return 0.01
        case "stt":
            return 0.00111 * kw.get("seconds", 30)
        case "draft":
            return 0.005 * DRAFT_MP * kw.get("count", 1)
        case "refine":
            return 0.04
        case "video":
            return 0.01875 * (VIDEO_SECONDS + 0.6)
        case "ambient":
            return 0.001 * (VIDEO_SECONDS + 1)
        case "music":
            return 0.15
        case "music_fallback":
            return 0.2
        case "tts":
            return 0.06 * kw.get("chars", 200) / 1000
    return 0.0
