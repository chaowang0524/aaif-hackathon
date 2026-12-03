"""Inventory page: every registered item as stock, item lookup by barcode/ID, and manual sale recording."""

import csv
import io
from pathlib import Path

import streamlit as st

from intake import STORES, get_item
from inventory import STATUS_LABELS, InventoryError, inventory_rows, record_sale, summary
from pricing import MAX_PRICE, fmt_eur


st.title("Inventory")
st.caption("Today, hundreds of thousands of donated items a year are priced and labelled by hand with no item-level "
           "record. Every item registered at the sorting station lands here: what it is, its price and why, "
           "where it is in the workflow, and whether it sold.")

rows = inventory_rows()
if not rows:
    st.info("No items yet. Register one on the sorting-station page.")
    st.stop()

# --------------------------------------------------------------------------- Filters + KPIs
f1, f2, f3, f4 = st.columns([1, 2, 1, 2])
store = f1.selectbox("Store", ["All", *STORES])
statuses = f2.multiselect("Status", list(dict.fromkeys(STATUS_LABELS.values())))
types = f3.multiselect("Type", sorted({r["type"] for r in rows if r["type"]}))
query = f4.text_input("Search (ID, brand, description)")

q = query.strip().lower()
view = [r for r in rows
        if (store == "All" or r["store"] == store)
        and (not statuses or r["status"] in statuses)
        and (not types or r["type"] in types)
        and (not q or any(q in str(r[k] or "").lower() for k in ("item_id", "brand", "description")))]

k = summary(view)
c = st.columns(6)
c[0].metric("Items", k["registered"])
c[1].metric("On shelf", k["on_shelf"])
c[2].metric("Shelf value", fmt_eur(k["shelf_value_eur"]))
c[3].metric("Sold", k["sold"])
c[4].metric("Revenue", fmt_eur(k["revenue_eur"]))
c[5].metric("Median days on shelf", k["median_days_on_shelf"] if k["median_days_on_shelf"] is not None else "–")

# --------------------------------------------------------------------------- What the database shows
WORK = ["Waiting for photo", "Waiting for AI", "Waiting for review", "Waiting for review (AI failed)",
        "Waiting for price", "Price approved", "Expert / online"]
t1, t2, t3 = st.tabs(["Work queue", "Slow stock", "By type"])
with t1:
    st.caption("Items still in the workflow, so the store manager sees the backlog at a glance.")
    counts = {s: sum(r["status"] == s for r in view) for s in WORK}
    st.bar_chart({k: v for k, v in counts.items() if v} or {"(empty)": 0}, horizontal=True)
with t2:
    days = st.slider("On shelf longer than (days)", 7, 90, 30)
    slow = [r for r in view if r["age_days"] is not None and r["age_days"] >= days]
    st.caption(f"{len(slow)} item(s) on the shelf ≥ {days} days: candidates for a markdown or a move to "
               "another store. The manager decides; nothing changes automatically.")
    if slow:
        st.dataframe(sorted(slow, key=lambda r: -r["age_days"]), hide_index=True, width="stretch",
                     column_order=["item_id", "store", "type", "brand", "final_eur", "age_days"])
with t3:
    by = {}
    for r in view:
        if r["type"]:
            b = by.setdefault(r["type"], {"type": r["type"], "items": 0, "on_shelf": 0, "sold": 0, "_p": []})
            b["items"] += 1
            b["on_shelf"] += r["status"] == "On shelf"
            b["sold"] += r["status"] == "Sold"
            if r["final_eur"] is not None:
                b["_p"].append(r["final_eur"])
    table = []
    for b in sorted(by.values(), key=lambda b: -b["items"]):
        ps = sorted(b.pop("_p"))
        b["median_price_eur"] = ps[len(ps) // 2] if ps else None
        b["sell_through_%"] = round(100 * b["sold"] / (b["sold"] + b["on_shelf"])) if b["sold"] + b["on_shelf"] else None
        table.append(b)
    st.caption("Stock, median approved price and sell-through per garment type: the reference prices "
               "the brief says are missing, built from the stores' own data.")
    st.dataframe(table, hide_index=True, width="stretch")

st.subheader("All items")
st.dataframe(view, hide_index=True, width="stretch",
             column_order=["item_id", "store", "status", "type", "brand", "size", "condition", "description",
                           "suggested_eur", "final_eur", "sold_eur", "days_on_shelf", "registered"])
buf = io.StringIO()
w = csv.DictWriter(buf, fieldnames=list(view[0]) if view else list(rows[0]))
w.writeheader()
w.writerows(view)
st.download_button("Download inventory (CSV)", buf.getvalue(), file_name="inventory.csv", mime="text/csv")

# --------------------------------------------------------------------------- Item lookup + sale
st.divider()
st.subheader("Find an item")
st.caption("Scan the label barcode (a USB scanner types the ID) or type the item ID.")
item_id = st.text_input("Item ID", placeholder="HEL01-261203-0001").strip()
if item_id:
    try:
        item = get_item(item_id)
    except KeyError:
        st.error(f"No item {item_id!r}")
    else:
        e = item.extra
        rec = (e.get("sorting") or {}).get("record") or (e.get("identification") or {}).get("fields") or {}
        left, mid, right = st.columns([1, 2, 1])
        with left:
            for slot, path in item.photos.items():
                if Path(path).exists():
                    st.image(path, caption=slot, width="stretch")
        with mid:
            st.markdown(f"**{item.item_id}** · {STORES.get(item.store, item.store)} · "
                        f"**{STATUS_LABELS.get(item.status, item.status)}**")
            st.table({k: [", ".join(v) if isinstance(v, list) else v] for k, v in rec.items() if v})
            p, a, sale = e.get("pricing") or {}, e.get("approval") or {}, e.get("sale") or {}
            if p:
                st.write(f"Suggested {fmt_eur(p['price'])}: {p['reason']}")
            if a.get("final") is not None:
                st.write(f"Final {fmt_eur(a['final'])}" + (f" (changed: {a['reason']})" if a.get("changed") else ""))
            if sale:
                st.success(f"Sold for {fmt_eur(sale['sold_price'])} on {sale['sold_at'][:10]} "
                           f"after {sale['days_on_shelf']} day(s) on the shelf.")
        with right:
            label = Path((e.get("label") or {}).get("path", ""))
            if label.is_file():
                st.image(str(label), caption="Label", width="stretch")

        if item.status == "labelled":
            with st.form("sale"):
                st.markdown("**Record sale** (manual stand-in for the till)")
                sold = st.number_input("Sold price (€)", min_value=0.0, max_value=MAX_PRICE,
                                       value=float(a.get("final") or 0), step=0.5, format="%.2f")
                if st.form_submit_button("Mark as sold", type="primary"):
                    try:
                        record_sale(item.item_id, sold)
                    except InventoryError as err:
                        st.error(str(err))
                    else:
                        st.rerun()
