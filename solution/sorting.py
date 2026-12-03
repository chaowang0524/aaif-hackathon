"""Stage 1 — Sort (human only) and stage 4 — Review the AI-extracted record.

Why this order (measured, see sample-outputs/assessment_v1_ai_triage.md): the AI agreed with human
sorters on triage in 21% of items and spotted 0 of 13 stains, because condition needs the garment in hand.
So the employee sorts first, holding the garment, with no AI and no waiting. Only items for our store
(Reuse) are photographed; the AI then reads brand, size and material from the photos in a batch, and an
employee confirms that record later. Export / repair / recycle items get a record (for volume figures) but
no photos and no AI call.

Every correction of an AI field is logged as an override (the KPI for how far the AI extraction can be trusted).
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from intake import create_intake, get_item, update_item

TRIAGE = {
    "Reuse": "Sell in our store",
    "Export": "Wearable, not for our shelf: to export partner",
    "Repair": "Fixable defect: to repair",
    "Recycle": "Not wearable: textile recycling",
}
CONDITION = {"A": "Like new", "B": "Good, light wear", "C": "Fair, visible wear"}  # needed for Reuse (pricing)
DEFECTS = ["stain", "hole", "pilling", "smell", "broken zip/button", "faded", "open seam"]
NEXT_STATUS = {"Reuse": "to_photo", "Export": "export", "Repair": "repair", "Recycle": "recycle"}
REVIEW_STATUSES = ("identified", "extract_failed")  # waiting for an employee to confirm the record


class SortingError(ValueError):
    pass


def sort_item(
    store: str,
    triage: str,
    condition: str | None = None,
    defects: list[str] | None = None,
    remark: str = "",
    root: Path | None = None,
    now: datetime | None = None,
    source_ref: str = "",
):
    """Register the employee's sorting decision as a new item. Reuse items go on to be photographed."""
    if triage not in TRIAGE:
        raise SortingError(f"Pick a triage outcome: {', '.join(TRIAGE)}")
    if triage == "Reuse" and condition not in CONDITION:
        raise SortingError("Items for our store need a condition grade (A/B/C) for pricing")
    if condition is not None and condition not in CONDITION:
        raise SortingError(f"Unknown condition {condition!r}")
    unknown = set(defects or []) - set(DEFECTS)
    if unknown:
        raise SortingError(f"Unknown defect(s): {sorted(unknown)}")
    sorting = {
        "triage": triage,
        "condition": condition,
        "defects": sorted(defects or []),
        "decided_by": "employee",
        "decided_at": (now or datetime.now()).isoformat(timespec="seconds"),
    }
    return create_intake(store, {}, remark, source_ref, root=root, now=now, require_photo=False,
                         status=NEXT_STATUS[triage], extra={"sorting": sorting})


def confirm_record(item_id: str, record: dict, personal_items_removed: bool = False, root: Path | None = None):
    """Store the employee-confirmed product record (AI pre-filled). The item moves on to pricing."""
    item = get_item(item_id, root)
    if item.status not in REVIEW_STATUSES:
        raise SortingError(f"Item {item_id} is not waiting for review (status {item.status})")
    ident = item.extra.get("identification") or {}
    ai = ident.get("fields", {})
    if ai.get("personal_items_visible") and not personal_items_removed:
        raise SortingError("AI flagged possible personal items: confirm they were removed first")

    record = {k: (v.strip() if isinstance(v, str) else v) or None for k, v in record.items()}
    overrides = {
        k: {"ai": ident.get("raw", {}).get(k), "final": v}
        for k, v in record.items()
        if k in ai and _norm(ident.get("raw", {}).get(k)) != _norm(v)
    }
    sorting = {
        **item.extra.get("sorting", {}),
        "record": record,
        "overrides": overrides,
        "personal_items_removed": personal_items_removed,
        "record_confirmed_at": datetime.now().isoformat(timespec="seconds"),
    }
    return update_item(item_id, "to_price", {"sorting": sorting}, root)


def _norm(v):
    if isinstance(v, list):
        return [str(x).strip().lower() for x in v]
    return str(v).strip().lower() if v not in (None, "") else None
