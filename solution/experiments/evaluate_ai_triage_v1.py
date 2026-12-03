"""ARCHIVED EXPERIMENT (v1): AI triage + identify. Superseded by identify.py; kept as evidence.

Score stage 2+3 (triage + identify) against human labels on the sample garments.

Runs `assess.assess_photos` on every garment in context-data/sample-inputs/garments/ (no remark, the
model sees only photos), compares with ground_truth.csv, and writes:
    sample-outputs/assessment/<garment_id>.json   ACTUAL model output per garment (cached; delete to rerun)
    sample-outputs/assessment_eval.md             ACTUAL agreement summary

Usage: .venv/bin/python solution/experiments/evaluate_ai_triage_v1.py [--workers 4]
"""

import argparse
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ai_triage_v1 import TRIAGE, assess_photos

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "context-data" / "sample-inputs"
OUT = ROOT / "sample-outputs" / "assessment_v1_ai_triage"
NO_BRAND = {"Not Applicable", "Not in the list", "Missing", "None", ""}


def run_one(gid: str) -> tuple[str, dict]:
    cache = OUT / f"{gid}.json"
    if cache.exists():
        return gid, json.loads(cache.read_text())
    gdir = SAMPLES / "garments" / gid
    paths = [gdir / f"{s}.jpg" for s in ("front", "back", "brand") if (gdir / f"{s}.jpg").exists()]
    try:
        result = {"input": f"context-data/sample-inputs/garments/{gid}/", "ok": True, **asdict(assess_photos(paths))}
    except Exception as e:  # record the failure, keep going
        result = {"input": f"context-data/sample-inputs/garments/{gid}/", "ok": False,
                  "error": f"{type(e).__name__}: {e}"}
    if result["ok"]:
        cache.write_text(json.dumps(result, indent=2, default=str))
    return gid, result


def norm(s) -> str:
    return "".join(str(s or "").lower().split()).replace("-", "")


def stained(v) -> bool:
    return str(v) in {"Yes", "Minor", "Major"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    gt = pd.read_csv(SAMPLES / "ground_truth.csv", dtype=str).set_index("garment_id")
    results = {}
    with ThreadPoolExecutor(args.workers) as pool:
        for fut in as_completed(pool.submit(run_one, gid) for gid in gt.index):
            gid, r = fut.result()
            results[gid] = r
            print(f"{gid}: {'ok ' + r['suggested_route'] if r['ok'] else 'FAILED ' + r['error']}", flush=True)

    rows = []
    for gid, r in results.items():
        if not r["ok"]:
            continue
        f, t = r["fields"], gt.loc[gid]
        true_type = "Nightgown" if t["type"] == "Night gown" else t["type"]
        rows.append({
            "garment_id": gid,
            "triage_true": t["usage"], "triage_ai": f.get("triage"), "route": r["suggested_route"],
            "cond_true": int(t["condition"]), "cond_ai": int(f["condition"]) if f.get("condition") else None,
            "type_true": true_type, "type_ai": f.get("garment_type"),
            "brand_true": t["brand"], "brand_ai": f.get("brand"),
            "stain_true": stained(t["stains"]), "stain_ai": f.get("stains") in {"Minor", "Major"},
            "secs": r.get("duration_s"),
        })
    df = pd.DataFrame(rows)
    n, failed = len(df), [g for g, r in results.items() if not r["ok"]]

    def pct(mask) -> str:
        return f"{int(mask.sum())}/{len(mask)} ({100 * mask.mean():.0f}%)" if len(mask) else "n/a"

    decided = df[df.route != "Manual check"]
    branded = df[~df.brand_true.isin(NO_BRAND)]
    cond_known = df.dropna(subset=["cond_ai"])
    lines = [
        "# Experiment v1: AI triage + identify — ACTUAL results",
        "",
        f"Model: `{next((r['model'] for r in results.values() if r['ok']), '?')}` via GAIK `VisionExtractor`. "
        f"Input: {len(gt)} garments from `context-data/sample-inputs/` (photos only, no remark). "
        f"Ground truth: human labels in `ground_truth.csv`. Failed calls: {len(failed)} {failed or ''}.",
        "",
        "| Measure | Agreement |",
        "|---|---|",
        f"| Triage, AI answer vs human (4 classes) | {pct(df.triage_ai == df.triage_true)} |",
        f"| Triage after rules, excluding items sent to Manual check | {pct(decided.route == decided.triage_true)} |",
        f"| Sent to Manual check | {int((df.route == 'Manual check').sum())}/{n} |",
        f"| Sell in own store (Reuse) vs not, binary | {pct((df.triage_ai == 'Reuse') == (df.triage_true == 'Reuse'))} |",
        f"| Condition 1–5 exact | {pct(cond_known.cond_ai == cond_known.cond_true)} |",
        f"| Condition within ±1 | {pct((cond_known.cond_ai - cond_known.cond_true).abs() <= 1)} |",
        f"| Garment type | {pct(df.type_ai == df.type_true)} |",
        f"| Brand (garments with a known brand) | {pct(branded.brand_ai.map(norm) == branded.brand_true.map(norm))} |",
        f"| Stains present yes/no | {pct(df.stain_ai == df.stain_true)} |",
        f"| Median seconds per garment | {df.secs.median():.1f} |",
        "",
        "## Triage confusion (rows = human, columns = AI)",
        "",
        pd.crosstab(df.triage_true, df.triage_ai).reindex(columns=[c for c in TRIAGE if c in set(df.triage_ai)])
        .to_markdown(),
        "",
        "## Per garment",
        "",
        df.drop(columns=["secs"]).sort_values("garment_id").to_markdown(index=False),
        "",
        "Caveats: 24 garments is a small sample; numbers show the order of magnitude, not a validated accuracy. "
        "Human labels in the source dataset are themselves subjective (it is a multi-annotator agreement set).",
    ]
    (ROOT / "sample-outputs" / "assessment_v1_ai_triage.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[:18]))
    print(Counter(df.route))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
