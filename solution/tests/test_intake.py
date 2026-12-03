import io
import sys
from datetime import datetime
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from intake import IntakeError, create_intake, list_items, prepare_photo  # noqa: E402


def jpeg_with_gps(size=(3000, 2000)) -> bytes:
    img = Image.new("RGB", size, "red")
    exif = Image.Exif()
    exif[0x8825] = {2: (60.0, 10.0, 0.0)}  # GPSInfo: latitude
    exif[0x010F] = "PhoneMaker"  # Make
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


def test_prepare_photo_strips_exif_and_resizes():
    raw = jpeg_with_gps()
    assert Image.open(io.BytesIO(raw)).getexif()  # precondition: input has EXIF
    out = Image.open(io.BytesIO(prepare_photo(raw)))
    assert not out.getexif()
    assert max(out.size) == 1024


def test_prepare_photo_rejects_non_image():
    with pytest.raises(IntakeError):
        prepare_photo(b"not an image")


def test_create_intake_persists_and_numbers_ids(tmp_path):
    now = datetime(2026, 12, 3, 12, 0)
    a = create_intake("HEL01", {"front": jpeg_with_gps()}, " zip broken ", root=tmp_path, now=now)
    b = create_intake("HEL01", {"front": jpeg_with_gps(), "brand": jpeg_with_gps()}, root=tmp_path, now=now)
    c = create_intake("TRE01", {"back": jpeg_with_gps()}, root=tmp_path, now=now)

    assert (a.item_id, b.item_id, c.item_id) == ("HEL01-261203-0001", "HEL01-261203-0002", "TRE01-261203-0001")
    assert a.remark == "zip broken"
    assert Path(b.photos["brand"]).exists()
    stored = {i.item_id: i for i in list_items(root=tmp_path, status="intake")}
    assert set(stored) == {a.item_id, b.item_id, c.item_id}
    assert stored[b.item_id].photos.keys() == {"front", "brand"}


@pytest.mark.parametrize(
    "store,photos,remark",
    [
        ("XXX99", {"front": b"x"}, ""),        # unknown store
        ("HEL01", {}, ""),                     # no photo
        ("HEL01", {"side": b"x"}, ""),         # unknown slot
        ("HEL01", {"front": b"x"}, ""),        # unreadable image
        ("HEL01", {"front": None}, "a" * 10),  # empty slot only
    ],
)
def test_create_intake_rejects_bad_input(tmp_path, store, photos, remark):
    with pytest.raises(IntakeError):
        create_intake(store, photos, remark, root=tmp_path)
    assert list_items(root=tmp_path) == []  # nothing half-written
