"""Çıktı kalite kontrolleri: senaryo testleri ve model kıyası kullanır.

- face_sharpness: yerel, ücretsiz. Yüz bölgesinin Laplacian varyansı; yüksek = net yüz.
- audit_image: görüntü modeliyle dönem uyumu, rüya hissi ve yüz tanınabilirliği puanı (~$0.01).
"""

from pathlib import Path
from typing import Any

import cv2

from app.integrations.fal import client
from app.pipeline.llm import look, parse_json
from app.privacy.media import _faces
from app.schemas.models import Person

# Rüya filtresinden geçmiş taslaklarda ölçülen değerlerin üstü "fazla net" sayılır.
FACE_SHARP_MAX = 60.0


def face_sharpness(path: Path) -> list[float]:
    """Görseldeki her yüz için netlik değeri (128 piksele ölçeklenmiş yüzde Laplacian varyansı)."""
    img = cv2.imread(str(path))
    if img is None:
        return []
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray = cv2.medianBlur(gray, 3)  # film greni netlik sayılmasın
    h_img, w_img = gray.shape[:2]
    out: list[float] = []
    for x, y, w, h in _faces(img):
        if w < w_img * 0.04:  # küçük tespitler çoğunlukla yanlış alarm (martı, doku)
            continue
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(w_img, x + w), min(h_img, y + h)
        if x1 <= x0 or y1 <= y0:
            continue
        face = cv2.resize(gray[y0:y1, x0:x1], (128, 128))
        out.append(round(float(cv2.Laplacian(face, cv2.CV_64F).var()), 1))
    return out


def image_sharpness(path: Path) -> float:
    img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if img is None or img.shape[1] <= 0:
        return 0.0
    small_h = max(1, int(512 * img.shape[0] / img.shape[1]))
    small = cv2.resize(img, (512, small_h))
    return round(float(cv2.Laplacian(small, cv2.CV_64F).var()), 1)


AUDIT_SYSTEM = (
    "Görsel denetçisisin. Bir aile anı albümü görselini dönem doğruluğu ve gizlilik açısından "
    "değerlendirirsin. Sadece geçerli JSON döndür."
)


async def audit_image(
    memory_id: str, path: Path, era: str, place: str, person: Person | None
) -> dict[str, Any]:
    url = await client.upload(path)
    prompt = (
        f"Bu görsel '{place}', '{era}' dönemine ait bir anıyı canlandırmalı. Değerlendir.\n"
        'Şema: {"anachronisms": ["döneme ait olmayan detaylar, Türkçe, yoksa boş"], '
        '"era_score": 1-5 dönem uyumu, "place_score": 1-5 yer uyumu, '
        '"dreaminess": 1-5 rüyamsı/yumuşak his, "face_identifiable": true/false bir yüz '
        'portre gibi net ve tanınabilir mi, "text_in_image": true/false görselde yazı var mı}'
    )
    out = await look(memory_id, [url], prompt, AUDIT_SYSTEM, "Görsel denetimi", person, [path.name])
    try:
        return parse_json(out)
    except (ValueError, TypeError):
        return {"error": (out or "")[:200]}


RANK_SYSTEM = (
    "Görsel jürisin. Aynı görevle üretilmiş görselleri birbirleriyle kıyaslayıp sıralarsın. "
    "Tekil puan vermezsin, karşılaştırırsın. Sadece geçerli JSON döndür."
)


async def rank_images(
    memory_id: str, paths: list[Path], task: str, criteria: str, person: Person | None
) -> dict[str, Any]:
    """Görselleri tek çağrıda yan yana sıralatır (~$0.01). Tekil puanlar ayırt edici çıkmadığı için.

    Dönen: {"ranking": [en iyiden kötüye görsel numaraları (1'den başlar)], "notes": {"1": "..."}}
    """
    urls = [await client.upload(p) for p in paths]
    prompt = (
        f"Görev: {task}\nÖlçütler: {criteria}\n"
        f"{len(paths)} görsel verildi, sırayla 1..{len(paths)} numaralı. Birbirleriyle kıyasla.\n"
        'Şema: {"ranking": [en iyiden en kötüye numaralar], '
        '"notes": {"1": "kısa Türkçe gerekçe", ...}}'
    )
    out = await look(
        memory_id, urls, prompt, RANK_SYSTEM, "Yan yana sıralama", person, [p.name for p in paths]
    )
    try:
        return parse_json(out)
    except (ValueError, TypeError):
        return {"error": (out or "")[:200]}


def frame_stats(video: Path, ref: Path | None = None, samples: int = 12) -> dict[str, Any]:
    """Video için yerel ölçüler: titreşim (ardışık kare farkı), girdiye benzerlik, yüz netliği."""
    cap = cv2.VideoCapture(str(video))
    samples = max(1, samples)
    raw_n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    n = raw_n if raw_n > 0 else 1
    raw_fps = float(cap.get(cv2.CAP_PROP_FPS) or 24)
    fps = raw_fps if raw_fps > 0 else 24.0
    frames = []
    for i in range(samples):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(n * i / samples))
        ok, f = cap.read()
        if ok:
            frames.append(f)
    cap.release()
    if not frames:
        return {"error": "kare okunamadı"}

    def small(img: Any) -> Any:
        return cv2.cvtColor(cv2.resize(img, (160, 90)), cv2.COLOR_BGR2GRAY).astype("float32")

    diffs = [
        float(abs(small(a) - small(b)).mean()) for a, b in zip(frames, frames[1:], strict=False)
    ]
    out: dict[str, Any] = {
        "video_seconds": round(n / fps, 2),
        "flicker": round(max(diffs) if diffs else 0, 1),
        "motion": round(sum(diffs) / len(diffs) if diffs else 0, 1),
    }
    if ref is not None:
        r = cv2.imread(str(ref))
        if r is not None:
            out["drift_end"] = round(float(abs(small(r) - small(frames[-1])).mean()), 1)
    tmp = video.with_suffix(".mid.jpg")
    cv2.imwrite(str(tmp), frames[len(frames) // 2])
    out["mid_frame"] = str(tmp.resolve())
    worst = 0.0
    for f in frames[:: max(1, len(frames) // 4)]:
        p = video.with_suffix(".tmp.jpg")
        cv2.imwrite(str(p), f)
        worst = max(worst, max(face_sharpness(p), default=0))
        p.unlink(missing_ok=True)
    out["face_max"] = round(worst, 1)
    return out


def similarity(a: Path, b: Path) -> float:
    """İki görselin kaba benzerliği (0-100). Düzeltmede kompozisyonun korunup korunmadığı için."""
    ia, ib = cv2.imread(str(a)), cv2.imread(str(b))
    if ia is None or ib is None:
        return 0.0
    ga = cv2.cvtColor(cv2.resize(ia, (128, 72)), cv2.COLOR_BGR2GRAY).astype("float32")
    gb = cv2.cvtColor(cv2.resize(ib, (128, 72)), cv2.COLOR_BGR2GRAY).astype("float32")
    return round(100 - float(abs(ga - gb).mean()) / 2.55, 1)
