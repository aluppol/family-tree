import pytest

from family_tree.adapters.persistence.people import DjangoPersonRepository
from family_tree.adapters.persistence.trees import DjangoFamilyTreeRepository
from family_tree.adapters.persistence.unit_of_work import DjangoUnitOfWork
from family_tree.domain.enums import Sex
from family_tree.domain.errors import SandboxAlreadyExists
from family_tree.domain.family_trees import SANDBOX_NAME
from family_tree.domain.people import LifeEvent, PersonProfile

DATABASE = "default"
SESSION_KEY = "uow-session"
PROFILE = PersonProfile(
    given_names="Ada", surname="Test", sex=Sex.FEMALE, birth=LifeEvent(), death=None, biography=""
)

pytestmark = pytest.mark.django_db


def test_leaving_the_unit_of_work_without_commit_rolls_back() -> None:
    unit_of_work, trees = DjangoUnitOfWork(DATABASE), DjangoFamilyTreeRepository(DATABASE)
    with unit_of_work:
        trees.add_sandbox_tree(SANDBOX_NAME, SESSION_KEY)
    assert trees.find_sandbox_of(SESSION_KEY) is None


def test_a_committed_unit_of_work_keeps_its_changes() -> None:
    unit_of_work, trees = DjangoUnitOfWork(DATABASE), DjangoFamilyTreeRepository(DATABASE)
    with unit_of_work:
        tree = trees.add_sandbox_tree(SANDBOX_NAME, SESSION_KEY)
        DjangoPersonRepository(DATABASE).add(tree.id, PROFILE)
        unit_of_work.commit()
    assert DjangoPersonRepository(DATABASE).count(tree.id) == 1


def test_an_error_inside_the_unit_of_work_rolls_back() -> None:
    unit_of_work, trees = DjangoUnitOfWork(DATABASE), DjangoFamilyTreeRepository(DATABASE)
    with pytest.raises(RuntimeError):
        add_commit_and_fail(unit_of_work, trees)
    assert trees.find_sandbox_of(SESSION_KEY) is None


def test_nested_units_of_work_commit_independently() -> None:
    unit_of_work, trees = DjangoUnitOfWork(DATABASE), DjangoFamilyTreeRepository(DATABASE)
    inner_session_key = "inner-uow-session"
    with unit_of_work:
        trees.add_sandbox_tree(SANDBOX_NAME, SESSION_KEY)
        with unit_of_work:
            trees.add_sandbox_tree(SANDBOX_NAME, inner_session_key)
        unit_of_work.commit()
    assert (trees.find_sandbox_of(SESSION_KEY) is not None, trees.find_sandbox_of(inner_session_key)) == (
        True,
        None,
    )


def test_a_second_sandbox_for_the_same_session_is_refused() -> None:
    trees = DjangoFamilyTreeRepository(DATABASE)
    trees.add_sandbox_tree(SANDBOX_NAME, SESSION_KEY)
    with pytest.raises(SandboxAlreadyExists):
        trees.add_sandbox_tree(SANDBOX_NAME, SESSION_KEY)


def add_commit_and_fail(unit_of_work: DjangoUnitOfWork, trees: DjangoFamilyTreeRepository) -> None:
    with unit_of_work:
        trees.add_sandbox_tree(SANDBOX_NAME, SESSION_KEY)
        unit_of_work.commit()
        raise RuntimeError
