"""Stage 3 — AI extraction: label photos → structured product record, run as a batch (AI data capture only).

GAIK use: the schema is built with `FieldSpec` / `ExtractionRequirements` / `create_extraction_model`
(fixed enums, so values match the store's categories), and the photos go to `VisionExtractor` with
`include_verification=True`, so every field comes back with a confidence score and a short reason.

Scope decision (measured, see sample-outputs/assessment_v1_ai_triage.md): from overhead sorting-table
photos the AI could not judge condition or triage (21% triage agreement, 0/13 stains spotted), but it
identifies type, brand, size and material well. So the AI only extracts the record; triage, condition
and defects are the employee's call (stage 1, `sorting.py`), made before any photo is taken.

`extract_queue` processes every photographed item in parallel, so the sorter never waits for the AI.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from gaik.software_components.extractor import ExtractionRequirements, FieldSpec, create_extraction_model
from gaik.software_components.vision_extractor import VisionExtractor

from gaik_llm import vision_config
from intake import IntakeItem, list_items, update_item

GARMENT_TYPES = [
    "Top", "T-shirt", "Tank top", "Blouse", "Shirt", "Tunic", "Sweater", "Cardigan", "Hoodie",
    "Training top", "Blazer", "Jacket", "Coat", "Dress", "Skirt", "Trousers", "Jeans", "Shorts",
    "Pajamas", "Nightgown", "Other",
]
CATEGORIES = ["Ladies", "Men", "Unisex", "Children"]
CONFIDENCE_FLOOR = 0.6  # below this the field is left blank for the employee to fill in
PHOTO_ORDER = ("front", "back", "brand")


def _f(name, ftype, desc, enum=None, nullable=False):
    return FieldSpec(field_name=name, field_type=ftype, description=desc, enum=enum, nullable=nullable)


REQUIREMENTS = ExtractionRequirements(
    use_case_name="DonatedGarmentRecord",
    fields=[
        _f("garment_type", "str", "Type of garment.", GARMENT_TYPES),
        _f("category", "str", "Who the garment is cut for.", CATEGORIES),
        _f("brand", "str", "Brand exactly as printed on the label; null if no label is readable.", nullable=True),
        _f("size", "str", "Size as printed on the label (e.g. M, 38); null if not readable.", nullable=True),
        _f("material", "str", "Material composition from the care label (e.g. 100% cotton); null if not readable.",
           nullable=True),
        _f("colors", "list[str]", "Main colours, most dominant first (plain English words)."),
        _f("pattern", "str", "Pattern, e.g. plain, striped, dotted, floral, checked, print."),
        _f("description", "str", "One short shop-label description, e.g. 'Black cropped knit sweater'."),
        _f("personal_items_visible", "bool", (
            "True if anything personal is visible (name tag, receipt, document, photo, card, phone) that "
            "must be removed and not stored.")),
    ],
)
RecordModel = create_extraction_model(REQUIREMENTS)
FIELDS = [f.field_name for f in REQUIREMENTS.fields]

PHOTO_INSTRUCTIONS = (
    "The input is one to three PHOTOS of a single donated garment lying flat on a sorting table "
    "(front, back and/or a close-up of the brand/care label), not a document. Read brand, size and "
    "material only from a label you can actually read. The yellow measuring tapes, the table and any "
    "cables belong to the station, not the garment. If something is not visible, give a low confidence "
    "and say so instead of guessing."
)


@dataclass
class Identification:
    fields: dict      # AI values, low-confidence ones set to None
    raw: dict         # AI values before blanking
    confidence: dict  # field -> {"confidence_score", "confidence_reason"}
    low_confidence: list[str] = field(default_factory=list)
    model: str = ""
    duration_s: float = 0.0


def _split(data: dict) -> tuple[dict, dict]:
    """With verification on, VisionExtractor returns {field: {value, confidence_score, confidence_reason}}."""
    values, conf = {}, {}
    for k, v in data.items():
        if isinstance(v, dict) and "value" in v:
            values[k] = v["value"]
            conf[k] = {"confidence_score": v.get("confidence_score"),
                       "confidence_reason": v.get("confidence_reason", "")}
        else:
            values[k] = v
    return values, conf


def blank_low_confidence(values: dict, conf: dict, floor: float = CONFIDENCE_FLOOR) -> tuple[dict, list[str]]:
    """Leave unsure fields empty so the employee fills them in, instead of confirming a guess.
    The personal-items flag is never blanked: when unsure it is raised, not dropped."""
    low = sorted(k for k, c in conf.items()
                 if k != "personal_items_visible" and (c.get("confidence_score") or 0) < floor)
    shown = {k: (None if k in low else v) for k, v in values.items()}
    if "personal_items_visible" in conf and (conf["personal_items_visible"].get("confidence_score") or 0) < floor:
        shown["personal_items_visible"] = True
    return shown, low


def identify_photos(photo_paths: list[str | Path], remark: str = "") -> Identification:
    if not photo_paths:
        raise ValueError("No photos to identify")
    request = "Create the product record for this donated garment at a second-hand store sorting station."
    if remark:
        request += f"\nThe sorting employee added this remark: {remark}"
    res = VisionExtractor(
        api_config=vision_config(),
        additional_instructions=PHOTO_INSTRUCTIONS,
        include_verification=True,
    ).extract(
        file_paths=[Path(p) for p in photo_paths],
        user_requirements=request,
        extraction_model=RecordModel,
        requirements=REQUIREMENTS,
    )
    raw, conf = _split(res.data)
    shown, low = blank_low_confidence(raw, conf)
    return Identification(shown, raw, conf, low, res.model, res.duration_s)


def identify_item(item: IntakeItem, root: Path | None = None) -> Identification:
    """Identify a registered item and store the AI suggestion on it (status -> 'identified')."""
    paths = [item.photos[s] for s in PHOTO_ORDER if s in item.photos]
    ident = identify_photos(paths, item.remark)
    update_item(item.item_id, "identified", {"identification": ident.__dict__}, root)
    return ident


QUEUE_STATUS = "to_identify"  # photographed, waiting for the AI batch


def extract_queue(root: Path | None = None, workers: int = 4, on_done=None) -> dict[str, str]:
    """Run the AI on every queued item, in parallel. A failed item goes to review as 'extract_failed',
    so the employee fills the record by hand. Returns {item_id: 'ok' | error}."""
    queue = list_items(root, status=QUEUE_STATUS, limit=10_000)

    def one(item: IntakeItem) -> tuple[str, str]:
        try:
            identify_item(item, root)
            return item.item_id, "ok"
        except Exception as e:  # AI down or bad answer: the record is typed by hand at review
            update_item(item.item_id, "extract_failed", {"identification_error": f"{type(e).__name__}: {e}"}, root)
            return item.item_id, f"{type(e).__name__}"

    results = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for item_id, outcome in pool.map(one, queue):
            results[item_id] = outcome
            if on_done:
                on_done(len(results), len(queue))
    return results
