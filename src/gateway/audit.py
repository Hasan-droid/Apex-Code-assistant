import json
import os
from datetime import datetime, timezone

LOG_PATH = "logs/audit.jsonl"


def audit(user, route, reason, redactions=0, attempts=0, latency_s=0.0, status="-"):
    os.makedirs("logs", exist_ok=True)
    record = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "user": user, "route": route, "reason": reason,
        "redactions": redactions, "attempts": attempts, "latency_s": round(latency_s, 2),
        "status": status
        
    }
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record