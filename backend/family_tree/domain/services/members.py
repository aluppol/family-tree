from family_tree.domain.family_trees import Principal
from family_tree.domain.members import InactivityPeriod, Member, MemberActivity
from family_tree.domain.ports import MemberRepository, UnitOfWork


class MemberService:
    def __init__(self, *, unit_of_work: UnitOfWork, members: MemberRepository) -> None:
        self._unit_of_work = unit_of_work
        self._members = members

    def record_activity(self, principal: Principal) -> None:
        if not principal.is_member():
            return
        with self._unit_of_work:
            self._record(principal)
            self._unit_of_work.commit()

    def count_members(self) -> int:
        return self._members.count_members()

    def list_inactive_members(self, period: InactivityPeriod) -> list[MemberActivity]:
        return self._members.list_inactive_members(period)

    def find_by_subject(self, subject: str) -> Member | None:
        return self._members.find_by_subject(subject)

    def _record(self, principal: Principal) -> None:
        if principal.is_administrator():
            self._members.record_administrator_activity(principal)
        else:
            self._members.record_activity(principal)
