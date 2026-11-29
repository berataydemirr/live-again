"""Tests for adaptive prompt-strength scorer and impact-ranked 2-option + 'Emin değilim' loop."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core import store
from app.main import app
from app.pipeline import prompt_strength
from app.schemas.models import (
    Memory,
    MemoryCard,
    Moment,
    Person,
    Research,
)


def _setup_sparse(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Person, Memory]:
    from tests.conftest import TEST_USER_ID

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    person = Person(
        id=store.new_id(), owner_id=str(TEST_USER_ID), display_name="Ayşe Yılmaz", birth_year=1955
    )
    store.save_person(person)
    mem = Memory(
        id=store.new_id(),
        person_id=person.id,
        owner_id=str(TEST_USER_ID),
        created_at=store.now(),
        card=MemoryCard(
            title="Eski Bir Gün",
            place="",
            scene="Bir gün dışarıdaydım.",
            moments=[Moment(caption="An", visual_en="a quiet nostalgic view", motion_en="gentle")],
        ),
        research=Research(era_notes_en="cached notes"),
    )
    store.save_memory(mem)
    return person, mem


def test_sparse_card_ranks_questions_by_impact_with_2_options_and_unsure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    person, mem = _setup_sparse(tmp_path, monkeypatch)
    res = prompt_strength.evaluate(mem, person)
    assert res.score == 0
    assert res.ready is False
    assert res.next_question is not None
    assert res.next_question.key == "era"
    assert res.next_question.impact == 25

    impacts = [q.impact for q in res.remaining_questions]
    assert impacts == sorted(impacts, reverse=True)
    for q in res.remaining_questions:
        assert len(q.options) == 2
        assert q.unsure_id == "unsure"
        assert q.unsure_label == "Emin değilim"
    assert [opt.id for opt in res.next_question.options] == ["era_1970", "era_1980"]


async def test_answering_questions_raises_score_and_stops_at_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    person, mem = _setup_sparse(tmp_path, monkeypatch)

    # Answer 1: era (25 pts) -> resets research
    r1 = await prompt_strength.apply_answer(mem.id, "era", "era_1970", person)
    assert r1.score == 25
    assert r1.ready is False
    assert r1.next_question is not None and r1.next_question.key == "setting"
    updated = store.get_memory(mem.id)
    assert updated is not None and updated.card is not None
    assert updated.card.era_year == 1975
    assert updated.research is None

    # Answer 2: setting (25 pts -> 50)
    r2 = await prompt_strength.apply_answer(mem.id, "setting", "setting_outdoor", person)
    assert r2.score == 50
    assert r2.ready is False
    assert r2.next_question is not None and r2.next_question.key == "time_of_day"

    # Answer 3: time_of_day (15 pts -> 65)
    r3 = await prompt_strength.apply_answer(mem.id, "time_of_day", "time_evening", person)
    assert r3.score == 65
    assert r3.ready is False
    assert r3.next_question is not None and r3.next_question.key == "season"

    # Answer 4: season (15 pts -> 80 >= 70 -> ready!)
    r4 = await prompt_strength.apply_answer(mem.id, "season", "season_warm", person)
    assert r4.score == 80
    assert r4.ready is True
    assert r4.next_question is None


async def test_unsure_skips_without_mutating_card_and_caps_at_max_questions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    person, mem = _setup_sparse(tmp_path, monkeypatch)

    r1 = await prompt_strength.apply_answer(mem.id, "era", "unsure", person)
    assert r1.score == 0
    assert r1.answered_count == 1
    assert r1.next_question is not None and r1.next_question.key == "setting"
    m_after = store.get_memory(mem.id)
    assert m_after is not None and m_after.card is not None
    assert m_after.card.era_year is None

    # Exhaust up to MAX_QUESTIONS (4) with unsure -> loop terminates cleanly
    await prompt_strength.apply_answer(mem.id, "setting", "unsure", person)
    await prompt_strength.apply_answer(mem.id, "time_of_day", "unsure", person)
    r4 = await prompt_strength.apply_answer(mem.id, "season", "unsure", person)
    assert r4.answered_count == 4
    assert r4.ready is True
    assert r4.next_question is None


def test_prompt_strength_routes_and_error_handling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.conftest import TEST_USER_ID

    _, mem = _setup_sparse(tmp_path, monkeypatch)
    no_card = Memory(
        id=store.new_id(),
        person_id=mem.person_id,
        owner_id=str(TEST_USER_ID),
        created_at=store.now(),
    )
    store.save_memory(no_card)

    client = TestClient(app)
    assert client.get(f"/api/memories/{no_card.id}/prompt-strength").status_code == 409

    g = client.get(f"/api/memories/{mem.id}/prompt-strength")
    assert g.status_code == 200
    data = g.json()
    assert data["score"] == 0
    assert data["next_question"]["key"] == "era"

    bad = client.post(
        f"/api/memories/{mem.id}/prompt-strength/answer",
        json={"question_key": "era", "option_id": "invalid_opt"},
    )
    assert bad.status_code == 400

    ok = client.post(
        f"/api/memories/{mem.id}/prompt-strength/answer",
        json={"question_key": "era", "option_id": "era_1970"},
    )
    assert ok.status_code == 200
    assert ok.json()["score"] == 25
    assert ok.json()["next_question"]["key"] == "setting"
