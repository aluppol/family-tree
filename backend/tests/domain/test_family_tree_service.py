from types import TracebackType
from typing import Any, Self
from unittest.mock import call, create_autospec

import pytest

from family_tree.domain.allowances import MEGABYTE
from family_tree.domain.enums import Sex, UsageMeasure
from family_tree.domain.errors import InvalidInput, RuleViolation
from family_tree.domain.family_trees import FamilyTree, FamilyTreeName
from family_tree.domain.identifiers import TreeId
from family_tree.domain.interchange import NOTHING_SKIPPED, InterchangeDocument, InterchangePerson
from family_tree.domain.people import LifeEvent, PersonProfile
from family_tree.domain.ports import (
    FamilyTreeMeter,
    FamilyTreeRepository,
    MemberRepository,
    PersonRepository,
    TreeMembershipRepository,
)
from family_tree.domain.services.family_trees import FamilyTreeService

MEMBER_TREE = FamilyTree(id=TreeId(7), name=FamilyTreeName("Семья Лены"), is_sandbox=False)
SANDBOX = FamilyTree(id=TreeId(7), name=FamilyTreeName("Rulers of Russia"), is_sandbox=True)
EVERY_MEASURE = [UsageMeasure.PEOPLE, UsageMeasure.RELATIONSHIPS, UsageMeasure.STORED_BYTES]
ONE_PERSON = InterchangeDocument(
    people=(
        InterchangePerson(
            key="@I1@",
            profile=PersonProfile(
                given_names="Ada",
                surname="Byron",
                sex=Sex.UNKNOWN,
                birth=LifeEvent(),
                death=None,
                biography="",
            ),
        ),
    ),
    parent_links=(),
    partnerships=(),
    skipped=NOTHING_SKIPPED,
)


class PassThroughUnitOfWork:
    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    def commit(self) -> None:
        return None


def service_with(
    trees: FamilyTreeRepository, meter: FamilyTreeMeter, non_administrator_count: int = 1
) -> FamilyTreeService:
    memberships = create_autospec(TreeMembershipRepository, instance=True)
    memberships.count_non_administrators.return_value = non_administrator_count
    return FamilyTreeService(
        unit_of_work=PassThroughUnitOfWork(),
        trees=trees,
        memberships=memberships,
        members=create_autospec(MemberRepository, instance=True),
        people=create_autospec(PersonRepository, instance=True),
        meter=meter,
    )


def meter_reading(amount: int) -> Any:
    meter = create_autospec(FamilyTreeMeter, instance=True)
    meter.usage.return_value = amount
    return meter


def test_locking_a_family_tree_locks_it_by_its_id() -> None:
    trees = create_autospec(FamilyTreeRepository, instance=True)
    service_with(trees, meter_reading(0)).lock(SANDBOX)
    trees.lock.assert_called_once_with(TreeId(7))


@pytest.mark.parametrize(
    ("tree", "non_administrator_count", "measures"),
    [
        (MEMBER_TREE, 1, EVERY_MEASURE),
        (MEMBER_TREE, 0, [UsageMeasure.PEOPLE]),
        (SANDBOX, 0, EVERY_MEASURE),
    ],
)
def test_only_what_the_allowance_limits_is_measured(
    tree: FamilyTree, non_administrator_count: int, measures: list[UsageMeasure]
) -> None:
    meter = meter_reading(0)
    trees = create_autospec(FamilyTreeRepository, instance=True)
    service_with(trees, meter, non_administrator_count).ensure_within_allowance(tree)
    assert meter.usage.call_args_list == [call(TreeId(7), measure) for measure in measures]


def test_a_tree_past_its_allowance_is_refused() -> None:
    service = service_with(create_autospec(FamilyTreeRepository, instance=True), meter_reading(2_001))
    with pytest.raises(RuleViolation, match="at most 2,000 people"):
        service.ensure_within_allowance(MEMBER_TREE)


def test_a_tree_of_administrators_only_is_held_only_to_the_administrator_allowance() -> None:
    trees = create_autospec(FamilyTreeRepository, instance=True)
    service_with(trees, meter_reading(50_000), non_administrator_count=0).ensure_within_allowance(MEMBER_TREE)
    with pytest.raises(RuleViolation, match="at most 50,000 people"):
        service_with(trees, meter_reading(50_001), non_administrator_count=0).ensure_within_allowance(
            MEMBER_TREE
        )


def test_a_document_is_judged_together_with_what_the_tree_holds() -> None:
    trees = create_autospec(FamilyTreeRepository, instance=True)
    service_with(trees, meter_reading(1_999)).ensure_document_within_allowance(MEMBER_TREE, ONE_PERSON)
    with pytest.raises(RuleViolation, match="at most 2,000 people"):
        service_with(trees, meter_reading(2_000)).ensure_document_within_allowance(MEMBER_TREE, ONE_PERSON)


@pytest.mark.parametrize(
    ("tree", "largest_upload_bytes"), [(MEMBER_TREE, 20 * MEGABYTE), (SANDBOX, 2 * MEGABYTE)]
)
def test_uploads_are_judged_by_the_allowance_of_the_tree(tree: FamilyTree, largest_upload_bytes: int) -> None:
    service = service_with(create_autospec(FamilyTreeRepository, instance=True), meter_reading(0))
    service.ensure_upload_within_allowance(tree, largest_upload_bytes)
    with pytest.raises(InvalidInput, match="The file is larger than"):
        service.ensure_upload_within_allowance(tree, largest_upload_bytes + 1)
