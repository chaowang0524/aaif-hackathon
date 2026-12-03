"""Stage 2 — Triage (human decision) + confirmation of the AI product record.

The employee is holding the garment, so they decide where it goes and in what condition it is; the AI
record (stage 3) is shown pre-filled and the employee confirms or corrects it. Every correction is
logged as an override (the KPI for how much the AI can be trusted, per field).
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from intake import get_item, update_item

TRIAGE = {
    "Reuse": "Sell in our store",
    "Export": "Wearable, not for our shelf: to export partner",
    "Repair": "Fixable defect: to repair",
    "Recycle": "Not wearable: textile recycling",
}
CONDITION = {"A": "Like new", "B": "Good, light wear", "C": "Fair, visible wear"}  # needed for Reuse (pricing)
DEFECTS = ["stain", "hole", "pilling", "smell", "broken zip/button", "faded", "open seam"]
NEXT_STATUS = {"Reuse": "to_price", "Export": "export", "Repair": "repair", "Recycle": "recycle"}


class SortingError(ValueError):
    pass


def record_sorting(
    item_id: str,
    triage: str,
    record: dict,
    condition: str | None = None,
    defects: list[str] | None = None,
    personal_items_removed: bool = False,
    root: Path | None = None,
):
    """Store the employee's triage and confirmed record. Returns the updated item."""
    if triage not in TRIAGE:
        raise SortingError(f"Pick a triage outcome: {', '.join(TRIAGE)}")
    if triage == "Reuse" and condition not in CONDITION:
        raise SortingError("Items for our store need a condition grade (A/B/C) for pricing")
    if condition is not None and condition not in CONDITION:
        raise SortingError(f"Unknown condition {condition!r}")
    unknown = set(defects or []) - set(DEFECTS)
    if unknown:
        raise SortingError(f"Unknown defect(s): {sorted(unknown)}")

    item = get_item(item_id, root)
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
        "triage": triage,
        "condition": condition,
        "defects": sorted(defects or []),
        "record": record,
        "overrides": overrides,
        "personal_items_removed": personal_items_removed,
        "decided_by": "employee",
        "decided_at": datetime.now().isoformat(timespec="seconds"),
    }
    return update_item(item_id, NEXT_STATUS[triage], {"sorting": sorting}, root)


def _norm(v):
    if isinstance(v, list):
        return [str(x).strip().lower() for x in v]
    return str(v).strip().lower() if v not in (None, "") else None
