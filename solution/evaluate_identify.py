"""Score stage 3 (AI identification) against human labels on the sample garments.

Runs `identify.identify_photos` on every garment in context-data/sample-inputs/garments/ (photos only),
compares with ground_truth.csv, and writes:
    sample-outputs/identify/<garment_id>.json   ACTUAL model output per garment (cached; delete to rerun)
    sample-outputs/identify_eval.md             ACTUAL agreement summary

Usage: .venv/bin/python solution/evaluate_identify.py [--workers 6]
"""

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pandas as pd

from identify import PHOTO_ORDER, identify_photos

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "context-data" / "sample-inputs"
OUT = ROOT / "sample-outputs" / "identify"
NO_BRAND = {"Not Applicable", "Not in the list", "Missing", "None", ""}


def run_one(gid: str) -> tuple[str, dict]:
    cache = OUT / f"{gid}.json"
    if cache.exists():
        return gid, json.loads(cache.read_text())
    gdir = SAMPLES / "garments" / gid
    paths = [gdir / f"{s}.jpg" for s in PHOTO_ORDER if (gdir / f"{s}.jpg").exists()]
    base = {"input": f"context-data/sample-inputs/garments/{gid}/", "photos": [p.stem for p in paths]}
    try:
        result = {**base, "ok": True, **identify_photos(paths).__dict__}
    except Exception as e:  # record the failure, keep going
        return gid, {**base, "ok": False, "error": f"{type(e).__name__}: {e}"}
    cache.write_text(json.dumps(result, indent=2, default=str))
    return gid, result


def norm(s) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def brand_match(true: str, ai) -> bool:
    """Lenient: 'Alice Bizous (Joy)' ~ 'joy', 'Soc (Stadium)' ~ 'SOC', 'Free Quent' ~ 'FREEQUENT'."""
    t, a = norm(true), norm(ai)
    if not a:
        return False
    parts = [norm(p) for p in re.split(r"[()]", str(true)) if norm(p)]
    return a == t or a in parts or t in a


def size_match(true: str, ai) -> bool:
    """Lenient: 'S' ~ 'EUR S / USA S / MEX 26', '34' ~ 'EUR 34', '42' ~ '42/44'."""
    return norm(true) in {norm(tok) for tok in re.split(r"[\s/,]+", str(ai or "")) if tok}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    gt = pd.read_csv(SAMPLES / "ground_truth.csv", dtype=str, keep_default_na=False).set_index("garment_id")
    results = {}
    with ThreadPoolExecutor(args.workers) as pool:
        for fut in as_completed(pool.submit(run_one, gid) for gid in gt.index):
            gid, r = fut.result()
            results[gid] = r
            print(f"{gid}: {'ok' if r['ok'] else 'FAILED ' + r['error']}", flush=True)

    rows = []
    for gid, r in results.items():
        if not r["ok"]:
            continue
        shown, raw, t = r["fields"], r["raw"], gt.loc[gid]
        rows.append({
            "garment_id": gid,
            "label_photo": "brand" in r["photos"],
            "type_true": "Nightgown" if t["type"] == "Night gown" else t["type"], "type_ai": raw.get("garment_type"),
            "brand_true": t["brand"], "brand_ai": raw.get("brand"), "brand_shown": shown.get("brand"),
            "size_true": t["size"], "size_ai": raw.get("size"),
            "low_conf": ", ".join(r["low_confidence"]),
            "personal_flag": bool(shown.get("personal_items_visible")),
            "secs": r.get("duration_s"),
        })
    df = pd.DataFrame(rows)
    failed = [g for g, r in results.items() if not r["ok"]]

    def pct(mask) -> str:
        return f"{int(mask.sum())}/{len(mask)} ({100 * mask.mean():.0f}%)" if len(mask) else "n/a"

    branded = df[~df.brand_true.isin(NO_BRAND)]
    unlisted = df[df.brand_true.isin({"Not in the list", "Not Applicable"})]
    sized = df[~df.size_true.isin({"None", ""})]
    shown_brand = branded[branded.brand_shown.notna()]
    lines = [
        "# Stage 3 (AI identification) evaluation — ACTUAL results",
        "",
        f"Model: `{next((r['model'] for r in results.values() if r['ok']), '?')}` via GAIK `VisionExtractor` "
        f"(`include_verification=True`). Input: {len(gt)} garments from `context-data/sample-inputs/` "
        f"(photos only). Ground truth: human labels in `ground_truth.csv`. Failed calls: {len(failed)} {failed or ''}.",
        "",
        "| Measure | Agreement |",
        "|---|---|",
        f"| Garment type ({len(df)} garments, 21 classes) | {pct(df.type_ai == df.type_true)} |",
        f"| Brand, garments with a listed brand (lenient name match) | {pct(branded.apply(lambda r: brand_match(r.brand_true, r.brand_ai), axis=1))} |",
        f"| Brand shown to employee (confidence ≥ 0.6) that is correct | {pct(shown_brand.apply(lambda r: brand_match(r.brand_true, r.brand_shown), axis=1))} |",
        f"| Brand read where the human label says 'not in list / not applicable' | {int(unlisted.brand_ai.notna().sum())}/{len(unlisted)} (not scoreable) |",
        f"| Size, garments with a labelled size (token match) | {pct(sized.apply(lambda r: size_match(r.size_true, r.size_ai), axis=1))} |",
        f"| Size, garments that also have a label photo | {pct(sized[sized.label_photo].apply(lambda r: size_match(r.size_true, r.size_ai), axis=1))} |",
        f"| Personal-items flag raised | {int(df.personal_flag.sum())}/{len(df)} |",
        f"| Median seconds per garment | {df.secs.median():.1f} |",
        "",
        "## Per garment",
        "",
        df.drop(columns=["secs"]).sort_values("garment_id").to_markdown(index=False),
        "",
        "Caveats: 24 garments is a small sample; these numbers show the order of magnitude, not a validated "
        "accuracy. The dataset brand list records unlisted brands as 'Not in the list', so those are not scored.",
    ]
    (ROOT / "sample-outputs" / "identify_eval.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[:15]))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
