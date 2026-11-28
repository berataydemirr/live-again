"""Model kıyası (#8): aynı anı kartından aynı prompt'la birden çok text-to-image modeli.

Her model için: ham görsel, rüya filtreli hali, süre, tahmini maliyet, yüz netliği ve
(--audit ile) görüntü modelinin dönem / yer / rüya / tanınabilir yüz puanları.

Kullanım (apps/api içinde):
    uv run python -m scripts.compare_models --scenario istanbul-1967 --audit
    uv run python -m scripts.compare_models --scenario ankara --models flux-2,nano-banana-2.1
    uv run python -m scripts.compare_models --list

Rapor: data/runs/<zaman>-kiyas/report.html
"""

import argparse
import asyncio
import html
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any


async def run(args: argparse.Namespace) -> int:
    from app.core import store
    from app.integrations.fal import client
    from app.integrations.fal.registry import IMAGE_CANDIDATES
    from app.pipeline import dream, memory, prompts, quality
    from app.schemas.models import Memory, Person, PersonIn
    from scripts.scenarios import load_scenarios

    cands = IMAGE_CANDIDATES
    if args.models:
        keys = args.models.split(",")
        cands = [c for c in cands if any(k in c.model.endpoint for k in keys)]
    est = sum(c.cost for c in cands) * args.n + (0.01 * len(cands) * args.n if args.audit else 0)
    print(f"{len(cands)} model × {args.n} görsel · tahmini ${est + 0.03:.2f}")
    if est > args.max_usd:
        print(f"tahmin bütçeyi aşıyor (${args.max_usd}); --max-usd ile artırın")
        return 1

    s = load_scenarios(args.scenario)[0]
    person = store.save_person(Person(id=store.new_id(), **PersonIn(**s["person"]).model_dump()))
    m = store.save_memory(Memory(id=store.new_id(), person_id=person.id, created_at=store.now()))
    from app.pipeline import ingest

    for inp in s["inputs"]:
        await ingest.add_text(m.id, inp["text"], person)
    card = await memory.build_card(m.id, person)
    res = await memory.research(m.id, person)
    prompt = prompts.image_prompt(card, 0, args.style, res)
    print("prompt:", prompt[:200], "…")

    async def one(idx: int, c: Any) -> dict[str, Any]:
        t0 = time.time()
        row: dict[str, Any] = {"endpoint": c.model.endpoint, "why": c.model.why, "images": []}
        try:
            out = await client.call(
                m.id,
                c.model,
                {"prompt": prompt, c.size[0]: c.size[1], "num_images": args.n},
                f"Kıyas: {c.model.endpoint}",
                c.cost * args.n,
                person,
            )
            row["seconds"] = round(time.time() - t0, 1)
            for k, img in enumerate(out.get("images", [])):
                name = f"k{idx}_{k}"  # kısa ad: Windows yol sınırı
                info0 = {"url": img["url"]}
                raw = await client.persist(img["url"], m.id, name)
                raw_p = store.media_path(raw)
                filt_p = raw_p.with_name(raw_p.stem + "_r.jpg")
                dream.apply(raw_p, filt_p, args.style)
                info: dict[str, Any] = {
                    **info0,
                    "raw": str(raw_p.resolve()),
                    "filtered": str(filt_p.resolve()),
                    "faces_raw": quality.face_sharpness(raw_p),
                    "faces_filtered": quality.face_sharpness(filt_p),
                }
                if args.audit:
                    info["audit"] = await quality.audit_image(
                        m.id, raw_p, card.era_label or str(card.era_year), card.place, person
                    )
                row["images"].append(info)
        except Exception as e:
            row["error"] = str(e)[:300]
        row["cost"] = round(c.cost * args.n, 3)
        print(f"{c.model.endpoint:<45} {row.get('seconds', '-')} sn  {row.get('error', '')[:80]}")
        return row

    rows = await asyncio.gather(*[one(i, c) for i, c in enumerate(cands)])
    mm = store.get_memory(m.id)
    total = mm.cost_usd if mm else 0
    report = write_report(Path(os.environ["DATA_DIR"]), s, card.title, prompt, rows, total)
    print(f"\ntoplam ${total:.3f} · {report}")
    return 0


def write_report(
    run_dir: Path, s: dict, title: str, prompt: str, rows: list[dict], total: float
) -> Path:
    def uri(p: str) -> str:
        return Path(p).as_uri()

    body = []
    for r in rows:
        cells = ""
        for i in r["images"]:
            a = i.get("audit", {})
            score = (
                f"dönem {a.get('era_score', '-')} · yer {a.get('place_score', '-')} · "
                f"rüya {a.get('dreaminess', '-')} · tanınabilir yüz {a.get('face_identifiable', '-')}"
                f" · yazı {a.get('text_in_image', '-')}<br>anakronizm: "
                f"{html.escape(', '.join(a.get('anachronisms', []) or ['-']))}"
                if a
                else ""
            )
            cells += (
                f"<td><img src='{uri(i['raw'])}'><br><small>ham · yüz {i['faces_raw']}</small></td>"
                f"<td><img src='{uri(i['filtered'])}'><br><small>filtreli · yüz {i['faces_filtered']}"
                f"</small></td><td class='s'>{score}</td>"
            )
        err = f"<td class='bad'>{html.escape(r['error'])}</td>" if "error" in r else ""
        body.append(
            f"<tr><th>{r['endpoint']}<br><small>{html.escape(r['why'])}<br>"
            f"{r.get('seconds', '-')} sn · ~${r['cost']}</small></th>{cells}{err}</tr>"
        )
    doc = f"""<!doctype html><meta charset="utf-8"><title>Model kıyası</title>
<style>body{{font-family:system-ui;margin:24px}}td,th{{vertical-align:top;padding:6px;text-align:left}}
img{{width:340px;border-radius:6px}}small{{color:#666}}.s{{font-size:12px;max-width:220px}}.bad{{color:#c33}}</style>
<h1>Model kıyası · {html.escape(title)}</h1>
<p>Senaryo: {s["id"]} · toplam ${total:.3f} · {datetime.now():%Y-%m-%d %H:%M}</p>
<details><summary>Ortak prompt</summary><p>{html.escape(prompt)}</p></details>
<table>{"".join(body)}</table>"""
    out = run_dir / "report.html"
    out.write_text(doc, encoding="utf-8")
    (run_dir / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), "utf-8")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default="istanbul-1967", help="senaryo id'sinde geçen metin")
    ap.add_argument("--models", help="virgülle endpoint parçaları, ör. flux-2,krea")
    ap.add_argument("--style", default="ruya", choices=["ruya", "analog", "suluboya"])
    ap.add_argument("--n", type=int, default=1, help="model başına görsel sayısı")
    ap.add_argument("--audit", action="store_true")
    ap.add_argument("--max-usd", type=float, default=1.0)
    ap.add_argument("--out", default="data/runs", help="koşu klasörlerinin kökü")
    ap.add_argument("--list", action="store_true", help="adayları listele, üretme")
    args = ap.parse_args()

    if args.list:
        from app.integrations.fal.registry import IMAGE_CANDIDATES

        for c in IMAGE_CANDIDATES:
            print(f"{c.model.endpoint:<45} ~${c.cost}/görsel  {c.model.why}")
        return 0

    run_dir = Path(args.out) / (datetime.now().strftime("%m%d-%H%M%S") + "-kiyas")
    run_dir.mkdir(parents=True, exist_ok=True)
    os.environ["DATA_DIR"] = str(run_dir)
    return asyncio.run(run(args))


if __name__ == "__main__":
    sys.exit(main())
