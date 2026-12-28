from collections.abc import Mapping
from dataclasses import dataclass

from django.core.files.uploadedfile import UploadedFile
from django.http import FileResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from family_tree.api.authentication import principal_of
from family_tree.api.dto import (
    ExportQuerySerializer,
    ImportReportSerializer,
    ImportResultSerializer,
    UploadSerializer,
    validated,
)
from family_tree.api.views.base import FamilyTreeApiView
from family_tree.dependencies import container
from family_tree.domain.enums import InterchangeFormat
from family_tree.domain.errors import InvalidInput
from family_tree.domain.family_trees import FamilyTree
from family_tree.domain.identifiers import TreeId


@dataclass(frozen=True, slots=True, kw_only=True)
class ExportDownload:
    extension: str
    content_type: str


DOWNLOADS: Mapping[InterchangeFormat, ExportDownload] = {
    InterchangeFormat.GEDCOM_551: ExportDownload(extension=".ged", content_type="text/plain; charset=utf-8"),
    InterchangeFormat.GEDCOM_7: ExportDownload(extension=".ged", content_type="text/plain; charset=utf-8"),
    InterchangeFormat.GEDZIP: ExportDownload(extension=".gdz", content_type="application/zip"),
}


class GedcomPreviewView(FamilyTreeApiView):
    parser_classes = (MultiPartParser,)

    @extend_schema(request={"multipart/form-data": UploadSerializer}, responses=ImportReportSerializer)
    def post(self, request: Request, tree_id: int) -> Response:
        report = container().interchange_import.preview(
            principal_of(request), TreeId(tree_id), uploaded_bytes(request)
        )
        return Response(ImportReportSerializer(report).data)


class GedcomImportView(FamilyTreeApiView):
    parser_classes = (MultiPartParser,)

    @extend_schema(request={"multipart/form-data": UploadSerializer}, responses={201: ImportResultSerializer})
    def post(self, request: Request, tree_id: int) -> Response:
        outcome = container().interchange_import.import_file(
            principal_of(request), TreeId(tree_id), uploaded_bytes(request)
        )
        return Response(ImportResultSerializer(outcome).data, status=status.HTTP_201_CREATED)


class GedcomExportView(FamilyTreeApiView):
    @extend_schema(
        parameters=[ExportQuerySerializer], responses={(200, "application/octet-stream"): OpenApiTypes.BINARY}
    )
    def get(self, request: Request, tree_id: int) -> FileResponse:
        interchange_format = validated(ExportQuerySerializer, request.query_params)
        export = container().interchange_export.export(
            principal_of(request), TreeId(tree_id), interchange_format
        )
        download = DOWNLOADS[interchange_format]
        return FileResponse(
            export.file,
            as_attachment=True,
            filename=download_name_of(export.tree, download),
            content_type=download.content_type,
            headers={"Cache-Control": "no-store"},
        )


def uploaded_bytes(request: Request) -> bytes:
    upload = request.FILES.get("file")
    if not isinstance(upload, UploadedFile):
        message = "Choose a GEDCOM or GEDZIP file."
        raise InvalidInput("validation.invalid", message, {"file": [message]})
    content: bytes = upload.read()
    return content


def download_name_of(tree: FamilyTree, download: ExportDownload) -> str:
    return f"{tree.name.text}{download.extension}"
