from collections.abc import Mapping
from dataclasses import dataclass

from family_tree.adapters.gedcom.mapped import (
    Collected,
    Mapped,
    broken_reference,
    collected,
    repeated_identifier,
    skipped_at,
)
from family_tree.adapters.gedcom.nodes import VOID_POINTER, GedcomFile, GedcomNode
from family_tree.adapters.gedcom.partnership_terms import map_partnership_terms
from family_tree.domain.enums import ParentLinkKind
from family_tree.domain.interchange import (
    NOTHING_SKIPPED,
    InterchangeParentLink,
    InterchangePartnership,
    skipped_records_of,
)

MAX_CHILDREN_PER_FAMILY = 100
_KIND_BY_PEDIGREE = {
    "BIRTH": ParentLinkKind.BIRTH,
    "ADOPTED": ParentLinkKind.ADOPTED,
    "FOSTER": ParentLinkKind.FOSTER,
}

type PedigreeIndex = Mapping[tuple[str, str], str]


@dataclass(frozen=True, slots=True, kw_only=True)
class FamilyLinks:
    partnership: InterchangePartnership | None
    parent_links: tuple[InterchangeParentLink, ...]


def map_families(gedcom: GedcomFile) -> Collected[FamilyLinks]:
    pedigrees = pedigree_index(gedcom)
    families = collected(gedcom.distinct_records("FAM"), lambda family: map_family(family, gedcom, pedigrees))
    repeated = skipped_records_of(repeated_identifier(record) for record in gedcom.repeated_records("FAM"))
    return Collected(families.values, families.skipped.followed_by(repeated))


def pedigree_index(gedcom: GedcomFile) -> PedigreeIndex:
    return {
        (individual.xref, link.pointer): link.child_text("PEDI").strip().upper()
        for individual in gedcom.distinct_records("INDI")
        if individual.xref is not None
        for link in reversed(individual.children_tagged("FAMC"))
        if link.pointer is not None
    }


def map_family(family: GedcomNode, gedcom: GedcomFile, pedigrees: PedigreeIndex) -> Mapped[FamilyLinks]:
    partners = _partners(family, gedcom)
    children = _children(family, gedcom)
    partnership = _partnership(family, partners.value)
    parent_links = tuple(
        InterchangeParentLink(parent_key=parent, child_key=child, kind=_kind_of(child, family, pedigrees))
        for child in children.value
        for parent in partners.value
    )
    links = FamilyLinks(partnership=partnership.value, parent_links=parent_links)
    return Mapped(links, partners.skipped.followed_by(children.skipped, partnership.skipped))


def _partners(family: GedcomNode, gedcom: GedcomFile) -> Mapped[tuple[str, ...]]:
    husband, wife = _first_member(family, "HUSB", gedcom), _first_member(family, "WIFE", gedcom)
    keys = dict.fromkeys(key for key in (husband.value, wife.value) if key is not None)
    return Mapped(tuple(keys), husband.skipped.followed_by(wife.skipped))


def _first_member(family: GedcomNode, tag: str, gedcom: GedcomFile) -> Mapped[str | None]:
    references = family.children_tagged(tag)
    if not references:
        return Mapped(None)
    member = _member(family, references[0], gedcom)
    if len(references) == 1:
        return member
    reason = (
        f"The family has {len(references):,} {tag} lines; a family has one, so only the first is imported."
    )
    return Mapped(member.value, member.skipped.followed_by(skipped_at(f"{family.reference()} {tag}", reason)))


def _children(family: GedcomNode, gedcom: GedcomFile) -> Mapped[tuple[str, ...]]:
    references = family.children_tagged("CHIL")
    members = [_member(family, reference, gedcom) for reference in references[:MAX_CHILDREN_PER_FAMILY]]
    keys = dict.fromkeys(member.value for member in members if member.value is not None)
    skipped = NOTHING_SKIPPED.followed_by(*(member.skipped for member in members))
    if len(references) <= MAX_CHILDREN_PER_FAMILY:
        return Mapped(tuple(keys), skipped)
    reason = (
        f"The family lists {len(references):,} children; "
        f"only the first {MAX_CHILDREN_PER_FAMILY} are imported."
    )
    return Mapped(tuple(keys), skipped.followed_by(skipped_at(f"{family.reference()} CHIL", reason)))


def _member(family: GedcomNode, reference: GedcomNode, gedcom: GedcomFile) -> Mapped[str | None]:
    if reference.pointer == VOID_POINTER:
        return Mapped(None)
    person = None if reference.pointer is None else gedcom.resolve(reference.pointer, "INDI")
    if person is None:
        location = f"{family.reference()} {reference.tag}"
        return Mapped(None, broken_reference(location, reference.pointer or f"'{reference.value}'", "person"))
    return Mapped(person.reference())


def _partnership(family: GedcomNode, partner_keys: tuple[str, ...]) -> Mapped[InterchangePartnership | None]:
    if len(partner_keys) != 2:
        return Mapped(None)
    terms = map_partnership_terms(family, family.reference())
    first, second = partner_keys
    partnership = InterchangePartnership(
        first_partner_key=first, second_partner_key=second, terms=terms.value
    )
    return Mapped(partnership, terms.skipped)


def _kind_of(child_key: str, family: GedcomNode, pedigrees: PedigreeIndex) -> ParentLinkKind:
    code = "" if family.xref is None else pedigrees.get((child_key, family.xref), "")
    if not code:
        return ParentLinkKind.BIRTH
    return _KIND_BY_PEDIGREE.get(code, ParentLinkKind.OTHER)
