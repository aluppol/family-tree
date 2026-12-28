from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response

from family_tree.api.authentication import principal_of
from family_tree.api.dto import ViewerSerializer
from family_tree.api.views.base import FamilyTreeApiView


class ViewerView(FamilyTreeApiView):
    @extend_schema(responses=ViewerSerializer, summary="The signed-in person")
    def get(self, request: Request) -> Response:
        return Response(ViewerSerializer(principal_of(request)).data)
