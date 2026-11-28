"""Uzun görüşmeyi yerelde zaman dilimlerine ayırır ve maskelenmiş özetleri gruplar."""

import wave
from pathlib import Path

import numpy as np
from pydantic import BaseModel, Field

from app.pipeline.llm import ask, parse_json
from app.privacy.text import assert_clean, redact
from app.schemas.models import InterviewCandidate, InterviewSegment, Person


def split_audio(source: Path):
    with wave.open(str(source), "rb") as stream:
        rate = stream.getframerate()
        total = stream.getnframes()
        if total > rate * 60 * 60:
            raise ValueError("En fazla 60 dakikalık görüşme seçin.")
        if total <= rate * 45:
            yield 0.0, total / rate, source
            return
        start = 0
        while start < total:
            stream.setpos(start)
            raw = stream.readframes(35 * rate)
            samples = np.frombuffer(raw, dtype="<i2")
            size = len(samples)
            if start + size < total:
                window = rate // 4
                offsets = range(rate * 25, size - window + 1, window)
                size = min(
                    offsets,
                    key=lambda p: (
                        np.abs(samples[p : p + window].astype(float)).mean(),
                        abs(p - 30 * rate),
                    ),
                )
            part = source.with_name(f"parca_{start}.wav")
            with wave.open(str(part), "wb") as output:
                output.setparams(stream.getparams())
                output.writeframes(raw[: size * 2])
            yield start / rate, (start + size) / rate, part
            start += size


class Group(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    summary: str = Field(min_length=1, max_length=800)
    segments: list[int] = Field(min_length=1)
    contradictions: list[str] = Field(default_factory=list)


async def candidates(mid: str, segments: list[InterviewSegment], person: Person | None):
    summaries = []
    for start in range(0, len(segments), 8):
        batch = segments[start : start + 8]
        prompt = "\n".join(f"{start + i}: {s.text}" for i, s in enumerate(batch))
        result = await ask(
            mid,
            redact(prompt, person).text,
            "Her konuyu kısa Türkçe özetle. Kaynak parça numaralarını ve çelişen ayrıntıları koru. Soruları olay gibi yazma.",
            "Görüşme bölümü özeti",
            person,
        )
        summaries.append(redact(result[:3000], person).text)
    answer = await ask(
        mid,
        redact("\n".join(summaries), person).text,
        'Aynı olayı birleştir. Ayrı olayları ayrı kart adayı yap. JSON: {"cards":[{"title":"başlık","summary":"özet","segments":[0],"contradictions":["çelişen ayrıntı"]}]}. Kaynak numarası uydurma.',
        "Görüşmeden anı adayları",
        person,
    )
    result = []
    for entry in parse_json(answer)["cards"]:
        group = Group.model_validate(entry)
        # Model bazen olmayan parça numarası uyduruyor; geçersizleri at, hiç kalmazsa adayı atla
        group.segments = sorted({i for i in group.segments if 0 <= i < len(segments)})
        if not group.segments:
            continue
        for value in [group.title, group.summary, *group.contradictions]:
            assert_clean(value, person)
        result.append(InterviewCandidate(**group.model_dump()))
    return result
