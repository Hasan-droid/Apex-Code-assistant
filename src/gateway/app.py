import time

from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from src.ai_service.generate import extract_code
from src.ai_service.prompt import build_messages
from src.ai_service.retrieve import retrieve
from src.ai_service.validate import validate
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
        audit(user["user"], "rejected", "request too large")
        raise HTTPException(status_code=413, detail="Request is too large")
    if POLICY["block_secrets"] and has_secrets(question):
        audit(user["user"], "rejected", "secrets in request")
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
    record = audit(user["user"], route, reason, redactions, result["attempts"], time.time() - started)
    return openai_response(content, {**record, "status": status, "context": result["context"],
                                     "warnings": warnings, "sent_to_cloud": sent_to_cloud})