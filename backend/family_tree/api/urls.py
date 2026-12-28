from django.urls import include, path, re_path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from family_tree.api.errors import api_not_found
from family_tree.api.views.family_trees import (
    FamilyTreeGraphView,
    FamilyTreesView,
    FamilyTreeView,
    HomePersonView,
)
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
from family_tree.api.views.memberships import (
    TreeHandOverView,
    TreeMembershipView,
    TreeMembersView,
    TreeMemberView,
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
from family_tree.api.views.tree_invitations import (
    InvitationAcceptanceView,
    InvitationLookupView,
    TreeInvitationsView,
    TreeInvitationView,
)
from family_tree.api.views.viewer import ViewerView

family_tree_urlpatterns = [
    path("", FamilyTreeView.as_view(), name="family-tree"),
    path("home-person/", HomePersonView.as_view(), name="home-person"),
    path("graph/", FamilyTreeGraphView.as_view(), name="family-tree-graph"),
    path("members/", TreeMembersView.as_view(), name="tree-members"),
    path("members/<int:member_id>/", TreeMemberView.as_view(), name="tree-member"),
    path("membership/", TreeMembershipView.as_view(), name="tree-membership"),
    path("membership/hand-over/", TreeHandOverView.as_view(), name="tree-hand-over"),
    path("invitations/", TreeInvitationsView.as_view(), name="tree-invitations"),
    path("invitations/<int:invitation_id>/", TreeInvitationView.as_view(), name="tree-invitation"),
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
]

urlpatterns = [
    path("me/", ViewerView.as_view(), name="viewer"),
    path("trees/", FamilyTreesView.as_view(), name="family-trees"),
    path("trees/<int:tree_id>/", include(family_tree_urlpatterns)),
    path("invitations/lookup/", InvitationLookupView.as_view(), name="invitation-lookup"),
    path("invitations/acceptance/", InvitationAcceptanceView.as_view(), name="invitation-acceptance"),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
    re_path(r"^.*$", api_not_found),
]
