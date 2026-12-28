from datetime import datetime
from typing import Any

import pytest
from rest_framework.test import APIClient

from tests.api.builders import (
    calendar,
    create_person,
    error_code,
    error_message,
    exact,
    profile_payload,
    put_photo,
    random_jpeg,
)

PHOTO_BYTES = 1024
DARWIN: dict[str, Any] = {
    "given_names": "Charles Robert",
    "surname": "Darwin",
    "sex": "male",
    "birth": {"date": exact(1809, 2, 12), "place": "The Mount, Shrewsbury"},
    "death": {"date": exact(1882, 4, 19), "place": "Down House, Downe"},
    "biography": "Naturalist.\n\nAuthor of On the Origin of Species.",
}


def test_creates_and_reads_a_person(member: APIClient, member_tree_id: int) -> None:
    created = create_person(member, member_tree_id, DARWIN)
    expected = DARWIN | {
        "id": created["id"],
        "has_photo": False,
        "parents": [],
        "children": [],
        "partnerships": [],
        "updated_at": created["updated_at"],
    }
    assert created == expected
    assert member.get(f"/api/trees/{member_tree_id}/people/{created['id']}/").json() == expected


@pytest.mark.parametrize(
    "genealogical_date",
    [
        exact(1809),
        exact(1809, 2),
        {"qualifier": "about", "value": calendar(1765), "until": None},
        {"qualifier": "calculated", "value": calendar(1765), "until": None},
        {"qualifier": "estimated", "value": calendar(1765), "until": None},
        {"qualifier": "before", "value": calendar(1790, 3), "until": None},
        {"qualifier": "after", "value": calendar(1790), "until": None},
        {"qualifier": "between", "value": calendar(1760), "until": calendar(1762, 5, 2)},
    ],
)
def test_keeps_genealogical_dates_exactly(
    member: APIClient, member_tree_id: int, genealogical_date: dict[str, Any]
) -> None:
    payload = DARWIN | {"birth": {"date": genealogical_date, "place": ""}, "death": None}
    assert create_person(member, member_tree_id, payload)["birth"]["date"] == genealogical_date


def test_a_calendar_date_stays_the_same_day(member: APIClient, member_tree_id: int) -> None:
    payload = DARWIN | {"birth": {"date": exact(1990, 5, 5), "place": ""}, "death": None}
    person_id = create_person(member, member_tree_id, payload)["id"]
    assert member.get(f"/api/trees/{member_tree_id}/people/{person_id}/").json()["birth"]["date"] == exact(
        1990, 5, 5
    )


def test_searches_and_pages_alphabetically(member: APIClient, member_tree_id: int) -> None:
    for given_names, surname in [("Emma", "Wedgwood"), ("Charles", "Darwin"), ("Erasmus", "Darwin")]:
        create_person(member, member_tree_id, profile_payload(given_names, surname))
    first_page = member.get(f"/api/trees/{member_tree_id}/people/", {"search": "darwin", "limit": "1"}).json()
    second_page = member.get(
        f"/api/trees/{member_tree_id}/people/", {"search": "darwin", "limit": "1", "offset": "1"}
    ).json()
    assert (first_page["count"], first_page["next_offset"], second_page["next_offset"]) == (2, 1, None)
    names = [page["results"][0]["given_names"] for page in (first_page, second_page)]
    assert names == ["Charles", "Erasmus"]


def test_search_matches_every_word(member: APIClient, member_tree_id: int) -> None:
    create_person(member, member_tree_id, profile_payload("Charles Robert", "Darwin"))
    create_person(member, member_tree_id, profile_payload("Charles", "Langton"))
    results = member.get(f"/api/trees/{member_tree_id}/people/", {"search": "charles dar"}).json()["results"]
    assert [person["surname"] for person in results] == ["Darwin"]


def test_updates_a_person(member: APIClient, member_tree_id: int) -> None:
    created = create_person(member, member_tree_id, DARWIN)
    person_id = created["id"]
    changed = DARWIN | {
        "given_names": "Charles",
        "death": None,
        "biography": "",
        "updated_at": created["updated_at"],
    }
    response = member.put(f"/api/trees/{member_tree_id}/people/{person_id}/", changed, format="json")
    assert (response.status_code, response.json()["given_names"], response.json()["death"]) == (
        200,
        "Charles",
        None,
    )


def test_deletes_a_person(member: APIClient, member_tree_id: int) -> None:
    person_id = create_person(member, member_tree_id, DARWIN)["id"]
    assert member.delete(f"/api/trees/{member_tree_id}/people/{person_id}/").status_code == 204
    response = member.get(f"/api/trees/{member_tree_id}/people/{person_id}/")
    assert (response.status_code, error_code(response)) == (404, "person.not_found")


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"given_names": "", "surname": " "}, "given_names"),
        ({"birth": {"date": exact(1809, 2, 30), "place": ""}}, "birth.date.value.non_field_errors"),
        ({"birth": {"date": {"qualifier": "between", "value": calendar(1760), "until": None}}}, "birth.date"),
        ({"sex": "robot"}, "sex"),
        ({"surname": "D" * 121}, "surname"),
    ],
)
def test_points_validation_errors_at_fields(
    member: APIClient, member_tree_id: int, changes: dict[str, Any], field: str
) -> None:
    response = member.post(f"/api/trees/{member_tree_id}/people/", DARWIN | changes, format="json")
    assert (response.status_code, error_code(response)) == (400, "validation.invalid")
    assert any(key.startswith(field) for key in response.json()["error"]["fields"]), response.json()


def test_rejects_a_death_before_birth(member: APIClient, member_tree_id: int) -> None:
    payload = DARWIN | {"death": {"date": exact(1800), "place": ""}}
    response = member.post(f"/api/trees/{member_tree_id}/people/", payload, format="json")
    assert (response.status_code, error_code(response)) == (400, "profile.death_before_birth")


def test_people_are_private_to_their_owner(
    member: APIClient, member_tree_id: int, other_member: APIClient, other_member_tree_id: int
) -> None:
    created = create_person(member, member_tree_id, DARWIN)
    person_id = created["id"]
    change = DARWIN | {"updated_at": created["updated_at"]}
    assert other_member.get(f"/api/trees/{other_member_tree_id}/people/{person_id}/").status_code == 404
    assert (
        other_member.put(
            f"/api/trees/{other_member_tree_id}/people/{person_id}/", change, format="json"
        ).status_code
        == 404
    )
    assert other_member.delete(f"/api/trees/{other_member_tree_id}/people/{person_id}/").status_code == 404
    assert other_member.get(f"/api/trees/{other_member_tree_id}/people/").json()["count"] == 0
    assert member.get(f"/api/trees/{member_tree_id}/people/{person_id}/").status_code == 200


@pytest.mark.parametrize("query", [{"limit": 101}, {"limit": 0}, {"offset": -1}, {"search": "x" * 101}])
def test_rejects_unbounded_listing(member: APIClient, member_tree_id: int, query: dict[str, Any]) -> None:
    assert member.get(f"/api/trees/{member_tree_id}/people/", query).status_code == 400


def test_a_save_from_the_version_the_answer_gave_passes(member: APIClient, member_tree_id: int) -> None:
    person_id = create_person(member, member_tree_id, DARWIN)["id"]
    read = member.get(f"/api/trees/{member_tree_id}/people/{person_id}/").json()
    change = DARWIN | {"given_names": "Charles", "updated_at": read["updated_at"]}
    response = member.put(f"/api/trees/{member_tree_id}/people/{person_id}/", change, format="json")
    assert (response.status_code, response.json()["given_names"]) == (200, "Charles")
    assert datetime.fromisoformat(response.json()["updated_at"]) > datetime.fromisoformat(read["updated_at"])


def test_of_two_saves_from_the_same_version_only_the_first_is_written(
    member: APIClient, member_tree_id: int
) -> None:
    created = create_person(member, member_tree_id, DARWIN)
    path = f"/api/trees/{member_tree_id}/people/{created['id']}/"
    first = member.put(
        path, DARWIN | {"given_names": "First", "updated_at": created["updated_at"]}, format="json"
    )
    second = member.put(
        path, DARWIN | {"given_names": "Second", "updated_at": created["updated_at"]}, format="json"
    )
    assert (first.status_code, second.status_code, error_code(second), error_message(second)) == (
        200,
        409,
        "person.changed_meanwhile",
        "Someone changed this person while you were editing; reload to see the change.",
    )
    assert member.get(path).json()["given_names"] == "First"


def test_a_save_after_a_photo_change_still_passes(member: APIClient, member_tree_id: int) -> None:
    created = create_person(member, member_tree_id, DARWIN)
    assert put_photo(member, member_tree_id, created["id"], random_jpeg(PHOTO_BYTES)) == 204
    change = DARWIN | {"given_names": "Charles", "updated_at": created["updated_at"]}
    response = member.put(f"/api/trees/{member_tree_id}/people/{created['id']}/", change, format="json")
    assert (response.status_code, response.json()["has_photo"]) == (200, True)
