"""Her senaryonun maskeleme kontrolü. Dış çağrı yok, CI'da her PR'da çalışır."""

import pytest

from app.privacy.text import redact
from app.schemas.models import Person, PersonIn
from scripts.scenarios import leak_check, load_scenarios

SCENARIOS = load_scenarios()


def test_there_are_enough_scenarios() -> None:
    assert len(SCENARIOS) >= 20


@pytest.mark.parametrize("s", SCENARIOS, ids=[s["id"] for s in SCENARIOS])
def test_nothing_leaks(s: dict) -> None:
    person = Person(id="t", **PersonIn(**s["person"]).model_dump())
    redacted = [redact(i["text"], person).text for i in s["inputs"]]
    assert leak_check(redacted, s["must_not_leak"]) == []


def test_leak_check_uses_word_boundaries() -> None:
    assert leak_check(["1960'ların dönemine ait"], ["Emine"]) == []
    assert leak_check(["Emine'nin kınası"], ["Emine"]) == ["Emine"]
