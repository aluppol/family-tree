from family_tree.adapters.gedcom.archive import is_gedzip, open_gedzip
from family_tree.adapters.gedcom.document import map_document
from family_tree.adapters.gedcom.errors import too_large
from family_tree.adapters.gedcom.limits import MEGABYTE
from family_tree.adapters.gedcom.parsing import parse_gedcom
from family_tree.adapters.gedcom.photo_sources import NoPhotoSource, archive_photo_source
from family_tree.adapters.gedcom.schema import GEDZIP_SCHEMA, PLAIN_TEXT_SCHEMA
from family_tree.domain.interchange import InterchangeDocument, ReadingLimits


class GedcomReader:
    def read(self, payload: bytes, limits: ReadingLimits) -> InterchangeDocument:
        if len(payload) > limits.largest_upload_bytes:
            raise too_large(f"The file is larger than {limits.largest_upload_bytes // MEGABYTE} MB.")
        if is_gedzip(payload):
            return _read_gedzip(payload, limits)
        return map_document(parse_gedcom(payload, limits), NoPhotoSource(), PLAIN_TEXT_SCHEMA, limits)


def _read_gedzip(payload: bytes, limits: ReadingLimits) -> InterchangeDocument:
    archive = open_gedzip(payload, limits)
    gedcom = parse_gedcom(archive.gedcom, limits)
    return map_document(gedcom, archive_photo_source(archive, gedcom), GEDZIP_SCHEMA, limits)
