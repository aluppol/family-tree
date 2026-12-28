from family_tree.domain.family_trees import Principal
from family_tree.domain.ports import KinshipGraph, PersonRepository
from family_tree.domain.read_models import ChartScope, FamilyChart, TreeGraph
from family_tree.domain.services.family_trees import FamilyTreeService


class ChartService:
    def __init__(
        self, *, family_tree_service: FamilyTreeService, people: PersonRepository, graph: KinshipGraph
    ) -> None:
        self._family_tree_service = family_tree_service
        self._people = people
        self._graph = graph

    def chart(self, principal: Principal, scope: ChartScope) -> FamilyChart:
        tree_id = self._family_tree_service.tree_of(principal).id
        self._people.get(tree_id, scope.focus_id)
        return self._graph.chart(tree_id, scope)

    def whole_tree(self, principal: Principal) -> TreeGraph:
        return self._graph.whole_tree(self._family_tree_service.tree_of(principal).id)
