from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from typing import Any

import pytest
from django.db import DatabaseError, connections, transaction
from rest_framework.test import APIClient

from family_tree.adapters.persistence.models import TreeInvitationRecord
from family_tree.adapters.persistence.people import DjangoPersonRepository
from family_tree.dependencies import container
from family_tree.domain.allowances import GUEST_ALLOWANCE
from family_tree.domain.enums import UsageMeasure
from family_tree.domain.family_trees import FamilyTree, FamilyTreeName
from family_tree.domain.identifiers import PersonId, TreeId
from tests.api.builders import (
    accept_invitation,
    add_person,
    error_code,
    error_message,
    join_tree,
    make_invitation,
    marriage_terms,
    member_id_of,
    open_sandbox,
    people_count,
    profile_payload,
    put_photo,
    random_jpeg,
    upload,
    visitors_gedcom,
)
from tests.concurrency import STILL_WAITING_SECONDS, WAIT_SECONDS, held_open, run_and_close
from tests.conftest import ClientFactory, start_family_tree

DATABASE = "default"
SMALL_PHOTO_BYTES = 1_000
SUCCESS_STATUSES = frozenset({200, 201, 204})
ROW_LOCK_PROBES = (
    "SELECT 1 FROM person WHERE tree_id = %s FOR UPDATE NOWAIT",
    "SELECT 1 FROM parent_link WHERE tree_id = %s FOR UPDATE NOWAIT",
    "SELECT 1 FROM partnership WHERE tree_id = %s FOR UPDATE NOWAIT",
    "SELECT 1 FROM person_photo WHERE tree_id = %s FOR UPDATE NOWAIT",
    "SELECT 1 FROM tree_membership WHERE tree_id = %s FOR UPDATE NOWAIT",
    "SELECT 1 FROM tree_invitation WHERE tree_id = %s FOR UPDATE NOWAIT",
    "SELECT 1 FROM guest_sandbox WHERE tree_id = %s FOR UPDATE NOWAIT",
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Sandbox:
    visitor: APIClient
    tree: FamilyTree
    first: int
    first_updated_at: str
    second: int
    link_id: int
    partnership_id: int


EVERY_CHANGE: dict[str, Callable[[Sandbox], Any]] = {
    "add a person": lambda sandbox: sandbox.visitor.post(
        f"/api/trees/{sandbox.tree.id}/people/", profile_payload("Someone"), format="json"
    ),
    "change a person": lambda sandbox: sandbox.visitor.put(
        f"/api/trees/{sandbox.tree.id}/people/{sandbox.first}/",
        profile_payload("Renamed") | {"updated_at": sandbox.first_updated_at},
        format="json",
    ),
    "delete a person": lambda sandbox: sandbox.visitor.delete(
        f"/api/trees/{sandbox.tree.id}/people/{sandbox.second}/"
    ),
    "link a parent": lambda sandbox: sandbox.visitor.post(
        f"/api/trees/{sandbox.tree.id}/parent-links/",
        {"parent_id": sandbox.first, "child_id": sandbox.second, "kind": "birth"},
        format="json",
    ),
    "change a link kind": lambda sandbox: sandbox.visitor.put(
        f"/api/trees/{sandbox.tree.id}/parent-links/{sandbox.link_id}/", {"kind": "adopted"}, format="json"
    ),
    "unlink a parent": lambda sandbox: sandbox.visitor.delete(
        f"/api/trees/{sandbox.tree.id}/parent-links/{sandbox.link_id}/"
    ),
    "add a partnership": lambda sandbox: sandbox.visitor.post(
        f"/api/trees/{sandbox.tree.id}/partnerships/",
        {"first_partner_id": sandbox.first, "second_partner_id": sandbox.second, "terms": marriage_terms()},
        format="json",
    ),
    "change partnership terms": lambda sandbox: sandbox.visitor.put(
        f"/api/trees/{sandbox.tree.id}/partnerships/{sandbox.partnership_id}/",
        {"terms": marriage_terms(1840)},
        format="json",
    ),
    "remove a partnership": lambda sandbox: sandbox.visitor.delete(
        f"/api/trees/{sandbox.tree.id}/partnerships/{sandbox.partnership_id}/"
    ),
    "add a new parent": lambda sandbox: sandbox.visitor.post(
        f"/api/trees/{sandbox.tree.id}/people/{sandbox.second}/parents/",
        {"person": profile_payload("Parent"), "kind": "birth"},
        format="json",
    ),
    "add a new child": lambda sandbox: sandbox.visitor.post(
        f"/api/trees/{sandbox.tree.id}/people/{sandbox.first}/children/",
        {"person": profile_payload("Child"), "kind": "birth"},
        format="json",
    ),
    "add a new spouse": lambda sandbox: sandbox.visitor.post(
        f"/api/trees/{sandbox.tree.id}/people/{sandbox.first}/spouses/",
        {"person": profile_payload("Spouse"), "terms": marriage_terms()},
        format="json",
    ),
    "replace a photo": lambda sandbox: sandbox.visitor.put(
        f"/api/trees/{sandbox.tree.id}/people/{sandbox.first}/photo/",
        random_jpeg(SMALL_PHOTO_BYTES),
        content_type="image/jpeg",
    ),
    "remove a photo": lambda sandbox: sandbox.visitor.delete(
        f"/api/trees/{sandbox.tree.id}/people/{sandbox.first}/photo/"
    ),
    "import a file": lambda sandbox: upload(
        sandbox.visitor, f"/api/trees/{sandbox.tree.id}/gedcom/import/", visitors_gedcom(1)
    ),
    "choose the home person": lambda sandbox: sandbox.visitor.put(
        f"/api/trees/{sandbox.tree.id}/home-person/", {"person_id": sandbox.first}, format="json"
    ),
    "rename the tree": lambda sandbox: sandbox.visitor.put(
        f"/api/trees/{sandbox.tree.id}/", {"name": "Renamed sandbox"}, format="json"
    ),
}


@dataclass(frozen=True, slots=True, kw_only=True)
class SharedTree:
    creator: APIClient
    second: APIClient
    newcomer: APIClient
    tree: FamilyTree
    second_member_id: int
    invitation_id: int
    token: str


MEMBER_TREE_CHANGES: dict[str, Callable[[APIClient, int, int], Any]] = {
    "delete the tree, the creator alone": lambda member, tree_id, _person_id: member.delete(
        f"/api/trees/{tree_id}/"
    ),
    "choose the home person on a member tree": lambda member, tree_id, person_id: member.put(
        f"/api/trees/{tree_id}/home-person/", {"person_id": person_id}, format="json"
    ),
}

SHARED_TREE_CHANGES: dict[str, Callable[[SharedTree], Any]] = {
    "invite a relative": lambda shared: shared.creator.post(f"/api/trees/{shared.tree.id}/invitations/"),
    "cancel a link": lambda shared: shared.creator.delete(
        f"/api/trees/{shared.tree.id}/invitations/{shared.invitation_id}/"
    ),
    "accept a link": lambda shared: accept_invitation(shared.newcomer, shared.token),
    "remove a member": lambda shared: shared.creator.delete(
        f"/api/trees/{shared.tree.id}/members/{shared.second_member_id}/"
    ),
    "leave the tree": lambda shared: shared.second.delete(f"/api/trees/{shared.tree.id}/membership/"),
    "hand the tree over": lambda shared: shared.creator.post(
        f"/api/trees/{shared.tree.id}/membership/hand-over/",
        {"member_id": shared.second_member_id},
        format="json",
    ),
}


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("change", EVERY_CHANGE)
def test_every_change_waits_for_a_change_already_in_progress(client_for: ClientFactory, change: str) -> None:
    sandbox = prepared_sandbox(client_for)
    with ThreadPoolExecutor(max_workers=1) as requests:
        with held_open(lambda: container().family_trees.lock(sandbox.tree)):
            pending = requests.submit(run_and_close, lambda: EVERY_CHANGE[change](sandbox))
            assert not wait([pending], timeout=STILL_WAITING_SECONDS).done
            assert rows_of_tree_are_free(sandbox.tree) is True
        assert pending.result(timeout=WAIT_SECONDS).status_code in SUCCESS_STATUSES


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("change", MEMBER_TREE_CHANGES)
def test_every_change_of_a_member_tree_waits_for_a_change_already_in_progress(
    client_for: ClientFactory, change: str
) -> None:
    member = client_for("busy-member")
    tree_id = start_family_tree(member, "Busy tree")
    person_id = add_person(member, tree_id, "First")
    tree = FamilyTree(id=TreeId(tree_id), name=FamilyTreeName("Busy tree"), is_sandbox=False)
    with ThreadPoolExecutor(max_workers=1) as requests:
        with held_open(lambda: container().family_trees.lock(tree)):
            pending = requests.submit(
                run_and_close, lambda: MEMBER_TREE_CHANGES[change](member, tree_id, person_id)
            )
            assert not wait([pending], timeout=STILL_WAITING_SECONDS).done
            assert rows_of_tree_are_free(tree) is True
        assert pending.result(timeout=WAIT_SECONDS).status_code in SUCCESS_STATUSES


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("change", SHARED_TREE_CHANGES)
def test_every_change_of_a_shared_tree_waits_for_a_change_already_in_progress(
    client_for: ClientFactory, change: str
) -> None:
    shared = prepared_shared_tree(client_for)
    with ThreadPoolExecutor(max_workers=1) as requests:
        with held_open(lambda: container().family_trees.lock(shared.tree)):
            pending = requests.submit(run_and_close, lambda: SHARED_TREE_CHANGES[change](shared))
            assert not wait([pending], timeout=STILL_WAITING_SECONDS).done
            assert rows_of_tree_are_free(shared.tree) is True
        assert pending.result(timeout=WAIT_SECONDS).status_code in SUCCESS_STATUSES


@pytest.mark.django_db(transaction=True)
def test_a_delete_that_waits_for_another_delete_of_the_same_tree_answers_that_it_does_not_exist(
    client_for: ClientFactory,
) -> None:
    member = client_for("busy-member")
    tree_id = start_family_tree(member, "Busy tree")
    with ThreadPoolExecutor(max_workers=1) as requests:
        with held_open(lambda: member.delete(f"/api/trees/{tree_id}/")):
            pending = requests.submit(run_and_close, lambda: member.delete(f"/api/trees/{tree_id}/"))
            assert not wait([pending], timeout=STILL_WAITING_SECONDS).done
        response = pending.result(timeout=WAIT_SECONDS)
    assert (response.status_code, error_code(response), error_message(response)) == (
        404,
        "family_tree.not_found",
        "This family tree does not exist, or you are not one of its members.",
    )


@pytest.mark.django_db(transaction=True)
def test_a_delete_that_waits_while_the_callers_membership_ends_answers_that_the_tree_does_not_exist(
    client_for: ClientFactory,
) -> None:
    member = client_for("busy-member")
    tree_id = start_family_tree(member, "Busy tree")
    second = client_for("second-member")
    join_tree(member, second, tree_id)
    second_member_id = member_id_of(second, tree_id)
    with ThreadPoolExecutor(max_workers=1) as requests:
        with held_open(lambda: member.delete(f"/api/trees/{tree_id}/members/{second_member_id}/")):
            pending = requests.submit(run_and_close, lambda: second.delete(f"/api/trees/{tree_id}/"))
            assert not wait([pending], timeout=STILL_WAITING_SECONDS).done
        response = pending.result(timeout=WAIT_SECONDS)
    assert (response.status_code, error_code(response), error_message(response)) == (
        404,
        "family_tree.not_found",
        "This family tree does not exist, or you are not one of its members.",
    )
    assert member.get(f"/api/trees/{tree_id}/").status_code == 200


@pytest.mark.django_db(transaction=True)
def test_an_invite_that_waits_while_the_inviters_membership_ends_answers_that_the_tree_does_not_exist(
    client_for: ClientFactory,
) -> None:
    shared = prepared_shared_tree(client_for)
    removal = f"/api/trees/{shared.tree.id}/members/{shared.second_member_id}/"
    with ThreadPoolExecutor(max_workers=1) as requests:
        with held_open(lambda: shared.creator.delete(removal)):
            pending = requests.submit(
                run_and_close, lambda: shared.second.post(f"/api/trees/{shared.tree.id}/invitations/")
            )
            assert not wait([pending], timeout=STILL_WAITING_SECONDS).done
        response = pending.result(timeout=WAIT_SECONDS)
    assert (response.status_code, error_code(response), error_message(response)) == (
        404,
        "family_tree.not_found",
        "This family tree does not exist, or you are not one of its members.",
    )
    assert TreeInvitationRecord.objects.filter(inviter_id=shared.second_member_id).exists() is False


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("held_change", "waiting_change"),
    [
        pytest.param("remove a member", "leave the tree", id="a leave held behind the caller's removal"),
        pytest.param(
            "hand the tree over", "hand the tree over", id="a second hand-over held behind the first"
        ),
        pytest.param(
            "hand the tree over", "remove a member", id="a removal held behind the caller's hand-over"
        ),
        pytest.param("hand the tree over", "cancel a link", id="a cancel held behind the caller's hand-over"),
    ],
)
def test_a_change_that_waits_while_the_callers_membership_ends_answers_that_the_tree_does_not_exist(
    client_for: ClientFactory, held_change: str, waiting_change: str
) -> None:
    shared = prepared_shared_tree(client_for)
    with ThreadPoolExecutor(max_workers=1) as requests:
        with held_open(lambda: SHARED_TREE_CHANGES[held_change](shared)):
            pending = requests.submit(run_and_close, lambda: SHARED_TREE_CHANGES[waiting_change](shared))
            assert not wait([pending], timeout=STILL_WAITING_SECONDS).done
        response = pending.result(timeout=WAIT_SECONDS)
    assert (response.status_code, error_code(response), error_message(response)) == (
        404,
        "family_tree.not_found",
        "This family tree does not exist, or you are not one of its members.",
    )


@pytest.mark.django_db(transaction=True)
def test_choosing_a_home_person_deleted_meanwhile_answers_not_found(client_for: ClientFactory) -> None:
    sandbox = prepared_sandbox(client_for)
    choice = {"person_id": sandbox.second}
    with ThreadPoolExecutor(max_workers=1) as requests:
        with held_open(lambda: delete_while_locked(sandbox.tree, sandbox.second)):
            pending = requests.submit(
                run_and_close,
                lambda: sandbox.visitor.put(
                    f"/api/trees/{sandbox.tree.id}/home-person/", choice, format="json"
                ),
            )
            assert not wait([pending], timeout=STILL_WAITING_SECONDS).done
        response = pending.result(timeout=WAIT_SECONDS)
    assert (response.status_code, error_code(response)) == (404, "person.not_found")


@pytest.mark.django_db(transaction=True)
def test_a_file_too_large_for_the_room_left_is_refused_without_waiting_for_the_tree(
    client_for: ClientFactory,
) -> None:
    visitor, tree = open_sandbox(client_for, "crowded")
    room = GUEST_ALLOWANCE.ceilings[UsageMeasure.PEOPLE] - people_count(visitor, tree.id)
    with (
        ThreadPoolExecutor(max_workers=1) as requests,
        held_open(lambda: container().family_trees.lock(tree)),
    ):
        pending = requests.submit(
            run_and_close,
            lambda: upload(visitor, f"/api/trees/{tree.id}/gedcom/import/", visitors_gedcom(room + 1)),
        )
        response = pending.result(timeout=WAIT_SECONDS / 2)
    assert (response.status_code, error_code(response)) == (400, "family_tree.limit_reached")


def prepared_sandbox(client_for: ClientFactory) -> Sandbox:
    visitor, tree = open_sandbox(client_for, "busy")
    first, second = add_person(visitor, tree.id, "First"), add_person(visitor, tree.id, "Second")
    assert put_photo(visitor, tree.id, first, random_jpeg(SMALL_PHOTO_BYTES)) == 204
    home_person_id = visitor.get(f"/api/trees/{tree.id}/").json()["home_person_id"]
    home = visitor.get(f"/api/trees/{tree.id}/people/{home_person_id}/").json()
    first_person = visitor.get(f"/api/trees/{tree.id}/people/{first}/").json()
    return Sandbox(
        visitor=visitor,
        tree=tree,
        first=first,
        first_updated_at=first_person["updated_at"],
        second=second,
        link_id=home["parents"][0]["link_id"],
        partnership_id=home["partnerships"][0]["partnership_id"],
    )


def rows_of_tree_are_free(tree: FamilyTree) -> bool:
    try:
        with transaction.atomic(using=DATABASE), connections[DATABASE].cursor() as cursor:
            for probe in ROW_LOCK_PROBES:
                cursor.execute(probe, [tree.id])
    except DatabaseError:
        return False
    return True


def prepared_shared_tree(client_for: ClientFactory) -> SharedTree:
    creator, second = client_for("busy-creator"), client_for("busy-member")
    tree_id = start_family_tree(creator, "Busy tree")
    join_tree(creator, second, tree_id)
    invitation = make_invitation(creator, tree_id)
    return SharedTree(
        creator=creator,
        second=second,
        newcomer=client_for("busy-newcomer"),
        tree=FamilyTree(id=TreeId(tree_id), name=FamilyTreeName("Busy tree"), is_sandbox=False),
        second_member_id=member_id_of(second, tree_id),
        invitation_id=invitation["id"],
        token=invitation["token"],
    )


def delete_while_locked(tree: FamilyTree, person_id: int) -> None:
    container().family_trees.lock(tree)
    DjangoPersonRepository(DATABASE).delete(tree.id, PersonId(person_id))
