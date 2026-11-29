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

from app.core import ffmpeg_limits
from app.core.config import get_settings

MAX_SIDE = 1280
_cascades = [
    cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml"),  # type: ignore[attr-defined]
    cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_profileface.xml"),  # type: ignore[attr-defined]
]


def _yunet_faces(image: np.ndarray, model: Path) -> list[tuple[int, int, int, int]]:
    height, width = image.shape[:2]
    if min(height, width) < 16:  # yüz içeremeyecek kadar ince/küçük
        return []
    detector = cv2.FaceDetectorYN.create(str(model), "", (width, height), 0.65)
    boxes: list[tuple[int, int, int, int]] = []
    scores = []
    # Özgün çözünürlük büyük yüzleri, ikinci geçiş küçük yüzleri korur.
    for scale in (1.0, min(2.0, 1920 / max(width, height))):
        frame = image if scale == 1 else cv2.resize(image, None, fx=scale, fy=scale)
        detector.setInputSize((frame.shape[1], frame.shape[0]))
        _, faces = detector.detect(frame)
        if faces is not None:
            for face in faces:
                # Aşırı en-boy oranlı görsellerde model sonsuz/NaN kutu döndürebiliyor
                if not np.all(np.isfinite(face[:4])):
                    continue
                x, y, w, h = face[:4] / scale
                boxes.append((int(x), int(y), int(np.ceil(w)), int(np.ceil(h))))
                scores.append(float(face[-1]))
    keep = cv2.dnn.NMSBoxes(boxes, scores, 0.65, 0.35)
    return [boxes[int(i)] for i in np.asarray(keep).flatten()]


def _iou(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
    ax0, ay0, aw, ah = a
    bx0, by0, bw, bh = b
    ix0, iy0 = max(ax0, bx0), max(ay0, by0)
    ix1, iy1 = min(ax0 + aw, bx0 + bw), min(ay0 + ah, by0 + bh)
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    inter = (ix1 - ix0) * (iy1 - iy0)
    return inter / max(aw * ah + bw * bh - inter, 1)


def _dedupe(boxes: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
    kept: list[tuple[int, int, int, int]] = []
    for box in sorted(boxes, key=lambda b: b[2] * b[3], reverse=True):
        if all(_iou(box, prev) <= 0.35 for prev in kept):
            kept.append(box)
    return kept


def _is_color_skin(bgr: np.ndarray, box: tuple[int, int, int, int]) -> bool:
    h_img, w_img = bgr.shape[:2]
    x, y, bw, bh = box
    roi = bgr[max(0, y) : min(h_img, y + bh), max(0, x) : min(w_img, x + bw)]
    if roi.size == 0:
        return False
    b_ch, g_ch, r_ch = (
        roi[..., 0].astype(np.int16),
        roi[..., 1].astype(np.int16),
        roi[..., 2].astype(np.int16),
    )
    if float(np.maximum(np.abs(r_ch - g_ch), np.abs(r_ch - b_ch)).mean()) < 8.0:
        return True
    ycrcb = cv2.cvtColor(roi, cv2.COLOR_BGR2YCrCb)
    y_ch, cr, cb = ycrcb[..., 0], ycrcb[..., 1], ycrcb[..., 2]
    skin = (y_ch >= 40) & (cr >= 135) & (cr <= 173) & (cb >= 80) & (cb <= 125)
    return float(skin.mean()) >= 0.20


def _faces(image: np.ndarray) -> list[tuple[int, int, int, int]]:
    directory = get_settings().local_privacy_models
    if directory is not None:
        model = directory / "face_detection_yunet_2023mar.onnx"
        if not model.is_file():
            raise ValueError(
                "Yerel yüz modeli eksik. setup_privacy_models.py ile kurulumu tamamlayın."
            )
        return _yunet_faces(image, model)
    h_img, w_img = image.shape[:2]
    total_area = max(1, h_img * w_img)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    found: list[tuple[int, int, int, int]] = []
    for c in _cascades:
        for x, y, w, h in c.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=6, minSize=(28, 28)
        ):
            bw, bh = int(w), int(h)
            if bw * bh > total_area * 0.45:
                continue
            found.append((int(x), int(y), bw, bh))
    return [b for b in _dedupe(found) if _is_color_skin(image, b)]


def sanitize_image(src: Path, dst: Path, blur_faces: bool = True) -> int:
    """Temiz kopyayı `dst`'ye yazar, bulanıklaştırılan yüz sayısını döndürür."""
    opened = ImageOps.exif_transpose(Image.open(src))
    if opened.mode in ("RGBA", "LA") or "transparency" in opened.info:
        rgba = opened.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        img = Image.alpha_composite(bg, rgba).convert("RGB")
    else:
        img = opened.convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    arr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
    n = 0
    if blur_faces:
        h_img, w_img = arr.shape[:2]
        for x, y, w, h in _faces(arr):
            pad = max(10, int(0.40 * max(w, h)))
            x0, y0 = max(0, x - pad), max(0, y - pad)
            x1, y1 = min(w_img, x + w + pad), min(h_img, y + h + pad)
            rw, rh = x1 - x0, y1 - y0
            if rw < 4 or rh < 4:
                continue
            roi = arr[y0:y1, x0:x1]
            k = max(31, (max(w, h) // 2) | 1)
            blurred = cv2.GaussianBlur(roi, (k, k), 0)

            mask = np.zeros((rh, rw), dtype=np.float32)
            cv2.ellipse(
                mask,
                (rw // 2, rh // 2),
                (max(2, int(rw * 0.34)), max(2, int(rh * 0.36))),
                0,
                0,
                360,
                1.0,
                -1,
            )
            m_sigma = max(4.0, 0.14 * min(rw, rh))
            mask = cv2.GaussianBlur(mask, (0, 0), sigmaX=m_sigma, sigmaY=m_sigma)
            wy = np.hanning(rh).astype(np.float32) ** 0.5
            wx = np.hanning(rw).astype(np.float32) ** 0.5
            mask *= wy[:, None] * wx[None, :]
            m_max = float(mask.max())
            if m_max > 0:
                mask /= m_max
            mask_3 = mask[..., None]
            blended = roi.astype(np.float32) * (1.0 - mask_3) + blurred.astype(np.float32) * mask_3
            arr[y0:y1, x0:x1] = np.clip(blended, 0, 255).astype(np.uint8)
            n += 1
    # Yeni dosya, EXIF olmadan
    Image.fromarray(cv2.cvtColor(arr, cv2.COLOR_BGR2RGB)).save(dst, "JPEG", quality=88)
    return n


def extract_frames(video: Path, out_dir: Path, count: int = 3) -> list[Path]:
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        return []
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
    paths: list[Path] = []
    if total > 0:
        for i in range(count):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(total * (i + 0.5) / count))
            ok, frame = cap.read()
            if not ok:
                continue
            p = out_dir / f"{video.stem}_kare{i + 1}.jpg"
            cv2.imwrite(str(p), frame)
            paths.append(p)
    # Seek başarısızsa (ör. WebM/VFR) baştan ardışık okuyarak kare çıkar
    if not paths:
        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        for i in range(count):
            ok, frame = cap.read()
            if not ok:
                break
            p = out_dir / f"{video.stem}_kare{i + 1}.jpg"
            cv2.imwrite(str(p), frame)
            paths.append(p)
    cap.release()
    return paths


def _ffmpeg(*args: str) -> None:
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    *inputs, output = args
    subprocess.run(
        [exe, "-y", "-loglevel", "error", *inputs, *ffmpeg_limits.THREADS, output], check=True
    )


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
