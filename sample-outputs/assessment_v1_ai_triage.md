# Experiment v1: AI triage + identify — ACTUAL results

Model: `kimi-k3-1-pro` via GAIK `VisionExtractor`. Input: 24 garments from `context-data/sample-inputs/` (photos only, no remark). Ground truth: human labels in `ground_truth.csv`. Failed calls: 0 .

| Measure | Agreement |
|---|---|
| Triage, AI answer vs human (4 classes) | 5/24 (21%) |
| Triage after rules, excluding items sent to Manual check | 5/24 (21%) |
| Sent to Manual check | 0/24 |
| Sell in own store (Reuse) vs not, binary | 6/24 (25%) |
| Condition 1–5 exact | 4/24 (17%) |
| Condition within ±1 | 15/24 (62%) |
| Garment type | 18/24 (75%) |
| Brand (garments with a known brand) | 7/14 (50%) |
| Stains present yes/no | 12/24 (50%) |
| Median seconds per garment | 15.8 |

## Triage confusion (rows = human, columns = AI)

| triage_true   |   Reuse |   Export |
|:--------------|--------:|---------:|
| Export        |       6 |        0 |
| Recycle       |       6 |        0 |
| Repair        |       5 |        1 |
| Reuse         |       5 |        1 |

## Per garment

|   garment_id | triage_true   | triage_ai   | route   |   cond_true |   cond_ai | type_true    | type_ai   | brand_true         | brand_ai             | stain_true   | stain_ai   |
|-------------:|:--------------|:------------|:--------|------------:|----------:|:-------------|:----------|:-------------------|:---------------------|:-------------|:-----------|
|        31672 | Export        | Reuse       | Reuse   |           3 |         4 | Sweater      | Sweater   | Missing            | nan                  | True         | False      |
|        31679 | Export        | Reuse       | Reuse   |           2 |         4 | Sweater      | Sweater   | Zara               | ZARA                 | True         | False      |
|        31683 | Export        | Reuse       | Reuse   |           4 |         5 | Cardigan     | Cardigan  | Free Quent         | nan                  | True         | False      |
|        31711 | Export        | Reuse       | Reuse   |           3 |         4 | Training top | Tank top  | Soc (Stadium)      | SOC                  | True         | False      |
|        31720 | Reuse         | Reuse       | Reuse   |           4 |         4 | Sweater      | Sweater   | Alice Bizous (Joy) | joy                  | False        | False      |
|        31740 | Reuse         | Reuse       | Reuse   |           5 |         4 | Shirt        | Shirt     | H&M                | H&M                  | False        | False      |
|        31746 | Repair        | Export      | Export  |           3 |         3 | Sweater      | Sweater   | Zara               | ZARA                 | False        | False      |
|        31747 | Repair        | Reuse       | Reuse   |           3 |         4 | Dress        | Dress     | Not in the list    | TOMMY HILFIGER       | True         | False      |
|        31753 | Export        | Reuse       | Reuse   |           3 |         4 | Sweater      | Tunic     | Missing            | nan                  | True         | False      |
|        31771 | Reuse         | Reuse       | Reuse   |           5 |         4 | Top          | Top       | Ellos              | ellos                | False        | False      |
|        31774 | Reuse         | Reuse       | Reuse   |           5 |         5 | Top          | Skirt     | Not in the list    | JACQUELINE de YONG   | False        | False      |
|        31779 | Recycle       | Reuse       | Reuse   |           1 |         4 | T-shirt      | T-shirt   | Zara               | ZARA                 | False        | False      |
|        31793 | Recycle       | Reuse       | Reuse   |           2 |         4 | Dress        | Dress     | Not Applicable     | nan                  | False        | False      |
|        31794 | Repair        | Reuse       | Reuse   |           3 |         4 | Cardigan     | Cardigan  | Free quent         | SEIQUENTO            | True         | False      |
|        31797 | Export        | Reuse       | Reuse   |           2 |         4 | Sweater      | Sweater   | H&M                | ZARA                 | True         | False      |
|        31804 | Recycle       | Reuse       | Reuse   |           2 |         3 | Shirt        | Shirt     | H&M                | nan                  | False        | False      |
|        31816 | Recycle       | Reuse       | Reuse   |           2 |         4 | T-shirt      | Top       | Not Applicable     | AMICA                | False        | False      |
|        31821 | Recycle       | Reuse       | Reuse   |           2 |         4 | Top          | Tank top  | Not Applicable     | TWENTY ONE           | True         | False      |
|        31843 | Reuse         | Export      | Export  |           5 |         3 | Shirt        | Shirt     | Not Applicable     | SOUL RIVER           | False        | True       |
|        31851 | Recycle       | Reuse       | Reuse   |           2 |         4 | Blouse       | Blouse    | Not Applicable     | BROADWAY NYC FASHION | False        | False      |
|        31853 | Repair        | Reuse       | Reuse   |           3 |         4 | Blazer       | Cardigan  | Not Applicable     | nan                  | True         | False      |
|        31859 | Repair        | Reuse       | Reuse   |           3 |         4 | Blouse       | Blouse    | Me & I             | me&i                 | True         | False      |
|        31893 | Reuse         | Reuse       | Reuse   |           4 |         4 | Blouse       | Blouse    | KappAhl            | nan                  | False        | False      |
|        31915 | Repair        | Reuse       | Reuse   |           2 |         4 | T-shirt      | T-shirt   | H&M                | H&M                  | False        | False      |

Caveats: 24 garments is a small sample; numbers show the order of magnitude, not a validated accuracy. Human labels in the source dataset are themselves subjective (it is a multi-annotator agreement set).
