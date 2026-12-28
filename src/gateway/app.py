import time
import json

from fastapi.responses import FileResponse
from pathlib import Path
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from src.ai_service.generate import extract_code
from src.ai_service.prompt import build_messages
from src.ai_service.retrieve import retrieve
from src.ai_service.validate import validate
from src.ai_service.generate import call_llm
from src.ai_service.workflow import run
from src.gateway.audit import audit
from src.gateway.cloud import call_cloud
from src.gateway.detect import has_patient_data, has_secrets
from src.gateway.identity import get_user
from src.gateway.output_filter import check_output
from src.gateway.policy import POLICY, check_cloud
from src.gateway.redact import redact, restore

app = FastAPI(title="AI Gateway (demo)")
bearer = HTTPBearer(auto_error=False)
STATIC = Path(__file__).parent / "static"


class RawRequest(BaseModel):
    messages: list[dict]

class ValidateRequest(BaseModel):
    code: str

class Message(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    model: str = "local-coder"
    messages: list[Message]
    temperature: float = 0
    escalate: bool = False          # developer pressed "try a stronger model"


def openai_response(content, info):
    return {"object": "chat.completion", "model": "local-coder",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
            "x_gateway": info}

@app.get("/" , include_in_schema=False)
def home():
    return FileResponse(STATIC / "index.html")

@app.post("/v1/chat/completions")
def chat(request: ChatRequest, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    started = time.time()

    # 1. Authenticate
    user = get_user(f"Bearer {credentials.credentials}") if credentials else None
    if user is None:
        raise HTTPException(status_code=401, detail="Unauthorized")


    # 2. Input checks + sensitive detection
    question = request.messages[-1].content
    if len(question) > POLICY["max_request_chars"]:
        audit(user["user"], "rejected", "request too large", status="rejected")
        raise HTTPException(status_code=413, detail="Request is too large")
    if POLICY["block_secrets"] and has_secrets(question):
        audit(user["user"], "rejected", "secrets in request" , status="rejected")
        raise HTTPException(status_code=400, detail="Remove secrets (passwords, keys) from your request")
    patient_data = has_patient_data(question)

    # 3. Local first
    result = run(question, user["schemas"])
    code, errors, status = result["code"], result["errors"], result["status"]
    route, reason, redactions, sent_to_cloud = "local", "local ok", 0, None

    # 4. Cloud only if local failed (or developer asked) AND policy allows
    if status != "ok" or request.escalate:
        allowed, reason = check_cloud(user, patient_data)
        # Developer asked for a stronger model and policy allows cloud: escalate to cloud even if local was ok
        if allowed and status == "ok":
            reason = "developer asked for a stronger model and policy allows cloud"
        if allowed:
            # save the local attempt in case cloud fails too
            local_code, local_errors, local_status = code, errors, status
            mapping = {}
            messages = build_messages(question, retrieve(question, user["schemas"]), code, errors)
            hidden = [{"role": m["role"], "content": redact(m["content"], mapping)} for m in messages]
            sent_to_cloud = hidden[-1]["content"]
            code = restore(extract_code(call_cloud(hidden)), mapping)
            errors = validate(code, user["schemas"])
            status = "ok" if not errors else "invalid"
            route, redactions = "cloud", len(mapping)
            if status != "ok" and local_status == "ok":
                code, errors, status = local_code, local_errors, local_status
                reason += "; cloud answer had problems, kept the local answer"

    # 5. Output checks
    problems, warnings = check_output(code)
    if problems:
        content = "The answer was blocked by the output filter: " + " ".join(problems)
    elif status != "ok":
        if route == "cloud":
            header = f"Could not solve this locally after {result['attempts']} attempts, and the cloud answer also has problems."
        else:
            header = f"Could not solve this locally after {result['attempts']} attempts.\nCloud not used: {reason}."
        content = f"{header}\n\nLast draft (has problems):\n{code}\n\nProblems:\n- " + "\n- ".join(errors)
    else:
        content = code + ("\n\n-- WARNING: " + " ".join(warnings) if warnings else "")

    # 6. Audit
    record = audit(user["user"], route, reason, redactions, result["attempts"], time.time() - started ,status=status)
    return openai_response(content, {**record, "status": status,
                                     "context": result["context"],
                                     "warnings": warnings, "sent_to_cloud": sent_to_cloud})

# 1) Pass-through to Ollama: no RAG, no checks
@app.post("/raw/chat")
def raw_chat(request: RawRequest):
    text = call_llm(request.messages)
    return {"choices": [{"message": {"role": "assistant", "content": text}}]}

# 2) Check any code with our validator only
@app.post("/validate")
def validate_code(request: ValidateRequest,
                  credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
       # 1. Authenticate
    user = get_user(f"Bearer {credentials.credentials}") if credentials else None
    if user is None:
        raise HTTPException(status_code=401, detail="Unauthorized")
    return {"errors": validate(request.code, user["schemas"])}

# 3) Last n audit records, newest first
@app.get("/audit/last")
def audit_last(n: int = 4):
    path = Path("logs/audit.jsonl")
    if not path.exists():
        return []
    lines = path.read_text().strip().splitlines()[-n:]
    return [json.loads(line) for line in reversed(lines)]