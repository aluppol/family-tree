from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from family_tree.adapters.persistence.models import (
    FamilyTreeRecord,
    GuestSandboxRecord,
    MemberRecord,
    ParentLinkRecord,
    PartnershipRecord,
    PersonPhotoRecord,
    PersonRecord,
    TreeMembershipRecord,
)
from family_tree.domain.date_notation import format_date_notation, parse_date_notation
from family_tree.domain.dates import GenealogicalDate
from family_tree.domain.enums import (
    ParentLinkKind,
    PartnershipEndReason,
    PartnershipKind,
    PhotoType,
    Sex,
)
from family_tree.domain.family_trees import FamilyTree, FamilyTreeName, GuestSandbox
from family_tree.domain.identifiers import (
    MemberId,
    ParentLinkId,
    PartnershipId,
    PersonId,
    TreeId,
    TreeInvitationId,
)
from family_tree.domain.members import Member, MemberActivity
from family_tree.domain.memberships import SharedTreeOfCreator, TreeMembership
from family_tree.domain.people import LifeEvent, Person, PersonProfile
from family_tree.domain.photos import Photo
from family_tree.domain.read_models import (
    FamilyTreeSummary,
    PersonSummary,
    TreeInvitationForViewer,
    TreeMembershipForViewer,
)
from family_tree.domain.relationships import ParentLink, Partnership, PartnershipEnd, PartnershipTerms
from family_tree.domain.tree_invitations import TreeInvitation

SUMMARY_COLUMNS = ("id", "given_names", "surname", "sex", "birth_date", "death_date", "is_deceased")


class FamilyTreeMapper:
    @staticmethod
    def to_member_tree(record: FamilyTreeRecord) -> FamilyTree:
        return FamilyTree(id=TreeId(record.id), name=FamilyTreeName(record.name), is_sandbox=False)

    @staticmethod
    def to_sandbox_tree(record: FamilyTreeRecord) -> FamilyTree:
        return FamilyTree(id=TreeId(record.id), name=FamilyTreeName(record.name), is_sandbox=True)

    @staticmethod
    def from_row(row: Mapping[str, Any]) -> FamilyTree:
        return FamilyTree(
            id=TreeId(row["id"]), name=FamilyTreeName(row["name"]), is_sandbox=row["is_sandbox"]
        )


class FamilyTreeSummaryMapper:
    @staticmethod
    def member_tree_from_row(row: Mapping[str, Any]) -> FamilyTreeSummary:
        return FamilyTreeSummary(
            tree=FamilyTree(id=TreeId(row["id"]), name=FamilyTreeName(row["name"]), is_sandbox=False),
            people_count=row["people_count"],
            first_member_full_names=tuple(row["first_member_full_names"]),
            member_count=row["member_count"],
        )

    @staticmethod
    def sandbox_from_row(row: Mapping[str, Any]) -> FamilyTreeSummary:
        return FamilyTreeSummary(
            tree=FamilyTree(id=TreeId(row["id"]), name=FamilyTreeName(row["name"]), is_sandbox=True),
            people_count=row["people_count"],
            first_member_full_names=(),
            member_count=0,
        )


class GuestSandboxMapper:
    @staticmethod
    def to_entity(record: GuestSandboxRecord) -> GuestSandbox:
        return GuestSandbox(
            tree=FamilyTreeMapper.to_sandbox_tree(record.tree),
            session_key=record.session_key,
            home_person_id=person_id_of(record.home_person_id),
        )


class MemberMapper:
    @staticmethod
    def to_entity(record: MemberRecord) -> Member:
        return Member(id=MemberId(record.id), subject=record.subject, full_name=record.full_name)


class TreeMembershipMapper:
    @staticmethod
    def to_entity(record: TreeMembershipRecord) -> TreeMembership:
        return TreeMembership(
            tree_id=TreeId(record.tree_id),
            member=MemberMapper.to_entity(record.member),
            inviter_id=member_id_of(record.inviter_id),
            home_person_id=person_id_of(record.home_person_id),
            joined_at=record.created_at,
        )

    @staticmethod
    def for_viewer_from_row(row: Mapping[str, Any]) -> TreeMembershipForViewer:
        return TreeMembershipForViewer(
            membership=TreeMembership(
                tree_id=TreeId(row["tree_id"]),
                member=Member(
                    id=MemberId(row["member_id"]), subject=row["subject"], full_name=row["full_name"]
                ),
                inviter_id=member_id_of(row["inviter_id"]),
                home_person_id=person_id_of(row["home_person_id"]),
                joined_at=row["joined_at"],
            ),
            can_be_removed=row["can_be_removed"],
        )


class SharedTreeOfCreatorMapper:
    @staticmethod
    def from_rows(rows: Sequence[Mapping[str, Any]]) -> SharedTreeOfCreator:
        return SharedTreeOfCreator(
            tree=FamilyTree(id=TreeId(rows[0]["id"]), name=FamilyTreeName(rows[0]["name"]), is_sandbox=False),
            other_members=tuple(
                Member(id=MemberId(row["member_id"]), subject=row["subject"], full_name=row["full_name"])
                for row in rows
            ),
        )


class TreeInvitationMapper:
    @staticmethod
    def from_row(row: Mapping[str, Any]) -> TreeInvitation:
        return TreeInvitation(
            id=TreeInvitationId(row["id"]),
            tree_id=TreeId(row["tree_id"]),
            inviter_id=MemberId(row["inviter_id"]),
            expires_at=row["expires_at"],
            accepted_at=row["accepted_at"],
            is_expired=row["is_expired"],
        )

    @staticmethod
    def for_viewer_from_row(row: Mapping[str, Any]) -> TreeInvitationForViewer:
        return TreeInvitationForViewer(
            invitation=TreeInvitationMapper.from_row(row),
            inviter=Member(
                id=MemberId(row["inviter_id"]),
                subject=row["inviter_subject"],
                full_name=row["inviter_full_name"],
            ),
            can_be_cancelled=row["can_be_cancelled"],
        )


class MemberActivityMapper:
    @staticmethod
    def from_row(row: Mapping[str, Any]) -> MemberActivity:
        return MemberActivity(subject=row["subject"], last_active_at=row["last_active_at"])


class PersonMapper:
    @staticmethod
    def to_entity(record: PersonRecord) -> Person:
        return Person(
            id=PersonId(record.id),
            tree_id=TreeId(record.tree_id),
            profile=PersonMapper.to_profile(record),
            updated_at=record.updated_at,
        )

    @staticmethod
    def to_profile(record: PersonRecord) -> PersonProfile:
        death = LifeEvent(date=date_from_notation(record.death_date), place=record.death_place)
        return PersonProfile(
            given_names=record.given_names,
            surname=record.surname,
            sex=Sex(record.sex),
            birth=LifeEvent(date=date_from_notation(record.birth_date), place=record.birth_place),
            death=death if record.is_deceased else None,
            biography=record.biography,
        )

    @staticmethod
    def to_columns(profile: PersonProfile) -> dict[str, Any]:
        death = profile.death or LifeEvent()
        return {
            "given_names": profile.given_names,
            "surname": profile.surname,
            "sex": profile.sex.value,
            "birth_date": notation_of(profile.birth.date),
            "birth_sort_date": sort_date_of(profile.birth.date),
            "birth_place": profile.birth.place,
            "is_deceased": profile.is_deceased(),
            "death_date": notation_of(death.date),
            "death_place": death.place,
            "biography": profile.biography,
        }

    @staticmethod
    def to_record(tree_id: TreeId, profile: PersonProfile) -> PersonRecord:
        return PersonRecord(tree_id=tree_id, **PersonMapper.to_columns(profile))

    @staticmethod
    def summary_from_row(row: Mapping[str, Any]) -> PersonSummary:
        return PersonSummary(
            id=PersonId(row["id"]),
            given_names=row["given_names"],
            surname=row["surname"],
            sex=Sex(row["sex"]),
            birth_date=date_from_notation(row["birth_date"]),
            death_date=date_from_notation(row["death_date"]),
            is_deceased=row["is_deceased"],
            has_photo=row["has_photo"],
        )


class ParentLinkMapper:
    @staticmethod
    def to_entity(record: ParentLinkRecord) -> ParentLink:
        return ParentLink(
            id=ParentLinkId(record.id),
            tree_id=TreeId(record.tree_id),
            parent_id=PersonId(record.parent_id),
            child_id=PersonId(record.child_id),
            kind=ParentLinkKind(record.kind),
        )

    @staticmethod
    def to_record(tree_id: TreeId, link: tuple[PersonId, PersonId, ParentLinkKind]) -> ParentLinkRecord:
        parent_id, child_id, kind = link
        return ParentLinkRecord(tree_id=tree_id, parent_id=parent_id, child_id=child_id, kind=kind.value)


class PartnershipMapper:
    @staticmethod
    def to_entity(record: PartnershipRecord) -> Partnership:
        return Partnership(
            id=PartnershipId(record.id),
            tree_id=TreeId(record.tree_id),
            first_partner_id=PersonId(record.first_partner_id),
            second_partner_id=PersonId(record.second_partner_id),
            terms=PartnershipMapper.to_terms(record),
        )

    @staticmethod
    def to_terms(record: PartnershipRecord) -> PartnershipTerms:
        end = None
        if record.end_reason is not None:
            end = PartnershipEnd(
                reason=PartnershipEndReason(record.end_reason), date=date_from_notation(record.end_date)
            )
        return PartnershipTerms(
            kind=PartnershipKind(record.kind),
            start=LifeEvent(date=date_from_notation(record.start_date), place=record.start_place),
            end=end,
        )

    @staticmethod
    def to_columns(terms: PartnershipTerms) -> dict[str, Any]:
        return {
            "kind": terms.kind.value,
            "start_date": notation_of(terms.start.date),
            "start_sort_date": sort_date_of(terms.start.date),
            "start_place": terms.start.place,
            "end_reason": None if terms.end is None else terms.end.reason.value,
            "end_date": None if terms.end is None else notation_of(terms.end.date),
        }

    @staticmethod
    def to_record(
        tree_id: TreeId, partnership: tuple[PersonId, PersonId, PartnershipTerms]
    ) -> PartnershipRecord:
        first_partner_id, second_partner_id, terms = partnership
        return PartnershipRecord(
            tree_id=tree_id,
            first_partner_id=first_partner_id,
            second_partner_id=second_partner_id,
            **PartnershipMapper.to_columns(terms),
        )


class PhotoMapper:
    @staticmethod
    def to_photo(record: PersonPhotoRecord) -> Photo:
        return Photo(PhotoType(record.media_type), bytes(record.content))


def person_id_of(record_id: int | None) -> PersonId | None:
    return None if record_id is None else PersonId(record_id)


def member_id_of(record_id: int | None) -> MemberId | None:
    return None if record_id is None else MemberId(record_id)


def date_from_notation(notation: str | None) -> GenealogicalDate | None:
    return None if notation is None else parse_date_notation(notation)


def notation_of(genealogical_date: GenealogicalDate | None) -> str | None:
    return None if genealogical_date is None else format_date_notation(genealogical_date)


def sort_date_of(genealogical_date: GenealogicalDate | None) -> date | None:
    return None if genealogical_date is None else genealogical_date.sort_key()
