"""Çok kaynaklı dönem ve görsel referans yardımcıları (Wikimedia Commons ve arşiv işaretleri)."""

from __future__ import annotations

import asyncio
import json
import re
import urllib.parse
import urllib.request
from typing import Any

from app.pipeline.era_glossary import detect_city_key, nearest_decade
from app.schemas.models import Source

UA = "live-again/0.1 (family memory app prototype)"
ALLOWED_LICENSES = ("cc0", "public domain", "pd", "cc by", "cc-by")
_HTML_TAG = re.compile(r"<[^>]+>")
_YEAR_RE = re.compile(r"\b(19\d{2}|20[0-2]\d)\b")
_VISUAL_REF_RE = re.compile(r"\|\s*VisualRef:\s*(https?://\S+)")


def _commons_get(params: dict[str, Any]) -> dict[str, Any]:
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(
        {**params, "format": "json"}
    )
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def _is_open_license(license_name: str) -> bool:
    low = license_name.lower()
    return any(tok in low for tok in ALLOWED_LICENSES)


def _extract_year_hint(title: str, desc: str, meta: dict[str, Any]) -> int | None:
    """Commons üst verisi, başlık ya da açıklamadan 4 haneli yıl ipucu (1900..2029) çıkarır."""
    dt = _HTML_TAG.sub("", str((meta.get("DateTimeOriginal") or {}).get("value", "")))
    for candidate in (dt, title, desc):
        m = _YEAR_RE.search(candidate)
        if m:
            return int(m.group(1))
    return None


def build_commons_queries(place: str, era_year: int | None, card_queries: list[str]) -> list[str]:
    """Yer, yıl ve kart sorgularından en fazla 3 döneme yönelik Commons sorgusu kurar."""
    out: list[str] = []
    seen: set[str] = set()

    def _add(q: str) -> None:
        clean = " ".join(q.split()).strip()
        low = clean.lower()
        if clean and low not in seen:
            seen.add(low)
            out.append(clean)

    for q in card_queries:
        _add(q)

    place_head = place.split(",")[0].strip() if place else ""
    decade = nearest_decade(era_year)
    if place_head and decade:
        _add(f"{place_head} {decade}s")
        _add(f"{place_head} historic")
    elif place_head:
        _add(f"{place_head} historic")
    return out[:3]


def _search_commons(queries: list[str], limit: int, target_year: int | None = None) -> list[Source]:
    candidates: list[tuple[tuple[int, int, int], Source]] = []
    seen: set[str] = set()
    for q in queries[:3]:
        try:
            data = _commons_get(
                {
                    "action": "query",
                    "generator": "search",
                    "gsrnamespace": 6,
                    "gsrsearch": f"{q} filetype:bitmap",
                    "gsrlimit": limit,
                    "prop": "imageinfo",
                    "iiprop": "url|mime|extmetadata",
                    "iiurlwidth": 1024,
                }
            )
        except Exception:
            continue

        pages = data.get("query", {}).get("pages", {}).values()
        for p in pages:
            infos = p.get("imageinfo") or []
            if not infos:
                continue
            info = infos[0]
            mime = str(info.get("mime", ""))
            if not mime.startswith("image/"):
                continue
            meta = info.get("extmetadata") or {}
            lic = str((meta.get("LicenseShortName") or {}).get("value", ""))
            if not _is_open_license(lic):
                continue
            desc = _HTML_TAG.sub(
                "", str((meta.get("ImageDescription") or {}).get("value", ""))
            ).strip()
            page_url = str(info.get("descriptionurl") or info.get("url") or "")
            thumb_url = str(info.get("thumburl") or info.get("url") or "")
            if not page_url or page_url in seen:
                continue
            title = str(p.get("title", "Wikimedia Commons")).removeprefix("File:")
            img_year = _extract_year_hint(title, desc, meta)
            if (
                target_year is not None
                and img_year is not None
                and img_year >= 2005
                and img_year > target_year + 15
            ):
                continue
            seen.add(page_url)
            snippet = f"Wikimedia Commons ({lic}): {desc[:300]}"
            if thumb_url:
                snippet += f" | VisualRef: {thumb_url}"
            if target_year is not None and img_year is not None:
                diff = abs(img_year - target_year)
                rank = (0 if diff <= 12 else 2, diff, len(candidates))
            else:
                rank = (1, 999, len(candidates))
            candidates.append((rank, Source(title=title, url=page_url, extract=snippet)))
    candidates.sort(key=lambda item: item[0])
    return [src for _, src in candidates[:6]]


async def search_commons_photos(
    queries: list[str], limit: int = 3, target_year: int | None = None
) -> list[Source]:
    """Wikimedia Commons'ta açık lisanslı (CC0/PD/CC-BY) dönem fotoğrafları arar."""
    return await asyncio.to_thread(_search_commons, queries, limit, target_year)


def extract_visual_refs(sources: list[Source], max_refs: int = 2) -> list[tuple[str, str]]:
    """Source.extract metinlerinden (başlık, küçük görsel adresi) çiftlerini çıkarır."""
    refs: list[tuple[str, str]] = []
    for src in sources:
        m = _VISUAL_REF_RE.search(src.extract or "")
        if m:
            refs.append((src.title, m.group(1)))
            if len(refs) >= max_refs:
                break
    return refs


def _download_sync(url: str, max_bytes: int) -> tuple[bytes, str] | None:
    # Yalnız Wikimedia'nın görsel sunucusu: başka adrese (iç ağ dahil) istek atılmaz
    if not url.startswith("https://upload.wikimedia.org/"):
        return None
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            ctype = str(resp.headers.get("Content-Type", "")).lower()
            if not ctype.startswith("image/"):
                return None
            data = resp.read(max_bytes + 1)
            if not data or len(data) > max_bytes:
                return None
            ext = ".png" if "png" in ctype else ".webp" if "webp" in ctype else ".jpg"
            return data, ext
    except Exception:
        return None


async def download_visual_ref(url: str, max_bytes: int = 2_500_000) -> tuple[bytes, str] | None:
    """Arşiv küçük görselini kimlik başlığı ve boyut sınırıyla güvenle indirir."""
    return await asyncio.to_thread(_download_sync, url, max_bytes)


def archival_references(place: str, year: int | None) -> list[Source]:
    """Ağa çıkmadan arşiv işaretleri döner (SALT Araştırma, İstanbul Ansiklopedisi), lisans notlarıyla."""
    refs: list[Source] = []
    q = urllib.parse.quote(f"{place} {year or ''}".strip())
    refs.append(
        Source(
            title="SALT Araştırma Arşivi (Referans Kontrolü Gerekli)",
            url=f"https://archives.saltresearch.org/discover?query={q}",
            extract=(
                "SALT Research archival photography & urban history pointer. "
                "Verify item rights before using directly as an image-model visual reference."
            ),
        )
    )
    if detect_city_key(place) == "istanbul":
        refs.append(
            Source(
                title="Reşad Ekrem Koçu — İstanbul Ansiklopedisi (SALT)",
                url=f"https://archives.saltresearch.org/handle/123456789/212266?query={q}",
                extract=(
                    "Historical Istanbul encyclopedia entries for street life, trades, and architecture; "
                    "use as textual era context."
                ),
            )
        )
    return refs
