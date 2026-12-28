from family_tree.domain.family_trees import Principal
from family_tree.domain.identifiers import PersonId
from family_tree.domain.photos import Photo, photo_from_bytes
from family_tree.domain.ports import PersonRepository, PhotoStore, UnitOfWork
from family_tree.domain.services.family_trees import FamilyTreeService


class PhotoService:
    def __init__(
        self,
        *,
        unit_of_work: UnitOfWork,
        family_tree_service: FamilyTreeService,
        people: PersonRepository,
        photos: PhotoStore,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._family_tree_service = family_tree_service
        self._people = people
        self._photos = photos

    def photo(self, principal: Principal, person_id: PersonId) -> Photo:
        tree_id = self._family_tree_service.tree_of(principal).id
        self._people.get(tree_id, person_id)
        return self._photos.load(tree_id, person_id)

    def replace_photo(self, principal: Principal, person_id: PersonId, content: bytes) -> None:
        photo = photo_from_bytes(content)
        tree = self._family_tree_service.tree_of(principal)
        with self._unit_of_work:
            self._family_tree_service.lock(tree)
            self._people.get(tree.id, person_id)
            self._photos.save(tree.id, person_id, photo)
            self._family_tree_service.ensure_within_allowance(principal, tree)
            self._unit_of_work.commit()

    def remove_photo(self, principal: Principal, person_id: PersonId) -> None:
        tree = self._family_tree_service.tree_of(principal)
        with self._unit_of_work:
            self._family_tree_service.lock(tree)
            self._people.get(tree.id, person_id)
            self._photos.delete(tree.id, person_id)
            self._unit_of_work.commit()
