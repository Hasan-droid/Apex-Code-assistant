import json

import sqlglot
from sqlglot import exp

from src.config import INDEX_DIR

with open(f"{INDEX_DIR}/schema_map.json", encoding="utf-8") as f:
    SCHEMA_MAP = json.load(f)

# Oracle pseudo-columns and built-ins that look like columns but are not table columns
IGNORED = {"SYSDATE", "SYSTIMESTAMP", "ROWNUM", "ROWID", "LEVEL", "USER"}


def validate(code, allowed):
    allowed_map = {name: cols for name, cols in SCHEMA_MAP.items() if name.split(".")[0] in allowed}
    try:
        statements = sqlglot.parse(code, read="oracle")
    except sqlglot.errors.ParseError as error:
        return [f"The SQL could not be parsed: {str(error).splitlines()[0]}"]

    errors = []
    known_columns = set()
    aliases = {}
    for statement in statements:
        if statement is None:
            continue
        for table in statement.find_all(exp.Table):
            name, schema = table.name.upper(), table.db.upper()
            # get the full table name from the allowed_map if it ends with the table name (to handle cases where schema is not provided)
            matches = [full for full in allowed_map if full.endswith("." + name)]
            # schema written and table exists in an allowed schema: accept it and collect its columns
            if schema and f"{schema}.{name}" in allowed_map:
                # add the columns of the table to the known_columns set
                known_columns.update(allowed_map[f"{schema}.{name}"])
                aliases[table.alias_or_name.upper()] = f"{schema}.{name}"
                # no schema written, but the table exists in an allowed schema: ask to write the qualified name
            elif not schema and matches:
                errors.append(f"Write table {name} with its schema: {matches[0]}.")
                known_columns.update(allowed_map[matches[0]])
                aliases[table.alias_or_name.upper()] = matches[0]
            else:
                errors.append(f"Table {name} does not exist or is not allowed. Available: {', '.join(allowed_map)}.")
                
        # check that all columns used in the statement exist in the known_columns set
        for column in statement.find_all(exp.Column):
            col = column.name.upper()
            if col in IGNORED or col.startswith(("P_", "V_")):
                continue
            owner_table = aliases.get(column.table.upper()) if column.table else None
            if owner_table and col not in allowed_map[owner_table]:
                errors.append(f"Column {col} does not exist in {owner_table}.")
            elif not owner_table and col not in known_columns:
                errors.append(f"Column {col} does not exist in the tables you used.")

    return list(dict.fromkeys(errors))


if __name__ == "__main__":
    both = ["CLINIC", "PHARMACY"]
    tests = [
        ("without RAG", both, "SELECT a.appointment_date, d.doctor_name FROM Appointments a JOIN Doctors d ON a.doctor_id = d.doctor_id"),
        ("with RAG", both, "SELECT a.APPT_DATE, d.FULL_NAME FROM APPOINTMENTS a JOIN DOCTORS d ON a.DOCTOR_ID = d.DOCTOR_ID WHERE a.APPT_DATE = SYSDATE"),
        ("correct", both, "SELECT a.APPT_DATE, d.FULL_NAME FROM CLINIC.APPOINTMENTS a JOIN CLINIC.DOCTORS d ON a.DOCTOR_ID = d.DOCTOR_ID WHERE TRUNC(a.APPT_DATE) = TRUNC(SYSDATE)"),
        ("not allowed", ["CLINIC"], "SELECT RX_ID FROM PHARMACY.PRESCRIPTIONS"),
    ]
    for label, allowed, code in tests:
        print(f"{label} -> {validate(code, allowed) or 'OK'}")