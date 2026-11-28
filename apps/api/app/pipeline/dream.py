"""Dreamy synthetic-memory filter: 3-level selective memory pyramid, feathered face/sign blur, and sharpness gate."""

from __future__ import annotations

import shutil
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import cv2
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageEnhance

BlurLevel = Literal["light", "medium", "heavy"]

BLUR_LABELS: dict[str, str] = {
    "light": "Hafif: mekân daha belirgin, yüzler yumuşak",
    "medium": "Orta: rüyamsı anı dengesi (önerilen)",
    "heavy": "Yoğun: derin sis ve yüksek gizlilik",
}


@dataclass(frozen=True)
class BlurPreset:
    l0_sigma_div: float
    l1_sigma_div: float
    l2_sigma_div: float
    base_blur_weight: float
    vignette: float
    face_sharpness_max: float
    global_sharpness_max: float
    face_sigma_frac: float
    sign_sigma_frac: float


BLUR_PRESETS: dict[str, BlurPreset] = {
    "light": BlurPreset(
        l0_sigma_div=2600.0,
        l1_sigma_div=700.0,
        l2_sigma_div=220.0,
        base_blur_weight=0.08,
        vignette=0.05,
        face_sharpness_max=90.0,
        global_sharpness_max=950.0,
        face_sigma_frac=0.08,
        sign_sigma_frac=0.40,
    ),
    "medium": BlurPreset(
        l0_sigma_div=1800.0,
        l1_sigma_div=520.0,
        l2_sigma_div=170.0,
        base_blur_weight=0.19,
        vignette=0.09,
        face_sharpness_max=60.0,
        global_sharpness_max=620.0,
        face_sigma_frac=0.12,
        sign_sigma_frac=0.52,
    ),
    "heavy": BlurPreset(
        l0_sigma_div=1100.0,
        l1_sigma_div=300.0,
        l2_sigma_div=105.0,
        base_blur_weight=0.34,
        vignette=0.14,
        face_sharpness_max=35.0,
        global_sharpness_max=320.0,
        face_sigma_frac=0.18,
        sign_sigma_frac=0.68,
    ),
}

STYLE_LOOK: dict[str, float] = {"ruya": 1.0, "analog": 0.55, "suluboya": 0.25}


@dataclass(frozen=True)
class DreamReport:
    faces_blurred: int
    max_face_sharpness: float
    global_sharpness: float
    blur_level: str


# Bellek: tek bir 1376x768 görsel filtrede ~210 MB tepe kullanıyor. Küçük bulut makinesinde
# (FastAPI Cloud Hobby) paralel işler uygulamayı çökertiyordu. Ağır işler sıraya alınır ve
# işlenen görselin uzun kenarı sınırlanır.
MAX_SIDE = 1024
DETECT_EVERY = 12
_HEAVY = threading.Lock()

_FRONTAL_CASCADES = [
    cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml"),  # type: ignore[attr-defined]
    cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_alt2.xml"),  # type: ignore[attr-defined]
]
_PROFILE_CASCADE = cv2.CascadeClassifier(
    cv2.data.haarcascades + "haarcascade_profileface.xml"  # type: ignore[attr-defined]
)


def _iou(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
    ax0, ay0, aw, ah = a
    bx0, by0, bw, bh = b
    ix0, iy0 = max(ax0, bx0), max(ay0, by0)
    ix1, iy1 = min(ax0 + aw, bx0 + bw), min(ay0 + ah, by0 + bh)
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    inter = (ix1 - ix0) * (iy1 - iy0)
    union = aw * ah + bw * bh - inter
    return inter / max(union, 1)


def _dedupe_boxes(boxes: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
    kept: list[tuple[int, int, int, int]] = []
    for box in sorted(boxes, key=lambda b: b[2] * b[3], reverse=True):
        if all(_iou(box, prev) <= 0.35 for prev in kept):
            kept.append(box)
    return kept


def _is_grayscale(rgb: np.ndarray) -> bool:
    r_ch = rgb[..., 0].astype(np.int16)
    g_ch = rgb[..., 1].astype(np.int16)
    b_ch = rgb[..., 2].astype(np.int16)
    return float(np.maximum(np.abs(r_ch - g_ch), np.abs(r_ch - b_ch)).mean()) < 8.0


def _has_skin_tone(
    rgb: np.ndarray,
    box: tuple[int, int, int, int],
    *,
    grayscale: bool | None = None,
) -> bool:
    """Reject obvious non-face false positives (tree bark, foliage, lifebuoys) via YCrCb skin ratio."""
    h_img, w_img = rgb.shape[:2]
    x, y, w, h = box
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(w_img, x + w), min(h_img, y + h)
    roi = rgb[y0:y1, x0:x1]
    if roi.size == 0:
        return False
    if grayscale if grayscale is not None else _is_grayscale(rgb):
        return True
    ycrcb = cv2.cvtColor(roi, cv2.COLOR_RGB2YCrCb)
    cr, cb = ycrcb[..., 1], ycrcb[..., 2]
    skin = (cr >= 133) & (cr <= 173) & (cb >= 77) & (cb <= 127)
    return float(skin.mean()) >= 0.16


def _detect_faces(
    gray: np.ndarray,
    rgb: np.ndarray | None = None,
) -> list[tuple[int, int, int, int]]:
    found: list[tuple[int, int, int, int]] = []
    for cascade in _FRONTAL_CASCADES:
        for x, y, w, h in cascade.detectMultiScale(
            gray, scaleFactor=1.10, minNeighbors=7, minSize=(28, 28)
        ):
            found.append((int(x), int(y), int(w), int(h)))
    for x, y, w, h in _PROFILE_CASCADE.detectMultiScale(
        gray, scaleFactor=1.10, minNeighbors=7, minSize=(28, 28)
    ):
        found.append((int(x), int(y), int(w), int(h)))
    flipped = cv2.flip(gray, 1)
    w_img = gray.shape[1]
    for x, y, w, h in _PROFILE_CASCADE.detectMultiScale(
        flipped, scaleFactor=1.10, minNeighbors=7, minSize=(28, 28)
    ):
        found.append((int(w_img - x - w), int(y), int(w), int(h)))
    boxes = _dedupe_boxes(found)
    if rgb is not None and not _is_grayscale(rgb):
        boxes = [b for b in boxes if _has_skin_tone(rgb, b, grayscale=False)]
    return boxes


def _detect_text_regions(gray: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Detect high-contrast horizontal sign/text/plate clusters locally via multi-scale morphology."""
    h_img, w_img = gray.shape[:2]
    total_area = h_img * w_img
    if total_area <= 0:
        return []

    rect_k = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 3))
    grad = cv2.morphologyEx(gray, cv2.MORPH_GRADIENT, rect_k)
    _, thresh = cv2.threshold(grad, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    boxes: list[tuple[int, int, int, int]] = []
    min_area = total_area * 0.0004
    max_area = total_area * 0.14
    for kw, kh in ((19, 3), (35, 7), (45, 15)):
        close_k = cv2.getStructuringElement(cv2.MORPH_RECT, (kw, kh))
        closed = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, close_k)
        contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in contours:
            x, y, bw, bh = cv2.boundingRect(cnt)
            area = bw * bh
            if area < min_area or area > max_area or bh < 6:
                continue
            if bw / bh < 1.4:
                continue
            boxes.append((int(x), int(y), int(bw), int(bh)))
    return _dedupe_boxes(boxes)[:16]


def norm_boxes_to_pixels(
    norm_boxes: list[tuple[int, int, int, int]] | None, w: int, h: int
) -> list[tuple[int, int, int, int]]:
    """Convert normalized [ymin, xmin, ymax, xmax] (0..1000) boxes to (x, y, bw, bh) pixels."""
    if not norm_boxes or w <= 0 or h <= 0:
        return []
    out: list[tuple[int, int, int, int]] = []
    for ymin, xmin, ymax, xmax in norm_boxes:
        x0 = max(0, min(w - 1, int(xmin * w / 1000)))
        y0 = max(0, min(h - 1, int(ymin * h / 1000)))
        x1 = max(x0 + 1, min(w, int(xmax * w / 1000)))
        y1 = max(y0 + 1, min(h, int(ymax * h / 1000)))
        out.append((x0, y0, x1 - x0, y1 - y0))
    return out


def _paint_boxes(
    h: int,
    w: int,
    boxes: list[tuple[int, int, int, int]],
    pad_frac: float = 0.20,
) -> np.ndarray:
    mask = np.zeros((h, w), dtype=np.float32)
    if not boxes:
        return mask
    for x, y, bw, bh in boxes:
        pad = max(4, int(pad_frac * max(bw, bh)))
        cx = max(0, min(w - 1, x + bw // 2))
        cy = max(0, min(h - 1, y + bh // 2))
        rx = max(2, bw // 2 + pad)
        ry = max(2, bh // 2 + pad)
        cv2.ellipse(mask, (cx, cy), (rx, ry), 0, 0, 360, 1.0, -1)
    sigma = max(4.0, max(w, h) / 70.0)
    mask = cv2.GaussianBlur(mask, (0, 0), sigmaX=sigma, sigmaY=sigma)
    return np.clip(mask, 0.0, 1.0)


def _organic_focus_map(
    h: int, w: int, base_weight: float, look_k: float
) -> tuple[np.ndarray, np.ndarray]:
    """Build low-frequency drifting mist weight map and normalized radius map."""
    rng = np.random.default_rng(19)
    coarse = rng.uniform(-1.0, 1.0, (4, 6)).astype(np.float32)
    drift = cv2.resize(coarse, (w, h), interpolation=cv2.INTER_CUBIC)
    drift = cv2.GaussianBlur(drift, (0, 0), sigmaX=max(8.0, w / 12.0), sigmaY=max(8.0, h / 12.0))

    yy, xx = np.mgrid[0:h, 0:w]
    r = np.sqrt(((xx - w / 2) / max(w / 2, 1)) ** 2 + ((yy - h / 2) / max(h / 2, 1)) ** 2).astype(
        np.float32
    )
    periphery = 0.16 * look_k * (np.clip((r - 0.38) / 0.62, 0.0, 1.0) ** 1.7)
    focus_map = np.clip(base_weight + drift * (0.08 * look_k) + periphery, 0.04, 0.65)
    return focus_map, r


def laplacian_variance(rgb_or_gray: np.ndarray) -> float:
    """Measure edge sharpness via Laplacian variance (higher means sharper)."""
    gray = cv2.cvtColor(rgb_or_gray, cv2.COLOR_RGB2GRAY) if rgb_or_gray.ndim == 3 else rgb_or_gray
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def _soften_sign_regions(
    rgb: np.ndarray,
    boxes: list[tuple[int, int, int, int]],
    preset: BlurPreset,
) -> np.ndarray:
    """Dissolve large signs and lettering scale-adaptively so text is never legible."""
    if not boxes:
        return rgb
    out = rgb.copy()
    h_img, w_img = out.shape[:2]

    for x, y, bw, bh in boxes:
        pad = max(8, int(0.25 * max(bw, bh)))
        x0, y0 = max(0, x - pad), max(0, y - pad)
        x1, y1 = min(w_img, x + bw + pad), min(h_img, y + bh + pad)
        rw, rh = x1 - x0, y1 - y0
        if rw < 6 or rh < 6:
            continue

        ix0, iy0 = max(0, x - x0), max(0, y - y0)
        ix1, iy1 = min(rw, ix0 + bw), min(rh, iy0 + bh)

        mask = np.zeros((rh, rw), dtype=np.float32)
        cv2.ellipse(
            mask,
            (rw // 2, rh // 2),
            (max(2, int(rw * 0.38)), max(2, int(rh * 0.38))),
            0,
            0,
            360,
            1.0,
            -1,
        )
        m_sigma = max(4.0, 0.14 * min(rw, rh))
        mask = cv2.GaussianBlur(mask, (0, 0), sigmaX=m_sigma, sigmaY=m_sigma)
        # Taper to 0 at ROI edges so no rectangular boundary seam can ever appear.
        wy = np.hanning(rh).astype(np.float32) ** 0.5
        wx = np.hanning(rw).astype(np.float32) ** 0.5
        mask *= wy[:, None] * wx[None, :]
        m_max = float(mask.max())
        if m_max > 0:
            mask /= m_max
        mask_3 = mask[..., None]

        roi_orig = out[y0:y1, x0:x1].astype(np.float32)
        sigma = max(12.0, preset.sign_sigma_frac * min(bw, bh))
        blended = roi_orig
        for _ in range(5):
            blurred = cv2.GaussianBlur(roi_orig, (0, 0), sigmaX=sigma, sigmaY=sigma)
            blended = roi_orig * (1.0 - mask_3) + blurred * mask_3
            inner = blended[iy0:iy1, ix0:ix1].astype(np.uint8)
            if not inner.size or laplacian_variance(inner) <= min(25.0, preset.face_sharpness_max):
                break
            sigma *= 1.5

        out[y0:y1, x0:x1] = np.clip(blended, 0, 255).astype(np.uint8)
    return out


def _soften_face_regions(
    rgb: np.ndarray,
    boxes: list[tuple[int, int, int, int]],
    preset: BlurPreset,
) -> tuple[np.ndarray, float]:
    out = rgb.copy()
    h_img, w_img = out.shape[:2]
    max_face_var = 0.0

    for x, y, w, h in boxes:
        pad = max(12, int(0.45 * max(w, h)))
        x0, y0 = max(0, x - pad), max(0, y - pad)
        x1, y1 = min(w_img, x + w + pad), min(h_img, y + h + pad)
        rw, rh = x1 - x0, y1 - y0
        if rw < 4 or rh < 4:
            continue

        mask = np.zeros((rh, rw), dtype=np.float32)
        cv2.ellipse(
            mask,
            (rw // 2, rh // 2),
            (max(2, int(rw * 0.30)), max(2, int(rh * 0.32))),
            0,
            0,
            360,
            1.0,
            -1,
        )
        m_sigma = max(4.0, 0.16 * min(rw, rh))
        mask = cv2.GaussianBlur(mask, (0, 0), sigmaX=m_sigma, sigmaY=m_sigma)
        # Taper to 0.0 at all 4 ROI borders so no square seam can ever appear.
        wy = np.hanning(rh).astype(np.float32) ** 0.75
        wx = np.hanning(rw).astype(np.float32) ** 0.75
        mask *= wy[:, None] * wx[None, :]
        m_max = float(mask.max())
        if m_max > 0:
            mask /= m_max
        mask_3 = mask[..., None]

        roi_orig = out[y0:y1, x0:x1].astype(np.float32)
        sigma = max(2.0, preset.face_sigma_frac * max(w, h))
        ix0, iy0 = max(0, x - x0), max(0, y - y0)
        ix1, iy1 = min(rw, ix0 + w), min(rh, iy0 + h)

        blended = roi_orig
        face_var = 0.0
        for _ in range(6):
            blurred = cv2.GaussianBlur(roi_orig, (0, 0), sigmaX=sigma, sigmaY=sigma)
            blended = roi_orig * (1.0 - mask_3) + blurred * mask_3
            inner = blended[iy0:iy1, ix0:ix1].astype(np.uint8)
            face_var = laplacian_variance(inner) if inner.size else 0.0
            if face_var <= preset.face_sharpness_max:
                break
            sigma *= 1.45

        out[y0:y1, x0:x1] = np.clip(blended, 0, 255).astype(np.uint8)
        max_face_var = max(max_face_var, face_var)

    return out, max_face_var


def apply_array(
    rgb: np.ndarray,
    style: str = "ruya",
    blur_level: str = "medium",
    extra_boxes: list[tuple[int, int, int, int]] | None = None,
    blur_more_boxes: list[tuple[int, int, int, int]] | None = None,
    keep_clearer_boxes: list[tuple[int, int, int, int]] | None = None,
) -> tuple[np.ndarray, DreamReport]:
    """Apply selective 3-level dream softening, face/sign dissolution, and sharpness gates."""
    level = blur_level if blur_level in BLUR_PRESETS else "medium"
    preset = BLUR_PRESETS[level]
    look_k = STYLE_LOOK.get(style, 1.0)
    h, w = rgb.shape[:2]

    # Detect skin-gated faces; soften signs only when explicitly requested via blur_more_boxes.
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    face_boxes = _detect_faces(gray, rgb)
    if extra_boxes:
        face_boxes = _dedupe_boxes([*face_boxes, *extra_boxes])
    high_blur_boxes = _dedupe_boxes(list(blur_more_boxes or []))

    # 1) Build 3-level optical pyramid directly from RGB (crisp foreground, fast CPU execution).
    l0_sigma = max(0.35, max(w, h) / preset.l0_sigma_div)
    l1_sigma = max(1.4, max(w, h) / preset.l1_sigma_div)
    l2_sigma = max(4.5, max(w, h) / preset.l2_sigma_div)

    l0 = cv2.GaussianBlur(rgb, (0, 0), sigmaX=l0_sigma, sigmaY=l0_sigma).astype(np.float32) / 255.0
    l1 = cv2.GaussianBlur(rgb, (0, 0), sigmaX=l1_sigma, sigmaY=l1_sigma).astype(np.float32) / 255.0
    l2 = cv2.GaussianBlur(rgb, (0, 0), sigmaX=l2_sigma, sigmaY=l2_sigma).astype(np.float32) / 255.0

    # 2) Build continuous focus weight map M in [0, 1].
    focus_map, r = _organic_focus_map(h, w, preset.base_blur_weight, look_k)
    if keep_clearer_boxes:
        anchor_m = _paint_boxes(h, w, keep_clearer_boxes, pad_frac=0.18)
        focus_map = focus_map * (1.0 - 0.82 * anchor_m) + 0.06 * anchor_m
    else:
        hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
        sat = hsv[..., 1].astype(np.float32) / 255.0
        lower_bias = np.clip((np.mgrid[0:h, 0:w][0] / max(h, 1) - 0.25) / 0.75, 0.0, 1.0).astype(
            np.float32
        )
        saliency = cv2.GaussianBlur(
            sat * (0.4 + 0.6 * lower_bias),
            (0, 0),
            sigmaX=max(8.0, w / 24.0),
            sigmaY=max(8.0, h / 24.0),
        )
        focus_map = np.clip(focus_map - 0.20 * saliency, 0.06, 0.90)

    if high_blur_boxes:
        high_m = _paint_boxes(h, w, high_blur_boxes, pad_frac=0.22)
        focus_map = np.maximum(focus_map, 0.95 * high_m)

    if face_boxes:
        face_m = _paint_boxes(h, w, face_boxes, pad_frac=0.28)
        focus_map = np.maximum(focus_map, face_m)

    # 3) Smoothly interpolate 3-level pyramid.
    m3 = focus_map[..., None]
    low_t = np.clip(m3 * 2.0, 0.0, 1.0)
    high_t = np.clip((m3 - 0.5) * 2.0, 0.0, 1.0)
    mid_blend = l0 * (1.0 - low_t) + l1 * low_t
    far_blend = l1 * (1.0 - high_t) + l2 * high_t
    a = np.where(m3 <= 0.5, mid_blend, far_blend)

    # 4) Unconditional feathered sign & face softening + Laplacian sharpness gate.
    soft_rgb = (np.clip(a, 0, 1) * 255).astype(np.uint8)
    soft_rgb = _soften_sign_regions(soft_rgb, high_blur_boxes, preset)
    soft_rgb, max_face_var = _soften_face_regions(soft_rgb, face_boxes, preset)
    a = soft_rgb.astype(np.float32) / 255.0

    # 5) Subtle Pro-Mist golden bloom, warm amber veil, gentle vignette, and fine 35mm film grain.
    bright = np.clip((a - 0.62) / 0.38, 0, 1)
    glow_sigma = max(6.0, max(w, h) / 32.0)
    glow = cv2.GaussianBlur(bright, (0, 0), sigmaX=glow_sigma, sigmaY=glow_sigma)
    a = 1.0 - (1.0 - a) * (1.0 - glow * 0.21 * look_k)

    haze = np.array([1.0, 0.96, 0.87], dtype=np.float32)
    a = a * (1.0 - 0.065 * look_k) + haze * (0.065 * look_k)
    a = a * (1.0 - preset.vignette * look_k * np.clip(r - 0.55, 0, 1)[..., None])

    rng = np.random.default_rng(7)
    a = a + rng.normal(0, 0.008 * look_k, a.shape[:2])[..., None]

    out_pil = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    out_pil = ImageEnhance.Color(out_pil).enhance(1.0 - 0.06 * look_k)
    out = np.asarray(out_pil)

    # 6) Global sharpness ceiling gate.
    global_var = laplacian_variance(out)
    extra_sigma = max(0.9, max(w, h) / 700.0)
    for _ in range(3):
        if global_var <= preset.global_sharpness_max:
            break
        out = cv2.GaussianBlur(out, (0, 0), sigmaX=extra_sigma, sigmaY=extra_sigma)
        global_var = laplacian_variance(out)

    return out, DreamReport(
        faces_blurred=len(face_boxes),
        max_face_sharpness=round(max_face_var, 2),
        global_sharpness=round(global_var, 2),
        blur_level=level,
    )


def apply(
    src: Path,
    dst: Path,
    style: str = "ruya",
    blur_level: str = "medium",
    blur_more_norm: list[tuple[int, int, int, int]] | None = None,
    keep_clearer_norm: list[tuple[int, int, int, int]] | None = None,
) -> DreamReport:
    """Apply the local selective dreamy filter to an image file and save JPEG to `dst`."""
    with _HEAVY:
        return _apply_locked(src, dst, style, blur_level, blur_more_norm, keep_clearer_norm)


def _apply_locked(
    src: Path,
    dst: Path,
    style: str,
    blur_level: str,
    blur_more_norm: list[tuple[int, int, int, int]] | None,
    keep_clearer_norm: list[tuple[int, int, int, int]] | None,
) -> DreamReport:
    img = Image.open(src).convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    w, h = img.size
    blur_more_px = norm_boxes_to_pixels(blur_more_norm, w, h)
    keep_clearer_px = norm_boxes_to_pixels(keep_clearer_norm, w, h)
    out, report = apply_array(
        np.asarray(img),
        style=style,
        blur_level=blur_level,
        blur_more_boxes=blur_more_px,
        keep_clearer_boxes=keep_clearer_px,
    )
    Image.fromarray(out).save(dst, "JPEG", quality=92)
    return report


def _flux_vf(style: str, blur_level: str) -> str:
    """Return a lightweight C/SIMD ffmpeg filter only for heavy ruya without double-vignetting."""
    if style == "ruya" and blur_level == "heavy":
        return "vignette=angle=PI/7"
    return ""


def soften_video(
    src: Path,
    dst: Path,
    style: str = "ruya",
    blur_level: str = "medium",
    *,
    audio_track: Path | None = None,
) -> int:
    """Apply fast optical & face softening to a generated video, optionally muxing external audio."""
    with _HEAVY:
        return _soften_video_locked(src, dst, style, blur_level, audio_track=audio_track)


def _global_soften_sigma(gray: np.ndarray, max_var: float) -> float:
    """Kare eşikten netse, eşiğin altına indiren en küçük Gauss sigmasını bulur (0 = gerek yok).

    Ölçüm küçültülmüş karede yapılır; birkaç milisaniye sürer.
    """
    small = cv2.resize(gray, (320, max(1, int(320 * gray.shape[0] / gray.shape[1]))))
    if laplacian_variance(small) <= max_var:
        return 0.0
    scale = gray.shape[1] / 320
    for s_small in (0.6, 1.0, 1.6, 2.5, 4.0):
        blurred = cv2.GaussianBlur(small, (0, 0), sigmaX=s_small, sigmaY=s_small)
        if laplacian_variance(blurred) <= max_var:
            return s_small * scale
    return 4.0 * scale


def _soften_video_locked(
    src: Path,
    dst: Path,
    style: str,
    blur_level: str,
    *,
    audio_track: Path | None = None,
) -> int:
    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        shutil.copy2(src, dst)
        return 0

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    if fps <= 0:
        fps = 25.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    if w <= 0 or h <= 0:
        cap.release()
        shutil.copy2(src, dst)
        return 0
    scale = min(1.0, MAX_SIDE / max(w, h))
    w, h = int(w * scale) // 2 * 2, int(h * scale) // 2 * 2

    tmp_silent = dst.with_name(f"{dst.stem}_tmp_silent.mp4")
    writer = cv2.VideoWriter(
        str(tmp_silent),
        cv2.VideoWriter_fourcc(*"mp4v"),  # type: ignore[attr-defined]
        fps,
        (w, h),
    )

    # Hız: video, rüya filtresinden geçmiş kareden üretilir; genel doku zaten videoda var.
    # Her kareye tam filtre yerine yalnızca yüz bölgeleri yumuşatılır. Yüz araması her
    # DETECT_EVERY karede bir yapılır; kutular aradaki karelere taşınır.
    preset = BLUR_PRESETS[blur_level if blur_level in BLUR_PRESETS else "medium"]
    total_faces = 0
    frames_written = 0
    frames_changed = 0
    carry_boxes: list[tuple[int, int, int, int]] = []
    carry_ttl = 0
    sigma = 0.0  # 0: genel yumuşatma gerekmiyor

    try:
        index = 0
        while True:
            ok, bgr = cap.read()
            if not ok:
                break
            if scale < 1.0:
                bgr = cv2.resize(bgr, (w, h), interpolation=cv2.INTER_AREA)
            if index % DETECT_EVERY == 0:
                gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
                video_sharpness_max = preset.global_sharpness_max * 1.35
                sigma = _global_soften_sigma(gray, video_sharpness_max)
                # Half-resolution skin-gated face scan for speed and zero false-positive squares.
                half_bgr = cv2.resize(bgr, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
                half_gray = cv2.cvtColor(half_bgr, cv2.COLOR_BGR2GRAY)
                half_rgb = cv2.cvtColor(half_bgr, cv2.COLOR_BGR2RGB)
                detected = [
                    (x * 2, y * 2, bw * 2, bh * 2)
                    for x, y, bw, bh in _detect_faces(half_gray, half_rgb)
                ]
                if detected:
                    carry_boxes = detected
                    carry_ttl = DETECT_EVERY * 2
                    total_faces = max(total_faces, len(detected))
            if carry_ttl > 0:
                carry_ttl -= 1
            else:
                carry_boxes = []
            changed = False
            if sigma > 0:
                # Video modeli görüntüyü keskinleştirdiyse ucuz genel yumuşatma
                bgr = cv2.GaussianBlur(bgr, (0, 0), sigmaX=sigma, sigmaY=sigma)
                changed = True
            if carry_boxes:
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                rgb, _ = _soften_face_regions(rgb, carry_boxes, preset)
                bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
                changed = True
            frames_changed += changed
            writer.write(bgr)
            frames_written += 1
            index += 1
    finally:
        cap.release()
        writer.release()

    flux_vf = _flux_vf(style, blur_level)
    use_external_audio = bool(audio_track and audio_track.is_file())

    if frames_written == 0 or (frames_changed == 0 and not flux_vf and not use_external_audio):
        # Nothing to blur/filter/mux: reuse the original video directly without re-encoding.
        tmp_silent.unlink(missing_ok=True)
        shutil.copy2(src, dst)
        return 0

    exe = imageio_ffmpeg.get_ffmpeg_exe()
    video_input = tmp_silent if frames_changed > 0 else src
    dur_sec = frames_written / max(fps, 1.0)
    cmd: list[str] = [exe, "-y", "-loglevel", "error", "-i", str(video_input)]
    if use_external_audio and audio_track is not None:
        cmd += ["-stream_loop", "-1", "-i", str(audio_track)]
    else:
        cmd += ["-i", str(src)]

    cmd += ["-map", "0:v:0"]
    if flux_vf:
        cmd += ["-vf", flux_vf]

    if use_external_audio:
        fade_out_start = max(0.0, dur_sec - 0.8)
        cmd += [
            "-map",
            "1:a:0",
            "-af",
            f"afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out_start:.2f}:d=0.8,volume=0.85",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
        ]
    else:
        cmd += ["-map", "1:a?", "-c:a", "copy"]

    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "-shortest",
        str(dst),
    ]
    try:
        subprocess.run(cmd, check=True)
    finally:
        tmp_silent.unlink(missing_ok=True)
    return total_faces
