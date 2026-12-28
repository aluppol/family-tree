from types import TracebackType
from typing import Any, Self
from unittest.mock import call, create_autospec

import pytest

from family_tree.domain.allowances import MEGABYTE
from family_tree.domain.enums import OwnerKind, Role, Sex, UsageMeasure
from family_tree.domain.errors import FamilyTreeAlreadyExists, InvalidInput, RuleViolation
from family_tree.domain.family_trees import FamilyTree, FamilyTreeOwner, Principal
from family_tree.domain.identifiers import PersonId, TreeId
from family_tree.domain.interchange import NOTHING_SKIPPED, InterchangeDocument, InterchangePerson
from family_tree.domain.people import LifeEvent, PersonProfile
from family_tree.domain.ports import DemoFamilySource, FamilyTreeMeter, FamilyTreeRepository, PersonRepository
from family_tree.domain.services.family_trees import FamilyTreeService
from family_tree.domain.services.importing import DocumentImporter

MEMBER = Principal(
    subject="racer", session_id=None, username="racer", display_name="Racer", roles=frozenset({Role.USER})
)
ADMINISTRATOR = Principal(
    subject="keeper",
    session_id=None,
    username="keeper",
    display_name="Keeper",
    roles=frozenset({Role.USER, Role.ADMIN}),
)
GUEST = Principal(
    subject="visitor",
    session_id="visit",
    username="visitor",
    display_name="Visitor",
    roles=frozenset({Role.GUEST}),
)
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


class TreesCreatedByAnotherRequest:
    def __init__(self) -> None:
        self.attempts = 0

    def find_by_owner(self, owner: FamilyTreeOwner) -> FamilyTree | None:
        return None

    def add(self, owner: FamilyTreeOwner) -> FamilyTree:
        self.attempts += 1
        raise FamilyTreeAlreadyExists("family_tree.exists", "This family tree already exists.")

    def lock(self, tree_id: TreeId) -> None:
        return None

    def set_home_person(self, tree_id: TreeId, person_id: PersonId | None) -> None:
        return None

    def count_sandboxes(self) -> int:
        return 0

    def delete_sandboxes_with_everything_in_them(self) -> None:
        return None

    def delete_oldest_sandboxes_with_everything_in_them(self, keep: int) -> None:
        return None


def service_with(trees: FamilyTreeRepository, meter: FamilyTreeMeter) -> FamilyTreeService:
    return FamilyTreeService(
        unit_of_work=PassThroughUnitOfWork(),
        trees=trees,
        people=create_autospec(PersonRepository, instance=True),
        meter=meter,
        demo_family=create_autospec(DemoFamilySource, instance=True),
        importer=create_autospec(DocumentImporter, instance=True),
    )


def tree_of(owner_kind: OwnerKind) -> FamilyTree:
    return FamilyTree(id=TreeId(7), owner=FamilyTreeOwner(owner_kind, "owner"), home_person_id=None)


def meter_reading(amount: int) -> Any:
    meter = create_autospec(FamilyTreeMeter, instance=True)
    meter.usage.return_value = amount
    return meter


def test_a_family_tree_created_meanwhile_by_another_request_is_accepted() -> None:
    trees = TreesCreatedByAnotherRequest()
    service_with(trees, meter_reading(0)).ensure_family_tree(MEMBER)
    assert trees.attempts == 1


def test_locking_a_family_tree_locks_it_by_its_id() -> None:
    trees = create_autospec(FamilyTreeRepository, instance=True)
    service_with(trees, meter_reading(0)).lock(tree_of(OwnerKind.GUEST))
    trees.lock.assert_called_once_with(TreeId(7))


@pytest.mark.parametrize(
    ("principal", "owner_kind", "measures"),
    [
        (MEMBER, OwnerKind.MEMBER, EVERY_MEASURE),
        (ADMINISTRATOR, OwnerKind.MEMBER, [UsageMeasure.PEOPLE]),
        (GUEST, OwnerKind.GUEST, EVERY_MEASURE),
    ],
)
def test_only_what_the_allowance_limits_is_measured(
    principal: Principal, owner_kind: OwnerKind, measures: list[UsageMeasure]
) -> None:
    meter = meter_reading(0)
    service_with(create_autospec(FamilyTreeRepository, instance=True), meter).ensure_within_allowance(
        principal, tree_of(owner_kind)
    )
    assert meter.usage.call_args_list == [call(TreeId(7), measure) for measure in measures]


def test_a_tree_past_its_allowance_is_refused() -> None:
    service = service_with(create_autospec(FamilyTreeRepository, instance=True), meter_reading(2_001))
    with pytest.raises(RuleViolation, match="at most 2,000 people"):
        service.ensure_within_allowance(MEMBER, tree_of(OwnerKind.MEMBER))


def test_an_administrator_tree_is_held_only_to_the_administrator_allowance() -> None:
    trees, member_tree = create_autospec(FamilyTreeRepository, instance=True), tree_of(OwnerKind.MEMBER)
    service_with(trees, meter_reading(50_000)).ensure_within_allowance(ADMINISTRATOR, member_tree)
    with pytest.raises(RuleViolation, match="at most 50,000 people"):
        service_with(trees, meter_reading(50_001)).ensure_within_allowance(ADMINISTRATOR, member_tree)


def test_a_document_is_judged_together_with_what_the_tree_holds() -> None:
    trees, member_tree = create_autospec(FamilyTreeRepository, instance=True), tree_of(OwnerKind.MEMBER)
    service_with(trees, meter_reading(1_999)).ensure_document_within_allowance(
        MEMBER, member_tree, ONE_PERSON
    )
    with pytest.raises(RuleViolation, match="at most 2,000 people"):
        service_with(trees, meter_reading(2_000)).ensure_document_within_allowance(
            MEMBER, member_tree, ONE_PERSON
        )


@pytest.mark.parametrize(
    ("principal", "largest_upload_bytes"), [(MEMBER, 20 * MEGABYTE), (GUEST, 2 * MEGABYTE)]
)
def test_uploads_are_judged_by_the_allowance_of_the_principal(
    principal: Principal, largest_upload_bytes: int
) -> None:
    service = service_with(create_autospec(FamilyTreeRepository, instance=True), meter_reading(0))
    service.ensure_upload_within_allowance(principal, largest_upload_bytes)
    with pytest.raises(InvalidInput, match="The file is larger than"):
        service.ensure_upload_within_allowance(principal, largest_upload_bytes + 1)
