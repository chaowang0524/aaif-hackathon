import io
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from intake import create_intake, get_item, update_item  # noqa: E402
from label import LabelError, label_item  # noqa: E402
from pricing import (  # noqa: E402
    PRICE_POINTS, PricingError, approve_price, fmt_eur, load_table, price_history, price_item, send_to_expert,
    snap_down, suggest_price,
)


def jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (50, 50), "blue").save(buf, format="JPEG")
    return buf.getvalue()


@pytest.fixture
def sorted_item(tmp_path):
    """A Reuse item after stage 2: Zara (mid) sweater, condition B, one defect."""
    it = create_intake("HEL01", {"front": jpeg()}, root=tmp_path)
    rec = {"garment_type": "Sweater", "brand": "ZARA", "size": "S", "description": "Black sweater"}
    update_item(it.item_id, "to_price",
                {"sorting": {"triage": "Reuse", "condition": "B", "defects": ["pilling"], "record": rec}}, tmp_path)
    return it


# --------------------------------------------------------------------------- stage 4: rule
def test_table_is_versioned_and_covers_all_garment_types():
    from identify import GARMENT_TYPES
    t = load_table()
    assert t.version != "unversioned"
    assert set(GARMENT_TYPES) <= set(t.base)


def test_mid_brand_condition_b_one_defect():
    s = suggest_price({"garment_type": "Sweater", "brand": "Zara"}, "B", ["pilling"])
    # 8 × 1.5 × 0.7 × 0.9 = 7.56 → rounds down to 5
    assert (s.raw, s.price, s.tier, s.range) == (7.56, 5, "mid", (3, 8))
    assert "€7.56 → €5" in s.reason and not s.high_value


def test_unknown_brand_is_budget_and_brand_match_is_normalised():
    assert suggest_price({"garment_type": "Coat", "brand": "No Name Ltd"}, "A").tier == "budget"
    assert suggest_price({"garment_type": "Coat", "brand": None}, "A").tier == "budget"
    assert suggest_price({"garment_type": "Coat", "brand": "tommy-hilfiger"}, "A").tier == "premium"


def test_defect_cut_is_capped_at_30_percent():
    five = suggest_price({"garment_type": "Coat"}, "A", ["a", "b", "c", "d", "e"])
    three = suggest_price({"garment_type": "Coat"}, "A", ["a", "b", "c"])
    assert five.raw == three.raw == 14.0


def test_rounds_down_with_minimum_and_unknown_type_falls_back_to_other():
    assert snap_down(7.99) == 5 and snap_down(8) == 8 and snap_down(0.4) == PRICE_POINTS[0]
    assert suggest_price({"garment_type": "Tank top"}, "C", ["x", "y", "z"]).price == 2
    assert suggest_price({"garment_type": "Spacesuit"}, "A").reason.startswith("Other")


def test_high_value_only_for_premium_in_condition_a():
    rec = {"garment_type": "Coat", "brand": "Marimekko"}
    assert suggest_price(rec, "A").high_value
    assert not suggest_price(rec, "B").high_value
    assert not suggest_price({"garment_type": "Coat", "brand": "Zara"}, "A").high_value


def test_condition_is_required():
    with pytest.raises(PricingError):
        suggest_price({"garment_type": "Coat"}, None)


# --------------------------------------------------------------------------- stage 5: approval
def test_accept_needs_no_reason_and_keeps_suggested_and_final(sorted_item, tmp_path):
    p = price_item(sorted_item.item_id, tmp_path)
    out = approve_price(sorted_item.item_id, p["price"], root=tmp_path)
    a = out.extra["approval"]
    assert out.status == "approved"
    assert (a["suggested"], a["final"], a["changed"], a["reason"]) == (5, 5, False, None)
    assert a["price_table_version"] == p["price_table_version"]


def test_change_requires_reason(sorted_item, tmp_path):
    price_item(sorted_item.item_id, tmp_path)
    with pytest.raises(PricingError):
        approve_price(sorted_item.item_id, 8, root=tmp_path)
    with pytest.raises(PricingError):
        approve_price(sorted_item.item_id, 8, reason="other", root=tmp_path)  # 'other' needs a note
    assert get_item(sorted_item.item_id, tmp_path).status == "to_price"
    a = approve_price(sorted_item.item_id, 8, reason="seasonal demand", root=tmp_path).extra["approval"]
    assert (a["changed"], a["change_pct"], a["reason"]) == (True, 60.0, "seasonal demand")


def test_free_price_is_accepted_within_bounds_and_item_must_be_priced(sorted_item, tmp_path):
    with pytest.raises(PricingError):
        approve_price(sorted_item.item_id, 5, root=tmp_path)  # no suggestion yet
    price_item(sorted_item.item_id, tmp_path)
    for bad in (0, -3, 100_000, "abc"):
        with pytest.raises(PricingError):
            approve_price(sorted_item.item_id, bad, reason="seasonal demand", root=tmp_path)
    a = approve_price(sorted_item.item_id, 6.499, reason="seasonal demand", root=tmp_path).extra["approval"]
    assert (a["final"], a["changed"]) == (6.5, True)


def test_accepting_suggestion_as_float_is_not_a_change(sorted_item, tmp_path):
    price_item(sorted_item.item_id, tmp_path)
    a = approve_price(sorted_item.item_id, 5.0, root=tmp_path).extra["approval"]  # number_input sends floats
    assert (a["final"], a["changed"]) == (5, False)


def test_fmt_eur():
    assert (fmt_eur(8), fmt_eur(7.5), fmt_eur(6.0)) == ("€8", "€7.50", "€6")


def test_expert_route_skips_label(sorted_item, tmp_path):
    price_item(sorted_item.item_id, tmp_path)
    assert send_to_expert(sorted_item.item_id, "Looks vintage", tmp_path).status == "expert_review"
    with pytest.raises(LabelError):
        label_item(sorted_item.item_id, tmp_path)


# --------------------------------------------------------------------------- stage 6: label
def test_label_requires_approval_then_saves_png_and_history_row(sorted_item, tmp_path):
    price_item(sorted_item.item_id, tmp_path)
    with pytest.raises(LabelError):
        label_item(sorted_item.item_id, tmp_path)
    approve_price(sorted_item.item_id, 8, reason="store stock level", root=tmp_path)
    out = label_item(sorted_item.item_id, tmp_path)
    assert out.status == "labelled"
    png = Image.open(out.extra["label"]["path"])
    assert png.size == (591, 354)

    [row] = price_history(tmp_path)
    assert (row["suggested_price"], row["final_price"], row["changed"]) == (5, 8, True)
    assert row["labelled_at"] and row["sold_price"] is None  # sold price arrives with the till data


def test_barcode_decodes_to_item_id(sorted_item, tmp_path):
    zxingcpp = pytest.importorskip("zxingcpp")  # pip wheel with its own decoder, no system library
    price_item(sorted_item.item_id, tmp_path)
    approve_price(sorted_item.item_id, 5, root=tmp_path)
    path = label_item(sorted_item.item_id, tmp_path).extra["label"]["path"]
    [code] = zxingcpp.read_barcodes(Image.open(path))
    assert (code.format.name, code.text) == ("Code128", sorted_item.item_id)
