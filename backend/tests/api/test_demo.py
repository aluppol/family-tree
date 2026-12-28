from io import StringIO

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from tests.api.builders import add_person, error_code, guest, rows_left_of_trees
from tests.conftest import ClientFactory, tree_id_of_guest

DEMO_PEOPLE = 114


def test_a_guest_gets_a_sandbox_named_rulers_of_russia_with_the_demo_family(
    client_for: ClientFactory,
) -> None:
    visitor = guest(client_for, "visit-1")
    sandbox_tree_id = tree_id_of_guest(visitor)
    family_tree_overview = visitor.get(f"/api/trees/{sandbox_tree_id}/").json()
    home = visitor.get(
        f"/api/trees/{sandbox_tree_id}/people/{family_tree_overview['home_person_id']}/"
    ).json()
    overview_facts = (
        family_tree_overview["id"],
        family_tree_overview["name"],
        family_tree_overview["is_sandbox"],
        family_tree_overview["people_count"],
    )
    assert overview_facts == (sandbox_tree_id, "Rulers of Russia", True, DEMO_PEOPLE)
    home_facts = (home["given_names"], home["surname"], len(home["children"]))
    assert home_facts == ("Nicholas Alexandrovich", "Romanov", 5)
    assert visitor.get("/api/me/").json()["is_guest"] is True


def test_every_guest_session_has_its_own_sandbox(client_for: ClientFactory) -> None:
    first, second = guest(client_for, "visit-1"), guest(client_for, "visit-2")
    first_tree_id, second_tree_id = tree_id_of_guest(first), tree_id_of_guest(second)
    add_person(first, first_tree_id, "Visitor's addition")
    counts = [
        client.get(f"/api/trees/{tree_id}/").json()["people_count"]
        for client, tree_id in ((first, first_tree_id), (second, second_tree_id))
    ]
    assert counts == [DEMO_PEOPLE + 1, DEMO_PEOPLE]
    assert first.get(f"/api/trees/{second_tree_id}/").status_code == 404


def test_old_sandboxes_make_room_for_new_guests(
    client_for: ClientFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("family_tree.domain.services.demo.MAX_SANDBOXES", 2)
    oldest_tree_id = tree_id_of_guest(guest(client_for, "visit-1"))
    for session in ("visit-2", "visit-3"):
        guest(client_for, session).get("/api/me/")
    rows_left_after_eviction = rows_left_of_trees([oldest_tree_id])
    output = StringIO()
    call_command("demo_reset", stdout=output)
    assert (rows_left_after_eviction, output.getvalue().strip()) == ({}, "Removed 2 guest sandbox(es).")


def test_demo_reset_keeps_member_trees(
    client_for: ClientFactory, member: APIClient, member_tree_id: int
) -> None:
    add_person(member, member_tree_id, "Kept")
    guest(client_for, "visit-1").get("/api/me/")
    call_command("demo_reset", stdout=StringIO())
    assert member.get(f"/api/trees/{member_tree_id}/").json()["people_count"] == 1


def test_a_guest_after_reset_gets_a_fresh_copy_under_a_new_tree_id(client_for: ClientFactory) -> None:
    visitor = guest(client_for, "visit-1")
    reset_tree_id = tree_id_of_guest(visitor)
    add_person(visitor, reset_tree_id, "Scribble")
    call_command("demo_reset", stdout=StringIO())
    fresh_tree_id = tree_id_of_guest(visitor)
    assert visitor.get(f"/api/trees/{fresh_tree_id}/").json()["people_count"] == DEMO_PEOPLE
    old_overview = visitor.get(f"/api/trees/{reset_tree_id}/")
    assert (fresh_tree_id != reset_tree_id, old_overview.status_code, error_code(old_overview)) == (
        True,
        404,
        "family_tree.not_found",
    )
    assert rows_left_of_trees([reset_tree_id]) == {}
