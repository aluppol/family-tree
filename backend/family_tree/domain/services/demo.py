from family_tree.domain.errors import SandboxAlreadyExists
from family_tree.domain.family_trees import SANDBOX_NAME, Principal, sandbox_key_of
from family_tree.domain.import_vetting import vet_document
from family_tree.domain.ports import DemoFamilySource, FamilyTreeRepository, UnitOfWork
from family_tree.domain.services.importing import DocumentImporter

MAX_SANDBOXES = 500


class DemoSandboxService:
    def __init__(
        self,
        *,
        unit_of_work: UnitOfWork,
        trees: FamilyTreeRepository,
        demo_family: DemoFamilySource,
        importer: DocumentImporter,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._trees = trees
        self._demo_family = demo_family
        self._importer = importer

    def ensure_sandbox(self, principal: Principal) -> None:
        session_key = sandbox_key_of(principal)
        if principal.is_member() or self._trees.find_sandbox_of(session_key) is not None:
            return
        try:
            with self._unit_of_work:
                self._provision_sandbox(session_key)
                self._unit_of_work.commit()
        except SandboxAlreadyExists:
            return

    def count_sandboxes(self) -> int:
        return self._trees.count_sandboxes()

    def reset(self) -> None:
        with self._unit_of_work:
            self._trees.delete_sandboxes_with_everything_in_them()
            self._unit_of_work.commit()

    def _provision_sandbox(self, session_key: str) -> None:
        self._trees.delete_oldest_sandboxes_with_everything_in_them(keep=MAX_SANDBOXES - 1)
        tree = self._trees.add_sandbox_tree(SANDBOX_NAME, session_key)
        outcome = self._importer.import_document(tree.id, vet_document(self._demo_family.load()))
        self._trees.set_sandbox_home_person(tree.id, outcome.home_person_id)
