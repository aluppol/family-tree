from family_tree.domain.ports import FamilyTreeRepository, UnitOfWork


class DemoSandboxService:
    def __init__(self, *, unit_of_work: UnitOfWork, trees: FamilyTreeRepository) -> None:
        self._unit_of_work = unit_of_work
        self._trees = trees

    def count_sandboxes(self) -> int:
        return self._trees.count_sandboxes()

    def reset(self) -> None:
        with self._unit_of_work:
            self._trees.delete_sandboxes_with_everything_in_them()
            self._unit_of_work.commit()
