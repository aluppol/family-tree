from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from family_tree.api.authentication import principal_of
from family_tree.api.dto import (
    CandidateQuerySerializer,
    FamilyChartSerializer,
    PeoplePageSerializer,
    PeopleQuerySerializer,
    PersonChangeInputSerializer,
    PersonProfileSerializer,
    PersonSerializer,
    PersonSummarySerializer,
    validated,
)
from family_tree.api.views.base import FamilyTreeApiView
from family_tree.dependencies import container
from family_tree.domain.identifiers import PersonId, TreeId
from family_tree.domain.read_models import ChartScope

SEARCH_PARAMETER = OpenApiParameter(
    "search", str, description="Words matched against given names and surname"
)


class PeopleView(FamilyTreeApiView):
    @extend_schema(
        parameters=[PeopleQuerySerializer],
        responses=PeoplePageSerializer,
        summary="Search people",
        operation_id="people_search",
    )
    def get(self, request: Request, tree_id: int) -> Response:
        query = validated(PeopleQuerySerializer, request.query_params)
        page = container().people.search(principal_of(request), TreeId(tree_id), query)
        return Response(PeoplePageSerializer(page, context={"query": query}).data)

    @extend_schema(request=PersonProfileSerializer, responses={201: PersonSerializer}, summary="Add a person")
    def post(self, request: Request, tree_id: int) -> Response:
        principal = principal_of(request)
        person = container().people.create(
            principal, TreeId(tree_id), validated(PersonProfileSerializer, request.data)
        )
        dossier = container().people.dossier(principal, TreeId(tree_id), person.id)
        return Response(PersonSerializer(dossier).data, status=status.HTTP_201_CREATED)


class PersonView(FamilyTreeApiView):
    @extend_schema(responses=PersonSerializer, summary="A person with parents, children and partners")
    def get(self, request: Request, tree_id: int, person_id: int) -> Response:
        dossier = container().people.dossier(principal_of(request), TreeId(tree_id), PersonId(person_id))
        return Response(PersonSerializer(dossier).data)

    @extend_schema(request=PersonChangeInputSerializer, responses=PersonSerializer, summary="Change a person")
    def put(self, request: Request, tree_id: int, person_id: int) -> Response:
        principal = principal_of(request)
        change = validated(PersonChangeInputSerializer, request.data)
        container().people.update(principal, TreeId(tree_id), PersonId(person_id), change)
        dossier = container().people.dossier(principal, TreeId(tree_id), PersonId(person_id))
        return Response(PersonSerializer(dossier).data)

    @extend_schema(responses={204: None}, summary="Delete a person with their links")
    def delete(self, request: Request, tree_id: int, person_id: int) -> Response:
        container().people.delete(principal_of(request), TreeId(tree_id), PersonId(person_id))
        return Response(status=status.HTTP_204_NO_CONTENT)


class PersonChartView(FamilyTreeApiView):
    @extend_schema(responses=FamilyChartSerializer, summary="Hourglass chart with every generation")
    def get(self, request: Request, tree_id: int, person_id: int) -> Response:
        scope = ChartScope(focus_id=PersonId(person_id))
        return Response(
            FamilyChartSerializer(
                container().charts.chart(principal_of(request), TreeId(tree_id), scope)
            ).data
        )


class ParentCandidatesView(FamilyTreeApiView):
    @extend_schema(parameters=[SEARCH_PARAMETER], responses=PersonSummarySerializer(many=True))
    def get(self, request: Request, tree_id: int, person_id: int) -> Response:
        search = validated(CandidateQuerySerializer, request.query_params)
        candidates = container().kinship.parent_candidates(
            principal_of(request), TreeId(tree_id), PersonId(person_id), search
        )
        return Response([PersonSummarySerializer(candidate).data for candidate in candidates])


class ChildCandidatesView(FamilyTreeApiView):
    @extend_schema(parameters=[SEARCH_PARAMETER], responses=PersonSummarySerializer(many=True))
    def get(self, request: Request, tree_id: int, person_id: int) -> Response:
        search = validated(CandidateQuerySerializer, request.query_params)
        candidates = container().kinship.child_candidates(
            principal_of(request), TreeId(tree_id), PersonId(person_id), search
        )
        return Response([PersonSummarySerializer(candidate).data for candidate in candidates])


class PartnerCandidatesView(FamilyTreeApiView):
    @extend_schema(parameters=[SEARCH_PARAMETER], responses=PersonSummarySerializer(many=True))
    def get(self, request: Request, tree_id: int, person_id: int) -> Response:
        search = validated(CandidateQuerySerializer, request.query_params)
        candidates = container().kinship.partner_candidates(
            principal_of(request), TreeId(tree_id), PersonId(person_id), search
        )
        return Response([PersonSummarySerializer(candidate).data for candidate in candidates])
