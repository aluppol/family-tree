import re
from collections.abc import Sequence
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from family_tree.dependencies import container
from family_tree.domain.identifiers import MemberId, TreeId
from family_tree.domain.memberships import HandOverPicksNeeded, SharedTreeOfCreator

HAND_OVER = re.compile(r"(?P<tree_id>[1-9][0-9]*)=(?P<new_creator_id>[1-9][0-9]*)")


class Command(BaseCommand):
    help = (
        "Remove a member's account from Family Tree: the trees where they are alone are deleted with "
        "everything in them, their other memberships end, their invitees pass up and their invitation links "
        "stop working. Each shared tree they started needs --hand-over TREE_ID=MEMBER_ID. The Keycloak "
        "account stays."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("subject", help="The member's Keycloak subject.")
        parser.add_argument(
            "--hand-over",
            action="append",
            default=[],
            dest="hand_overs",
            metavar="TREE_ID=MEMBER_ID",
            help="The member who takes over a shared tree this member started.",
        )

    def handle(self, *_args: Any, **options: Any) -> None:
        new_creator_id_by_tree_id = new_creator_id_by_tree_id_of(options["hand_overs"])
        services = container()
        member = services.members.find_by_subject(options["subject"])
        if member is None:
            self.stdout.write("Family Tree holds no data for this subject.")
            return
        try:
            services.memberships.remove_member_account(member.id, new_creator_id_by_tree_id)
        except HandOverPicksNeeded as refusal:
            self._write_shared_trees(refusal.shared_trees)
            raise CommandError(refusal.message) from refusal
        self.stdout.write(
            "Family Tree deleted this member, the family trees where they were alone with everything in "
            "them, their membership in every other family tree and their invitation links. The people, "
            "links, marriages and photos they added stay in those trees for the others."
        )

    def _write_shared_trees(self, shared_trees: Sequence[SharedTreeOfCreator]) -> None:
        for shared_tree in shared_trees:
            self.stdout.write(f'Family tree {shared_tree.tree.id} "{shared_tree.tree.name.text}":')
            for other_member in shared_tree.other_members:
                self.stdout.write(f"  member {other_member.id}  {other_member.full_name or '(no full name)'}")


def new_creator_id_by_tree_id_of(hand_overs: Sequence[str]) -> dict[TreeId, MemberId]:
    new_creator_id_by_tree_id: dict[TreeId, MemberId] = {}
    for hand_over in hand_overs:
        hand_over_ids = HAND_OVER.fullmatch(hand_over)
        if hand_over_ids is None:
            raise CommandError(f"Write each hand-over as TREE_ID=MEMBER_ID, not {hand_over!r}.")
        tree_id = TreeId(int(hand_over_ids["tree_id"]))
        if tree_id in new_creator_id_by_tree_id:
            raise CommandError(f"Family tree {tree_id} has more than one hand-over.")
        new_creator_id_by_tree_id[tree_id] = MemberId(int(hand_over_ids["new_creator_id"]))
    return new_creator_id_by_tree_id
