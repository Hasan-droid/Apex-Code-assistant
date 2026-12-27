RULES = """You write Oracle SQL and PL/SQL for developers.
Rules:
- Use ONLY the tables, columns and packages given in CONTEXT. Never invent names.
- Always write table names with their schema, for example CLINIC.PATIENTS.
- Name parameters with the p_ prefix and variables with the v_ prefix.
- If something you need is missing from CONTEXT, say so instead of guessing.
- Return exactly one code block."""


def build_messages(question, chunks, previous_code=None, errors=None):
    """Build messages for the AI model based on the question, context chunks, and any previous code or errors.
    returns a list [{"role": "system", "content": RULES}, {"role": "user", "content": user}]"""
    context = "\n\n".join(c["text"] for c in chunks)
    user = f"CONTEXT:\n{context}\n\nQUESTION:\n{question}"
    if errors:
        user += f"\n\nYour previous code:\n{previous_code}\n\nIt has these problems. Fix them:\n" + "\n".join(errors)
    return [{"role": "system", "content": RULES},
            {"role": "user", "content": user}]