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

PLACEHOLDER = re.compile(r"\b(?:EMAIL|HOST)_\d+\b")


def is_risky(code):
    upper = code.upper()
    if re.search(r"\b(DROP|TRUNCATE|GRANT)\b", upper):
        return True
    if re.search(r"\b(DELETE|UPDATE)\b", upper) and "WHERE" not in upper:
        return True
    return False