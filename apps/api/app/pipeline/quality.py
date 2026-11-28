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
    out: list[float] = []
    for x, y, w, h in _faces(gray):
        if w < gray.shape[1] * 0.04:  # küçük tespitler çoğunlukla yanlış alarm (martı, doku)
            continue
        face = cv2.resize(gray[y : y + h, x : x + w], (128, 128))
        out.append(round(float(cv2.Laplacian(face, cv2.CV_64F).var()), 1))
    return out


def image_sharpness(path: Path) -> float:
    img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        return 0.0
    small = cv2.resize(img, (512, int(512 * img.shape[0] / img.shape[1])))
    return round(float(cv2.Laplacian(small, cv2.CV_64F).var()), 1)


AUDIT_SYSTEM = (
    "Görsel denetçisisin. Bir anı terapisi görselini dönem doğruluğu ve gizlilik açısından "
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
        return {"error": out[:200]}
