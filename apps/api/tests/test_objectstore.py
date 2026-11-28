"""R2 katmanı birim testleri. Gerçek R2 kullanılmaz; boto3 ve httpx sahte edilir."""

from pathlib import Path

import pytest

from app.core import objectstore, store
from app.core.config import get_settings
from app.schemas.models import Memory

BASE = "https://pub-ornek.r2.dev"

R2_ENV = {
    "R2_ACCOUNT_ID": "acc",
    "R2_ACCESS_KEY_ID": "key",
    "R2_SECRET_ACCESS_KEY": "secret",
    "R2_BUCKET": "kova",
    "R2_PUBLIC_BASE": BASE,
}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


@pytest.fixture
def r2(env, monkeypatch):
    for k, v in R2_ENV.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _memory(mid: str) -> None:
    store.save_memory(Memory(id=mid, person_id="p", created_at=store.now()))


def _file(base: Path, mid: str, name: str, content: bytes = b"icerik") -> Path:
    p = base / "media" / mid / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(content)
    return p


async def test_kapaliyken_hicbir_sey_yapilmaz(env) -> None:
    assert not objectstore.configured()
    p = _file(env, "m1", "a.jpg")
    assert await objectstore.upload(p, "m1", "deneme") is None


def test_mutlak_url_yerel_yola_eslenir(env) -> None:
    assert (
        store.media_path(f"{BASE}/media/m1/taslak_1.jpg") == env / "media" / "m1" / "taslak_1.jpg"
    )
    assert store.media_path("/media/m1/taslak_1.jpg") == env / "media" / "m1" / "taslak_1.jpg"


async def test_r2_acikken_yukler_ve_egress_yazar(env, r2, monkeypatch) -> None:
    uploaded: dict[str, tuple[str, bytes]] = {}

    class FakeS3:
        def upload_file(self, path: str, bucket: str, key: str) -> None:
            uploaded[key] = (bucket, Path(path).read_bytes())

    monkeypatch.setattr(objectstore, "_client", lambda: FakeS3())
    _memory("m1")
    p = _file(env, "m1", "taslak_1.jpg")
    url = await objectstore.upload(p, "m1", "Taslak arşivi")
    assert url == f"{BASE}/media/m1/taslak_1.jpg"
    assert uploaded == {"media/m1/taslak_1.jpg": ("kova", b"icerik")}
    m = store.get_memory("m1")
    assert m is not None and len(m.egress) == 1
    e = m.egress[0]
    assert (
        e.endpoint == "r2://kova" and e.purpose == "Taslak arşivi" and e.files == ["taslak_1.jpg"]
    )
    assert e.cost_usd == 0


async def test_kayit_yoksa_egress_sessiz_atlanir(env, r2, monkeypatch) -> None:
    class FakeS3:
        def upload_file(self, path: str, bucket: str, key: str) -> None:
            pass

    monkeypatch.setattr(objectstore, "_client", lambda: FakeS3())
    p = _file(env, "yok", "a.jpg")
    assert await objectstore.upload(p, "yok", "deneme") == f"{BASE}/media/yok/a.jpg"


async def test_ensure_local_yerelde_varsa_indirmez(env) -> None:
    p = _file(env, "m1", "x.jpg", b"yerel")
    assert await objectstore.ensure_local("/media/m1/x.jpg") == p


async def test_ensure_local_uzaktan_indirir(r2, monkeypatch) -> None:
    class FakeResp:
        content = b"uzak"

        def raise_for_status(self) -> None:
            pass

    class FakeClient:
        def __init__(self, *a: object, **k: object) -> None:
            pass

        async def __aenter__(self) -> "FakeClient":
            return self

        async def __aexit__(self, *a: object) -> None:
            return None

        async def get(self, url: str) -> FakeResp:
            return FakeResp()

    monkeypatch.setattr(objectstore.httpx, "AsyncClient", FakeClient)
    p = await objectstore.ensure_local(f"{BASE}/media/m1/y.jpg")
    assert p.read_bytes() == b"uzak"


async def test_ensure_local_bulamazsa_hata(env) -> None:
    with pytest.raises(FileNotFoundError):
        await objectstore.ensure_local("/media/m1/yok.jpg")
