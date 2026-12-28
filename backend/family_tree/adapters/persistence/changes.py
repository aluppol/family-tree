from django.db.models import F
from django.db.models.expressions import Combinable
from django.db.models.functions import Now


def change_stamps() -> dict[str, Combinable]:
    return {"updated_at": Now(), "change_count": F("change_count") + 1}
