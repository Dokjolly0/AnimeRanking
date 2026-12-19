from django.db import migrations

SEED_CRITERIA = [
    ("plot", "Trama"),
    ("characters", "Personaggi"),
    ("animation", "Animazione"),
    ("soundtrack", "Colonna sonora"),
    ("emotional_impact", "Coinvolgimento emotivo"),
    ("romance_relationship", "Sviluppo della relazione romantica"),
    ("ending", "Finale"),
]


def seed_criteria(apps, schema_editor):
    RatingCriterion = apps.get_model("ratings", "RatingCriterion")
    for key, label in SEED_CRITERIA:
        RatingCriterion.objects.update_or_create(key=key, defaults={"label": label, "active": True})


def unseed_criteria(apps, schema_editor):
    RatingCriterion = apps.get_model("ratings", "RatingCriterion")
    RatingCriterion.objects.filter(key__in=[key for key, _ in SEED_CRITERIA]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("ratings", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_criteria, unseed_criteria),
    ]
