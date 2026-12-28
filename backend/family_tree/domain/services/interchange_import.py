from family_tree.domain.family_trees import FamilyTree, Principal
from family_tree.domain.import_vetting import vet_document
from family_tree.domain.interchange import ImportOutcome, ImportReport, InterchangeDocument, ReadingLimits
from family_tree.domain.ports import FamilyTreeRepository, InterchangeGate, InterchangeReader, UnitOfWork
from family_tree.domain.services.family_trees import FamilyTreeService
from family_tree.domain.services.importing import DocumentImporter, report_of


class InterchangeImportService:
    def __init__(
        self,
        *,
        unit_of_work: UnitOfWork,
        family_tree_service: FamilyTreeService,
        gate: InterchangeGate,
        reader: InterchangeReader,
        importer: DocumentImporter,
        trees: FamilyTreeRepository,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._family_tree_service = family_tree_service
        self._gate = gate
        self._reader = reader
        self._importer = importer
        self._trees = trees

    def preview(self, principal: Principal, payload: bytes) -> ImportReport:
        self._family_tree_service.ensure_upload_within_allowance(principal, len(payload))
        limits = self._family_tree_service.reading_limits_of(principal)
        with self._gate.admit():
            return report_of(self._vetted_document(payload, limits))

    def import_file(self, principal: Principal, payload: bytes) -> ImportOutcome:
        tree = self._family_tree_service.tree_of(principal)
        self._family_tree_service.ensure_upload_within_allowance(principal, len(payload))
        limits = self._family_tree_service.reading_limits_of(principal)
        with self._gate.admit():
            document = self._vetted_document(payload, limits)
            self._family_tree_service.ensure_document_within_allowance(principal, tree, document)
            return self._imported(principal, tree, document)

    def _vetted_document(self, payload: bytes, limits: ReadingLimits) -> InterchangeDocument:
        return vet_document(self._reader.read(payload, limits))

    def _imported(
        self, principal: Principal, tree: FamilyTree, document: InterchangeDocument
    ) -> ImportOutcome:
        with self._unit_of_work:
            self._family_tree_service.lock(tree)
            outcome = self._importer.import_document(tree.id, document)
            if tree.home_person_id is None:
                self._trees.set_home_person(tree.id, outcome.home_person_id)
            self._family_tree_service.ensure_within_allowance(principal, tree)
            self._unit_of_work.commit()
        return outcome
