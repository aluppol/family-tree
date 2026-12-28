from django.urls import path, re_path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from family_tree.api.errors import api_not_found
from family_tree.api.views.family_trees import FamilyTreeGraphView, FamilyTreeView, HomePersonView, ViewerView
from family_tree.api.views.gedcom import GedcomExportView, GedcomImportView, GedcomPreviewView
from family_tree.api.views.kinship import (
    ParentLinksView,
    ParentLinkView,
    PartnershipsView,
    PartnershipView,
    PersonChildrenView,
    PersonParentsView,
    PersonSpousesView,
)
from family_tree.api.views.people import (
    ChildCandidatesView,
    ParentCandidatesView,
    PartnerCandidatesView,
    PeopleView,
    PersonChartView,
    PersonView,
)
from family_tree.api.views.photos import PersonPhotoView

urlpatterns = [
    path("me/", ViewerView.as_view(), name="viewer"),
    path("workspace/", FamilyTreeView.as_view(), name="family-tree"),
    path("workspace/home-person/", HomePersonView.as_view(), name="home-person"),
    path("workspace/graph/", FamilyTreeGraphView.as_view(), name="family-tree-graph"),
    path("people/", PeopleView.as_view(), name="people"),
    path("people/<int:person_id>/", PersonView.as_view(), name="person"),
    path("people/<int:person_id>/chart/", PersonChartView.as_view(), name="person-chart"),
    path("people/<int:person_id>/photo/", PersonPhotoView.as_view(), name="person-photo"),
    path("people/<int:person_id>/parents/", PersonParentsView.as_view(), name="person-parents"),
    path("people/<int:person_id>/children/", PersonChildrenView.as_view(), name="person-children"),
    path("people/<int:person_id>/spouses/", PersonSpousesView.as_view(), name="person-spouses"),
    path(
        "people/<int:person_id>/parent-candidates/", ParentCandidatesView.as_view(), name="parent-candidates"
    ),
    path("people/<int:person_id>/child-candidates/", ChildCandidatesView.as_view(), name="child-candidates"),
    path(
        "people/<int:person_id>/partner-candidates/",
        PartnerCandidatesView.as_view(),
        name="partner-candidates",
    ),
    path("parent-links/", ParentLinksView.as_view(), name="parent-links"),
    path("parent-links/<int:link_id>/", ParentLinkView.as_view(), name="parent-link"),
    path("partnerships/", PartnershipsView.as_view(), name="partnerships"),
    path("partnerships/<int:partnership_id>/", PartnershipView.as_view(), name="partnership"),
    path("gedcom/preview/", GedcomPreviewView.as_view(), name="gedcom-preview"),
    path("gedcom/import/", GedcomImportView.as_view(), name="gedcom-import"),
    path("gedcom/export/", GedcomExportView.as_view(), name="gedcom-export"),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
    re_path(r"^.*$", api_not_found),
]
