"""GAIK LLM configs: Verda DeepSeek (text) and Verda Kimi (vision), both OpenAI-compatible.

Usage:
    from gaik_llm import llm_config, vision_config
    extractor = DataExtractor(config=llm_config())
    vision = VisionExtractor(api_config=vision_config())

If the hackathon hands out a backend, set LLM_PROVIDER (e.g. azure, aitta) and its
GAIK env vars instead; both functions then use that.
"""

import os
from urllib.parse import urlparse

from gaik.software_components.llm import get_llm_config

VERDA_MODEL = os.getenv("VERDA_MODEL", "deepseek-4-1-flash-1017")
VERDA_VISION_MODEL = os.getenv("VERDA_VISION_MODEL", "kimi-k3-1-pro")


def _verda_config(model: str, api_key: str) -> dict:
    # The env var is the bare host (https://inference.verda.com); the API lives under /v1.
    base = os.environ["VERDA_INFERENCE_BASE_URL"].rstrip("/").removesuffix("/v1") + "/v1"
    return get_llm_config(
        "openai_compatible",
        api_key=api_key,
        base_url=base,
        model=model,
        allowed_endpoint_hosts=[urlparse(base).hostname],  # GAIK allowlists endpoint hosts
    )


def llm_config() -> dict:
    """Text model config (DeepSeek on Verda by default)."""
    provider = os.getenv("LLM_PROVIDER")
    if provider:
        return get_llm_config(provider)
    return _verda_config(VERDA_MODEL, os.environ["VERDA_INFERENCE_API_KEY"])


def vision_config() -> dict:
    """Image-capable model config (Kimi on Verda by default).

    Kimi reasons at "max" effort by default, which can spend the whole token budget
    before answering; "low" keeps extraction fast and the answer non-empty.
    """
    provider = os.getenv("LLM_PROVIDER")
    if provider:
        return get_llm_config(provider)
    key = os.getenv("VERDA_KIMI") or os.environ["VERDA_INFERENCE_API_KEY"]
    config = _verda_config(VERDA_VISION_MODEL, key)
    config["reasoning_effort"] = "low"
    return config
