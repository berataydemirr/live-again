"""Regression tests for bug-hunt fixes across routes, privacy, era/setting, LLM null-safety, and tree."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.core import objectstore, store
from app.core.config import get_settings
from app.main import app
from app.pipeline import anachronism, branching, era, memory, prompt_strength, prompts, tree, video
from app.pipeline.era_glossary import detect_city_key, detect_setting_key
from app.privacy.text import assert_clean, redact
from app.schemas.models import (
    Consent,
    GenImage,
    Memory,
    MemoryCard,
    MemoryInput,
    Moment,
    Person,
)


def _setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Person, Memory]:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    from tests.conftest import TEST_USER_ID

    p = store.save_person(
        Person(
            id="p_bh",
            owner_id=str(TEST_USER_ID),
            display_name="Ahmet Demir",
            birth_year=1955,
            hometown="Atatürk Cad. No: 5, Kadıköy, İstanbul",
            consent=Consent(research=False),
        )
    )
    m = store.save_memory(
        Memory(
            id="m_bh",
            person_id=p.id,
            owner_id=str(TEST_USER_ID),
            created_at=store.now(),
            card=MemoryCard(
                title="Test",
                era_year=1975,
                place="Kadıköy, İstanbul",
                scene="Deniz kenarı",
                moments=[Moment(caption="An", visual_en="pier view", motion_en="gentle waves")],
            ),
            images=[
                GenImage(id="img1", kind="draft", moment=0, url="/media/m_bh/img1.jpg"),
            ],
            selected={0: "img1"},
        )
    )
    return p, m


def test_routes_lock_video_to_short_and_handle_r2_head_select_upload_offset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, m = _setup(tmp_path, monkeypatch)
    m.inputs.append(MemoryInput(id="a" * 32, kind="audio", file="/media/m_bh/missing.webm"))
    store.save_memory(m)

    seen_modes: list[str] = []

    async def fake_anim(*_args, **kwargs):
        seen_modes.append(kwargs.get("duration_mode", ""))

    async def fake_direct(*_args, **kwargs):
        seen_modes.append(kwargs.get("duration_mode", ""))

    monkeypatch.setattr(video, "animate_from_tree", fake_anim)
    monkeypatch.setattr(video, "generate_direct_video", fake_direct)

    class _FakeBody:
        def __init__(self) -> None:
            self.closed = False

        def iter_chunks(self, _size: int):
            yield b"mp3-data"

        def close(self) -> None:
            self.closed = True

    fake_body = _FakeBody()
    monkeypatch.setattr(
        objectstore,
        "open_object",
        lambda _k, _r=None: (fake_body, "audio/mpeg", 8, None),
    )

    with TestClient(app) as tc:
        # 1. Video duration locked to "short" (6s) even when "story30" is requested
        assert (
            tc.post(f"/api/memories/{m.id}/animate", json={"duration_mode": "story30"}).status_code
            == 200
        )
        assert (
            tc.post(
                f"/api/memories/{m.id}/videos/direct", json={"duration_mode": "story30"}
            ).status_code
            == 200
        )
        assert seen_modes == ["short", "short"]

        # 2. upload_offset does not crash with 500 when raw file is missing
        up_uuid = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        assert tc.get(f"/api/memories/{m.id}/uploads/{up_uuid}").json() == 0

        # 3. select returns 404 on unknown memory and 422 on negative moment
        assert (
            tc.post("/api/memories/missing_id/select/0", json={"image_id": "img1"}).status_code
            == 404
        )
        assert (
            tc.post(f"/api/memories/{m.id}/select/-1", json={"image_id": "img1"}).status_code == 422
        )

        # 4. HEAD & GET /api/r2/... work and close botocore StreamingBody
        h = tc.head(f"/api/r2/media/{m.id}/a.mp3")
        assert h.status_code == 200
        assert h.headers["content-type"].startswith("audio/mpeg")
        assert h.headers["accept-ranges"] == "bytes"
        assert fake_body.closed is True

        fake_body.closed = False
        g = tc.get(f"/api/r2/media/{m.id}/a.mp3")
        assert g.status_code == 200
        assert g.content == b"mp3-data"
        assert fake_body.closed is True


def test_era_sanitize_setting_classifier_and_city_markers() -> None:
    assert era.sanitize_place("Atatürk Cad., Kadıköy") == "Kadıköy"
    assert era.sanitize_place("Caferağa Mah. Kadıköy") == "Kadıköy"

    assert detect_setting_key("Moda iskelesinde bekliyorduk") == "coastal_pier"
    assert detect_setting_key("rüzgar esiyordu") is None
    assert detect_setting_key("Bağdat Caddesi") == "street_bazaar"
    assert detect_setting_key("mutfağı sıcak") == "indoor_home"

    assert detect_city_key("İstiklal, İstanbul") == "istanbul"
    assert detect_city_key("Salacak sahili") == "istanbul"


def test_privacy_plural_suffix_and_overlap_merge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    p, _ = _setup(tmp_path, monkeypatch)
    r = redact("Dün Ahmetler geldi", p)
    assert "Ahmetler" not in r.text
    with pytest.raises(ValueError):
        assert_clean("Dün Ahmetler geldi", p)

    # Excluded category ("köy") overlapping with a real person name must NOT bypass assert_clean
    p2 = Person(id="p2", display_name="Pınar", birth_year=1960)
    r2 = redact("Pınar Köyü tarafındaydık", p2)
    assert "Pınar" not in r2.text
    assert any(k.startswith("isim") for k in r2.counts)


async def test_null_safety_in_anachronism_branching_and_vision_research(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    p, m = _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(
        anachronism.llm,
        "look",
        AsyncMock(
            return_value=json.dumps(
                {"has_anachronism": False, "issues": None, "fix_prompt_tr": None}
            )
        ),
    )
    rep = await anachronism.inspect_image(m.id, "https://fal.invalid/x.jpg", m.card, p, ["x.jpg"])  # type: ignore[arg-type]
    assert rep.has_anachronism is False
    assert rep.fix_prompt_tr == ""

    monkeypatch.setattr(
        branching.llm,
        "ask",
        AsyncMock(return_value=json.dumps({"branches": [{"label": None, "edit_tr": None}]})),
    )
    plans = await branching.plan_branches(m.id, "ışığı aç", m.card, p, mode="single")  # type: ignore[arg-type]
    assert len(plans) == 1
    assert plans[0].edit_tr == "ışığı aç"

    monkeypatch.setattr(
        memory,
        "look",
        AsyncMock(return_value=json.dumps({"period_match": "false", "visual_facts_en": None})),
    )
    monkeypatch.setattr(
        memory.period_sources, "download_visual_ref", AsyncMock(return_value=(b"x", ".jpg"))
    )
    monkeypatch.setattr(
        memory.client, "upload", AsyncMock(return_value="https://fal.invalid/r.jpg")
    )
    facts = await memory._inspect_commons_visuals(
        m.id,
        [memory.Source(title="t.jpg", url="https://u", extract="x | VisualRef: https://u/1.jpg")],
        m.card,  # type: ignore[arg-type]
        "Kadıköy",
        p,
    )
    assert facts == ""


def test_prompts_bounds_tree_cycles_and_prompt_strength_hometown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    p, m = _setup(tmp_path, monkeypatch)
    assert m.card is not None
    assert "pier view" in prompts.image_prompt(m.card, 99, "ruya", None)
    assert "gentle waves" in prompts.motion_prompt(m.card, 99)

    # Cyclic parent_id must still appear in roots
    m.images = [
        GenImage(id="a", kind="refine", moment=0, parent_id="b", url="/media/m_bh/a.jpg"),
        GenImage(id="b", kind="refine", moment=0, parent_id="a", url="/media/m_bh/b.jpg"),
    ]
    tr = tree.build_moment_tree(m, 0)
    assert tr.node_count == 2
    assert len(tr.roots) >= 1

    # prompt_strength sanitizes person.hometown when filling missing place
    m.card.place = ""
    store.save_memory(m)
    prompt_strength._apply_option_to_card(m.card, "setting", "setting_outdoor", p)
    assert "Atatürk Cad" not in m.card.place
    assert "Kadıköy" in m.card.place
