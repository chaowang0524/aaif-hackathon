"""Smoke test: both Verda backends through GAIK.

1. Text (DeepSeek via llm_config): schema generation + extraction.
2. Vision (Kimi via vision_config): VisionExtractor on a generated product image.
Exits non-zero if either check fails.
"""

import json
import sys
import tempfile
from pathlib import Path

from gaik.software_components.extractor import DataExtractor, SchemaGenerator
from gaik.software_components.vision_extractor import VisionExtractor
from PIL import Image, ImageDraw

from gaik_llm import llm_config, vision_config

REQ = """
Extract incident details from a maintenance report:
- Equipment name (string)
- Incident date (date)
- Severity (enum: low, medium, high)
- Downtime in hours (number)
"""

DOC = """
Report 2026-11-28. The conveyor belt C-12 jammed at 14:05 and stopped line 3.
Production halted for 3.5 hours until the bearing was replaced. Classified as high severity.
"""

PHOTO_HINT = (
    "The input is a PHOTO of a physical product, not a document. Fill fields from what is "
    "visible (colour, material, shape, wear), not only from printed text."
)


def check_text() -> None:
    config = llm_config()
    print("[text] model:", config.get("model"))
    gen = SchemaGenerator(config=config)
    schema = gen.generate_schema(user_requirements=REQ)
    out = DataExtractor(config=config).extract(
        extraction_model=schema,
        requirements=gen.item_requirements,
        user_requirements=REQ,
        documents=[DOC],
    )
    print(json.dumps(out, indent=2, default=str))
    if not out:
        raise RuntimeError("text extraction returned nothing")


def check_vision() -> None:
    config = vision_config()
    print("[vision] model:", config.get("model"))
    with tempfile.TemporaryDirectory() as tmp:
        img = Image.new("RGB", (512, 512), "white")
        draw = ImageDraw.Draw(img)
        draw.rectangle([150, 150, 330, 380], fill=(30, 90, 160), outline="black", width=4)
        draw.text((175, 250), "ARABIA\nFINLAND", fill="white")
        path = Path(tmp) / "mug.jpg"
        img.save(path)
        res = VisionExtractor(api_config=config, additional_instructions=PHOTO_HINT).extract(
            file_paths=[path],
            user_requirements="Second-hand shop item: extract category, brand, colour.",
        )
    print(json.dumps(res.data, indent=2, default=str))
    if not res.data or not any(res.data.values()):
        raise RuntimeError("vision extraction returned nothing")


if __name__ == "__main__":
    failed = []
    for name, check in [("text", check_text), ("vision", check_vision)]:
        try:
            check()
            print(f"[{name}] OK\n")
        except Exception as e:  # report every backend, then fail
            print(f"[{name}] FAILED: {type(e).__name__}: {e}\n")
            failed.append(name)
    sys.exit(1 if failed else 0)
