from rest_framework.test import APIClient

EXPECTED_PATHS = {
    "/api/me/",
    "/api/trees/",
    "/api/trees/{tree_id}/",
    "/api/trees/{tree_id}/home-person/",
    "/api/trees/{tree_id}/graph/",
    "/api/trees/{tree_id}/members/",
    "/api/trees/{tree_id}/members/{member_id}/",
    "/api/trees/{tree_id}/membership/",
    "/api/trees/{tree_id}/membership/hand-over/",
    "/api/trees/{tree_id}/invitations/",
    "/api/trees/{tree_id}/invitations/{invitation_id}/",
    "/api/invitations/lookup/",
    "/api/invitations/acceptance/",
    "/api/trees/{tree_id}/people/",
    "/api/trees/{tree_id}/people/{person_id}/",
    "/api/trees/{tree_id}/people/{person_id}/chart/",
    "/api/trees/{tree_id}/people/{person_id}/photo/",
    "/api/trees/{tree_id}/people/{person_id}/parents/",
    "/api/trees/{tree_id}/people/{person_id}/children/",
    "/api/trees/{tree_id}/people/{person_id}/spouses/",
    "/api/trees/{tree_id}/people/{person_id}/parent-candidates/",
    "/api/trees/{tree_id}/people/{person_id}/child-candidates/",
    "/api/trees/{tree_id}/people/{person_id}/partner-candidates/",
    "/api/trees/{tree_id}/parent-links/",
    "/api/trees/{tree_id}/parent-links/{link_id}/",
    "/api/trees/{tree_id}/partnerships/",
    "/api/trees/{tree_id}/partnerships/{partnership_id}/",
    "/api/trees/{tree_id}/gedcom/preview/",
    "/api/trees/{tree_id}/gedcom/import/",
    "/api/trees/{tree_id}/gedcom/export/",
}


def test_the_openapi_schema_documents_every_endpoint(member: APIClient) -> None:
    response = member.get("/api/schema/", HTTP_ACCEPT="application/vnd.oai.openapi+json")
    schema = response.json()
    assert (response.status_code, schema["openapi"][:2], set(schema["paths"])) == (200, "3.", EXPECTED_PATHS)
    assert "gatewayAccessToken" in schema["components"]["securitySchemes"]


def test_the_api_documentation_page_is_served(member: APIClient) -> None:
    response = member.get("/api/docs/")
    assert (response.status_code, b"swagger-ui" in response.content) == (200, True)
