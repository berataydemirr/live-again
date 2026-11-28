"""Zihin Akışı Ağacı için dal planlayıcısı: dal sayısına ve içeriğine model karar verir."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from app.pipeline import llm
from app.schemas.models import MemoryCard, Person, RefineMode

MAX_BRANCHES = 3

BRANCH_SYSTEM = (
    "Anı canlandırma oturumları için görsel dallanma planlayıcısısın. Kişinin geri bildirimini "
    "inceleyip kaç görsel alternatif gerektiğini (1, 2 veya en fazla 3) belirlersin.\n"
    "Varsayılan her zaman 1'dir:\n"
    "- 1 dal: Net düzeltmeler ('ceketi kahverengi yap', 'ışığı ısıt') VEYA rekabet eden seçenek "
    "içermeyen yumuşatıcı ifadeler ('sanki hava biraz serindi', 'belki ceket koyuydu', "
    "'galiba masada çay vardı', 'herhalde akşamüstüydü').\n"
    "- 2 dal: Açık ikili tereddüt veya iki somut karşıt ihtimal ('yağmurlu mu güneşli miydi', "
    "'mavi ya da yeşil', 'sabah mı akşam mı emin değilim').\n"
    "- 3 dal (üst sınır): Yalnızca kişi 3 farklı ihtimal saydığında ('sabah mı öğle mi akşam mı') "
    "veya çok yönlü keşif istediğinde.\n"
    "Her dal görsel olarak belirgin biçimde farklı olmalı; aynı düzenlemeyi farklı kelimelerle "
    "tekrarlama. Sadece geçerli JSON döndür."
)


@dataclass(frozen=True)
class BranchPlan:
    label: str
    edit_tr: str


def _norm_tr(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower().strip()


async def plan_branches(
    memory_id: str,
    feedback: str,
    card: MemoryCard,
    person: Person | None,
    mode: RefineMode = "auto",
    count: int | None = None,
    lineage_context: str = "",
) -> list[BranchPlan]:
    """Kaç dal (1-3, varsayılan 1) üretileceğine ve her dalın düzenlemesine model karar verir."""
    clean = feedback.strip()
    if not clean:
        return [BranchPlan(label="Düzeltme", edit_tr=clean)]

    if mode == "single":
        n = min(count or 1, MAX_BRANCHES)
        return [
            BranchPlan(label=f"Seçenek {i + 1}" if n > 1 else "Düzeltme", edit_tr=clean)
            for i in range(n)
        ]

    if mode == "auto" and count == 1:
        return [BranchPlan(label="Düzeltme", edit_tr=clean)]

    if count is not None:
        capped = min(max(1, count), MAX_BRANCHES)
        count_rule = f"Tam olarak {capped} birbirinden görsel olarak farklı hipotez üret."
    elif mode == "auto":
        count_rule = (
            "Geri bildirimdeki belirsizlik düzeyine göre 1, 2 veya en fazla 3 dal üret. "
            "Varsayılan 1'dir; yalnızca gerçek ve somut alternatifler varsa 2 veya 3 üret."
        )
    else:
        count_rule = "Birbirinden görsel olarak belirgin 2 veya en fazla 3 hipotez üret."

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
        'Sadece JSON döndür: {"reason": "tek cümlelik kısa gerekçe", '
        '"branches": [{"label": "2-4 kelimelik kısa Türkçe etiket", '
        '"edit_tr": "tek cümlelik net Türkçe düzenleme talimatı"}]}'
    )

    try:
        out = await asyncio.wait_for(
            llm.ask(
                memory_id,
                prompt,
                BRANCH_SYSTEM,
                "Zihin akışı dallanma planı",
                person,
                0.1,
            ),
            timeout=20.0,
        )
        data = llm.parse_json(out)
        raw_branches = data.get("branches") or []
        plans: list[BranchPlan] = []
        seen_edits: set[str] = set()
        for idx, item in enumerate(raw_branches):
            if not isinstance(item, dict):
                continue
            edit_tr = str(item.get("edit_tr") or "").strip()
            norm_edit = _norm_tr(edit_tr)
            if not edit_tr or norm_edit in seen_edits:
                continue
            seen_edits.add(norm_edit)
            label = str(item.get("label") or "").strip() or f"Seçenek {idx + 1}"
            plans.append(BranchPlan(label=label, edit_tr=edit_tr))
        limit = min(max(1, count), MAX_BRANCHES) if count is not None else MAX_BRANCHES
        plans = plans[:limit]
        if mode == "divergent" and count is None and len(plans) == 1:
            plans.append(BranchPlan(label="Alternatif 2", edit_tr=clean))
        if plans:
            return plans
    except Exception:
        pass

    fallback_n = (
        min(max(1, count), MAX_BRANCHES) if count is not None else (2 if mode == "divergent" else 1)
    )
    return [
        BranchPlan(label=f"Seçenek {i + 1}" if fallback_n > 1 else "Düzeltme", edit_tr=clean)
        for i in range(fallback_n)
    ]
