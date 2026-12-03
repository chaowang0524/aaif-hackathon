# Stages 4–6 plan: Price → Approve → Label (not implemented yet)

Picks up items with status `to_price` (set by `sorting.confirm_record` after a Reuse item's AI record is reviewed).
Inputs available on the item (`items.extra["sorting"]`): `record.garment_type`, `record.brand`,
`record.category`, `record.size`, `record.description`, `condition` (A/B/C), `defects` (list).

## Stage 4 — Price (deterministic, no AI)

**Data: `context-data/reference-data/price_table.csv`.** This is SYNTHETIC; say so in the file header and the README.
- `base_prices`: garment_type → base price € (e.g. T-shirt 4, Top 5, Blouse 6, Shirt 6, Sweater 8, Cardigan 8,
  Dress 10, Blazer 12, Jacket 15, Coat 20, Jeans 10, Other 5).
- `brand_tiers`: brand → tier. Budget = H&M, Lindex, KappAhl, Gina Tricot, Ellos, Bikbok, Cubus, Mywear…;
  mid = Zara, Esprit, Vero Moda, Only, Indiska, Mango…; premium = Tommy Hilfiger, Filippa K, Marimekko,
  Acne, Hugo Boss… Unknown or blank brands count as budget. Match on normalised names (lowercase, no punctuation).
- Possible format: two small CSVs (`base_prices.csv`, `brand_tiers.csv`), or one YAML file. Pick one and keep it simple.

**Rule (`solution/pricing.py: suggest_price(record, condition, defects) -> PriceSuggestion`):**
```
raw   = base[type] × tier_mult {budget 1.0, mid 1.5, premium 2.5} × cond_mult {A 1.0, B 0.7, C 0.5}
raw  -= 10% per defect (max −30%)
price = largest price point ≤ raw, from PRICE_POINTS = [2, 3, 5, 8, 10, 15, 20, 30, 50]   (minimum 2)
```
- Return the price, the guideline range (the price points either side), and a one-line reason, e.g.
  `"Sweater €8 × mid brand (Zara) ×1.5 × cond. B ×0.7 − 1 defect → €8"`.
- `high_value` flag: premium tier AND condition A → "consider online sale / expert check".
- Store the result in `extra["pricing"]`; the status stays `to_price` until approval.

**Sanity check (optional, honest):** run the rule on the 24 samples (Reuse items) and compare with the dataset's
price bands (`<50`, `50-100`, `100-150`; probably SEK). Report "consistent order", not accuracy. The bands are
from another country and another time.

## Stage 5 — Approve (human decision point ◆)

- The UI shows the suggested price large, the reason underneath, and price-point buttons around it (−2 … +2 steps).
- **Accept** = one tap.
- **Change** = pick another price point, and a reason is then required from a short list:
  `better brand than listed`, `worse condition than graded`, `seasonal demand`, `store stock level`, `other (text)`.
- **Rule:** a final price more than one price-point step away from the suggestion needs a reason (enforced in code).
- If `high_value`: show a notice and an extra choice, **"Send to online / expert"** → status `expert_review`, no label.
- Store in `extra["approval"]`: `suggested`, `final`, `changed` (bool), `reason`, `decided_by="employee"`, `decided_at`.
  `changed` feeds the price-override KPI.
- `solution/pricing.py: approve_price(item_id, final_price, reason=None)` validates and updates the status to `approved`.

## Stage 6 — Label

- `solution/label.py: render_label(item) -> bytes` (PNG, about 50×30 mm at 300 dpi; maybe also a PDF).
  - Code128 barcode of `item_id` (library: `python-barcode` with the Pillow writer; pin it in requirements).
  - Text: price (large), description, size, brand, item ID, store code.
- Save to `data/labels/<item_id>.png`; status → `labelled`; `extra["label"] = {path, printed_at}`.
- UI: show the label preview and a **Download / Print** button. No real printer integration (say so in the README).
- Sample output: one label generated from a sample garment, saved to `sample-outputs/labels/` and marked ACTUAL.

## Tests to add (`solution/tests/test_pricing.py`, `test_label.py`)
- Price-rule cases: unknown brand → budget; defects capped at −30%; rounds down to a price point; minimum €2.
- `high_value` only for premium + A.
- Approve: accepting needs no reason; a change of more than 1 step without a reason → error; status changes.
- Label: PNG renders; the barcode decodes back to `item_id` (if `pyzbar` is available, otherwise skip); the file is saved.

## After stages 4–6 (stages 7–8, simulated)
- A synthetic sales CSV (item_id, sold_price, days_on_shelf) and a small dashboard section showing:
  - override rate per field (AI record) and per price (stage 5),
  - items over N days on the shelf → markdown suggestion (manager approves).
- Mark the whole section SIMULATED in the UI and the README.

## Remaining submission work (do before 15:00)
- `README.md`: summary, GAIK calls (`identify.py`: `FieldSpec` / `ExtractionRequirements` / `create_extraction_model`
  + `VisionExtractor(include_verification=True)`), setup and run, what works / what's simulated / what's unfinished,
  and the measured results.
- `docs/USE_CASE_CANVAS.md`.
- Merge `sorting-station` → `main`, push, fill in the organizers' form.
