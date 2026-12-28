from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from family_tree.api.authentication import principal_of
from family_tree.api.dto import (
    FamilyTreeChoiceSerializer,
    FamilyTreeNameInputSerializer,
    FamilyTreeOverviewSerializer,
    HomePersonInputSerializer,
    PageQueryInputSerializer,
    TreeGraphSerializer,
    validated,
)
from family_tree.api.views.base import FamilyTreeApiView
from family_tree.dependencies import container
from family_tree.domain.identifiers import TreeId


class FamilyTreesView(FamilyTreeApiView):
    @extend_schema(
        parameters=[PageQueryInputSerializer],
        responses=FamilyTreeChoiceSerializer,
        summary="The family trees of the signed-in person",
        operation_id="trees_list",
    )
    def get(self, request: Request) -> Response:
        query = validated(PageQueryInputSerializer, request.query_params)
        choice = container().memberships.family_tree_choice(principal_of(request), query)
        return Response(FamilyTreeChoiceSerializer(choice, context={"query": query}).data)

    @extend_schema(
        request=FamilyTreeNameInputSerializer,
        responses={201: FamilyTreeOverviewSerializer},
        summary="Start a family tree",
    )
    def post(self, request: Request) -> Response:
        principal = principal_of(request)
        name = validated(FamilyTreeNameInputSerializer, request.data)
        tree = container().memberships.start_family_tree(principal, name)
        overview = container().family_trees.overview(principal, tree.id)
        return Response(FamilyTreeOverviewSerializer(overview).data, status=status.HTTP_201_CREATED)


class FamilyTreeView(FamilyTreeApiView):
    @extend_schema(
        responses=FamilyTreeOverviewSerializer, summary="Open a family tree of the signed-in person"
    )
    def get(self, request: Request, tree_id: int) -> Response:
        principal = principal_of(request)
        container().family_trees.record_opening(principal, TreeId(tree_id))
        overview = container().family_trees.overview(principal, TreeId(tree_id))
        return Response(FamilyTreeOverviewSerializer(overview).data)

    @extend_schema(
        request=FamilyTreeNameInputSerializer,
        responses=FamilyTreeOverviewSerializer,
        summary="Rename a family tree",
    )
    def put(self, request: Request, tree_id: int) -> Response:
        principal = principal_of(request)
        name = validated(FamilyTreeNameInputSerializer, request.data)
        container().family_trees.rename(principal, TreeId(tree_id), name)
        overview = container().family_trees.overview(principal, TreeId(tree_id))
        return Response(FamilyTreeOverviewSerializer(overview).data)

    @extend_schema(responses={204: None}, summary="Delete a family tree with everything in it")
    def delete(self, request: Request, tree_id: int) -> Response:
        container().memberships.delete_family_tree_with_everything_in_it(
            principal_of(request), TreeId(tree_id)
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class HomePersonView(FamilyTreeApiView):
    @extend_schema(
        request=HomePersonInputSerializer,
        responses=FamilyTreeOverviewSerializer,
        summary="Choose the home person",
    )
    def put(self, request: Request, tree_id: int) -> Response:
        principal = principal_of(request)
        choice = validated(HomePersonInputSerializer, request.data)
        container().family_trees.choose_home_person(principal, TreeId(tree_id), choice.person_id)
        overview = container().family_trees.overview(principal, TreeId(tree_id))
        return Response(FamilyTreeOverviewSerializer(overview).data)


class FamilyTreeGraphView(FamilyTreeApiView):
    @extend_schema(responses=TreeGraphSerializer, summary="The whole family tree as one graph")
    def get(self, request: Request, tree_id: int) -> Response:
        graph = container().charts.whole_tree(principal_of(request), TreeId(tree_id))
        return Response(TreeGraphSerializer(graph).data)
