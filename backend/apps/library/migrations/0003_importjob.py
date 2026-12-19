# Generated manually for AnimeRank v0.3 import jobs.

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("library", "0002_useractivity"),
    ]

    operations = [
        migrations.CreateModel(
            name="ImportJob",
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
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PREVIEWED", "In anteprima"),
                            ("COMMITTED", "Confermato"),
                            ("FAILED", "Fallito"),
                        ],
                        db_index=True,
                        default="PREVIEWED",
                        max_length=20,
                    ),
                ),
                (
                    "source_format",
                    models.CharField(
                        choices=[("JSON", "JSON"), ("CSV", "CSV")], max_length=10
                    ),
                ),
                ("filename", models.CharField(max_length=255)),
                (
                    "conflict_strategy",
                    models.CharField(
                        choices=[
                            ("keep_local", "Conserva locale"),
                            ("overwrite", "Sovrascrivi"),
                            ("manual", "Seleziona manualmente"),
                        ],
                        default="keep_local",
                        max_length=20,
                    ),
                ),
                ("mapping_config", models.JSONField(blank=True, default=dict)),
                ("counts", models.JSONField(blank=True, default=dict)),
                ("errors", models.JSONField(blank=True, default=list)),
                ("preview_rows", models.JSONField(blank=True, default=list)),
                ("preview_data", models.JSONField(blank=True, default=dict)),
                ("commit_result", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="import_jobs",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "db_table": "import_jobs",
                "ordering": ["-created_at", "-id"],
                "indexes": [
                    models.Index(fields=["user", "created_at"], name="import_job_user_created_idx")
                ],
            },
        ),
    ]
