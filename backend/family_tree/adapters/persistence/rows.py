from typing import Any

from django.db.backends.utils import CursorWrapper


def fetch_rows_as_mappings(cursor: CursorWrapper) -> list[dict[str, Any]]:
    column_names = [column.name for column in cursor.description]
    return [dict(zip(column_names, row, strict=True)) for row in cursor.fetchall()]
