"""GAIK LLM config: Verda DeepSeek (OpenAI-compatible) as the fallback backend.

Usage:
    from gaik_llm import llm_config
    extractor = DataExtractor(config=llm_config())

If the hackathon hands out a backend, set LLM_PROVIDER (e.g. azure, aitta) and its
GAIK env vars instead; llm_config() then uses that.
"""

import os
from urllib.parse import urlparse

from gaik.software_components.llm import get_llm_config

VERDA_MODEL = os.getenv("VERDA_MODEL", "deepseek-4-1-flash-1017")


def llm_config() -> dict:
    provider = os.getenv("LLM_PROVIDER")
    if provider:
        return get_llm_config(provider)
    base = os.environ["VERDA_INFERENCE_BASE_URL"].rstrip("/")
    if not base.endswith("/v1"):
        base += "/v1"
    return get_llm_config(
        "openai_compatible",
        api_key=os.environ["VERDA_INFERENCE_API_KEY"],
        base_url=base,
        model=VERDA_MODEL,
        allowed_endpoint_hosts=[urlparse(base).hostname],  # GAIK allowlists endpoint hosts
    )
