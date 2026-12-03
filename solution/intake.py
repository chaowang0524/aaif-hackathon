"""Item store: one record per sorted donation, plus its (cleaned) photos.

No AI here. Photos are cleaned (EXIF metadata such as GPS location dropped, resized). Every sorted
item gets a record (so triage volumes are counted); only items for our store (Reuse) get photos,
added afterwards with `add_photos`.

Storage (config via env, defaults under <repo>/data/, which git ignores):
    INTAKE_DATA_DIR   root folder for items.db and photos/<item_id>/<slot>.jpg
"""

from __future__ import annotations

import io
import json
import os
import sqlite3
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

PHOTO_SLOTS = ("front", "back", "brand")  # brand = brand/care label close-up
MAX_SIDE = 1024
JPEG_QUALITY = 85
MAX_REMARK_CHARS = 500

# Demo store codes (fictional; not real store identifiers).
STORES = {"HEL01": "Helsinki store 1", "TRE01": "Tampere store 1", "TKU01": "Turku store 1"}


class IntakeError(ValueError):
    """Raised for input the employee needs to fix (no photo, unreadable image, unknown store)."""


@dataclass
class IntakeItem:
    item_id: str
    store: str
    created_at: str
    photos: dict[str, str]  # slot -> file path
    remark: str = ""
    source_ref: str = ""  # e.g. "dataset:garment/1234" when the photo came from the sample set
    status: str = "intake"
    extra: dict = field(default_factory=dict)


def data_dir() -> Path:
    default = Path(__file__).resolve().parent.parent / "data"
    return Path(os.getenv("INTAKE_DATA_DIR", default))


def prepare_photo(raw: bytes) -> bytes:
    """Return a cleaned JPEG: EXIF orientation applied, all metadata dropped, longest side <= MAX_SIDE."""
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except (UnidentifiedImageError, OSError) as e:
        raise IntakeError(f"Not a readable image: {e}") from e
    img = ImageOps.exif_transpose(img).convert("RGB")  # re-encoding from pixels drops EXIF/GPS
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=JPEG_QUALITY)
    return out.getvalue()


def connect(root: Path | None = None) -> sqlite3.Connection:
    root = root or data_dir()
    root.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(root / "items.db")
    conn.row_factory = sqlite3.Row
    conn.execute(
        """CREATE TABLE IF NOT EXISTS items (
               item_id    TEXT PRIMARY KEY,
               store      TEXT NOT NULL,
               created_at TEXT NOT NULL,
               status     TEXT NOT NULL,
               remark     TEXT NOT NULL DEFAULT '',
               photos     TEXT NOT NULL,          -- JSON {slot: path}
               source_ref TEXT NOT NULL DEFAULT '',
               extra      TEXT NOT NULL DEFAULT '{}'  -- JSON, later stages add results here
           )"""
    )
    return conn


def next_item_id(conn: sqlite3.Connection, store: str, now: datetime) -> str:
    """Readable, label-friendly ID: <store>-<yymmdd>-<counter>, e.g. HEL01-261203-0042."""
    prefix = f"{store}-{now:%y%m%d}-"
    row = conn.execute(
        "SELECT MAX(item_id) FROM items WHERE item_id LIKE ?", (prefix + "%",)
    ).fetchone()
    last = int(row[0].rsplit("-", 1)[1]) if row[0] else 0
    return f"{prefix}{last + 1:04d}"


def create_intake(
    store: str,
    photos: dict[str, bytes],
    remark: str = "",
    source_ref: str = "",
    root: Path | None = None,
    now: datetime | None = None,
    require_photo: bool = True,
    status: str = "intake",
    extra: dict | None = None,
) -> IntakeItem:
    """Validate input, store cleaned photos and insert the item record. Returns the new item."""
    if store not in STORES:
        raise IntakeError(f"Unknown store code {store!r}")
    unknown = set(photos) - set(PHOTO_SLOTS)
    if unknown:
        raise IntakeError(f"Unknown photo slot(s): {sorted(unknown)}")
    photos = {slot: raw for slot, raw in photos.items() if raw}
    if require_photo and not photos:
        raise IntakeError("At least one photo is required")
    remark = (remark or "").strip()
    if len(remark) > MAX_REMARK_CHARS:
        raise IntakeError(f"Remark is too long (max {MAX_REMARK_CHARS} characters)")

    cleaned = {slot: prepare_photo(raw) for slot, raw in photos.items()}  # validate all before writing
    root = root or data_dir()
    now = now or datetime.now()
    conn = connect(root)
    try:
        with conn:  # one transaction: id allocation + insert
            item_id = next_item_id(conn, store, now)
            photo_dir = root / "photos" / item_id
            photo_dir.mkdir(parents=True, exist_ok=True)
            paths = {}
            for slot, data in cleaned.items():
                path = photo_dir / f"{slot}.jpg"
                path.write_bytes(data)
                paths[slot] = str(path)
            item = IntakeItem(item_id, store, now.isoformat(timespec="seconds"), paths, remark, source_ref,
                              status, dict(extra or {}))
            conn.execute(
                "INSERT INTO items (item_id, store, created_at, status, remark, photos, source_ref, extra)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (item.item_id, item.store, item.created_at, item.status, item.remark,
                 json.dumps(item.photos), item.source_ref, json.dumps(item.extra)),
            )
    finally:
        conn.close()
    return item


def _row_to_item(r: sqlite3.Row) -> IntakeItem:
    return IntakeItem(r["item_id"], r["store"], r["created_at"], json.loads(r["photos"]), r["remark"],
                      r["source_ref"], r["status"], json.loads(r["extra"]))


def list_items(root: Path | None = None, status: str | None = None, limit: int = 50) -> list[IntakeItem]:
    conn = connect(root)
    try:
        sql, args = "SELECT * FROM items", []
        if status:
            sql, args = sql + " WHERE status = ?", [status]
        rows = conn.execute(sql + " ORDER BY created_at DESC, item_id DESC LIMIT ?", [*args, limit]).fetchall()
    finally:
        conn.close()
    return [_row_to_item(r) for r in rows]


def get_item(item_id: str, root: Path | None = None) -> IntakeItem:
    conn = connect(root)
    try:
        r = conn.execute("SELECT * FROM items WHERE item_id = ?", (item_id,)).fetchone()
    finally:
        conn.close()
    if r is None:
        raise KeyError(f"No item {item_id!r}")
    return _row_to_item(r)


def update_item(item_id: str, status: str, extra_updates: dict, root: Path | None = None) -> IntakeItem:
    """Set the status and merge `extra_updates` into the item's `extra` JSON, in one transaction."""
    conn = connect(root)
    try:
        with conn:
            r = conn.execute("SELECT extra FROM items WHERE item_id = ?", (item_id,)).fetchone()
            if r is None:
                raise KeyError(f"No item {item_id!r}")
            extra = {**json.loads(r["extra"]), **extra_updates}
            conn.execute("UPDATE items SET status = ?, extra = ? WHERE item_id = ?",
                         (status, json.dumps(extra, default=str), item_id))
    finally:
        conn.close()
    return get_item(item_id, root)


def add_photos(item_id: str, photos: dict[str, bytes], status: str, source_ref: str = "",
               root: Path | None = None) -> IntakeItem:
    """Attach cleaned photos to an existing item and move it to `status`."""
    unknown = set(photos) - set(PHOTO_SLOTS)
    if unknown:
        raise IntakeError(f"Unknown photo slot(s): {sorted(unknown)}")
    photos = {slot: raw for slot, raw in photos.items() if raw}
    if not photos:
        raise IntakeError("At least one photo is required")
    cleaned = {slot: prepare_photo(raw) for slot, raw in photos.items()}
    root = root or data_dir()
    item = get_item(item_id, root)
    photo_dir = root / "photos" / item_id
    photo_dir.mkdir(parents=True, exist_ok=True)
    paths = dict(item.photos)
    for slot, data in cleaned.items():
        path = photo_dir / f"{slot}.jpg"
        path.write_bytes(data)
        paths[slot] = str(path)
    conn = connect(root)
    try:
        with conn:
            conn.execute("UPDATE items SET photos = ?, status = ?, source_ref = ? WHERE item_id = ?",
                         (json.dumps(paths), status, source_ref or item.source_ref, item_id))
    finally:
        conn.close()
    return get_item(item_id, root)


def to_dict(item: IntakeItem) -> dict:
    return asdict(item)
