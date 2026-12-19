# Generated manually for AnimeRank v0.2 personal tags.

import django.db.models.deletion
import apps.tags.models
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("library", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="PersonalTag",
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
                ("name", models.CharField(max_length=60)),
                ("normalized_name", models.CharField(db_index=True, max_length=60)),
                (
                    "color",
                    models.CharField(
                        blank=True,
                        max_length=7,
                        validators=[apps.tags.models.validate_tag_color],
                    ),
                ),
                ("spoiler", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="personal_tags",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "db_table": "personal_tags",
                "ordering": ["normalized_name", "id"],
            },
        ),
        migrations.CreateModel(
            name="UserAnimeTag",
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
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "personal_tag",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="entries",
                        to="tags.personaltag",
                    ),
                ),
                (
                    "user_anime",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="tags",
                        to="library.useranime",
                    ),
                ),
            ],
            options={
                "db_table": "user_anime_tags",
                "ordering": ["personal_tag__normalized_name", "personal_tag_id"],
            },
        ),
        migrations.AddConstraint(
            model_name="personaltag",
            constraint=models.UniqueConstraint(
                fields=("user", "normalized_name"), name="uniq_personal_tag_user_normalized"
            ),
        ),
        migrations.AddConstraint(
            model_name="useranimetag",
            constraint=models.UniqueConstraint(
                fields=("user_anime", "personal_tag"), name="uniq_user_anime_personal_tag"
            ),
        ),
    ]
