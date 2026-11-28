"""Etiketler özgün metindeki her gizli alanı işaretler. Etiketsiz kısımlar korunmalıdır."""

import json
import re
import socket
from collections import Counter
from pathlib import Path

import pytest

from app.core.config import Settings, get_settings
from app.privacy.text import Mask, assert_clean, redact
from app.schemas.models import Person, Relative

FIXTURES = Path(__file__).parent / "fixtures" / "privacy_interviews.jsonl"
ANNOTATION = re.compile(r"\[\[(\w+)\|([^\]]+)\]\]")
CRITICAL = {"tc", "telefon", "kasa"}


def unmark(marked: str) -> tuple[str, list[tuple[int, int, str]]]:
    chunks = []
    labels = []
    offset = last = 0
    for match in ANNOTATION.finditer(marked):
        prefix = marked[last : match.start()]
        chunks.extend([prefix, match[2]])
        offset += len(prefix)
        labels.append((offset, offset + len(match[2]), match[1]))
        offset += len(match[2])
        last = match.end()
    chunks.append(marked[last:])
    plain = "".join(chunks)
    assert "[[" not in plain and "]]" not in plain
    return plain, labels


def mismatches(text: str, expected: list[tuple[int, int, str]], predicted: list[Mask]):
    gold = set()
    covered = set()
    for start, end, _ in expected:
        gold.update(range(start, end))
    for span in predicted:
        covered.update(range(span.start, span.end))
    misses = [
        (start, end, kind)
        for start, end, kind in expected
        if any(i not in covered and text[i].isalnum() for i in range(start, end))
    ]
    extras = [
        span
        for span in predicted
        if any(i not in gold and text[i].isalnum() for i in range(span.start, span.end))
    ]
    return misses, extras


@pytest.mark.parametrize("use_ner", [False, True], ids=["rules", "offline-ner"])
def test_interview_corpus(use_ner, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    if use_ner and get_settings().local_privacy_models is None:
        pytest.skip("Gerçek NER karşılaştırması için scripts/setup_privacy_models.py çalıştırın")
    if not use_ner:
        monkeypatch.setattr(Settings, "local_privacy_models", property(lambda self: None))

    def no_connection(*args, **kwargs):
        pytest.fail("Görüşme değerlendirmesi ağ bağlantısı açtı")

    monkeypatch.setattr(socket.socket, "connect", no_connection)

    rows = [json.loads(line) for line in FIXTURES.read_text(encoding="utf-8").splitlines()]
    assert len({r["id"] for r in rows}) == len(rows) >= 30
    total: Counter[str] = Counter()
    missed: Counter[str] = Counter()
    leaks, excess, alarms, exposed = [], [], [], []
    for row in rows:
        person = Person(
            id="fixture",
            display_name=row["name"],
            relatives=[Relative(name=k, role=v) for k, v in row.get("relatives", {}).items()],
            sensitive_terms=row.get("terms", []),
        )
        text, labels = unmark(row["text"])
        result = redact(text, person)
        total.update(kind for _, _, kind in labels)
        absent, extra = mismatches(text, labels, result.spans)
        # Konum bilgisinden bağımsız olarak dışarı çıkacak gerçek dizgiyi de denetle.
        for start, end, kind in labels:
            if kind in CRITICAL | {"asr"}:
                while end < len(text) and text[end].isalpha():
                    end += 1
                literal = text[start:end]
                if re.search(rf"(?<!\w){re.escape(literal)}(?!\w)", result.text, re.I):
                    exposed.append(f"{row['id']} / {kind} / {literal}")
        for start, end, kind in absent:
            missed[kind] += 1
            leaks.append(f"{row['id']} / {kind} / {text[start:end]}")
        excess.extend(f"{row['id']} / {text[s.start : s.end]}" for s in extra)
        try:
            assert_clean(result.text if labels else text, person)
        except ValueError:
            if not absent:
                alarms.append(row["id"])
    with capsys.disabled():
        print(
            f"\nMaskeleme ({'yerel NER' if use_ner else 'kurallar'}), {len(rows)} kurgusal görüşme"
        )
        for k, n in sorted(total.items()):
            print(f"  {k:8} yakalanan {n - missed[k]}/{n}   recall={(n - missed[k]) / n:.1%}")
        print(
            f"  Kaçırma {missed.total()}/{total.total()} ({missed.total() / total.total():.1%}). Gereksiz maske {len(excess)}. Son kontrol yanlış alarmı {len(alarms)}."
        )
        for label, findings in (
            ("Kaçan", leaks),
            ("Fazla", excess),
            ("Yanlış alarm", alarms),
            ("Çıktıda kritik değer", exposed),
        ):
            for item in findings:
                print(f"    {label}: {item}")
    assert CRITICAL <= total.keys()
    assert all(missed[k] == 0 for k in CRITICAL | {"asr"}), leaks
    assert not exposed, exposed
    assert not alarms, alarms
    # Sabit görüşme kümesinde yeni kaçak veya aşırı maskeleme bir gerilemedir.
    assert len(leaks) <= (1 if use_ner else 6), leaks
    assert len(excess) <= (3 if use_ner else 1), excess


def test_scoring_counts_partial_leaks_repeated_names_and_excess() -> None:
    text, gold = unmark("[[kisi|Suna]] geldi. [[kisi|Suna Kara]] gitti.")
    spans = [Mask(0, 10, "test", "[İSİM]"), Mask(12, 16, "test", "[İSİM]")]
    missing, extra = mismatches(text, gold, spans)
    assert [text[a:b] for a, b, _ in missing] == ["Suna Kara"]
    assert extra == spans[:1]
