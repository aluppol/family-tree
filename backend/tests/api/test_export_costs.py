import sys
from collections.abc import Sequence
from itertools import batched

import pytest
from rest_framework.test import APIClient

from family_tree.adapters.persistence.people import DjangoPersonRepository
from family_tree.adapters.persistence.photos import DjangoPhotoStore
from family_tree.adapters.persistence.relationships import (
    DjangoParentLinkRepository,
    DjangoPartnershipRepository,
)
from family_tree.adapters.persistence.trees import DjangoFamilyTreeRepository
from family_tree.domain.allowances import MEMBER_ALLOWANCE
from family_tree.domain.enums import OwnerKind, ParentLinkKind, PartnershipKind, Sex, UsageMeasure
from family_tree.domain.family_trees import FamilyTreeOwner
from family_tree.domain.identifiers import PersonId, TreeId
from family_tree.domain.people import MAX_BIOGRAPHY_LENGTH, LifeEvent, Person, PersonProfile
from family_tree.domain.photos import MAX_PHOTO_BYTES, photo_from_bytes
from family_tree.domain.relationships import PartnershipTerms
from tests.api.builders import random_jpeg
from tests.conftest import ClientFactory
from tests.memory_costs import memory_ceiling_megabytes, peak_megabytes

DATABASE = "default"
EXPORTER = "exporter"
PEOPLE = MEMBER_ALLOWANCE.ceilings[UsageMeasure.PEOPLE]
PHOTOS = MEMBER_ALLOWANCE.ceilings[UsageMeasure.STORED_BYTES] // MAX_PHOTO_BYTES - 1
EMOJI = "\U0001f600"
GROUP_SIZE = 500
COUPLES_PER_GROUP = GROUP_SIZE // 2
PARTNERS_PER_FAMILY = 2
FIRST_CHILD = 125
PARENT_FAMILIES = 62
CHILD_KINDS = (ParentLinkKind.BIRTH, ParentLinkKind.ADOPTED, ParentLinkKind.FOSTER)
MARRIAGE = PartnershipTerms(kind=PartnershipKind.MARRIAGE, start=LifeEvent())
MEASURED_PEAK_MEGABYTES: dict[str, float] = {"gedcom-5.5.1": 9.5, "gedcom-7.0": 9.4, "gedzip": 10.0}

pytestmark = pytest.mark.skipif(
    sys.gettrace() is not None, reason="Costs are meaningless while a tracer such as coverage is running."
)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("export_format", list(MEASURED_PEAK_MEGABYTES))
def test_exporting_a_member_tree_filled_to_every_ceiling_stays_within_the_memory_ceiling(
    client_for: ClientFactory, export_format: str
) -> None:
    exporter = client_for(EXPORTER)
    fill_to_every_ceiling(provisioned_tree(exporter))
    ceiling = memory_ceiling_megabytes(MEASURED_PEAK_MEGABYTES[export_format])
    assert peak_megabytes(lambda: download(exporter, export_format)) <= ceiling


def provisioned_tree(exporter: APIClient) -> TreeId:
    assert exporter.get("/api/workspace/").status_code == 200
    tree = DjangoFamilyTreeRepository(DATABASE).find_by_owner(FamilyTreeOwner(OwnerKind.MEMBER, EXPORTER))
    assert tree is not None
    return tree.id


def fill_to_every_ceiling(tree_id: TreeId) -> None:
    people = DjangoPersonRepository(DATABASE).add_many(
        tree_id, [storyteller(number) for number in range(PEOPLE)]
    )
    groups = list(batched(people, GROUP_SIZE, strict=True))
    marriages = [marriage for group in groups for marriage in marriages_in(group)]
    DjangoPartnershipRepository(DATABASE).add_many(tree_id, marriages)
    DjangoParentLinkRepository(DATABASE).add_many(
        tree_id, [link for group in groups for link in parent_links_in(group)]
    )
    portrait = photo_from_bytes(random_jpeg(MAX_PHOTO_BYTES))
    for sitter in people[:PHOTOS]:
        DjangoPhotoStore(DATABASE).save(tree_id, sitter.id, portrait)


def download(client: APIClient, export_format: str) -> None:
    response = client.get("/api/gedcom/export/", {"format": export_format})
    assert response.status_code == 200
    for _chunk in response:
        pass


def storyteller(number: int) -> PersonProfile:
    return PersonProfile(
        given_names=f"Storyteller {number}",
        surname="Ceiling",
        sex=Sex.MALE if number % 2 == 0 else Sex.FEMALE,
        birth=LifeEvent(),
        death=None,
        biography=EMOJI * MAX_BIOGRAPHY_LENGTH,
    )


def marriages_in(group: Sequence[Person]) -> list[tuple[PersonId, PersonId, PartnershipTerms]]:
    couples = (partners_in_family(group, family) for family in range(COUPLES_PER_GROUP))
    return [(first.id, second.id, MARRIAGE) for first, second in couples]


def parent_links_in(group: Sequence[Person]) -> list[tuple[PersonId, PersonId, ParentLinkKind]]:
    return [
        (parent.id, group[child].id, kind)
        for child in range(FIRST_CHILD, GROUP_SIZE)
        for offset, kind in enumerate(CHILD_KINDS)
        for parent in partners_in_family(group, (child + offset) % PARENT_FAMILIES)
    ]


def partners_in_family(group: Sequence[Person], family: int) -> Sequence[Person]:
    return group[PARTNERS_PER_FAMILY * family : PARTNERS_PER_FAMILY * (family + 1)]
