# Demo identity: fixed tokens. In production: OIDC JWT verified with the identity provider's JWKS.
TOKENS = {
    "dev-hasan": {"user": "hasan", "role": "senior_developer", "schemas": ["CLINIC", "PHARMACY"]},
    "dev-sara": {"user": "sara", "role": "developer", "schemas": ["CLINIC"]},
}


def get_user(authorization):
    if not authorization or not authorization.startswith("Bearer "):
        return None
    return TOKENS.get(authorization.removeprefix("Bearer ").strip())