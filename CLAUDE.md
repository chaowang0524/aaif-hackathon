# AAIF Helsinki Hackathon #12 — GAIK submission (solo)

Hackathon on 2026-12-03. **Submission deadline: 15:00 today.** Full rules: `how_to_build.md`.
Use case: **#3 — AI-assisted product pricing, labelling and digital inventory management**
(Suomen Pelastusarmeijan Säätiö / Salvation Army Foundation Finland; full brief in
`Use cases_full list_new.pdf`, p.7). 14 charity stores price and label hundreds of thousands of
donated second-hand items by hand each year, with no item-level product database.
- Three automation levels: (1) employee speaks description + price → structured record + barcode label;
  (2) voice description → AI price recommendation → employee approves/adjusts → label;
  (3) camera image (+ optional voice) → AI identifies item, writes description, recommends price → employee approves.
- Every option builds a digital product database; **the employee always makes the final price decision**.
- Inputs: product categories, predefined attributes, store info, label templates, pricing guidelines,
  historical sales / reference prices. Outputs: structured product record, unique ID, printable barcode price label.
- Users: store/warehouse sorters, store managers, chain management.

## What gets judged (optimize for these)
C1 problem fit & business value · C2 meaningful use of GAIK components · C3 coherent end-to-end
workflow with decision points and human checks · C4 completeness & transparency (say what works,
what's simulated, what's unfinished) · C5 adoption & impact · C6 code quality (error handling,
config, reproducibility, tests) · C7 responsible AI (privacy, human oversight, EU AI Act).

Time is short: build a working thin end-to-end slice first, polish later. Never describe
something as implemented when it's stubbed or simulated.

## Repo layout (from gaik-code-submission-template)
- `README.md`: project summary, **GAIK use** (point to the real calls), setup, run, status/limits
- `docs/USE_CASE_CANVAS.md`: GenAI Product Canvas answers
- `solution/`: all code. `gaik_llm.py` = LLM config, `smoke_test.py` = backend check
- `context-data/{sample-inputs,templates,reference-data}`: synthetic/anonymized data only
- `sample-outputs/`: label each output **actual** vs **expected**, and name its matching input
- `docs/DEMONSTRATION_OPTIONAL.md`: demo link, or delete it

## Stack
- Python 3.13 in `.venv` (managed with `uv pip install --python .venv/bin/python ...`)
- `gaik==0.12.0` with extras `extract, parser-cpu, llm-litellm`; add extras as needed (`report-writer`,
  `classifier`, `rag-workflow`, ...). Pin versions in `solution/requirements.txt`.
- Demo UI: **Streamlit** (`solution/app.py`, planned)
- Run anything: `.venv/bin/python solution/<script>.py`

## LLM backend
Always build configs via `solution/gaik_llm.py: llm_config()`. Never hardcode a provider.
- Default is Verda `deepseek-4-1-flash-1017` through GAIK `openai_compatible`
  (env: `VERDA_INFERENCE_BASE_URL`, `VERDA_INFERENCE_API_KEY`).
- If organizers provide credits, set `LLM_PROVIDER` and that provider's GAIK env vars and nothing else changes.
- Verda gotchas: the base URL env var is the bare host (append `/v1`); GAIK requires the host in
  `allowed_endpoint_hosts`; there is **no transcription and no embeddings** on Verda.
- Vision: `gaik_llm.py: vision_config()` = `kimi-k3-1-pro` (key `VERDA_KIMI`); works with GAIK `VisionExtractor`
  (extra `vision-extract`) via `api_config`; pass `reasoning_effort="low"` and photo-aware
  `additional_instructions`, else visual fields come back empty.
- Never print, read aloud or commit `.env` or keys.

## GAIK references
- Docs as markdown for agents: https://gaik-project.github.io/gaik-toolkit/llms.txt
- Source with examples (cloned for reading): `implementation_layer/src/gaik/` and
  `implementation_layer/examples/` in https://github.com/GAIK-project/gaik-toolkit
- Check real signatures in `.venv/lib/python3.13/site-packages/gaik/` before calling an API. Don't guess.
- Useful pieces: `SchemaGenerator` + `DataExtractor` (fields with evidence/verdicts),
  `DocumentsToStructuredData`, `ReportWriter`, the classifier, `FieldsToDocx`, and the `gaik.operations` functions.

## Submitting (before 15:00)
1. Push the repo to github.com/aaif-helsinki-hackathon (or a public repo of your own) and make sure organizers can access it
2. Fill out the "Tell us about your solution" form (link in `how_to_build.md`)
