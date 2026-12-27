import re

from src.gateway.detect import has_secrets , PLACEHOLDER , is_risky




def check_output(code):
    problems, warnings = [], []
    if has_secrets(code):
        problems.append("The answer contains a secret.")
    if PLACEHOLDER.search(code):
        problems.append("The answer still contains placeholders.")
    if is_risky(code):
        warnings.append("Destructive SQL (DROP, TRUNCATE, GRANT, or DELETE/UPDATE without WHERE). Review before running.")
    return problems, warnings


if __name__ == "__main__":
    for code in ["SELECT * FROM CLINIC.APPOINTMENTS WHERE STATUS = 'BOOKED'",
                 "DELETE FROM CLINIC.APPOINTMENTS",
                 "DELETE FROM CLINIC.APPOINTMENTS WHERE APPT_ID = p_appt_id",
                 "SELECT * FROM t -- connect with password=abc123",
                 "SELECT * FROM HOST_1.TABLE"]:
        print(code, "->", check_output(code))