"""Sorting-station demo UI. Run: .venv/bin/streamlit run solution/app.py

Flow: 1 Intake (photos + remark) → 3 AI identification (pre-fills the product record) →
2 the employee sorts (triage, condition, defects) and confirms or corrects the record →
4 price suggestion from the store price table → 5 the employee approves or changes it → 6 barcode label.
"""

import csv
import io
from pathlib import Path

import streamlit as st

from identify import CATEGORIES, GARMENT_TYPES, identify_item
from intake import PHOTO_SLOTS, STORES, IntakeError, create_intake, get_item, list_items
from label import LabelError, label_item
from pricing import (MAX_PRICE, MIN_PRICE, OVERRIDE_REASONS, PricingError, approve_price, fmt_eur, price_history,
                     price_item, send_to_expert)
from sorting import CONDITION, DEFECTS, TRIAGE, SortingError, record_sorting

SAMPLES = Path(__file__).resolve().parent.parent / "context-data" / "sample-inputs" / "garments"
SLOT_LABELS = {"front": "Front", "back": "Back", "brand": "Brand / care label"}

st.set_page_config(page_title="Sorting station", layout="wide")

with st.sidebar:
    st.header("Station")
    store = st.selectbox("Store", list(STORES), format_func=lambda c: f"{c} — {STORES[c]}")
    st.caption("Demo store codes are fictional. Sample photos: Zenodo Second-Hand Fashion "
               "dataset (CC-BY-4.0, RISE / Wargön Innovation / Myrorna).")
    st.caption("AI: identifies the garment from photos. Employee: decides triage, condition and price.")

# --------------------------------------------------------------------------- 1 · Intake
st.title("1 · Intake")
st.write("Photograph the item. Add a remark only for what a photo can't show "
         "(e.g. *zipper broken*, *smells of smoke*).")

source = st.radio("Photo source", ["Sample garment", "Upload", "Camera"], horizontal=True)
photos: dict[str, bytes] = {}
source_ref = ""

if source == "Sample garment":
    garments = sorted(p.name for p in SAMPLES.iterdir() if p.is_dir()) if SAMPLES.exists() else []
    if not garments:
        st.warning("No sample garments found. Run `.venv/bin/python solution/prepare_samples.py` first.")
    else:
        gid = st.selectbox("Sample garment", garments)
        source_ref = f"dataset:garment/{gid}"
        for slot in PHOTO_SLOTS:
            f = SAMPLES / gid / f"{slot}.jpg"
            if f.exists():
                photos[slot] = f.read_bytes()
elif source == "Upload":
    cols = st.columns(len(PHOTO_SLOTS))
    for col, slot in zip(cols, PHOTO_SLOTS):
        up = col.file_uploader(SLOT_LABELS[slot], type=["jpg", "jpeg", "png", "webp"], key=f"up_{slot}")
        if up:
            photos[slot] = up.getvalue()
else:
    slot = st.selectbox("Which side are you photographing?", PHOTO_SLOTS, format_func=SLOT_LABELS.get)
    shot = st.camera_input("Camera")
    if shot:
        st.session_state.setdefault("camera_photos", {})[slot] = shot.getvalue()
    photos = dict(st.session_state.get("camera_photos", {}))
    if photos and st.button("Clear camera photos"):
        st.session_state["camera_photos"] = {}
        st.rerun()

if photos:
    cols = st.columns(len(PHOTO_SLOTS))
    for col, slot in zip(cols, PHOTO_SLOTS):
        if slot in photos:
            col.image(photos[slot], caption=SLOT_LABELS[slot], width="stretch")
        else:
            col.caption(f"{SLOT_LABELS[slot]}: no photo")

remark = st.text_input("Remark (optional)", max_chars=500, placeholder="e.g. small hole under left arm")

if st.button("Register item", type="primary", disabled=not photos):
    try:
        item = create_intake(store, photos, remark, source_ref)
    except IntakeError as e:
        st.error(str(e))
    else:
        st.session_state.pop("camera_photos", None)
        st.session_state["current"] = item.item_id
        with st.spinner("AI is identifying the garment…"):
            try:
                identify_item(item)
            except Exception as e:  # AI down or bad answer: the employee fills the record by hand
                st.warning(f"AI identification failed ({type(e).__name__}). Fill in the record by hand.")

# --------------------------------------------------------------------------- 2 · Sort & confirm
current = st.session_state.get("current")
if current:
    st.divider()
    item = get_item(current)
    st.title(f"2 · Sort & confirm — {item.item_id}")
    ident = item.extra.get("identification") or {}
    ai, conf, low = ident.get("fields", {}), ident.get("confidence", {}), set(ident.get("low_confidence", []))

    left, right = st.columns([1, 2])
    with left:
        for slot in PHOTO_SLOTS:
            if slot in item.photos:
                st.image(item.photos[slot], caption=SLOT_LABELS[slot], width="stretch")
        if item.remark:
            st.info(f"Remark: {item.remark}")

    with right:
        if item.status not in ("intake", "identified"):
            s = item.extra.get("sorting", {})
            st.success(f"Sorted as **{s.get('triage')}** → status `{item.status}`. "
                       f"{len(s.get('overrides', {}))} AI field(s) corrected.")
        if ai.get("personal_items_visible"):
            st.error("AI flagged possible personal items (name tag, receipt, document…). "
                     "Remove them; they are not stored.")

        def hint(name: str) -> str:
            c = conf.get(name, {})
            if name in low:
                return f"AI unsure (confidence {c.get('confidence_score')}): please fill in. {c.get('confidence_reason', '')}"
            return f"AI confidence {c.get('confidence_score')}: {c.get('confidence_reason', '')}" if c else "Fill in by hand."

        def pick(options: list[str], value) -> int | None:
            return options.index(value) if value in options else None

        with st.form("sorting"):
            st.subheader("Your decision")
            triage = st.radio("Where does it go?", list(TRIAGE), format_func=lambda t: f"{t} — {TRIAGE[t]}",
                              index=None, horizontal=False)
            condition = st.radio("Condition (required for Reuse)", list(CONDITION),
                                 format_func=lambda c: f"{c} — {CONDITION[c]}", index=None, horizontal=True)
            defects = st.multiselect("Defects found", DEFECTS)

            st.subheader("Product record (AI pre-filled — check it)")
            c1, c2 = st.columns(2)
            rec = {
                "garment_type": c1.selectbox("Type", GARMENT_TYPES, index=pick(GARMENT_TYPES, ai.get("garment_type")),
                                             help=hint("garment_type")),
                "category": c2.selectbox("Category", CATEGORIES, index=pick(CATEGORIES, ai.get("category")),
                                         help=hint("category")),
                "brand": c1.text_input("Brand", ai.get("brand") or "", help=hint("brand")),
                "size": c2.text_input("Size", ai.get("size") or "", help=hint("size")),
                "material": c1.text_input("Material", ai.get("material") or "", help=hint("material")),
                "pattern": c2.text_input("Pattern", ai.get("pattern") or "", help=hint("pattern")),
                "colors": [c.strip() for c in c1.text_input(
                    "Colours (comma-separated)", ", ".join(ai.get("colors") or []), help=hint("colors")).split(",")
                    if c.strip()],
                "description": c2.text_input("Label description", ai.get("description") or "", help=hint("description")),
            }
            if low:
                st.caption(f"Left blank because the AI was unsure: {', '.join(sorted(low))}")
            removed = st.checkbox("Personal items removed", value=False) if ai.get("personal_items_visible") else False

            if st.form_submit_button("Confirm", type="primary"):
                try:
                    done = record_sorting(item.item_id, triage, rec, condition if condition else None,
                                          defects, removed)
                except SortingError as e:
                    st.error(str(e))
                else:
                    st.rerun()

# --------------------------------------------------------------------------- 4–6 · Price, approve, label
PRICE_STAGES = ("to_price", "approved", "labelled", "expert_review")
if current and get_item(current).status in PRICE_STAGES:
    st.divider()
    item = get_item(current)
    st.title(f"4 · Price & 5 · Approve — {item.item_id}")
    st.caption("The price comes from the store's price table (SYNTHETIC demo table), not from the AI. "
               "You make the final decision.")

    if item.status == "to_price":
        pricing = item.extra.get("pricing")
        if not pricing:
            try:
                pricing = price_item(item.item_id)
            except PricingError as e:
                st.error(str(e))
        if pricing:
            c1, c2 = st.columns([1, 2])
            c1.metric("Suggested price", f"€{pricing['price']}",
                      help=f"Guideline €{pricing['range'][0]}–{pricing['range'][1]}")
            c2.write(f"**Why:** {pricing['reason']}")
            c2.caption(f"Price table {pricing['price_table_version']}")
            if pricing["high_value"]:
                st.warning("Possible high-value item (premium brand, like new): consider online sale or an "
                           "expert check instead of the shelf.")

            with st.form("approve"):
                final = st.number_input("Final price (€)", min_value=MIN_PRICE, max_value=MAX_PRICE,
                                        value=float(pricing["price"]), step=0.5, format="%.2f",
                                        help="Pre-filled with the suggestion. Type any price you decide on.")
                reason = st.selectbox("Reason, if you change the price", OVERRIDE_REASONS, index=None)
                note = st.text_input("Note (required for 'other')", max_chars=200)
                b1, b2 = st.columns(2)
                ok = b1.form_submit_button("Approve price", type="primary")
                expert = b2.form_submit_button("Send to online / expert", disabled=not pricing["high_value"])
            if ok or expert:
                try:
                    if expert:
                        send_to_expert(item.item_id, note)
                    else:
                        approve_price(item.item_id, final, reason, note)
                        label_item(item.item_id)  # stage 6 follows the approval directly
                except (PricingError, LabelError) as e:
                    st.error(str(e))
                else:
                    st.rerun()

    elif item.status == "expert_review":
        st.info("Sent to online sales / expert review. No shelf label printed.")

    else:
        a = item.extra.get("approval", {})
        changed = (f" (changed from {fmt_eur(a['suggested'])}: {a['reason']})" if a.get("changed")
                   else " (suggestion accepted)")
        st.success(f"Approved at **{fmt_eur(a.get('final'))}**{changed}.")
        st.title("6 · Label")
        if item.status == "approved":  # e.g. label rendering failed earlier: retry
            if st.button("Create label"):
                try:
                    label_item(item.item_id)
                except LabelError as e:
                    st.error(str(e))
                else:
                    st.rerun()
        else:
            path = Path(item.extra["label"]["path"])
            if path.exists():
                st.image(str(path), width=400)
                st.download_button("Download label (PNG, 50×30 mm)", path.read_bytes(),
                                   file_name=f"{item.item_id}.png", mime="image/png")
                st.caption("No printer integration in this demo: print the PNG on a label printer.")
            else:
                st.warning("Label file missing on disk.")
                if st.button("Recreate label"):
                    label_item(item.item_id)
                    st.rerun()

# --------------------------------------------------------------------------- Recent items
st.divider()
st.subheader("Recent items")
items = list_items(limit=20)
if items:
    st.dataframe(
        [{"item_id": i.item_id, "status": i.status,
          "type": (i.extra.get("sorting", {}).get("record") or i.extra.get("identification", {}).get("fields", {}))
          .get("garment_type"),
          "triage": i.extra.get("sorting", {}).get("triage"),
          "AI fields corrected": len(i.extra.get("sorting", {}).get("overrides", {})),
          "suggested €": (i.extra.get("pricing") or {}).get("price"),
          "final €": (i.extra.get("approval") or {}).get("final"),
          "remark": i.remark, "source": i.source_ref} for i in items],
        hide_index=True, width="stretch",
    )
else:
    st.caption("No items yet.")

history = price_history()
if history:
    st.subheader("Price history")
    changed = [r for r in history if r["changed"] is not None]
    if changed:
        rate = sum(r["changed"] for r in changed) / len(changed)
        st.metric("Price overrides", f"{rate:.0%}", help=f"{len(changed)} approved prices; share the employee changed")
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(history[0]))
    w.writeheader()
    w.writerows(history)
    st.download_button("Download price history (CSV)", buf.getvalue(), file_name="price_history.csv",
                       mime="text/csv")
    st.caption("Suggested vs final price per item, with the price-table version. `sold_price` stays empty "
               "until till data is connected (not built yet).")
