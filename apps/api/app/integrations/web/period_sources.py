"""Multi-source historical & visual reference helpers (Wikimedia Commons + archival pointers)."""

from __future__ import annotations

import asyncio
import json
import re
import urllib.parse
import urllib.request
from typing import Any

from app.pipeline.era_glossary import detect_city_key
from app.schemas.models import Source

UA = "live-again/0.1 (reminiscence research prototype)"
ALLOWED_LICENSES = ("cc0", "public domain", "pd", "cc by", "cc-by")
_HTML_TAG = re.compile(r"<[^>]+>")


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


def _search_commons(queries: list[str], limit: int) -> list[Source]:
    out: list[Source] = []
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
            seen.add(page_url)
            title = str(p.get("title", "Wikimedia Commons")).removeprefix("File:")
            snippet = f"Wikimedia Commons ({lic}): {desc[:300]}"
            if thumb_url:
                snippet += f" | VisualRef: {thumb_url}"
            out.append(Source(title=title, url=page_url, extract=snippet))
    return out[:6]


async def search_commons_photos(queries: list[str], limit: int = 3) -> list[Source]:
    """Search Wikimedia Commons for openly licensed (CC0/PD/CC-BY) historical images."""
    return await asyncio.to_thread(_search_commons, queries, limit)


def archival_references(place: str, year: int | None) -> list[Source]:
    """Return non-network archival pointers (SALT Research, Istanbul Encyclopedia) with license notes."""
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
