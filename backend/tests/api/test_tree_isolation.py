from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest
from rest_framework.test import APIClient

from tests.api.builders import (
    add_partnership,
    add_person,
    error_code,
    gedcom_of,
    guest,
    link_parent,
    make_invitation,
    marriage_terms,
    member_id_of,
    member_with_a_family_tree,
    profile_payload,
    put_photo,
    random_jpeg,
    updated_at_of,
    upload,
)
from tests.conftest import ClientFactory, tree_id_of_guest

PHOTO_BYTES = 1024
SMALL_FILE = gedcom_of(["0 @I1@ INDI", "1 NAME Intruder /Caller/"])


@dataclass(frozen=True, slots=True, kw_only=True)
class OwnedTree:
    tree_id: int
    person_id: int
    person_updated_at: str
    relative_id: int
    link_id: int
    partnership_id: int
    member_id: int
    invitation_id: int


@dataclass(frozen=True, slots=True, kw_only=True)
class TreeOperation:
    method: str
    path: str


@dataclass(frozen=True, slots=True, kw_only=True)
class TreeRoute:
    operation: TreeOperation
    send: Callable[[APIClient, str, OwnedTree], Any]


EVERY_TREE_ROUTE: dict[str, TreeRoute] = {
    "the overview": TreeRoute(
        operation=TreeOperation(method="GET", path="/api/trees/{tree_id}/"),
        send=lambda client, address, _owned: client.get(address),
    ),
    "rename the tree": TreeRoute(
        operation=TreeOperation(method="PUT", path="/api/trees/{tree_id}/"),
        send=lambda client, address, _owned: client.put(address, {"name": "Intruders"}, format="json"),
    ),
    "delete the tree": TreeRoute(
        operation=TreeOperation(method="DELETE", path="/api/trees/{tree_id}/"),
        send=lambda client, address, _owned: client.delete(address),
    ),
    "choose the home person": TreeRoute(
        operation=TreeOperation(method="PUT", path="/api/trees/{tree_id}/home-person/"),
        send=lambda client, address, owned: client.put(
            address, {"person_id": owned.person_id}, format="json"
        ),
    ),
    "the whole tree": TreeRoute(
        operation=TreeOperation(method="GET", path="/api/trees/{tree_id}/graph/"),
        send=lambda client, address, _owned: client.get(address),
    ),
    "search people": TreeRoute(
        operation=TreeOperation(method="GET", path="/api/trees/{tree_id}/people/"),
        send=lambda client, address, _owned: client.get(address),
    ),
    "add a person": TreeRoute(
        operation=TreeOperation(method="POST", path="/api/trees/{tree_id}/people/"),
        send=lambda client, address, _owned: client.post(address, profile_payload("Intruder"), format="json"),
    ),
    "read a person": TreeRoute(
        operation=TreeOperation(method="GET", path="/api/trees/{tree_id}/people/{person_id}/"),
        send=lambda client, address, _owned: client.get(address),
    ),
    "change a person": TreeRoute(
        operation=TreeOperation(method="PUT", path="/api/trees/{tree_id}/people/{person_id}/"),
        send=lambda client, address, owned: client.put(
            address, profile_payload("Intruder") | {"updated_at": owned.person_updated_at}, format="json"
        ),
    ),
    "delete a person": TreeRoute(
        operation=TreeOperation(method="DELETE", path="/api/trees/{tree_id}/people/{person_id}/"),
        send=lambda client, address, _owned: client.delete(address),
    ),
    "a chart": TreeRoute(
        operation=TreeOperation(method="GET", path="/api/trees/{tree_id}/people/{person_id}/chart/"),
        send=lambda client, address, _owned: client.get(address),
    ),
    "a photo": TreeRoute(
        operation=TreeOperation(method="GET", path="/api/trees/{tree_id}/people/{person_id}/photo/"),
        send=lambda client, address, _owned: client.get(address),
    ),
    "replace a photo": TreeRoute(
        operation=TreeOperation(method="PUT", path="/api/trees/{tree_id}/people/{person_id}/photo/"),
        send=lambda client, address, _owned: client.put(
            address, random_jpeg(PHOTO_BYTES), content_type="image/jpeg"
        ),
    ),
    "remove a photo": TreeRoute(
        operation=TreeOperation(method="DELETE", path="/api/trees/{tree_id}/people/{person_id}/photo/"),
        send=lambda client, address, _owned: client.delete(address),
    ),
    "add a new parent": TreeRoute(
        operation=TreeOperation(method="POST", path="/api/trees/{tree_id}/people/{person_id}/parents/"),
        send=lambda client, address, _owned: client.post(
            address, {"person": profile_payload("Intruder"), "kind": "birth"}, format="json"
        ),
    ),
    "add a new child": TreeRoute(
        operation=TreeOperation(method="POST", path="/api/trees/{tree_id}/people/{person_id}/children/"),
        send=lambda client, address, _owned: client.post(
            address, {"person": profile_payload("Intruder"), "kind": "birth"}, format="json"
        ),
    ),
    "add a new spouse": TreeRoute(
        operation=TreeOperation(method="POST", path="/api/trees/{tree_id}/people/{person_id}/spouses/"),
        send=lambda client, address, _owned: client.post(
            address, {"person": profile_payload("Intruder"), "terms": marriage_terms()}, format="json"
        ),
    ),
    "parent candidates": TreeRoute(
        operation=TreeOperation(
            method="GET", path="/api/trees/{tree_id}/people/{person_id}/parent-candidates/"
        ),
        send=lambda client, address, _owned: client.get(address),
    ),
    "child candidates": TreeRoute(
        operation=TreeOperation(
            method="GET", path="/api/trees/{tree_id}/people/{person_id}/child-candidates/"
        ),
        send=lambda client, address, _owned: client.get(address),
    ),
    "partner candidates": TreeRoute(
        operation=TreeOperation(
            method="GET", path="/api/trees/{tree_id}/people/{person_id}/partner-candidates/"
        ),
        send=lambda client, address, _owned: client.get(address),
    ),
    "link a parent": TreeRoute(
        operation=TreeOperation(method="POST", path="/api/trees/{tree_id}/parent-links/"),
        send=lambda client, address, owned: client.post(
            address,
            {"parent_id": owned.relative_id, "child_id": owned.person_id, "kind": "adopted"},
            format="json",
        ),
    ),
    "change a link kind": TreeRoute(
        operation=TreeOperation(method="PUT", path="/api/trees/{tree_id}/parent-links/{link_id}/"),
        send=lambda client, address, _owned: client.put(address, {"kind": "foster"}, format="json"),
    ),
    "unlink a parent": TreeRoute(
        operation=TreeOperation(method="DELETE", path="/api/trees/{tree_id}/parent-links/{link_id}/"),
        send=lambda client, address, _owned: client.delete(address),
    ),
    "add a partnership": TreeRoute(
        operation=TreeOperation(method="POST", path="/api/trees/{tree_id}/partnerships/"),
        send=lambda client, address, owned: client.post(
            address,
            {
                "first_partner_id": owned.person_id,
                "second_partner_id": owned.relative_id,
                "terms": marriage_terms(),
            },
            format="json",
        ),
    ),
    "change partnership terms": TreeRoute(
        operation=TreeOperation(method="PUT", path="/api/trees/{tree_id}/partnerships/{partnership_id}/"),
        send=lambda client, address, _owned: client.put(
            address, {"terms": marriage_terms(1840)}, format="json"
        ),
    ),
    "remove a partnership": TreeRoute(
        operation=TreeOperation(method="DELETE", path="/api/trees/{tree_id}/partnerships/{partnership_id}/"),
        send=lambda client, address, _owned: client.delete(address),
    ),
    "preview a file": TreeRoute(
        operation=TreeOperation(method="POST", path="/api/trees/{tree_id}/gedcom/preview/"),
        send=lambda client, address, _owned: upload(client, address, SMALL_FILE),
    ),
    "import a file": TreeRoute(
        operation=TreeOperation(method="POST", path="/api/trees/{tree_id}/gedcom/import/"),
        send=lambda client, address, _owned: upload(client, address, SMALL_FILE),
    ),
    "export the tree": TreeRoute(
        operation=TreeOperation(method="GET", path="/api/trees/{tree_id}/gedcom/export/"),
        send=lambda client, address, _owned: client.get(address, {"format": "gedzip"}),
    ),
    "the members page": TreeRoute(
        operation=TreeOperation(method="GET", path="/api/trees/{tree_id}/members/"),
        send=lambda client, address, _owned: client.get(address),
    ),
    "remove a member": TreeRoute(
        operation=TreeOperation(method="DELETE", path="/api/trees/{tree_id}/members/{member_id}/"),
        send=lambda client, address, _owned: client.delete(address),
    ),
    "leave the tree": TreeRoute(
        operation=TreeOperation(method="DELETE", path="/api/trees/{tree_id}/membership/"),
        send=lambda client, address, _owned: client.delete(address),
    ),
    "hand the tree over": TreeRoute(
        operation=TreeOperation(method="POST", path="/api/trees/{tree_id}/membership/hand-over/"),
        send=lambda client, address, owned: client.post(
            address, {"member_id": owned.member_id}, format="json"
        ),
    ),
    "the links page": TreeRoute(
        operation=TreeOperation(method="GET", path="/api/trees/{tree_id}/invitations/"),
        send=lambda client, address, _owned: client.get(address),
    ),
    "invite a relative": TreeRoute(
        operation=TreeOperation(method="POST", path="/api/trees/{tree_id}/invitations/"),
        send=lambda client, address, _owned: client.post(address),
    ),
    "cancel a link": TreeRoute(
        operation=TreeOperation(method="DELETE", path="/api/trees/{tree_id}/invitations/{invitation_id}/"),
        send=lambda client, address, _owned: client.delete(address),
    ),
}
OUTSIDERS: dict[str, Callable[[ClientFactory], APIClient]] = {
    "a member of another tree": lambda client_for: member_with_a_family_tree(client_for, "member-two"),
    "a guest": lambda client_for: guest(client_for, "visit-1"),
}


@pytest.mark.parametrize("outsider", OUTSIDERS)
@pytest.mark.parametrize("route", EVERY_TREE_ROUTE)
def test_every_tree_route_answers_not_found_to_anyone_outside_the_tree(
    client_for: ClientFactory, member: APIClient, member_tree_id: int, route: str, outsider: str
) -> None:
    owned = owned_tree(member, member_tree_id)
    before = fingerprint_of(member, owned)
    tree_route = EVERY_TREE_ROUTE[route]
    response = tree_route.send(
        OUTSIDERS[outsider](client_for), address_of(tree_route.operation, owned), owned
    )
    assert (response.request["REQUEST_METHOD"], response.status_code, error_code(response)) == (
        tree_route.operation.method,
        404,
        "family_tree.not_found",
    )
    assert fingerprint_of(member, owned) == before


def test_the_isolation_cases_are_exactly_the_operations_the_schema_lists_under_a_tree(
    member: APIClient,
) -> None:
    response = member.get("/api/schema/", HTTP_ACCEPT="application/vnd.oai.openapi+json")
    assert {tree_route.operation for tree_route in EVERY_TREE_ROUTE.values()} == operations_under_a_tree(
        response.json()
    )


def test_a_member_reaches_no_sandbox(client_for: ClientFactory, member: APIClient) -> None:
    visitor = guest(client_for, "visit-1")
    response = member.get(f"/api/trees/{tree_id_of_guest(visitor)}/")
    assert (response.status_code, error_code(response)) == (404, "family_tree.not_found")


def owned_tree(member: APIClient, member_tree_id: int) -> OwnedTree:
    person_id = add_person(member, member_tree_id, "Owned")
    relative_id = add_person(member, member_tree_id, "Relative")
    link_id = link_parent(member, member_tree_id, relative_id, person_id)
    partnership_id = add_partnership(member, member_tree_id, person_id, relative_id)
    assert put_photo(member, member_tree_id, person_id, random_jpeg(PHOTO_BYTES)) == 204
    return OwnedTree(
        tree_id=member_tree_id,
        person_id=person_id,
        person_updated_at=updated_at_of(member, member_tree_id, person_id),
        relative_id=relative_id,
        link_id=link_id,
        partnership_id=partnership_id,
        member_id=member_id_of(member, member_tree_id),
        invitation_id=make_invitation(member, member_tree_id)["id"],
    )


def fingerprint_of(member: APIClient, owned: OwnedTree) -> tuple[Any, ...]:
    tree = f"/api/trees/{owned.tree_id}/"
    return (
        member.get(tree).json(),
        member.get(f"{tree}graph/").json(),
        member.get(f"{tree}people/{owned.person_id}/").json(),
        member.get(f"{tree}people/{owned.person_id}/photo/").content,
        member.get(f"{tree}members/").json(),
        member.get(f"{tree}invitations/").json(),
    )


def address_of(operation: TreeOperation, owned: OwnedTree) -> str:
    return operation.path.format(
        tree_id=owned.tree_id,
        person_id=owned.person_id,
        link_id=owned.link_id,
        partnership_id=owned.partnership_id,
        member_id=owned.member_id,
        invitation_id=owned.invitation_id,
    )


def operations_under_a_tree(schema: dict[str, Any]) -> set[TreeOperation]:
    return {
        TreeOperation(method=method.upper(), path=path)
        for path, operation_by_method in schema["paths"].items()
        if path.startswith("/api/trees/{tree_id}/")
        for method in operation_by_method
    }
