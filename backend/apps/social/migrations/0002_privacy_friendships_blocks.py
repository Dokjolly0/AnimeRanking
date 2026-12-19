# Generated manually for AnimeRank v0.4 privacy, friendships and blocks.

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from django.db.models import F, Q


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("social", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="PrivacySetting",
            fields=[
                (
                    "user",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        primary_key=True,
                        related_name="privacy",
                        serialize=False,
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "profile_visibility",
                    models.CharField(
                        choices=[
                            ("PRIVATE", "Privato"),
                            ("FRIENDS", "Amici"),
                            ("PUBLIC", "Utenti autenticati"),
                        ],
                        default="PRIVATE",
                        max_length=10,
                    ),
                ),
                (
                    "ratings_visibility",
                    models.CharField(
                        choices=[
                            ("PRIVATE", "Privato"),
                            ("FRIENDS", "Amici"),
                            ("PUBLIC", "Utenti autenticati"),
                        ],
                        default="PRIVATE",
                        max_length=10,
                    ),
                ),
                (
                    "lists_visibility",
                    models.CharField(
                        choices=[
                            ("PRIVATE", "Privato"),
                            ("FRIENDS", "Amici"),
                            ("PUBLIC", "Utenti autenticati"),
                        ],
                        default="PRIVATE",
                        max_length=10,
                    ),
                ),
                (
                    "watchlist_visibility",
                    models.CharField(
                        choices=[
                            ("PRIVATE", "Privato"),
                            ("FRIENDS", "Amici"),
                            ("PUBLIC", "Utenti autenticati"),
                        ],
                        default="PRIVATE",
                        max_length=10,
                    ),
                ),
                (
                    "stats_visibility",
                    models.CharField(
                        choices=[
                            ("PRIVATE", "Privato"),
                            ("FRIENDS", "Amici"),
                            ("PUBLIC", "Utenti autenticati"),
                        ],
                        default="PRIVATE",
                        max_length=10,
                    ),
                ),
                (
                    "reviews_visibility",
                    models.CharField(
                        choices=[
                            ("PRIVATE", "Privato"),
                            ("FRIENDS", "Amici"),
                            ("PUBLIC", "Utenti autenticati"),
                        ],
                        default="PRIVATE",
                        max_length=10,
                    ),
                ),
                (
                    "rankings_visibility",
                    models.CharField(
                        choices=[
                            ("PRIVATE", "Privato"),
                            ("FRIENDS", "Amici"),
                            ("PUBLIC", "Utenti autenticati"),
                        ],
                        default="PRIVATE",
                        max_length=10,
                    ),
                ),
                ("profile_searchable", models.BooleanField(default=False)),
                ("aggregate_contribution", models.BooleanField(default=False)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "db_table": "privacy_settings",
            },
        ),
        migrations.CreateModel(
            name="Friendship",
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
                        choices=[("PENDING", "In attesa"), ("ACCEPTED", "Accettata")],
                        default="PENDING",
                        max_length=10,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("accepted_at", models.DateTimeField(blank=True, null=True)),
                (
                    "requested_by",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="sent_friend_requests",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "user_high",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="friendships_high",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "user_low",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="friendships_low",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "db_table": "friendships",
                "ordering": ["-updated_at", "-id"],
                "indexes": [
                    models.Index(fields=["user_high", "status"], name="friendship_high_status_idx")
                ],
            },
        ),
        migrations.CreateModel(
            name="UserBlock",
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
                    "blocked",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="blocks_received",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "blocker",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="blocks_made",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "db_table": "user_blocks",
                "ordering": ["-created_at", "-id"],
            },
        ),
        migrations.AddConstraint(
            model_name="friendship",
            constraint=models.UniqueConstraint(
                fields=("user_low", "user_high"), name="uniq_friendship_pair"
            ),
        ),
        migrations.AddConstraint(
            model_name="friendship",
            constraint=models.CheckConstraint(
                condition=Q(("user_low__lt", F("user_high"))), name="friendship_pair_ordered"
            ),
        ),
        migrations.AddConstraint(
            model_name="userblock",
            constraint=models.UniqueConstraint(
                fields=("blocker", "blocked"), name="uniq_user_block_pair"
            ),
        ),
        migrations.AddConstraint(
            model_name="userblock",
            constraint=models.CheckConstraint(
                condition=~Q(("blocker", F("blocked"))), name="user_block_no_self_block"
            ),
        ),
    ]
