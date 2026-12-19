from django.db import migrations

SEED_GENRES = [
    ("action", "Azione"),
    ("adventure", "Avventura"),
    ("comedy", "Commedia"),
    ("drama", "Dramma"),
    ("fantasy", "Fantasy"),
    ("romance", "Romance"),
    ("slice-of-life", "Slice of Life"),
    ("supernatural", "Soprannaturale"),
    ("mystery", "Mistero"),
    ("psychological", "Psicologico"),
    ("sci-fi", "Sci-Fi"),
    ("sports", "Sport"),
    ("music", "Musica"),
    ("horror", "Horror"),
    ("thriller", "Thriller"),
    ("mecha", "Mecha"),
    ("school", "Scolastico"),
    ("isekai", "Isekai"),
    ("historical", "Storico"),
]


def seed_genres(apps, schema_editor):
    Genre = apps.get_model("catalog", "Genre")
    for slug, display_name in SEED_GENRES:
        Genre.objects.update_or_create(slug=slug, defaults={"display_name": display_name})


def unseed_genres(apps, schema_editor):
    Genre = apps.get_model("catalog", "Genre")
    Genre.objects.filter(slug__in=[slug for slug, _ in SEED_GENRES]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_genres, unseed_genres),
    ]
