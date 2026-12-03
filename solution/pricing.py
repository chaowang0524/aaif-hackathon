"""Stages 4–5 — Price suggestion (deterministic rule, no AI) and the employee's price decision.

Stage 4 `price_item`: the store's price table (base price per garment type, brand tier) and the
employee's condition grade and defects give a suggested price point plus a one-line reason. The AI
never invents a price: it only supplied the garment type and brand, which the employee confirmed.

Stage 5 `approve_price` ◆: the employee accepts the suggestion or types any other price. Any change
needs a reason. Suggested, final (and later sold) price are all kept on the item, so the store can measure
how good the suggestions are and recalibrate the table from its own sales (see `price_history`).

Price table location (config via env): PRICE_TABLE_DIR, default <repo>/context-data/reference-data.
"""

from __future__ import annotations

import csv
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from intake import get_item, list_items, update_item

PRICE_POINTS = [2, 3, 5, 8, 10, 15, 20, 30, 50]  # EUR; suggestions are snapped to these
MIN_PRICE, MAX_PRICE = 0.5, 5000.0  # the employee may set any price in this range (sanity bounds)
TIER_MULT = {"budget": 1.0, "mid": 1.5, "premium": 2.5}
COND_MULT = {"A": 1.0, "B": 0.7, "C": 0.5}
DEFECT_CUT, MAX_DEFECT_CUT = 0.10, 0.30
OVERRIDE_REASONS = [
    "better brand / quality than listed",
    "worse condition than graded",
    "seasonal demand",
    "store stock level",
    "other",
]


class PricingError(ValueError):
    """Input the employee needs to fix (wrong status, price not a price point, missing reason)."""


@dataclass
class PriceTable:
    version: str
    base: dict[str, float]  # garment_type -> EUR
    tiers: dict[str, str]  # normalised brand -> tier


@dataclass
class PriceSuggestion:
    price: int
    range: tuple[int, int]  # neighbouring price points (guideline range shown to the employee)
    raw: float  # value before rounding down to a price point
    tier: str
    reason: str
    high_value: bool
    price_table_version: str


def table_dir() -> Path:
    default = Path(__file__).resolve().parent.parent / "context-data" / "reference-data"
    return Path(os.getenv("PRICE_TABLE_DIR", default))


def _read_csv(path: Path) -> tuple[list[dict], dict[str, str]]:
    """Rows plus `# key: value` comment metadata."""
    meta, lines = {}, []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            if ":" in line:
                k, v = line[1:].split(":", 1)
                meta[k.strip()] = v.strip()
        elif line.strip():
            lines.append(line)
    return list(csv.DictReader(lines)), meta


@lru_cache(maxsize=4)
def load_table(directory: Path | None = None) -> PriceTable:
    d = directory or table_dir()
    base_rows, meta = _read_csv(d / "base_prices.csv")
    tier_rows, _ = _read_csv(d / "brand_tiers.csv")
    base = {r["garment_type"].strip(): float(r["base_price_eur"]) for r in base_rows}
    tiers = {norm_brand(r["brand"]): r["tier"].strip() for r in tier_rows}
    bad = set(tiers.values()) - set(TIER_MULT)
    if bad or "Other" not in base:
        raise ValueError(f"Price table invalid: unknown tiers {bad} or no 'Other' row")
    return PriceTable(meta.get("price_table_version", "unversioned"), base, tiers)


def norm_brand(brand: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (brand or "").lower())


def snap_down(raw: float) -> int:
    """Largest price point <= raw (minimum the lowest point)."""
    return max([p for p in PRICE_POINTS if p <= raw + 1e-9], default=PRICE_POINTS[0])


def neighbours(price: int, steps: int = 1) -> tuple[int, int]:
    i = PRICE_POINTS.index(price)
    return PRICE_POINTS[max(i - steps, 0)], PRICE_POINTS[min(i + steps, len(PRICE_POINTS) - 1)]


def suggest_price(record: dict, condition: str, defects: list[str] | None = None,
                  table: PriceTable | None = None) -> PriceSuggestion:
    if condition not in COND_MULT:
        raise PricingError(f"Condition must be one of {list(COND_MULT)} to price an item")
    table = table or load_table()
    gtype = record.get("garment_type") or "Other"
    if gtype not in table.base:
        gtype = "Other"
    brand = (record.get("brand") or "").strip()
    tier = table.tiers.get(norm_brand(brand), "budget")
    n_def = len(defects or [])
    cut = min(DEFECT_CUT * n_def, MAX_DEFECT_CUT)

    base = table.base[gtype]
    raw = base * TIER_MULT[tier] * COND_MULT[condition] * (1 - cut)
    price = snap_down(raw)
    reason = (f"{gtype} €{base:g} × {tier} brand ({brand or 'unknown'}) ×{TIER_MULT[tier]:g}"
              f" × cond. {condition} ×{COND_MULT[condition]:g}")
    if n_def:
        reason += f" − {n_def} defect{'s' if n_def > 1 else ''} ({cut:.0%})"
    reason += f" = €{raw:.2f} → €{price}"
    return PriceSuggestion(price, neighbours(price), round(raw, 2), tier, reason,
                           high_value=(tier == "premium" and condition == "A"),
                           price_table_version=table.version)


def price_item(item_id: str, root: Path | None = None) -> dict:
    """Stage 4: compute the suggestion for a sorted Reuse item and store it in extra['pricing']."""
    item = get_item(item_id, root)
    if item.status != "to_price":
        raise PricingError(f"Item is '{item.status}', only 'to_price' items can be priced")
    s = item.extra.get("sorting") or {}
    sug = suggest_price(s.get("record") or {}, s.get("condition"), s.get("defects"))
    pricing = {**asdict(sug), "computed_at": _now()}
    update_item(item_id, "to_price", {"pricing": pricing}, root)
    return pricing


def approve_price(item_id: str, final_price: float, reason: str | None = None, note: str = "",
                  root: Path | None = None):
    """Stage 5 ◆: the employee's decision. A change from the suggestion requires a reason."""
    item = get_item(item_id, root)
    pricing = item.extra.get("pricing")
    if item.status != "to_price" or not pricing:
        raise PricingError("Item has no price suggestion to approve")
    try:
        final_price = round(float(final_price), 2)
    except (TypeError, ValueError):
        raise PricingError("Enter the final price as a number") from None
    if not MIN_PRICE <= final_price <= MAX_PRICE:
        raise PricingError(f"Price must be between €{MIN_PRICE:g} and €{MAX_PRICE:g}")
    if final_price.is_integer():
        final_price = int(final_price)
    changed = final_price != pricing["price"]
    if changed and reason not in OVERRIDE_REASONS:
        raise PricingError("Changing the suggested price needs a reason")
    if reason == "other" and not note.strip():
        raise PricingError("Reason 'other' needs a short note")
    approval = {
        "suggested": pricing["price"],
        "final": final_price,
        "changed": changed,
        "change_pct": round(100 * (final_price - pricing["price"]) / pricing["price"], 1),
        "reason": reason if changed else None,
        "note": note.strip() if changed else "",
        "price_table_version": pricing["price_table_version"],
        "decided_by": "employee",
        "decided_at": _now(),
    }
    return update_item(item_id, "approved", {"approval": approval}, root)


def send_to_expert(item_id: str, note: str = "", root: Path | None = None):
    """Stage 5 alternative for possible high-value items: no shelf label, goes to online sales / expert."""
    item = get_item(item_id, root)
    if item.status != "to_price":
        raise PricingError(f"Item is '{item.status}', not waiting for a price")
    return update_item(item_id, "expert_review",
                       {"approval": {"expert_review": True, "note": note.strip(),
                                     "decided_by": "employee", "decided_at": _now()}}, root)


def price_history(root: Path | None = None, limit: int = 10_000) -> list[dict]:
    """One row per priced item: suggested vs final (vs sold, once sales are recorded). The base for
    the override-rate KPI and for recalibrating the price table from the store's own sales."""
    rows = []
    for it in list_items(root, limit=limit):
        p, a = it.extra.get("pricing"), it.extra.get("approval") or {}
        if not p:
            continue
        rec = (it.extra.get("sorting") or {}).get("record") or {}
        sale = it.extra.get("sale") or {}
        rows.append({
            "item_id": it.item_id, "store": it.store, "status": it.status,
            "garment_type": rec.get("garment_type"), "brand": rec.get("brand"), "tier": p.get("tier"),
            "condition": (it.extra.get("sorting") or {}).get("condition"),
            "suggested_price": p.get("price"), "final_price": a.get("final"),
            "changed": a.get("changed"), "override_reason": a.get("reason"),
            "price_table_version": p.get("price_table_version"),
            "labelled_at": (it.extra.get("label") or {}).get("labelled_at"),
            "sold_price": sale.get("sold_price"), "sold_at": sale.get("sold_at"),
        })
    return rows


def fmt_eur(price) -> str:
    """€8 for whole euros, €7.50 otherwise."""
    return f"€{price:g}" if float(price).is_integer() else f"€{price:.2f}"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")
