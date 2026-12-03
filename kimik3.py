import os

from openai import OpenAI

client = OpenAI(
    base_url=os.environ["VERDA_INFERENCE_BASE_URL"].rstrip("/").removesuffix("/v1") + "/v1",
    api_key=os.environ.get("VERDA_KIMI") or os.environ["VERDA_INFERENCE_API_KEY"],
)

resp = client.chat.completions.create(
    model="kimi-k3-1-pro",
    messages=[{"role": "user", "content": "What is the best viewpoint in Helsinki?"}],
    max_tokens=2048,
)
print(resp.choices[0].message.content or resp.choices[0].message.reasoning_content)
print(resp.usage)