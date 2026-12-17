from collections.abc import Sequence

from family_tree.adapters.gedcom.families import map_families
from family_tree.adapters.gedcom.individuals import map_people
from family_tree.adapters.gedcom.nodes import GedcomFile
from family_tree.adapters.gedcom.photo_sources import PhotoSource
from family_tree.adapters.gedcom.survey import Supported, survey_unsupported
from family_tree.domain.interchange import InterchangeDocument, ReadingLimits


def map_document(
    gedcom: GedcomFile, photos: PhotoSource, schema: Sequence[Supported], limits: ReadingLimits
) -> InterchangeDocument:
    people = map_people(gedcom, photos, limits.most_note_characters)
    families = map_families(gedcom)
    unsupported = survey_unsupported(gedcom.records, schema)
    return InterchangeDocument(
        people=people.values,
        parent_links=tuple(link for family in families.values for link in family.parent_links),
        partnerships=tuple(
            family.partnership for family in families.values if family.partnership is not None
        ),
        skipped=people.skipped.followed_by(families.skipped, unsupported),
    )
