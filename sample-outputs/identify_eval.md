# Stage 3 (AI identification) evaluation — ACTUAL results

Model: `kimi-k3-1-pro` via GAIK `VisionExtractor` (`include_verification=True`). Input: 24 garments from `context-data/sample-inputs/` (photos only). Ground truth: human labels in `ground_truth.csv`. Failed calls: 0 .

| Measure | Agreement |
|---|---|
| Garment type (24 garments, 21 classes) | 16/24 (67%) |
| Brand, garments with a listed brand (lenient name match) | 8/14 (57%) |
| Brand shown to employee (confidence ≥ 0.6) that is correct | 8/11 (73%) |
| Brand read where the human label says 'not in list / not applicable' | 6/8 (not scoreable) |
| Size, garments with a labelled size (token match) | 12/21 (57%) |
| Size, garments that also have a label photo | 12/18 (67%) |
| Personal-items flag raised | 0/24 |
| Median seconds per garment | 9.4 |

## Per garment

|   garment_id | label_photo   | type_true    | type_ai   | brand_true         | brand_ai           | brand_shown        | size_true   | size_ai                | low_conf                        | personal_flag   |
|-------------:|:--------------|:-------------|:----------|:-------------------|:-------------------|:-------------------|:------------|:-----------------------|:--------------------------------|:----------------|
|        31672 | True          | Sweater      | Sweater   | Missing            | nan                | nan                | None        | nan                    | brand, category, material, size | False           |
|        31679 | True          | Sweater      | Sweater   | Zara               | ZARA               | ZARA               | S           | EUR S / USA S / MEX 26 |                                 | False           |
|        31683 | False         | Cardigan     | Cardigan  | Free Quent         | nan                | nan                | S           | nan                    |                                 | False           |
|        31711 | True          | Training top | Tank top  | Soc (Stadium)      | SOC                | SOC                | 38          | 38                     |                                 | False           |
|        31720 | True          | Sweater      | Sweater   | Alice Bizous (Joy) | joy                | joy                | L           | nan                    | category                        | False           |
|        31740 | True          | Shirt        | Shirt     | H&M                | H&M                | H&M                | 34          | EUR 34                 |                                 | False           |
|        31746 | True          | Sweater      | Sweater   | Zara               | ZARA               | ZARA               | S           | S                      |                                 | False           |
|        31747 | True          | Dress        | Dress     | Not in the list    | TOMMY HILFIGER     | TOMMY HILFIGER     | L           | L                      |                                 | False           |
|        31753 | False         | Sweater      | Sweater   | Missing            | nan                | nan                | 52          | nan                    | category                        | False           |
|        31771 | True          | Top          | Sweater   | Ellos              | ellos              | ellos              | 42          | 42/44                  |                                 | False           |
|        31774 | True          | Top          | Blouse    | Not in the list    | JACQUELINE de YONG | JACQUELINE de YONG | 42          | 42                     |                                 | False           |
|        31779 | True          | T-shirt      | T-shirt   | Zara               | ZARA               | ZARA               | S           | S                      |                                 | False           |
|        31793 | False         | Dress        | Sweater   | Not Applicable     | nan                | nan                | None        | 38                     |                                 | False           |
|        31794 | True          | Cardigan     | Cardigan  | Free quent         | FREIQUENTO         | FREIQUENTO         | S           | nan                    |                                 | False           |
|        31797 | True          | Sweater      | Sweater   | H&M                | ZARA               | ZARA               | S           | S                      |                                 | False           |
|        31804 | True          | Shirt        | Shirt     | H&M                | nan                | nan                | 36          | nan                    |                                 | False           |
|        31816 | True          | T-shirt      | T-shirt   | Not Applicable     | AMICA              | AMICA              | L           | L                      |                                 | False           |
|        31821 | True          | Top          | Top       | Not Applicable     | TWENTY ONE         | TWENTY ONE         | M           | nan                    |                                 | False           |
|        31843 | True          | Shirt        | Jacket    | Not Applicable     | SOUL RIVER         | SOUL RIVER         | 44          | 14                     |                                 | False           |
|        31851 | True          | Blouse       | Blouse    | Not Applicable     | BROADWAY           | BROADWAY           | XS          | XS                     | material                        | False           |
|        31853 | False         | Blazer       | Blouse    | Not Applicable     | nan                | nan                | M           | nan                    | brand, material, size           | False           |
|        31859 | True          | Blouse       | Jacket    | Me & I             | mexx               | mexx               | M           | XL                     |                                 | False           |
|        31893 | False         | Blouse       | Top       | KappAhl            | nan                | nan                | None        | nan                    | brand, material, size           | False           |
|        31915 | True          | T-shirt      | T-shirt   | H&M                | H&M                | H&M                | XS          | XS                     |                                 | False           |

Caveats: 24 garments is a small sample; these numbers show the order of magnitude, not a validated accuracy. The dataset brand list records unlisted brands as 'Not in the list', so those are not scored.
