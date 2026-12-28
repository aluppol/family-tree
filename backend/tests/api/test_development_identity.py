from io import StringIO
from pathlib import Path

import pytest
from django.core.management import call_command

from family_tree.adapters.identity.tokens import JwtTokenVerifier, signing_keys_at
from family_tree.domain.enums import Role
from tests.environment import TEST_AUDIENCE, TEST_ISSUER


@pytest.mark.parametrize("role", [Role.GUEST, Role.USER])
def test_writes_a_key_set_and_a_token_that_verifies(tmp_path: Path, role: Role) -> None:
    output = StringIO()
    call_command("issue_development_identity", str(tmp_path), "--role", role.value, stdout=output)
    principal = verifier_of(tmp_path).verify(token_in(tmp_path))
    assert (principal.roles, principal.subject, principal.session_id, principal.full_name) == (
        frozenset({role}),
        f"local-{role.value.lower()}",
        f"local-{role.value.lower()}-session",
        f"Local {role.value.lower()}",
    )
    assert output.getvalue().startswith("Wrote ")


def test_a_subject_names_the_identity_its_session_and_its_full_name(tmp_path: Path) -> None:
    call_command(
        "issue_development_identity", str(tmp_path), "--role", "USER", "--subject", "lena", stdout=StringIO()
    )
    principal = verifier_of(tmp_path).verify(token_in(tmp_path))
    assert (principal.subject, principal.session_id, principal.username, principal.full_name) == (
        "lena",
        "lena-session",
        "lena",
        "Lena",
    )


def test_a_second_identity_joins_the_key_set_so_the_first_token_still_verifies(tmp_path: Path) -> None:
    tokens = []
    for subject in ("albert", "lena"):
        call_command(
            "issue_development_identity",
            str(tmp_path),
            "--role",
            "USER",
            "--subject",
            subject,
            stdout=StringIO(),
        )
        tokens.append(token_in(tmp_path))
    assert [verifier_of(tmp_path).verify(token).subject for token in tokens] == ["albert", "lena"]


def verifier_of(directory: Path) -> JwtTokenVerifier:
    return JwtTokenVerifier(
        keys=signing_keys_at((directory / "jwks.json").as_uri()), issuer=TEST_ISSUER, audience=TEST_AUDIENCE
    )


def token_in(directory: Path) -> str:
    return (directory / "token").read_text(encoding="utf-8")
