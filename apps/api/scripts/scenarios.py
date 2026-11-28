"""Senaryo koşucusu: tests/scenarios/*.yaml dosyalarını zincirden geçirir, kontrol eder, rapor yazar.

Kullanım (apps/api içinde):
    uv run python -m scripts.scenarios                    # sadece maskeleme, ücretsiz
    uv run python -m scripts.scenarios --mode card        # + anı kartı ve araştırma (~$0.03/senaryo)
    uv run python -m scripts.scenarios --mode drafts      # + 2 taslak ve yüz netliği (~$0.05/senaryo)
    uv run python -m scripts.scenarios --mode drafts --audit   # + görüntü denetimi (~$0.02/senaryo)
    uv run python -m scripts.scenarios --only istanbul --max-usd 1

Her koşu ayrı bir klasöre yazılır: data/runs/<zaman>/ (rapor: report.html).
Gerçek hasta verisi kullanılmaz; senaryolar kurgusaldır.
"""

import argparse
import asyncio
import html
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

SCEN_DIR = Path(__file__).resolve().parents[1] / "tests" / "scenarios"


def load_scenarios(only: str | None = None) -> list[dict[str, Any]]:
    out = []
    for f in sorted(SCEN_DIR.glob("*.yaml")):
        s = yaml.safe_load(f.read_text(encoding="utf-8"))
        if not only or only in s["id"]:
            out.append(s)
    return out


def leak_check(texts: list[str], must_not_leak: list[str]) -> list[str]:
    """Kelime sınırıyla arar: "Emine" ismi "dönemine" içinde sızıntı sayılmaz."""
    blob = "\n".join(texts)
    letters = "a-zA-ZçğıöşüÇĞİÖŞÜ0-9"
    return [
        w
        for w in must_not_leak
        if re.search(rf"(?<![{letters}]){re.escape(w)}(?![{letters}])", blob, re.I)
    ]


def _contains_any(text: str, words: list[str]) -> list[str]:
    t = text.casefold()
    return [w for w in words if w.casefold() in t]


async def run_one(s: dict[str, Any], mode: str, audit: bool) -> dict[str, Any]:
    from app.core import store
    from app.pipeline import ingest, memory, quality, visuals
    from app.schemas.models import Memory, Person, PersonIn

    t0 = time.time()
    r: dict[str, Any] = {"id": s["id"], "title": s["title"], "checks": {}, "errors": []}
    person = store.save_person(Person(id=store.new_id(), **PersonIn(**s["person"]).model_dump()))
    m = store.save_memory(Memory(id=store.new_id(), person_id=person.id, created_at=store.now()))
    r["memory_id"] = m.id

    # 1) Maskeleme (ücretsiz)
    for inp in s["inputs"]:
        await ingest.add_text(m.id, inp["text"], person)
    m = store.get_memory(m.id)
    assert m is not None
    r["redacted"] = [i.redacted_text for i in m.inputs]
    leaks = leak_check(r["redacted"], s.get("must_not_leak", []))
    r["checks"]["maskeleme"] = {"ok": not leaks, "kaçan": leaks}

    if mode in ("card", "drafts"):
        try:
            card = await memory.build_card(m.id, person)
            await memory.research(m.id, person)
            exp = s.get("expect", {})
            decade = exp.get("decade")
            tol = exp.get("tolerance", 0)  # metinde yıl geçmiyorsa makul sapma
            ok_era = bool(
                card.era_year and decade and decade - tol <= card.era_year < decade + 10 + tol
            )
            r["checks"]["dönem"] = {
                "ok": ok_era,
                "beklenen": decade,
                "bulunan": card.era_year,
                "etiket": card.era_label,
            }
            places = _contains_any(card.place + " " + card.scene, exp.get("place_any", []))
            r["checks"]["yer"] = {"ok": bool(places), "bulunan": card.place}
            objs = _contains_any(card.model_dump_json(), exp.get("objects_any", []))
            r["checks"]["nesneler"] = {"ok": bool(objs), "eşleşen": objs}
            r["card"] = {"title": card.title, "scene": card.scene, "narration": card.narration}
        except Exception as e:
            r["errors"].append(f"kart: {e}")

    if mode == "drafts" and not r["errors"]:
        try:
            await visuals.drafts(m.id, 0, "ruya", 2, person)
            m = store.get_memory(m.id)
            assert m is not None and m.card is not None
            imgs = []
            for g in m.images:
                p = store.media_path(g.url)
                info: dict[str, Any] = {"url": g.url, "faces": quality.face_sharpness(p)}
                if audit:
                    info["audit"] = await quality.audit_image(
                        m.id, p, m.card.era_label or str(m.card.era_year), m.card.place, person
                    )
                imgs.append(info)
            r["images"] = imgs
            worst = max((max(i["faces"], default=0) for i in imgs), default=0)
            r["checks"]["yüz netliği"] = {
                "ok": worst <= quality.FACE_SHARP_MAX,
                "en_net": worst,
                "eşik": quality.FACE_SHARP_MAX,
            }
            if audit:
                bad = [i for i in imgs if i.get("audit", {}).get("face_identifiable")]
                r["checks"]["tanınabilir yüz (denetim)"] = {"ok": not bad, "adet": len(bad)}
        except Exception as e:
            r["errors"].append(f"taslak: {e}")

    # Dışarı giden her şeyde sızıntı var mı? (asıl KVKK kontrolü)
    m = store.get_memory(r["memory_id"])
    assert m is not None
    egress_leaks = leak_check([e.preview for e in m.egress], s.get("must_not_leak", []))
    r["checks"]["dışa giden veri"] = {"ok": not egress_leaks, "kaçan": egress_leaks}
    r["cost_usd"] = m.cost_usd
    r["seconds"] = round(time.time() - t0, 1)
    r["ok"] = not r["errors"] and all(c["ok"] for c in r["checks"].values())
    return r


def write_report(run_dir: Path, results: list[dict[str, Any]], mode: str) -> Path:
    from app.core.config import get_settings

    media_root = (get_settings().data_dir / "media").resolve()
    passed = sum(r["ok"] for r in results)
    cost = sum(r.get("cost_usd", 0) for r in results)
    rows = []
    for r in results:
        checks = "".join(
            f"<li class='{'ok' if c['ok'] else 'bad'}'>{html.escape(k)}: "
            f"{html.escape(json.dumps({x: y for x, y in c.items() if x != 'ok'}, ensure_ascii=False))}</li>"
            for k, c in r["checks"].items()
        )
        imgs = "".join(
            f"<figure><img src='{(media_root / i['url'].removeprefix('/media/')).as_uri()}'>"
            f"<figcaption>yüz: {i['faces']} {html.escape(json.dumps(i.get('audit', ''), ensure_ascii=False))}</figcaption></figure>"
            for i in r.get("images", [])
        )
        card = r.get("card", {})
        rows.append(
            f"<section class='{'ok' if r['ok'] else 'bad'}'><h2>{'✔' if r['ok'] else '✘'} "
            f"{html.escape(r['title'])} <small>{r['id']} · ${r.get('cost_usd', 0):.3f} · {r.get('seconds')} sn</small></h2>"
            f"<p class='red'>{html.escape(' | '.join(r.get('redacted', [])))}</p>"
            f"<p>{html.escape(card.get('scene', ''))}</p><ul>{checks}</ul>"
            f"<p class='bad'>{html.escape('; '.join(r['errors']))}</p><div class='imgs'>{imgs}</div></section>"
        )
    doc = f"""<!doctype html><meta charset="utf-8"><title>Senaryo raporu</title>
<style>body{{font-family:system-ui;margin:24px;max-width:1100px}}section{{border-left:4px solid #ccc;padding:4px 16px;margin:16px 0}}
section.ok{{border-color:#2a7}}section.bad{{border-color:#c33}}li.ok{{color:#276}}li.bad{{color:#c33}}
.red{{color:#666;font-size:13px}}.imgs{{display:flex;gap:8px;flex-wrap:wrap}}img{{width:320px;border-radius:6px}}
figcaption{{font-size:11px;max-width:320px}}small{{color:#888;font-weight:normal}}</style>
<h1>Senaryo raporu · {mode}</h1><p>{passed}/{len(results)} geçti · toplam ${cost:.3f} · {datetime.now():%Y-%m-%d %H:%M}</p>
{"".join(rows)}"""
    out = run_dir / "report.html"
    out.write_text(doc, encoding="utf-8")
    (run_dir / "results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return out


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["privacy", "card", "drafts"], default="privacy")
    ap.add_argument("--only", help="id içinde geçen metne göre filtre")
    ap.add_argument("--audit", action="store_true", help="görselleri görüntü modeliyle denetle")
    ap.add_argument("--max-usd", type=float, default=2.0, help="toplam harcama sınırı")
    ap.add_argument("--out", default="data/runs", help="koşu klasörlerinin kökü")
    args = ap.parse_args()

    run_dir = Path(args.out) / datetime.now().strftime("%m%d-%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    os.environ["DATA_DIR"] = str(run_dir)  # gerçek kayıtlara dokunmaz

    scenarios = load_scenarios(args.only)
    results: list[dict[str, Any]] = []
    spent = 0.0
    for s in scenarios:
        if spent >= args.max_usd:
            print(f"bütçe doldu (${spent:.2f}), kalan senaryolar atlandı")
            break
        r = await run_one(s, args.mode, args.audit)
        spent += r.get("cost_usd", 0)
        results.append(r)
        bad = [k for k, c in r["checks"].items() if not c["ok"]]
        print(
            f"{'OK ' if r['ok'] else 'HATA'} {r['id']:<28} ${r.get('cost_usd', 0):.3f} {bad} {r['errors']}"
        )

    report = write_report(run_dir, results, args.mode)
    print(f"\n{sum(r['ok'] for r in results)}/{len(results)} geçti · ${spent:.3f} · {report}")
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
