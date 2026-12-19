# Generated manually for AnimeRank v0.2 reviews.

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("library", "0001_initial"),
        ("ratings", "0002_seed_criteria"),
    ]

    operations = [
        migrations.CreateModel(
            name="Review",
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
                ("body", models.TextField()),
                ("spoiler", models.BooleanField(default=False)),
                (
                    "visibility",
                    models.CharField(
                        choices=[
                            ("PRIVATE", "Privata"),
                            ("FRIENDS", "Amici"),
                            ("PUBLIC", "Pubblica"),
                        ],
                        default="PRIVATE",
                        max_length=10,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "user_anime",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="review",
                        to="library.useranime",
                    ),
                ),
            ],
            options={
                "db_table": "reviews",
                "ordering": ["id"],
            },
        ),
    ]
