from django.contrib.postgres.functions import TransactionNow

INVITATIONS_OPEN_SINCE = "CURRENT_TIMESTAMP - %(tree_invitation_validity)s"
INACTIVITY_CUTOFF = "CURRENT_TIMESTAMP - make_interval(days => %(inactivity_days)s)"


def transaction_time() -> TransactionNow:
    return TransactionNow()
