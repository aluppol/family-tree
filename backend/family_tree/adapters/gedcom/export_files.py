import tempfile
from collections.abc import Callable
from contextlib import ExitStack
from typing import BinaryIO


def export_file_written_by(fill: Callable[[BinaryIO], None]) -> BinaryIO:
    with ExitStack() as closing_on_failure:
        export_file = closing_on_failure.enter_context(tempfile.TemporaryFile())
        fill(export_file)
        export_file.seek(0)
        closing_on_failure.pop_all()
        return export_file
