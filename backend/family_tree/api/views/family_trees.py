from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response

from family_tree.api.authentication import principal_of
from family_tree.api.dto import (
    FamilyTreeOverviewSerializer,
    HomePersonInputSerializer,
    TreeGraphSerializer,
    ViewerSerializer,
    validated,
)
from family_tree.api.views.base import FamilyTreeApiView
from family_tree.dependencies import container


class ViewerView(FamilyTreeApiView):
    @extend_schema(responses=ViewerSerializer, summary="The signed-in person")
    def get(self, request: Request) -> Response:
        return Response(ViewerSerializer(principal_of(request)).data)


class FamilyTreeView(FamilyTreeApiView):
    @extend_schema(responses=FamilyTreeOverviewSerializer, summary="The signed-in person's family tree")
    def get(self, request: Request) -> Response:
        return Response(
            FamilyTreeOverviewSerializer(container().family_trees.overview(principal_of(request))).data
        )


class HomePersonView(FamilyTreeApiView):
    @extend_schema(
        request=HomePersonInputSerializer,
        responses=FamilyTreeOverviewSerializer,
        summary="Choose the home person",
    )
    def put(self, request: Request) -> Response:
        principal = principal_of(request)
        choice = validated(HomePersonInputSerializer, request.data)
        container().family_trees.choose_home_person(principal, choice.person_id)
        return Response(FamilyTreeOverviewSerializer(container().family_trees.overview(principal)).data)


class FamilyTreeGraphView(FamilyTreeApiView):
    @extend_schema(responses=TreeGraphSerializer, summary="The whole family tree as one graph")
    def get(self, request: Request) -> Response:
        return Response(TreeGraphSerializer(container().charts.whole_tree(principal_of(request))).data)
