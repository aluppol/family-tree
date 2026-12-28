from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from family_tree.api.management.inactivity import activity_line, add_period_argument, inactivity_period_of
from family_tree.dependencies import container


class Command(BaseCommand):
    help = (
        "Delete, with their people, links and photos, the family trees whose every member is one that "
        "inactive_members DAYS lists; those members leave the other trees unless they started them, and "
        "a member left without a tree is removed. Guests and administrators are never removed; the Keycloak "
        "account stays."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        add_period_argument(parser)

    def handle(self, *_args: Any, **options: Any) -> None:
        period = inactivity_period_of(options["days"])
        services = container()
        inactive = services.members.list_inactive_members(period)
        services.memberships.remove_inactive_members_and_abandoned_trees(period)
        self.stdout.write(
            f"Inactive for at least {period.days} day(s): {len(inactive)}. Trees without an active member "
            "are deleted; these members leave the other trees unless they started them."
        )
        for activity in inactive:
            self.stdout.write(activity_line(activity))
