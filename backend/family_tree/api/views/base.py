from typing import Any

from rest_framework.request import Request
from rest_framework.views import APIView

from family_tree.api.authentication import principal_of
from family_tree.dependencies import container
from family_tree.domain.family_trees import ensure_family_tree_access


class FamilyTreeApiView(APIView):
    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        super().initial(request, *args, **kwargs)
        principal = principal_of(request)
        ensure_family_tree_access(principal)
        container().demo.ensure_sandbox(principal)
        container().members.record_activity(principal)
