# Sample outputs

[Add your own sample output files here.]

For each output, record:

- Output file: [Path]
- Matching input and context: [Paths]
- Status: [Actual generated output / Manually prepared expected or reference output]
- What to inspect: [Key features]
- Known gaps: [Limitations, or none known]

Do not claim the application was run or that output accuracy was verified unless you checked it.

## Stages 4–6: price, approve, label

- Output files: `sample-outputs/labels/31679_label.png`, `sample-outputs/labels/31679_record.json`
- Matching input and context: `sample-outputs/identify/31679.json` (stored AI record for
  `context-data/sample-inputs/garments/31679/`), price table `context-data/reference-data/*.csv` (SYNTHETIC).
  Condition B and defect "stain" were set in the script, standing in for the employee's triage.
- Status: **ACTUAL** generated output of `.venv/bin/python solution/demo_stages_4_6.py` (no AI call; the
  employee's acceptance of the suggestion is simulated in the script).
- What to inspect: the suggestion reason (`€7.56 → €5`), `suggested` / `final` / `price_table_version` in the
  approval, and the Code128 barcode encoding the item ID.
- Known gaps: prices come from a synthetic table; no printer integration; sold price is not recorded yet.
