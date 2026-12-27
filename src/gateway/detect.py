import re

NATIONAL_ID = re.compile(r"\b\d{10}\b")
SECRET_PATTERNS = [
    re.compile(r"(?i)\b(password|passwd|pwd)\s*[:=]\s*\S+"),
    re.compile(r"(?i)\bapi[_-]?key\s*[:=]\s*\S+"),
    re.compile(r"\bsk-[A-Za-z0-9]{16,}\b"),
]


def has_secrets(text):
    return any(p.search(text) for p in SECRET_PATTERNS)


def has_patient_data(text):
    return bool(NATIONAL_ID.search(text))