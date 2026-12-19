import zipfile
from collections.abc import Mapping
from functools import partial
from typing import BinaryIO

from family_tree.adapters.gedcom.archive import GEDZIP_GEDCOM_NAME
from family_tree.adapters.gedcom.export_files import export_file_written_by
from family_tree.adapters.gedcom.export_records import MediaFile
from family_tree.adapters.gedcom.gedcom7_writer import GEDCOM_7_DIALECT
from family_tree.adapters.gedcom.rendering import render_gedcom
from family_tree.domain.enums import PhotoType
from family_tree.domain.identifiers import PersonId
from family_tree.domain.ports import ExportedTree

_EXTENSIONS = {PhotoType.JPEG: "jpg", PhotoType.PNG: "png", PhotoType.WEBP: "webp"}
_FIXED_TIMESTAMP = (1980, 1, 1, 0, 0, 0)
_UNIX_SYSTEM = 3
_READABLE_FILE_MODE = 0o644 << 16


class GedzipWriter:
    def write(self, tree: ExportedTree) -> BinaryIO:
        media_files = _media_files(tree.photo_type_by_person_id())
        return export_file_written_by(partial(_write_archive, tree, media_files))


def _media_files(photo_type_by_person_id: Mapping[PersonId, PhotoType]) -> Mapping[PersonId, MediaFile]:
    return {
        person_id: MediaFile(
            person_id=person_id, path=f"media/I{person_id}.{_EXTENSIONS[photo_type]}", media_type=photo_type
        )
        for person_id, photo_type in photo_type_by_person_id.items()
    }


def _write_archive(
    tree: ExportedTree, media_files: Mapping[PersonId, MediaFile], export_file: BinaryIO
) -> None:
    with zipfile.ZipFile(export_file, "w") as archive:
        with archive.open(_entry(GEDZIP_GEDCOM_NAME, zipfile.ZIP_DEFLATED), "w") as gedcom:
            gedcom.writelines(render_gedcom(tree, GEDCOM_7_DIALECT, media_files))
        for person_photo in tree.photos_in_id_order():
            photo_entry = _entry(media_files[person_photo.person_id].path, zipfile.ZIP_STORED)
            archive.writestr(photo_entry, person_photo.photo.content)


def _entry(name: str, compression: int) -> zipfile.ZipInfo:
    entry = zipfile.ZipInfo(name, date_time=_FIXED_TIMESTAMP)
    entry.compress_type = compression
    entry.create_system = _UNIX_SYSTEM
    entry.external_attr = _READABLE_FILE_MODE
    return entry
