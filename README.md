# Sorting Station: photo in, barcode price label out

**Use case #3: AI-assisted product pricing, labelling and digital inventory management** (charity second-hand stores).

14 charity stores price and label hundreds of thousands of donated items by hand each year, and none of
those items end up in a product database. Sorting Station is one sorting-table workflow: the employee
**sorts the garment in hand** (where it goes, condition, defects; no AI), photographs only the items for the
store, and moves on. The **AI then reads the label photos in a batch** (type, brand, size, material, colours,
description), an employee confirms each record, the **store's own price table suggests a price**, the
**employee approves or changes it**, and a **barcode price label** is printed. Every item becomes a record with a
unique ID, and every AI correction and price override is logged, so the store can measure the AI's
reliability and recalibrate its prices from its own data.

- **Live demo:** http://135.181.63.172:8501 (temporary, runs on a rented instance during the hackathon; use the
  built-in *Sample garment* photos. Please don't upload photos of people.)
- **Team:** solo
- **Development approach:** code-based (Python, GAIK toolkit, Streamlit)
- **Use-case canvas:** [`docs/USE_CASE_CANVAS.md`](docs/USE_CASE_CANVAS.md) · process design: [`docs/PROCESS_PLAN.md`](docs/PROCESS_PLAN.md)

## Design principle: AI only where it does the job better

This project is not about adding AI to a workflow. It is about redesigning the sorting workflow, and the AI
is placed only where it does a step better than the people or the rules. Each step was assigned by asking who
can do it best, using our own measurements:

| Step | Done by | Why not the other way round |
|---|---|---|
| Triage and condition | **Employee**, garment in hand | We tested AI triage: it agreed with human sorters on **21%** of items and spotted **0 of 13** stains. Stains, smell and pilling aren't visible in a photo. So the AI was **removed** from this step, and no AI hint is shown, because a weak hint would anchor the decision. |
| Brand, size, material, description | **AI** (GAIK `VisionExtractor`), in a batch | Reading a care label is easy for a person, but typing it into a database for every item is the cost that stops stores from having item records. The AI turns label photos into a structured record (brand correct **73%** of the time when shown, unsure fields left blank). The batch runs in the background, so nobody waits for it. |
| Price suggestion | **Rule**: the store's own price table | Prices must be explainable and set by the store. An LLM price would be unexplainable, and we have no sales data to check it against. |
| Final price, label, record review | **Employee** | The employee always decides; every AI correction and price override is logged. |

What this means in practice:
- **Items that don't need a record don't get AI.** Export, repair and recycle items cost no photo and no
  model call; only items going on the shelf are photographed.
- **The workflow works without the AI.** If the model is down, items go to review and the record is typed by
  hand; sorting, pricing and labels don't depend on it.
- **The design changed when the data said so.** v1 gave the AI triage. v2 limited it to identification but kept
  the sorter waiting about 10 s per item. v3 (current) moves the AI out of the sorter's path entirely. See
  [Measured results](#measured-results-24-sample-garments-actual) below.
- **The AI's value is the data and the decisions it enables** (an item database, spotting premium brands,
  stock and price history), **not speed for its own sake.** Time per item vs. manual sorting has not been
  measured yet; it is the first pilot metric.

## Workflow

◆ = human decision point. The employee always makes the final price decision.

| # | Stage | Who | What happens | Status |
|---|---|---|---|---|
| 1 | Sort ◆ | Employee | Holding the garment: Reuse / Export / Repair / Recycle, condition A/B/C, defects, optional remark. No AI, no waiting. Every item gets a record and a unique ID like `HEL01-261203-0042`; only Reuse items go on. | **Works** |
| 2 | Photograph | Employee | Reuse items only: front + brand/care label (back optional). Metadata (GPS, device) is stripped. The item joins the AI queue and the sorter takes the next garment. | **Works** |
| 3 | Extract (batch) | AI (GAIK) | All queued items in parallel → structured product record with a confidence score and reason per field. Fields below 0.6 confidence are left blank, not guessed. Flags possible personal items. A failed call sends the item to review for manual entry. | **Works** (batch is started with a button, not a background worker) |
| 3b | Review ◆ | Employee | Confirms or corrects each AI record next to the photos and the sorter's decision. Each correction is logged as an override. | **Works** |
| 4 | Price | Rule (no AI) | Store price table: base price per type × brand tier × condition − defects, rounded down to a store price point, with a one-line reason. Premium brand + condition A → flagged as possible high-value. | **Works** (price table is synthetic) |
| 5 | Approve ◆ | Employee | Accept the pre-filled suggestion with one click, or type any other price (€0.50–5000); any change requires a reason, and the percentage change is logged. High-value items can go to online sale / expert instead of the shelf. | **Works** |
| 6 | Label | System | 50×30 mm PNG label: price, brand, size, description, Code128 barcode of the item ID, store code. Download/print. | **Works** (no printer integration) |
| 7 | Sale | Till | Scan barcode at the till → sold price + days on shelf. | **Manual stand-in:** *Inventory* page → find item by ID → *Mark as sold*. No till integration |
| 8 | Learn | Manager ◆ | Compare suggested vs final vs sold price per type/brand tier → propose price-table changes; the manager approves. | Not built (data model ready: `price_history()` export) |

**Inventory page** (`solution/inventory_page.py`, the landing page, backend `inventory.py`): every item with its status (waiting for price, on shelf, sold, export, recycle…), filters and search, work-queue backlog, slow-stock list (markdown candidates, manager decides), stock / median price / sell-through per type, stock figures (items on shelf, shelf value, sold, revenue, median days on shelf), CSV export, and item lookup by barcode/ID with photos, record, price history and label.

**Why this order (v3):** in v2 the sorter photographed every garment, waited about 10 s for the AI, then
checked the record and sorted. That saved little time over manual work. Now the human makes the in-hand
judgement first (the AI can't make it, see results), Export / Repair / Recycle items cost no photo and no AI
call, and the AI does data capture in the background where it is useful: reading brand, size and material
from labels into a record without typing. Time per item has **not** been measured for either version.

## GAIK use

| Where | GAIK component | What it does |
|---|---|---|
| [`solution/identify.py`](solution/identify.py) L37–58 | `FieldSpec`, `ExtractionRequirements`, `create_extraction_model` (`gaik.software_components.extractor`) | Defines the product-record schema with fixed enums (garment types, categories), so the AI output matches the store's categories. |
| [`solution/identify.py`](solution/identify.py) L104–124 | `VisionExtractor(..., include_verification=True)` (`gaik.software_components.vision_extractor`) | Reads the photos and returns each field with a `confidence_score` and `confidence_reason`. Those drive which fields are blanked and the hints shown to the employee. |
| [`solution/gaik_llm.py`](solution/gaik_llm.py) | `get_llm_config` (`gaik.software_components.llm`) | One place for the model backend: Verda-hosted Kimi (vision) and DeepSeek (text) via `openai_compatible`, with the endpoint host allowlisted. Setting `LLM_PROVIDER` switches to any other GAIK provider without code changes. |
| [`solution/smoke_test.py`](solution/smoke_test.py) | `SchemaGenerator`, `DataExtractor`, `VisionExtractor` | Checks both backends end to end. |

Pricing and labelling are deliberately **not** AI: a price is a business rule the store owns and can
audit, and the AI only supplies the inputs to it (type, brand), which the employee confirms.

## Measured results (24 sample garments, ACTUAL)

Ground truth: human labels from the dataset (`context-data/sample-inputs/ground_truth.csv`), never shown to the model.

| What | Result | Details |
|---|---|---|
| **v1: AI decides triage + condition** | triage agreed with humans on **5/24 (21%)**; 0 of 13 stained garments spotted | [`sample-outputs/assessment_v1_ai_triage.md`](sample-outputs/assessment_v1_ai_triage.md) |
| **v2/v3: AI identifies only** (current design) | garment type **16/24 (67%)**; brand shown to the employee correct **8/11 (73%)**; size **12/18 (67%)** when a label photo exists; median **9.4 s** per item | [`sample-outputs/identify_eval.md`](sample-outputs/identify_eval.md) |

**What this changed:** overhead photos don't show stains, pilling or smell, which the sorter finds by
handling the garment. So condition and triage are the employee's call (a few taps), and the AI does data
capture, where it is useful. No AI triage hint is shown, because a 21%-accurate hint would anchor the decision.
No pricing accuracy is claimed: there is no real sales data.

## Setup and run

Requires Python 3.13 and [uv](https://docs.astral.sh/uv/). Tested on macOS and Linux.

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -r solution/requirements.txt

# Model backend (Verda by default; values are not in the repo)
export VERDA_INFERENCE_BASE_URL=...   # bare host, /v1 is appended
export VERDA_INFERENCE_API_KEY=...
export VERDA_KIMI=...                 # optional, key for the vision model
# or: export LLM_PROVIDER=<gaik provider> plus that provider's GAIK env vars

.venv/bin/python solution/smoke_test.py          # backend check
.venv/bin/streamlit run solution/app.py          # demo UI → http://localhost:8501
.venv/bin/python -m pytest solution/tests -q     # 38 tests, no network needed
```

| Command | Output |
|---|---|
| `.venv/bin/python solution/demo_stages_4_6.py` | Stages 4–6 on one sample garment without UI or AI call → `sample-outputs/labels/` |
| `.venv/bin/python solution/evaluate_identify.py` | Scores identification against ground truth → `sample-outputs/identify_eval.md`. Reuses the saved per-garment outputs in `sample-outputs/identify/`; delete them to call the vision model again |
| `.venv/bin/python solution/prepare_samples.py` | Rebuilds the 24 sample garments (seeded; downloads the ~225 MB source split) |

Runtime data (item database `items.db`, photos, labels) goes to `data/` (git-ignored), or `INTAKE_DATA_DIR`.

`.venv/bin/python solution/seed_demo_data.py [N]` fills the database with **SYNTHETIC** demo items (random
sorting decisions, dates, price overrides and sales; AI records reused from the saved real outputs in
`sample-outputs/identify/`, no model call) so the Inventory page has stock and sales to show. The live demo is
seeded with it: those items have source `synthetic-demo:…` and the remark "SYNTHETIC demo data".
The price table is read from `context-data/reference-data/` (or `PRICE_TABLE_DIR`).

**Failure handling:** if the AI call fails, the employee fills in the record by hand; invalid decisions
(Reuse without a condition, price change without a reason, label before approval, unknown store, unreadable
image) are rejected with a message and change nothing; the database update is one transaction per step.

## Responsible AI

- **Human oversight:** the AI never decides where an item goes or what it costs. Sorting, condition, price
  and label are the employee's decisions; changes to the price table would need a manager's approval (stage 8 design).
- **Transparency:** each AI field shows its confidence and reason; each price shows how it was calculated and
  which price-table version produced it; unsure fields are left blank rather than guessed.
- **Measuring trust:** AI-field corrections and price overrides are logged per item (override-rate KPI,
  downloadable price history).
- **Privacy:** photo metadata (GPS, device) is stripped on intake; the AI flags visible personal items, and the
  employee must confirm removal before continuing; no personal data about donors or staff is stored.
- **EU AI Act:** a decision-support tool for pricing second-hand goods, with a human making every decision;
  not one of the high-risk uses in Annex III. Staff should be told that AI pre-fills the records (transparency).
- **Data:** only public CC-BY-4.0 sample photos and synthetic price data are in the repo.

## Status and limitations

- **Works:** stages 1–6 and the inventory page in the Streamlit UI and as tested Python modules (`intake.py`, `identify.py`,
  `sorting.py`, `pricing.py`, `label.py`); the live demo; the measured evaluation above.
- **Synthetic / simulated:** the price table and brand tiers (`context-data/reference-data/`, invented, not a real
  store's prices); the employee's choices in `demo_stages_4_6.py`.
- **Not built:** till integration (stage 7 sales are entered by hand on the Inventory page); price-table recalibration from sales (stage 8;
  the per-item suggested/final price history it needs is recorded and exportable); real printer integration;
  multi-store sync; voice remarks (a self-hosted Whisper server for GAIK's `whisper_local` transcriber is
  written in `solution/whisper_server/`, but not deployed or connected to the app).
- **Scope:** clothing only (the sample dataset is clothing); other goods (ceramics, books, electronics) would
  need their own fields and price tables.
- **Known issue:** the suggestion rounds down to a price point, which can be strict (e.g. €7.56 → €5); the employee can type a higher price.

## Repository layout

| Path | Content |
|---|---|
| `solution/` | App (`app.py` navigation → `inventory_page.py`, `registration.py`), stage modules, model config (`gaik_llm.py`), evaluation scripts, `tests/`, `experiments/` (the v1 AI-triage experiment), `whisper_server/` (not deployed) |
| `context-data/sample-inputs/` | 24 sample garments (photos) + human ground truth |
| `context-data/reference-data/` | Synthetic price table and brand tiers |
| `sample-outputs/` | Actual outputs: identification results, evaluations, a generated label; see its README |
| `docs/` | Use-case canvas, process plan, stage 4–6 design |

## Data and licence

Sample photos and labels: [Zenodo Second-Hand Fashion dataset](https://doi.org/10.5281/zenodo.13788681)
(Nauman et al., RISE / Wargön Innovation / Myrorna), CC-BY-4.0, via the
`chibifire/zenodo-second-hand-fashion-v3` repack. Store codes in the demo are fictional.
