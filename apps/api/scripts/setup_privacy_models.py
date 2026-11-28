"""Sabit sürümlü yerel maskeleme modellerini indirir. Görüşme verisine erişmez."""

import argparse
import hashlib
import shutil
import urllib.request
from pathlib import Path
from tempfile import NamedTemporaryFile

NER = "https://huggingface.co/freyavoice/pii-ner-model/resolve/e4010ec0f0fa034b479dc71d6d2a8d4fa31b1717/"
YUNET = "https://media.githubusercontent.com/media/opencv/opencv_zoo/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_detection_yunet/"
FILES = {
    "model.int8.onnx": (NER, "05a82100273e0b3546d1577977cb807d64453e4d3d865b141d5539eb6270c20e"),
    "tokenizer.json": (NER, "65ef5a17a6dd815398d703d17a66a3ca5e1c87dd89baf69cba64f108f16a3cbd"),
    "config.json": (NER, "7111cce10050808acd9d8b16559844301be3aa500f236a996a391372e7656a98"),
    "face_detection_yunet_2023mar.onnx": (
        YUNET,
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    ),
}


def digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def install(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name, (base, expected) in FILES.items():
        target = directory / name
        if target.is_file() and digest(target) == expected:
            continue
        with NamedTemporaryFile(dir=directory, delete=False) as tmp:
            pending = Path(tmp.name)
        try:
            with (
                urllib.request.urlopen(base + name, timeout=120) as response,
                pending.open("wb") as f,
            ):
                shutil.copyfileobj(response, f)
            if digest(pending) != expected:
                raise ValueError(f"SHA-256 doğrulanamadı: {name}")
            pending.replace(target)
        finally:
            pending.unlink(missing_ok=True)
    print(f"Yerel gizlilik modelleri doğrulandı: {directory}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dir", type=Path, default=Path(__file__).resolve().parents[1] / ".privacy-models"
    )
    install(parser.parse_args().dir)
