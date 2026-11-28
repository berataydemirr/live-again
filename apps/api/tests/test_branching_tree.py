"""Tests for the Hybrid Mind-Stream Memory Tree (Zihin Akışı Ağacı) branching pipeline."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest

from app.integrations.fal.registry import REFINE
from app.pipeline import anachronism, branching, visuals
from app.schemas.models import GenImage, Memory, MemoryCard, Moment


def test_branch_system_prompt_is_kvkk_clean() -> None:
    from app.privacy.text import assert_clean

    assert_clean(branching.BRANCH_SYSTEM, None)


def _setup_visuals_env(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    mem: Memory,
) -> list[tuple[str, dict[str, Any]]]:
    calls: list[tuple[str, dict[str, Any]]] = []
    counter = 0

    @asynccontextmanager
    async def fake_mutate(_mid: str):
        yield mem

    async def fake_call(_mid, model, args, _purpose, _cost, _person=None, _files=None):
        nonlocal counter
        n = int(args.get("num_images", 1))
        calls.append((model.endpoint, args))
        imgs = []
        for _ in range(n):
            counter += 1
            imgs.append({"url": f"https://fal.media/out_{counter}.jpg"})
        return {"images": imgs}

    async def fake_persist(_url: str, _mid: str, name: str) -> str:
        p = tmp_path / f"{name}.jpg"
        p.write_bytes(b"raw")
        return f"/media/{mem.id}/{p.name}"

    async def fake_upload(_path: Path) -> str:
        return "https://fal.media/uploaded.jpg"

    monkeypatch.setattr(visuals.store, "get_memory", lambda _mid: mem)
    monkeypatch.setattr(visuals.store, "mutate", fake_mutate)
    monkeypatch.setattr(visuals.store, "media_path", lambda url: tmp_path / Path(url).name)
    monkeypatch.setattr(visuals.store, "media_url", lambda p: f"/media/{mem.id}/{p.name}")
    monkeypatch.setattr(visuals.dream, "apply", lambda _src, dst, *_a, **_kw: dst.write_bytes(b"d"))
    monkeypatch.setattr(visuals.client, "call", fake_call)
    monkeypatch.setattr(visuals.client, "persist", fake_persist)
    monkeypatch.setattr(visuals.client, "upload", fake_upload)
    return calls


async def test_auto_mode_simple_feedback_single_edit_via_llm(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mem = Memory(
        id="m-tree-1",
        person_id="p1",
        created_at="2026-11-28T00:00:00Z",
        card=MemoryCard(
            title="Kapı",
            era_year=1992,
            place="Kadıköy, İstanbul",
            moments=[Moment(caption="Kapı", visual_en="wooden house door")],
        ),
        images=[
            GenImage(
                id="root1",
                kind="draft",
                moment=0,
                depth=0,
                url="/media/m-tree-1/root1.jpg",
                remote_url="https://fal.media/root1.jpg",
            )
        ],
    )
    calls = _setup_visuals_env(monkeypatch, tmp_path, mem)

    async def fake_llm_one(*_args, **_kwargs) -> str:
        return json.dumps(
            {
                "reason": "Net tek düzenleme",
                "branches": [{"label": "Yeşil kapı", "edit_tr": "kapıyı yeşil yap"}],
            }
        )

    monkeypatch.setattr(branching.llm, "ask", fake_llm_one)

    await visuals.refine(
        "m-tree-1", "root1", "kapı yeşildi", None, check_anachronisms=False, with_ambient=False
    )
    assert len(calls) == 1
    assert calls[0][0] == REFINE.endpoint
    assert calls[0][1]["num_images"] == 1
    assert len(mem.images) == 2
    child = mem.images[1]
    assert child.parent_id == "root1"
    assert child.depth == 1
    assert child.round_id != ""
    assert mem.selected[0] == child.id


async def test_auto_mode_divergent_feedback_creates_parallel_tree_and_audits_all_siblings(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mem = Memory(
        id="m-tree-2",
        person_id="p1",
        created_at="2026-11-28T00:00:00Z",
        card=MemoryCard(
            title="Meydan",
            era_year=1995,
            place="Kızılay, Ankara",
            moments=[Moment(caption="Meydan", visual_en="city square")],
        ),
        images=[
            GenImage(
                id="root1",
                kind="draft",
                moment=0,
                depth=0,
                url="/media/m-tree-2/root1.jpg",
                remote_url="https://fal.media/root1.jpg",
            )
        ],
    )
    calls = _setup_visuals_env(monkeypatch, tmp_path, mem)
    audit_urls: list[str] = []

    async def fake_llm_ask(*_args, **_kwargs) -> str:
        return json.dumps(
            {
                "branches": [
                    {
                        "label": "Soğuk akşam",
                        "edit_tr": "havayı soğuk akşam alacakaranlığına çevir",
                    },
                    {"label": "Puslu sabah", "edit_tr": "havayı puslu sabah ışığına çevir"},
                ]
            }
        )

    async def fake_look(_mid, urls, *_args, **_kwargs) -> str:
        audit_urls.extend(urls)
        return json.dumps({"has_anachronism": False, "issues": [], "fix_prompt_tr": ""})

    monkeypatch.setattr(branching.llm, "ask", fake_llm_ask)
    monkeypatch.setattr(anachronism.llm, "look", fake_look)

    await visuals.refine(
        "m-tree-2",
        "root1",
        "akşam mıydı sabah mıydı emin değilim",
        None,
        check_anachronisms=True,
        with_ambient=False,
    )
    assert len(calls) == 2
    assert len(audit_urls) == 2
    children = mem.images[1:]
    assert len(children) == 2
    assert {c.branch_label for c in children} == {"Soğuk akşam", "Puslu sabah"}
    assert all(c.parent_id == "root1" and c.depth == 1 for c in children)
    assert children[0].round_id == children[1].round_id
    assert 0 not in mem.selected


async def test_forced_multi_variation_uses_native_num_images(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mem = Memory(
        id="m-tree-3",
        person_id="p1",
        created_at="2026-11-28T00:00:00Z",
        card=MemoryCard(
            title="Çay",
            era_year=1993,
            place="Kordon, İzmir",
            moments=[Moment(caption="Çay", visual_en="seaside tea table")],
        ),
        images=[
            GenImage(
                id="root1",
                kind="draft",
                moment=0,
                depth=0,
                url="/media/m-tree-3/root1.jpg",
                remote_url="https://fal.media/root1.jpg",
            )
        ],
    )
    calls = _setup_visuals_env(monkeypatch, tmp_path, mem)

    await visuals.refine(
        "m-tree-3",
        "root1",
        "masaya simit tabağı ekle",
        None,
        check_anachronisms=False,
        mode="single",
        count=3,
        with_ambient=False,
    )
    assert len(calls) == 1
    assert calls[0][1]["num_images"] == 3
    children = mem.images[1:]
    assert len(children) == 3
    assert [c.branch_label for c in children] == ["Seçenek 1", "Seçenek 2", "Seçenek 3"]
    assert 0 not in mem.selected


async def test_nested_tree_branching_from_earlier_node(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mem = Memory(
        id="m-tree-4",
        person_id="p1",
        created_at="2026-11-28T00:00:00Z",
        card=MemoryCard(
            title="Vapur",
            era_year=1991,
            place="Kadıköy, İstanbul",
            moments=[Moment(caption="Vapur", visual_en="ferry pier")],
        ),
        images=[
            GenImage(
                id="root1",
                kind="draft",
                moment=0,
                depth=0,
                url="/media/m-tree-4/root1.jpg",
                remote_url="https://fal.media/root1.jpg",
            )
        ],
    )
    _setup_visuals_env(monkeypatch, tmp_path, mem)

    async def fake_llm_ask(*_args, **_kwargs) -> str:
        return json.dumps(
            {
                "branches": [
                    {"label": "Kış sisi", "edit_tr": "kış sisi ekle"},
                    {"label": "Yağmur", "edit_tr": "hafif yağmur ekle"},
                ]
            }
        )

    monkeypatch.setattr(branching.llm, "ask", fake_llm_ask)
    await visuals.refine(
        "m-tree-4",
        "root1",
        "sisli miydi yağmurlu muydu",
        None,
        check_anachronisms=False,
        with_ambient=False,
    )
    first_choice = mem.images[1]
    assert first_choice.depth == 1

    async def fake_llm_one(*_args, **_kwargs) -> str:
        return json.dumps(
            {
                "reason": "Tek net düzeltme",
                "branches": [
                    {"label": "Vapur bacası", "edit_tr": "vapur bacası daha görünür olsun"}
                ],
            }
        )

    monkeypatch.setattr(branching.llm, "ask", fake_llm_one)
    await visuals.refine(
        "m-tree-4",
        first_choice.id,
        "vapur bacası daha görünür olsun",
        None,
        check_anachronisms=False,
        with_ambient=False,
    )
    leaf = mem.images[-1]
    assert leaf.parent_id == first_choice.id
    assert leaf.depth == 2
    assert mem.selected[0] == leaf.id


async def test_refine_defaults_no_anachronism_audit_caps_to_three_dedups_and_falls_back(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mem = Memory(
        id="m-tree-cap",
        person_id="p1",
        created_at="2026-11-28T00:00:00Z",
        card=MemoryCard(
            title="Meydan",
            era_year=1976,
            place="Taksim, İstanbul",
            moments=[Moment(caption="Meydan", visual_en="1976 Taksim Square")],
        ),
        images=[
            GenImage(
                id="root1",
                kind="draft",
                moment=0,
                depth=0,
                url="/media/m-tree-cap/root1.jpg",
                remote_url="https://fal.media/root1.jpg",
            )
        ],
    )
    _setup_visuals_env(monkeypatch, tmp_path, mem)

    look_called = False

    async def fail_if_look(*_args, **_kwargs) -> str:
        nonlocal look_called
        look_called = True
        return "{}"

    monkeypatch.setattr(anachronism.llm, "look", fail_if_look)

    async def one_soft(*_args, **_kwargs) -> str:
        return json.dumps(
            {
                "reason": "Yumuşak ifade ama tek yönlü",
                "branches": [{"label": "Sıcak hava", "edit_tr": "havayı biraz daha sıcak yap"}],
            }
        )

    monkeypatch.setattr(branching.llm, "ask", one_soft)
    await visuals.refine(
        "m-tree-cap",
        "root1",
        "sanki hava biraz daha sıcaktı",
        None,
        with_ambient=False,
    )
    assert look_called is False
    assert len(mem.images) == 2
    assert not any("Dönem düzeltmesi" in (i.feedback or "") for i in mem.images)

    # 5 branches + duplicate edit_tr -> deduplicated and hard-capped to 3
    async def five_branches_with_dup(*_args, **_kwargs) -> str:
        return json.dumps(
            {
                "branches": [
                    {"label": "Dal 1", "edit_tr": "birinci dal"},
                    {"label": "Dal 1 kopya", "edit_tr": "BİRİNCİ DAL"},
                    {"label": "Dal 2", "edit_tr": "ikinci dal"},
                    {"label": "Dal 3", "edit_tr": "üçüncü dal"},
                    {"label": "Dal 4", "edit_tr": "dördüncü dal"},
                    {"label": "Dal 5", "edit_tr": "beşinci dal"},
                ]
            }
        )

    monkeypatch.setattr(branching.llm, "ask", five_branches_with_dup)
    capped = await branching.plan_branches(
        "m-tree-cap",
        "sabah mı öğle mi akşam mı hatırlamıyorum",
        mem.card,  # type: ignore[arg-type]
        None,
        mode="auto",
        count=None,
    )
    assert len(capped) == 3
    assert [p.edit_tr for p in capped] == ["birinci dal", "ikinci dal", "üçüncü dal"]

    async def raise_llm(*_args, **_kwargs) -> str:
        raise RuntimeError("llm down")

    monkeypatch.setattr(branching.llm, "ask", raise_llm)
    fallback_auto = await branching.plan_branches(
        "m-tree-cap",
        "yağmurlu muydu güneşli miydi",
        mem.card,  # type: ignore[arg-type]
        None,
        mode="auto",
        count=None,
    )
    assert len(fallback_auto) == 1
