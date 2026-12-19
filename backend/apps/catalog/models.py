from __future__ import annotations

from django.db import models
from django.db.models import Q


class Genre(models.Model):
    slug = models.SlugField(max_length=64, unique=True)
    display_name = models.CharField(max_length=80)

    class Meta:
        db_table = "genres"
        ordering = ["display_name"]

    def __str__(self) -> str:
        return self.display_name


class Anime(models.Model):
    class Origin(models.TextChoices):
        MANUAL = "MANUAL", "Manuale"
        PROVIDER = "PROVIDER", "Provider"

    class Format(models.TextChoices):
        TV = "TV", "TV"
        MOVIE = "MOVIE", "Film"
        OVA = "OVA", "OVA"
        ONA = "ONA", "ONA"
        SPECIAL = "SPECIAL", "Special"
        OTHER = "OTHER", "Altro"
        UNKNOWN = "UNKNOWN", "Sconosciuto"

    class ReleaseStatus(models.TextChoices):
        AIRING = "AIRING", "In corso"
        FINISHED = "FINISHED", "Concluso"
        ANNOUNCED = "ANNOUNCED", "Annunciato"
        OTHER = "OTHER", "Altro"
        UNKNOWN = "UNKNOWN", "Sconosciuto"

    origin = models.CharField(
        max_length=20, choices=Origin.choices, default=Origin.MANUAL, db_index=True
    )
    title_display = models.CharField(max_length=255)
    title_original = models.CharField(max_length=255, blank=True)
    synopsis = models.TextField(blank=True)
    cover_url = models.URLField(max_length=500, blank=True)
    format = models.CharField(
        max_length=20, choices=Format.choices, default=Format.UNKNOWN, db_index=True
    )
    release_status = models.CharField(
        max_length=20, choices=ReleaseStatus.choices, default=ReleaseStatus.UNKNOWN
    )
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    episode_count = models.PositiveIntegerField(null=True, blank=True)
    duration_minutes = models.PositiveIntegerField(null=True, blank=True)
    adult_content = models.BooleanField(default=False)
    genres = models.ManyToManyField(Genre, related_name="anime", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "anime"
        ordering = ["title_display", "id"]
        indexes = [
            models.Index(fields=["format", "start_date"], name="anime_format_start_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__isnull=True)
                | Q(start_date__isnull=True)
                | Q(end_date__gte=models.F("start_date")),
                name="anime_end_date_after_start_date",
            ),
            models.CheckConstraint(
                condition=Q(episode_count__isnull=True) | Q(episode_count__gte=1),
                name="anime_episode_count_positive",
            ),
            models.CheckConstraint(
                condition=Q(duration_minutes__isnull=True) | Q(duration_minutes__gte=1),
                name="anime_duration_minutes_positive",
            ),
        ]

    def __str__(self) -> str:
        return self.title_display


class AnimeTitle(models.Model):
    class Kind(models.TextChoices):
        DISPLAY = "DISPLAY", "Visualizzato"
        ORIGINAL = "ORIGINAL", "Originale"
        ENGLISH = "ENGLISH", "Inglese"
        ROMANIZED = "ROMANIZED", "Romanizzato"
        SYNONYM = "SYNONYM", "Sinonimo"

    anime = models.ForeignKey(Anime, on_delete=models.CASCADE, related_name="titles")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    locale = models.CharField(max_length=16, blank=True)
    title = models.CharField(max_length=255)
    normalized_title = models.CharField(max_length=255, db_index=True)

    class Meta:
        db_table = "anime_titles"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["anime", "kind", "normalized_title"],
                name="uniq_anime_title_kind_normalized",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.anime_id}:{self.kind}:{self.title}"
