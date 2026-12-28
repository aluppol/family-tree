import json
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from family_tree.domain.enums import Role

TOKEN_LIFETIME = timedelta(days=365)
KEY_SIZE_BITS = 2048
PUBLIC_EXPONENT = 65537


@dataclass(frozen=True, slots=True, kw_only=True)
class DevelopmentIdentity:
    issuer: str
    audience: str
    role: Role
    subject: str


def write_development_identity(directory: Path, identity: DevelopmentIdentity) -> None:
    private_key = rsa.generate_private_key(public_exponent=PUBLIC_EXPONENT, key_size=KEY_SIZE_BITS)
    key_id = secrets.token_hex(8)
    public_jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key())) | {"kid": key_id, "use": "sig"}
    token = jwt.encode(_claims(identity), private_key, algorithm="RS256", headers={"kid": key_id})
    directory.mkdir(parents=True, exist_ok=True)
    key_set_file = directory / "jwks.json"
    key_set_file.write_text(
        json.dumps({"keys": [*_keys_already_in(key_set_file), public_jwk]}), encoding="utf-8"
    )
    (directory / "token").write_text(token, encoding="utf-8")


def _claims(identity: DevelopmentIdentity) -> dict[str, object]:
    issued_at = datetime.now(UTC)
    return {
        "iss": identity.issuer,
        "aud": identity.audience,
        "sub": identity.subject,
        "sid": f"{identity.subject}-session",
        "preferred_username": identity.subject,
        "name": identity.subject.replace("-", " ").capitalize(),
        "realm_access": {"roles": [identity.role.value]},
        "iat": issued_at,
        "exp": issued_at + TOKEN_LIFETIME,
    }


def _keys_already_in(key_set_file: Path) -> list[dict[str, object]]:
    if not key_set_file.exists():
        return []
    keys: list[dict[str, object]] = json.loads(key_set_file.read_text(encoding="utf-8"))["keys"]
    return keys
