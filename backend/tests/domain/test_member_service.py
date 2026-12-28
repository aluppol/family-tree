from datetime import UTC, datetime
from typing import Any
from unittest.mock import call, create_autospec

import pytest

from family_tree.domain.enums import Role
from family_tree.domain.errors import InvalidInput
from family_tree.domain.family_trees import Principal
from family_tree.domain.members import InactivityPeriod, MemberActivity
from family_tree.domain.ports import MemberRepository
from family_tree.domain.services.members import MemberService
from tests.domain.journals import JournaledUnitOfWork, journaled

MONTH = InactivityPeriod(30)


def principal(roles: frozenset[Role]) -> Principal:
    return Principal(
        subject="subject-1",
        session_id="session-1",
        username="user",
        display_name="User",
        full_name="Ursula User",
        roles=roles,
    )


def service_with(journal: list[str], members: Any) -> MemberService:
    return MemberService(unit_of_work=JournaledUnitOfWork(journal), members=members)


@pytest.mark.parametrize(
    ("roles", "recorded"),
    [
        (frozenset({Role.USER}), ["record_activity"]),
        (frozenset({Role.ADMIN}), ["record_administrator_activity"]),
        (frozenset({Role.USER, Role.ADMIN}), ["record_administrator_activity"]),
        (frozenset({Role.GUEST}), []),
    ],
)
def test_only_members_have_their_activity_recorded(roles: frozenset[Role], recorded: list[str]) -> None:
    members = create_autospec(MemberRepository, instance=True)
    member = principal(roles)
    service_with([], members).record_activity(member)
    assert members.method_calls == [getattr(call, name)(member) for name in recorded]


@pytest.mark.parametrize(
    ("roles", "journal"),
    [
        (frozenset({Role.USER}), ["begin", "record_activity", "commit", "end"]),
        (frozenset({Role.GUEST}), []),
    ],
)
def test_a_members_activity_is_recorded_inside_a_committed_unit_of_work(
    roles: frozenset[Role], journal: list[str]
) -> None:
    written: list[str] = []
    members = journaled(MemberRepository, written, "record_activity")
    service_with(written, members).record_activity(principal(roles))
    assert written == journal


def test_members_and_their_inactivity_are_read_from_the_repository() -> None:
    members = create_autospec(MemberRepository, instance=True)
    absent = MemberActivity(subject="absent", last_active_at=datetime(2025, 1, 2, tzinfo=UTC))
    members.list_inactive_members.return_value = [absent]
    members.count_members.return_value = 3
    service = service_with([], members)
    assert (service.count_members(), service.list_inactive_members(MONTH)) == (3, [absent])
    assert members.method_calls == [call.count_members(), call.list_inactive_members(MONTH)]


@pytest.mark.parametrize("days", [0, -1])
def test_an_inactivity_period_is_at_least_one_day(days: int) -> None:
    with pytest.raises(InvalidInput) as raised:
        InactivityPeriod(days)
    assert (raised.value.code, raised.value.message) == (
        "members.period_too_short",
        "An inactivity period is at least one day.",
    )


def test_a_one_day_inactivity_period_is_allowed() -> None:
    assert InactivityPeriod(1).days == 1
