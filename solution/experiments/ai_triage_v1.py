"""ARCHIVED EXPERIMENT (v1) — superseded by identify.py + sorting.py. Kept so the measured result in
sample-outputs/assessment_v1_ai_triage.md is reproducible.

Stages 2+3 — Triage and Identify, in one vision call.

GAIK use: the extraction schema is built with `FieldSpec` / `ExtractionRequirements` /
`create_extraction_model` (fixed enums that match the store's categories and the ground-truth labels),
and the photos go to `VisionExtractor` with `include_verification=True`, so every field comes back with
a confidence score and a short reason (the evidence shown to the employee).

The AI only *suggests*. `suggest_route` applies deterministic rules on top of the model output:
personal items, low confidence or a missing triage answer → "Manual check". The employee decides.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from gaik.software_components.extractor import ExtractionRequirements, FieldSpec, create_extraction_model
from gaik.software_components.vision_extractor import VisionExtractor

from gaik_llm import vision_config
from intake import IntakeItem, connect

TRIAGE = ["Reuse", "Export", "Repair", "Recycle", "Manual check"]
GARMENT_TYPES = [
    "Top", "T-shirt", "Tank top", "Blouse", "Shirt", "Tunic", "Sweater", "Cardigan", "Hoodie",
    "Training top", "Blazer", "Jacket", "Coat", "Dress", "Skirt", "Trousers", "Jeans", "Shorts",
    "Pajamas", "Nightgown", "Other",
]
CATEGORIES = ["Ladies", "Men", "Unisex", "Children"]
SEVERITY = ["None", "Minor", "Major"]

CONFIDENCE_FLOOR = 0.6  # below this a field is shown as "check me"; for triage it forces Manual check


def _f(name, ftype, desc, enum=None, nullable=False):
    return FieldSpec(field_name=name, field_type=ftype, description=desc, enum=enum, nullable=nullable)


REQUIREMENTS = ExtractionRequirements(
    use_case_name="DonatedGarmentAssessment",
    fields=[
        _f("triage", "str", (
            "Where this garment should go. Reuse = clean, little wear, sell in our own store. "
            "Export = wearable but not good enough for our shelf (worn, faded, minor stains, low value); "
            "sold on to export partners. Repair = an otherwise good garment with a fixable defect "
            "(open seam, missing button, broken zip). Recycle = not wearable: major stains or holes, heavy "
            "wear or pilling. Manual check = personal items or documents visible, possible safety issue, "
            "or the photos are not enough to decide."), TRIAGE),
        _f("triage_reason", "str", "One sentence: the visible facts that decided the triage."),
        _f("condition", "str", (
            "Overall condition, 5 = like new, 4 = very good (minimal wear), 3 = good (visible wear), "
            "2 = worn (noticeable defects), 1 = poor."), ["1", "2", "3", "4", "5"]),
        _f("garment_type", "str", "Type of garment.", GARMENT_TYPES),
        _f("category", "str", "Who the garment is cut for.", CATEGORIES),
        _f("brand", "str", "Brand exactly as printed on the label; null if no label is readable.", nullable=True),
        _f("size", "str", "Size as printed on the label (e.g. M, 38); null if not readable.", nullable=True),
        _f("material", "str", "Material composition from the care label (e.g. 100% cotton); null if not readable.",
           nullable=True),
        _f("colors", "list[str]", "Main colours, most dominant first (plain English words)."),
        _f("pattern", "str", "Pattern, e.g. plain, striped, dotted, floral, checked, print."),
        _f("stains", "str", "Visible stains.", SEVERITY),
        _f("holes", "str", "Visible holes or tears.", SEVERITY),
        _f("pilling", "str", "Visible pilling (fabric bobbles).", SEVERITY),
        _f("damage_notes", "str", "Short list of visible defects and where they are; 'none' if none.", nullable=True),
        _f("personal_items_visible", "bool", (
            "True if anything personal is visible (name tag, receipt, document, photo, card, phone) that "
            "must be removed and not stored.")),
    ],
)
AssessmentModel = create_extraction_model(REQUIREMENTS)

PHOTO_INSTRUCTIONS = (
    "The input is one to three PHOTOS of a single donated garment lying flat on a sorting table "
    "(front, back and/or a close-up of the brand/care label), not a document. Judge colour, shape, wear, "
    "stains and holes from what is visible. Read brand, size and material only from the label photo. "
    "The yellow measuring tapes, the table and any cables belong to the station, not the garment. "
    "If something is not visible, say so in the reason and give a low confidence instead of guessing."
)


@dataclass
class Assessment:
    fields: dict            # field -> value
    confidence: dict        # field -> {"confidence_score", "confidence_reason"}
    suggested_route: str
    route_reasons: list[str]
    low_confidence: list[str] = field(default_factory=list)
    model: str = ""
    duration_s: float = 0.0


def _extractor() -> VisionExtractor:
    return VisionExtractor(
        api_config=vision_config(),
        additional_instructions=PHOTO_INSTRUCTIONS,
        include_verification=True,
    )


def _split(data: dict) -> tuple[dict, dict]:
    """VisionExtractor returns {field: {value, confidence_score, confidence_reason}} with verification."""
    values, conf = {}, {}
    for k, v in data.items():
        if isinstance(v, dict) and "value" in v:
            values[k] = v["value"]
            conf[k] = {"confidence_score": v.get("confidence_score"), "confidence_reason": v.get("confidence_reason", "")}
        else:
            values[k] = v
    return values, conf


def suggest_route(values: dict, conf: dict) -> tuple[str, list[str], list[str]]:
    """Deterministic rules over the AI output. Returns (route, reasons, low-confidence fields)."""
    low = sorted(k for k, c in conf.items() if (c.get("confidence_score") or 0) < CONFIDENCE_FLOOR)
    route = values.get("triage") or "Manual check"
    reasons = [values.get("triage_reason") or "No reason given by the model."]
    if values.get("personal_items_visible"):
        route, reasons = "Manual check", ["Personal items visible: remove them before processing; photo is not kept."]
    elif "triage" in low:
        route = "Manual check"
        reasons.append(f"AI is unsure about the triage (confidence < {CONFIDENCE_FLOOR}).")
    if route not in TRIAGE:
        route, reasons = "Manual check", [f"Unexpected triage value {route!r}."]
    return route, reasons, low


def assess_photos(photo_paths: list[str | Path], remark: str = "") -> Assessment:
    if not photo_paths:
        raise ValueError("No photos to assess")
    request = "Assess this donated garment for a second-hand store sorting station."
    if remark:
        request += f"\nThe sorting employee added this remark (trust it for things photos can't show): {remark}"
    ex = _extractor()
    res = ex.extract(
        file_paths=[Path(p) for p in photo_paths],
        user_requirements=request,
        extraction_model=AssessmentModel,
        requirements=REQUIREMENTS,
    )
    values, conf = _split(res.data)
    route, reasons, low = suggest_route(values, conf)
    return Assessment(values, conf, route, reasons, low, res.model, res.duration_s)


def assess_item(item: IntakeItem, root: Path | None = None) -> Assessment:
    """Assess a registered item and store the suggestion on it (status -> 'assessed')."""
    order = ["front", "back", "brand"]
    paths = [item.photos[s] for s in order if s in item.photos]
    a = assess_photos(paths, item.remark)
    conn = connect(root)
    try:
        with conn:
            extra = {**item.extra, "assessment": asdict(a)}
            conn.execute("UPDATE items SET status = 'assessed', extra = ? WHERE item_id = ?",
                         (json.dumps(extra), item.item_id))
    finally:
        conn.close()
    return a
