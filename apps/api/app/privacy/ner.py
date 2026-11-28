"""Türkçe BERT kişi adlarını yalnızca yerel model dosyaları ve CPU ile bulur."""

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer


@lru_cache(maxsize=1)
def _load(directory: Path) -> tuple[Tokenizer, ort.InferenceSession, set[int]]:
    if not all(
        (directory / name).is_file()
        for name in ("tokenizer.json", "config.json", "model.int8.onnx")
    ):
        raise RuntimeError(
            "Yerel NER dosyaları eksik. setup_privacy_models.py ile kurulumu tamamlayın."
        )
    tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=512, stride=64)
    config = json.loads((directory / "config.json").read_text(encoding="utf-8"))
    people = {int(i) for i, label in config["id2label"].items() if label in ("B-PER", "I-PER")}
    if not people:
        raise ValueError("Yerel NER modelinde kişi etiketi bulunamadı")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    session = ort.InferenceSession(
        str(directory / "model.int8.onnx"), options, providers=["CPUExecutionProvider"]
    )
    return tokenizer, session, people


def person_spans(text: str, directory: Path) -> list[tuple[int, int]]:
    tokenizer, session, people = _load(directory)
    encoded = tokenizer.encode(text)
    spans: set[tuple[int, int]] = set()
    for part in [encoded, *encoded.overflowing]:
        values = {
            "input_ids": part.ids,
            "attention_mask": part.attention_mask,
            "token_type_ids": part.type_ids,
        }
        inputs = {v.name: np.array([values[v.name]], dtype=np.int64) for v in session.get_inputs()}
        logits = np.asarray(session.run(None, inputs)[0])
        for (start, end), label in zip(part.offsets, logits[0].argmax(axis=-1), strict=True):
            if int(label) not in people or not text[start:end].isalpha():
                continue
            # Bir adın tek alt sözcüğü etiketlense bile adın tamamını kapat.
            while start and text[start - 1].isalpha():
                start -= 1
            while end < len(text) and text[end].isalpha():
                end += 1
            follows_stem = start >= 2 and text[start - 1] in "'’" and text[start - 2].isalpha()
            if not follows_stem:
                spans.add((start, end))
    return sorted(spans)
