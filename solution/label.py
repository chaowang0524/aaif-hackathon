"""Stage 6 — Label: printable barcode price label for an approved item (plus the stage-1 ID tag).

The label is a PNG of about 50 × 30 mm at 300 dpi with a Code128 barcode of the item ID (scanned at the
till to find the record), the approved price, a short description, size, brand and store code.
No printer driver integration: the UI prints the PNG through the browser's print dialog, or downloads it.

Labels are saved to <INTAKE_DATA_DIR>/labels/<item_id>.png.
"""

from __future__ import annotations

import io
from datetime import datetime
from pathlib import Path

import barcode
from barcode import Code128
from barcode.writer import ImageWriter
from PIL import Image, ImageDraw, ImageFont

from intake import IntakeItem, data_dir, get_item, update_item
from pricing import fmt_eur

DPI = 300
W, H = 591, 354  # 50 × 30 mm at 300 dpi


class LabelError(ValueError):
    pass


_FONT = Path(barcode.__file__).parent / "fonts" / "DejaVuSansMono.ttf"  # bundled, has the € glyph


def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(_FONT), size) if _FONT.exists() else ImageFont.load_default(size=size)


def _fit(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> str:
    if draw.textlength(text, font=font) <= max_w:
        return text
    while text and draw.textlength(text + "…", font=font) > max_w:
        text = text[:-1]
    return text.rstrip() + "…"


def render_label(item: IntakeItem) -> bytes:
    approval = item.extra.get("approval") or {}
    if approval.get("final") is None:
        raise LabelError("Item has no approved price")
    rec = (item.extra.get("sorting") or {}).get("record") or {}

    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    pad = 16

    price = fmt_eur(approval["final"])
    size_px = 96
    while size_px > 40 and d.textlength(price, font=_font(size_px)) > 0.6 * W:  # long prices shrink
        size_px -= 4
    d.text((pad, pad - 6 + (96 - size_px) // 2), price, font=_font(size_px), fill="black")
    side_x = pad + int(d.textlength(price, font=_font(size_px))) + 20
    d.text((side_x, pad + 8), _fit(d, rec.get("brand") or "", _font(30), W - side_x - pad),
           font=_font(30), fill="black")
    size = rec.get("size")
    d.text((side_x, pad + 50), _fit(d, f"Size {size}" if size else "", _font(30), W - side_x - pad),
           font=_font(30), fill="black")

    desc = rec.get("description") or rec.get("garment_type") or ""
    d.text((pad, 122), _fit(d, desc, _font(24), W - 2 * pad), font=_font(24), fill="black")

    bc = _barcode(item.item_id)
    bc.thumbnail((W - 2 * pad, H - 160))
    img.paste(bc, ((W - bc.width) // 2, 160))
    d.text((W - pad, H - pad), item.store, font=_font(20), fill="black", anchor="rb")

    out = io.BytesIO()
    img.save(out, format="PNG", dpi=(DPI, DPI))
    return out.getvalue()


def _barcode(item_id: str):
    return Code128(item_id, writer=ImageWriter()).render(
        {"module_height": 9.0, "module_width": 0.25, "quiet_zone": 2.0, "font_size": 7,
         "text_distance": 3.0, "dpi": DPI, "write_text": True, "background": "white"})


def render_id_tag(item: IntakeItem) -> bytes:
    """Temporary ID tag (same 50 × 30 mm) clipped on a Reuse/Repair garment at sorting, so the garment can be
    matched to its record later (review, labelling, back from repair). The price label replaces it."""
    s = item.extra.get("sorting") or {}
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    pad = 16
    head = " · ".join(x for x in (s.get("triage"), s.get("condition") and f"cond. {s['condition']}") if x)
    d.text((pad, pad), _fit(d, head or "ID tag", _font(40), W - 2 * pad), font=_font(40), fill="black")
    d.text((pad, pad + 54), "NOT A PRICE LABEL", font=_font(24), fill="black")
    bc = _barcode(item.item_id)
    bc.thumbnail((W - 2 * pad, H - 120))
    img.paste(bc, ((W - bc.width) // 2, 110))
    d.text((W - pad, H - pad), item.store, font=_font(20), fill="black", anchor="rb")
    out = io.BytesIO()
    img.save(out, format="PNG", dpi=(DPI, DPI))
    return out.getvalue()


def label_item(item_id: str, root: Path | None = None) -> IntakeItem:
    """Render, save and mark the item `labelled`. Re-labelling an already labelled item reprints it."""
    item = get_item(item_id, root)
    if item.status not in ("approved", "labelled"):
        raise LabelError(f"Item is '{item.status}': approve a price before labelling")
    png = render_label(item)
    path = (root or data_dir()) / "labels" / f"{item_id}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)
    prev = item.extra.get("label") or {}
    label = {"path": str(path), "labelled_at": prev.get("labelled_at") or _now(),
             "generated_count": prev.get("generated_count", 0) + 1}
    return update_item(item_id, "labelled", {"label": label}, root)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")
