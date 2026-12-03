# Reimagined donated-item process (use case #3)

One sorting station: item in, label out. The camera is the default input; voice/text is only for
exceptions. The AI classifies; the store's own price table prices; the employee decides.

◆ = human decision point. Status: `planned` / `building` / `done` / `simulated`.

| # | Stage | What happens | Human check | Status |
|---|-------|--------------|-------------|--------|
| 1 | Intake | Item photographed at the sorting table (1–3 photos). Optional remark by text (voice later) for what a photo can't show: defects, "doesn't work", corrections. | — | **done** (`solution/intake.py`, `app.py`) |
| 2 | Triage ◆ (human) | The employee, who is holding the garment, picks Reuse / Export / Repair / Recycle, a condition grade A/B/C (needed for Reuse) and defect chips (stain, hole, pilling, smell…). **No AI suggestion is shown** (see findings). | The employee decides. If the AI flags possible personal items, the employee must confirm they were removed. | **done** (`sorting.py`, `app.py`) |
| 3 | Identify (AI) | Photos (+ remark) → product record: type, category, brand, size, material, colours, pattern, label description, personal-items flag. GAIK `VisionExtractor` with per-field confidence and reason. | Fields with confidence < 0.6 are left blank for the employee; every field is editable, and every correction is logged as an override. | **done** (`identify.py`) |
| 4 | Price | Deterministic: the store price table maps (category, brand tier, condition) → price point (€1, 2, 3, 5, 8, 10, 15, …). AI never invents a price. Shows the reason ("Arabia mug, guideline €4–8, cond. B → €6"). | — | **done** (`pricing.py`, `label.py`, `app.py`) |
| 5 | Approve ◆ | Accept in one tap, or type any price. Every override is logged with its reason and % change. | Any change from the suggestion needs a reason. A possible high-value item (designer, antique) goes to an expert or online sales. | **done** (`pricing.py`, `label.py`, `app.py`) |
| 6 | Label | Unique item ID + barcode price label (PNG/PDF); record saved to the product DB (SQLite). | — | **done** (`pricing.py`, `label.py`, `app.py`) |
| 7 | Shelf → sale | Barcode scanned at the till → sold price and days on shelf logged. | — | **manual stand-in** (Inventory page, `inventory.py`) |
| 8 | Learn | Sell-through and override data suggest markdowns for slow items and adjustments to the price table. | Manager approves price-table changes. | planned (simulated in demo) |

## Data
Sample photos and ground truth come from the Zenodo Second-Hand Fashion dataset (CC-BY-4.0, co-produced
with Myrorna, the Salvation Army's Swedish second-hand chain). That scopes the demo to **clothing**. Its
labels give measurable ground truth: `usage` (Reuse/Export/Recycle/Repair) for triage, `condition` 1–5,
type and brand for identification, and a price band (probably SEK) for pricing. See `context-data/sample-inputs/README.md`.

## Findings that changed the design (measured on the 24 samples, ACTUAL results)
- **v1, AI triage + identify** (`sample-outputs/assessment_v1_ai_triage.md`): triage agreed with the humans on only
  5/24 (21%); the AI said "Reuse" 22 times and spotted 0 of 13 stained garments. Condition was always about "4".
  Overhead 720p photos don't show stains, pilling, thin fabric or smell, which the sorter finds by handling the item.
- **Decision:** the employee triages and grades condition (about 2 s of taps); the AI does data capture only.
  No AI triage hint is shown, because a 21%-accurate hint would anchor the decision.
- **v2, identify only** (`sample-outputs/identify_eval.md`): type 67%, brand 73% of shown values correct (57% overall,
  lenient), size 67% when there is a label photo. Without a label photo the AI leaves brand and size blank instead of guessing.

## Design decisions
- **Pricing accuracy:** the AI's job is classification (category, brand tier, condition, high-value
  flag), which is easier and more checkable than valuation. Precision matters little on €1–5 items;
  consistency across 14 stores and not underpricing rare items matter most.
- **KPI:** override rate (share of AI suggestions the employee changes), tracked per category.
- **Voice is optional:** sorters handle hundreds of items per shift, so speaking for every item would
  get dropped. The text remark box comes first; Whisper (self-hosted on Verda) fills the same box later.
- **Honesty (C4):** there is no real sales data. The price table and reference prices are synthetic,
  and no pricing accuracy is claimed.

## Demo scope (15:00)
- Builds: stages 1–6 in Streamlit.
- Simulated: synthetic price table and sales history; a stub dashboard for stages 7–8.
- Out of scope: real printer and till integration, multi-store sync.
