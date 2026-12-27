from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from src.ai_service.generate import call_llm, extract_code
from src.ai_service.prompt import build_messages
from src.ai_service.retrieve import retrieve
from src.ai_service.validate import validate

MAX_GENERATIONS = 3   # first try + 2 fixes


class State(TypedDict, total=False):
    question: str
    allowed: list
    chunks: list
    messages: list
    code: str
    errors: list
    attempts: int
    status: str

def retrieve_node(state):
    return {"chunks": retrieve(state["question"], state["allowed"]), "attempts": 0}


def build_prompt_node(state):
    messages = build_messages(state["question"], state["chunks"], state.get("code"), state.get("errors"))
    return {"messages": messages}


def generate_node(state):
    code = extract_code(call_llm(state["messages"]))
    return {"code": code, "attempts": state["attempts"] + 1}


def validate_node(state):
    errors = validate(state["code"], state["allowed"])
    return {"errors": errors, "status": "ok" if not errors else "invalid"}


def local_failed_node(state):
    return {"status": "local_failed"}


def decide(state):
    if not state["errors"]:
        return "ok"
    if state["attempts"] < MAX_GENERATIONS:
        return "retry"
    return "failed"


graph = StateGraph(State)
graph.add_node("retrieve", retrieve_node)
graph.add_node("build_prompt", build_prompt_node)
graph.add_node("generate", generate_node)
graph.add_node("validate", validate_node)
graph.add_node("local_failed", local_failed_node)

graph.add_edge(START, "retrieve")
graph.add_edge("retrieve", "build_prompt")
graph.add_edge("build_prompt", "generate")
graph.add_edge("generate", "validate")
graph.add_conditional_edges("validate", decide, {"ok": END, "retry": "build_prompt", "failed": "local_failed"})
graph.add_edge("local_failed", END)

app = graph.compile()


def run(question, allowed):
    """ Run the workflow to generate code for a given question and allowed schemas.
    Returns a dict with keys: code, errors, status, attempts, chunks.
    """
    result = app.invoke({"question": question, "allowed": allowed})
    return {"code": result["code"], "status": result["status"], "attempts": result["attempts"],
            "context": [c["id"] for c in result["chunks"]], "errors": result["errors"]}


if __name__ == "__main__":
    start = {"question": "Write a query that returns today's appointments with the doctor name.",
             "allowed": ["CLINIC", "PHARMACY"]}
    for step in app.stream(start):
        for node, update in step.items():
            print(f"--- {node}")
            if "code" in update:
                print(update["code"])
            if "errors" in update:
                print("errors:", update["errors"] or "none")
    # print(app.get_graph().draw_mermaid())