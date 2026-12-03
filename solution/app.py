"""Sorting-station demo UI. Run: .venv/bin/streamlit run solution/app.py

Flow (the human handles the garment once, never waits for the AI):
1 Sort: the employee, holding the garment, decides triage, condition and defects. No AI.
2 Photograph: only Reuse items: front + brand/care label. Then the next garment.
3 AI extraction (batch): the AI reads type, brand, size, material for all queued items in parallel.
4 Review: an employee confirms or corrects each AI record (unsure fields are left blank).
5 Price suggestion from the store price table → the employee approves or changes it → 6 barcode label.
"""

import csv
import io
from pathlib import Path

import streamlit as st

from identify import CATEGORIES, GARMENT_TYPES, QUEUE_STATUS, extract_queue
from intake import PHOTO_SLOTS, STORES, IntakeError, add_photos, get_item, list_items
from label import LabelError, label_item
from pricing import (MAX_PRICE, MIN_PRICE, OVERRIDE_REASONS, PricingError, approve_price, fmt_eur, price_history,
                     price_item, send_to_expert)
from sorting import CONDITION, DEFECTS, REVIEW_STATUSES, TRIAGE, SortingError, confirm_record, sort_item

SAMPLES = Path(__file__).resolve().parent.parent / "context-data" / "sample-inputs" / "garments"
SLOT_LABELS = {"front": "Front", "back": "Back", "brand": "Brand / care label"}

st.set_page_config(page_title="Sorting station", layout="wide")

with st.sidebar:
    st.header("Station")
    store = st.selectbox("Store", list(STORES), format_func=lambda c: f"{c} — {STORES[c]}")
    st.caption("Demo store codes are fictional. Sample photos: Zenodo Second-Hand Fashion "
               "dataset (CC-BY-4.0, RISE / Wargön Innovation / Myrorna).")
    st.caption("Employee: decides triage, condition and price. AI: only extracts brand, size, material and "
               "type from photos of Reuse items, in a batch.")

# --------------------------------------------------------------------------- 1 · Sort (human only)
st.title("1 · Sort")
st.write("Hold the garment and decide. No AI here: condition needs the garment in hand "
         "(the AI agreed with human sorters on only 21% of items and spotted 0 of 13 stains).")

with st.form("sort", clear_on_submit=True):
    triage = st.radio("Where does it go?", list(TRIAGE), format_func=lambda t: f"{t} — {TRIAGE[t]}", index=None)
    condition = st.radio("Condition (required for Reuse)", list(CONDITION),
                         format_func=lambda c: f"{c} — {CONDITION[c]}", index=None, horizontal=True)
    defects = st.multiselect("Defects found", DEFECTS)
    remark = st.text_input("Remark (optional)", max_chars=500, placeholder="e.g. small hole under left arm")
    if st.form_submit_button("Save decision", type="primary"):
        try:
            item = sort_item(store, triage, condition, defects, remark)
        except (SortingError, IntakeError) as e:
            st.error(str(e))
        else:
            if item.status == "to_photo":
                st.session_state["to_photo"] = item.item_id
            else:
                st.success(f"{item.item_id}: {triage}. No photo needed. Take the next garment.")

# --------------------------------------------------------------------------- 2 · Photograph (Reuse only)
photo_id = st.session_state.get("to_photo")
if photo_id and get_item(photo_id).status == "to_photo":
    st.divider()
    st.title(f"2 · Photograph — {photo_id}")
    st.write("Front and brand/care label. Then put the garment on the rail and take the next one; "
             "the AI reads the photos later in a batch.")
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

    if st.button("Save photos → AI queue", type="primary", disabled=not photos):
        try:
            add_photos(photo_id, photos, QUEUE_STATUS, source_ref)
        except IntakeError as e:
            st.error(str(e))
        else:
            st.session_state.pop("camera_photos", None)
            st.session_state.pop("to_photo", None)
            st.rerun()

# --------------------------------------------------------------------------- 3 · AI extraction (batch)
st.divider()
st.title("3 · AI extraction (batch)")
queued = list_items(status=QUEUE_STATUS, limit=10_000)
st.write(f"**{len(queued)}** photographed item(s) waiting for the AI. The AI only reads type, brand, size and "
         "material; it does not judge condition or price.")
if st.button(f"Run AI on {len(queued)} item(s)", disabled=not queued):
    bar = st.progress(0.0, text="AI is reading the labels…")
    results = extract_queue(on_done=lambda n, total: bar.progress(n / total, text=f"{n}/{total} done"))
    failed = [i for i, r in results.items() if r != "ok"]
    if failed:
        st.warning(f"AI failed on {len(failed)} item(s): {', '.join(failed)}. They are in the review queue to fill "
                   "in by hand.")
    st.rerun()

# --------------------------------------------------------------------------- 4 · Review the AI records
st.divider()
st.title("4 · Review records")
to_review = [i for s in REVIEW_STATUSES for i in list_items(status=s, limit=10_000)]
to_review.sort(key=lambda i: i.item_id)
if not to_review:
    st.caption("Nothing to review.")
else:
    rid = st.selectbox(f"{len(to_review)} item(s) to review", [i.item_id for i in to_review])
    item = get_item(rid)
    ident = item.extra.get("identification") or {}
    ai, conf, low = ident.get("fields", {}), ident.get("confidence", {}), set(ident.get("low_confidence", []))
    s = item.extra.get("sorting", {})

    left, right = st.columns([1, 2])
    with left:
        for slot in PHOTO_SLOTS:
            if slot in item.photos:
                st.image(item.photos[slot], caption=SLOT_LABELS[slot], width="stretch")
    with right:
        st.info(f"Sorter's decision: **{s.get('triage')}**, condition **{s.get('condition')}**"
                + (f", defects: {', '.join(s['defects'])}" if s.get("defects") else "")
                + (f". Remark: {item.remark}" if item.remark else ""))
        if item.status == "extract_failed":
            st.warning(f"AI extraction failed ({item.extra.get('identification_error', 'unknown')}). "
                       "Fill in the record by hand.")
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

        with st.form(f"review_{rid}"):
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
            if st.form_submit_button("Confirm record → price", type="primary"):
                try:
                    confirm_record(rid, rec, removed)
                except SortingError as e:
                    st.error(str(e))
                else:
                    st.session_state["current"] = rid
                    st.rerun()

current = st.session_state.get("current")

# --------------------------------------------------------------------------- 4–6 · Price, approve, label
PRICE_STAGES = ("to_price", "approved", "labelled", "expert_review")
if current and get_item(current).status in PRICE_STAGES:
    st.divider()
    item = get_item(current)
    st.title(f"5 · Price & approve — {item.item_id}")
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
