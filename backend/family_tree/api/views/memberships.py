from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from family_tree.api.authentication import principal_of
from family_tree.api.dto import (
    HandOverInputSerializer,
    PageQueryInputSerializer,
    TreeMembershipOverviewSerializer,
    validated,
)
from family_tree.api.views.base import FamilyTreeApiView
from family_tree.dependencies import container
from family_tree.domain.identifiers import MemberId, TreeId


class TreeMembersView(FamilyTreeApiView):
    @extend_schema(
        parameters=[PageQueryInputSerializer],
        responses=TreeMembershipOverviewSerializer,
        summary="The members of a family tree",
    )
    def get(self, request: Request, tree_id: int) -> Response:
        query = validated(PageQueryInputSerializer, request.query_params)
        overview = container().memberships.membership_overview(principal_of(request), TreeId(tree_id), query)
        return Response(TreeMembershipOverviewSerializer(overview, context={"query": query}).data)


class TreeMemberView(FamilyTreeApiView):
    @extend_schema(responses={204: None}, summary="Remove a member below you in the invite chain")
    def delete(self, request: Request, tree_id: int, member_id: int) -> Response:
        container().memberships.remove_member(principal_of(request), TreeId(tree_id), MemberId(member_id))
        return Response(status=status.HTTP_204_NO_CONTENT)


class TreeMembershipView(FamilyTreeApiView):
    @extend_schema(responses={204: None}, summary="Leave a family tree")
    def delete(self, request: Request, tree_id: int) -> Response:
        container().memberships.leave_family_tree(principal_of(request), TreeId(tree_id))
        return Response(status=status.HTTP_204_NO_CONTENT)


class TreeHandOverView(FamilyTreeApiView):
    @extend_schema(
        request=HandOverInputSerializer,
        responses={204: None},
        summary="Hand a family tree to another member and leave it",
    )
    def post(self, request: Request, tree_id: int) -> Response:
        new_creator_id = validated(HandOverInputSerializer, request.data)
        container().memberships.hand_over_and_leave(principal_of(request), TreeId(tree_id), new_creator_id)
        return Response(status=status.HTTP_204_NO_CONTENT)
