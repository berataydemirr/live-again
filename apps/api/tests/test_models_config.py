"""Unit tests for fal model registry and visuals payload shapes."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest

from app.integrations.fal import client as fal_client_wrapper
from app.integrations.fal.registry import DRAFT, LLM, REFINE, VIDEO, VISION, estimate
from app.pipeline import visuals
from app.schemas.models import GenImage, Memory, MemoryCard, Moment


def test_registry_endpoints_and_estimates() -> None:
    assert DRAFT.endpoint == "google/nano-banana-2.1"
    assert REFINE.endpoint == "google/nano-banana-2.1/edit"
    assert VIDEO.endpoint == "minimax/h3-max-turbo/image-to-video"
    assert estimate("draft", count=2) == pytest.approx(0.08)
    assert estimate("refine") == pytest.approx(0.04)
    assert estimate("refine", count=2) == pytest.approx(0.08)
    assert estimate("video") == pytest.approx(0.01875 * 6.6)


def test_visuals_payloads(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    mem = Memory(
        id="m1",
        person_id="p1",
        created_at="2026-11-28T00:00:00Z",
        card=MemoryCard(
            title="Eski Balkon",
            era_year=1975,
            moments=[
                Moment(caption="Çay", visual_en="warm balcony tea", motion_en="gentle breeze")
            ],
        ),
        images=[
            GenImage(
                id="img1",
                kind="draft",
                moment=0,
                url="/media/m1/taslak_img1.jpg",
                remote_url="https://fal.media/taslak_img1.jpg",
            )
        ],
    )
    calls: list[tuple[str, dict[str, Any]]] = []

    @asynccontextmanager
    async def fake_mutate(_mid: str):
        yield mem

    async def fake_call(_mid, model, args, _purpose, _cost, _person=None, _files=None):
        calls.append((model.endpoint, args))
        if model.endpoint == VIDEO.endpoint:
            return {"video": {"url": "https://fal.media/out.mp4"}}
        return {"images": [{"url": "https://fal.media/out.jpg"}]}

    async def fake_persist(_url: str, _mid: str, name: str, **_kwargs: Any) -> str:
        p = tmp_path / f"{name}.jpg"
        p.write_bytes(b"x")
        return f"/media/m1/{p.name}"

    async def fake_upload(_path: Path) -> str:
        return "https://fal.media/uploaded.jpg"

    soften_calls: list[tuple[str, str]] = []

    def fake_soften_video(_src: Path, dst: Path, style: str, blur_level: str) -> int:
        soften_calls.append((style, blur_level))
        dst.write_bytes(b"soft-video")
        return 0

    monkeypatch.setattr(visuals.store, "get_memory", lambda _mid: mem)
    monkeypatch.setattr(visuals.store, "mutate", fake_mutate)
    monkeypatch.setattr(visuals.store, "media_path", lambda url: tmp_path / Path(url).name)
    monkeypatch.setattr(visuals.store, "media_url", lambda p: f"/media/m1/{p.name}")
    monkeypatch.setattr(visuals.dream, "apply", lambda _src, out, *_args: out.write_bytes(b"d"))
    monkeypatch.setattr(visuals.dream, "soften_video", fake_soften_video)
    monkeypatch.setattr(visuals.client, "call", fake_call)
    monkeypatch.setattr(visuals.client, "persist", fake_persist)
    monkeypatch.setattr(visuals.client, "upload", fake_upload)

    asyncio.run(
        visuals.drafts("m1", 0, "ruya", 2, None, check_anachronisms=False, with_ambient=False)
    )
    draft_ep, draft_args = calls[-1]
    assert draft_ep == "google/nano-banana-2.1"
    assert draft_args["aspect_ratio"] == "16:9"
    assert draft_args["resolution"] == "1K"
    assert draft_args["num_images"] == 2
    assert draft_args["output_format"] == "jpeg"
    assert "image_size" not in draft_args

    asyncio.run(
        visuals.refine(
            "m1", "img1", "kapı yeşildi", None, check_anachronisms=False, with_ambient=False
        )
    )
    ref_ep, ref_args = calls[-1]
    assert ref_ep == "google/nano-banana-2.1/edit"
    assert ref_args["image_urls"] == ["https://fal.media/taslak_img1.jpg"]
    assert ref_args["num_images"] == 1
    assert ref_args["aspect_ratio"] == "16:9"
    assert ref_args["resolution"] == "1K"

    (tmp_path / "taslak_img1.jpg").write_bytes(b"src")
    asyncio.run(visuals.animate("m1", "img1", None, with_ambient=False))
    vid_ep, vid_args = calls[-1]
    assert vid_ep == "minimax/h3-max-turbo/image-to-video"
    assert vid_args["image_url"] == "https://fal.media/uploaded.jpg"
    assert vid_args["resolution"] == "768P"
    assert vid_args["prompt_expansion_mode"] == "disabled"
    assert vid_args["duration"] == 6
    assert soften_calls == [("ruya", "medium")]


async def test_client_routes_llm_and_vision_to_run_async(monkeypatch: pytest.MonkeyPatch) -> None:
    mem = Memory(id="m-cli-1", person_id="p1", created_at="2026-11-28T00:00:00Z")
    run_calls: list[str] = []

    @asynccontextmanager
    async def fake_mutate(_mid: str):
        yield mem

    async def fake_run_async(endpoint: str, arguments: dict[str, Any]) -> dict[str, Any]:
        _ = arguments
        run_calls.append(endpoint)
        return {"output": "ok"}

    async def fail_submit(*_args, **_kwargs):
        raise AssertionError("submit_async must not be used for LLM/VISION")

    monkeypatch.setenv("FAL_KEY", "test-key")
    monkeypatch.setattr(fal_client_wrapper.store, "mutate", fake_mutate)
    monkeypatch.setattr(fal_client_wrapper.fal_client, "run_async", fake_run_async)
    monkeypatch.setattr(fal_client_wrapper.fal_client, "submit_async", fail_submit)

    res_llm = await fal_client_wrapper.call("m-cli-1", LLM, {"prompt": "hi"}, "test", 0.01)
    res_vis = await fal_client_wrapper.call("m-cli-1", VISION, {"prompt": "look"}, "test", 0.01)
    assert res_llm == {"output": "ok"}
    assert res_vis == {"output": "ok"}
    assert run_calls == [LLM.endpoint, VISION.endpoint]


async def test_client_cancels_remote_handle_on_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    mem = Memory(id="m-cli-2", person_id="p1", created_at="2026-11-28T00:00:00Z")

    @asynccontextmanager
    async def fake_mutate(_mid: str):
        yield mem

    class FakeHandle:
        def __init__(self) -> None:
            self.cancelled = False

        async def get(self) -> dict[str, Any]:
            await asyncio.sleep(5.0)
            return {}

        async def cancel(self) -> None:
            self.cancelled = True

    handle = FakeHandle()

    async def fake_submit(_endpoint: str, arguments: dict[str, Any]) -> FakeHandle:
        _ = arguments
        return handle

    monkeypatch.setenv("FAL_KEY", "test-key")
    monkeypatch.setattr(fal_client_wrapper.store, "mutate", fake_mutate)
    monkeypatch.setattr(fal_client_wrapper.fal_client, "submit_async", fake_submit)

    with pytest.raises(TimeoutError):
        await fal_client_wrapper.call(
            "m-cli-2", DRAFT, {"prompt": "hi"}, "test", 0.04, timeout_seconds=0.02
        )
    assert handle.cancelled is True


async def test_client_cancels_remote_handle_on_cancelled_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mem = Memory(id="m-cli-3", person_id="p1", created_at="2026-11-28T00:00:00Z")

    @asynccontextmanager
    async def fake_mutate(_mid: str):
        yield mem

    class FakeHandle:
        def __init__(self) -> None:
            self.cancelled = False
            self.started = asyncio.Event()

        async def get(self) -> dict[str, Any]:
            self.started.set()
            await asyncio.sleep(5.0)
            return {}

        async def cancel(self) -> None:
            self.cancelled = True

    handle = FakeHandle()

    async def fake_submit(_endpoint: str, arguments: dict[str, Any]) -> FakeHandle:
        _ = arguments
        return handle

    monkeypatch.setenv("FAL_KEY", "test-key")
    monkeypatch.setattr(fal_client_wrapper.store, "mutate", fake_mutate)
    monkeypatch.setattr(fal_client_wrapper.fal_client, "submit_async", fake_submit)

    task = asyncio.create_task(
        fal_client_wrapper.call("m-cli-3", REFINE, {"prompt": "hi"}, "test", 0.04)
    )
    await handle.started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert handle.cancelled is True
