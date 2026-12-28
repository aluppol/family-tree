from django.db import models
from django.db.models.functions import Now

SHA256_HEX_PATTERN = r"^[0-9a-f]{64}$"


class FamilyTreeRecord(models.Model):
    name = models.CharField(max_length=80)
    created_at = models.DateTimeField(db_default=Now())
    updated_at = models.DateTimeField(db_default=Now())
    change_count = models.PositiveIntegerField(db_default=0)

    class Meta:
        db_table = "family_tree"
        constraints = (
            models.CheckConstraint(condition=models.Q(name__regex=r"\S"), name="family_tree_name_not_blank"),
        )


class MemberRecord(models.Model):
    subject = models.CharField(max_length=255)
    full_name = models.CharField(max_length=511, null=True, blank=True)
    last_active_at = models.DateTimeField(null=True, blank=True)
    was_seen_as_administrator = models.BooleanField(db_default=False)
    created_at = models.DateTimeField(db_default=Now())
    updated_at = models.DateTimeField(db_default=Now())
    change_count = models.PositiveIntegerField(db_default=0)

    class Meta:
        db_table = "member"
        constraints = (
            models.UniqueConstraint(fields=["subject"], name="member_subject_unique"),
            models.CheckConstraint(condition=~models.Q(subject=""), name="member_subject_not_blank"),
            models.CheckConstraint(
                condition=models.Q(full_name__isnull=True) | models.Q(full_name__regex=r"\S"),
                name="member_full_name_not_blank",
            ),
        )


class TreeMembershipRecord(models.Model):
    pk = models.CompositePrimaryKey("tree_id", "member_id")
    tree = models.ForeignKey(FamilyTreeRecord, on_delete=models.CASCADE, related_name="+", db_index=False)
    member = models.ForeignKey(MemberRecord, on_delete=models.CASCADE, related_name="+")
    inviter = models.ForeignKey(
        MemberRecord, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    home_person = models.ForeignKey(
        "PersonRecord", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    last_opened_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(db_default=Now())
    updated_at = models.DateTimeField(db_default=Now())
    change_count = models.PositiveIntegerField(db_default=0)

    class Meta:
        db_table = "tree_membership"
        constraints = (
            models.CheckConstraint(
                condition=models.Q(inviter__isnull=True) | ~models.Q(inviter=models.F("member")),
                name="tree_membership_inviter_is_not_the_member",
            ),
            models.UniqueConstraint(
                fields=["tree"], condition=models.Q(inviter__isnull=True), name="tree_membership_one_creator"
            ),
        )


class GuestSandboxRecord(models.Model):
    tree = models.OneToOneField(
        FamilyTreeRecord, primary_key=True, on_delete=models.CASCADE, related_name="+"
    )
    session_key = models.CharField(max_length=255)
    home_person = models.ForeignKey(
        "PersonRecord", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(db_default=Now())
    updated_at = models.DateTimeField(db_default=Now())
    change_count = models.PositiveIntegerField(db_default=0)

    class Meta:
        db_table = "guest_sandbox"
        constraints = (
            models.UniqueConstraint(fields=["session_key"], name="guest_sandbox_session_key_unique"),
            models.CheckConstraint(
                condition=~models.Q(session_key=""), name="guest_sandbox_session_key_not_blank"
            ),
        )


class TreeInvitationRecord(models.Model):
    tree = models.ForeignKey(FamilyTreeRecord, on_delete=models.CASCADE, related_name="+")
    inviter = models.ForeignKey(MemberRecord, on_delete=models.CASCADE, related_name="+")
    token_digest = models.CharField(max_length=64)
    accepted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(db_default=Now())
    updated_at = models.DateTimeField(db_default=Now())
    change_count = models.PositiveIntegerField(db_default=0)

    class Meta:
        db_table = "tree_invitation"
        constraints = (
            models.UniqueConstraint(fields=["token_digest"], name="tree_invitation_token_digest_unique"),
            models.CheckConstraint(
                condition=models.Q(token_digest__regex=SHA256_HEX_PATTERN),
                name="tree_invitation_token_digest_is_sha256_hex",
            ),
        )


class PersonRecord(models.Model):
    tree = models.ForeignKey(FamilyTreeRecord, on_delete=models.CASCADE, related_name="+")
    given_names = models.CharField(max_length=120, blank=True)
    surname = models.CharField(max_length=120, blank=True)
    sex = models.CharField(max_length=16)
    birth_date = models.CharField(max_length=64, null=True, blank=True)
    birth_sort_date = models.DateField(null=True, blank=True)
    birth_place = models.CharField(max_length=200, blank=True)
    is_deceased = models.BooleanField()
    death_date = models.CharField(max_length=64, null=True, blank=True)
    death_place = models.CharField(max_length=200, blank=True)
    biography = models.TextField(blank=True)
    created_at = models.DateTimeField(db_default=Now())
    updated_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "person"
        indexes = (models.Index(fields=["tree", "surname", "given_names", "id"], name="person_tree_name"),)


class ParentLinkRecord(models.Model):
    tree = models.ForeignKey(FamilyTreeRecord, on_delete=models.CASCADE, related_name="+")
    parent = models.ForeignKey(PersonRecord, on_delete=models.CASCADE, related_name="+")
    child = models.ForeignKey(PersonRecord, on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=16)
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "parent_link"
        constraints = (
            models.UniqueConstraint(fields=["parent", "child"], name="parent_link_unique_pair"),
            models.CheckConstraint(
                condition=~models.Q(parent=models.F("child")), name="parent_link_not_self"
            ),
        )
        indexes = (
            models.Index(fields=["tree", "child"], name="parent_link_tree_child"),
            models.Index(fields=["tree", "parent"], name="parent_link_tree_parent"),
        )


class PartnershipRecord(models.Model):
    tree = models.ForeignKey(FamilyTreeRecord, on_delete=models.CASCADE, related_name="+")
    first_partner = models.ForeignKey(PersonRecord, on_delete=models.CASCADE, related_name="+")
    second_partner = models.ForeignKey(PersonRecord, on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=16)
    start_date = models.CharField(max_length=64, null=True, blank=True)
    start_sort_date = models.DateField(null=True, blank=True)
    start_place = models.CharField(max_length=200, blank=True)
    end_reason = models.CharField(max_length=16, null=True, blank=True)
    end_date = models.CharField(max_length=64, null=True, blank=True)
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "partnership"
        constraints = (
            models.CheckConstraint(
                condition=~models.Q(first_partner=models.F("second_partner")), name="partnership_not_self"
            ),
        )
        indexes = (
            models.Index(fields=["tree", "first_partner"], name="partnership_tree_first"),
            models.Index(fields=["tree", "second_partner"], name="partnership_tree_second"),
        )


class PersonPhotoRecord(models.Model):
    person = models.OneToOneField(PersonRecord, primary_key=True, on_delete=models.CASCADE, related_name="+")
    tree = models.ForeignKey(FamilyTreeRecord, on_delete=models.CASCADE, related_name="+")
    media_type = models.CharField(max_length=32)
    content = models.BinaryField()
    updated_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "person_photo"
        indexes = (models.Index(fields=["tree"], name="person_photo_tree"),)
