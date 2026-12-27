# Mock cloud LLM: a larger local model stands in for an approved external provider.
# In production: OpenAI-compatible client pointed at the provider, through the egress proxy.
from src.ai_service.generate import call_llm

CLOUD_STAND_IN_MODEL = "qwen2.5-coder:7b"


def call_cloud(messages):
    return call_llm(messages, model=CLOUD_STAND_IN_MODEL)