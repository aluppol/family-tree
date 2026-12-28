from family_tree.domain.family_trees import Principal
from family_tree.domain.identifiers import TreeId
from family_tree.domain.import_vetting import vet_document
from family_tree.domain.interchange import ImportOutcome, ImportReport, InterchangeDocument, ReadingLimits
from family_tree.domain.ports import InterchangeGate, InterchangeReader, UnitOfWork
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
    ) -> None:
        self._unit_of_work = unit_of_work
        self._family_tree_service = family_tree_service
        self._gate = gate
        self._reader = reader
        self._importer = importer

    def preview(self, principal: Principal, tree_id: TreeId, payload: bytes) -> ImportReport:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        self._family_tree_service.ensure_upload_within_allowance(tree, len(payload))
        limits = self._family_tree_service.reading_limits_of(tree)
        with self._gate.admit():
            return report_of(self._vetted_document(payload, limits))

    def import_file(self, principal: Principal, tree_id: TreeId, payload: bytes) -> ImportOutcome:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        self._family_tree_service.ensure_upload_within_allowance(tree, len(payload))
        limits = self._family_tree_service.reading_limits_of(tree)
        with self._gate.admit():
            document = self._vetted_document(payload, limits)
            self._family_tree_service.ensure_document_within_allowance(tree, document)
            with self._unit_of_work:
                self._family_tree_service.lock(tree)
                outcome = self._importer.import_document(tree.id, document)
                self._family_tree_service.set_home_person_if_unset(principal, tree, outcome.home_person_id)
                self._family_tree_service.ensure_within_allowance(tree)
                self._unit_of_work.commit()
        return outcome

    def _vetted_document(self, payload: bytes, limits: ReadingLimits) -> InterchangeDocument:
        return vet_document(self._reader.read(payload, limits))
