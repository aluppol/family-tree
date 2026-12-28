from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from family_tree.adapters.persistence.models import TreeMembershipRecord
from family_tree.dependencies import container
from family_tree.domain.enums import Role
from family_tree.domain.errors import TreeLimitReached
from family_tree.domain.family_trees import FamilyTreeName, Principal
from tests.api.builders import (
    add_partnership,
    add_person,
    error_code,
    error_message,
    guest,
    join_tree,
    link_parent,
    make_invitation,
    member_without_a_name,
    put_photo,
    random_jpeg,
    refusal_of,
    rows_left_of_trees,
)
from tests.concurrency import STILL_WAITING_SECONDS, WAIT_SECONDS, held_open, run_and_close
from tests.conftest import ClientFactory, start_family_tree, tree_id_of_guest

DEMO_PEOPLE = 114
MEMBER_UPLOAD_BYTES = 20 * 1024 * 1024
NAME_INVALID = "A family tree's name has 1 to 80 characters."
MEMBERS_ONLY = {
    "code": "family_tree.members_only",
    "message": "Sharing and more family trees need your own account.",
}
START_LIMIT_REACHED = {
    "code": "family_tree.start_limit_reached",
    "message": "Leave one family tree to start a new one.",
}
HAS_OTHER_MEMBERS = "Other members are in this family tree; remove them before you delete it."
NOT_FOUND = "This family tree does not exist, or you are not one of its members."
STARTER = Principal(
    subject="busy-starter",
    session_id="busy-starter-session",
    username="busy.starter",
    display_name="Busy Starter",
    full_name="Bea Starter",
    roles=frozenset({Role.USER}),
)
KEPT_NAMES = [
    pytest.param("Семья Лены", "Семья Лены", id="a name in Cyrillic"),
    pytest.param("x" * 80, "x" * 80, id="80 characters"),
    pytest.param("  Семья Лены  ", "Семья Лены", id="spaces around it"),
]
REFUSED_NAMES = [
    pytest.param("", id="empty"),
    pytest.param("   ", id="only spaces"),
    pytest.param("x" * 81, id="81 characters"),
]
NAME_ROUTES: dict[str, Callable[[APIClient, int, str], Any]] = {
    "start": lambda client, _tree_id, name: client.post("/api/trees/", {"name": name}, format="json"),
    "rename": lambda client, tree_id, name: client.put(
        f"/api/trees/{tree_id}/", {"name": name}, format="json"
    ),
}
SUCCESS_STATUS_BY_NAME_ROUTE = {"start": 201, "rename": 200}


def test_the_viewer_is_the_signed_in_person(member: APIClient) -> None:
    assert member.get("/api/me/").json() == {
        "username": "member-one.login",
        "display_name": "Member-One Tester",
        "is_guest": False,
    }


def test_a_member_without_a_family_tree_gets_an_empty_page_and_may_start_one(member: APIClient) -> None:
    assert member.get("/api/trees/").json() == {
        "count": 0,
        "next_offset": None,
        "results": [],
        "last_opened_tree_id": None,
        "start_refusal": None,
    }


def test_a_started_family_tree_opens_empty_with_its_starter_as_its_only_member(member: APIClient) -> None:
    response = member.post("/api/trees/", {"name": "Семья Лены"}, format="json")
    tree_id = response.json()["id"]
    assert (response.status_code, response.json()) == (
        201,
        {
            "id": tree_id,
            "name": "Семья Лены",
            "home_person_id": None,
            "people_count": 0,
            "is_sandbox": False,
            "largest_upload_bytes": MEMBER_UPLOAD_BYTES,
        },
    )
    assert member.get("/api/trees/").json()["results"] == [
        {
            "id": tree_id,
            "name": "Семья Лены",
            "is_sandbox": False,
            "people_count": 0,
            "member_full_names": ["Member-One Tester"],
            "member_count": 1,
        }
    ]


def test_a_guest_may_not_start_a_family_tree(client_for: ClientFactory) -> None:
    visitor = guest(client_for, "visit-1")
    response = visitor.post("/api/trees/", {"name": "Семья Лены"}, format="json")
    assert (response.status_code, error_code(response)) == (403, MEMBERS_ONLY["code"])
    assert visitor.get("/api/trees/").json()["count"] == 1


@pytest.mark.parametrize(
    ("roles", "started", "joined", "status", "refusal"),
    [
        pytest.param(("USER",), 4, 0, 201, None, id="a member in 4 family trees"),
        pytest.param(("USER",), 5, 0, 400, START_LIMIT_REACHED, id="a member in 5 family trees"),
        pytest.param(("USER",), 3, 2, 400, START_LIMIT_REACHED, id="3 started and 2 joined count as 5"),
        pytest.param(("USER", "ADMIN"), 5, 0, 201, None, id="an administrator in 5 family trees"),
        pytest.param(("guest",), 0, 0, 403, MEMBERS_ONLY, id="a guest"),
    ],
)
def test_the_start_refusal_on_the_page_is_what_a_start_answers(
    client_for: ClientFactory,
    roles: tuple[str, ...],
    started: int,
    joined: int,
    status: int,
    refusal: dict[str, str] | None,
) -> None:
    starter, inviter = client_for("starter", roles=roles, session_id="starter-session"), client_for("inviter")
    for number in range(started):
        start_family_tree(starter, f"Started tree {number}")
    for number in range(joined):
        join_tree(inviter, starter, start_family_tree(inviter, f"Joined tree {number}"))
    page = starter.get("/api/trees/").json()
    answer = starter.post("/api/trees/", {"name": "One more"}, format="json")
    assert (page["start_refusal"], answer.status_code, refusal_of(answer)) == (refusal, status, refusal)


@pytest.mark.django_db(transaction=True)
def test_of_two_starts_at_once_by_a_member_in_four_family_trees_only_one_passes() -> None:
    memberships = container().memberships
    for number in range(1, 5):
        memberships.start_family_tree(STARTER, FamilyTreeName(f"Tree {number}"))
    with ThreadPoolExecutor(max_workers=1) as requests:
        with held_open(lambda: memberships.start_family_tree(STARTER, FamilyTreeName("Fifth tree"))):
            second = requests.submit(
                run_and_close, lambda: memberships.start_family_tree(STARTER, FamilyTreeName("Sixth tree"))
            )
            assert not wait([second], timeout=STILL_WAITING_SECONDS).done
        with pytest.raises(TreeLimitReached):
            second.result(timeout=WAIT_SECONDS)
    assert TreeMembershipRecord.objects.filter(member__subject="busy-starter").count() == 5


def test_the_page_lists_the_family_trees_by_name_without_case_then_by_id(member: APIClient) -> None:
    for name in ("beta", "alpha", "Gamma", "Alpha"):
        start_family_tree(member, name)
    names = [card["name"] for card in member.get("/api/trees/").json()["results"]]
    assert names == ["alpha", "Alpha", "beta", "Gamma"]


def test_each_card_has_its_people_count_first_three_members_in_joined_order_and_member_count(
    client_for: ClientFactory, member: APIClient, member_tree_id: int
) -> None:
    add_person(member, member_tree_id, "Ann")
    add_person(member, member_tree_id, "Bob")
    second, third = client_for("member-two"), client_for("member-three")
    nameless = member_without_a_name("nameless")
    for client in (second, nameless, third):
        start_family_tree(client, "Their own family tree")
    for joiner in (third, nameless, second):
        join_tree(member, joiner, member_tree_id)
    card = member.get("/api/trees/").json()["results"][0]
    assert (card["people_count"], card["member_full_names"], card["member_count"]) == (
        2,
        ["Member-One Tester", "Member-Three Tester", None],
        4,
    )


def test_offset_and_limit_cut_the_page_and_count_is_the_members_tree_count(member: APIClient) -> None:
    tree_ids = [start_family_tree(member, name) for name in ("A tree", "B tree", "C tree")]
    pages = [member.get("/api/trees/", {"offset": offset, "limit": 1}).json() for offset in range(3)]
    assert [
        (page["count"], page["next_offset"], [card["id"] for card in page["results"]]) for page in pages
    ] == [
        (3, 1, [tree_ids[0]]),
        (3, 2, [tree_ids[1]]),
        (3, None, [tree_ids[2]]),
    ]


@pytest.mark.parametrize(
    "query", [{"offset": -1}, {"offset": 1_000_001}, {"limit": 0}, {"limit": 101}], ids=str
)
def test_a_page_query_out_of_bounds_is_refused(member: APIClient, query: dict[str, int]) -> None:
    response = member.get("/api/trees/", query)
    assert (response.status_code, error_code(response)) == (400, "validation.invalid")


def test_a_guests_page_holds_their_sandbox_alone_as_the_last_opened_and_refuses_a_start(
    client_for: ClientFactory,
) -> None:
    visitor = guest(client_for, "visit-1")
    sandbox_tree_id = tree_id_of_guest(visitor)
    assert visitor.get("/api/trees/").json() == {
        "count": 1,
        "next_offset": None,
        "results": [
            {
                "id": sandbox_tree_id,
                "name": "Rulers of Russia",
                "is_sandbox": True,
                "people_count": DEMO_PEOPLE,
                "member_full_names": [],
                "member_count": 0,
            }
        ],
        "last_opened_tree_id": sandbox_tree_id,
        "start_refusal": MEMBERS_ONLY,
    }


def test_the_page_takes_as_many_queries_for_one_family_tree_as_for_fifty_with_forty_members(
    client_for: ClientFactory, administrator: APIClient
) -> None:
    first_tree_id = start_family_tree(administrator, "First tree")
    with CaptureQueriesContext(connection) as one_tree_queries:
        administrator.get("/api/trees/")
    for number in range(49):
        start_family_tree(administrator, f"Tree {number}")
    for number in range(40):
        join_tree(administrator, client_for(f"relative-{number}"), first_tree_id)
    with CaptureQueriesContext(connection) as fifty_tree_queries:
        page = administrator.get("/api/trees/", {"limit": 100}).json()
    assert (page["count"], len(one_tree_queries)) == (50, len(fifty_tree_queries))


def test_opening_a_family_tree_makes_it_the_last_opened_and_the_latest_opening_wins(
    member: APIClient,
) -> None:
    first, second = start_family_tree(member, "First tree"), start_family_tree(member, "Second tree")
    last_opened = [member.get("/api/trees/").json()["last_opened_tree_id"]]
    for tree_id in (first, second, first):
        member.get(f"/api/trees/{tree_id}/")
        last_opened.append(member.get("/api/trees/").json()["last_opened_tree_id"])
    assert last_opened == [None, first, second, first]


def test_a_family_tree_the_caller_cannot_reach_answers_that_it_does_not_exist_for_them(
    member: APIClient, other_member_tree_id: int
) -> None:
    answers = [member.get(f"/api/trees/{tree_id}/") for tree_id in (other_member_tree_id, 999_999)]
    assert [(answer.status_code, error_code(answer), error_message(answer)) for answer in answers] == [
        (404, "family_tree.not_found", NOT_FOUND),
        (404, "family_tree.not_found", NOT_FOUND),
    ]


@pytest.mark.parametrize("route", NAME_ROUTES)
@pytest.mark.parametrize(("name", "kept_name"), KEPT_NAMES)
def test_a_family_tree_name_of_1_to_80_characters_is_kept_without_the_spaces_around_it(
    member: APIClient, member_tree_id: int, route: str, name: str, kept_name: str
) -> None:
    response = NAME_ROUTES[route](member, member_tree_id, name)
    assert (response.status_code, response.json()["name"]) == (SUCCESS_STATUS_BY_NAME_ROUTE[route], kept_name)


@pytest.mark.parametrize("route", NAME_ROUTES)
@pytest.mark.parametrize("name", REFUSED_NAMES)
def test_a_blank_or_too_long_family_tree_name_is_refused(
    member: APIClient, member_tree_id: int, route: str, name: str
) -> None:
    response = NAME_ROUTES[route](member, member_tree_id, name)
    assert (response.status_code, error_code(response), response.json()["error"]["fields"]) == (
        400,
        "family_tree.name_invalid",
        {"name": [NAME_INVALID]},
    )


def test_a_rename_without_a_name_is_refused(member: APIClient, member_tree_id: int) -> None:
    response = member.put(f"/api/trees/{member_tree_id}/", {}, format="json")
    assert (response.status_code, error_code(response)) == (400, "validation.invalid")


def test_every_member_may_rename_the_family_tree_and_everyone_sees_the_new_name(
    client_for: ClientFactory, member: APIClient, member_tree_id: int
) -> None:
    second = client_for("member-two")
    join_tree(member, second, member_tree_id)
    renamed = second.put(f"/api/trees/{member_tree_id}/", {"name": "Семья Лены"}, format="json")
    seen = [member.get(f"/api/trees/{member_tree_id}/").json()["name"], card_names(member)]
    assert (renamed.status_code, renamed.json()["name"], seen) == (
        200,
        "Семья Лены",
        ["Семья Лены", ["Семья Лены"]],
    )


def test_a_guest_renames_their_sandbox(client_for: ClientFactory) -> None:
    visitor = guest(client_for, "visit-1")
    sandbox_tree_id = tree_id_of_guest(visitor)
    renamed = visitor.put(f"/api/trees/{sandbox_tree_id}/", {"name": "My Romanovs"}, format="json")
    assert (renamed.status_code, card_names(visitor)) == (200, ["My Romanovs"])


def test_the_creator_alone_deletes_the_family_tree_with_everything_in_it(
    member: APIClient, member_tree_id: int
) -> None:
    first, second = add_person(member, member_tree_id, "Ann"), add_person(member, member_tree_id, "Bob")
    link_parent(member, member_tree_id, first, second)
    add_partnership(member, member_tree_id, first, second)
    assert put_photo(member, member_tree_id, first, random_jpeg(1024)) == 204
    member.put(f"/api/trees/{member_tree_id}/home-person/", {"person_id": first}, format="json")
    make_invitation(member, member_tree_id)
    response = member.delete(f"/api/trees/{member_tree_id}/")
    gone = member.get(f"/api/trees/{member_tree_id}/")
    assert (response.status_code, gone.status_code, card_names(member)) == (204, 404, [])
    assert rows_left_of_trees([member_tree_id]) == {}


def test_a_guest_may_not_delete_their_sandbox(client_for: ClientFactory) -> None:
    visitor = guest(client_for, "visit-1")
    sandbox_tree_id = tree_id_of_guest(visitor)
    response = visitor.delete(f"/api/trees/{sandbox_tree_id}/")
    assert (response.status_code, error_code(response)) == (403, MEMBERS_ONLY["code"])
    assert visitor.get(f"/api/trees/{sandbox_tree_id}/").json()["people_count"] == DEMO_PEOPLE


def test_a_family_tree_with_a_second_member_is_deleted_by_neither_of_them(
    client_for: ClientFactory, member: APIClient, member_tree_id: int
) -> None:
    second = client_for("member-two")
    add_person(member, member_tree_id, "Kept")
    join_tree(member, second, member_tree_id)
    answers = [client.delete(f"/api/trees/{member_tree_id}/") for client in (member, second)]
    assert [(answer.status_code, error_code(answer), error_message(answer)) for answer in answers] == [
        (400, "family_tree.has_other_members", HAS_OTHER_MEMBERS),
        (400, "family_tree.has_other_members", HAS_OTHER_MEMBERS),
    ]
    assert member.get(f"/api/trees/{member_tree_id}/").json()["people_count"] == 1


def test_a_member_left_alone_in_a_family_tree_they_did_not_start_may_not_delete_it(
    client_for: ClientFactory, member: APIClient, member_tree_id: int
) -> None:
    second = client_for("member-two")
    add_person(member, member_tree_id, "Kept")
    join_tree(member, second, member_tree_id)
    TreeMembershipRecord.objects.filter(tree_id=member_tree_id, member__subject="member-one").delete()
    response = second.delete(f"/api/trees/{member_tree_id}/")
    assert (response.status_code, error_code(response), error_message(response)) == (
        400,
        "family_tree.has_other_members",
        HAS_OTHER_MEMBERS,
    )
    assert second.get(f"/api/trees/{member_tree_id}/").json()["people_count"] == 1


def test_each_member_has_their_own_home_person(
    client_for: ClientFactory, member: APIClient, member_tree_id: int
) -> None:
    second = client_for("member-two")
    join_tree(member, second, member_tree_id)
    ann, bob = add_person(member, member_tree_id, "Ann"), add_person(member, member_tree_id, "Bob")
    member.put(f"/api/trees/{member_tree_id}/home-person/", {"person_id": ann}, format="json")
    second.put(f"/api/trees/{member_tree_id}/home-person/", {"person_id": bob}, format="json")
    home_person_ids = [
        client.get(f"/api/trees/{member_tree_id}/").json()["home_person_id"] for client in (member, second)
    ]
    assert home_person_ids == [ann, bob]


def test_the_home_person_can_be_chosen_and_cleared(member: APIClient, member_tree_id: int) -> None:
    person_id = add_person(member, member_tree_id, "Charles")
    chosen = member.put(
        f"/api/trees/{member_tree_id}/home-person/", {"person_id": person_id}, format="json"
    ).json()
    cleared = member.put(
        f"/api/trees/{member_tree_id}/home-person/", {"person_id": None}, format="json"
    ).json()
    assert (chosen["home_person_id"], chosen["people_count"], cleared["home_person_id"]) == (
        person_id,
        1,
        None,
    )


def test_the_home_person_must_be_in_the_tree(
    member: APIClient, member_tree_id: int, other_member: APIClient, other_member_tree_id: int
) -> None:
    theirs = add_person(other_member, other_member_tree_id, "Theirs")
    response = member.put(f"/api/trees/{member_tree_id}/home-person/", {"person_id": theirs}, format="json")
    assert (response.status_code, error_code(response)) == (404, "person.not_found")


def test_deleting_a_person_clears_every_home_person_that_pointed_at_them(
    client_for: ClientFactory, member: APIClient, member_tree_id: int
) -> None:
    second = client_for("member-two")
    join_tree(member, second, member_tree_id)
    person_id = add_person(member, member_tree_id, "Charles")
    for client in (member, second):
        client.put(f"/api/trees/{member_tree_id}/home-person/", {"person_id": person_id}, format="json")
    member.delete(f"/api/trees/{member_tree_id}/people/{person_id}/")
    home_person_ids = [
        client.get(f"/api/trees/{member_tree_id}/").json()["home_person_id"] for client in (member, second)
    ]
    assert home_person_ids == [None, None]


def card_names(client: APIClient) -> list[str]:
    return [card["name"] for card in client.get("/api/trees/").json()["results"]]
