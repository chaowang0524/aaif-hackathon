import io
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import identify  # noqa: E402
from identify import blank_low_confidence, extract_queue  # noqa: E402
from intake import IntakeError, add_photos, get_item, list_items, update_item  # noqa: E402
from sorting import SortingError, confirm_record, sort_item  # noqa: E402


def jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (50, 50), "blue").save(buf, format="JPEG")
    return buf.getvalue()


AI_RAW = {"garment_type": "Sweater", "brand": "ZARA", "size": "S", "colors": ["black"],
          "personal_items_visible": False}


@pytest.fixture
def item(tmp_path):
    """A Reuse item, photographed and extracted by the AI, waiting for review."""
    it = sort_item("HEL01", "Reuse", "B", ["pilling"], root=tmp_path)
    add_photos(it.item_id, {"front": jpeg()}, "to_identify", root=tmp_path)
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


def test_reuse_needs_photo_others_need_no_photo_and_no_ai(tmp_path):
    reuse = sort_item("HEL01", "Reuse", "A", root=tmp_path)
    assert reuse.status == "to_photo" and reuse.photos == {}
    assert reuse.extra["sorting"]["decided_by"] == "employee"
    assert sort_item("HEL01", "Recycle", root=tmp_path).status == "recycle"
    assert sort_item("HEL01", "Export", None, ["stain"], root=tmp_path).status == "export"


def test_add_photos_queues_for_ai(tmp_path):
    it = sort_item("HEL01", "Reuse", "B", root=tmp_path)
    out = add_photos(it.item_id, {"front": jpeg(), "brand": jpeg()}, "to_identify", root=tmp_path)
    assert out.status == "to_identify" and out.photos.keys() == {"front", "brand"}
    with pytest.raises(IntakeError):
        add_photos(it.item_id, {}, "to_identify", root=tmp_path)


@pytest.mark.parametrize("triage,condition,defects", [
    (None, None, []),           # no decision
    ("Sell", None, []),         # unknown outcome
    ("Reuse", None, []),        # Reuse needs a condition for pricing
    ("Reuse", "Z", []),         # unknown condition
    ("Export", None, ["rust"]), # unknown defect
])
def test_invalid_decisions_are_rejected_and_nothing_is_stored(tmp_path, triage, condition, defects):
    with pytest.raises(SortingError):
        sort_item("HEL01", triage, condition, defects, root=tmp_path)
    assert list_items(root=tmp_path) == []


def test_confirm_record_goes_to_pricing_keeps_sorting_and_logs_overrides(item, tmp_path):
    rec = {"garment_type": "Sweater", "brand": "H&M", "size": "s", "colors": ["Black"]}
    out = confirm_record(item.item_id, rec, root=tmp_path)
    s = out.extra["sorting"]
    assert out.status == "to_price"
    assert s["overrides"] == {"brand": {"ai": "ZARA", "final": "H&M"}}  # case-only changes are not overrides
    assert s["triage"] == "Reuse" and s["condition"] == "B" and s["defects"] == ["pilling"]


def test_confirm_record_only_for_items_waiting_for_review(tmp_path):
    it = sort_item("HEL01", "Reuse", "B", root=tmp_path)
    with pytest.raises(SortingError):
        confirm_record(it.item_id, {}, root=tmp_path)


def test_personal_items_must_be_confirmed_removed(item, tmp_path):
    flagged = {**AI_RAW, "personal_items_visible": True}
    update_item(item.item_id, "identified", {"identification": {"fields": flagged, "raw": flagged}}, tmp_path)
    with pytest.raises(SortingError):
        confirm_record(item.item_id, {}, root=tmp_path)
    assert confirm_record(item.item_id, {}, personal_items_removed=True, root=tmp_path).status == "to_price"


def test_extract_queue_runs_batch_and_sends_failures_to_manual_review(tmp_path, monkeypatch):
    ok = sort_item("HEL01", "Reuse", "A", root=tmp_path)
    bad = sort_item("HEL01", "Reuse", "B", root=tmp_path)
    for it in (ok, bad):
        add_photos(it.item_id, {"front": jpeg()}, "to_identify", root=tmp_path)

    def fake_identify(it, root=None):
        if it.item_id == bad.item_id:
            raise TimeoutError("AI down")
        update_item(it.item_id, "identified", {"identification": {"fields": AI_RAW}}, root)

    monkeypatch.setattr(identify, "identify_item", fake_identify)
    results = extract_queue(root=tmp_path, workers=2)
    assert results == {ok.item_id: "ok", bad.item_id: "TimeoutError"}
    assert get_item(ok.item_id, tmp_path).status == "identified"
    failed = get_item(bad.item_id, tmp_path)
    assert failed.status == "extract_failed" and "AI down" in failed.extra["identification_error"]
    assert confirm_record(bad.item_id, {"garment_type": "Shirt"}, root=tmp_path).status == "to_price"


def test_id_tag_for_repair_item_is_a_50x30mm_png(tmp_path):
    from label import render_id_tag
    item = sort_item("HEL01", "Repair", defects=["hole"], root=tmp_path)
    img = Image.open(io.BytesIO(render_id_tag(item)))
    assert img.size == (591, 354) and round(img.info["dpi"][0]) == 300
