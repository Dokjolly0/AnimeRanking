# Generated manually for AnimeRank v0.2 secondary ratings.

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("library", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="RatingCriterion",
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
                ("key", models.CharField(max_length=50, unique=True)),
                ("label", models.CharField(max_length=100)),
                ("active", models.BooleanField(default=True)),
            ],
            options={
                "db_table": "rating_criteria",
                "ordering": ["id"],
            },
        ),
        migrations.CreateModel(
            name="UserAnimeRating",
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
                ("score_tenths", models.PositiveSmallIntegerField()),
                (
                    "criterion",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="user_ratings",
                        to="ratings.ratingcriterion",
                    ),
                ),
                (
                    "user_anime",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="secondary_ratings",
                        to="library.useranime",
                    ),
                ),
            ],
            options={
                "db_table": "user_anime_ratings",
                "ordering": ["criterion_id"],
            },
        ),
        migrations.AddConstraint(
            model_name="useranimerating",
            constraint=models.UniqueConstraint(
                fields=("user_anime", "criterion"), name="uniq_user_anime_criterion"
            ),
        ),
        migrations.AddConstraint(
            model_name="useranimerating",
            constraint=models.CheckConstraint(
                condition=models.Q(("score_tenths__gte", 10), ("score_tenths__lte", 100)),
                name="user_anime_rating_score_10_100",
            ),
        ),
    ]
