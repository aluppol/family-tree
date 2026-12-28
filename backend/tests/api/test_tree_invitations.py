import hashlib
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timedelta
from functools import partial
from typing import Any

import pytest
from rest_framework.test import APIClient

from family_tree.adapters.persistence.clock import transaction_time
from family_tree.adapters.persistence.models import TreeInvitationRecord, TreeMembershipRecord
from tests.api.builders import (
    CHAIN_INVITER_BY_NAME,
    accept_invitation,
    add_person,
    error_code,
    error_message,
    guest,
    invite_chain,
    join_tree,
    look_up_invitation,
    make_invitation,
    member_id_of,
    refusal_of,
    status_then_undo,
    upload,
    visitors_gedcom,
)
from tests.concurrency import STILL_WAITING_SECONDS, WAIT_SECONDS, held_open, run_and_close
from tests.conftest import ClientFactory, start_family_tree

URL_SAFE_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
SEVEN_DAYS = timedelta(days=7)
ONE_HOUR = timedelta(hours=1)
UNKNOWN_TOKEN = "an-invitation-token-that-no-link-has"
MEMBER_PEOPLE_CEILING = 2_000
JOIN_LIMIT_REACHED = {
    "code": "family_tree.join_limit_reached",
    "message": "Leave one family tree to join a new one.",
}
TOO_LARGE_TO_SHARE = {
    "code": "family_tree.too_large_to_share",
    "message": (
        "A shared family tree holds at most 2,000 people; this one holds more, so it cannot take new members."
    ),
}
NOT_BELOW_TO_CANCEL = {
    "code": "tree_invitation.not_below_in_invite_chain",
    "message": "You can cancel only your own invitation links and those of the people you invited.",
}
INVITATION_NOT_FOUND = "This invitation link is not valid. Ask for a new one."
JOIN_REFUSAL_CASES = [
    pytest.param(("USER",), 4, 0, "a new tree", 200, None, id="a member in 4 family trees"),
    pytest.param(("USER",), 5, 0, "a new tree", 400, JOIN_LIMIT_REACHED, id="a member in 5 family trees"),
    pytest.param(
        ("USER",), 3, 2, "a new tree", 400, JOIN_LIMIT_REACHED, id="3 started and 2 joined count as 5"
    ),
    pytest.param(("USER", "ADMIN"), 5, 0, "a new tree", 200, None, id="an administrator in 5 family trees"),
    pytest.param(
        ("USER",),
        5,
        0,
        "an administrator's tree past the member allowance",
        400,
        JOIN_LIMIT_REACHED,
        id="a member in 5 family trees and a tree past the member allowance",
    ),
]
JOIN_ROUTES: dict[str, Callable[[APIClient, str], Any]] = {
    "look up": look_up_invitation,
    "accept": accept_invitation,
}
LINK_STATES: dict[str, Callable[[ClientFactory, APIClient, int, dict[str, Any]], object]] = {
    "open": lambda _client_for, _member, _tree_id, _link: None,
    "used": lambda client_for, _member, _tree_id, link: accept_invitation(
        client_for("someone-else"), link["token"]
    ),
    "made 7 days ago": lambda _client_for, _member, _tree_id, link: set_back(link["id"], SEVEN_DAYS),
    "made 6 days and 23 hours ago": lambda _client_for, _member, _tree_id, link: set_back(
        link["id"], SEVEN_DAYS - ONE_HOUR
    ),
    "cancelled": lambda _client_for, member, tree_id, link: member.delete(
        f"/api/trees/{tree_id}/invitations/{link['id']}/"
    ),
}


def test_a_link_has_a_token_of_43_url_safe_characters_and_the_row_keeps_only_its_sha256(
    member: APIClient, member_tree_id: int
) -> None:
    invitation = make_invitation(member, member_tree_id)
    record = TreeInvitationRecord.objects.get(id=invitation["id"])
    assert (URL_SAFE_TOKEN.fullmatch(invitation["token"]) is not None, record.token_digest) == (
        True,
        hashlib.sha256(invitation["token"].encode("utf-8")).hexdigest(),
    )


def test_a_link_expires_seven_days_after_it_was_made(member: APIClient, member_tree_id: int) -> None:
    invitation = make_invitation(member, member_tree_id)
    record = TreeInvitationRecord.objects.get(id=invitation["id"])
    assert datetime.fromisoformat(invitation["expires_at"]) == record.created_at + SEVEN_DAYS


def test_the_links_page_lists_the_open_links_newest_first_with_their_inviters_full_name(
    client_for: ClientFactory, member: APIClient, member_tree_id: int
) -> None:
    second = client_for("member-two")
    join_tree(member, second, member_tree_id)
    first_link, used_link = make_invitation(member, member_tree_id), make_invitation(member, member_tree_id)
    expired_link, second_link = (
        make_invitation(second, member_tree_id),
        make_invitation(second, member_tree_id),
    )
    accept_invitation(client_for("member-three"), used_link["token"])
    set_back(expired_link["id"], SEVEN_DAYS)
    page = member.get(f"/api/trees/{member_tree_id}/invitations/").json()
    assert (page["count"], page["next_offset"], [card_of(row) for row in page["results"]]) == (
        2,
        None,
        [
            (second_link["id"], "Member-Two Tester", second_link["expires_at"]),
            (first_link["id"], "Member-One Tester", first_link["expires_at"]),
        ],
    )


def test_offset_and_limit_cut_the_links_page(member: APIClient, member_tree_id: int) -> None:
    link_ids = [make_invitation(member, member_tree_id)["id"] for _ in range(3)]
    pages = [
        member.get(f"/api/trees/{member_tree_id}/invitations/", {"offset": offset, "limit": 2}).json()
        for offset in (0, 2)
    ]
    assert [
        (page["count"], page["next_offset"], [row["id"] for row in page["results"]]) for page in pages
    ] == [
        (3, 2, [link_ids[2], link_ids[1]]),
        (3, None, [link_ids[0]]),
    ]


@pytest.mark.parametrize(
    ("canceller", "link_maker", "status", "refusal"),
    [
        pytest.param("albert", "lena", 204, None, id="the creator cancels a direct invitee's link"),
        pytest.param("albert", "ivan", 204, None, id="the creator cancels a link three levels down"),
        pytest.param("lena", "lena", 204, None, id="a member cancels their own link"),
        pytest.param("lena", "ivan", 204, None, id="a member cancels the link of someone two levels below"),
        pytest.param("marko", "lena", 403, NOT_BELOW_TO_CANCEL, id="a member and their inviter's link"),
        pytest.param("lena", "petar", 403, NOT_BELOW_TO_CANCEL, id="a member and the link of a sibling"),
    ],
)
def test_a_member_cancels_only_their_own_links_and_those_below_them(
    client_for: ClientFactory, canceller: str, link_maker: str, status: int, refusal: dict[str, str] | None
) -> None:
    chain = invite_chain(client_for)
    link = make_invitation(chain.client_by_name[link_maker], chain.tree_id)
    response = chain.client_by_name[canceller].delete(f"/api/trees/{chain.tree_id}/invitations/{link['id']}/")
    assert (response.status_code, refusal_of(response)) == (status, refusal)


@pytest.mark.parametrize("viewer", ["albert", *CHAIN_INVITER_BY_NAME])
def test_a_link_can_be_cancelled_on_the_page_exactly_when_cancelling_it_passes(
    client_for: ClientFactory, viewer: str
) -> None:
    chain = invite_chain(client_for)
    for client in chain.client_by_name.values():
        make_invitation(client, chain.tree_id)
    client = chain.client_by_name[viewer]
    rows = client.get(f"/api/trees/{chain.tree_id}/invitations/").json()["results"]
    answers = [
        status_then_undo(partial(client.delete, f"/api/trees/{chain.tree_id}/invitations/{row['id']}/"))
        for row in rows
    ]
    assert (len(rows), [row["can_be_cancelled"] for row in rows]) == (
        5,
        [status == 204 for status in answers],
    )


def test_a_cancelled_link_is_not_found_on_lookup(
    client_for: ClientFactory, member: APIClient, member_tree_id: int
) -> None:
    link = make_invitation(member, member_tree_id)
    member.delete(f"/api/trees/{member_tree_id}/invitations/{link['id']}/")
    response = look_up_invitation(client_for("member-two"), link["token"])
    assert (response.status_code, error_code(response), error_message(response)) == (
        404,
        "tree_invitation.not_found",
        INVITATION_NOT_FOUND,
    )


def test_a_used_link_or_a_link_of_another_tree_is_not_found_on_cancel(
    client_for: ClientFactory,
    member: APIClient,
    member_tree_id: int,
    other_member: APIClient,
    other_member_tree_id: int,
) -> None:
    used = make_invitation(member, member_tree_id)
    accept_invitation(client_for("member-three"), used["token"])
    theirs = make_invitation(other_member, other_member_tree_id)
    answers = [
        member.delete(f"/api/trees/{member_tree_id}/invitations/{link['id']}/") for link in (used, theirs)
    ]
    assert [(answer.status_code, error_code(answer)) for answer in answers] == [
        (404, "tree_invitation.not_found"),
        (404, "tree_invitation.not_found"),
    ]
    assert look_up_invitation(client_for("member-four"), theirs["token"]).status_code == 200


def test_the_lookup_shows_the_tree_its_inviter_its_people_count_and_the_expiry(
    client_for: ClientFactory, member: APIClient, member_tree_id: int
) -> None:
    member.put(f"/api/trees/{member_tree_id}/", {"name": "Семья Лены"}, format="json")
    for given_names in ("Ann", "Bob"):
        add_person(member, member_tree_id, given_names)
    link = make_invitation(member, member_tree_id)
    response = look_up_invitation(client_for("member-two"), link["token"])
    assert (response.status_code, response.json()) == (
        200,
        {
            "tree_id": member_tree_id,
            "tree_name": "Семья Лены",
            "inviter_full_name": "Member-One Tester",
            "people_count": 2,
            "expires_at": link["expires_at"],
            "is_member": False,
            "join_refusal": None,
        },
    )


def test_a_joiner_becomes_a_member_whose_inviter_made_the_link_and_the_link_is_used(
    client_for: ClientFactory, member: APIClient, member_tree_id: int
) -> None:
    newcomer = client_for("newcomer")
    link = make_invitation(member, member_tree_id)
    joined = accept_invitation(newcomer, link["token"])
    rows = member.get(f"/api/trees/{member_tree_id}/members/").json()["results"]
    second_lookup = look_up_invitation(client_for("member-two"), link["token"])
    assert (joined.status_code, joined.json()) == (200, {"tree_id": member_tree_id})
    assert [(row["full_name"], row["inviter_id"]) for row in rows] == [
        ("Member-One Tester", None),
        ("Newcomer Tester", member_id_of(member, member_tree_id)),
    ]
    assert (second_lookup.status_code, error_code(second_lookup)) == (400, "tree_invitation.used")


@pytest.mark.django_db(transaction=True)
def test_of_two_accepts_of_one_link_at_once_one_joins_and_the_other_finds_it_used(
    client_for: ClientFactory,
) -> None:
    inviter, first, second = client_for("inviter"), client_for("first-joiner"), client_for("second-joiner")
    tree_id = start_family_tree(inviter, "Shared tree")
    token = make_invitation(inviter, tree_id)["token"]
    with ThreadPoolExecutor(max_workers=1) as requests:
        with held_open(lambda: accept_invitation(first, token)):
            pending = requests.submit(run_and_close, lambda: accept_invitation(second, token))
            assert not wait([pending], timeout=STILL_WAITING_SECONDS).done
        response = pending.result(timeout=WAIT_SECONDS)
    assert (response.status_code, error_code(response)) == (400, "tree_invitation.used")
    assert TreeMembershipRecord.objects.filter(tree_id=tree_id).count() == 2


@pytest.mark.parametrize("route", JOIN_ROUTES)
@pytest.mark.parametrize(
    ("link_state", "status", "code"),
    [
        pytest.param("unknown", 404, "tree_invitation.not_found", id="an unknown token"),
        pytest.param("used", 400, "tree_invitation.used", id="a used link"),
        pytest.param("made 7 days ago", 400, "tree_invitation.expired", id="a link made 7 days ago"),
        pytest.param("made 6 days and 23 hours ago", 200, None, id="a link made 6 days and 23 hours ago"),
        pytest.param("cancelled", 404, "tree_invitation.not_found", id="a cancelled link"),
    ],
)
def test_a_link_that_is_not_open_is_refused_to_someone_outside_the_tree(
    client_for: ClientFactory,
    member: APIClient,
    member_tree_id: int,
    route: str,
    link_state: str,
    status: int,
    code: str | None,
) -> None:
    token = token_in_state(client_for, member, member_tree_id, link_state)
    response = JOIN_ROUTES[route](client_for("outsider"), token)
    assert (response.status_code, code_of(response)) == (status, code)


@pytest.mark.parametrize("route", JOIN_ROUTES)
def test_a_guest_is_asked_for_their_own_account_to_join(
    client_for: ClientFactory, member: APIClient, member_tree_id: int, route: str
) -> None:
    link = make_invitation(member, member_tree_id)
    response = JOIN_ROUTES[route](guest(client_for, "visit-1"), link["token"])
    assert (response.status_code, error_code(response), error_message(response)) == (
        403,
        "tree_invitation.needs_account",
        "Sign in with your own account to join a family tree.",
    )


@pytest.mark.parametrize("link_state", ["open", "used", "made 7 days ago"])
def test_a_member_of_the_tree_is_shown_the_tree_whatever_the_state_of_the_link(
    client_for: ClientFactory, member: APIClient, member_tree_id: int, link_state: str
) -> None:
    second = client_for("member-two")
    join_tree(member, second, member_tree_id)
    token = token_in_state(client_for, member, member_tree_id, link_state)
    lookup, accepted = look_up_invitation(second, token), accept_invitation(second, token)
    assert (lookup.json()["is_member"], lookup.json()["join_refusal"], accepted.json()) == (
        True,
        None,
        {"tree_id": member_tree_id},
    )


def test_a_member_of_the_tree_leaves_an_open_link_unused(
    client_for: ClientFactory, member: APIClient, member_tree_id: int
) -> None:
    second = client_for("member-two")
    join_tree(member, second, member_tree_id)
    link = make_invitation(member, member_tree_id)
    accept_invitation(second, link["token"])
    response = accept_invitation(client_for("newcomer"), link["token"])
    assert (response.status_code, response.json()) == (200, {"tree_id": member_tree_id})


@pytest.mark.parametrize(
    ("roles", "started", "joined", "tree_to_join", "status", "refusal"), JOIN_REFUSAL_CASES
)
def test_the_join_refusal_of_the_lookup_is_what_an_accept_answers(
    client_for: ClientFactory,
    roles: tuple[str, ...],
    started: int,
    joined: int,
    tree_to_join: str,
    status: int,
    refusal: dict[str, str] | None,
) -> None:
    joiner, inviter = client_for("joiner", roles=roles), client_for("inviter")
    for number in range(started):
        start_family_tree(joiner, f"Started tree {number}")
    for number in range(joined):
        join_tree(inviter, joiner, start_family_tree(inviter, f"Joined tree {number}"))
    token = LINKS_TO_JOIN[tree_to_join](client_for)
    lookup, accepted = look_up_invitation(joiner, token), accept_invitation(joiner, token)
    assert (lookup.json()["join_refusal"], accepted.status_code, refusal_of(accepted)) == (
        refusal,
        status,
        refusal,
    )


@pytest.mark.django_db(transaction=True)
def test_of_two_accepts_at_once_by_a_member_in_four_family_trees_only_one_joins(
    client_for: ClientFactory,
) -> None:
    joiner, first_inviter, second_inviter = client_for("joiner"), client_for("first"), client_for("second")
    for number in range(4):
        start_family_tree(joiner, f"Tree {number}")
    first_token = make_invitation(first_inviter, start_family_tree(first_inviter, "First tree"))["token"]
    second_token = make_invitation(second_inviter, start_family_tree(second_inviter, "Second tree"))["token"]
    with ThreadPoolExecutor(max_workers=1) as requests:
        with held_open(lambda: accept_invitation(joiner, first_token)):
            pending = requests.submit(run_and_close, lambda: accept_invitation(joiner, second_token))
            assert not wait([pending], timeout=STILL_WAITING_SECONDS).done
        response = pending.result(timeout=WAIT_SECONDS)
    assert (response.status_code, error_code(response)) == (400, JOIN_LIMIT_REACHED["code"])
    assert TreeMembershipRecord.objects.filter(member__subject="joiner").count() == 5


def test_a_joiner_starts_at_the_home_person_of_their_inviter(
    client_for: ClientFactory, member: APIClient, member_tree_id: int
) -> None:
    chosen = add_person(member, member_tree_id, "Chosen")
    member.put(f"/api/trees/{member_tree_id}/home-person/", {"person_id": chosen}, format="json")
    second, third = client_for("member-two"), client_for("member-three")
    join_tree(member, second, member_tree_id)
    home_person_of_second = second.get(f"/api/trees/{member_tree_id}/").json()["home_person_id"]
    second.put(f"/api/trees/{member_tree_id}/home-person/", {"person_id": None}, format="json")
    join_tree(second, third, member_tree_id)
    home_person_of_third = third.get(f"/api/trees/{member_tree_id}/").json()["home_person_id"]
    assert (home_person_of_second, home_person_of_third) == (chosen, None)


def test_a_tree_past_the_member_allowance_takes_no_new_invitation_and_no_join(
    client_for: ClientFactory, administrator: APIClient, administrator_tree_id: int
) -> None:
    older_link = make_invitation(administrator, administrator_tree_id)
    import_path = f"/api/trees/{administrator_tree_id}/gedcom/import/"
    assert upload(administrator, import_path, visitors_gedcom(MEMBER_PEOPLE_CEILING + 1)).status_code == 201
    joiner = client_for("joiner")
    members_page = administrator.get(f"/api/trees/{administrator_tree_id}/members/").json()
    invite = administrator.post(f"/api/trees/{administrator_tree_id}/invitations/")
    lookup = look_up_invitation(joiner, older_link["token"])
    accepted = accept_invitation(joiner, older_link["token"])
    assert (members_page["invitation_refusal"], lookup.json()["join_refusal"]) == (
        TOO_LARGE_TO_SHARE,
        TOO_LARGE_TO_SHARE,
    )
    assert [(answer.status_code, refusal_of(answer)) for answer in (invite, accepted)] == [
        (400, TOO_LARGE_TO_SHARE),
        (400, TOO_LARGE_TO_SHARE),
    ]


def set_back(invitation_id: int, age: timedelta) -> None:
    TreeInvitationRecord.objects.filter(id=invitation_id).update(created_at=transaction_time() - age)


def card_of(row: dict[str, Any]) -> tuple[int, str, str]:
    return (row["id"], row["inviter_full_name"], row["expires_at"])


def token_in_state(client_for: ClientFactory, member: APIClient, tree_id: int, link_state: str) -> str:
    if link_state == "unknown":
        return UNKNOWN_TOKEN
    link = make_invitation(member, tree_id)
    LINK_STATES[link_state](client_for, member, tree_id, link)
    token: str = link["token"]
    return token


def code_of(response: Any) -> str | None:
    return None if response.status_code < 300 else error_code(response)


def link_to_a_new_tree(client_for: ClientFactory) -> str:
    inviter = client_for("inviter")
    token: str = make_invitation(inviter, start_family_tree(inviter, "The tree to join"))["token"]
    return token


def older_link_to_a_tree_past_the_member_allowance(client_for: ClientFactory) -> str:
    administrator = client_for("administrator-one", roles=("USER", "ADMIN"))
    tree_id = start_family_tree(administrator, "Administered family tree")
    token: str = make_invitation(administrator, tree_id)["token"]
    import_path = f"/api/trees/{tree_id}/gedcom/import/"
    assert upload(administrator, import_path, visitors_gedcom(MEMBER_PEOPLE_CEILING + 1)).status_code == 201
    return token


LINKS_TO_JOIN: dict[str, Callable[[ClientFactory], str]] = {
    "a new tree": link_to_a_new_tree,
    "an administrator's tree past the member allowance": older_link_to_a_tree_past_the_member_allowance,
}
