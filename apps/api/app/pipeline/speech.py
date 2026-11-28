"""Anı kartı ve film için aynı Türkçe anlatıcıyı kullanır."""

import asyncio
from hashlib import sha256
from weakref import WeakValueDictionary

from app.core import objectstore, store
from app.integrations.fal import client
from app.integrations.fal.registry import TTS, estimate
from app.privacy.text import redact
from app.schemas.models import Person, VoiceClip

_locks: WeakValueDictionary[tuple[str, str], asyncio.Lock] = WeakValueDictionary()


async def synthesize(memory_id: str, text: str, person: Person, purpose: str) -> VoiceClip:
    prompt = redact(text.strip(), person).text
    if not prompt:
        raise ValueError("Seslendirilecek metin boş")
    args = {
        "prompt": prompt,
        "output_format": "url",
        "language_boost": "Turkish",
        "voice_setting": {"voice_id": "Calm_Woman", "speed": 0.9, "emotion": "neutral"},
    }
    key = sha256(store.dump([TTS.endpoint, args]).encode()).hexdigest()
    # Aynı metin kart ve filmden eşzamanlı istense de tek üretim yapılır.
    async with _locks.setdefault((memory_id, key), asyncio.Lock()):
        memory = store.get_memory(memory_id)
        if memory is None:
            raise KeyError(memory_id)
        cached = memory.speech_clips.get(key)
        if cached:
            try:
                cached_path = await objectstore.ensure_local(cached.url)
                if cached_path.is_file() and cached_path.stat().st_size > 0:
                    return cached
            except FileNotFoundError:
                pass

        result = await client.call(
            memory_id, TTS, args, purpose, estimate("tts", chars=len(prompt)), person
        )
        url = await client.persist(result["audio"]["url"], memory_id, f"ses_{store.new_id()}")
        local_path = await objectstore.ensure_local(url)
        if not local_path.stat().st_size:
            raise ValueError("Ses dosyası boş")
        clip = VoiceClip(url=url, duration_ms=result.get("duration_ms") or 0)
        async with store.mutate(memory_id) as current:
            current.speech_clips[key] = clip
        return clip
