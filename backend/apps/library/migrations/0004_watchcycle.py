# Generated manually for AnimeRank v0.3 watch cycles and initial backfill.

import django.db.models.deletion
from django.db import migrations, models
from django.db.models import Q


def backfill_watch_cycles(apps, schema_editor):
    UserAnime = apps.get_model("library", "UserAnime")
    WatchCycle = apps.get_model("library", "WatchCycle")
    existing_ids = set(
        WatchCycle.objects.values_list("user_anime_id", flat=True).distinct()
    )
    to_create = []
    for entry in UserAnime.objects.all().iterator():
        if entry.pk in existing_ids:
            continue
        to_create.append(
            WatchCycle(
                user_anime_id=entry.pk,
                cycle_number=1,
                progress=entry.progress,
                started_on=entry.started_on,
                completed_on=entry.completed_on,
            )
        )
    if to_create:
        WatchCycle.objects.bulk_create(to_create, batch_size=1000)


def remove_watch_cycles(apps, schema_editor):
    WatchCycle = apps.get_model("library", "WatchCycle")
    WatchCycle.objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [
        ("library", "0003_importjob"),
    ]

    operations = [
        migrations.CreateModel(
            name="WatchCycle",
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
                ("cycle_number", models.PositiveIntegerField()),
                ("progress", models.PositiveIntegerField(default=0)),
                ("started_on", models.DateField(blank=True, null=True)),
                ("completed_on", models.DateField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "user_anime",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="cycles",
                        to="library.useranime",
                    ),
                ),
            ],
            options={
                "db_table": "watch_cycles",
                "ordering": ["cycle_number", "id"],
            },
        ),
        migrations.AddConstraint(
            model_name="watchcycle",
            constraint=models.UniqueConstraint(
                fields=("user_anime", "cycle_number"), name="uniq_watch_cycle_number"
            ),
        ),
        migrations.AddConstraint(
            model_name="watchcycle",
            constraint=models.CheckConstraint(
                condition=Q(("progress__gte", 0)),
                name="watch_cycle_progress_non_negative",
            ),
        ),
        migrations.AddConstraint(
            model_name="watchcycle",
            constraint=models.CheckConstraint(
                condition=Q(("cycle_number__gte", 1)),
                name="watch_cycle_number_positive",
            ),
        ),
        migrations.RunPython(backfill_watch_cycles, remove_watch_cycles),
    ]
