import errno
from typing import BinaryIO

import pytest

from family_tree.adapters.gedcom.export_files import export_file_written_by


def test_a_file_whose_writing_fails_is_closed_and_the_failure_is_raised() -> None:
    handed_files: list[BinaryIO] = []

    def fill_until_the_disk_is_full(export_file: BinaryIO) -> None:
        handed_files.append(export_file)
        export_file.write(b"0 HEAD\n")
        raise OSError(errno.ENOSPC, "No space left on device")

    with pytest.raises(OSError, match="No space left on device"):
        export_file_written_by(fill_until_the_disk_is_full)
    assert [export_file.closed for export_file in handed_files] == [True]
