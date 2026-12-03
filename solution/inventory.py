"""Inventory: the item-level product database as stock, plus stage 7 (sale).

`inventory_rows` flattens every item into one row (what it is, where it is in the workflow, its prices).
`record_sale` is a MANUAL stand-in for the till: the employee scans/types the item ID and the sold price.
It fills `sold_price`, `sold_at` and `days_on_shelf`, the data the price-table calibration (stage 8) needs.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from intake import get_item, list_items, update_item
from pricing import MAX_PRICE

STATUS_LABELS = {
    "intake": "Registered", "to_photo": "Waiting for photo", "to_identify": "Waiting for AI",
    "identified": "Waiting for review", "extract_failed": "Waiting for review (AI failed)", "to_price": "Waiting for price",
    "approved": "Price approved", "labelled": "On shelf", "sold": "Sold",
    "expert_review": "Expert / online", "export": "Export", "repair": "Repair", "recycle": "Recycle",
}


class InventoryError(ValueError):
    pass


def inventory_rows(root: Path | None = None) -> list[dict]:
    rows = []
    for it in list_items(root, limit=100_000):
        e = it.extra
        s = e.get("sorting") or {}
        rec = s.get("record") or (e.get("identification") or {}).get("fields") or {}
        a, sale, label = e.get("approval") or {}, e.get("sale") or {}, e.get("label") or {}
        rows.append({
            "item_id": it.item_id, "store": it.store, "status": STATUS_LABELS.get(it.status, it.status),
            "registered": it.created_at, "type": rec.get("garment_type"), "category": rec.get("category"),
            "brand": rec.get("brand"), "size": rec.get("size"), "description": rec.get("description"),
            "condition": s.get("condition"), "defects": ", ".join(s.get("defects") or []),
            "suggested_eur": (e.get("pricing") or {}).get("price"), "final_eur": a.get("final"),
            "price_changed": a.get("changed"), "labelled_at": label.get("labelled_at"),
            "sold_eur": sale.get("sold_price"), "sold_at": sale.get("sold_at"),
            "days_on_shelf": sale.get("days_on_shelf"), "ai_fields_corrected": len(s.get("overrides") or {}),
            "age_days": _age(label.get("labelled_at")) if it.status == "labelled" else None,
        })
    return rows


def _age(ts: str | None) -> int | None:
    try:
        return max((datetime.now() - datetime.fromisoformat(ts)).days, 0)
    except (TypeError, ValueError):
        return None


def summary(rows: list[dict]) -> dict:
    on_shelf = [r for r in rows if r["status"] == "On shelf"]
    sold = [r for r in rows if r["status"] == "Sold"]
    days = sorted(r["days_on_shelf"] for r in sold if r["days_on_shelf"] is not None)
    return {
        "registered": len(rows),
        "on_shelf": len(on_shelf),
        "shelf_value_eur": round(sum(r["final_eur"] or 0 for r in on_shelf), 2),
        "sold": len(sold),
        "revenue_eur": round(sum(r["sold_eur"] or 0 for r in sold), 2),
        "median_days_on_shelf": days[len(days) // 2] if days else None,
    }


def record_sale(item_id: str, sold_price: float, root: Path | None = None, now: datetime | None = None):
    """Stage 7 (manual): mark a shelf item as sold at `sold_price`."""
    try:
        item = get_item(item_id.strip(), root)
    except KeyError:
        raise InventoryError(f"No item {item_id!r}") from None
    if item.status != "labelled":
        raise InventoryError(f"Item is '{STATUS_LABELS.get(item.status, item.status)}': only items on the "
                             "shelf can be sold")
    try:
        sold_price = round(float(sold_price), 2)
    except (TypeError, ValueError):
        raise InventoryError("Enter the sold price as a number") from None
    if not 0 <= sold_price <= MAX_PRICE:
        raise InventoryError(f"Sold price must be between €0 and €{MAX_PRICE:g}")
    now = now or datetime.now()
    labelled = datetime.fromisoformat(item.extra["label"]["labelled_at"])
    sale = {
        "sold_price": int(sold_price) if sold_price.is_integer() else sold_price,
        "sold_at": now.isoformat(timespec="seconds"),
        "days_on_shelf": max((now - labelled).days, 0),
        "source": "manual (inventory page)",
    }
    return update_item(item.item_id, "sold", {"sale": sale}, root)
