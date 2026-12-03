"""Inventory page: every registered item as stock, item lookup by barcode/ID, and manual sale recording."""

import csv
import io
from pathlib import Path

import streamlit as st

from intake import STORES, get_item
from inventory import STATUS_LABELS, InventoryError, inventory_rows, record_sale, summary
from pricing import MAX_PRICE, fmt_eur

st.set_page_config(page_title="Inventory", layout="wide")
st.title("Inventory")
st.caption("The product database built by the sorting station: every item, its record, price and status.")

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
