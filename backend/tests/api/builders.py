import io
import os
from collections.abc import Callable, Collection
from dataclasses import dataclass
from typing import Any

import pytest
from django.apps import apps
from django.db import transaction
from rest_framework.test import APIClient

from family_tree.adapters.persistence.models import FamilyTreeRecord, TreeMembershipRecord
from family_tree.adapters.persistence.trees import DjangoFamilyTreeRepository
from family_tree.domain.family_trees import FamilyTree
from family_tree.domain.photos import JPEG_SIGNATURE
from tests.conftest import DATABASE, ClientFactory, start_family_tree, tree_id_of_guest
from tests.identity import access_token_claims, signed_token


def calendar(year: int, month: int | None = None, day: int | None = None) -> dict[str, int | None]:
    return {"year": year, "month": month, "day": day}


def exact(year: int, month: int | None = None, day: int | None = None) -> dict[str, Any]:
    return {"qualifier": "exact", "value": calendar(year, month, day), "until": None}


def profile_payload(
    given_names: str, surname: str = "Darwin", born: int | None = None, died: int | None = None
) -> dict[str, Any]:
    return {
        "given_names": given_names,
        "surname": surname,
        "sex": "unknown",
        "birth": {"date": None if born is None else exact(born), "place": ""},
        "death": None if died is None else {"date": exact(died), "place": ""},
        "biography": "",
    }


def create_person(client: APIClient, tree_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    response = client.post(f"/api/trees/{tree_id}/people/", payload, format="json")
    assert response.status_code == 201, response.content
    created: dict[str, Any] = response.json()
    return created


def add_person(client: APIClient, tree_id: int, given_names: str, born: int | None = None) -> int:
    person_id: int = create_person(client, tree_id, profile_payload(given_names, born=born))["id"]
    return person_id


def link_parent(client: APIClient, tree_id: int, parent_id: int, child_id: int, kind: str = "birth") -> int:
    response = client.post(
        f"/api/trees/{tree_id}/parent-links/",
        {"parent_id": parent_id, "child_id": child_id, "kind": kind},
        format="json",
    )
    assert response.status_code == 201, response.content
    link_id: int = response.json()["id"]
    return link_id


def marriage_terms(start: int | None = None) -> dict[str, Any]:
    return {
        "kind": "marriage",
        "start": {"date": None if start is None else exact(start), "place": ""},
        "end": None,
    }


def add_partnership(
    client: APIClient, tree_id: int, first_id: int, second_id: int, start: int | None = None
) -> int:
    payload = {"first_partner_id": first_id, "second_partner_id": second_id, "terms": marriage_terms(start)}
    response = client.post(f"/api/trees/{tree_id}/partnerships/", payload, format="json")
    assert response.status_code == 201, response.content
    partnership_id: int = response.json()["id"]
    return partnership_id


def updated_at_of(client: APIClient, tree_id: int, person_id: int) -> str:
    updated_at: str = client.get(f"/api/trees/{tree_id}/people/{person_id}/").json()["updated_at"]
    return updated_at


def error_code(response: Any) -> str:
    code: str = response.json()["error"]["code"]
    return code


def error_message(response: Any) -> str:
    message: str = response.json()["error"]["message"]
    return message


def refusal_of(answer: Any) -> dict[str, str] | None:
    if answer.status_code < 300:
        return None
    return {"code": error_code(answer), "message": error_message(answer)}


def guest(client_for: ClientFactory, session_id: str) -> APIClient:
    return client_for("shared-guest", roles=("guest",), session_id=session_id)


def member_with_a_family_tree(client_for: ClientFactory, subject: str) -> APIClient:
    client = client_for(subject)
    start_family_tree(client, f"Family tree of {subject}")
    return client


def member_without_a_name(subject: str) -> APIClient:
    claims = access_token_claims(subject, ["USER"])
    del claims["name"]
    client = APIClient()
    client.credentials(HTTP_X_FORWARDED_ACCESS_TOKEN=signed_token(claims))
    return client


def make_invitation(inviter: APIClient, tree_id: int) -> dict[str, Any]:
    response = inviter.post(f"/api/trees/{tree_id}/invitations/")
    assert response.status_code == 201, response.content
    invitation: dict[str, Any] = response.json()
    return invitation


def accept_invitation(joiner: APIClient, token: str) -> Any:
    return joiner.post("/api/invitations/acceptance/", {"token": token}, format="json")


def look_up_invitation(client: APIClient, token: str) -> Any:
    return client.post("/api/invitations/lookup/", {"token": token}, format="json")


def join_tree(inviter: APIClient, joiner: APIClient, tree_id: int) -> None:
    response = accept_invitation(joiner, make_invitation(inviter, tree_id)["token"])
    assert response.status_code == 200, response.content


def member_id_of(client: APIClient, tree_id: int) -> int:
    viewer_member_id: int = client.get(f"/api/trees/{tree_id}/members/").json()["viewer_member_id"]
    return viewer_member_id


def people_count(client: APIClient, tree_id: int) -> int:
    count: int = client.get(f"/api/trees/{tree_id}/").json()["people_count"]
    return count


def upload(client: APIClient, path: str, content: bytes, name: str = "family.ged") -> Any:
    file = io.BytesIO(content)
    file.name = name
    return client.post(path, {"file": file}, format="multipart")


def put_photo(
    client: APIClient, tree_id: int, person_id: int, content: bytes, content_type: str = "image/jpeg"
) -> int:
    status: int = client.put(
        f"/api/trees/{tree_id}/people/{person_id}/photo/", content, content_type=content_type
    ).status_code
    return status


def random_jpeg(size: int) -> bytes:
    return JPEG_SIGNATURE + os.urandom(size - len(JPEG_SIGNATURE))


def compressible_jpeg(size: int) -> bytes:
    return JPEG_SIGNATURE + bytes(size - len(JPEG_SIGNATURE))


PHOTO_CONTENTS = [
    pytest.param(random_jpeg, id="random photo"),
    pytest.param(compressible_jpeg, id="photo that compresses"),
]


def open_sandbox(client_for: ClientFactory, session_id: str) -> tuple[APIClient, FamilyTree]:
    visitor = guest(client_for, session_id)
    tree_id = tree_id_of_guest(visitor)
    assert visitor.get(f"/api/trees/{tree_id}/").json()["is_sandbox"] is True
    sandbox = DjangoFamilyTreeRepository(DATABASE).find_sandbox_of(session_id)
    assert sandbox is not None
    return visitor, sandbox.tree


CHAIN_INVITER_BY_NAME = {"lena": "albert", "marko": "lena", "ivan": "marko", "petar": "albert"}


@dataclass(frozen=True, slots=True, kw_only=True)
class InviteChain:
    tree_id: int
    client_by_name: dict[str, APIClient]
    member_id_by_name: dict[str, int]


def invite_chain(client_for: ClientFactory) -> InviteChain:
    client_by_name = {"albert": client_for("albert")}
    tree_id = start_family_tree(client_by_name["albert"], "Семья Лены")
    for name, inviter_name in CHAIN_INVITER_BY_NAME.items():
        client_by_name[name] = client_for(name)
        join_tree(client_by_name[inviter_name], client_by_name[name], tree_id)
    return InviteChain(
        tree_id=tree_id,
        client_by_name=client_by_name,
        member_id_by_name={name: member_id_of(client, tree_id) for name, client in client_by_name.items()},
    )


def status_then_undo(send: Callable[[], Any]) -> int:
    with transaction.atomic(using=DATABASE):
        status: int = send().status_code
        transaction.set_rollback(True, using=DATABASE)
    return status


def gedcom_of(records: list[str]) -> bytes:
    header = ["0 HEAD", "1 GEDC", "2 VERS 5.5.1", "2 FORM LINEAGE-LINKED", "1 CHAR UTF-8"]
    return "\n".join([*header, *records, "0 TRLR"]).encode("utf-8")


def visitors_gedcom(people: int) -> bytes:
    return gedcom_of(
        [
            line
            for number in range(1, people + 1)
            for line in (f"0 @I{number}@ INDI", f"1 NAME Visitor {number} /Caller/")
        ]
    )


def memberships_of(tree_id: int) -> list[tuple[int, int | None]]:
    return list(
        TreeMembershipRecord.objects.filter(tree_id=tree_id)
        .order_by("member_id")
        .values_list("member_id", "inviter_id")
    )


def rows_left_of_trees(tree_ids: Collection[int]) -> dict[str, int]:
    row_count_by_table = {
        model._meta.db_table: model._default_manager.using(DATABASE)
        .filter(**{f"{field.attname}__in": tree_ids})
        .count()
        for model in apps.get_models()
        for field in model._meta.concrete_fields
        if field.is_relation and field.related_model is FamilyTreeRecord
    }
    row_count_by_table["family_tree"] = (
        FamilyTreeRecord.objects.using(DATABASE).filter(id__in=tree_ids).count()
    )
    return {table: row_count for table, row_count in row_count_by_table.items() if row_count}
