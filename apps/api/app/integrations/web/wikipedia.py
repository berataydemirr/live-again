"""Dönem ve yer araştırması: Wikipedia (tr + en). Anahtar gerektirmez.

Sorgular anı kartından gelir ve sadece yer + dönem içerir; isim veya kişisel bilgi içermez.
Not: Wikimedia httpx isteklerini 403 ile reddediyor, bu yüzden standart urllib kullanılır.
"""

import asyncio
import json
import urllib.parse
import urllib.request
from typing import Any

from app.schemas.models import Source

UA = "live-again/0.1 (reminiscence research prototype)"


def _get(lang: str, params: dict[str, Any]) -> dict[str, Any]:
    url = f"https://{lang}.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
        {**params, "format": "json"}
    )
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def _search(lang: str, query: str, limit: int) -> list[Source]:
    hits = _get(lang, {"action": "query", "list": "search", "srsearch": query, "srlimit": limit})
    titles = [h["title"] for h in hits.get("query", {}).get("search", [])]
    if not titles:
        return []
    data = _get(
        lang,
        {
            "action": "query",
            "prop": "extracts",
            "exintro": 1,
            "explaintext": 1,
            "exchars": 1200,
            "titles": "|".join(titles),
        },
    )
    return [
        Source(
            title=p["title"],
            url=f"https://{lang}.wikipedia.org/wiki/{urllib.parse.quote(p['title'].replace(' ', '_'))}",
            extract=p.get("extract", "")[:1200],
        )
        for p in data.get("query", {}).get("pages", {}).values()
        if p.get("extract")
    ]


def _research(queries: list[str], per_query: int) -> list[Source]:
    out: list[Source] = []
    seen: set[str] = set()
    for q in queries[:4]:
        for lang in ("tr", "en"):
            try:
                found = _search(lang, q, per_query)
            except Exception:  # ağ hatası araştırmayı durdurmaz
                continue
            for s in found:
                if s.url not in seen:
                    seen.add(s.url)
                    out.append(s)
    return out[:8]


async def research(queries: list[str], per_query: int = 2) -> list[Source]:
    return await asyncio.to_thread(_research, queries, per_query)
