from django.db import connections
from django.db.models import Q, QuerySet
from django.db.models.functions import Now, TruncDay

from family_tree.adapters.persistence.changes import change_stamps
from family_tree.adapters.persistence.clock import INACTIVITY_CUTOFF
from family_tree.adapters.persistence.mappers import MemberActivityMapper, MemberMapper
from family_tree.adapters.persistence.models import MemberRecord
from family_tree.adapters.persistence.rows import fetch_rows_as_mappings
from family_tree.domain.errors import NotFound
from family_tree.domain.family_trees import Principal
from family_tree.domain.identifiers import MemberId
from family_tree.domain.members import InactivityPeriod, Member, MemberActivity

INACTIVE_MEMBER = f"NOT member.was_seen_as_administrator AND member.last_active_at <= {INACTIVITY_CUTOFF}"
MEMBER_NOT_FOUND = "This member is not known."


class DjangoMemberRepository:
    def __init__(self, database_alias: str) -> None:
        self._database = database_alias

    def add_if_missing(self, principal: Principal) -> None:
        with connections[self._database].cursor() as cursor:
            cursor.execute(
                """
INSERT INTO member (subject, full_name, last_active_at, was_seen_as_administrator)
VALUES (%(subject)s, %(full_name)s, STATEMENT_TIMESTAMP(), %(is_administrator)s)
ON CONFLICT (subject) DO NOTHING
""",
                {
                    "subject": principal.subject,
                    "full_name": principal.full_name,
                    "is_administrator": principal.is_administrator(),
                },
            )

    def get_by_subject(self, subject: str) -> Member:
        member = self.find_by_subject(subject)
        if member is None:
            raise NotFound("member.not_found", MEMBER_NOT_FOUND)
        return member

    def find_by_subject(self, subject: str) -> Member | None:
        record = self._records().filter(subject=subject).first()
        return None if record is None else MemberMapper.to_entity(record)

    def get(self, member_id: MemberId) -> Member:
        record = self._records().filter(id=member_id).first()
        if record is None:
            raise NotFound("member.not_found", MEMBER_NOT_FOUND)
        return MemberMapper.to_entity(record)

    def lock(self, member_id: MemberId) -> None:
        if not self._records().select_for_update(no_key=True).filter(id=member_id).exists():
            raise NotFound("member.not_found", MEMBER_NOT_FOUND)

    def record_activity(self, principal: Principal) -> None:
        unrecorded = _not_active_today() | _full_name_differs(principal)
        self._member_of(principal).filter(unrecorded).update(
            last_active_at=Now(), full_name=principal.full_name, **change_stamps()
        )

    def record_administrator_activity(self, principal: Principal) -> None:
        unrecorded = _not_active_today() | Q(was_seen_as_administrator=False) | _full_name_differs(principal)
        self._member_of(principal).filter(unrecorded).update(
            last_active_at=Now(),
            full_name=principal.full_name,
            was_seen_as_administrator=True,
            **change_stamps(),
        )

    def count_members(self) -> int:
        return self._records().count()

    def list_inactive_members(self, period: InactivityPeriod) -> list[MemberActivity]:
        with connections[self._database].cursor() as cursor:
            cursor.execute(
                with_inactive_member("""
SELECT member.subject, member.last_active_at
FROM member
WHERE {inactive_member}
ORDER BY member.last_active_at, member.id
"""),
                inactivity_parameters(period),
            )
            return [MemberActivityMapper.from_row(row) for row in fetch_rows_as_mappings(cursor)]

    def lock_inactive_members(self, period: InactivityPeriod) -> None:
        with connections[self._database].cursor() as cursor:
            cursor.execute(
                with_inactive_member("""
SELECT member.id
FROM member
WHERE {inactive_member}
ORDER BY member.id
FOR NO KEY UPDATE
"""),
                inactivity_parameters(period),
            )

    def delete_inactive_members_without_trees(self, period: InactivityPeriod) -> None:
        with connections[self._database].cursor() as cursor:
            cursor.execute(
                with_inactive_member("""
DELETE FROM member
USING member AS member_without_trees
LEFT JOIN tree_membership ON tree_membership.member_id = member_without_trees.id
WHERE member.id = member_without_trees.id AND tree_membership.member_id IS NULL AND {inactive_member}
"""),
                inactivity_parameters(period),
            )

    def delete(self, member_id: MemberId) -> None:
        with connections[self._database].cursor() as cursor:
            cursor.execute("DELETE FROM member WHERE member.id = %(member_id)s", {"member_id": member_id})

    def _records(self) -> QuerySet[MemberRecord]:
        return MemberRecord.objects.using(self._database)

    def _member_of(self, principal: Principal) -> QuerySet[MemberRecord]:
        return self._records().filter(subject=principal.subject)


def with_inactive_member(statement: str) -> str:
    return statement.format(inactive_member=INACTIVE_MEMBER)


def inactivity_parameters(period: InactivityPeriod) -> dict[str, int]:
    return {"inactivity_days": period.days}


def _not_active_today() -> Q:
    return Q(last_active_at__isnull=True) | Q(last_active_at__lt=TruncDay(Now()))


def _full_name_differs(principal: Principal) -> Q:
    return ~Q(full_name=principal.full_name)
