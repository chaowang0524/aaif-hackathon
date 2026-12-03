# Use-case specification / GenAI Product Canvas

Project: **Sorting Station: photo in, barcode price label out** (use case #3: AI-assisted product pricing,
labelling and digital inventory management)

## Users

- **Sorters** at the store or warehouse sorting table (primary): register each donated item, sort it, set the
  price and print the label.
- **Store managers:** follow override rates and price history; approve price-table changes (planned).
- **Chain management:** consistent pricing across the 14 stores and, for the first time, an item-level product
  database for reporting and planning.

## Current problem

- Hundreds of thousands of donated second-hand items a year are priced and labelled **by hand**, item by item.
- Prices depend on the individual sorter's experience: inconsistent between people and stores, and rare or
  premium items can be underpriced.
- **No item-level product data exists**: nobody can see what was received, at what price it went out, or
  how fast it sold, so pricing guidelines can't be checked against reality.

## Expected benefit

- Faster, more consistent pricing: the price suggestion and label come from one screen; the employee checks rather
  than writes.
- A **product record for every item** (unique ID, type, brand, size, material, condition, price) as a by-product of
  sorting, with no extra data entry.
- Fewer underpriced premium items: a premium brand in like-new condition is flagged for online sale or expert review.
- Indicators the solution already records:
  - **AI-field override rate:** share of AI-filled fields the employee corrects, per field.
  - **Price override rate:** share of suggestions changed, with reason and % change.
  - **Seconds per item:** median AI identification time measured at 9.4 s.
- Indicators planned once till data is connected: sell-through time, and sold vs. suggested price per category.

## Inputs

- **From the employee:** the sorting decision first; for Reuse items 1–3 photos (front, back, brand/care label), an optional text remark (what a
  photo can't show), the sorting decision, condition grade A/B/C, defects, and the final price.
- **Reference data:**
  - store price table: base price per garment type, brand tiers, price points (versioned CSV files);
  - product categories and fixed attribute lists (garment types, categories, defects);
  - store codes.
- **In this repo:** 24 real sample garments (public CC-BY-4.0 dataset from a Salvation Army second-hand
  chain in Sweden) with human labels used only for evaluation. The price table is **synthetic**.
- **Planned:** the store's sales history (till export: item ID, sold price, date) for price calibration.

## Process

| # | Step | Who | Human check |
|---|---|---|---|
| 1 | Sort ◆: garment in hand: Reuse / Export / Repair / Recycle, condition, defects; unique item ID. No AI | Employee | The judgement the AI could not make (21% agreement) stays fully human |
| 2 | Photograph (Reuse only): front + brand/care label; metadata stripped; item joins the AI queue | Employee | — |
| 3 | Extract (batch): photos → product record with per-field confidence and reason (GAIK `VisionExtractor`), items in parallel | AI | Fields under 0.6 confidence left blank; possible personal items flagged; failures go to manual entry |
| 3b | Review ◆: confirm or correct the AI record | Employee | Every correction logged; personal-item removal must be confirmed |
| 4 | Price: rule from the store price table, with a readable reason; high-value flag | Rule (no AI) | — |
| 5 | Approve ◆: accept, or type another price | Employee | Any change needs a reason; high-value items can go to online sale / expert |
| 6 | Label: barcode price label + saved record | System | — |
| 7 | Sale: item found by barcode/ID on the Inventory page, sold price and days on shelf recorded (manual stand-in for the till) | Employee | — |
| 8 | Learn: suggested vs. final vs. sold price → proposed price-table changes (planned) | Manager | Manager approves every price-table change |

Key design decision, based on measurement: in a first version the AI also decided triage and condition. It
agreed with the human sorters on only 21% of items and found none of the 13 stained garments, because stains,
pilling and smell aren't visible in overhead photos. So the AI only does data capture (type 67%, brand 73%,
size 67% correct), and the person holding the item makes every judgement.

## Outputs

- **Structured product record** per item in the database: ID, store, photos, AI fields with confidence, the
  employee's corrections, sorting decision, condition, defects, suggested price with reason and price-table version,
  final price with reason, label metadata. Used by staff and, aggregated, by managers.
- **Inventory view:** all items with status, stock figures (on shelf, shelf value, sold, revenue, days on shelf) and CSV export, for store managers.
- **Printable barcode price label** (PNG, 50×30 mm, Code128 of the item ID) for the shelf and till.
- **Price history export (CSV):** suggested vs. final (vs. sold, when connected) price per item, for managers
  and price-table calibration.
- **Evaluation reports** (`sample-outputs/`) showing how reliable the AI is on real sample items.

## Adoption

- **Operated by** sorters at a sorting station: a tablet or PC with a camera, and a label printer. Runs in a browser
  (Streamlit); a live demo is deployed.
- **Requires:**
  - access to a vision-capable LLM through GAIK; any GAIK provider can be used, switched by configuration;
  - the store's own price table and brand list (two CSV files that managers can edit);
  - label printer and till integration for production.
- **Barriers:**
  - speed at volume: about 10 s of AI time per item; it runs as a batch, so the sorter never waits, and
    Export / Repair / Recycle items need no photo or AI call; time per item vs. manual is not yet measured;
  - trust: confidence scores and blank-when-unsure help;
  - integration with the existing till and inventory systems;
  - extending beyond clothing (ceramics, books, electronics need their own fields and price tables).
- **Rollout:** one pilot sorting station; measure override rates and seconds per item; tune the price table
  from the pilot store's sales; then other stores.

## Risks and mitigations

| Risk | Mitigation | Status |
|---|---|---|
| AI misidentifies type or brand → wrong price | Per-field confidence; fields under 0.6 left blank; employee confirms every record; corrections logged | Implemented |
| Automation bias: staff accept AI output without looking | No AI triage/condition hint shown at all (measured too unreliable); low-confidence fields blank rather than pre-filled | Implemented |
| AI sets prices | Prices come from a transparent, versioned rule; the employee makes the final price decision | Implemented |
| Silent price drift if the system "learns" by itself | Price-table changes only as proposals the manager approves; every suggestion records its table version | Version recording implemented; calibration proposed |
| Personal data in photos (location, name tags, receipts) | Photo metadata stripped on intake; AI flags personal items and the employee must confirm removal | Implemented |
| Premium items underpriced | High-value flag → online sale / expert route | Implemented |
| Model provider outage or change | All model access through one GAIK config; app falls back to manual entry if the AI fails | Implemented |
| EU AI Act | Decision support with human decisions, not an Annex III high-risk use; staff informed that AI pre-fills records; logs kept | Logging implemented; staff information proposed |
| Synthetic price table is not realistic | Labelled SYNTHETIC; replaced by the store's own table; no pricing accuracy claimed | Stated |
