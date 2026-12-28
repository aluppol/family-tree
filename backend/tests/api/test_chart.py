from itertools import pairwise
from typing import Any

from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from tests.api.builders import add_partnership, add_person, error_code, link_parent

ANCESTRY = [
    ("grandfather", 1700),
    ("grandmother", 1702),
    ("father", 1730),
    ("mother", 1732),
    ("focus", 1760),
    ("partner", 1761),
    ("in_law", 1735),
]
LINEAGE = [("grandfather", "father"), ("grandmother", "father"), ("father", "focus"), ("mother", "focus")]


def build_family(client: APIClient, tree_id: int, width: int) -> dict[str, int]:
    people = {name: add_person(client, tree_id, name, born) for name, born in ANCESTRY}
    for parent_name, child_name in LINEAGE:
        link_parent(client, tree_id, people[parent_name], people[child_name])
    link_parent(client, tree_id, people["in_law"], people["partner"])
    add_partnership(client, tree_id, people["focus"], people["partner"])
    add_partnership(client, tree_id, people["father"], people["mother"])
    for index in range(width):
        add_descendants(client, tree_id, people, index)
    return people


def add_descendants(client: APIClient, tree_id: int, people: dict[str, int], index: int) -> None:
    child_id = add_person(client, tree_id, f"child {index}", 1790 + index)
    link_parent(client, tree_id, people["focus"], child_id)
    link_parent(client, tree_id, people["partner"], child_id)
    link_parent(
        client,
        tree_id,
        child_id,
        add_person(client, tree_id, f"grandchild {index}", 1820 + index),
    )


def chart(
    client: APIClient, tree_id: int, person_id: int, query: dict[str, Any] | None = None
) -> dict[str, Any]:
    response = client.get(f"/api/trees/{tree_id}/people/{person_id}/chart/", query or {})
    assert response.status_code == 200, response.content
    body: dict[str, Any] = response.json()
    return body


def build_line(client: APIClient, tree_id: int, generations: int) -> list[int]:
    line = [
        add_person(client, tree_id, f"generation {number}", 1500 + 25 * number)
        for number in range(generations)
    ]
    for parent_id, child_id in pairwise(line):
        link_parent(client, tree_id, parent_id, child_id)
    return line


def given_names_in(body: dict[str, Any]) -> set[str]:
    return {person["given_names"] for person in body["people"]}


def test_the_chart_holds_ancestors_descendants_and_partners(member: APIClient, member_tree_id: int) -> None:
    people = build_family(member, member_tree_id, width=2)
    body = chart(member, member_tree_id, people["focus"])
    expected = {"grandfather", "grandmother", "father", "mother", "focus", "partner"}
    expected |= {"child 0", "child 1", "grandchild 0", "grandchild 1"}
    assert (body["focus_id"], given_names_in(body)) == (people["focus"], expected)
    assert len(body["partnerships"]) == 2
    assert len(body["parent_links"]) == 4 + 2 * 3


def test_the_chart_reaches_every_generation(member: APIClient, member_tree_id: int) -> None:
    line = build_line(member, member_tree_id, generations=12)
    everyone = {f"generation {number}" for number in range(12)}
    from_the_top, from_the_bottom = (
        chart(member, member_tree_id, line[0]),
        chart(member, member_tree_id, line[-1]),
    )
    assert (given_names_in(from_the_top), given_names_in(from_the_bottom)) == (everyone, everyone)
    assert (len(from_the_top["parent_links"]), len(from_the_bottom["parent_links"])) == (11, 11)


def test_the_chart_ignores_the_old_generation_parameters(member: APIClient, member_tree_id: int) -> None:
    people = build_family(member, member_tree_id, width=1)
    limited = chart(member, member_tree_id, people["focus"], {"ancestors": 1, "descendants": 1})
    assert given_names_in(limited) == given_names_in(chart(member, member_tree_id, people["focus"]))


def test_the_chart_takes_a_fixed_number_of_queries(member: APIClient, member_tree_id: int) -> None:
    small, large = (
        build_family(member, member_tree_id, width=1),
        build_family(member, member_tree_id, width=12),
    )
    with CaptureQueriesContext(connection) as small_queries:
        chart(member, member_tree_id, small["focus"])
    with CaptureQueriesContext(connection) as large_queries:
        chart(member, member_tree_id, large["focus"])
    assert len(small_queries) == len(large_queries)


def test_the_chart_of_a_missing_person_is_not_found(member: APIClient, member_tree_id: int) -> None:
    response = member.get(f"/api/trees/{member_tree_id}/people/999999/chart/")
    assert (response.status_code, error_code(response)) == (404, "person.not_found")
