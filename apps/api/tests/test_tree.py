from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.core import store
from app.core.config import get_settings
from app.main import app
from app.pipeline import branching, tree, visuals
from app.privacy.text import assert_clean
from app.schemas.models import (
    Consent,
    GenImage,
    Memory,
    MemoryCard,
    Moment,
    Person,
    Relative,
)


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Person, Memory]:
    from tests.conftest import TEST_USER_ID

    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    p = store.save_person(
        Person(
            id="p_tree",
            owner_id=str(TEST_USER_ID),
            display_name="Hasan",
            birth_year=1950,
            hometown="İzmir",
            relatives=[Relative(name="Mehmet", role="arkadaşı")],
            sensitive_terms=["Moda Caddesi"],
            consent=Consent(audio=False, likeness=False, research=False),
        )
    )
    m = Memory(
        id="m_tree",
        person_id=p.id,
        owner_id=str(TEST_USER_ID),
        created_at=store.now(),
        card=MemoryCard(
            title="Vapur",
            era_year=1988,
            place="İstanbul, Kadıköy",
            scene="Vapurda çay keyfi.",
            moments=[Moment(caption="An 1", visual_en="1988 Istanbul ferry")],
        ),
        images=[
            GenImage(id="root", kind="draft", moment=0, depth=0, url="/media/m_tree/root.jpg"),
            GenImage(
                id="b1",
                kind="refine",
                moment=0,
                parent_id="root",
                round_id="r1",
                branch_label="Güneşli",
                feedback="Güneşli olsun",
                depth=1,
                url="/media/m_tree/b1.jpg",
            ),
            GenImage(
                id="b2",
                kind="refine",
                moment=0,
                parent_id="root",
                round_id="r1",
                branch_label="Fırtınalı",
                feedback="Mehmet ile Moda Caddesi tarafında yağmur yağsın",
                depth=1,
                url="/media/m_tree/b2.jpg",
            ),
            GenImage(
                id="b2_e1",
                kind="refine",
                moment=0,
                parent_id="b2",
                round_id="r2",
                branch_label="Çay Bardağı",
                feedback="İnce belli çay bardağı ekle",
                depth=2,
                url="/media/m_tree/b2_e1.jpg",
            ),
            GenImage(
                id="m1_root",
                kind="draft",
                moment=1,
                depth=0,
                url="/media/m_tree/m1_root.jpg",
            ),
        ],
        selected={0: "b2_e1"},
    )
    store.save_memory(m)
    return p, m


def test_get_lineage_and_cycle_guard(env: tuple[Person, Memory]) -> None:
    _, m = env
    assert [n.id for n in tree.get_lineage(m, "b2_e1")] == ["root", "b2", "b2_e1"]
    assert tree.get_lineage(m, "missing") == []

    # Introduce cycle defensively and confirm termination
    m.images[0].parent_id = "b2_e1"
    lineage = tree.get_lineage(m, "b2_e1")
    assert len(lineage) == 3


def test_branch_context_is_kvkk_clean(env: tuple[Person, Memory]) -> None:
    p, m = env
    assert tree.branch_context(m, "root", p) == ""
    ctx = tree.branch_context(m, "b2_e1", p)
    assert "Fırtınalı" in ctx
    assert "Çay Bardağı" in ctx
    assert "Mehmet" not in ctx
    assert "Moda Caddesi" not in ctx
    assert_clean(ctx, p)


def test_build_memory_tree_active_path_and_pending_choices(env: tuple[Person, Memory]) -> None:
    _, m = env
    full = tree.build_memory_tree(m)
    assert [mt.moment for mt in full.moments] == [0, 1]

    m0 = full.moments[0]
    assert m0.selected_id == "b2_e1"
    assert m0.active_path_ids == ["root", "b2", "b2_e1"]
    assert m0.pending_choice_ids == []
    assert m0.node_count == 4
    assert len(m0.roots) == 1
    assert m0.roots[0].on_active_path is True
    assert m0.roots[0].is_selected is False
    b2_node = m0.roots[0].children[1]
    assert b2_node.image.id == "b2"
    assert b2_node.on_active_path is True
    assert b2_node.children[0].is_selected is True

    # Add a new unpicked 2-branch round under b2_e1 -> pending_choice_ids populated
    m.images.extend(
        [
            GenImage(
                id="b3_1",
                kind="refine",
                moment=0,
                parent_id="b2_e1",
                round_id="r3",
                branch_label="Seçenek A",
                depth=3,
                url="/media/m_tree/b3_1.jpg",
            ),
            GenImage(
                id="b3_2",
                kind="refine",
                moment=0,
                parent_id="b2_e1",
                round_id="r3",
                branch_label="Seçenek B",
                depth=3,
                url="/media/m_tree/b3_2.jpg",
            ),
        ]
    )
    m0_pending = tree.build_moment_tree(m, 0)
    assert m0_pending.pending_round_id == "r3"
    assert m0_pending.pending_choice_ids == ["b3_1", "b3_2"]


def test_resolve_target_image_enforces_pending_choice(env: tuple[Person, Memory]) -> None:
    _, m = env
    assert tree.resolve_target_image(m, None, 0).id == "b2_e1"
    assert tree.resolve_target_image(m, "b1", 0).id == "b1"

    m.images.extend(
        [
            GenImage(
                id="b3_1",
                kind="refine",
                moment=0,
                parent_id="b2_e1",
                round_id="r3",
                depth=3,
                url="/media/m_tree/b3_1.jpg",
            ),
            GenImage(
                id="b3_2",
                kind="refine",
                moment=0,
                parent_id="b2_e1",
                round_id="r3",
                depth=3,
                url="/media/m_tree/b3_2.jpg",
            ),
        ]
    )
    with pytest.raises(ValueError, match="bekleyen alternatif"):
        tree.resolve_target_image(m, None, 0)


async def test_refine_passes_lineage_context_to_branch_planner(
    env: tuple[Person, Memory], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    p, _ = env
    d = store.media_dir("m_tree")
    d.mkdir(parents=True, exist_ok=True)
    (d / "b2_e1.jpg").write_bytes(b"fake")

    seen: list[str] = []

    async def fake_plan(mid, fb, card, person, mode="auto", count=None, lineage_context=""):
        seen.append(lineage_context)
        return [branching.BranchPlan(label="Martı", edit_tr="martı ekle")]

    monkeypatch.setattr(visuals.branching, "plan_branches", fake_plan)
    monkeypatch.setattr(
        visuals.client, "upload", AsyncMock(return_value="https://fal.invalid/b2_e1.jpg")
    )
    monkeypatch.setattr(
        visuals.client,
        "call",
        AsyncMock(return_value={"images": [{"url": "https://fal.invalid/out.jpg"}]}),
    )
    monkeypatch.setattr(
        visuals,
        "_keep",
        AsyncMock(return_value=("/media/m_tree/out.jpg", "/media/m_tree/out_ham.jpg")),
    )

    await visuals.refine(
        "m_tree",
        None,
        "martı ekle",
        p,
        check_anachronisms=False,
        with_ambient=False,
        moment=0,
    )
    assert len(seen) == 1
    assert "Fırtınalı" in seen[0] and "Çay Bardağı" in seen[0]
    assert "Mehmet" not in seen[0] and "Moda Caddesi" not in seen[0]


def test_tree_and_selection_routes(
    env: tuple[Person, Memory], monkeypatch: pytest.MonkeyPatch
) -> None:
    with TestClient(app) as tc:
        res_all = tc.get("/api/memories/m_tree/tree")
        assert res_all.status_code == 200
        assert len(res_all.json()["moments"]) == 2

        res_m0 = tc.get("/api/memories/m_tree/tree?moment=0")
        assert res_m0.status_code == 200
        assert res_m0.json()["moments"][0]["active_path_ids"] == ["root", "b2", "b2_e1"]

        bad_missing = tc.post("/api/memories/m_tree/select/0", json={"image_id": "nope"})
        assert bad_missing.status_code == 404

        bad_moment = tc.post("/api/memories/m_tree/select/0", json={"image_id": "m1_root"})
        assert bad_moment.status_code == 400

        ok_sel = tc.post("/api/memories/m_tree/select/0", json={"image_id": "b1"})
        assert ok_sel.status_code == 200
        assert ok_sel.json()["selected"]["0"] == "b1"

        # Add pending multi-branch round -> refine with image_id=None returns 400
        m = store.get_memory("m_tree")
        assert m is not None
        m.images.extend(
            [
                GenImage(
                    id="p1_a",
                    kind="refine",
                    moment=0,
                    parent_id="b1",
                    round_id="r_p",
                    depth=2,
                    url="/media/m_tree/p1_a.jpg",
                ),
                GenImage(
                    id="p1_b",
                    kind="refine",
                    moment=0,
                    parent_id="b1",
                    round_id="r_p",
                    depth=2,
                    url="/media/m_tree/p1_b.jpg",
                ),
            ]
        )
        store.save_memory(m)
        blocked = tc.post("/api/memories/m_tree/refine", json={"feedback": "şapka ekle"})
        assert blocked.status_code == 400

        # Selecting p1_b unblocks refine with image_id=None
        assert (
            tc.post("/api/memories/m_tree/select/0", json={"image_id": "p1_b"}).status_code == 200
        )
        monkeypatch.setattr(visuals, "refine", AsyncMock(return_value=None))
        ok_ref = tc.post("/api/memories/m_tree/refine", json={"feedback": "şapka ekle"})
        assert ok_ref.status_code == 200
