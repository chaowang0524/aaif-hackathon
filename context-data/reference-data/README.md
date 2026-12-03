# Reference data (all SYNTHETIC)

Used by stage 4 (price suggestion, `solution/pricing.py`). Both files are invented for the demo:
they are **not** the Salvation Army Foundation's real price list. A store replaces them with its own guideline.

| File | Content |
|---|---|
| `base_prices.csv` | Base price (EUR) per garment type, for a budget brand in condition A. The `price_table_version` comment line is stored with every suggestion, so later sales data can be traced back to the table that produced the price. |
| `brand_tiers.csv` | Brand → `budget` / `mid` / `premium`. Unlisted or unknown brands are `budget`. Matched on a normalised name (lowercase, no punctuation or spaces). |

Rule (in code, `pricing.suggest_price`): base × tier multiplier × condition multiplier − 10% per defect
(max −30%), then rounded **down** to the nearest store price point (min €2).
