from collections.abc import Iterator, Mapping
from contextlib import contextmanager

from django.db import connections, transaction
from django.db.models import QuerySet

from family_tree.adapters.persistence.mappers import PersonMapper, PhotoMapper
from family_tree.adapters.persistence.models import PersonPhotoRecord, PersonRecord
from family_tree.adapters.persistence.relationships import (
    DjangoParentLinkRepository,
    DjangoPartnershipRepository,
)
from family_tree.domain.enums import PhotoType, Sex
from family_tree.domain.identifiers import PersonId, TreeId
from family_tree.domain.interchange import PersonPhoto, TreeRelationships
from family_tree.domain.people import Person
from family_tree.domain.ports import ExportedTree

PEOPLE_PER_FETCH = 100
PHOTOS_PER_FETCH = 1


class DjangoExportedTrees:
    def __init__(self, database_alias: str) -> None:
        self._database = database_alias

    @contextmanager
    def reading(self, tree_id: TreeId) -> Iterator[ExportedTree]:
        with transaction.atomic(using=self._database, durable=True):
            with connections[self._database].cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            yield DjangoExportedTree(self._database, tree_id)


class DjangoExportedTree:
    def __init__(self, database_alias: str, tree_id: TreeId) -> None:
        self._database = database_alias
        self._tree_id = tree_id

    def sex_by_person_id(self) -> Mapping[PersonId, Sex]:
        rows = self._people().values_list("id", "sex", named=True)
        return {PersonId(row.id): Sex(row.sex) for row in rows}

    def relationships(self) -> TreeRelationships:
        return TreeRelationships(
            parent_links=tuple(DjangoParentLinkRepository(self._database).all(self._tree_id)),
            partnerships=tuple(DjangoPartnershipRepository(self._database).all(self._tree_id)),
        )

    def people_in_id_order(self) -> Iterator[Person]:
        records = self._people().order_by("id").iterator(chunk_size=PEOPLE_PER_FETCH)
        return (PersonMapper.to_entity(record) for record in records)

    def photo_type_by_person_id(self) -> Mapping[PersonId, PhotoType]:
        rows = self._photos().values_list("person_id", "media_type", named=True)
        return {PersonId(row.person_id): PhotoType(row.media_type) for row in rows}

    def photos_in_id_order(self) -> Iterator[PersonPhoto]:
        records = self._photos().order_by("person_id").iterator(chunk_size=PHOTOS_PER_FETCH)
        return (
            PersonPhoto(person_id=PersonId(record.person_id), photo=PhotoMapper.to_photo(record))
            for record in records
        )

    def _people(self) -> QuerySet[PersonRecord]:
        return PersonRecord.objects.using(self._database).filter(tree_id=self._tree_id)

    def _photos(self) -> QuerySet[PersonPhotoRecord]:
        return PersonPhotoRecord.objects.using(self._database).filter(tree_id=self._tree_id)
