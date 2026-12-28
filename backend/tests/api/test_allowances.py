import secrets
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from typing import Any

import pytest
from rest_framework.test import APIClient

from family_tree.adapters.persistence.meter import PostgresFamilyTreeMeter
from family_tree.adapters.persistence.people import DjangoPersonRepository
from family_tree.adapters.persistence.photos import DjangoPhotoStore
from family_tree.dependencies import container
from family_tree.domain.allowances import GUEST_ALLOWANCE, MEMBER_ALLOWANCE
from family_tree.domain.enums import Sex, UsageMeasure
from family_tree.domain.errors import RuleViolation
from family_tree.domain.family_trees import FamilyTree
from family_tree.domain.identifiers import PersonId, TreeId
from family_tree.domain.people import LifeEvent, PersonProfile
from family_tree.domain.photos import MAX_PHOTO_BYTES, photo_from_bytes
from tests.api.builders import (
    PHOTO_CONTENTS,
    accept_invitation,
    add_person,
    error_code,
    error_message,
    gedcom_of,
    join_tree,
    make_invitation,
    marriage_terms,
    open_sandbox,
    people_count,
    profile_payload,
    put_photo,
    random_jpeg,
    updated_at_of,
    upload,
    visitors_gedcom,
)
from tests.concurrency import STILL_WAITING_SECONDS, WAIT_SECONDS, held_open, run_and_close, run_and_commit
from tests.conftest import ClientFactory, start_family_tree

DATABASE = "default"
PEOPLE_CEILING = GUEST_ALLOWANCE.ceilings[UsageMeasure.PEOPLE]
RELATIONSHIP_CEILING = GUEST_ALLOWANCE.ceilings[UsageMeasure.RELATIONSHIPS]
STORED_BYTES_CEILING = GUEST_ALLOWANCE.ceilings[UsageMeasure.STORED_BYTES]
MEMBER_PEOPLE_CEILING = MEMBER_ALLOWANCE.ceilings[UsageMeasure.PEOPLE]
MEMBER_RELATIONSHIP_CEILING = MEMBER_ALLOWANCE.ceilings[UsageMeasure.RELATIONSHIPS]
MEMBER_STORED_BYTES_CEILING = MEMBER_ALLOWANCE.ceilings[UsageMeasure.STORED_BYTES]
LARGE_PHOTO_BYTES = 1_600_000
FILLER_LINE_LENGTH = 200
STORYTELLERS = 120
STORY_RANDOM_BYTES = 6_700


@dataclass(frozen=True, slots=True, kw_only=True)
class OverfullSandbox:
    visitor: APIClient
    tree_id: int
    first: int
    first_updated_at: str
    second: int
    home: dict[str, Any]


GROWING_CHANGES: dict[str, Callable[[OverfullSandbox], Any]] = {
    "add someone": lambda sandbox: sandbox.visitor.post(
        f"/api/trees/{sandbox.tree_id}/people/", profile_payload("Someone"), format="json"
    ),
    "lengthen a biography": lambda sandbox: sandbox.visitor.put(
        f"/api/trees/{sandbox.tree_id}/people/{sandbox.first}/",
        profile_payload("First")
        | {"biography": "A longer life story.", "updated_at": sandbox.first_updated_at},
        format="json",
    ),
    "link a parent": lambda sandbox: sandbox.visitor.post(
        f"/api/trees/{sandbox.tree_id}/parent-links/",
        {"parent_id": sandbox.first, "child_id": sandbox.second, "kind": "birth"},
        format="json",
    ),
    "change a link kind": lambda sandbox: sandbox.visitor.put(
        f"/api/trees/{sandbox.tree_id}/parent-links/{sandbox.home['parents'][0]['link_id']}/",
        {"kind": "adopted"},
        format="json",
    ),
    "add a partnership": lambda sandbox: sandbox.visitor.post(
        f"/api/trees/{sandbox.tree_id}/partnerships/",
        {"first_partner_id": sandbox.first, "second_partner_id": sandbox.second, "terms": marriage_terms()},
        format="json",
    ),
    "change partnership terms": lambda sandbox: sandbox.visitor.put(
        f"/api/trees/{sandbox.tree_id}/partnerships/{sandbox.home['partnerships'][0]['partnership_id']}/",
        {"terms": marriage_terms() | {"start": {"date": None, "place": "Maer Hall, Staffordshire"}}},
        format="json",
    ),
    "replace a photo": lambda sandbox: sandbox.visitor.put(
        f"/api/trees/{sandbox.tree_id}/people/{sandbox.first}/photo/",
        random_jpeg(LARGE_PHOTO_BYTES),
        content_type="image/jpeg",
    ),
    "import a file": lambda sandbox: upload(
        sandbox.visitor, f"/api/trees/{sandbox.tree_id}/gedcom/import/", visitors_gedcom(1)
    ),
}


def test_a_guest_fills_the_sandbox_up_to_its_people_limit(client_for: ClientFactory) -> None:
    visitor, tree = open_sandbox(client_for, "people-1")
    room = PEOPLE_CEILING - people_count(visitor, tree.id)
    assert upload(visitor, f"/api/trees/{tree.id}/gedcom/import/", visitors_gedcom(room)).status_code == 201
    refused = visitor.post(f"/api/trees/{tree.id}/people/", profile_payload("One more"), format="json")
    assert (refused.status_code, error_code(refused), error_message(refused)) == (
        400,
        "family_tree.limit_reached",
        "The demo sandbox holds at most 300 people.",
    )
    assert people_count(visitor, tree.id) == PEOPLE_CEILING


def test_a_file_with_more_people_than_the_sandbox_has_room_for_adds_nobody(client_for: ClientFactory) -> None:
    visitor, tree = open_sandbox(client_for, "people-2")
    before = people_count(visitor, tree.id)
    response = upload(
        visitor, f"/api/trees/{tree.id}/gedcom/import/", visitors_gedcom(PEOPLE_CEILING - before + 1)
    )
    assert (response.status_code, error_message(response), people_count(visitor, tree.id)) == (
        400,
        "The demo sandbox holds at most 300 people.",
        before,
    )


def test_an_import_whose_stories_would_overfill_the_sandbox_adds_nobody(client_for: ClientFactory) -> None:
    visitor, tree = open_sandbox(client_for, "stories-1")
    assert (
        put_photo(visitor, tree.id, add_person(visitor, tree.id, "Portrait"), random_jpeg(LARGE_PHOTO_BYTES))
        == 204
    )
    before = people_count(visitor, tree.id)
    response = upload(visitor, f"/api/trees/{tree.id}/gedcom/import/", storytellers_gedcom(STORYTELLERS))
    assert (response.status_code, error_message(response), people_count(visitor, tree.id)) == (
        400,
        "The demo sandbox holds at most 2.5 MB of family data and photos.",
        before,
    )


def test_a_guest_links_people_up_to_the_relationship_limit(client_for: ClientFactory) -> None:
    visitor, tree = open_sandbox(client_for, "links-1")
    room = RELATIONSHIP_CEILING - measured(tree.id, UsageMeasure.RELATIONSHIPS)
    assert (
        upload(visitor, f"/api/trees/{tree.id}/gedcom/import/", remarried_couple_gedcom(room)).status_code
        == 201
    )
    ann, bob = [
        person["id"]
        for person in visitor.get(f"/api/trees/{tree.id}/people/", {"search": "Caller"}).json()["results"]
    ]
    partners = {"first_partner_id": ann, "second_partner_id": bob, "terms": marriage_terms()}
    refused = visitor.post(f"/api/trees/{tree.id}/partnerships/", partners, format="json")
    assert (refused.status_code, error_message(refused)) == (
        400,
        "The demo sandbox holds at most 1,500 parent links and marriages.",
    )
    assert measured(tree.id, UsageMeasure.RELATIONSHIPS) == RELATIONSHIP_CEILING


@pytest.mark.parametrize("jpeg_of_size", PHOTO_CONTENTS)
def test_a_photo_that_would_overfill_the_sandbox_is_refused(
    client_for: ClientFactory, jpeg_of_size: Callable[[int], bytes]
) -> None:
    visitor, tree = open_sandbox(client_for, "photos-1")
    first, second = add_person(visitor, tree.id, "First"), add_person(visitor, tree.id, "Second")
    assert put_photo(visitor, tree.id, first, jpeg_of_size(LARGE_PHOTO_BYTES)) == 204
    refused = visitor.put(
        f"/api/trees/{tree.id}/people/{second}/photo/",
        jpeg_of_size(LARGE_PHOTO_BYTES),
        content_type="image/jpeg",
    )
    assert (refused.status_code, error_code(refused), error_message(refused)) == (
        400,
        "family_tree.limit_reached",
        "The demo sandbox holds at most 2.5 MB of family data and photos.",
    )
    assert visitor.get(f"/api/trees/{tree.id}/people/{second}/").json()["has_photo"] is False


def test_a_guest_replaces_a_photo_or_removes_one_to_make_room(client_for: ClientFactory) -> None:
    visitor, tree = open_sandbox(client_for, "photos-2")
    first, second = add_person(visitor, tree.id, "First"), add_person(visitor, tree.id, "Second")
    assert put_photo(visitor, tree.id, first, random_jpeg(LARGE_PHOTO_BYTES)) == 204
    assert put_photo(visitor, tree.id, first, random_jpeg(LARGE_PHOTO_BYTES)) == 204
    assert visitor.delete(f"/api/trees/{tree.id}/people/{first}/photo/").status_code == 204
    assert put_photo(visitor, tree.id, second, random_jpeg(LARGE_PHOTO_BYTES)) == 204


@pytest.mark.parametrize("change", GROWING_CHANGES)
def test_a_sandbox_past_its_allowance_refuses_every_change_that_keeps_it_there(
    client_for: ClientFactory, change: str
) -> None:
    response = GROWING_CHANGES[change](overfull_sandbox(client_for, f"overfull-{change}"))
    assert (response.status_code, error_code(response)) == (400, "family_tree.limit_reached")


def test_removing_a_photo_brings_a_sandbox_back_within_its_allowance(client_for: ClientFactory) -> None:
    sandbox = overfull_sandbox(client_for, "overfull-removal")
    assert (
        sandbox.visitor.delete(f"/api/trees/{sandbox.tree_id}/people/{sandbox.second}/photo/").status_code
        == 204
    )
    assert GROWING_CHANGES["add someone"](sandbox).status_code == 201


@pytest.mark.parametrize("path", ["gedcom/preview/", "gedcom/import/"])
def test_a_guest_file_past_the_upload_limit_is_refused_before_it_is_parsed(
    client_for: ClientFactory, path: str
) -> None:
    visitor, tree = open_sandbox(client_for, "upload-1")
    before = people_count(visitor, tree.id)
    response = upload(
        visitor,
        f"/api/trees/{tree.id}/{path}",
        b"not a family tree " * (GUEST_ALLOWANCE.largest_upload_bytes // 18 + 1),
    )
    assert (response.status_code, error_code(response), error_message(response)) == (
        400,
        "gedcom.too_large",
        "The file is larger than 2 MB.",
    )
    assert people_count(visitor, tree.id) == before


def test_a_member_fills_the_tree_up_to_its_people_limit(member: APIClient, member_tree_id: int) -> None:
    assert (
        upload(
            member, f"/api/trees/{member_tree_id}/gedcom/import/", visitors_gedcom(MEMBER_PEOPLE_CEILING)
        ).status_code
        == 201
    )
    refused = member.post(f"/api/trees/{member_tree_id}/people/", profile_payload("One more"), format="json")
    assert (refused.status_code, error_code(refused), error_message(refused)) == (
        400,
        "family_tree.limit_reached",
        "A family tree here holds at most 2,000 people.",
    )
    assert people_count(member, member_tree_id) == MEMBER_PEOPLE_CEILING


def test_a_file_with_more_people_than_a_member_tree_has_room_for_adds_nobody(
    member: APIClient, member_tree_id: int
) -> None:
    response = upload(
        member, f"/api/trees/{member_tree_id}/gedcom/import/", visitors_gedcom(MEMBER_PEOPLE_CEILING + 1)
    )
    assert (
        response.status_code,
        error_code(response),
        error_message(response),
        people_count(member, member_tree_id),
    ) == (
        400,
        "gedcom.too_large",
        "The file has more than 2,000 people; at most 2,000 can be imported at once.",
        0,
    )


def test_a_member_links_people_up_to_the_relationship_limit(member: APIClient, member_tree_id: int) -> None:
    couple = remarried_couple_gedcom(MEMBER_RELATIONSHIP_CEILING)
    assert upload(member, f"/api/trees/{member_tree_id}/gedcom/import/", couple).status_code == 201
    ann, bob = [
        person["id"]
        for person in member.get(f"/api/trees/{member_tree_id}/people/", {"search": "Caller"}).json()[
            "results"
        ]
    ]
    partners = {"first_partner_id": ann, "second_partner_id": bob, "terms": marriage_terms()}
    refused = member.post(f"/api/trees/{member_tree_id}/partnerships/", partners, format="json")
    assert (refused.status_code, error_message(refused)) == (
        400,
        "A family tree here holds at most 10,000 parent links and marriages.",
    )


@pytest.mark.parametrize("jpeg_of_size", PHOTO_CONTENTS)
def test_a_photo_that_would_overfill_a_member_tree_is_refused(
    client_for: ClientFactory, jpeg_of_size: Callable[[int], bytes]
) -> None:
    photographer = client_for("photographer")
    photographer_tree_id = start_family_tree(photographer, "Photographer's tree")
    newcomer = add_person(photographer, photographer_tree_id, "Newcomer")
    fill_with_photos(TreeId(photographer_tree_id), room_left=LARGE_PHOTO_BYTES - 1)
    refused = photographer.put(
        f"/api/trees/{photographer_tree_id}/people/{newcomer}/photo/",
        jpeg_of_size(LARGE_PHOTO_BYTES),
        content_type="image/jpeg",
    )
    assert (refused.status_code, error_code(refused), error_message(refused)) == (
        400,
        "family_tree.limit_reached",
        "A family tree here holds at most 200 MB of family data and photos.",
    )
    assert (
        photographer.get(f"/api/trees/{photographer_tree_id}/people/{newcomer}/").json()["has_photo"] is False
    )


def test_a_member_file_past_the_upload_limit_is_refused_before_it_is_parsed(
    member: APIClient, member_tree_id: int
) -> None:
    response = upload(
        member,
        f"/api/trees/{member_tree_id}/gedcom/preview/",
        padded_gedcom(MEMBER_ALLOWANCE.largest_upload_bytes + 1),
    )
    assert (response.status_code, error_code(response), error_message(response)) == (
        400,
        "gedcom.too_large",
        "The file is larger than 20 MB.",
    )


def test_an_administrator_tree_is_not_held_to_the_member_limits(
    administrator: APIClient, administrator_tree_id: int
) -> None:
    response = upload(
        administrator,
        f"/api/trees/{administrator_tree_id}/gedcom/import/",
        visitors_gedcom(MEMBER_PEOPLE_CEILING + 1),
    )
    assert (response.status_code, people_count(administrator, administrator_tree_id)) == (
        201,
        MEMBER_PEOPLE_CEILING + 1,
    )
    assert (
        administrator.post(
            f"/api/trees/{administrator_tree_id}/people/", profile_payload("One more"), format="json"
        ).status_code
        == 201
    )


def test_members_store_photos_and_files_past_the_guest_limits(member: APIClient, member_tree_id: int) -> None:
    first, second = add_person(member, member_tree_id, "First"), add_person(member, member_tree_id, "Second")
    photos = [
        put_photo(member, member_tree_id, person_id, random_jpeg(LARGE_PHOTO_BYTES))
        for person_id in (first, second)
    ]
    preview = upload(
        member,
        f"/api/trees/{member_tree_id}/gedcom/preview/",
        padded_gedcom(GUEST_ALLOWANCE.largest_upload_bytes + 1),
    )
    assert (photos, preview.status_code, preview.json()["people_count"]) == ([204, 204], 200, 1)


@pytest.mark.django_db(transaction=True)
def test_two_writers_racing_for_the_last_room_cannot_both_commit(client_for: ClientFactory) -> None:
    visitor, tree = open_sandbox(client_for, "race")
    first, second = add_person(visitor, tree.id, "First"), add_person(visitor, tree.id, "Second")
    with ThreadPoolExecutor(max_workers=1) as rivals:
        with held_open(lambda: store_photo_checking_room(tree, first)):
            rival = rivals.submit(run_and_commit, lambda: store_photo_checking_room(tree, second))
            assert not wait([rival], timeout=STILL_WAITING_SECONDS).done
        with pytest.raises(RuleViolation):
            rival.result(timeout=WAIT_SECONDS)
    assert measured(tree.id, UsageMeasure.STORED_BYTES) <= STORED_BYTES_CEILING


def measured(tree_id: TreeId, measure: UsageMeasure) -> int:
    return PostgresFamilyTreeMeter(DATABASE).usage(tree_id, measure)


def store_photo_checking_room(tree: FamilyTree, person_id: int) -> None:
    container().family_trees.lock(tree)
    photo = photo_from_bytes(random_jpeg(LARGE_PHOTO_BYTES))
    DjangoPhotoStore(DATABASE).save(tree.id, PersonId(person_id), photo)
    container().family_trees.ensure_within_allowance(tree)


def fill_with_photos(tree_id: TreeId, room_left: int) -> None:
    portraits = MEMBER_STORED_BYTES_CEILING // MAX_PHOTO_BYTES
    profile = PersonProfile(
        given_names="Portrait", surname="Sitter", sex=Sex.UNKNOWN, birth=LifeEvent(), death=None, biography=""
    )
    *sitters, last = DjangoPersonRepository(DATABASE).add_many(tree_id, [profile] * portraits)
    full_size = photo_from_bytes(random_jpeg(MAX_PHOTO_BYTES))
    for sitter in sitters:
        DjangoPhotoStore(DATABASE).save(tree_id, sitter.id, full_size)
    remainder = MEMBER_STORED_BYTES_CEILING - measured(tree_id, UsageMeasure.STORED_BYTES) - room_left
    DjangoPhotoStore(DATABASE).save(tree_id, last.id, photo_from_bytes(random_jpeg(remainder)))


def overfull_sandbox(client_for: ClientFactory, session_id: str) -> OverfullSandbox:
    visitor, tree = open_sandbox(client_for, session_id)
    first, second = add_person(visitor, tree.id, "First"), add_person(visitor, tree.id, "Second")
    for person_id in (first, second):
        photo = photo_from_bytes(random_jpeg(LARGE_PHOTO_BYTES))
        DjangoPhotoStore(DATABASE).save(tree.id, PersonId(person_id), photo)
    home_person_id = visitor.get(f"/api/trees/{tree.id}/").json()["home_person_id"]
    home = visitor.get(f"/api/trees/{tree.id}/people/{home_person_id}/").json()
    return OverfullSandbox(
        visitor=visitor,
        tree_id=tree.id,
        first=first,
        first_updated_at=updated_at_of(visitor, tree.id, first),
        second=second,
        home=home,
    )


def remarried_couple_gedcom(partnerships: int) -> bytes:
    couple = ["0 @I1@ INDI", "1 NAME Ann /Caller/", "0 @I2@ INDI", "1 NAME Bob /Caller/"]
    families = [
        line
        for number in range(1, partnerships + 1)
        for line in (f"0 @F{number}@ FAM", "1 HUSB @I1@", "1 WIFE @I2@")
    ]
    return gedcom_of([*couple, *families])


def storytellers_gedcom(people: int) -> bytes:
    return gedcom_of([line for number in range(1, people + 1) for line in storyteller(number)])


def storyteller(number: int) -> list[str]:
    story = secrets.token_urlsafe(STORY_RANDOM_BYTES)
    first, *rest = [
        story[start : start + FILLER_LINE_LENGTH] for start in range(0, len(story), FILLER_LINE_LENGTH)
    ]
    return [
        f"0 @I{number}@ INDI",
        f"1 NAME Storyteller {number} /Caller/",
        f"1 NOTE {first}",
        *(f"2 CONC {chunk}" for chunk in rest),
    ]


def padded_gedcom(size: int) -> bytes:
    filler = [f"1 CONC {'x' * FILLER_LINE_LENGTH}" for _ in range(size // FILLER_LINE_LENGTH)]
    return gedcom_of(["0 @I1@ INDI", "1 NAME Ann /Caller/", "0 @N1@ NOTE Padding", *filler])


@pytest.mark.parametrize("writer", ["the administrator", "the member"])
def test_a_tree_an_administrator_shares_with_a_member_holds_both_to_the_member_allowance(
    administrator: APIClient, administrator_tree_id: int, member: APIClient, writer: str
) -> None:
    import_path = f"/api/trees/{administrator_tree_id}/gedcom/import/"
    assert upload(administrator, import_path, visitors_gedcom(MEMBER_PEOPLE_CEILING)).status_code == 201
    join_tree(administrator, member, administrator_tree_id)
    client = {"the administrator": administrator, "the member": member}[writer]
    refused = client.post(
        f"/api/trees/{administrator_tree_id}/people/", profile_payload("One more"), format="json"
    )
    assert (refused.status_code, error_code(refused), error_message(refused)) == (
        400,
        "family_tree.limit_reached",
        "A family tree here holds at most 2,000 people.",
    )


@pytest.mark.django_db(transaction=True)
def test_a_member_who_joins_while_a_growing_write_waits_for_the_tree_holds_that_write_to_the_member_allowance(
    client_for: ClientFactory,
) -> None:
    administrator, member = client_for("administrator-one", roles=("USER", "ADMIN")), client_for("member-one")
    tree_id = start_family_tree(administrator, "Administrator's tree")
    import_path = f"/api/trees/{tree_id}/gedcom/import/"
    assert upload(administrator, import_path, visitors_gedcom(MEMBER_PEOPLE_CEILING)).status_code == 201
    token = make_invitation(administrator, tree_id)["token"]
    one_more = profile_payload("One more")
    with ThreadPoolExecutor(max_workers=1) as writes:
        with held_open(lambda: accept_invitation(member, token)):
            pending = writes.submit(
                run_and_close,
                lambda: administrator.post(f"/api/trees/{tree_id}/people/", one_more, format="json"),
            )
            assert not wait([pending], timeout=STILL_WAITING_SECONDS).done
        response = pending.result(timeout=WAIT_SECONDS)
    assert (response.status_code, error_code(response)) == (400, "family_tree.limit_reached")
