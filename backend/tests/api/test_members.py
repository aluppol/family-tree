from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import datetime, timedelta
from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.db.models import Value
from django.db.models.functions import Now
from rest_framework.test import APIClient

from family_tree.adapters.persistence.memberships import DjangoTreeMembershipRepository
from family_tree.adapters.persistence.models import (
    FamilyTreeRecord,
    MemberRecord,
    TreeInvitationRecord,
    TreeMembershipRecord,
)
from family_tree.adapters.persistence.people import DjangoPersonRepository
from family_tree.adapters.persistence.trees import DjangoFamilyTreeRepository
from family_tree.domain.enums import Sex
from family_tree.domain.family_trees import FamilyTreeName
from family_tree.domain.identifiers import MemberId, TreeId
from family_tree.domain.people import LifeEvent, PersonProfile
from tests.api.builders import (
    CHAIN_INVITER_BY_NAME,
    InviteChain,
    add_partnership,
    add_person,
    error_code,
    guest,
    invite_chain,
    join_tree,
    link_parent,
    look_up_invitation,
    make_invitation,
    member_id_of,
    member_without_a_name,
    memberships_of,
    people_count,
    put_photo,
    random_jpeg,
    rows_left_of_trees,
)
from tests.concurrency import STILL_WAITING_SECONDS, WAIT_SECONDS, held_open, run_and_close
from tests.conftest import DATABASE, ClientFactory, start_family_tree, tree_id_of_guest

DEMO_PEOPLE = 114
A_YEAR_AND_A_DAY = timedelta(days=366)
A_HUNDRED_DAYS = timedelta(days=100)
CLEANUP = "remove_inactive_members_and_abandoned_trees"
CLEANUP_OUTCOME = (
    "Trees without an active member are deleted; "
    "these members leave the other trees unless they started them."
)
NO_DATA = "Family Tree holds no data for this subject."
MEMBER_DELETED = (
    "Family Tree deleted this member, the family trees where they were alone with everything in them, "
    "their membership in every other family tree and their invitation links. "
    "The people, links, marriages and photos they added stay in those trees for the others."
)
PICKS_NEEDED = "Name the member who takes over each shared family tree this member started."
ADDED_MEANWHILE = PersonProfile(
    given_names="Ada", surname="Meanwhile", sex=Sex.FEMALE, birth=LifeEvent(), death=None, biography=""
)


@dataclass(frozen=True, slots=True, kw_only=True)
class AlbertsTrees:
    chain: InviteChain
    joined_tree_id: int
    dragomir_id: int


REFUSED_HAND_OVERS: dict[str, Callable[[AlbertsTrees], list[str]]] = {
    "no pick": lambda _alberts_trees: [],
    "a pick who is not a member of that tree": lambda alberts_trees: [
        f"{alberts_trees.chain.tree_id}={alberts_trees.dragomir_id}"
    ],
    "the account as its own pick": lambda alberts_trees: [
        f"{alberts_trees.chain.tree_id}={alberts_trees.chain.member_id_by_name['albert']}"
    ],
    "a pick for a tree the account did not start": lambda alberts_trees: [
        f"{alberts_trees.chain.tree_id}={alberts_trees.chain.member_id_by_name['lena']}",
        f"{alberts_trees.joined_tree_id}={alberts_trees.dragomir_id}",
    ],
}


def test_a_members_visits_record_their_activity_once_a_day(member: APIClient, member_tree_id: int) -> None:
    member.get("/api/me/")
    first_visit = activity_of("member-one")
    member.get(f"/api/trees/{member_tree_id}/")
    assert (first_visit[0] is not None, first_visit[1]) == (True, False)
    assert activity_of("member-one") == first_visit


def test_a_guest_visit_records_no_activity(client_for: ClientFactory) -> None:
    guest(client_for, "visit-1").get("/api/me/")
    assert MemberRecord.objects.count() == 0


def test_an_administrators_visit_marks_the_member(client_for: ClientFactory) -> None:
    start_family_tree(client_for("administrator-one"), "Family tree")
    unmarked = activity_of("administrator-one")[1]
    client_for("administrator-one", roles=("USER", "ADMIN")).get("/api/me/")
    last_active_at, was_seen_as_administrator = activity_of("administrator-one")
    assert (unmarked, last_active_at is not None, was_seen_as_administrator) == (False, True, True)


@pytest.mark.parametrize("roles", [("USER",), ("USER", "ADMIN")])
def test_a_migrated_members_first_request_writes_their_full_name(
    client_for: ClientFactory, roles: tuple[str, ...]
) -> None:
    migrated_member_active_today("migrated-one")
    client_for("migrated-one", roles=roles).get("/api/me/")
    assert MemberRecord.objects.get(subject="migrated-one").full_name == "Migrated-One Tester"


def test_inactive_members_lists_long_absent_members_only(
    client_for: ClientFactory, member: APIClient, administrator: APIClient
) -> None:
    trees_to_start = (
        (client_for("absent"), "Absent member's tree"),
        (member, "Family tree"),
        (administrator, "Administrator's tree"),
    )
    for client, name in trees_to_start:
        start_family_tree(client, name)
    guest(client_for, "visit-1").get("/api/me/")
    absent_since = absent_for_a_year_and_a_day("absent")
    absent_for_a_year_and_a_day("administrator-one")
    assert run("inactive_members", "365") == [
        "Members: 3.",
        "Inactive for at least 365 day(s): 1.",
        f"absent  last active {absent_since:%Y-%m-%d}",
    ]


def test_removing_inactive_members_keeps_everyone_else(
    client_for: ClientFactory, member: APIClient, member_tree_id: int, administrator: APIClient
) -> None:
    absent, visitor = client_for("absent"), guest(client_for, "visit-1")
    absent_tree_id = start_family_tree(absent, "Absent member's tree")
    kept_trees = (
        (member, member_tree_id),
        (administrator, start_family_tree(administrator, "Administrator's tree")),
        (visitor, tree_id_of_guest(visitor)),
    )
    for client, tree_id in ((absent, absent_tree_id), *kept_trees):
        add_person(client, tree_id, "Kept until now")
    absent_since = absent_for_a_year_and_a_day("absent")
    absent_for_a_year_and_a_day("administrator-one")
    assert run(CLEANUP, "365") == [
        f"Inactive for at least 365 day(s): 1. {CLEANUP_OUTCOME}",
        f"absent  last active {absent_since:%Y-%m-%d}",
    ]
    assert (
        absent.get(f"/api/trees/{absent_tree_id}/").status_code,
        rows_left_of_trees([absent_tree_id]),
    ) == (
        404,
        {},
    )
    assert [people_count(client, tree_id) for client, tree_id in kept_trees] == [1, 1, DEMO_PEOPLE + 1]


def test_the_cleanup_deletes_a_tree_whose_every_member_is_inactive_with_everything_in_it(
    client_for: ClientFactory,
) -> None:
    chain = invite_chain(client_for)
    fill_with_everything(chain.client_by_name["marko"], chain.tree_id)
    for name in chain.client_by_name:
        absent_for_a_year_and_a_day(name)
    run(CLEANUP, "365")
    assert (rows_left_of_trees([chain.tree_id]), member_subjects()) == ({}, [])


def test_inactive_members_leave_a_tree_with_an_active_member_and_their_invitees_pass_up_past_both(
    client_for: ClientFactory,
) -> None:
    chain = invite_chain(client_for)
    links = [make_invitation(chain.client_by_name[name], chain.tree_id) for name in ("lena", "marko")]
    for name in ("lena", "marko"):
        absent_for_a_year_and_a_day(name)
    run(CLEANUP, "365")
    assert (inviter_name_by_member_name(chain), member_subjects()) == (
        {"albert": None, "ivan": "albert", "petar": "albert"},
        ["albert", "ivan", "petar"],
    )
    lookups = [look_up_invitation(chain.client_by_name["petar"], link["token"]) for link in links]
    assert [(lookup.status_code, error_code(lookup)) for lookup in lookups] == [
        (404, "tree_invitation.not_found"),
        (404, "tree_invitation.not_found"),
    ]


def test_an_inactive_creator_stays_the_creator_of_a_tree_with_an_active_member(
    client_for: ClientFactory,
) -> None:
    chain = invite_chain(client_for)
    own_tree_id = start_family_tree(chain.client_by_name["albert"], "Albert's own tree")
    absent_for_a_year_and_a_day("albert")
    run(CLEANUP, "365")
    assert inviter_name_by_member_name(chain) == {"albert": None, **CHAIN_INVITER_BY_NAME}
    assert (rows_left_of_trees([own_tree_id]), member_subjects()) == (
        {},
        ["albert", "ivan", "lena", "marko", "petar"],
    )


def test_an_inactive_member_who_leaves_one_tree_keeps_the_tree_they_started_its_chain_and_its_links(
    client_for: ClientFactory,
) -> None:
    chain = invite_chain(client_for)
    client_by_name = {"lena": chain.client_by_name["lena"]} | {
        name: client_for(name) for name in ("zoran", "nada", "ana")
    }
    own_tree_id = start_family_tree(client_by_name["lena"], "Lena's own tree")
    for name, inviter_name in {"zoran": "lena", "nada": "lena", "ana": "zoran"}.items():
        join_tree(client_by_name[inviter_name], client_by_name[name], own_tree_id)
    member_id_by_name = {name: member_id_of(client, own_tree_id) for name, client in client_by_name.items()}
    link = make_invitation(client_by_name["lena"], own_tree_id)
    for name in ("lena", "zoran"):
        absent_for_a_year_and_a_day(name)
    run(CLEANUP, "365")
    lookup = look_up_invitation(client_for("someone"), link["token"])
    assert (dict(memberships_of(own_tree_id)), lookup.status_code) == (
        {
            member_id_by_name["lena"]: None,
            member_id_by_name["nada"]: member_id_by_name["lena"],
            member_id_by_name["ana"]: member_id_by_name["lena"],
        },
        200,
    )


def test_invitees_pass_up_past_inactive_inviters_to_the_first_who_stays_in_the_same_tree(
    client_for: ClientFactory,
) -> None:
    chain = invite_chain(client_for)
    zoran = client_for("zoran")
    join_tree(chain.client_by_name["ivan"], zoran, chain.tree_id)
    zoran_id = member_id_of(zoran, chain.tree_id)
    nada = client_for("nada")
    nadas_tree_id = start_family_tree(nada, "Nada's tree")
    join_tree(nada, chain.client_by_name["marko"], nadas_tree_id)
    for name in ("lena", "marko", "ivan"):
        absent_for_a_year_and_a_day(name)
    run(CLEANUP, "365")
    assert dict(memberships_of(chain.tree_id)) == {
        chain.member_id_by_name["albert"]: None,
        chain.member_id_by_name["petar"]: chain.member_id_by_name["albert"],
        zoran_id: chain.member_id_by_name["albert"],
    }


def test_a_member_inactive_for_fewer_days_than_asked_stays_and_takes_the_invitees_of_one_who_goes(
    client_for: ClientFactory,
) -> None:
    chain = invite_chain(client_for)
    MemberRecord.objects.filter(subject="lena").update(last_active_at=Now() - Value(A_HUNDRED_DAYS))
    absent_for_a_year_and_a_day("marko")
    run(CLEANUP, "365")
    assert inviter_name_by_member_name(chain) == {
        "albert": None,
        "lena": "albert",
        "ivan": "lena",
        "petar": "albert",
    }


def test_the_cleanup_never_deletes_a_family_tree_without_members(client_for: ClientFactory) -> None:
    tree_without_members = DjangoFamilyTreeRepository(DATABASE).add_tree(FamilyTreeName("Legacy tree"))
    start_family_tree(client_for("absent"), "Absent member's tree")
    absent_for_a_year_and_a_day("absent")
    run(CLEANUP, "365")
    assert (FamilyTreeRecord.objects.filter(id=tree_without_members.id).exists(), member_subjects()) == (
        True,
        [],
    )


@pytest.mark.parametrize("command", ["inactive_members", CLEANUP])
def test_an_inactivity_period_under_a_day_is_refused(command: str) -> None:
    with pytest.raises(CommandError, match=r"^An inactivity period is at least one day\.$"):
        call_command(command, "0", stdout=StringIO())


def test_removing_an_account_deletes_the_trees_where_it_is_alone_with_everything_in_them(
    client_for: ClientFactory,
) -> None:
    lena = client_for("lena")
    tree_ids = [start_family_tree(lena, name) for name in ("Lena's tree", "Lena's second tree")]
    fill_with_everything(lena, tree_ids[0])
    assert run("remove_member_account", "lena") == [MEMBER_DELETED]
    assert (rows_left_of_trees(tree_ids), member_subjects()) == ({}, [])


def test_removing_an_account_ends_its_other_memberships_passes_its_invitees_up_and_stops_its_links(
    client_for: ClientFactory,
) -> None:
    chain = invite_chain(client_for)
    link = make_invitation(chain.client_by_name["lena"], chain.tree_id)
    assert run("remove_member_account", "lena") == [MEMBER_DELETED]
    lookup = look_up_invitation(chain.client_by_name["petar"], link["token"])
    assert inviter_name_by_member_name(chain) == {
        "albert": None,
        "marko": "albert",
        "ivan": "marko",
        "petar": "albert",
    }
    assert (lookup.status_code, error_code(lookup), member_subjects()) == (
        404,
        "tree_invitation.not_found",
        ["albert", "ivan", "marko", "petar"],
    )


def test_a_shared_tree_the_removed_account_started_passes_to_the_picked_member(
    client_for: ClientFactory,
) -> None:
    chain = invite_chain(client_for)
    own_tree_id = start_family_tree(chain.client_by_name["albert"], "Albert's own tree")
    hand_over = f"{chain.tree_id}={chain.member_id_by_name['marko']}"
    assert run("remove_member_account", "albert", "--hand-over", hand_over) == [MEMBER_DELETED]
    assert inviter_name_by_member_name(chain) == {
        "lena": "marko",
        "marko": None,
        "ivan": "marko",
        "petar": "marko",
    }
    assert (rows_left_of_trees([own_tree_id]), member_subjects()) == ({}, ["ivan", "lena", "marko", "petar"])


@pytest.mark.parametrize("refused_hand_over", REFUSED_HAND_OVERS)
def test_removing_an_account_needs_another_member_picked_for_exactly_each_shared_tree_it_started(
    client_for: ClientFactory, refused_hand_over: str
) -> None:
    alberts_trees = trees_of_albert(client_for)
    before = database_rows()
    hand_overs = REFUSED_HAND_OVERS[refused_hand_over](alberts_trees)
    printed, refusal = run_refused("remove_member_account", "albert", *hand_over_arguments(hand_overs))
    assert (refusal, database_rows()) == (PICKS_NEEDED, before)
    assert printed == [
        f'Family tree {alberts_trees.chain.tree_id} "Семья Лены":',
        *(
            f"  member {alberts_trees.chain.member_id_by_name[name]}  {name.title()} Tester"
            for name in CHAIN_INVITER_BY_NAME
        ),
    ]


def test_a_member_without_a_full_name_is_listed_as_such_among_the_members_to_pick(
    client_for: ClientFactory,
) -> None:
    albert, lena = client_for("albert"), member_without_a_name("lena")
    tree_id = start_family_tree(albert, "Семья Лены")
    join_tree(albert, lena, tree_id)
    lena_id = member_id_of(lena, tree_id)
    printed, refusal = run_refused("remove_member_account", "albert")
    assert (printed, refusal) == (
        [f'Family tree {tree_id} "Семья Лены":', f"  member {lena_id}  (no full name)"],
        PICKS_NEEDED,
    )


def test_removing_an_account_without_member_data_says_so_and_changes_nothing(
    client_for: ClientFactory,
) -> None:
    start_family_tree(client_for("lena"), "Lena's tree")
    before = database_rows()
    assert run("remove_member_account", "never-seen") == [NO_DATA]
    assert database_rows() == before


@pytest.mark.parametrize(
    ("hand_overs", "refusal"),
    [
        pytest.param(["7"], "Write each hand-over as TREE_ID=MEMBER_ID, not '7'.", id="no member"),
        pytest.param(["7="], "Write each hand-over as TREE_ID=MEMBER_ID, not '7='.", id="an empty member"),
        pytest.param(["=8"], "Write each hand-over as TREE_ID=MEMBER_ID, not '=8'.", id="an empty tree"),
        pytest.param(["x=8"], "Write each hand-over as TREE_ID=MEMBER_ID, not 'x=8'.", id="a tree word"),
        pytest.param(["0=8"], "Write each hand-over as TREE_ID=MEMBER_ID, not '0=8'.", id="tree id 0"),
        pytest.param(["7=08"], "Write each hand-over as TREE_ID=MEMBER_ID, not '7=08'.", id="a leading zero"),
        pytest.param(["7=8=9"], "Write each hand-over as TREE_ID=MEMBER_ID, not '7=8=9'.", id="two signs"),
        pytest.param(["7=8", "7=9"], "Family tree 7 has more than one hand-over.", id="one tree twice"),
    ],
)
def test_hand_overs_not_written_as_one_tree_id_equals_member_id_per_tree_are_refused(
    hand_overs: list[str], refusal: str
) -> None:
    with pytest.raises(CommandError) as raised:
        call_command("remove_member_account", "lena", *hand_over_arguments(hand_overs), stdout=StringIO())
    assert str(raised.value) == refusal


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("busy_tree_name", "people_left_in_the_shared_tree"),
    [
        pytest.param("Lena's tree", 0, id="the tree where she is alone"),
        pytest.param("Семья Лены", 1, id="the tree she shares"),
    ],
)
def test_removing_an_account_waits_for_a_change_in_progress_in_each_of_its_trees(
    client_for: ClientFactory, busy_tree_name: str, people_left_in_the_shared_tree: int
) -> None:
    albert, lena = client_for("albert"), client_for("lena")
    tree_id_by_name = {
        "Lena's tree": start_family_tree(lena, "Lena's tree"),
        "Семья Лены": start_family_tree(albert, "Семья Лены"),
    }
    join_tree(albert, lena, tree_id_by_name["Семья Лены"])
    with ThreadPoolExecutor(max_workers=1) as removals:
        with held_open(lambda: add_a_person_while_locked(TreeId(tree_id_by_name[busy_tree_name]))):
            removal = removals.submit(run_and_close, lambda: run("remove_member_account", "lena"))
            assert not wait([removal], timeout=STILL_WAITING_SECONDS).done
        assert removal.result(timeout=WAIT_SECONDS) == [MEMBER_DELETED]
    assert (
        rows_left_of_trees([tree_id_by_name["Lena's tree"]]),
        people_count(albert, tree_id_by_name["Семья Лены"]),
        member_subjects(),
    ) == ({}, people_left_in_the_shared_tree, ["albert"])


def activity_of(subject: str) -> tuple[datetime | None, bool]:
    record = MemberRecord.objects.get(subject=subject)
    return record.last_active_at, record.was_seen_as_administrator


def migrated_member_active_today(subject: str) -> None:
    member_record = MemberRecord.objects.create(subject=subject, full_name=None, last_active_at=Now())
    tree = DjangoFamilyTreeRepository("default").add_tree(FamilyTreeName("Family tree"))
    DjangoTreeMembershipRepository("default").add_membership(
        tree.id, MemberId(member_record.id), inviter_id=None, home_person_id=None
    )


def absent_for_a_year_and_a_day(subject: str) -> datetime:
    members = MemberRecord.objects.filter(subject=subject)
    members.update(last_active_at=Now() - Value(A_YEAR_AND_A_DAY))
    last_active_at = members.get().last_active_at
    assert last_active_at is not None
    return last_active_at


def run(command: str, *arguments: str) -> list[str]:
    output = StringIO()
    call_command(command, *arguments, stdout=output)
    return output.getvalue().splitlines()


def fill_with_everything(client: APIClient, tree_id: int) -> None:
    first, second = add_person(client, tree_id, "Ann"), add_person(client, tree_id, "Bob")
    link_parent(client, tree_id, first, second)
    add_partnership(client, tree_id, first, second)
    assert put_photo(client, tree_id, first, random_jpeg(1024)) == 204
    client.put(f"/api/trees/{tree_id}/home-person/", {"person_id": first}, format="json")
    make_invitation(client, tree_id)


def member_subjects() -> list[str]:
    return sorted(MemberRecord.objects.values_list("subject", flat=True))


def inviter_name_by_member_name(chain: InviteChain) -> dict[str, str | None]:
    name_by_member_id = {member_id: name for name, member_id in chain.member_id_by_name.items()}
    return {
        name_by_member_id[member_id]: None if inviter_id is None else name_by_member_id[inviter_id]
        for member_id, inviter_id in memberships_of(chain.tree_id)
    }


def trees_of_albert(client_for: ClientFactory) -> AlbertsTrees:
    chain = invite_chain(client_for)
    dragomir = client_for("dragomir")
    joined_tree_id = start_family_tree(dragomir, "Dragomir's family")
    join_tree(dragomir, chain.client_by_name["albert"], joined_tree_id)
    return AlbertsTrees(
        chain=chain, joined_tree_id=joined_tree_id, dragomir_id=member_id_of(dragomir, joined_tree_id)
    )


def database_rows() -> dict[str, list[tuple[object, ...]]]:
    return {
        "family_tree": list(FamilyTreeRecord.objects.order_by("id").values_list("id", "name")),
        "member": list(MemberRecord.objects.order_by("id").values_list("id", "subject")),
        "tree_membership": list(
            TreeMembershipRecord.objects.order_by("tree_id", "member_id").values_list(
                "tree_id", "member_id", "inviter_id"
            )
        ),
        "tree_invitation": list(TreeInvitationRecord.objects.order_by("id").values_list("id", "inviter_id")),
    }


def run_refused(command: str, *arguments: str) -> tuple[list[str], str]:
    output = StringIO()
    with pytest.raises(CommandError) as raised:
        call_command(command, *arguments, stdout=output)
    return output.getvalue().splitlines(), str(raised.value)


def hand_over_arguments(hand_overs: list[str]) -> list[str]:
    return [argument for hand_over in hand_overs for argument in ("--hand-over", hand_over)]


def add_a_person_while_locked(tree_id: TreeId) -> None:
    DjangoFamilyTreeRepository(DATABASE).lock(tree_id)
    DjangoPersonRepository(DATABASE).add(tree_id, ADDED_MEANWHILE)
