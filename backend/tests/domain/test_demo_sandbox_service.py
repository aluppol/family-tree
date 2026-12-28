from types import TracebackType
from typing import Self
from unittest.mock import create_autospec

from family_tree.domain.enums import Role
from family_tree.domain.errors import SandboxAlreadyExists
from family_tree.domain.family_trees import SANDBOX_NAME, Principal
from family_tree.domain.ports import DemoFamilySource, FamilyTreeRepository
from family_tree.domain.services.demo import DemoSandboxService
from family_tree.domain.services.importing import DocumentImporter

GUEST = Principal(
    subject="visitor",
    session_id="visit",
    username="visitor",
    display_name="Visitor",
    full_name="Vera Visitor",
    roles=frozenset({Role.GUEST}),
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


def test_a_sandbox_created_meanwhile_by_another_request_is_accepted() -> None:
    trees = create_autospec(FamilyTreeRepository, instance=True)
    trees.find_sandbox_of.return_value = None
    trees.add_sandbox_tree.side_effect = SandboxAlreadyExists(
        "sandbox.exists", "This sandbox already exists."
    )
    importer = create_autospec(DocumentImporter, instance=True)
    service = DemoSandboxService(
        unit_of_work=PassThroughUnitOfWork(),
        trees=trees,
        demo_family=create_autospec(DemoFamilySource, instance=True),
        importer=importer,
    )
    service.ensure_sandbox(GUEST)
    trees.add_sandbox_tree.assert_called_once_with(SANDBOX_NAME, "visit")
    importer.import_document.assert_not_called()
