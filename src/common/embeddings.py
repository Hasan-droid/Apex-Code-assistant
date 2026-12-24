from openai import OpenAI

from src.config import EMBED_MODEL, OLLAMA_URL

client = OpenAI(base_url=OLLAMA_URL, api_key="ollama")


def embed(texts):
    response = client.embeddings.create(model=EMBED_MODEL, input=texts)
    return [item.embedding for item in response.data]