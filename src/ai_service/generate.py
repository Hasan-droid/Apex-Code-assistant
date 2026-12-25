import re

from openai import OpenAI

from src.config import LLM_MODEL, OLLAMA_URL

client = OpenAI(base_url=OLLAMA_URL, api_key="ollama")


def call_llm(messages, model=LLM_MODEL):
    response = client.chat.completions.create(model=model, messages=messages, temperature=0)
    return response.choices[0].message.content


def extract_code(answer):
    match = re.search(r"```(?:sql|plsql)?\s*\n(.*?)```", answer, re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else answer.strip()


if __name__ == "__main__":
    from src.ai_service.prompt import build_messages
    from src.ai_service.retrieve import retrieve

    question = "Write a query that returns today's appointments with the doctor name."

    print("=== WITHOUT RAG ===")
    print(extract_code(call_llm([{"role": "user", "content": question}])))

    chunks = retrieve(question, ["CLINIC", "PHARMACY"])
    print("\n=== WITH RAG ===", [c["id"] for c in chunks])
    print(extract_code(call_llm(build_messages(question, chunks))))