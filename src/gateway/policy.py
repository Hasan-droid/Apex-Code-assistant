import yaml

with open("config/policy.yaml", encoding="utf-8") as f:
    POLICY = yaml.safe_load(f)


def check_cloud(user, patient_data):
    cloud = POLICY["cloud"]
    if not cloud["enabled"]:
        return False, "cloud disabled by policy"
    if patient_data and not POLICY["patient_data"]["allow_cloud"]:
        return False, "patient data must stay local"
    if user["role"] not in cloud["allowed_roles"]:
        return False, f"role {user['role']} is not allowed to use cloud"
    return True, "local failed and policy allows cloud"


if __name__ == "__main__":
    from src.gateway.detect import has_patient_data, has_secrets
    from src.gateway.identity import get_user

    for token in ["Bearer dev-hasan", "Bearer dev-sara", "Bearer wrong", None]:
        print(token, "->", get_user(token))

    for q in ["Write a query for today's appointments",
              "Why does my query fail for patient 9851012345?",
              "Connect with password=Hakeem2026 and list appointments"]:
        print(q, "| secrets:", has_secrets(q), "| patient data:", has_patient_data(q))

    hasan, sara = get_user("Bearer dev-hasan"), get_user("Bearer dev-sara")
    print("hasan, no patient data ->", check_cloud(hasan, False))
    print("hasan, patient data    ->", check_cloud(hasan, True))
    print("sara, no patient data  ->", check_cloud(sara, False))