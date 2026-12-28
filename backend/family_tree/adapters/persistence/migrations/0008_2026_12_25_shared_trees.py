import django.db.models.deletion
from django.db import migrations, models
from django.db.models.functions import Now


def audit_columns() -> list[tuple[str, models.Field]]:
    return [
        ("created_at", models.DateTimeField(db_default=Now())),
        ("updated_at", models.DateTimeField(db_default=Now())),
        ("change_count", models.PositiveIntegerField(db_default=0)),
    ]


class Migration(migrations.Migration):
    dependencies = [("people", "0007_every_partnership_is_a_marriage")]

    operations = [
        migrations.CreateModel(
            name="MemberRecord",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("subject", models.CharField(max_length=255)),
                ("full_name", models.CharField(blank=True, max_length=511, null=True)),
                ("last_active_at", models.DateTimeField(blank=True, null=True)),
                ("was_seen_as_administrator", models.BooleanField(db_default=False)),
                *audit_columns(),
            ],
            options={
                "db_table": "member",
                "constraints": [
                    models.UniqueConstraint(fields=("subject",), name="member_subject_unique"),
                    models.CheckConstraint(condition=models.Q(("subject", ""), _negated=True), name="member_subject_not_blank"),
                    models.CheckConstraint(
                        condition=models.Q(("full_name__isnull", True), ("full_name__regex", "\\S"), _connector="OR"),
                        name="member_full_name_not_blank",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="TreeMembershipRecord",
            fields=[
                (
                    "pk",
                    models.CompositePrimaryKey(
                        "tree_id", "member_id", blank=True, editable=False, primary_key=True, serialize=False
                    ),
                ),
                (
                    "tree",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="+",
                        to="people.familytreerecord",
                    ),
                ),
                (
                    "member",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE, related_name="+", to="people.memberrecord"
                    ),
                ),
                (
                    "inviter",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="people.memberrecord",
                    ),
                ),
                (
                    "home_person",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to="people.personrecord",
                    ),
                ),
                ("last_opened_at", models.DateTimeField(blank=True, null=True)),
                *audit_columns(),
            ],
            options={
                "db_table": "tree_membership",
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            ("inviter__isnull", True),
                            models.Q(("inviter", models.F("member")), _negated=True),
                            _connector="OR",
                        ),
                        name="tree_membership_inviter_is_not_the_member",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("inviter__isnull", True)),
                        fields=("tree",),
                        name="tree_membership_one_creator",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="GuestSandboxRecord",
            fields=[
                (
                    "tree",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        primary_key=True,
                        related_name="+",
                        serialize=False,
                        to="people.familytreerecord",
                    ),
                ),
                ("session_key", models.CharField(max_length=255)),
                (
                    "home_person",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to="people.personrecord",
                    ),
                ),
                *audit_columns(),
            ],
            options={
                "db_table": "guest_sandbox",
                "constraints": [
                    models.UniqueConstraint(fields=("session_key",), name="guest_sandbox_session_key_unique"),
                    models.CheckConstraint(
                        condition=models.Q(("session_key", ""), _negated=True),
                        name="guest_sandbox_session_key_not_blank",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="TreeInvitationRecord",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "tree",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE, related_name="+", to="people.familytreerecord"
                    ),
                ),
                (
                    "inviter",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE, related_name="+", to="people.memberrecord"
                    ),
                ),
                ("token_digest", models.CharField(max_length=64)),
                ("accepted_at", models.DateTimeField(blank=True, null=True)),
                *audit_columns(),
            ],
            options={
                "db_table": "tree_invitation",
                "constraints": [
                    models.UniqueConstraint(fields=("token_digest",), name="tree_invitation_token_digest_unique"),
                    models.CheckConstraint(
                        condition=models.Q(("token_digest__regex", "^[0-9a-f]{64}$")),
                        name="tree_invitation_token_digest_is_sha256_hex",
                    ),
                ],
            },
        ),
        migrations.AddField(
            model_name="familytreerecord",
            name="name",
            field=models.CharField(default="Family tree", max_length=80),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="familytreerecord",
            name="updated_at",
            field=models.DateTimeField(db_default=Now()),
        ),
        migrations.AddField(
            model_name="familytreerecord",
            name="change_count",
            field=models.PositiveIntegerField(db_default=0),
        ),
        migrations.AddConstraint(
            model_name="familytreerecord",
            constraint=models.CheckConstraint(condition=models.Q(("name__regex", "\\S")), name="family_tree_name_not_blank"),
        ),
        migrations.RunSQL(
            """
INSERT INTO member (subject, last_active_at, was_seen_as_administrator, created_at, updated_at, change_count)
SELECT family_tree.owner_key, family_tree.last_active_at, family_tree.was_seen_as_administrator, family_tree.created_at, now(), 0
FROM family_tree
LEFT JOIN member ON member.subject = family_tree.owner_key
WHERE family_tree.owner_kind = 'member' AND member.id IS NULL;

INSERT INTO tree_membership (tree_id, member_id, inviter_id, home_person_id, last_opened_at, created_at, updated_at, change_count)
SELECT family_tree.id, member.id, NULL, family_tree.home_person_id, NULL, family_tree.created_at, now(), 0
FROM family_tree
JOIN member ON member.subject = family_tree.owner_key
WHERE family_tree.owner_kind = 'member'
ON CONFLICT (tree_id, member_id) DO NOTHING;

INSERT INTO guest_sandbox (tree_id, session_key, home_person_id, created_at, updated_at, change_count)
SELECT id, owner_key, home_person_id, created_at, now(), 0
FROM family_tree
WHERE owner_kind = 'guest'
ON CONFLICT (tree_id) DO NOTHING;

UPDATE family_tree
SET name = 'Rulers of Russia'
FROM guest_sandbox
WHERE guest_sandbox.tree_id = family_tree.id AND family_tree.name <> 'Rulers of Russia';
""",
            reverse_sql=migrations.RunSQL.noop,
        ),
        migrations.RemoveConstraint(model_name="familytreerecord", name="family_tree_owner_unique"),
        migrations.RemoveIndex(model_name="familytreerecord", name="family_tree_kind_created"),
        migrations.RemoveField(model_name="familytreerecord", name="owner_kind"),
        migrations.RemoveField(model_name="familytreerecord", name="owner_key"),
        migrations.RemoveField(model_name="familytreerecord", name="home_person"),
        migrations.RemoveField(model_name="familytreerecord", name="last_active_at"),
        migrations.RemoveField(model_name="familytreerecord", name="was_seen_as_administrator"),
    ]
