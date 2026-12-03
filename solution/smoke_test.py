"""Smoke test: GAIK schema generation + extraction on the configured backend."""

import json

from gaik.software_components.extractor import DataExtractor, SchemaGenerator

from gaik_llm import llm_config

REQ = """
Extract incident details from a maintenance report:
- Equipment name (string)
- Incident date (date)
- Severity (enum: low, medium, high)
- Downtime in hours (number)
"""

DOC = """
Report 2026-11-28. The conveyor belt C-12 jammed at 14:05 and stopped line 3.
Production halted for 3.5 hours until the bearing was replaced. Classified as high severity.
"""

config = llm_config()
print("provider:", config["provider"], "model:", config.get("model"))

gen = SchemaGenerator(config=config)
schema = gen.generate_schema(user_requirements=REQ)
print("fields:", [f.field_name for f in gen.item_requirements.fields])

ex = DataExtractor(config=config)
out = ex.extract(
    extraction_model=schema,
    requirements=gen.item_requirements,
    user_requirements=REQ,
    documents=[DOC],
)
print(json.dumps(out, indent=2, default=str))
