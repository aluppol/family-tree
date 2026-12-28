from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from functools import partial

import pytest
from django.db import DatabaseError, connections, transaction
from psycopg.errors import ReadOnlySqlTransaction

from family_tree.adapters.persistence.exported_trees import DjangoExportedTrees
from family_tree.adapters.persistence.people import DjangoPersonRepository
from family_tree.adapters.persistence.photos import DjangoPhotoStore
from family_tree.adapters.persistence.relationships import DjangoParentLinkRepository
from family_tree.adapters.persistence.trees import DjangoFamilyTreeRepository
from family_tree.domain.enums import ParentLinkKind, Sex
from family_tree.domain.family_trees import FamilyTreeName
from family_tree.domain.identifiers import PersonId, TreeId
from family_tree.domain.people import LifeEvent, PersonProfile
from family_tree.domain.photos import photo_from_bytes
from tests.adapters.gedcom.builders import jpeg_bytes
from tests.concurrency import WAIT_SECONDS, run_and_commit

DATABASE = "default"


@pytest.mark.django_db(transaction=True)
def test_an_export_reads_the_tree_as_it_was_when_its_reading_began() -> None:
    tree = new_tree("exported")
    parent, child = DjangoPersonRepository(DATABASE).add_many(tree, [profile("Parent"), profile("Child")])
    DjangoParentLinkRepository(DATABASE).add(tree, parent.id, child.id, ParentLinkKind.BIRTH)
    with DjangoExportedTrees(DATABASE).reading(tree) as exported_tree:
        links_at_the_start = exported_tree.relationships().parent_links
        with ThreadPoolExecutor(max_workers=1) as writer:
            writer.submit(run_and_commit, partial(add_a_grandchild, tree, child.id)).result(
                timeout=WAIT_SECONDS
            )
        person_ids = [person.id for person in exported_tree.people_in_id_order()]
        links_at_the_end = exported_tree.relationships().parent_links
    assert (person_ids, links_at_the_end) == ([parent.id, child.id], links_at_the_start)


@pytest.mark.django_db(transaction=True)
def test_a_writer_is_not_blocked_by_an_export_in_progress() -> None:
    tree = new_tree("written")
    DjangoPersonRepository(DATABASE).add(tree, profile("Reader"))
    with DjangoExportedTrees(DATABASE).reading(tree) as exported_tree:
        person_ids = [person.id for person in exported_tree.people_in_id_order()]
        with ThreadPoolExecutor(max_workers=1) as writer:
            writer.submit(run_and_commit, partial(lock_the_tree_and_add_a_person, tree)).result(
                timeout=WAIT_SECONDS
            )
    assert (len(person_ids), DjangoPersonRepository(DATABASE).count(tree)) == (1, 2)


@pytest.mark.django_db(transaction=True)
def test_an_export_is_never_read_inside_another_transaction() -> None:
    tree = new_tree("nested")
    with (
        transaction.atomic(),
        pytest.raises(RuntimeError, match="durable"),
        DjangoExportedTrees(DATABASE).reading(tree),
    ):
        pass


@pytest.mark.django_db(transaction=True)
def test_an_export_cannot_change_the_tree() -> None:
    tree = new_tree("read-only")
    person = DjangoPersonRepository(DATABASE).add(tree, profile("Unchanged"))
    with pytest.raises(DatabaseError) as raised, DjangoExportedTrees(DATABASE).reading(tree):
        DjangoPersonRepository(DATABASE).update_unless_changed_meanwhile(
            replace(person, profile=profile("Changed"))
        )
    assert isinstance(raised.value.__cause__, ReadOnlySqlTransaction)


@pytest.mark.django_db(transaction=True)
def test_people_and_photos_come_in_id_order() -> None:
    tree = new_tree("ordered")
    people = DjangoPersonRepository(DATABASE).add_many(tree, [profile("Ada"), profile("Bea"), profile("Cy")])
    for person in reversed(people):
        DjangoPhotoStore(DATABASE).save(tree, person.id, photo_from_bytes(jpeg_bytes()))
    DjangoPersonRepository(DATABASE).update_unless_changed_meanwhile(
        replace(people[0], profile=profile("Zed"))
    )
    with DjangoExportedTrees(DATABASE).reading(tree) as exported_tree:
        person_ids = [person.id for person in exported_tree.people_in_id_order()]
        photographed_ids = [person_photo.person_id for person_photo in exported_tree.photos_in_id_order()]
    expected_ids = [person.id for person in people]
    assert (person_ids, photographed_ids) == (expected_ids, expected_ids)


def new_tree(key: str) -> TreeId:
    return DjangoFamilyTreeRepository(DATABASE).add_tree(FamilyTreeName(key)).id


def profile(given_names: str) -> PersonProfile:
    return PersonProfile(
        given_names=given_names, surname="Export", sex=Sex.FEMALE, birth=LifeEvent(), death=None, biography=""
    )


def add_a_grandchild(tree_id: TreeId, parent_id: PersonId) -> None:
    grandchild = DjangoPersonRepository(DATABASE).add(tree_id, profile("Grandchild"))
    DjangoParentLinkRepository(DATABASE).add(tree_id, parent_id, grandchild.id, ParentLinkKind.BIRTH)


def lock_the_tree_and_add_a_person(tree_id: TreeId) -> None:
    with connections[DATABASE].cursor() as cursor:
        cursor.execute("SET LOCAL lock_timeout = '2s'")
    DjangoFamilyTreeRepository(DATABASE).lock(tree_id)
    DjangoPersonRepository(DATABASE).add(tree_id, profile("Writer"))
