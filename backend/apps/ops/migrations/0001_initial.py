# Generated manually for AnimeRank ops models (AppSetting, AuditLog).

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def seed_app_settings(apps, schema_editor):
    AppSetting = apps.get_model("ops", "AppSetting")
    AppSetting.objects.get_or_create(
        pk=1,
        defaults={"registration_mode": "PRIVATE", "provider_name": "manual", "feature_flags": {}},
    )


def unseed_app_settings(apps, schema_editor):
    AppSetting = apps.get_model("ops", "AppSetting")
    AppSetting.objects.filter(pk=1).delete()


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AppSetting",
            fields=[
                (
                    "id",
                    models.PositiveSmallIntegerField(default=1, primary_key=True, serialize=False),
                ),
                (
                    "registration_mode",
                    models.CharField(
                        choices=[
                            ("PRIVATE", "Privata"),
                            ("INVITE_ONLY", "Solo su invito"),
                            ("PUBLIC", "Pubblica"),
                        ],
                        default="PRIVATE",
                        max_length=20,
                    ),
                ),
                ("provider_name", models.CharField(default="manual", max_length=50)),
                ("feature_flags", models.JSONField(blank=True, default=dict)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "impostazioni piattaforma",
                "verbose_name_plural": "impostazioni piattaforma",
                "db_table": "app_settings",
            },
        ),
        migrations.CreateModel(
            name="AuditLog",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("action", models.CharField(db_index=True, max_length=100)),
                ("target_type", models.CharField(blank=True, max_length=100)),
                ("target_id", models.CharField(blank=True, max_length=100)),
                (
                    "outcome",
                    models.CharField(
                        choices=[
                            ("SUCCESS", "Successo"),
                            ("DENIED", "Negato"),
                            ("FAILURE", "Fallimento"),
                        ],
                        default="SUCCESS",
                        max_length=20,
                    ),
                ),
                ("request_id", models.CharField(blank=True, max_length=64)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                (
                    "actor",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "db_table": "audit_logs",
                "ordering": ["-created_at", "-id"],
                "indexes": [
                    models.Index(
                        fields=["action", "created_at"], name="audit_log_action_created_idx"
                    )
                ],
            },
        ),
        migrations.RunPython(seed_app_settings, unseed_app_settings),
    ]
