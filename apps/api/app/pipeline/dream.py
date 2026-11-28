"""Rüya filtresi: üretilen kareye yerelde uygulanan son dokunuş.

Görsel modelleri "soft focus" isteğini çoğu zaman yarım uygular; yüzler fazla net çıkar.
Bu filtre estetiği garanti eder ve ücretsizdir:
- merkez görece net, kenarlar sise karışır (anının odağı korunur, çevresi silikleşir)
- ışık parlaması (bloom), hafif soluk sıcak renk, vinyet ve film greni
"""

from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

STRENGTH = {"ruya": 1.0, "analog": 0.35, "suluboya": 0.0}


def apply(src: Path, dst: Path, style: str) -> None:
    k = STRENGTH.get(style, 1.0)
    img = Image.open(src).convert("RGB")
    if k <= 0:
        img.save(dst, "JPEG", quality=92)
        return
    w, h = img.size
    a = np.asarray(img).astype(np.float32) / 255.0

    # 1) kenarlara doğru artan bulanıklık
    soft = (
        np.asarray(img.filter(ImageFilter.GaussianBlur(radius=max(w, h) / 90 * k))).astype(
            np.float32
        )
        / 255.0
    )
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    edge = np.clip((r - 0.35) / 0.65, 0, 1)[..., None] ** 1.3
    a = a * (1 - edge * 0.9 * k) + soft * edge * 0.9 * k
    # merkezde de hafif yumuşaklık: yüzler belirsiz kalsın
    a = a * (1 - 0.35 * k) + soft * 0.35 * k

    # 2) bloom: parlak alanlar dışa taşar
    bright = np.clip((a - 0.6) / 0.4, 0, 1)
    glow = (
        np.asarray(
            Image.fromarray((bright * 255).astype(np.uint8)).filter(
                ImageFilter.GaussianBlur(radius=max(w, h) / 40)
            )
        ).astype(np.float32)
        / 255.0
    )
    a = 1 - (1 - a) * (1 - glow * 0.45 * k)

    # 3) sis ve sıcak, soluk ton
    haze = np.array([1.0, 0.95, 0.86], dtype=np.float32)
    a = a * (1 - 0.12 * k) + haze * 0.12 * k

    # 4) vinyet
    a = a * (1 - 0.35 * k * np.clip(r - 0.55, 0, 1)[..., None])

    # 5) film greni
    rng = np.random.default_rng(7)
    a = a + rng.normal(0, 0.025 * k, a.shape[:2])[..., None]

    out = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    out = ImageEnhance.Color(out).enhance(1 - 0.18 * k)
    out.save(dst, "JPEG", quality=92)
