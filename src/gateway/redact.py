import re

from src.gateway.policy import POLICY

EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")
HOST = re.compile(r"\b(?:[a-z0-9-]+\.)+(?:local|internal|lan)\b|\b\d{1,3}(?:\.\d{1,3}){3}\b", re.IGNORECASE)


def redact(text, mapping):
    rules = []
    if POLICY["redaction"]["emails"]:
        rules.append(("EMAIL", EMAIL))
    if POLICY["redaction"]["hosts"]:
        rules.append(("HOST", HOST))

    for label, pattern in rules:
        for value in set(pattern.findall(text)):
            token = next((t for t, v in mapping.items() if v == value), None)
            if token is None:
                count = sum(1 for t in mapping if t.startswith(label))
                token = f"{label}_{count + 1}"
                mapping[token] = value
            text = text.replace(value, token)
    return text


def restore(text, mapping):
    for token, value in mapping.items():
        text = text.replace(token, value)
    return text


if __name__ == "__main__":
    mapping = {}
    q = "Fix this query, it fails on db-prod-03.ehs.local (10.0.4.21). Contact ahmad.k@ehs.jo"
    hidden = redact(q, mapping)
    print("redacted:", hidden)
    print("mapping: ", mapping)
    print("restored:", restore(hidden, mapping))