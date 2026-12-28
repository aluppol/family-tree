import io
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest
from django.db import connections
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from family_tree.adapters.demo.bundled import DEMO_FAMILY_FILE
from tests.api.builders import add_person, error_code, guest, join_tree, people_count, upload
from tests.conftest import ClientFactory, tree_id_of_guest

SMALL_FAMILY = b"""0 HEAD
1 GEDC
2 VERS 5.5.1
2 FORM LINEAGE-LINKED
1 CHAR UTF-8
0 @I1@ INDI
1 NAME Robert Waring /Darwin/
1 SEX M
1 BIRT
2 DATE 30 MAY 1766
1 FAMS @F1@
0 @I2@ INDI
1 NAME Susannah /Wedgwood/
1 SEX F
1 BIRT
2 DATE 3 JAN 1765
1 FAMS @F1@
0 @I3@ INDI
1 NAME Charles Robert /Darwin/
1 SEX M
1 BIRT
2 DATE 12 FEB 1809
1 OCCU Naturalist
1 FAMC @F1@
0 @F1@ FAM
1 HUSB @I1@
1 WIFE @I2@
1 CHIL @I3@
1 MARR
2 DATE 18 APR 1796
0 TRLR
"""
SMALL_PHOTO = b"\xff\xd8\xff" + bytes(32)


def test_preview_reports_without_saving(member: APIClient, member_tree_id: int) -> None:
    response = upload(member, f"/api/trees/{member_tree_id}/gedcom/preview/", SMALL_FAMILY)
    report = response.json()
    assert (response.status_code, report["people_count"], report["parent_link_count"]) == (200, 3, 2)
    assert (report["partnership_count"], people_count(member, member_tree_id)) == (1, 0)
    assert any("occupation" in skipped["reason"] for skipped in report["skipped"]), report["skipped"]


def test_import_adds_the_family_and_sets_the_home_person(member: APIClient, member_tree_id: int) -> None:
    response = upload(member, f"/api/trees/{member_tree_id}/gedcom/import/", SMALL_FAMILY)
    assert (response.status_code, response.json()["people_count"], people_count(member, member_tree_id)) == (
        201,
        3,
        3,
    )
    home = member.get(f"/api/trees/{member_tree_id}/").json()["home_person_id"]
    robert = member.get(f"/api/trees/{member_tree_id}/people/{home}/").json()
    assert (robert["given_names"], [child["person"]["given_names"] for child in robert["children"]]) == (
        "Robert Waring",
        ["Charles Robert"],
    )


def test_an_import_keeps_the_home_person_a_member_chose(member: APIClient, member_tree_id: int) -> None:
    chosen = add_person(member, member_tree_id, "Chosen first")
    member.put(f"/api/trees/{member_tree_id}/home-person/", {"person_id": chosen}, format="json")
    assert upload(member, f"/api/trees/{member_tree_id}/gedcom/import/", SMALL_FAMILY).status_code == 201
    assert member.get(f"/api/trees/{member_tree_id}/").json()["home_person_id"] == chosen


def test_an_import_sets_the_home_person_of_the_importer_alone(
    client_for: ClientFactory, member: APIClient, member_tree_id: int
) -> None:
    second, third = client_for("member-two"), client_for("member-three")
    for joiner in (second, third):
        join_tree(member, joiner, member_tree_id)
    chosen = add_person(second, member_tree_id, "Chosen by the second member")
    second.put(f"/api/trees/{member_tree_id}/home-person/", {"person_id": chosen}, format="json")
    imported = upload(member, f"/api/trees/{member_tree_id}/gedcom/import/", SMALL_FAMILY).json()
    home_person_ids = [
        client.get(f"/api/trees/{member_tree_id}/").json()["home_person_id"]
        for client in (member, second, third)
    ]
    assert (imported["home_person_id"] is not None, home_person_ids) == (
        True,
        [imported["home_person_id"], chosen, None],
    )


def test_an_import_into_a_sandbox_keeps_its_home_person(client_for: ClientFactory) -> None:
    visitor = guest(client_for, "importing-guest")
    sandbox_tree_id = tree_id_of_guest(visitor)
    demo_home = visitor.get(f"/api/trees/{sandbox_tree_id}/").json()["home_person_id"]
    assert upload(visitor, f"/api/trees/{sandbox_tree_id}/gedcom/import/", SMALL_FAMILY).status_code == 201
    assert (
        demo_home is not None,
        visitor.get(f"/api/trees/{sandbox_tree_id}/").json()["home_person_id"],
    ) == (
        True,
        demo_home,
    )


@pytest.mark.parametrize(
    ("content", "code"),
    [
        (b"not a gedcom file at all", "gedcom.unreadable"),
        (SMALL_FAMILY.replace(b"1 SEX M\n", b"3 SEX M\n", 1), "gedcom.unreadable"),
    ],
)
def test_a_broken_file_saves_nothing(
    member: APIClient, member_tree_id: int, content: bytes, code: str
) -> None:
    response = upload(member, f"/api/trees/{member_tree_id}/gedcom/import/", content)
    assert (response.status_code, error_code(response), people_count(member, member_tree_id)) == (
        400,
        code,
        0,
    )


def test_refuses_an_oversized_upload_before_reading_it(member: APIClient, member_tree_id: int) -> None:
    file = io.BytesIO(SMALL_FAMILY)
    file.name = "family.ged"
    response = member.post(
        f"/api/trees/{member_tree_id}/gedcom/import/",
        {"file": file},
        format="multipart",
        CONTENT_LENGTH=str(50 * 1024 * 1024),
    )
    assert (response.status_code, error_code(response)) == (413, "request.too_large")


def test_rejects_a_request_without_a_file(member: APIClient, member_tree_id: int) -> None:
    response = member.post(f"/api/trees/{member_tree_id}/gedcom/import/", {}, format="multipart")
    assert (response.status_code, list(response.json()["error"]["fields"])) == (400, ["file"])


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("export_format", "filename", "content_type"),
    [
        ("gedcom-5.5.1", "Family tree.ged", "text/plain; charset=utf-8"),
        ("gedcom-7.0", "Family tree.ged", "text/plain; charset=utf-8"),
        ("gedzip", "Family tree.gdz", "application/zip"),
    ],
)
def test_exports_download_as_files_of_the_length_they_announce(
    member: APIClient, member_tree_id: int, export_format: str, filename: str, content_type: str
) -> None:
    upload(member, f"/api/trees/{member_tree_id}/gedcom/import/", SMALL_FAMILY)
    response = member.get(f"/api/trees/{member_tree_id}/gedcom/export/", {"format": export_format})
    assert (response.status_code, response["Content-Type"]) == (200, content_type)
    assert (response["Content-Disposition"], response["Cache-Control"]) == (
        f'attachment; filename="{filename}"',
        "no-store",
    )
    assert int(response["Content-Length"]) == len(response.getvalue())


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("export_format", "file_name"),
    [
        ("gedcom-5.5.1", "Семья Лены.ged"),
        ("gedcom-7.0", "Семья Лены.ged"),
        ("gedzip", "Семья Лены.gdz"),
    ],
)
def test_an_export_is_named_after_its_family_tree(
    member: APIClient, member_tree_id: int, export_format: str, file_name: str
) -> None:
    assert (
        member.put(f"/api/trees/{member_tree_id}/", {"name": "Семья Лены"}, format="json").status_code == 200
    )
    response = member.get(f"/api/trees/{member_tree_id}/gedcom/export/", {"format": export_format})
    assert (response.status_code, response["Content-Disposition"], len(response.getvalue()) > 0) == (
        200,
        f"attachment; filename*=utf-8''{quote(file_name)}",
        True,
    )


def test_rejects_an_unknown_export_format(member: APIClient, member_tree_id: int) -> None:
    assert member.get(f"/api/trees/{member_tree_id}/gedcom/export/", {"format": "csv"}).status_code == 400


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("export_format", ["gedcom-5.5.1", "gedcom-7.0", "gedzip"])
def test_an_export_imports_back_without_losses(
    member: APIClient,
    member_tree_id: int,
    other_member: APIClient,
    other_member_tree_id: int,
    export_format: str,
) -> None:
    upload(member, f"/api/trees/{member_tree_id}/gedcom/import/", DEMO_FAMILY_FILE.read_bytes())
    exported = member.get(f"/api/trees/{member_tree_id}/gedcom/export/", {"format": export_format}).getvalue()
    response = upload(
        other_member, f"/api/trees/{other_member_tree_id}/gedcom/import/", exported, name="export.bin"
    )
    assert (response.status_code, response.json()["skipped"]) == (201, [])
    assert snapshot(other_member, other_member_tree_id) == snapshot(member, member_tree_id)


@pytest.mark.django_db(transaction=True)
def test_a_gedzip_export_carries_photos(member: APIClient, member_tree_id: int) -> None:
    upload(member, f"/api/trees/{member_tree_id}/gedcom/import/", SMALL_FAMILY)
    add_a_photo_to_the_home_person(member, member_tree_id)
    archive = zipfile.ZipFile(
        io.BytesIO(member.get(f"/api/trees/{member_tree_id}/gedcom/export/", {"format": "gedzip"}).getvalue())
    )
    photos = [Path(name).suffix for name in archive.namelist() if name != "gedcom.ged"]
    assert photos == [".jpg"]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("export_format", "reads_photos"), [("gedcom-5.5.1", False), ("gedcom-7.0", False), ("gedzip", True)]
)
def test_only_a_gedzip_export_reads_photos(
    member: APIClient, member_tree_id: int, export_format: str, reads_photos: bool
) -> None:
    upload(member, f"/api/trees/{member_tree_id}/gedcom/import/", SMALL_FAMILY)
    add_a_photo_to_the_home_person(member, member_tree_id)
    with CaptureQueriesContext(connections["default"]) as queries:
        response = member.get(f"/api/trees/{member_tree_id}/gedcom/export/", {"format": export_format})
    photo_queries = [query["sql"] for query in queries.captured_queries if "person_photo" in query["sql"]]
    assert (response.status_code, bool(photo_queries)) == (200, reads_photos)
    assert response.getvalue()


def add_a_photo_to_the_home_person(client: APIClient, tree_id: int) -> None:
    home = client.get(f"/api/trees/{tree_id}/").json()["home_person_id"]
    assert (
        client.put(
            f"/api/trees/{tree_id}/people/{home}/photo/", SMALL_PHOTO, content_type="image/jpeg"
        ).status_code
        == 204
    )


def snapshot(client: APIClient, tree_id: int) -> list[tuple[Any, ...]]:
    people = client.get(f"/api/trees/{tree_id}/people/", {"limit": "100"}).json()["results"]
    return sorted(_person_facts(client, tree_id, person["id"]) for person in people)


def _person_facts(client: APIClient, tree_id: int, person_id: int) -> tuple[Any, ...]:
    person = client.get(f"/api/trees/{tree_id}/people/{person_id}/").json()
    return (
        person["given_names"],
        person["surname"],
        person["sex"],
        repr(person["birth"]),
        repr(person["death"]),
        person["biography"],
        sorted((parent["person"]["given_names"], parent["kind"]) for parent in person["parents"]),
        sorted((entry["partner"]["given_names"], repr(entry["terms"])) for entry in person["partnerships"]),
    )
