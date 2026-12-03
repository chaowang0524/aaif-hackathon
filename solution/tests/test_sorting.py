import io
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from identify import blank_low_confidence  # noqa: E402
from intake import create_intake, get_item, update_item  # noqa: E402
from sorting import SortingError, record_sorting  # noqa: E402


def jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (50, 50), "blue").save(buf, format="JPEG")
    return buf.getvalue()


AI_RAW = {"garment_type": "Sweater", "brand": "ZARA", "size": "S", "colors": ["black"],
          "personal_items_visible": False}


@pytest.fixture
def item(tmp_path):
    it = create_intake("HEL01", {"front": jpeg()}, root=tmp_path)
    update_item(it.item_id, "identified",
                {"identification": {"fields": dict(AI_RAW), "raw": dict(AI_RAW), "confidence": {}}}, tmp_path)
    return it


def test_blank_low_confidence_blanks_unsure_fields_and_raises_unsure_privacy_flag():
    values = {"brand": "ZARA", "size": "S", "personal_items_visible": False}
    conf = {"brand": {"confidence_score": 0.9}, "size": {"confidence_score": 0.3},
            "personal_items_visible": {"confidence_score": 0.4}}
    shown, low = blank_low_confidence(values, conf)
    assert shown == {"brand": "ZARA", "size": None, "personal_items_visible": True}
    assert low == ["size"]


def test_reuse_goes_to_pricing_and_logs_overrides(item, tmp_path):
    rec = {"garment_type": "Sweater", "brand": "H&M", "size": "s", "colors": ["Black"]}
    out = record_sorting(item.item_id, "Reuse", rec, condition="B", defects=["pilling"], root=tmp_path)
    s = out.extra["sorting"]
    assert out.status == "to_price"
    assert s["overrides"] == {"brand": {"ai": "ZARA", "final": "H&M"}}  # case-only changes are not overrides
    assert s["decided_by"] == "employee" and s["defects"] == ["pilling"]


def test_recycle_needs_no_condition(item, tmp_path):
    assert record_sorting(item.item_id, "Recycle", {}, root=tmp_path).status == "recycle"


@pytest.mark.parametrize("triage,condition,defects", [
    (None, None, []),           # no decision
    ("Sell", None, []),         # unknown outcome
    ("Reuse", None, []),        # Reuse needs a condition for pricing
    ("Reuse", "Z", []),         # unknown condition
    ("Export", None, ["rust"]), # unknown defect
])
def test_invalid_decisions_are_rejected_and_nothing_changes(item, tmp_path, triage, condition, defects):
    with pytest.raises(SortingError):
        record_sorting(item.item_id, triage, {}, condition, defects, root=tmp_path)
    assert get_item(item.item_id, tmp_path).status == "identified"


def test_personal_items_must_be_confirmed_removed(item, tmp_path):
    flagged = {**AI_RAW, "personal_items_visible": True}
    update_item(item.item_id, "identified", {"identification": {"fields": flagged, "raw": flagged}}, tmp_path)
    with pytest.raises(SortingError):
        record_sorting(item.item_id, "Export", {}, root=tmp_path)
    assert record_sorting(item.item_id, "Export", {}, personal_items_removed=True, root=tmp_path).status == "export"
