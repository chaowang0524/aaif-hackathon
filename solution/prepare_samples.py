"""Copy a small, seeded sample of second-hand garments into context-data/sample-inputs/.

Source: the gold `eval` split of chibifire/zenodo-second-hand-fashion-v3 on Hugging Face
(CC-BY-4.0, upstream Zenodo 10.5281/zenodo.13788681, Nauman et al.: RISE, Wargön Innovation, Myrorna).

Photos go to   context-data/sample-inputs/garments/<garment_id>/{front,back,brand}.jpg
Labels go to   context-data/sample-inputs/ground_truth.csv  (for evaluation only; never shown to the model)

Usage:
    .venv/bin/python solution/prepare_samples.py            # downloads the eval split (~225 MB) if needed
    .venv/bin/python solution/prepare_samples.py --n 24 --parquet /path/to/eval.parquet
"""

import argparse
import csv
import io
import sys
import urllib.request
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
from PIL import Image

from intake import prepare_photo

ROOT = Path(__file__).resolve().parent.parent
EVAL_URL = (
    "https://huggingface.co/datasets/chibifire/zenodo-second-hand-fashion-v3/"
    "resolve/main/data/eval-00000-of-00001.parquet"
)
DEFAULT_CACHE = ROOT / "data" / "cache" / "eval.parquet"
OUT_DIR = ROOT / "context-data" / "sample-inputs"
SLOTS = {"image_front": "front", "image_back": "back", "image_brand": "brand"}
LABEL_COLS = [
    "garment_id", "brand", "category", "type", "cut", "size", "pattern", "colors", "material",
    "season", "usage", "price", "condition", "pilling", "holes", "stains", "smell", "comment",
]


def ensure_parquet(path: Path) -> Path:
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading eval split to {path} ...")
    tmp = path.with_suffix(".part")
    urllib.request.urlretrieve(EVAL_URL, tmp)
    tmp.rename(path)
    return path


def pick_rows(df, n: int, seed: int):
    """Stratify by `usage` (Reuse/Export/Recycle/Repair) so every triage outcome is represented."""
    groups = df.groupby("usage", dropna=False)
    per = max(1, n // groups.ngroups)
    picked = pd.concat(g.sample(n=min(per, len(g)), random_state=seed) for _, g in groups)
    if len(picked) < n:  # top up from the rest
        rest = df.drop(picked.index)
        picked = pd.concat([picked, rest.sample(n=min(n - len(picked), len(rest)), random_state=seed)])
    return picked.head(n)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--parquet", type=Path, default=DEFAULT_CACHE)
    ap.add_argument("--n", type=int, default=24)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    parquet = ensure_parquet(args.parquet)
    labels = pq.read_table(parquet, columns=LABEL_COLS).to_pandas()
    rows = pick_rows(labels, args.n, args.seed)
    wanted = set(rows.garment_id)

    images = pq.read_table(parquet, columns=["garment_id", *SLOTS]).to_pandas()
    images = images[images.garment_id.isin(wanted)].set_index("garment_id")

    garments_dir = OUT_DIR / "garments"
    garments_dir.mkdir(parents=True, exist_ok=True)
    for gid in rows.garment_id:
        gdir = garments_dir / str(gid)
        gdir.mkdir(exist_ok=True)
        for col, slot in SLOTS.items():
            cell = images.at[gid, col]
            raw = cell.get("bytes") if isinstance(cell, dict) else cell  # HF image struct or plain binary
            if not raw:
                continue  # brand photo removed upstream for privacy, or never taken
            Image.open(io.BytesIO(raw)).verify()  # fail loudly on corrupt bytes
            (gdir / f"{slot}.jpg").write_bytes(prepare_photo(raw))

    out = rows.copy()
    out["colors"] = out["colors"].map(lambda c: ";".join(c) if c is not None else "")
    with open(OUT_DIR / "ground_truth.csv", "w", newline="") as f:
        out.to_csv(f, index=False, quoting=csv.QUOTE_MINIMAL)

    print(f"Wrote {len(rows)} garments to {garments_dir}")
    print(out.usage.value_counts().to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
