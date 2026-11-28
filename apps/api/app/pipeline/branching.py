"""Hybrid algorithmic branch planner for the Mind-Stream Memory Tree (Zihin Akışı Ağacı)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.pipeline import llm
from app.schemas.models import MemoryCard, Person, RefineMode

BRANCH_SYSTEM = (
    "Anı canlandırma oturumları için görsel dallanma planlayıcısısın. Kişinin belirsiz veya çok ihtimalli "
    "geri bildirimini birbirinden görsel olarak belirgin 2-3 alternatife ayırırsın. "
    "Sadece geçerli JSON döndür."
)

_UNCERTAINTY_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bm[ıiuü]yd[ıiuü]\b"),
    re.compile(r"\bm[ıiuü]\b.*\bm[ıiuü]\b"),
    re.compile(r"\b(?:yoksa|ya da|veya|belki|sanki|galiba|herhalde)\b"),
    re.compile(
        r"\b(?:emin değil\w*|hatırlamıyorum|çıkaramıyorum|karıştırıyorum|hayal meyal|"
        r"bir öyle bir böyle|seçenek\w*|alternatif\w*)\b"
    ),
)


@dataclass(frozen=True)
class BranchPlan:
    label: str
    edit_tr: str


def _norm_tr(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower().strip()


def looks_divergent(feedback: str) -> bool:
    """Return True when Turkish feedback expresses uncertainty or multiple possibilities."""
    low = _norm_tr(feedback)
    if not low:
        return False
    return any(pat.search(low) for pat in _UNCERTAINTY_PATTERNS)


async def plan_branches(
    memory_id: str,
    feedback: str,
    card: MemoryCard,
    person: Person | None,
    mode: RefineMode = "auto",
    count: int | None = None,
    lineage_context: str = "",
) -> list[BranchPlan]:
    """Decide whether to run 1 concrete edit or 2-3 divergent visual hypotheses."""
    clean = feedback.strip()
    if mode == "single":
        n = count or 1
        return [
            BranchPlan(label=f"Seçenek {i + 1}" if n > 1 else "Düzeltme", edit_tr=clean)
            for i in range(n)
        ]

    if mode == "auto" and count == 1:
        return [BranchPlan(label="Düzeltme", edit_tr=clean)]

    if mode == "auto" and count is None and not looks_divergent(clean):
        return [BranchPlan(label="Düzeltme", edit_tr=clean)]

    if count is not None:
        count_rule = f"Tam olarak {count} farklı görsel hipotez üret."
    elif mode == "auto":
        count_rule = (
            "Geri bildirim gerçekten tek ve netse 1, belirsizlik veya alternatif içeriyorsa "
            "2 veya 3 (en fazla 3) birbirinden görsel olarak belirgin hipotez üret."
        )
    else:
        count_rule = (
            "2 veya 3 (en az 2, en fazla 3) birbirinden görsel olarak belirgin hipotez üret."
        )

    lineage_line = (
        f"Önceki seçilen dal geçmişi: {lineage_context.strip()}\n"
        if lineage_context.strip()
        else ""
    )
    prompt = (
        f"Sahne özeti: {card.scene}\n"
        f"Dönem ve yer: {card.era_label or card.era_year} · {card.place}\n"
        f"{lineage_line}"
        f"Kişinin geri bildirimi: «{clean}»\n"
        f"Kural: {count_rule}\n"
        'Sadece JSON döndür: {"branches": [{"label": "2-4 kelimelik kısa Türkçe etiket", '
        '"edit_tr": "tek cümlelik net Türkçe düzenleme talimatı"}]}'
    )

    try:
        out = await llm.ask(
            memory_id,
            prompt,
            BRANCH_SYSTEM,
            "Zihin akışı dallanma planı",
            person,
            0.4,
        )
        data = llm.parse_json(out)
        raw_branches = data.get("branches") or []
        plans: list[BranchPlan] = []
        for idx, item in enumerate(raw_branches):
            if not isinstance(item, dict):
                continue
            edit_tr = str(item.get("edit_tr", "")).strip()
            if not edit_tr:
                continue
            label = str(item.get("label", "")).strip() or f"Seçenek {idx + 1}"
            plans.append(BranchPlan(label=label, edit_tr=edit_tr))
        limit = count if count is not None else 3
        plans = plans[:limit]
        if mode == "divergent" and count is None and len(plans) == 1:
            plans.append(BranchPlan(label="Alternatif 2", edit_tr=clean))
        if plans:
            return plans
    except Exception:
        pass

    fallback_n = count if count is not None else 2
    return [
        BranchPlan(label=f"Seçenek {i + 1}" if fallback_n > 1 else "Düzeltme", edit_tr=clean)
        for i in range(fallback_n)
    ]
