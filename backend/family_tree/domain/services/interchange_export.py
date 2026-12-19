from collections.abc import Callable
from typing import BinaryIO

from family_tree.domain.enums import InterchangeFormat
from family_tree.domain.ports import ExportedTrees, InterchangeGate, InterchangeWriter
from family_tree.domain.services.workspaces import WorkspaceService
from family_tree.domain.workspaces import Principal


class InterchangeExportService:
    def __init__(
        self,
        *,
        workspaces: WorkspaceService,
        gate: InterchangeGate,
        exported_trees: ExportedTrees,
        writer_for: Callable[[InterchangeFormat], InterchangeWriter],
    ) -> None:
        self._workspaces = workspaces
        self._gate = gate
        self._exported_trees = exported_trees
        self._writer_for = writer_for

    def export(self, principal: Principal, interchange_format: InterchangeFormat) -> BinaryIO:
        writer = self._writer_for(interchange_format)
        tree = self._workspaces.tree_of(principal)
        with self._gate.admit(), self._exported_trees.reading(tree.id) as exported_tree:
            return writer.write(exported_tree)
