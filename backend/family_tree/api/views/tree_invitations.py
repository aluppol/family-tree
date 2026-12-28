from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from family_tree.api.authentication import principal_of
from family_tree.api.dto import (
    AcceptedTreeInvitationSerializer,
    NewTreeInvitationSerializer,
    PageQueryInputSerializer,
    TreeInvitationPageSerializer,
    TreeInvitationPreviewSerializer,
    TreeInvitationTokenInputSerializer,
    validated,
)
from family_tree.api.views.base import FamilyTreeApiView
from family_tree.dependencies import container
from family_tree.domain.identifiers import TreeId, TreeInvitationId


class TreeInvitationsView(FamilyTreeApiView):
    @extend_schema(
        parameters=[PageQueryInputSerializer],
        responses=TreeInvitationPageSerializer,
        summary="The open invitation links of a family tree",
    )
    def get(self, request: Request, tree_id: int) -> Response:
        query = validated(PageQueryInputSerializer, request.query_params)
        page = container().invitations.open_invitations(principal_of(request), TreeId(tree_id), query)
        return Response(TreeInvitationPageSerializer(page, context={"query": query}).data)

    @extend_schema(
        request=None,
        responses={201: NewTreeInvitationSerializer},
        summary="Make an invitation link for one relative",
    )
    def post(self, request: Request, tree_id: int) -> Response:
        new_invitation = container().invitations.invite_relative(principal_of(request), TreeId(tree_id))
        return Response(NewTreeInvitationSerializer(new_invitation).data, status=status.HTTP_201_CREATED)


class TreeInvitationView(FamilyTreeApiView):
    @extend_schema(responses={204: None}, summary="Cancel an open invitation link")
    def delete(self, request: Request, tree_id: int, invitation_id: int) -> Response:
        container().invitations.cancel_invitation(
            principal_of(request), TreeId(tree_id), TreeInvitationId(invitation_id)
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class InvitationLookupView(FamilyTreeApiView):
    @extend_schema(
        request=TreeInvitationTokenInputSerializer,
        responses=TreeInvitationPreviewSerializer,
        summary="Look up an invitation link",
    )
    def post(self, request: Request) -> Response:
        token = validated(TreeInvitationTokenInputSerializer, request.data)
        preview = container().invitations.preview_invitation(principal_of(request), token)
        return Response(TreeInvitationPreviewSerializer(preview).data)


class InvitationAcceptanceView(FamilyTreeApiView):
    @extend_schema(
        request=TreeInvitationTokenInputSerializer,
        responses=AcceptedTreeInvitationSerializer,
        summary="Join a family tree through an invitation link",
    )
    def post(self, request: Request) -> Response:
        token = validated(TreeInvitationTokenInputSerializer, request.data)
        tree_id = container().invitations.accept_invitation(principal_of(request), token)
        return Response(AcceptedTreeInvitationSerializer(tree_id).data)
