"""Ortama dayalı ses manzaraları: ağaçta mirasla taşınır, akustik fark yoksa yeniden üretilmez."""

from __future__ import annotations

import asyncio
import hashlib
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import imageio_ffmpeg

from app.core import ffmpeg_limits, objectstore, store
from app.integrations.fal import client
from app.integrations.fal.registry import AMBIENT_AUDIO, estimate
from app.pipeline import era
from app.pipeline.llm import ask, parse_json
from app.privacy.text import assert_clean, redact
from app.schemas.models import AmbientSound, MemoryCard, Person

AMBIENT_SYSTEM = (
    "Anı canlandırma sahneleri için gerçekçi ortam ses efektleri tasarımcısısın. Verilen Türkçe "
    "anlatım veya mekân/dönem bağlamından ElevenLabs Sound Effects v3 modeli için somut, gerçekçi "
    "bir dış/iç mekan alan kaydı (field recording) tarifi çıkarırsın. Kişi seslerden hiç bahsetmemiş "
    "olsa bile yer, mevsim, hava durumu ve zamandan yola çıkarak ortama uygun sakin ortam seslerini "
    "üret (ör. sahil -> hafif dalgalar ve martılar; ev/soba -> hafif soba çıtırtısı ve sakin oda "
    "sesi; meydan -> geçen otobüsler ve uzak adımlar). Soyut kelimeler ('underwater', 'dreamy hum') "
    "kullanma. İnsan sesi veya kalabalık varsa mutlaka 'unintelligible distant crowd chatter and "
    "murmuring voices in the background' yaz ve sonuna 'No music, no clear speech.' ekle. "
    "400 karakteri aşma. Sadece geçerli JSON döndür."
)

_CROWD_WORDS = ("kalabalık", "insan", "bağırtı", "konuşma", "uğultu", "çarşı", "meydan")

_ARCHETYPES: list[tuple[str, tuple[str, ...], str, str, bool]] = [
    (
        "coastal",
        ("sahil", "kordon", "iskele", "deniz", "boğaz", "vapur", "plaj", "liman", "kıyı"),
        "gentle sea waves lapping against a stone pier, occasional distant seagulls, light coastal breeze",
        "hafif deniz dalgaları, uzak martı sesleri ve kıyı esintisi",
        False,
    ),
    (
        "urban_square",
        ("kızılay", "taksim", "meydan", "cadde", "bulvar", "otobüs", "taksi", "trafik", "tramvay"),
        "rumbling vintage city buses passing, occasional brief distant horns, footsteps on pavement, "
        "unintelligible distant crowd chatter and murmuring voices in background",
        "geçen şehir otobüsleri, uzak kornalar ve anlaşılmaz kalabalık uğultusu",
        True,
    ),
    (
        "indoor_home",
        ("ev", "oda", "mutfak", "salon", "soba", "pencere", "masa", "kahvaltı"),
        "quiet warm indoor room tone, subtle distant outdoor ambience through a window",
        "sakin ev içi ortamı ve pencereden gelen hafif dış sesler",
        False,
    ),
    (
        "balcony_garden",
        ("balkon", "bahçe", "avlu", "köy", "tarla", "park", "orman", "ağaç", "piknik"),
        "soft rustling leaves and light outdoor breeze",
        "hafif yaprak hışırtısı ve açık hava esintisi",
        False,
    ),
    (
        "bazaar_teahouse",
        ("çarşı", "pazar", "kahvehane", "dükkan", "fırın", "simit", "lokanta"),
        "soft tea glass clinks, faint footsteps, unintelligible distant crowd murmur in background",
        "hafif çay bardağı sesleri ve anlaşılmaz uzak kalabalık uğultusu",
        True,
    ),
]

_AUDIO_DELTA_RE = re.compile(
    r"\b(?:"
    r"içeri\w*|dışarı\w*|ev\w*|oda\w*|mutfa[kğ]\w*|balkon\w*|bahçe\w*|deniz\w*|sahil\w*|"
    r"kordon\w*|iskele\w*|park\w*|orman\w*|köy\w*|çarşı\w*|pazar\w*|kahvehane\w*|istasyon\w*|"
    r"vapur\w*|meydan\w*|sokak\w*|sokağ\w*|cadde\w*|"
    r"yağmur\w*|çisel\w*|fırtına\w*|rüzgar\w*|gök\s*gürültü\w*|kar\w*|gece\w*|akşam\w*|"
    r"sabah\w*|alacakaranlık\w*|gün\s*batım\w*|"
    r"ses\w*|sessiz\w*|sakin\w*|gürültü\w*|kalabalık\w*|korna\w*|dalga\w*|martı\w*|kuş\w*|"
    r"radyo\w*|ezan\w*|çan\w*|bağırtı\w*|trafik\w*|motor\w*|tren\w*|köpek\w*|soba\w*"
    r")\b",
    re.I,
)


@dataclass(frozen=True)
class AmbientPlan:
    ambient_en: str
    ambient_tr: str
    layers: list[str]
    muffled_crowd: bool


def _norm_tr(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower()


def _has_any_word(low: str, stems: tuple[str, ...], exact: tuple[str, ...] = ()) -> bool:
    """Kelime sınırında kök ya da tam Türkçe kelime eşler; kelime ortasında yanlış eşleşme yapmaz."""
    if stems and re.search(rf"\b(?:{'|'.join(re.escape(w) for w in stems)})", low):
        return True
    if exact and re.search(rf"\b(?:{'|'.join(re.escape(w) for w in exact)})\b", low):
        return True
    return False


def audio_changed(edit_text: str) -> bool:
    """Maliyetsiz akustik fark kapısı: düzeltme yeri, havayı/zamanı ya da sesi değiştiriyorsa True."""
    if not edit_text:
        return False
    return bool(_AUDIO_DELTA_RE.search(_norm_tr(edit_text)))


def infer_setting_archetype(
    text: str, card: MemoryCard | None
) -> tuple[str, list[str], list[str], bool]:
    """Ses ipucu olmasa da akustik ortam türünü ve hava/zaman niteliklerini çıkarır."""
    combined = " ".join(
        bit
        for bit in (
            text,
            card.place if card else "",
            card.scene if card else "",
            card.season if card else "",
            card.time_of_day if card else "",
            card.sensory.weather if card else "",
            card.sensory.sounds if card else "",
            " ".join(card.objects) if card else "",
        )
        if bit
    )
    low = _norm_tr(combined)

    matched_name = "general"
    layers_en: list[str] = []
    layers_tr: list[str] = []
    muffled_crowd = False

    for name, markers, en_desc, tr_desc, has_crowd in _ARCHETYPES:
        if name == "indoor_home":
            matched = _has_any_word(
                low,
                ("mutfa", "salon", "soba", "pencere", "masa", "kahvaltı"),
                exact=("ev", "evde", "evimiz", "evden", "eve", "oda", "odada", "odam", "odası"),
            )
        else:
            matched = _has_any_word(low, markers)
        if matched:
            matched_name = name
            layers_en.append(en_desc)
            layers_tr.append(tr_desc)
            muffled_crowd = muffled_crowd or has_crowd
            break

    # Weather / season / time-of-day modifiers.
    if _has_any_word(low, ("yağmur", "çisel", "rain", "drizzle")):
        layers_en.append("gentle rain falling on pavement and rooftops")
        layers_tr.append("hafif yağmur sesi")
    elif _has_any_word(low, ("soba", "odun", "fire")) and matched_name == "indoor_home":
        layers_en.append("soft wood-stove crackle")
        layers_tr.append("hafif soba çıtırtısı")

    if _has_any_word(
        low, ("soğuk", "cold", "winter"), exact=("kış", "kışın", "kışı", "kar", "karlı")
    ):
        layers_en.append("light winter breeze")
        layers_tr.append("hafif kış rüzgarı")
    elif _has_any_word(low, ("rüzgar", "imbat", "wind")) and matched_name not in (
        "coastal",
        "balcony_garden",
    ):
        layers_en.append("light breeze")
        layers_tr.append("hafif rüzgar esintisi")

    if _has_any_word(low, ("gece", "akşam", "alacakaranlık", "evening", "night", "dusk")):
        if matched_name in ("balcony_garden", "general") and not _has_any_word(
            low, (), exact=("kış", "kışın", "kışı")
        ):
            layers_en.append("soft evening crickets in the distance")
            layers_tr.append("uzaktan akşam ağustosböceği/cırcır sesi")
        else:
            layers_en.append("quiet evening atmosphere")
            layers_tr.append("sakin akşam atmosferi")
    elif _has_any_word(low, ("sabah", "morning")) and matched_name in (
        "balcony_garden",
        "coastal",
        "indoor_home",
    ):
        layers_en.append("soft distant morning birdsong")
        layers_tr.append("uzaktan sabah kuş sesleri")

    if _has_any_word(low, _CROWD_WORDS) and not muffled_crowd:
        muffled_crowd = True
        layers_en.append("unintelligible distant crowd chatter and murmuring voices in background")
        layers_tr.append("anlaşılmaz, uzak kalabalık uğultusu")

    if not layers_en:
        layers_en.append("quiet outdoor neighborhood ambience with light breeze")
        layers_tr.append("sakin ortam sesi ve hafif esinti")

    return matched_name, layers_en, layers_tr, muffled_crowd


def compute_sound_signature(card: MemoryCard | None, extra_text: str = "") -> str:
    """Ağaç önbelleğinde tekrarı önlemek için kararlı, normalize akustik imza hesaplar."""
    place = era.sanitize_place(card.place) if card else ""
    archetype, layers_en, _, muffled_crowd = infer_setting_archetype(extra_text, card)
    delta_tokens = sorted({m.group(0) for m in _AUDIO_DELTA_RE.finditer(_norm_tr(extra_text))})
    raw_key = "|".join(
        [
            _norm_tr(place),
            archetype,
            _norm_tr(card.season if card else ""),
            _norm_tr(card.time_of_day if card else ""),
            _norm_tr(card.sensory.weather if card else ""),
            "crowd" if muffled_crowd else "quiet",
            ",".join(layers_en),
            ",".join(delta_tokens),
        ]
    )
    return hashlib.sha1(raw_key.encode("utf-8")).hexdigest()[:12]


def _fallback_ambient_plan(text: str, card: MemoryCard | None = None) -> AmbientPlan:
    """Türkçe anahtar kelime ve ortamdan somut saha kaydı istemi üreten deterministik eşleyici."""
    _, layers_en, layers_tr, muffled_crowd = infer_setting_archetype(text, card)
    prompt_en = (
        "Realistic outdoor field recording: "
        + ", ".join(layers_en)
        + ". No music, no clear speech."
    )
    desc_tr = ", ".join(layers_tr).capitalize() + "."
    return AmbientPlan(
        ambient_en=prompt_en[:450],
        ambient_tr=desc_tr,
        layers=layers_tr,
        muffled_crowd=muffled_crowd,
    )


async def plan_ambient(
    memory_id: str,
    narration: str,
    card: MemoryCard | None,
    person: Person | None,
) -> AmbientPlan:
    """Anlatı ve ortamdan somut, ürkütmeyen bir saha kaydı istemi çıkarır."""
    redacted = redact(narration, person).text
    assert_clean(redacted, person)
    archetype, layers_en, _, inferred_crowd = infer_setting_archetype(redacted, card)

    ctx_bits: list[str] = [f"Ortam arketipi: {archetype} ({', '.join(layers_en)})"]
    if card:
        if card.place:
            ctx_bits.append(f"Yer: {era.sanitize_place(card.place)}")
        if card.era_label or card.era_year:
            ctx_bits.append(f"Dönem: {card.era_label or card.era_year}")
        if card.season or card.time_of_day:
            ctx_bits.append(f"Zaman/mevsim: {card.season} {card.time_of_day}".strip())
        if card.sensory.weather:
            ctx_bits.append(f"Hava: {card.sensory.weather}")
        if card.sensory.sounds:
            ctx_bits.append(f"Ses ipuçları: {redact(card.sensory.sounds, person).text}")
    ctx = "\n".join(ctx_bits)

    prompt = (
        f"{ctx}\n\n"
        f"Anlatım:\n{redacted}\n\n"
        'Şema: {"ambient_en": "İngilizce somut alan kaydı ses efekti tarifi (en fazla 400 karakter, '
        'gerçekçi sesler, müzik ve net konuşma yok)", "ambient_tr": "Türkçe kısa ses açıklaması", '
        '"layers": ["kısa Türkçe ses katmanı"], "muffled_crowd": true/false}'
    )

    try:
        out = await ask(memory_id, prompt, AMBIENT_SYSTEM, "Ortam sesi planı", person, 0.3)
        data = parse_json(out)
        ambient_en = str(data.get("ambient_en", "")).strip()
        ambient_tr = str(data.get("ambient_tr", "")).strip()
        layers = [str(x).strip() for x in data.get("layers", []) if str(x).strip()][:5]
        muffled_crowd = bool(data.get("muffled_crowd", False)) or inferred_crowd
        if ambient_en:
            if (
                muffled_crowd
                and "unintelligible" not in ambient_en.lower()
                and "crowd" not in ambient_en.lower()
            ):
                ambient_en = f"{ambient_en.rstrip('.')}, unintelligible distant crowd chatter."
            if "no clear speech" not in ambient_en.lower():
                ambient_en = f"{ambient_en.rstrip('.')}. No music, no clear speech."
            assert_clean(ambient_en, person)
            return AmbientPlan(
                ambient_en=ambient_en[:450],
                ambient_tr=ambient_tr or "Anı ortamına uygun gerçekçi arka plan sesi.",
                layers=layers or ["ortam sesi"],
                muffled_crowd=muffled_crowd,
            )
    except Exception:
        pass

    return _fallback_ambient_plan(redacted, card)


def apply_dream_eq(
    src: Path,
    dst: Path,
    muffled: bool = True,
    duration_sec: float = 15.0,
) -> None:
    """Orta/tiz netliği ezmeden yumuşak sıcak EQ ve yumuşak giriş/çıkış uygular."""
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    if muffled:
        fade_out_start = max(0.5, duration_sec - 1.5)
        af = (
            f"highpass=f=60,treble=g=-4:f=4000,volume=0.92,"
            f"afade=t=in:st=0:d=1.2,afade=t=out:st={fade_out_start:.2f}:d=1.5"
        )
    else:
        fade_out_start = max(0.5, duration_sec - 1.0)
        af = f"highpass=f=50,afade=t=in:st=0:d=0.8,afade=t=out:st={fade_out_start:.2f}:d=1.0"
    subprocess.run(
        [
            exe,
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(src),
            "-vn",
            "-map_metadata",
            "-1",
            "-af",
            af,
            "-c:a",
            "libmp3lame",
            "-b:a",
            "128k",
            *ffmpeg_limits.THREADS,
            str(dst),
        ],
        check=True,
    )


async def generate_ambient(
    memory_id: str,
    person: Person | None,
    narration: str | None = None,
    duration: int = 15,
    muffled: bool = True,
    sound_signature: str = "",
) -> AmbientSound:
    """ElevenLabs SFX v3 ile görselden bağımsız, döngülü ortam sesi üretir."""
    m = store.get_memory(memory_id)
    if m is None:
        raise ValueError("Anı bulunamadı")

    source_text = (narration or "").strip()
    if not source_text:
        source_text = "\n".join(i.redacted_text for i in m.inputs if i.redacted_text).strip()
    if not source_text and m.card:
        source_text = (
            f"{m.card.place} {m.card.season} {m.card.time_of_day} "
            f"{m.card.sensory.weather} {m.card.scene} {m.card.sensory.sounds}"
        ).strip()
    if not source_text:
        raise ValueError("Ortam sesi için önce anlatım veya girdi ekleyin")

    sig = sound_signature or compute_sound_signature(m.card, source_text)
    plan = await plan_ambient(memory_id, source_text, m.card, person)
    safe_prompt = redact(plan.ambient_en, person).text[:450]
    res = await client.call(
        memory_id,
        AMBIENT_AUDIO,
        {
            "text": safe_prompt,
            "duration_seconds": float(duration),
            "loop": True,
            "prompt_influence": 0.55,
            "output_format": "mp3_44100_128",
        },
        "Anı ortam sesi (görselsiz)",
        estimate("ambient_audio", seconds=duration),
        person,
    )
    audio_url = res["audio"]["url"]
    aid = store.new_id()
    raw_local = await client.persist(audio_url, memory_id, f"ortam_{aid}_ham", "ortam ham sesi")
    raw_path = await objectstore.ensure_local(raw_local)
    out_path = raw_path.with_name(f"ortam_{aid}.mp3")
    await asyncio.to_thread(apply_dream_eq, raw_path, out_path, muffled, float(duration))
    final_url = await objectstore.upload(out_path, memory_id, "ortam sesi") or store.media_url(
        out_path
    )

    sound = AmbientSound(
        id=aid,
        url=final_url,
        raw_url=raw_local,
        remote_url=audio_url,
        prompt=plan.ambient_en,
        description_tr=plan.ambient_tr,
        layers=plan.layers,
        duration_sec=duration,
        model=AMBIENT_AUDIO.endpoint,
        sound_signature=sig,
    )
    async with store.mutate(memory_id) as mm:
        mm.ambient_sounds.append(sound)
    return sound


async def ensure_ambient_for_scene(
    memory_id: str,
    card: MemoryCard,
    person: Person | None,
    extra_text: str = "",
    duration: int = 15,
    muffled: bool = True,
) -> AmbientSound | None:
    """Sahnenin akustik imzasına uyan önbellekteki ortam sesini döner, yoksa üretir."""
    m = store.get_memory(memory_id)
    if m is None:
        return None
    sig = compute_sound_signature(card, extra_text)
    cached = next((s for s in m.ambient_sounds if s.sound_signature == sig), None)
    if cached is not None:
        return cached

    narration_ctx = (
        f"{card.place} {card.era_label or card.era_year} {card.season} {card.time_of_day} "
        f"{card.sensory.weather} {card.scene} {card.sensory.sounds} {extra_text}"
    ).strip()
    return await generate_ambient(
        memory_id,
        person,
        narration=narration_ctx,
        duration=duration,
        muffled=muffled,
        sound_signature=sig,
    )
