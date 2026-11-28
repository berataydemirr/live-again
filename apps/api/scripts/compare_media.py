"""Model kıyası (#8), görsel dışı roller: düzeltme, video, ses. Bir de önceki kıyası yeniden sıralama.

Kullanım (apps/api içinde):
    uv run python -m scripts.compare_media edit  --scenario taksim
    uv run python -m scripts.compare_media video --scenario vapur
    uv run python -m scripts.compare_media audio --scenario vapur
    uv run python -m scripts.compare_media rank  --from data/runs/<koşu>-kiyas/results.json

Ölçüler:
- edit:  yan yana sıralama (isteğe uyma + gerisini koruma), girdiye benzerlik, yüz netliği
- video: titreşim, hareket miktarı, son karenin girdiden sapması, yüz netliği, orta karelerin sıralaması
- audio: ortam sesi ve müzik dinlemek için rapora gömülür; anlatıcı sesi STT ile geri yazılıp
         kelime hata oranı (WER) ölçülür, aynı ses iki STT modeliyle de kıyaslanır
"""

import argparse
import asyncio
import html
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

EDIT_FEEDBACK = "Annemin elinde kırmızı bir şemsiye olsun, tramvay yeşil olsun, kalabalık azalsın."


async def setup(scenario: str) -> tuple[Any, ...]:
    from app.core import store
    from app.pipeline import ingest, memory
    from app.schemas.models import Memory, Person, PersonIn
    from scripts.scenarios import load_scenarios

    s = load_scenarios(scenario)[0]
    person = store.save_person(Person(id=store.new_id(), **PersonIn(**s["person"]).model_dump()))
    m = store.save_memory(Memory(id=store.new_id(), person_id=person.id, created_at=store.now()))
    for inp in s["inputs"]:
        await ingest.add_text(m.id, inp["text"], person)
    card = await memory.build_card(m.id, person)
    res = await memory.research(m.id, person)
    return s, m.id, person, card, res


async def base_image(mid: str, person: Any, card: Any, res: Any, given: str | None) -> Path:
    """Kıyasların ortak girdisi: verilmişse o görsel, yoksa Nano Banana 2.1 ile üretilip filtrelenmiş kare."""
    from app.core import store
    from app.integrations.fal import client
    from app.integrations.fal.registry import IMAGE_CANDIDATES
    from app.pipeline import dream, prompts

    if given:
        return Path(given)
    nb = next(c for c in IMAGE_CANDIDATES if c.model.endpoint == "google/nano-banana-2.1")
    out = await client.call(
        mid,
        nb.model,
        {"prompt": prompts.image_prompt(card, 0, "ruya", res), nb.size[0]: nb.size[1]},
        "Kıyas için temel kare",
        nb.cost,
        person,
    )
    raw = store.media_path(await client.persist(out["images"][0]["url"], mid, "temel"))
    filt = raw.with_name("temel_r.jpg")
    dream.apply(raw, filt, "ruya")
    return filt


async def timed(mid: str, model: Any, args: dict, cost: float, person: Any) -> tuple[dict, float]:
    from app.integrations.fal import client

    t0 = time.time()
    out = await client.call(mid, model, args, f"Kıyas: {model.endpoint}", cost, person)
    return out, round(time.time() - t0, 1)


# ---------------------------------------------------------------- düzeltme


async def run_edit(a: argparse.Namespace) -> dict[str, Any]:
    from app.core import store
    from app.integrations.fal import client
    from app.integrations.fal.registry import EDIT_CANDIDATES
    from app.pipeline import prompts, quality
    from app.privacy.text import redact

    s, mid, person, card, res = await setup(a.scenario)
    base = await base_image(mid, person, card, res, a.image)
    url = await client.upload(base)
    fb = redact(a.feedback, person).text
    prompt = prompts.refine_prompt(fb, "ruya", card.era_year)

    async def one(i: int, c: tuple) -> dict[str, Any]:
        model, fixed, cost = c
        row: dict[str, Any] = {"endpoint": model.endpoint, "cost": cost}
        try:
            out, sec = await timed(
                mid, model, {"prompt": prompt, "image_urls": [url], **fixed}, cost, person
            )
            p = store.media_path(await client.persist(out["images"][0]["url"], mid, f"e{i}"))
            row.update(
                seconds=sec,
                image=str(p.resolve()),
                similarity=quality.similarity(base, p),
                faces=quality.face_sharpness(p),
            )
        except Exception as e:
            row["error"] = str(e)[:300]
        return row

    rows = await asyncio.gather(*[one(i, c) for i, c in enumerate(EDIT_CANDIDATES)])
    ok = [r for r in rows if "image" in r]
    rank = await quality.rank_images(
        mid,
        [base] + [Path(r["image"]) for r in ok],
        f"1 numaralı görsel orijinal. Diğerleri bu istekle düzenlendi: «{a.feedback}»",
        "İsteğin ne kadar uygulandığı; istenmeyen yerlerin (kompozisyon, mekân, kişiler, rüyamsı stil) "
        "korunması. 1 numarayı sıralamaya katma.",
        person,
    )
    return {
        "kind": "edit",
        "scenario": s["id"],
        "base": str(base.resolve()),
        "feedback": a.feedback,
        "rows": rows,
        "rank": rank,
        "rank_labels": ["orijinal"] + [r["endpoint"] for r in ok],
        "memory_id": mid,
    }


# ---------------------------------------------------------------- video


async def run_video(a: argparse.Namespace) -> dict[str, Any]:
    from app.core import store
    from app.integrations.fal import client
    from app.integrations.fal.registry import VIDEO_CANDIDATES
    from app.pipeline import prompts, quality

    s, mid, person, card, res = await setup(a.scenario)
    base = await base_image(mid, person, card, res, a.image)
    url = await client.upload(base)
    prompt = prompts.motion_prompt(card, 0)

    async def one(i: int, c: tuple) -> dict[str, Any]:
        model, fixed, cost = c
        row: dict[str, Any] = {"endpoint": model.endpoint, "cost": round(cost, 3)}
        try:
            args = {"prompt": prompt, "image_url": url, "duration": 6, **fixed}
            out, sec = await timed(mid, model, args, cost, person)
            p = store.media_path(await client.persist(out["video"]["url"], mid, f"v{i}"))
            row.update(seconds=sec, video=str(p.resolve()), **quality.frame_stats(p, base))
        except Exception as e:
            row["error"] = str(e)[:300]
        return row

    rows = await asyncio.gather(*[one(i, c) for i, c in enumerate(VIDEO_CANDIDATES)])
    ok = [r for r in rows if "mid_frame" in r]
    rank = await quality.rank_images(
        mid,
        [Path(r["mid_frame"]) for r in ok],
        f"Aynı kareden üretilmiş videoların orta kareleri. Sahne: {card.scene}",
        "Kaynak kareye sadakat, bozulma/deformasyon olmaması, rüyamsı yumuşaklığın korunması, "
        "yüzlerin net ve tanınabilir olmaması.",
        person,
    )
    return {
        "kind": "video",
        "scenario": s["id"],
        "base": str(base.resolve()),
        "rows": rows,
        "rank": rank,
        "rank_labels": [r["endpoint"] for r in ok],
        "memory_id": mid,
    }


# ---------------------------------------------------------------- ses


def wer(ref: str, hyp: str) -> float:
    """Kelime hata oranı (%). Küçük harf, noktalama yok."""

    def norm(t: str) -> list[str]:
        return re.sub(r"[^\w\s]", " ", t.casefold()).split()

    r, h = norm(ref), norm(hyp)
    d = list(range(len(h) + 1))
    for i, rw in enumerate(r, 1):
        prev, d[0] = d[0], i
        for j, hw in enumerate(h, 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (rw != hw))
    return round(100 * d[len(h)] / max(1, len(r)), 1)


async def run_audio(a: argparse.Namespace) -> dict[str, Any]:
    from app.core import store
    from app.integrations.fal import client
    from app.integrations.fal.registry import (
        AMBIENT_CANDIDATES,
        MUSIC_CANDIDATES,
        STT_CANDIDATES,
        TTS_CANDIDATES,
    )
    from app.privacy.text import redact

    s, mid, person, card, _ = await setup(a.scenario)
    sections: dict[str, list[dict[str, Any]]] = {}

    async def gen(tag: str, i: int, c: tuple, args: dict) -> dict[str, Any]:
        model, fixed, cost = c
        row: dict[str, Any] = {"endpoint": model.endpoint, "cost": cost}
        try:
            out, sec = await timed(mid, model, {**args, **fixed}, cost, person)
            p = store.media_path(await client.persist(out["audio"]["url"], mid, f"{tag}{i}"))
            row.update(
                seconds=sec,
                audio=str(p.resolve()),
                audio_url=out["audio"]["url"],
                duration_ms=out.get("duration_ms"),
            )
        except Exception as e:
            row["error"] = str(e)[:300]
        return row

    amb = card.ambient_en or "seagulls, ferry horn, gentle waves, distant chatter"
    mus = (card.music_en or "nostalgic Turkish instrumental") + ", instrumental, gentle, nostalgic"
    narration = redact(card.narration, person).text
    tts_args = {
        "prompt": narration,
        "output_format": "url",
        "language_boost": "Turkish",
        "voice_setting": {"voice_id": "Calm_Woman", "speed": 0.9, "emotion": "neutral"},
    }

    amb_rows, mus_rows, tts_rows = await asyncio.gather(
        asyncio.gather(
            *[gen("a", i, c, {"prompt": amb}) for i, c in enumerate(AMBIENT_CANDIDATES)]
        ),
        asyncio.gather(*[gen("m", i, c, {"prompt": mus}) for i, c in enumerate(MUSIC_CANDIDATES)]),
        asyncio.gather(*[gen("t", i, c, tts_args) for i, c in enumerate(TTS_CANDIDATES)]),
    )
    sections["Ortam sesi"] = list(amb_rows)
    sections["Müzik"] = list(mus_rows)

    # Anlatıcı: her TTS çıktısı her STT modeliyle geri yazılır -> WER (düşük = anlaşılır)
    for t in tts_rows:
        if "audio_url" not in t:
            continue
        t["stt"] = []
        for model, fixed, cost in STT_CANDIDATES:
            try:
                out, sec = await timed(
                    mid, model, {"audio_url": t["audio_url"], **fixed}, cost, person
                )
                text = out.get("text", "")
                t["stt"].append(
                    {
                        "endpoint": model.endpoint,
                        "seconds": sec,
                        "wer": wer(narration, text),
                        "text": text,
                    }
                )
            except Exception as e:
                t["stt"].append({"endpoint": model.endpoint, "error": str(e)[:200]})
    sections["Anlatıcı (TTS → STT)"] = list(tts_rows)
    return {
        "kind": "audio",
        "scenario": s["id"],
        "narration": narration,
        "sections": sections,
        "memory_id": mid,
    }


# ---------------------------------------------------------------- yeniden sıralama


async def run_rank(a: argparse.Namespace) -> dict[str, Any]:
    """Önceki görsel kıyasını yeniden üretmeden yan yana sıralatır (~$0.01)."""
    from app.core import store
    from app.pipeline import quality
    from app.schemas.models import Memory

    rows = json.loads(await asyncio.to_thread(Path(a.source).read_text, encoding="utf-8"))
    ok = [r for r in rows if r.get("images")]
    m = store.save_memory(Memory(id=store.new_id(), person_id="-", created_at=store.now()))
    rank = await quality.rank_images(
        m.id,
        [Path(r["images"][0]["raw"]) for r in ok],
        "Aynı anı tarifinden (1960'ların başı, İstanbul Taksim, anne ve çocuk, tramvay) farklı "
        "modellerle üretilmiş görseller.",
        "Yer ve dönem doğruluğu (Taksim'in 60'ları), rüyamsı yumuşak his, yüzlerin net ve "
        "tanınabilir OLMAMASI, görselde yazı/tabela olmaması.",
        None,
    )
    return {
        "kind": "rank",
        "source": a.source,
        "rank": rank,
        "rank_labels": [r["endpoint"] for r in ok],
        "rows": ok,
        "memory_id": m.id,
    }


# ---------------------------------------------------------------- rapor


def report(run_dir: Path, data: dict[str, Any], total: float) -> Path:
    def uri(p: str) -> str:
        return Path(p).as_uri()

    def media(p: str) -> str:
        if p.endswith((".mp4", ".webm")):
            return f"<video src='{uri(p)}' controls muted loop width='360'></video>"
        if p.endswith((".mp3", ".wav", ".ogg", ".flac", ".m4a")):
            return f"<audio src='{uri(p)}' controls></audio>"
        return f"<img src='{uri(p)}' width='360'>"

    parts = [
        f"<h1>Kıyas · {data['kind']}</h1><p>{data.get('scenario', '')} · toplam ${total:.3f} · "
        f"{datetime.now():%Y-%m-%d %H:%M}</p>"
    ]
    if data.get("base"):
        parts.append(f"<h3>Girdi</h3>{media(data['base'])}")
    if data.get("feedback"):
        parts.append(f"<p>İstek: «{html.escape(data['feedback'])}»</p>")
    if data.get("rank"):
        labels = data.get("rank_labels", [])
        rk = data["rank"]
        order = [
            labels[i - 1]
            for i in rk.get("ranking", [])
            if isinstance(i, int) and 0 < i <= len(labels)
        ]
        parts.append(
            "<h3>Yan yana sıralama (iyiden kötüye)</h3><ol>"
            + "".join(f"<li>{html.escape(x)}</li>" for x in order)
            + "</ol>"
            f"<pre>{html.escape(json.dumps(rk.get('notes', rk), ensure_ascii=False, indent=1))}</pre>"
        )

    def table(rows: list[dict[str, Any]]) -> str:
        out = "<table>"
        for r in rows:
            m = (
                r.get("image")
                or r.get("video")
                or r.get("audio")
                or (r["images"][0]["raw"] if r.get("images") else "")
            )
            stats = {
                k: v
                for k, v in r.items()
                if k
                not in ("image", "video", "audio", "audio_url", "mid_frame", "images", "endpoint")
            }
            out += (
                f"<tr><th>{r['endpoint']}</th><td>{media(m) if m else ''}</td>"
                f"<td><pre>{html.escape(json.dumps(stats, ensure_ascii=False, indent=1))}</pre></td></tr>"
            )
        return out + "</table>"

    if "rows" in data:
        parts.append(table(data["rows"]))
    for name, rows in data.get("sections", {}).items():
        parts.append(f"<h2>{html.escape(name)}</h2>{table(rows)}")
    doc = (
        "<!doctype html><meta charset='utf-8'><title>Kıyas</title><style>body{font-family:system-ui;"
        "margin:24px}td,th{vertical-align:top;padding:6px;text-align:left}pre{font-size:11px;"
        "max-width:520px;white-space:pre-wrap}</style>" + "".join(parts)
    )
    out = run_dir / "report.html"
    out.write_text(doc, encoding="utf-8")
    (run_dir / "results.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
    return out


async def main_async(a: argparse.Namespace) -> int:
    from app.core import store

    runner = {"edit": run_edit, "video": run_video, "audio": run_audio, "rank": run_rank}[a.kind]
    data = await runner(a)
    m = store.get_memory(data["memory_id"])
    total = m.cost_usd if m else 0
    out = report(Path(os.environ["DATA_DIR"]), data, total)
    print(f"toplam ${total:.3f} · {out}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["edit", "video", "audio", "rank"])
    ap.add_argument("--scenario", default="taksim")
    ap.add_argument("--image", help="hazır girdi görseli (verilmezse Nano Banana 2.1 ile üretilir)")
    ap.add_argument("--feedback", default=EDIT_FEEDBACK, help="edit için sözlü düzeltme")
    ap.add_argument("--from", dest="source", help="rank için önceki kıyasın results.json dosyası")
    ap.add_argument("--out", default="data/runs", help="koşu klasörlerinin kökü")
    a = ap.parse_args()
    if a.kind == "rank" and not a.source:
        ap.error("rank için --from gerekli")
    run_dir = Path(a.out) / (datetime.now().strftime("%m%d-%H%M%S") + f"-{a.kind}")
    run_dir.mkdir(parents=True, exist_ok=True)
    os.environ["DATA_DIR"] = str(run_dir)
    return asyncio.run(main_async(a))


if __name__ == "__main__":
    sys.exit(main())
