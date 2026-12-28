from collections.abc import Callable
from datetime import datetime
from functools import partial
from typing import Any

import pytest
from rest_framework.test import APIClient

from family_tree.adapters.persistence.models import TreeMembershipRecord
from tests.api.builders import (
    CHAIN_INVITER_BY_NAME,
    InviteChain,
    add_partnership,
    add_person,
    error_code,
    error_message,
    guest,
    invite_chain,
    join_tree,
    link_parent,
    look_up_invitation,
    make_invitation,
    member_id_of,
    member_with_a_family_tree,
    memberships_of,
    put_photo,
    random_jpeg,
    refusal_of,
    status_then_undo,
)
from tests.conftest import ClientFactory, start_family_tree, tree_id_of_guest

NOT_BELOW_TO_REMOVE = {
    "code": "tree_membership.not_below_in_invite_chain",
    "message": "You can remove only the people you invited and the people they invited.",
}
MEMBERS_ONLY = "family_tree.members_only"
VIEWERS: dict[str, Callable[[InviteChain], tuple[APIClient, int]]] = {
    "the creator alone": lambda chain: (
        chain.client_by_name["albert"],
        start_family_tree(chain.client_by_name["albert"], "Albert's own tree"),
    ),
    "the creator with members": lambda chain: (chain.client_by_name["albert"], chain.tree_id),
    "a member who joined": lambda chain: (chain.client_by_name["lena"], chain.tree_id),
}
SHARING_ROUTES: dict[str, Callable[[APIClient, int], Any]] = {
    "the members page": lambda client, tree_id: client.get(f"/api/trees/{tree_id}/members/"),
    "remove a member": lambda client, tree_id: client.delete(f"/api/trees/{tree_id}/members/1/"),
    "leave the tree": lambda client, tree_id: client.delete(f"/api/trees/{tree_id}/membership/"),
    "hand the tree over": lambda client, tree_id: client.post(
        f"/api/trees/{tree_id}/membership/hand-over/", {"member_id": 1}, format="json"
    ),
    "the links page": lambda client, tree_id: client.get(f"/api/trees/{tree_id}/invitations/"),
    "invite a relative": lambda client, tree_id: client.post(f"/api/trees/{tree_id}/invitations/"),
    "cancel a link": lambda client, tree_id: client.delete(f"/api/trees/{tree_id}/invitations/1/"),
}


@pytest.mark.parametrize(
    ("remover", "removed", "status", "refusal"),
    [
        pytest.param("albert", "lena", 204, None, id="the creator removes a direct invitee"),
        pytest.param("albert", "ivan", 204, None, id="the creator removes a member three levels down"),
        pytest.param("lena", "marko", 204, None, id="a member removes their invitee"),
        pytest.param("lena", "ivan", 204, None, id="a member removes the invitee of their invitee"),
        pytest.param("marko", "lena", 403, NOT_BELOW_TO_REMOVE, id="a member and their inviter"),
        pytest.param(
            "lena", "petar", 403, NOT_BELOW_TO_REMOVE, id="a member and someone with the same inviter"
        ),
        pytest.param("lena", "albert", 403, NOT_BELOW_TO_REMOVE, id="a member and the creator"),
        pytest.param("lena", "lena", 403, NOT_BELOW_TO_REMOVE, id="a member and themself"),
    ],
)
def test_a_member_removes_only_the_people_below_them_in_the_invite_chain(
    client_for: ClientFactory, remover: str, removed: str, status: int, refusal: dict[str, str] | None
) -> None:
    chain = invite_chain(client_for)
    response = remove(chain, remover, chain.member_id_by_name[removed])
    assert (response.status_code, refusal_of(response)) == (status, refusal)


def test_removing_someone_outside_the_tree_answers_that_they_are_not_a_member(
    client_for: ClientFactory,
) -> None:
    chain = invite_chain(client_for)
    response = remove(chain, "albert", member_id_of_an_outsider(client_for))
    assert (response.status_code, error_code(response), error_message(response)) == (
        404,
        "tree_membership.not_found",
        "This person is not a member of this family tree.",
    )


def test_the_members_page_lists_the_members_in_joined_order_with_their_inviters(
    client_for: ClientFactory,
) -> None:
    start_family_tree(client_for("petar"), "Petar's own tree")
    chain = invite_chain(client_for)
    page = chain.client_by_name["lena"].get(f"/api/trees/{chain.tree_id}/members/").json()
    joined_order = list(
        TreeMembershipRecord.objects.filter(tree_id=chain.tree_id)
        .order_by("created_at", "member_id")
        .values_list("member_id", "created_at")
    )
    inviter_by_name = {"albert": None, **CHAIN_INVITER_BY_NAME}
    assert (page["count"], page["next_offset"], page["viewer_member_id"]) == (
        5,
        None,
        chain.member_id_by_name["lena"],
    )
    assert [row_of(row) for row in page["results"]] == joined_order
    assert [(row["full_name"], row["inviter_id"]) for row in page["results"]] == [
        (f"{name.title()} Tester", inviter_id_of(chain, inviter_by_name[name])) for name in inviter_by_name
    ]


def test_offset_and_limit_cut_the_members_page(client_for: ClientFactory) -> None:
    chain = invite_chain(client_for)
    albert = chain.client_by_name["albert"]
    pages = [
        albert.get(f"/api/trees/{chain.tree_id}/members/", {"offset": offset, "limit": 2}).json()
        for offset in (0, 2, 4)
    ]
    member_ids = [chain.member_id_by_name[name] for name in ("albert", *CHAIN_INVITER_BY_NAME)]
    assert [
        (page["count"], page["next_offset"], [row["member_id"] for row in page["results"]]) for page in pages
    ] == [
        (5, 2, member_ids[0:2]),
        (5, 4, member_ids[2:4]),
        (5, None, member_ids[4:5]),
    ]


@pytest.mark.parametrize("viewer", ["albert", *CHAIN_INVITER_BY_NAME])
def test_a_member_can_be_removed_on_the_page_exactly_when_removing_them_passes(
    client_for: ClientFactory, viewer: str
) -> None:
    chain = invite_chain(client_for)
    rows = chain.client_by_name[viewer].get(f"/api/trees/{chain.tree_id}/members/").json()["results"]
    answers = [status_then_undo(partial(remove, chain, viewer, row["member_id"])) for row in rows]
    assert [row["can_be_removed"] for row in rows] == [status == 204 for status in answers]


@pytest.mark.parametrize("viewer", VIEWERS)
def test_leave_hand_over_and_delete_are_offered_exactly_when_they_pass(
    client_for: ClientFactory, viewer: str
) -> None:
    chain = invite_chain(client_for)
    client, tree_id = VIEWERS[viewer](chain)
    page = client.get(f"/api/trees/{tree_id}/members/").json()
    other_member_ids = [
        row["member_id"] for row in page["results"] if row["member_id"] != page["viewer_member_id"]
    ]
    answers = [
        status_then_undo(lambda: client.delete(f"/api/trees/{tree_id}/membership/")),
        status_then_undo(lambda: hand_over(client, tree_id, next(iter(other_member_ids), 0))),
        status_then_undo(lambda: client.delete(f"/api/trees/{tree_id}/")),
    ]
    assert [page["can_leave"], page["can_hand_over"], page["can_delete"]] == [
        status == 204 for status in answers
    ]


def test_the_invitation_refusal_of_the_members_page_is_what_an_invite_answers(
    member: APIClient, member_tree_id: int
) -> None:
    page = member.get(f"/api/trees/{member_tree_id}/members/").json()
    invite = status_then_undo(lambda: member.post(f"/api/trees/{member_tree_id}/invitations/"))
    assert (page["invitation_refusal"], invite) == (None, 201)


def test_a_removed_member_loses_the_tree_and_their_links_while_their_invitees_pass_up(
    client_for: ClientFactory,
) -> None:
    chain = invite_chain(client_for)
    marko = chain.client_by_name["marko"]
    own_tree_id = start_family_tree(marko, "Marko's own tree")
    link = make_invitation(marko, chain.tree_id)
    assert remove(chain, "albert", chain.member_id_by_name["marko"]).status_code == 204
    answers = [
        marko.get(f"/api/trees/{chain.tree_id}/"),
        look_up_invitation(client_for("someone"), link["token"]),
    ]
    assert [(answer.status_code, error_code(answer)) for answer in answers] == [
        (404, "family_tree.not_found"),
        (404, "tree_invitation.not_found"),
    ]
    assert inviter_of(chain, "ivan") == chain.member_id_by_name["lena"]
    assert [card["id"] for card in marko.get("/api/trees/").json()["results"]] == [own_tree_id]


def test_removing_ones_inviter_is_refused_and_changes_no_membership(client_for: ClientFactory) -> None:
    chain = invite_chain(client_for)
    before = memberships_of(chain.tree_id)
    response = remove(chain, "marko", chain.member_id_by_name["lena"])
    assert (response.status_code, error_code(response), memberships_of(chain.tree_id)) == (
        403,
        NOT_BELOW_TO_REMOVE["code"],
        before,
    )


def test_a_member_who_leaves_loses_the_tree_and_their_links_while_their_invitees_pass_to_their_inviter(
    client_for: ClientFactory,
) -> None:
    chain = invite_chain(client_for)
    marko = chain.client_by_name["marko"]
    link = make_invitation(marko, chain.tree_id)
    left = marko.delete(f"/api/trees/{chain.tree_id}/membership/")
    lookup = look_up_invitation(client_for("someone"), link["token"])
    assert (left.status_code, marko.get("/api/trees/").json()["count"]) == (204, 0)
    assert (lookup.status_code, error_code(lookup)) == (404, "tree_invitation.not_found")
    assert inviter_of(chain, "ivan") == chain.member_id_by_name["lena"]


def test_a_member_who_leaves_one_family_tree_stays_the_inviter_of_their_invitees_in_another(
    client_for: ClientFactory,
) -> None:
    chain = invite_chain(client_for)
    marko = chain.client_by_name["marko"]
    own_tree_id = start_family_tree(marko, "Marko's own tree")
    join_tree(marko, client_for("zoran"), own_tree_id)
    before = memberships_of(own_tree_id)
    assert marko.delete(f"/api/trees/{chain.tree_id}/membership/").status_code == 204
    assert memberships_of(own_tree_id) == before


def test_the_creator_may_not_leave_without_handing_the_tree_over(client_for: ClientFactory) -> None:
    chain = invite_chain(client_for)
    response = chain.client_by_name["albert"].delete(f"/api/trees/{chain.tree_id}/membership/")
    assert (response.status_code, error_code(response), error_message(response)) == (
        400,
        "tree_membership.creator_must_hand_over",
        "You are this family tree's creator; hand it to another member before you leave.",
    )


def test_the_creator_hands_the_tree_to_a_direct_invitee_who_takes_his_other_invitees_and_his_links_stop(
    client_for: ClientFactory,
) -> None:
    chain = invite_chain(client_for)
    albert = chain.client_by_name["albert"]
    link = make_invitation(albert, chain.tree_id)
    response = hand_over(albert, chain.tree_id, chain.member_id_by_name["lena"])
    lookup = look_up_invitation(client_for("someone"), link["token"])
    assert (response.status_code, albert.get(f"/api/trees/{chain.tree_id}/").status_code) == (204, 404)
    assert (lookup.status_code, error_code(lookup)) == (404, "tree_invitation.not_found")
    assert [inviter_of(chain, name) for name in ("lena", "marko", "petar")] == [
        None,
        chain.member_id_by_name["lena"],
        chain.member_id_by_name["lena"],
    ]
    assert_one_creator_and_every_inviter_a_member(chain.tree_id)


def test_the_creator_hands_the_tree_to_someone_further_down_who_keeps_his_own_invitees(
    client_for: ClientFactory,
) -> None:
    chain = invite_chain(client_for)
    assert (
        hand_over(chain.client_by_name["albert"], chain.tree_id, chain.member_id_by_name["marko"]).status_code
        == 204
    )
    assert [inviter_of(chain, name) for name in ("marko", "lena", "ivan", "petar")] == [
        None,
        chain.member_id_by_name["marko"],
        chain.member_id_by_name["marko"],
        chain.member_id_by_name["marko"],
    ]
    assert_one_creator_and_every_inviter_a_member(chain.tree_id)


@pytest.mark.parametrize(
    ("hander", "new_creator", "status", "code"),
    [
        pytest.param(
            "lena", "marko", 403, "tree_membership.creator_only", id="a member who is not the creator"
        ),
        pytest.param("albert", "albert", 400, "tree_membership.self_hand_over", id="the creator to himself"),
        pytest.param(
            "albert", None, 404, "tree_membership.not_found", id="the creator to someone outside the tree"
        ),
    ],
)
def test_a_hand_over_is_refused_unless_the_creator_picks_another_member(
    client_for: ClientFactory, hander: str, new_creator: str | None, status: int, code: str
) -> None:
    chain = invite_chain(client_for)
    new_creator_id = (
        member_id_of_an_outsider(client_for) if new_creator is None else chain.member_id_by_name[new_creator]
    )
    response = hand_over(chain.client_by_name[hander], chain.tree_id, new_creator_id)
    assert (response.status_code, error_code(response)) == (status, code)


def test_the_people_a_removed_member_added_stay_in_the_tree(client_for: ClientFactory) -> None:
    chain = invite_chain(client_for)
    lena, albert = chain.client_by_name["lena"], chain.client_by_name["albert"]
    parent, child = add_person(lena, chain.tree_id, "Dragomir"), add_person(lena, chain.tree_id, "Lena")
    link_id = link_parent(lena, chain.tree_id, parent, child)
    add_partnership(lena, chain.tree_id, parent, add_person(lena, chain.tree_id, "Mira"))
    assert put_photo(lena, chain.tree_id, child, random_jpeg(1024)) == 204
    assert remove(chain, "albert", chain.member_id_by_name["lena"]).status_code == 204
    dossier = albert.get(f"/api/trees/{chain.tree_id}/people/{parent}/").json()
    assert (len(dossier["children"]), dossier["children"][0]["link_id"], len(dossier["partnerships"])) == (
        1,
        link_id,
        1,
    )
    assert albert.get(f"/api/trees/{chain.tree_id}/people/{child}/").json()["has_photo"] is True


@pytest.mark.parametrize("route", SHARING_ROUTES)
def test_every_sharing_route_answers_members_only_to_a_guest_in_their_own_sandbox(
    client_for: ClientFactory, route: str
) -> None:
    visitor = guest(client_for, "visit-1")
    response = SHARING_ROUTES[route](visitor, tree_id_of_guest(visitor))
    assert (response.status_code, error_code(response)) == (403, MEMBERS_ONLY)


def remove(chain: InviteChain, remover: str, member_id: int) -> Any:
    return chain.client_by_name[remover].delete(f"/api/trees/{chain.tree_id}/members/{member_id}/")


def member_id_of_an_outsider(client_for: ClientFactory) -> int:
    outsider = member_with_a_family_tree(client_for, "outsider")
    return member_id_of(outsider, outsider.get("/api/trees/").json()["results"][0]["id"])


def row_of(row: dict[str, Any]) -> tuple[int, datetime]:
    return (row["member_id"], datetime.fromisoformat(row["joined_at"]))


def inviter_id_of(chain: InviteChain, inviter_name: str | None) -> int | None:
    return None if inviter_name is None else chain.member_id_by_name[inviter_name]


def hand_over(client: APIClient, tree_id: int, member_id: int) -> Any:
    return client.post(f"/api/trees/{tree_id}/membership/hand-over/", {"member_id": member_id}, format="json")


def inviter_of(chain: InviteChain, name: str) -> int | None:
    membership = TreeMembershipRecord.objects.get(
        tree_id=chain.tree_id, member_id=chain.member_id_by_name[name]
    )
    return membership.inviter_id


def assert_one_creator_and_every_inviter_a_member(tree_id: int) -> None:
    inviter_by_member_id = dict(memberships_of(tree_id))
    creators = [member_id for member_id, inviter_id in inviter_by_member_id.items() if inviter_id is None]
    inviters = {inviter_id for inviter_id in inviter_by_member_id.values() if inviter_id is not None}
    assert (len(creators), inviters <= set(inviter_by_member_id)) == (1, True)
