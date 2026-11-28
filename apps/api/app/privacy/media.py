"""Dosya temizliği. Her şey yerelde yapılır, dışarı sadece temiz kopya gider.

- Fotoğraf: EXIF (konum, cihaz, tarih) silinir, boyut küçülür, yüzler bulanıklaştırılır.
- Video: kareler ve ses izi yerelde ayrılır; videonun kendisi dışarı gitmez.
- Ses: yeniden kodlanır (meta veri silinir), mono 16 kHz.
"""

import subprocess
from pathlib import Path

import cv2
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageOps

MAX_SIDE = 1280
_cascades = [
    cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml"),  # type: ignore[attr-defined]
    cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_profileface.xml"),  # type: ignore[attr-defined]
]


def _faces(gray: np.ndarray) -> list[tuple[int, int, int, int]]:
    found: list[tuple[int, int, int, int]] = []
    for c in _cascades:
        for x, y, w, h in c.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(24, 24)
        ):
            found.append((int(x), int(y), int(w), int(h)))
    return found


def sanitize_image(src: Path, dst: Path, blur_faces: bool = True) -> int:
    """Temiz kopyayı `dst`'ye yazar, bulanıklaştırılan yüz sayısını döndürür."""
    img = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    arr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
    n = 0
    if blur_faces:
        gray = cv2.cvtColor(arr, cv2.COLOR_BGR2GRAY)
        for x, y, w, h in _faces(gray):
            pad = int(0.25 * max(w, h))
            x0, y0 = max(0, x - pad), max(0, y - pad)
            x1, y1 = min(arr.shape[1], x + w + pad), min(arr.shape[0], y + h + pad)
            roi = arr[y0:y1, x0:x1]
            k = max(31, (max(w, h) // 2) | 1)
            arr[y0:y1, x0:x1] = cv2.GaussianBlur(roi, (k, k), 0)
            n += 1
    # Yeni dosya, EXIF olmadan
    Image.fromarray(cv2.cvtColor(arr, cv2.COLOR_BGR2RGB)).save(dst, "JPEG", quality=88)
    return n


def extract_frames(video: Path, out_dir: Path, count: int = 3) -> list[Path]:
    cap = cv2.VideoCapture(str(video))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    paths: list[Path] = []
    for i in range(count):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(total * (i + 0.5) / count))
        ok, frame = cap.read()
        if not ok:
            continue
        p = out_dir / f"{video.stem}_kare{i + 1}.jpg"
        cv2.imwrite(str(p), frame)
        paths.append(p)
    cap.release()
    return paths


def _ffmpeg(*args: str) -> None:
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run([exe, "-y", "-loglevel", "error", *args], check=True)


def clean_audio(src: Path, dst: Path) -> bool:
    """Ses izini meta verisiz mono PCM WAV olarak yazar. Ses yoksa False."""
    try:
        _ffmpeg(
            "-i",
            str(src),
            "-vn",
            "-map_metadata",
            "-1",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-af",
            "afftdn=nf=-25,loudnorm=I=-18:TP=-1.5:LRA=11",
            "-c:a",
            "pcm_s16le",
            str(dst),
        )
    except subprocess.CalledProcessError:
        return False
    return dst.exists() and dst.stat().st_size > 78
