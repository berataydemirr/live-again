from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageOps

from app.core.config import Settings, get_settings
from app.privacy.media import sanitize_image

PORTRAIT = Path(__file__).parent / "fixtures" / "portrait.pgm"
# Görselden elle işaretlenen iç bölgeler. Konumlar dedektörün tahmininden bağımsızdır.
CASES = {
    "front": [(50, 29, 85, 67)],
    "profile": [(67, 32, 88, 62)],
    "other-profile": [(19, 32, 40, 62)],
    "small": [(157, 89, 169, 101)],
    "occluded": [(50, 30, 85, 56)],
    "both": [(67, 32, 88, 62), (157, 29, 192, 67)],
}


def photograph(case: str) -> Image.Image:
    with Image.open(PORTRAIT) as source:
        both = source.convert("RGB")
    front = both.crop((107, 0, 240, 108))
    profile = both.crop((0, 0, 107, 108))
    if case == "both":
        return both
    if case == "profile":
        return profile
    if case == "other-profile":
        return ImageOps.mirror(profile)
    if case == "small":
        scene = Image.new("RGB", (384, 216), "gray")
        scene.paste(front.resize((44, 36)), (141, 80))
        return scene
    if case == "occluded":
        ImageDraw.Draw(front).rectangle((38, 61, 96, 83), fill="gray")
    return front


def detail(gray: np.ndarray) -> float:
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


@pytest.mark.parametrize("case", CASES)
def test_marked_faces_are_blurred(case: str, tmp_path: Path) -> None:
    if get_settings().local_privacy_models is None:
        pytest.skip("YuNet için scripts/setup_privacy_models.py çalıştırın")
    photo = photograph(case)
    src, masked, consented = (tmp_path / p for p in ("input.png", "masked.jpg", "consented.jpg"))
    exif = Image.Exif()
    exif[315] = "Kurgusal fotoğrafçı"
    photo.save(src, exif=exif)
    assert sanitize_image(src, consented, blur_faces=False) == 0
    assert sanitize_image(src, masked) == len(CASES[case])
    before = cv2.imread(str(consented), cv2.IMREAD_GRAYSCALE)
    after = cv2.imread(str(masked), cv2.IMREAD_GRAYSCALE)
    assert before is not None and after is not None
    for left, top, right, bottom in CASES[case]:
        original = before[top:bottom, left:right]
        blurred = after[top:bottom, left:right]
        assert detail(original) > 8
        assert detail(blurred) < detail(original) * 0.35
    # Yüzün dışındaki arka plan korunmalı, kaynak EXIF bilgisi her iki çıktıda silinmeli.
    assert np.abs(before[:8, :8].astype(float) - after[:8, :8]).mean() < 3
    for path in (masked, consented):
        with Image.open(path) as result:
            assert not result.getexif()


def test_haar_still_works_without_models(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Settings, "local_privacy_models", property(lambda self: None))
    src = tmp_path / "front.png"
    photograph("front").save(src)
    assert sanitize_image(src, tmp_path / "safe.jpg") >= 1


def test_configured_missing_detector_fails_before_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "privacy_model_dir", tmp_path)
    src = tmp_path / "front.png"
    photograph("front").save(src)
    out = tmp_path / "safe.jpg"
    with pytest.raises(ValueError, match="yüz modeli"):
        sanitize_image(src, out)
    assert not out.exists()
