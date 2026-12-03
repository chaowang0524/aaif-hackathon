"""Reproducible run of stages 4–6 on one sample garment, without the UI and without any AI call.

Input: the stored AI record from `sample-outputs/identify/31679.json` (as if the employee confirmed it),
condition B and one defect ("stain": the dataset notes minor stains). Runs in a temporary data folder.

Writes (ACTUAL outputs):
    sample-outputs/labels/31679_label.png
    sample-outputs/labels/31679_record.json   (pricing + approval + label metadata)

Run: .venv/bin/python solution/demo_stages_4_6.py
"""

import json
import shutil
import tempfile
from pathlib import Path

from intake import create_intake, get_item, update_item
from label import label_item
from pricing import approve_price, price_item

REPO = Path(__file__).resolve().parent.parent
GARMENT = "31679"


def main() -> None:
    ident = json.loads((REPO / "sample-outputs" / "identify" / f"{GARMENT}.json").read_text())
    photo = (REPO / "context-data" / "sample-inputs" / "garments" / GARMENT / "front.jpg").read_bytes()
    out_dir = REPO / "sample-outputs" / "labels"
    out_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        item = create_intake("HEL01", {"front": photo}, source_ref=f"dataset:garment/{GARMENT}", root=root)
        update_item(item.item_id, "to_price", {"sorting": {
            "triage": "Reuse", "condition": "B", "defects": ["stain"], "record": ident["fields"],
            "decided_by": "employee (simulated in this script)"}}, root)

        pricing = price_item(item.item_id, root)
        print("Suggestion:", pricing["reason"])
        approve_price(item.item_id, pricing["price"], root=root)  # employee accepts the suggestion
        done = label_item(item.item_id, root)

        shutil.copy(done.extra["label"]["path"], out_dir / f"{GARMENT}_label.png")
        record = {k: get_item(item.item_id, root).extra[k] for k in ("sorting", "pricing", "approval", "label")}
        record["label"]["path"] = f"sample-outputs/labels/{GARMENT}_label.png"
        record = {"item_id": done.item_id, "status": done.status, **record}
        (out_dir / f"{GARMENT}_record.json").write_text(json.dumps(record, indent=2, ensure_ascii=False))
    print("Wrote", out_dir.relative_to(REPO))


if __name__ == "__main__":
    main()
