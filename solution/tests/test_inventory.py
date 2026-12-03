import io
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from intake import create_intake, update_item  # noqa: E402
from inventory import InventoryError, inventory_rows, record_sale, summary  # noqa: E402
from label import label_item  # noqa: E402
from pricing import approve_price, price_history, price_item  # noqa: E402


def jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (50, 50), "blue").save(buf, format="JPEG")
    return buf.getvalue()


@pytest.fixture
def shelf_item(tmp_path):
    it = create_intake("HEL01", {"front": jpeg()}, root=tmp_path)
    update_item(it.item_id, "to_price", {"sorting": {"triage": "Reuse", "condition": "B", "defects": [],
                "record": {"garment_type": "Sweater", "brand": "Zara"}}}, tmp_path)
    price_item(it.item_id, tmp_path)
    approve_price(it.item_id, 8, root=tmp_path)
    return label_item(it.item_id, tmp_path)


def test_sale_records_price_and_days_on_shelf(shelf_item, tmp_path):
    later = datetime.fromisoformat(shelf_item.extra["label"]["labelled_at"]) + timedelta(days=3, hours=2)
    out = record_sale(shelf_item.item_id, 6.0, tmp_path, now=later)
    assert out.status == "sold"
    assert (out.extra["sale"]["sold_price"], out.extra["sale"]["days_on_shelf"]) == (6, 3)
    [row] = price_history(tmp_path)
    assert (row["suggested_price"], row["final_price"], row["sold_price"]) == (8, 8, 6)


def test_only_shelf_items_can_be_sold_once(shelf_item, tmp_path):
    record_sale(shelf_item.item_id, 8, tmp_path)
    with pytest.raises(InventoryError):
        record_sale(shelf_item.item_id, 8, tmp_path)  # already sold
    with pytest.raises(InventoryError):
        record_sale("HEL01-000000-9999", 8, tmp_path)  # unknown ID


@pytest.mark.parametrize("bad", [-1, 1e9, "abc"])
def test_bad_sold_price_rejected(shelf_item, tmp_path, bad):
    with pytest.raises(InventoryError):
        record_sale(shelf_item.item_id, bad, tmp_path)


def test_summary(shelf_item, tmp_path):
    create_intake("HEL01", {"front": jpeg()}, root=tmp_path)  # a second, unsorted item
    k = summary(inventory_rows(tmp_path))
    assert (k["registered"], k["on_shelf"], k["shelf_value_eur"], k["sold"]) == (2, 1, 8, 0)
    record_sale(shelf_item.item_id, 5, tmp_path)
    k = summary(inventory_rows(tmp_path))
    assert (k["on_shelf"], k["sold"], k["revenue_eur"], k["median_days_on_shelf"]) == (0, 1, 5, 0)
