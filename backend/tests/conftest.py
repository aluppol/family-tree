from collections.abc import Callable

import pytest
from rest_framework.test import APIClient

from tests.identity import access_token

type ClientFactory = Callable[..., APIClient]

DATABASE = "default"


@pytest.fixture
def client_for(db: None) -> ClientFactory:
    def build(subject: str, roles: tuple[str, ...] = ("USER",), session_id: str | None = None) -> APIClient:
        client = APIClient()
        client.credentials(HTTP_X_FORWARDED_ACCESS_TOKEN=access_token(subject, roles, session_id))
        return client

    return build


@pytest.fixture
def member(client_for: ClientFactory) -> APIClient:
    return client_for("member-one")


@pytest.fixture
def other_member(client_for: ClientFactory) -> APIClient:
    return client_for("member-two")


@pytest.fixture
def administrator(client_for: ClientFactory) -> APIClient:
    return client_for("administrator-one", roles=("USER", "ADMIN"))


@pytest.fixture
def anonymous(db: None) -> APIClient:
    return APIClient()


@pytest.fixture
def member_tree_id(member: APIClient) -> int:
    return start_family_tree(member, "Family tree")


@pytest.fixture
def other_member_tree_id(other_member: APIClient) -> int:
    return start_family_tree(other_member, "Second family tree")


@pytest.fixture
def administrator_tree_id(administrator: APIClient) -> int:
    return start_family_tree(administrator, "Administered family tree")


def start_family_tree(client: APIClient, name: str) -> int:
    response = client.post("/api/trees/", {"name": name}, format="json")
    assert response.status_code == 201, response.content
    tree_id: int = response.json()["id"]
    return tree_id


def tree_id_of_guest(client: APIClient) -> int:
    response = client.get("/api/trees/")
    assert response.status_code == 200, response.content
    tree_id: int = response.json()["results"][0]["id"]
    return tree_id
