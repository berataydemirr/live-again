from io import BytesIO
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core import objectstore, store
from app.core.config import get_settings
from app.main import app
from app.pipeline import image_input, visuals
from app.privacy.text import assert_clean
from app.schemas.models import (
    Consent,
    GenImage,
    Memory,
    MemoryCard,
    MemoryInput,
    Moment,
    Person,
    Relative,
)


def _make_image_bytes(fmt: str = "JPEG", size: tuple[int, int] = (120, 80)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", size, (180, 140, 110)).save(buf, format=fmt)
    return buf.getvalue()


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Person, Memory]:
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    p = store.save_person(
        Person(
            id="p1",
            display_name="Ahmet",
            birth_year=1950,
            hometown="İzmir",
            relatives=[Relative(name="Mehmet", role="kardeşi")],
            sensitive_terms=["Güzelyalı Sokak"],
            consent=Consent(audio=False, likeness=False, research=False),
        )
    )
    m = store.save_memory(Memory(id="m1", person_id=p.id, created_at=store.now()))
    return p, m


def test_validate_image_bytes_valid_and_errors() -> None:
    w, h, fmt = image_input.validate_image_bytes(_make_image_bytes("PNG", (64, 48)), "a.png")
    assert (w, h, fmt) == (64, 48, "PNG")

    with pytest.raises(image_input.ImageValidationError) as empty_exc:
        image_input.validate_image_bytes(b"", "empty.jpg")
    assert empty_exc.value.status_code == 400

    with pytest.raises(image_input.ImageValidationError) as corrupt_exc:
        image_input.validate_image_bytes(b"not-an-image", "bad.jpg")
    assert corrupt_exc.value.status_code == 400

    with pytest.raises(image_input.ImageValidationError) as big_exc:
        image_input.validate_image_bytes(b"x" * (image_input.MAX_IMAGE_BYTES + 1), "big.jpg")
    assert big_exc.value.status_code == 413


def test_validate_image_bytes_rejects_unsupported_format(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(image_input, "ALLOWED_IMAGE_FORMATS", {"PNG"})
    with pytest.raises(image_input.ImageValidationError) as exc:
        image_input.validate_image_bytes(_make_image_bytes("JPEG"), "photo.jpg")
    assert exc.value.status_code == 415


def test_validate_image_caption_and_batch_limits() -> None:
    files = [("a.jpg", _make_image_bytes()), ("b.jpg", _make_image_bytes())]
    assert image_input.resolve_batch_captions(files, ["  Arkadaşım Mehmet ", "Sahil"], "") == [
        "Arkadaşım Mehmet",
        "Sahil",
    ]
    assert image_input.resolve_batch_captions(files, None, "Ortak not") == [
        "Ortak not",
        "Ortak not",
    ]

    assert image_input.resolve_batch_captions(files, None) == ["", ""]

    with pytest.raises(image_input.ImageValidationError) as mismatch_cap:
        image_input.resolve_batch_captions(files, ["Tek"], "")
    assert mismatch_cap.value.status_code == 400

    with pytest.raises(image_input.ImageValidationError) as empty_exc:
        image_input.validate_image_batch([])
    assert empty_exc.value.status_code == 400

    too_many = [(f"f{i}.jpg", _make_image_bytes()) for i in range(image_input.MAX_IMAGE_BATCH + 1)]
    with pytest.raises(image_input.ImageValidationError) as max_exc:
        image_input.validate_image_batch(too_many)
    assert max_exc.value.status_code == 400


def test_vision_prompts_are_kvkk_clean(env: tuple[Person, Memory]) -> None:
    p, _ = env
    assert_clean(image_input.IMAGE_VISION_SYSTEM, p)
    prompt = image_input.build_vision_prompt("place", "1980 yazı sahil")
    assert_clean(prompt, p)
    assert "Mekân" in prompt or "Mekânın" in prompt
    assert "Ailenin fotoğraf notu: 1980 yazı sahil" in prompt


async def test_ingest_image_privacy_caption_and_live_consent(
    env: tuple[Person, Memory], monkeypatch: pytest.MonkeyPatch
) -> None:
    p, _ = env
    uploaded_names: list[str] = []

    async def fake_upload(path: Path) -> str:
        uploaded_names.append(path.name)
        return f"https://fal.invalid/{path.name}"

    monkeypatch.setattr(image_input.client, "upload", fake_upload)
    monkeypatch.setattr(objectstore, "upload", AsyncMock(return_value=None))
    look_mock = AsyncMock(return_value="1980'ler yaz günü taş sokak, Ahmet ve Mehmet.")
    monkeypatch.setattr(image_input, "look", look_mock)

    # Mutating in-memory consent without saving must NOT bypass stored consent=False.
    p.consent.likeness = True
    item = await image_input.ingest_image(
        "m1",
        "eski.jpg",
        _make_image_bytes("JPEG", (200, 100)),
        p,
        caption="Mehmet ile Güzelyalı Sokak önü",
        image_role="place",
    )

    assert uploaded_names and all(n.startswith("temiz_") for n in uploaded_names)
    assert item.image_meta is not None
    assert item.image_meta.blur_applied is True
    assert item.image_meta.exif_stripped is True
    assert item.image_meta.role == "place"
    assert item.image_role == "place"
    assert "Mehmet" in item.caption_local and "Mehmet" not in item.caption_redacted
    assert "Güzelyalı Sokak" not in item.redacted_text
    assert item.findings

    # Varsayılan Consent().likeness False: onay verilmedikçe yüzler bulanıklaştırılır.
    p_default = store.save_person(Person(id="p_def", display_name="Veli"))
    item_def = await image_input.ingest_image(
        "m1",
        "def.jpg",
        _make_image_bytes("JPEG", (200, 100)),
        p_default,
        caption="Sahil fotoğrafı",
    )
    assert item_def.image_meta is not None
    assert item_def.image_meta.blur_applied is True
    assert item_def.image_meta.exif_stripped is True

    # After persisting likeness=True, blur_applied becomes False.
    store.save_person(p)
    item2 = await image_input.ingest_image(
        "m1",
        "eski2.jpg",
        _make_image_bytes("JPEG", (200, 100)),
        p,
        caption="Arkadaşım",
        image_role="person",
    )
    assert item2.image_meta is not None and item2.image_meta.blur_applied is False


async def test_ingest_image_cleans_files_on_failure(
    env: tuple[Person, Memory], monkeypatch: pytest.MonkeyPatch
) -> None:
    p, _ = env
    monkeypatch.setattr(objectstore, "upload", AsyncMock(return_value=None))
    monkeypatch.setattr(
        image_input.client, "upload", AsyncMock(return_value="https://fal.invalid/x.jpg")
    )
    monkeypatch.setattr(image_input, "look", AsyncMock(side_effect=RuntimeError("vision down")))

    with pytest.raises(RuntimeError, match="vision down"):
        await image_input.ingest_image(
            "m1", "fail.jpg", _make_image_bytes(), p, caption="Balkon fotoğrafı"
        )

    assert not list(store.media_dir("m1").iterdir())
    saved = store.get_memory("m1")
    assert saved is not None and saved.inputs == []


async def test_ingest_images_batch_and_delete_input(
    env: tuple[Person, Memory], monkeypatch: pytest.MonkeyPatch
) -> None:
    p, _ = env
    monkeypatch.setattr(objectstore, "upload", AsyncMock(return_value=None))
    monkeypatch.setattr(
        image_input.client, "upload", AsyncMock(return_value="https://fal.invalid/x.jpg")
    )
    monkeypatch.setattr(image_input, "look", AsyncMock(return_value="1970'ler sahil."))

    items = await image_input.ingest_images(
        "m1",
        [("one.jpg", _make_image_bytes()), ("two.png", _make_image_bytes("PNG"))],
        p,
        captions=["Arkadaşım Mehmet", "Kadıköy balkon"],
        image_role="atmosphere",
    )
    assert len(items) == 2
    assert items[0].caption_local == "Arkadaşım Mehmet"
    assert "Mehmet" not in items[0].caption_redacted
    assert items[1].caption_local == "Kadıköy balkon"
    saved = store.get_memory("m1")
    assert saved and len(saved.inputs) == 2

    updated = await image_input.delete_input("m1", items[0].id)
    assert len(updated.inputs) == 1
    assert updated.inputs[0].id == items[1].id
    assert not store.media_path(items[0].file or "").exists()
    assert not store.media_path(items[0].safe_file or "").exists()

    with pytest.raises(KeyError):
        await image_input.delete_input("m1", "nonexistent")


async def test_drafts_and_refine_reference_selection(
    env: tuple[Person, Memory], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    p, m = env
    d = store.media_dir("m1")
    d.mkdir(parents=True, exist_ok=True)
    ref1 = d / "temiz_r1.jpg"
    ref2 = d / "temiz_r2.jpg"
    root = d / "taslak_root.jpg"
    ref1.write_bytes(_make_image_bytes())
    ref2.write_bytes(_make_image_bytes())
    root.write_bytes(_make_image_bytes())

    m.card = MemoryCard(
        title="Sahil",
        era_year=1982,
        place="İzmir",
        moments=[Moment(caption="An", visual_en="1982 Izmir seafront")],
    )
    m.inputs = [
        MemoryInput(
            id="in1",
            kind="image",
            safe_file=store.media_url(ref1),
            image_role="place",
            caption_redacted="Kadıköy iskelesi",
        ),
        MemoryInput(
            id="in2",
            kind="image",
            safe_file=store.media_url(ref2),
            image_role="object",
            caption_redacted="Kahverengi çanta",
        ),
    ]
    m.images = [
        GenImage(
            id="img0",
            kind="draft",
            url=store.media_url(root),
            remote_url="https://fal.invalid/root.jpg",
        )
    ]
    store.save_memory(m)

    assert_clean(image_input.build_draft_ref_prompt(m.inputs, "1982 seafront"), p)
    assert_clean(image_input.build_refine_ref_suffix(m.inputs), p)

    calls: list[tuple[str, dict]] = []

    async def fake_call(mid, model, args, purpose, cost, person, files=None):
        calls.append((model.endpoint, args))
        return {"images": [{"url": "https://fal.invalid/out.jpg"}]}

    async def fake_keep(remote, mid, name, style, blur_level="medium"):
        return f"/media/{mid}/{name}.jpg", f"/media/{mid}/{name}_ham.jpg"

    monkeypatch.setattr(
        visuals.client,
        "upload",
        AsyncMock(side_effect=lambda pth: f"https://fal.invalid/{pth.name}"),
    )
    monkeypatch.setattr(visuals.client, "call", fake_call)
    monkeypatch.setattr(visuals, "_keep", fake_keep)
    monkeypatch.setattr(
        visuals.branching,
        "plan_branches",
        AsyncMock(return_value=[visuals.branching.BranchPlan(label="Tek", edit_tr="masayı ekle")]),
    )

    # 1. drafts with ref_input_ids=[] skips reference edit call
    calls.clear()
    await visuals.drafts(
        "m1", 0, "ruya", 2, p, check_anachronisms=False, with_ambient=False, ref_input_ids=[]
    )
    assert len(calls) == 1

    # 2. drafts with ref_input_ids=["in2"] passes only ref2 and includes its label
    calls.clear()
    await visuals.drafts(
        "m1", 0, "ruya", 2, p, check_anachronisms=False, with_ambient=False, ref_input_ids=["in2"]
    )
    assert len(calls) == 2
    assert calls[1][1]["image_urls"] == ["https://fal.invalid/temiz_r2.jpg"]
    assert "Kahverengi çanta" in calls[1][1]["prompt"]

    # 3. refine with ref_input_ids=None sends only src image
    calls.clear()
    await visuals.refine(
        "m1", "img0", "masayı ekle", p, check_anachronisms=False, with_ambient=False
    )
    assert calls[0][1]["image_urls"] == ["https://fal.invalid/root.jpg"]

    # 4. refine with ref_input_ids=["in1", "in2"] sends [src, ref1, ref2] + labels
    calls.clear()
    await visuals.refine(
        "m1",
        "img0",
        "masayı ekle",
        p,
        check_anachronisms=False,
        with_ambient=False,
        ref_input_ids=["in1", "in2"],
    )
    assert calls[0][1]["image_urls"] == [
        "https://fal.invalid/root.jpg",
        "https://fal.invalid/temiz_r1.jpg",
        "https://fal.invalid/temiz_r2.jpg",
    ]
    assert "Images 2..3" in calls[0][1]["prompt"]
    assert "Kadıköy iskelesi" in calls[0][1]["prompt"]


def test_routes_images_and_delete(
    env: tuple[Person, Memory], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(objectstore, "upload", AsyncMock(return_value=None))
    monkeypatch.setattr(
        image_input.client, "upload", AsyncMock(return_value="https://fal.invalid/x.jpg")
    )
    monkeypatch.setattr(image_input, "look", AsyncMock(return_value="1980'ler balkon."))
    with TestClient(app) as tc:
        bad = tc.post(
            "/api/memories/m1/inputs/images",
            files=[("files", ("bad.jpg", b"not-an-image", "image/jpeg"))],
            data={"captions": "not", "image_role": "place"},
        )
        assert bad.status_code == 400

        mismatch_cap_batch = tc.post(
            "/api/memories/m1/inputs/images",
            files=[
                ("files", ("a.jpg", _make_image_bytes("JPEG"), "image/jpeg")),
                ("files", ("b.png", _make_image_bytes("PNG"), "image/png")),
            ],
            data={"captions": ["Tek açıklama"], "image_role": "place"},
        )
        assert mismatch_cap_batch.status_code == 400

        bad_single = tc.post(
            "/api/memories/m1/inputs/file",
            files={"file": ("bad.jpg", b"not-an-image", "image/jpeg")},
            data={"kind": "image", "caption": "Arkadaşım Mehmet"},
        )
        assert bad_single.status_code == 400

        ok = tc.post(
            "/api/memories/m1/inputs/images",
            files=[
                ("files", ("a.jpg", _make_image_bytes("JPEG"), "image/jpeg")),
                ("files", ("b.png", _make_image_bytes("PNG"), "image/png")),
            ],
            data={
                "captions": ["Arkadaşım Mehmet", "Kadıköy balkon"],
                "image_role": "person",
            },
        )
        assert ok.status_code == 200

        # Poll until background job finishes
        mem_res = tc.get("/api/memories/m1")
        for _ in range(50):
            mem_res = tc.get("/api/memories/m1")
            assert mem_res.status_code == 200
            if mem_res.json().get("jobs", {}).get("girdi", {}).get("status") != "running":
                break
        assert mem_res.status_code == 200
        inputs = mem_res.json()["inputs"]
        assert len(inputs) == 2
        assert inputs[0]["caption_local"] == "Arkadaşım Mehmet"
        assert "Mehmet" not in inputs[0]["caption_redacted"]
        assert inputs[1]["caption_local"] == "Kadıköy balkon"

        del_res = tc.delete(f"/api/memories/m1/inputs/{inputs[0]['id']}")
        assert del_res.status_code == 200
        assert len(del_res.json()["inputs"]) == 1

        missing_del = tc.delete("/api/memories/m1/inputs/does-not-exist")
        assert missing_del.status_code == 404


@pytest.mark.parametrize("batch", [True, False])
def test_import_image_without_caption(
    env: tuple[Person, Memory], monkeypatch: pytest.MonkeyPatch, batch: bool
) -> None:
    monkeypatch.setattr(objectstore, "upload", AsyncMock(return_value=None))
    monkeypatch.setattr(
        image_input.client, "upload", AsyncMock(return_value="https://fal.invalid/photo.jpg")
    )
    monkeypatch.setattr(image_input, "look", AsyncMock(return_value="Bir iskele."))
    photo = ("a.jpg", _make_image_bytes("JPEG"), "image/jpeg")
    with TestClient(app) as tc:
        if batch:
            response = tc.post("/api/memories/m1/inputs/images", files={"files": photo})
        else:
            response = tc.post(
                "/api/memories/m1/inputs/file", files={"file": photo}, data={"kind": "image"}
            )
        assert response.status_code == 200
        saved = response.json()
        for _ in range(100):
            if saved["jobs"]["girdi"]["status"] != "running":
                break
            saved = tc.get("/api/memories/m1").json()
        assert saved["jobs"]["girdi"]["status"] == "done"
        assert saved["inputs"][0]["caption_local"] == ""
        assert saved["inputs"][0]["local_text"] == "Bir iskele."
