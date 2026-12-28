from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, cast

from rest_framework import serializers

from family_tree.domain.dates import EARLIEST_YEAR, LAST_MONTH, LATEST_YEAR, CalendarDate, GenealogicalDate
from family_tree.domain.enums import (
    DateQualifier,
    InterchangeFormat,
    ParentLinkKind,
    PartnershipEndReason,
    PartnershipKind,
    Sex,
)
from family_tree.domain.errors import DomainError, InvalidInput
from family_tree.domain.family_trees import FamilyTreeName, FamilyTreeOverview, Principal
from family_tree.domain.identifiers import MemberId, PersonId, TreeId
from family_tree.domain.interchange import ImportOutcome, ImportReport, SkippedRecord
from family_tree.domain.people import (
    MAX_BIOGRAPHY_LENGTH,
    MAX_NAME_LENGTH,
    MAX_PLACE_LENGTH,
    LifeEvent,
    PersonChange,
    PersonProfile,
)
from family_tree.domain.read_models import (
    MAX_PAGE_SIZE,
    MAX_SEARCH_LENGTH,
    FamilyChart,
    FamilyTreeChoice,
    FamilyTreeSummary,
    PageQuery,
    ParentRelation,
    PartnerRelation,
    PeoplePage,
    PeopleQuery,
    PersonDossier,
    PersonSummary,
    TreeGraph,
    TreeInvitationForViewer,
    TreeInvitationPage,
    TreeMembershipForViewer,
    TreeMembershipOverview,
)
from family_tree.domain.relationships import (
    NewPersonLinkDraft,
    NewPersonPartnershipDraft,
    ParentLink,
    ParentLinkDraft,
    Partnership,
    PartnershipDraft,
    PartnershipEnd,
    PartnershipTerms,
)
from family_tree.domain.tree_invitations import NewTreeInvitation, TreeInvitationPreview, TreeInvitationToken

DEFAULT_PAGE_SIZE = 50
LONGEST_TREE_INVITATION_TOKEN = 128


def choices_of(enumeration: type[StrEnum]) -> list[str]:
    return [member.value for member in enumeration]


def validated[Value](serializer_class: type[serializers.Serializer[Value]], payload: object) -> Value:
    serializer = serializer_class(data=payload)
    serializer.is_valid(raise_exception=True)
    return cast("Value", serializer.validated_data)


def domain_value[Value](build: Callable[[], Value]) -> Value:
    try:
        return build()
    except InvalidInput as error:
        detail = {field: list(messages) for field, messages in error.fields.items()} or error.message
        raise serializers.ValidationError(detail) from error


def profile_of(attrs: dict[str, Any]) -> PersonProfile:
    return domain_value(lambda: PersonProfile(**(attrs | {"sex": Sex(attrs["sex"])})))


def next_offset_of(offset: int, shown_count: int, total: int) -> int | None:
    end = offset + shown_count
    return end if end < total else None


class CalendarDateSerializer(serializers.Serializer[CalendarDate]):
    year = serializers.IntegerField(min_value=EARLIEST_YEAR, max_value=LATEST_YEAR)
    month = serializers.IntegerField(min_value=1, max_value=LAST_MONTH, allow_null=True, default=None)
    day = serializers.IntegerField(min_value=1, max_value=31, allow_null=True, default=None)

    def validate(self, attrs: dict[str, Any]) -> CalendarDate:
        return domain_value(lambda: CalendarDate(**attrs))


class GenealogicalDateSerializer(serializers.Serializer[GenealogicalDate]):
    qualifier = serializers.ChoiceField(choices=choices_of(DateQualifier))
    value = CalendarDateSerializer()
    until = CalendarDateSerializer(allow_null=True, default=None)

    def validate(self, attrs: dict[str, Any]) -> GenealogicalDate:
        qualifier = DateQualifier(attrs["qualifier"])
        return domain_value(lambda: GenealogicalDate(qualifier, attrs["value"], attrs["until"]))


class LifeEventSerializer(serializers.Serializer[LifeEvent]):
    date = GenealogicalDateSerializer(allow_null=True, default=None)
    place = serializers.CharField(max_length=MAX_PLACE_LENGTH, allow_blank=True, default="")

    def validate(self, attrs: dict[str, Any]) -> LifeEvent:
        return domain_value(lambda: LifeEvent(**attrs))


class PersonProfileFieldsSerializer[Value](serializers.Serializer[Value]):
    given_names = serializers.CharField(max_length=MAX_NAME_LENGTH, allow_blank=True, default="")
    surname = serializers.CharField(max_length=MAX_NAME_LENGTH, allow_blank=True, default="")
    sex = serializers.ChoiceField(choices=choices_of(Sex))
    birth = LifeEventSerializer()
    death = LifeEventSerializer(allow_null=True, default=None)
    biography = serializers.CharField(
        max_length=MAX_BIOGRAPHY_LENGTH, allow_blank=True, default="", trim_whitespace=False
    )


class PersonProfileSerializer(PersonProfileFieldsSerializer[PersonProfile]):
    def validate(self, attrs: dict[str, Any]) -> PersonProfile:
        return profile_of(attrs)


class PersonChangeInputSerializer(PersonProfileFieldsSerializer[PersonChange]):
    updated_at = serializers.DateTimeField()

    def validate(self, attrs: dict[str, Any]) -> PersonChange:
        profile_fields = {
            field_name: field_value for field_name, field_value in attrs.items() if field_name != "updated_at"
        }
        return PersonChange(profile=profile_of(profile_fields), edited_version=attrs["updated_at"])


class PersonSummarySerializer(serializers.Serializer[PersonSummary]):
    id = serializers.IntegerField()
    given_names = serializers.CharField()
    surname = serializers.CharField()
    sex = serializers.ChoiceField(choices=choices_of(Sex))
    birth_date = GenealogicalDateSerializer(allow_null=True)
    death_date = GenealogicalDateSerializer(allow_null=True)
    is_deceased = serializers.BooleanField()
    has_photo = serializers.BooleanField()


class ParentLinkSerializer(serializers.Serializer[ParentLink]):
    id = serializers.IntegerField()
    parent_id = serializers.IntegerField()
    child_id = serializers.IntegerField()
    kind = serializers.ChoiceField(choices=choices_of(ParentLinkKind))


class ParentRelationSerializer(serializers.Serializer[ParentRelation]):
    link_id = serializers.IntegerField(source="link.id")
    kind = serializers.ChoiceField(choices=choices_of(ParentLinkKind), source="link.kind")
    person = PersonSummarySerializer(source="relative")


class PartnershipEndSerializer(serializers.Serializer[PartnershipEnd]):
    reason = serializers.ChoiceField(choices=choices_of(PartnershipEndReason))
    date = GenealogicalDateSerializer(allow_null=True, default=None)

    def validate(self, attrs: dict[str, Any]) -> PartnershipEnd:
        return PartnershipEnd(reason=PartnershipEndReason(attrs["reason"]), date=attrs["date"])


class PartnershipTermsSerializer(serializers.Serializer[PartnershipTerms]):
    kind = serializers.ChoiceField(choices=choices_of(PartnershipKind))
    start = LifeEventSerializer()
    end = PartnershipEndSerializer(allow_null=True, default=None)

    def validate(self, attrs: dict[str, Any]) -> PartnershipTerms:
        return PartnershipTerms(kind=PartnershipKind(attrs["kind"]), start=attrs["start"], end=attrs["end"])


class PartnershipSerializer(serializers.Serializer[Partnership]):
    id = serializers.IntegerField()
    first_partner_id = serializers.IntegerField()
    second_partner_id = serializers.IntegerField()
    terms = PartnershipTermsSerializer()


class PartnerRelationSerializer(serializers.Serializer[PartnerRelation]):
    partnership_id = serializers.IntegerField(source="partnership.id")
    terms = PartnershipTermsSerializer(source="partnership.terms")
    partner = PersonSummarySerializer()


class PersonSerializer(serializers.Serializer[PersonDossier]):
    id = serializers.IntegerField(source="person.id")
    given_names = serializers.CharField(source="person.profile.given_names")
    surname = serializers.CharField(source="person.profile.surname")
    sex = serializers.ChoiceField(choices=choices_of(Sex), source="person.profile.sex")
    birth = LifeEventSerializer(source="person.profile.birth")
    death = LifeEventSerializer(source="person.profile.death", allow_null=True)
    biography = serializers.CharField(source="person.profile.biography")
    has_photo = serializers.BooleanField()
    parents = ParentRelationSerializer(many=True)
    children = ParentRelationSerializer(many=True)
    partnerships = PartnerRelationSerializer(many=True)
    updated_at = serializers.DateTimeField(source="person.updated_at")


class PeoplePageSerializer(serializers.Serializer[PeoplePage]):
    count = serializers.IntegerField(source="total")
    next_offset = serializers.SerializerMethodField()
    results = PersonSummarySerializer(source="people", many=True)

    def get_next_offset(self, page: PeoplePage) -> int | None:
        query: PeopleQuery = self.context["query"]
        return next_offset_of(query.offset, len(page.people), page.total)


class FamilyChartSerializer(serializers.Serializer[FamilyChart]):
    focus_id = serializers.IntegerField()
    people = PersonSummarySerializer(many=True)
    parent_links = ParentLinkSerializer(many=True)
    partnerships = PartnershipSerializer(many=True)


class TreeGraphSerializer(serializers.Serializer[TreeGraph]):
    people = PersonSummarySerializer(many=True)
    parent_links = ParentLinkSerializer(many=True)
    partnerships = PartnershipSerializer(many=True)


class FamilyTreeOverviewSerializer(serializers.Serializer[FamilyTreeOverview]):
    id = serializers.IntegerField(source="tree.id")
    name = serializers.CharField(source="tree.name.text")
    home_person_id = serializers.IntegerField(allow_null=True)
    people_count = serializers.IntegerField()
    is_sandbox = serializers.BooleanField(source="tree.is_sandbox")
    largest_upload_bytes = serializers.IntegerField(source="allowance.largest_upload_bytes")


class RefusalSerializer(serializers.Serializer[DomainError]):
    code = serializers.CharField()
    message = serializers.CharField()


class FamilyTreeSummarySerializer(serializers.Serializer[FamilyTreeSummary]):
    id = serializers.IntegerField(source="tree.id")
    name = serializers.CharField(source="tree.name.text")
    is_sandbox = serializers.BooleanField(source="tree.is_sandbox")
    people_count = serializers.IntegerField()
    member_full_names = serializers.ListField(
        child=serializers.CharField(allow_null=True), source="first_member_full_names"
    )
    member_count = serializers.IntegerField()


class FamilyTreeChoiceSerializer(serializers.Serializer[FamilyTreeChoice]):
    count = serializers.IntegerField(source="page.total")
    next_offset = serializers.SerializerMethodField()
    results = FamilyTreeSummarySerializer(source="page.trees", many=True)
    last_opened_tree_id = serializers.IntegerField(allow_null=True)
    start_refusal = RefusalSerializer(allow_null=True)

    def get_next_offset(self, choice: FamilyTreeChoice) -> int | None:
        query: PageQuery = self.context["query"]
        return next_offset_of(query.offset, len(choice.page.trees), choice.page.total)


class TreeMembershipForViewerSerializer(serializers.Serializer[TreeMembershipForViewer]):
    member_id = serializers.IntegerField(source="membership.member.id")
    full_name = serializers.CharField(source="membership.member.full_name", allow_null=True)
    joined_at = serializers.DateTimeField(source="membership.joined_at")
    inviter_id = serializers.IntegerField(source="membership.inviter_id", allow_null=True)
    can_be_removed = serializers.BooleanField()


class TreeMembershipOverviewSerializer(serializers.Serializer[TreeMembershipOverview]):
    count = serializers.IntegerField(source="page.total")
    next_offset = serializers.SerializerMethodField()
    results = TreeMembershipForViewerSerializer(source="page.memberships", many=True)
    viewer_member_id = serializers.IntegerField()
    can_leave = serializers.BooleanField()
    can_hand_over = serializers.BooleanField()
    can_delete = serializers.BooleanField()
    invitation_refusal = RefusalSerializer(allow_null=True)

    def get_next_offset(self, overview: TreeMembershipOverview) -> int | None:
        query: PageQuery = self.context["query"]
        return next_offset_of(query.offset, len(overview.page.memberships), overview.page.total)


class TreeInvitationForViewerSerializer(serializers.Serializer[TreeInvitationForViewer]):
    id = serializers.IntegerField(source="invitation.id")
    inviter_id = serializers.IntegerField(source="invitation.inviter_id")
    inviter_full_name = serializers.CharField(source="inviter.full_name", allow_null=True)
    expires_at = serializers.DateTimeField(source="invitation.expires_at")
    can_be_cancelled = serializers.BooleanField()


class TreeInvitationPageSerializer(serializers.Serializer[TreeInvitationPage]):
    count = serializers.IntegerField(source="total")
    next_offset = serializers.SerializerMethodField()
    results = TreeInvitationForViewerSerializer(source="invitations", many=True)

    def get_next_offset(self, page: TreeInvitationPage) -> int | None:
        query: PageQuery = self.context["query"]
        return next_offset_of(query.offset, len(page.invitations), page.total)


class NewTreeInvitationSerializer(serializers.Serializer[NewTreeInvitation]):
    id = serializers.IntegerField(source="invitation.id")
    token = serializers.CharField(source="token.text")
    expires_at = serializers.DateTimeField(source="invitation.expires_at")


class TreeInvitationPreviewSerializer(serializers.Serializer[TreeInvitationPreview]):
    tree_id = serializers.IntegerField(source="tree.id")
    tree_name = serializers.CharField(source="tree.name.text")
    inviter_full_name = serializers.CharField(source="inviter.full_name", allow_null=True)
    people_count = serializers.IntegerField()
    expires_at = serializers.DateTimeField(source="invitation.expires_at")
    is_member = serializers.BooleanField()
    join_refusal = RefusalSerializer(allow_null=True)


class AcceptedTreeInvitationSerializer(serializers.Serializer[TreeId]):
    tree_id = serializers.IntegerField(source="*")


class ViewerSerializer(serializers.Serializer[Principal]):
    username = serializers.CharField()
    display_name = serializers.CharField()
    is_guest = serializers.BooleanField()


class SkippedRecordSerializer(serializers.Serializer[SkippedRecord]):
    location = serializers.CharField()
    reason = serializers.CharField()


class ImportReportSerializer(serializers.Serializer[ImportReport]):
    people_count = serializers.IntegerField()
    parent_link_count = serializers.IntegerField()
    partnership_count = serializers.IntegerField()
    photo_count = serializers.IntegerField()
    skipped = SkippedRecordSerializer(many=True)
    skipped_count = serializers.IntegerField()


class ImportResultSerializer(serializers.Serializer[ImportOutcome]):
    people_count = serializers.IntegerField(source="report.people_count")
    parent_link_count = serializers.IntegerField(source="report.parent_link_count")
    partnership_count = serializers.IntegerField(source="report.partnership_count")
    photo_count = serializers.IntegerField(source="report.photo_count")
    skipped = SkippedRecordSerializer(source="report.skipped", many=True)
    skipped_count = serializers.IntegerField(source="report.skipped_count")
    home_person_id = serializers.IntegerField(allow_null=True)


class ParentLinkInputSerializer(serializers.Serializer[ParentLinkDraft]):
    parent_id = serializers.IntegerField(min_value=1)
    child_id = serializers.IntegerField(min_value=1)
    kind = serializers.ChoiceField(choices=choices_of(ParentLinkKind))

    def validate(self, attrs: dict[str, Any]) -> ParentLinkDraft:
        return ParentLinkDraft(
            parent_id=PersonId(attrs["parent_id"]),
            child_id=PersonId(attrs["child_id"]),
            kind=ParentLinkKind(attrs["kind"]),
        )


class ParentLinkKindInputSerializer(serializers.Serializer[ParentLinkKind]):
    kind = serializers.ChoiceField(choices=choices_of(ParentLinkKind))

    def validate(self, attrs: dict[str, Any]) -> ParentLinkKind:
        return ParentLinkKind(attrs["kind"])


class PartnershipInputSerializer(serializers.Serializer[PartnershipDraft]):
    first_partner_id = serializers.IntegerField(min_value=1)
    second_partner_id = serializers.IntegerField(min_value=1)
    terms = PartnershipTermsSerializer()

    def validate(self, attrs: dict[str, Any]) -> PartnershipDraft:
        return PartnershipDraft(
            first_partner_id=PersonId(attrs["first_partner_id"]),
            second_partner_id=PersonId(attrs["second_partner_id"]),
            terms=attrs["terms"],
        )


class PartnershipTermsInputSerializer(serializers.Serializer[PartnershipTerms]):
    terms = PartnershipTermsSerializer()

    def validate(self, attrs: dict[str, Any]) -> PartnershipTerms:
        terms: PartnershipTerms = attrs["terms"]
        return terms


class NewPersonLinkInputSerializer(serializers.Serializer[NewPersonLinkDraft]):
    person = PersonProfileSerializer()
    kind = serializers.ChoiceField(choices=choices_of(ParentLinkKind))

    def validate(self, attrs: dict[str, Any]) -> NewPersonLinkDraft:
        return NewPersonLinkDraft(profile=attrs["person"], kind=ParentLinkKind(attrs["kind"]))


class NewPersonPartnershipInputSerializer(serializers.Serializer[NewPersonPartnershipDraft]):
    person = PersonProfileSerializer()
    terms = PartnershipTermsSerializer()

    def validate(self, attrs: dict[str, Any]) -> NewPersonPartnershipDraft:
        return NewPersonPartnershipDraft(profile=attrs["person"], terms=attrs["terms"])


@dataclass(frozen=True, slots=True)
class HomePersonChoice:
    person_id: PersonId | None


class HomePersonInputSerializer(serializers.Serializer[HomePersonChoice]):
    person_id = serializers.IntegerField(min_value=1, allow_null=True)

    def validate(self, attrs: dict[str, Any]) -> HomePersonChoice:
        person_id = attrs["person_id"]
        return HomePersonChoice(None if person_id is None else PersonId(person_id))


class PeopleQuerySerializer(serializers.Serializer[PeopleQuery]):
    search = serializers.CharField(max_length=MAX_SEARCH_LENGTH, allow_blank=True, default="")
    offset = serializers.IntegerField(min_value=0, default=0)
    limit = serializers.IntegerField(min_value=1, max_value=MAX_PAGE_SIZE, default=DEFAULT_PAGE_SIZE)

    def validate(self, attrs: dict[str, Any]) -> PeopleQuery:
        return domain_value(
            lambda: PeopleQuery(text=attrs["search"], offset=attrs["offset"], limit=attrs["limit"])
        )


class PageQueryInputSerializer(serializers.Serializer[PageQuery]):
    offset = serializers.IntegerField(min_value=0, default=0)
    limit = serializers.IntegerField(min_value=1, max_value=MAX_PAGE_SIZE, default=DEFAULT_PAGE_SIZE)

    def validate(self, attrs: dict[str, Any]) -> PageQuery:
        return domain_value(lambda: PageQuery(offset=attrs["offset"], limit=attrs["limit"]))


class FamilyTreeNameInputSerializer(serializers.Serializer[FamilyTreeName]):
    name = serializers.CharField(allow_blank=True)

    def validate(self, attrs: dict[str, Any]) -> FamilyTreeName:
        return FamilyTreeName(attrs["name"])


class HandOverInputSerializer(serializers.Serializer[MemberId]):
    member_id = serializers.IntegerField(min_value=1)

    def validate(self, attrs: dict[str, Any]) -> MemberId:
        return MemberId(attrs["member_id"])


class TreeInvitationTokenInputSerializer(serializers.Serializer[TreeInvitationToken]):
    token = serializers.CharField(max_length=LONGEST_TREE_INVITATION_TOKEN)

    def validate(self, attrs: dict[str, Any]) -> TreeInvitationToken:
        return TreeInvitationToken(attrs["token"])


class CandidateQuerySerializer(serializers.Serializer[str]):
    search = serializers.CharField(max_length=MAX_SEARCH_LENGTH, allow_blank=True, default="")

    def validate(self, attrs: dict[str, Any]) -> str:
        search: str = attrs["search"]
        return search


class ExportQuerySerializer(serializers.Serializer[InterchangeFormat]):
    format = serializers.ChoiceField(choices=choices_of(InterchangeFormat))

    def validate(self, attrs: dict[str, Any]) -> InterchangeFormat:
        return InterchangeFormat(attrs["format"])


class UploadSerializer(serializers.Serializer[bytes]):
    file = serializers.FileField()
