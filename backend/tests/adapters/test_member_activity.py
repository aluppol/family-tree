from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import replace
from datetime import datetime, timedelta

import pytest
from django.db import connections

from family_tree.adapters.persistence.members import DjangoMemberRepository
from family_tree.adapters.persistence.memberships import DjangoTreeMembershipRepository
from family_tree.adapters.persistence.meter import PostgresFamilyTreeMeter
from family_tree.adapters.persistence.models import MemberRecord, TreeMembershipRecord
from family_tree.adapters.persistence.people import DjangoPersonRepository
from family_tree.adapters.persistence.photos import DjangoPhotoStore
from family_tree.adapters.persistence.relationships import DjangoParentLinkRepository
from family_tree.adapters.persistence.trees import DjangoFamilyTreeRepository
from family_tree.dependencies import container
from family_tree.domain.enums import ParentLinkKind, Role, Sex, UsageMeasure
from family_tree.domain.errors import NotFound
from family_tree.domain.family_trees import SANDBOX_NAME, FamilyTreeName, Principal
from family_tree.domain.identifiers import MemberId, TreeId
from family_tree.domain.members import InactivityPeriod, MemberActivity
from family_tree.domain.people import LifeEvent, PersonProfile
from family_tree.domain.photos import photo_from_bytes
from tests.api.builders import random_jpeg
from tests.concurrency import STILL_WAITING_SECONDS, WAIT_SECONDS, held_open, run_and_commit

DATABASE = "default"
MONTH = InactivityPeriod(30)
A_DAY = timedelta(days=1)
A_MINUTE = timedelta(minutes=1)
LONG_AGO = timedelta(days=31)
PHOTO_BYTES = 1_000
LANDSCAPE_MEMBERS = ("long gone", "a month gone", "not quite a month", "recent", "albert", "untracked")


def member(subject: str) -> Principal:
    return Principal(
        subject=subject,
        session_id=f"{subject} session",
        username=f"{subject}.login",
        display_name=f"{subject} display",
        full_name=f"{subject.title()} Member",
        roles=frozenset({Role.USER}),
    )


@pytest.mark.django_db
def test_a_first_activity_stamps_the_member_with_the_database_clock() -> None:
    new_member_tree("ann")
    before = database_clock()
    activity().record_activity(member("ann"))
    last_active_at, was_seen_as_administrator = activity_of("ann")
    assert (before <= last_active_at <= database_clock(), was_seen_as_administrator) == (True, False)


@pytest.mark.django_db
def test_activity_is_written_at_most_once_a_day() -> None:
    new_member_tree("ann")
    activity().record_activity(member("ann"))
    first = activity_of("ann")
    activity().record_activity(member("ann"))
    assert activity_of("ann") == first
    yesterday = set_last_active("ann", database_clock() - A_DAY)
    activity().record_activity(member("ann"))
    assert activity_of("ann")[0] >= start_of_today() > yesterday


@pytest.mark.django_db
def test_activity_already_recorded_since_midnight_is_kept() -> None:
    new_member_tree("ann")
    activity().record_activity(member("ann"))
    midnight = set_last_active("ann", start_of_today())
    activity().record_activity(member("ann"))
    assert activity_of("ann") == (midnight, False)


@pytest.mark.django_db
def test_an_administrator_is_marked_and_stays_marked() -> None:
    new_member_tree("albert")
    activity().record_administrator_activity(member("albert"))
    assert activity_of("albert")[1] is True
    set_last_active("albert", database_clock() - A_DAY)
    activity().record_activity(member("albert"))
    assert activity_of("albert")[1] is True


@pytest.mark.django_db
def test_an_administrator_already_active_today_is_marked_at_once() -> None:
    new_member_tree("promoted")
    activity().record_activity(member("promoted"))
    activity().record_administrator_activity(member("promoted"))
    assert activity_of("promoted")[1] is True


@pytest.mark.django_db
def test_recording_activity_touches_only_that_members_row() -> None:
    new_member_tree("ann")
    new_member_tree("bob")
    DjangoFamilyTreeRepository(DATABASE).add_sandbox_tree(SANDBOX_NAME, "ann")
    activity().record_administrator_activity(member("ann"))
    assert [last_active_at_of(subject) is None for subject in ("ann", "bob")] == [False, True]
    assert activity().count_members() == 2


@pytest.mark.django_db
def test_a_full_name_is_written_with_the_activity_and_again_whenever_it_changes_that_day() -> None:
    new_member_tree("ann")
    full_names = ("Ann Member", "Ann Member", "Ann Married-Name", None)
    assert [full_name_after(replace(member("ann"), full_name=full_name)) for full_name in full_names] == list(
        full_names
    )


@pytest.mark.django_db
def test_a_subject_without_a_member_row_is_not_found_by_lookup_or_lock() -> None:
    with pytest.raises(NotFound) as by_subject:
        activity().get_by_subject("nobody")
    with pytest.raises(NotFound) as by_lock:
        activity().lock(MemberId(404))
    with pytest.raises(NotFound) as by_id:
        activity().get(MemberId(404))
    assert [(error.value.code, error.value.message) for error in (by_subject, by_lock, by_id)] == [
        ("member.not_found", "This member is not known."),
        ("member.not_found", "This member is not known."),
        ("member.not_found", "This member is not known."),
    ]


@pytest.mark.django_db
def test_only_members_long_inactive_and_never_seen_as_administrators_are_listed() -> None:
    long_inactive = inactive_landscape()
    assert activity().list_inactive_members(MONTH) == [
        MemberActivity(subject=subject, last_active_at=moment) for subject, moment in long_inactive.items()
    ]
    assert activity().count_members() == len(LANDSCAPE_MEMBERS)


@pytest.mark.django_db
def test_removing_inactive_members_removes_their_trees_with_everything_in_them() -> None:
    long_inactive = inactive_landscape()
    gone = [existing_tree_of(subject) for subject in long_inactive]
    for tree in gone:
        fill(tree)
    container().memberships.remove_inactive_members_and_abandoned_trees(MONTH)
    assert [tree_of(subject) for subject in long_inactive] == [None, None]
    assert [usage(tree, measure) for tree in gone for measure in UsageMeasure] == [0] * 6
    assert activity().list_inactive_members(MONTH) == []
    assert activity().count_members() == len(LANDSCAPE_MEMBERS) - len(long_inactive)
    assert DjangoFamilyTreeRepository(DATABASE).find_sandbox_of("long gone") is not None


@pytest.mark.django_db(transaction=True)
def test_removal_waits_for_a_change_in_progress_and_removes_that_tree_too() -> None:
    tree = new_member_tree("busy")
    set_last_active("busy", database_clock() - LONG_AGO)
    with ThreadPoolExecutor(max_workers=1) as removals:
        with held_open(lambda: lock_and_fill(tree)):
            removal = removals.submit(
                run_and_commit,
                lambda: container().memberships.remove_inactive_members_and_abandoned_trees(MONTH),
            )
            assert not wait([removal], timeout=STILL_WAITING_SECONDS).done
        removal.result(timeout=WAIT_SECONDS)
    assert (tree_of("busy"), usage(tree, UsageMeasure.PEOPLE)) == (None, 0)


@pytest.mark.django_db(transaction=True)
def test_a_member_who_returns_while_the_removal_waits_keeps_the_tree() -> None:
    tree = new_member_tree("returning")
    set_last_active("returning", database_clock() - LONG_AGO)
    with ThreadPoolExecutor(max_workers=1) as removals:
        with held_open(lambda: activity().record_activity(member("returning"))):
            removal = removals.submit(
                run_and_commit,
                lambda: container().memberships.remove_inactive_members_and_abandoned_trees(MONTH),
            )
            assert not wait([removal], timeout=STILL_WAITING_SECONDS).done
        removal.result(timeout=WAIT_SECONDS)
    assert tree_of("returning") == tree


def inactive_landscape() -> dict[str, datetime]:
    now = transaction_clock()
    for subject in LANDSCAPE_MEMBERS:
        new_member_tree(subject)
    long_gone = set_last_active("long gone", now - LONG_AGO)
    a_month_gone = set_last_active("a month gone", now - timedelta(days=30))
    set_last_active("not quite a month", now - timedelta(days=30) + A_MINUTE)
    set_last_active("recent", now - A_DAY)
    activity().record_administrator_activity(member("albert"))
    set_last_active("albert", now - LONG_AGO)
    DjangoFamilyTreeRepository(DATABASE).add_sandbox_tree(SANDBOX_NAME, "long gone")
    return {"long gone": long_gone, "a month gone": a_month_gone}


def activity() -> DjangoMemberRepository:
    return DjangoMemberRepository(DATABASE)


def new_member_tree(subject: str) -> TreeId:
    member_record = MemberRecord.objects.using(DATABASE).create(subject=subject)
    tree = DjangoFamilyTreeRepository(DATABASE).add_tree(FamilyTreeName(f"{subject.title()}'s tree"))
    DjangoTreeMembershipRepository(DATABASE).add_membership(
        tree.id, MemberId(member_record.id), inviter_id=None, home_person_id=None
    )
    return tree.id


def tree_of(subject: str) -> TreeId | None:
    memberships = TreeMembershipRecord.objects.using(DATABASE).filter(member__subject=subject)
    tree_id = memberships.values_list("tree_id", flat=True).first()
    return None if tree_id is None else TreeId(tree_id)


def existing_tree_of(subject: str) -> TreeId:
    tree_id = tree_of(subject)
    assert tree_id is not None
    return tree_id


def last_active_at_of(subject: str) -> datetime | None:
    return MemberRecord.objects.using(DATABASE).get(subject=subject).last_active_at


def activity_of(subject: str) -> tuple[datetime, bool]:
    record = MemberRecord.objects.using(DATABASE).get(subject=subject)
    assert record.last_active_at is not None
    return record.last_active_at, record.was_seen_as_administrator


def full_name_after(principal: Principal) -> str | None:
    activity().record_activity(principal)
    return MemberRecord.objects.using(DATABASE).get(subject=principal.subject).full_name


def set_last_active(subject: str, moment: datetime) -> datetime:
    MemberRecord.objects.using(DATABASE).filter(subject=subject).update(last_active_at=moment)
    return moment


def database_clock() -> datetime:
    return scalar("SELECT statement_timestamp()")


def transaction_clock() -> datetime:
    return scalar("SELECT transaction_timestamp()")


def start_of_today() -> datetime:
    return scalar("SELECT date_trunc('day', statement_timestamp())")


def scalar(sql: str) -> datetime:
    with connections[DATABASE].cursor() as cursor:
        cursor.execute(sql)
        [(moment,)] = cursor.fetchall()
    assert isinstance(moment, datetime)
    return moment


def fill(tree_id: TreeId) -> None:
    profile = PersonProfile(
        given_names="Ada", surname="Gone", sex=Sex.FEMALE, birth=LifeEvent(), death=None, biography=""
    )
    parent, child = DjangoPersonRepository(DATABASE).add_many(tree_id, [profile, profile])
    DjangoParentLinkRepository(DATABASE).add(tree_id, parent.id, child.id, ParentLinkKind.BIRTH)
    DjangoPhotoStore(DATABASE).save(tree_id, parent.id, photo_from_bytes(random_jpeg(PHOTO_BYTES)))
    TreeMembershipRecord.objects.using(DATABASE).filter(tree_id=tree_id).update(home_person_id=child.id)


def lock_and_fill(tree_id: TreeId) -> None:
    DjangoFamilyTreeRepository(DATABASE).lock(tree_id)
    fill(tree_id)


def usage(tree_id: TreeId, measure: UsageMeasure) -> int:
    return PostgresFamilyTreeMeter(DATABASE).usage(tree_id, measure)
