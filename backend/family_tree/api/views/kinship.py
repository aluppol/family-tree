from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from family_tree.api.authentication import principal_of
from family_tree.api.dto import (
    NewPersonLinkInputSerializer,
    NewPersonPartnershipInputSerializer,
    ParentLinkInputSerializer,
    ParentLinkKindInputSerializer,
    ParentLinkSerializer,
    PartnershipInputSerializer,
    PartnershipSerializer,
    PartnershipTermsInputSerializer,
    PersonSerializer,
    validated,
)
from family_tree.api.views.base import FamilyTreeApiView
from family_tree.dependencies import container
from family_tree.domain.family_trees import Principal
from family_tree.domain.identifiers import ParentLinkId, PartnershipId, PersonId, TreeId
from family_tree.domain.people import Person


class ParentLinksView(FamilyTreeApiView):
    @extend_schema(
        request=ParentLinkInputSerializer, responses={201: ParentLinkSerializer}, summary="Link a parent"
    )
    def post(self, request: Request, tree_id: int) -> Response:
        link = container().kinship.link_parent(
            principal_of(request), TreeId(tree_id), validated(ParentLinkInputSerializer, request.data)
        )
        return Response(ParentLinkSerializer(link).data, status=status.HTTP_201_CREATED)


class ParentLinkView(FamilyTreeApiView):
    @extend_schema(
        request=ParentLinkKindInputSerializer, responses=ParentLinkSerializer, summary="Change link kind"
    )
    def put(self, request: Request, tree_id: int, link_id: int) -> Response:
        kind = validated(ParentLinkKindInputSerializer, request.data)
        link = container().kinship.change_parent_link_kind(
            principal_of(request), TreeId(tree_id), ParentLinkId(link_id), kind
        )
        return Response(ParentLinkSerializer(link).data)

    @extend_schema(responses={204: None}, summary="Remove a parent link")
    def delete(self, request: Request, tree_id: int, link_id: int) -> Response:
        container().kinship.unlink_parent(principal_of(request), TreeId(tree_id), ParentLinkId(link_id))
        return Response(status=status.HTTP_204_NO_CONTENT)


class PartnershipsView(FamilyTreeApiView):
    @extend_schema(
        request=PartnershipInputSerializer, responses={201: PartnershipSerializer}, summary="Add partners"
    )
    def post(self, request: Request, tree_id: int) -> Response:
        draft = validated(PartnershipInputSerializer, request.data)
        partnership = container().kinship.add_partnership(principal_of(request), TreeId(tree_id), draft)
        return Response(PartnershipSerializer(partnership).data, status=status.HTTP_201_CREATED)


class PartnershipView(FamilyTreeApiView):
    @extend_schema(
        request=PartnershipTermsInputSerializer, responses=PartnershipSerializer, summary="Change terms"
    )
    def put(self, request: Request, tree_id: int, partnership_id: int) -> Response:
        terms = validated(PartnershipTermsInputSerializer, request.data)
        partnership = container().kinship.change_partnership_terms(
            principal_of(request), TreeId(tree_id), PartnershipId(partnership_id), terms
        )
        return Response(PartnershipSerializer(partnership).data)

    @extend_schema(responses={204: None}, summary="Remove a partnership")
    def delete(self, request: Request, tree_id: int, partnership_id: int) -> Response:
        container().kinship.remove_partnership(
            principal_of(request), TreeId(tree_id), PartnershipId(partnership_id)
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class PersonParentsView(FamilyTreeApiView):
    @extend_schema(
        request=NewPersonLinkInputSerializer,
        responses={201: PersonSerializer},
        summary="Add a new person as a parent",
    )
    def post(self, request: Request, tree_id: int, person_id: int) -> Response:
        principal = principal_of(request)
        draft = validated(NewPersonLinkInputSerializer, request.data)
        parent = container().kinship.add_new_parent(principal, TreeId(tree_id), PersonId(person_id), draft)
        return _created_person_response(principal, TreeId(tree_id), parent)


class PersonChildrenView(FamilyTreeApiView):
    @extend_schema(
        request=NewPersonLinkInputSerializer,
        responses={201: PersonSerializer},
        summary="Add a new person as a child",
    )
    def post(self, request: Request, tree_id: int, person_id: int) -> Response:
        principal = principal_of(request)
        draft = validated(NewPersonLinkInputSerializer, request.data)
        child = container().kinship.add_new_child(principal, TreeId(tree_id), PersonId(person_id), draft)
        return _created_person_response(principal, TreeId(tree_id), child)


class PersonSpousesView(FamilyTreeApiView):
    @extend_schema(
        request=NewPersonPartnershipInputSerializer,
        responses={201: PersonSerializer},
        summary="Add a new person as a spouse",
    )
    def post(self, request: Request, tree_id: int, person_id: int) -> Response:
        principal = principal_of(request)
        draft = validated(NewPersonPartnershipInputSerializer, request.data)
        spouse = container().kinship.add_new_partner(principal, TreeId(tree_id), PersonId(person_id), draft)
        return _created_person_response(principal, TreeId(tree_id), spouse)


def _created_person_response(principal: Principal, tree_id: TreeId, person: Person) -> Response:
    dossier = container().people.dossier(principal, tree_id, person.id)
    return Response(PersonSerializer(dossier).data, status=status.HTTP_201_CREATED)
