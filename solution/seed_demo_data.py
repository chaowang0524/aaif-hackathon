"""Fill the item database with SYNTHETIC demo data, so the Inventory page has stock, sales and figures to show.

Run: .venv/bin/python solution/seed_demo_data.py [N]   (default 60 items, fixed seed, reproducible)

Every item goes through the real workflow functions (sort → photo → record review → price → approve → label →
sale). What is synthetic: the sorting decisions, dates, price overrides and sales are random. The AI records
are NOT newly generated: Reuse items reuse the saved real model outputs for the 24 sample garments
(`sample-outputs/identify/`), so no model is called. Every item has `source_ref` starting with
`synthetic-demo:` and the remark "SYNTHETIC demo data".
"""

from __future__ import annotations

import json
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

from intake import PHOTO_SLOTS, STORES, add_photos, update_item
from inventory import record_sale
from label import label_item
from pricing import OVERRIDE_REASONS, approve_price, price_item
from sorting import CONDITION, DEFECTS, confirm_record, sort_item

REPO = Path(__file__).resolve().parent.parent
SAMPLES = REPO / "context-data" / "sample-inputs" / "garments"
AI_OUTPUTS = REPO / "sample-outputs" / "identify"
REMARK = "SYNTHETIC demo data"
RECORD_FIELDS = ("garment_type", "category", "brand", "size", "material", "colors", "pattern", "description")


def saved_ai_outputs() -> dict[str, dict]:
    out = {}
    for f in sorted(AI_OUTPUTS.glob("*.json")):
        d = json.loads(f.read_text())
        if d.get("ok") and (SAMPLES / f.stem).is_dir():
            out[f.stem] = d
    return out


def seed(n: int = 60, rng_seed: int = 7, root: Path | None = None) -> dict[str, int]:
    rng = random.Random(rng_seed)
    garments = saved_ai_outputs()
    if not garments:
        raise SystemExit("No saved AI outputs / sample garments found")
    today = datetime.now().replace(microsecond=0)
    counts: dict[str, int] = {}

    for _ in range(n):
        when = today - timedelta(days=rng.randint(1, 35), hours=rng.randint(0, 8), minutes=rng.randint(0, 59))
        store = rng.choice(list(STORES))
        triage = rng.choices(["Reuse", "Export", "Recycle", "Repair"], [55, 20, 18, 7])[0]
        gid = rng.choice(list(garments))
        defects = rng.sample(DEFECTS, rng.choice([0, 0, 0, 1, 1, 2])) if triage != "Reuse" else (
            rng.sample(["pilling", "faded"], rng.choice([0, 0, 0, 1])))
        condition = rng.choices(list(CONDITION), [25, 55, 20])[0] if triage == "Reuse" else None
        it = sort_item(store, triage, condition, defects, REMARK, root, now=when,
                       source_ref=f"synthetic-demo:garment/{gid}")
        if triage != "Reuse":
            counts[triage] = counts.get(triage, 0) + 1
            continue

        stage = rng.choices(["queued", "review", "to_price", "shelf", "sold"], [4, 4, 4, 48, 40])[0]
        photos = {s: (SAMPLES / gid / f"{s}.jpg").read_bytes() for s in PHOTO_SLOTS if (SAMPLES / gid / f"{s}.jpg").exists()}
        add_photos(it.item_id, photos, "to_identify", root=root)
        if stage == "queued":
            counts["waiting for AI"] = counts.get("waiting for AI", 0) + 1
            continue
        ai = garments[gid]
        ident = {"fields": ai["fields"], "raw": ai["raw"], "confidence": ai.get("confidence", {}),
                 "low_confidence": ai.get("low_confidence", []), "model": ai.get("model", ""),
                 "duration_s": ai.get("duration_s", 0.0), "note": "saved real model output (sample-outputs/identify)"}
        update_item(it.item_id, "identified", {"identification": ident}, root)
        if stage == "review":
            counts["waiting for review"] = counts.get("waiting for review", 0) + 1
            continue

        rec = {k: ai["fields"].get(k) for k in RECORD_FIELDS}
        if not rec.get("garment_type"):
            rec["garment_type"] = "Other"
        if not rec.get("category"):
            rec["category"] = "Ladies"
        confirm_record(it.item_id, rec, personal_items_removed=True, root=root)
        if stage == "to_price":
            counts["waiting for price"] = counts.get("waiting for price", 0) + 1
            continue

        pricing = price_item(it.item_id, root)
        final, reason = pricing["price"], None
        if rng.random() < 0.2:  # the employee changes ~20% of suggestions
            final = max(1, final + rng.choice([-2, -1, 1, 2, 3]))
            reason = rng.choice(OVERRIDE_REASONS[:-1]) if OVERRIDE_REASONS[-1] == "other" else rng.choice(OVERRIDE_REASONS)
        approve_price(it.item_id, final, reason, "" if reason != "other" else "demo", root)
        item = label_item(it.item_id, root)
        labelled = when + timedelta(hours=1)
        update_item(it.item_id, "labelled", {"label": {**item.extra["label"], "labelled_at": labelled.isoformat()}}, root)
        if stage == "sold":
            sold_at = min(labelled + timedelta(days=rng.randint(0, 25), hours=rng.randint(1, 8)), today)
            sold_price = final if rng.random() < 0.85 else max(1, final - 1)
            record_sale(it.item_id, sold_price, root, now=sold_at)
            counts["sold"] = counts.get("sold", 0) + 1
        else:
            counts["on shelf"] = counts.get("on shelf", 0) + 1
    return counts


if __name__ == "__main__":
    print(seed(int(sys.argv[1]) if len(sys.argv) > 1 else 60))
