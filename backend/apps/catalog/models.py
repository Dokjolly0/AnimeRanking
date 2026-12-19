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


class AnimeExternalRef(models.Model):
    """Mapping curato tra Anime interno e identificativo di un provider."""

    anime = models.ForeignKey(Anime, on_delete=models.CASCADE, related_name="external_refs")
    provider = models.CharField(max_length=50)
    external_id = models.CharField(max_length=100)
    source_url = models.URLField(max_length=500, blank=True)
    fetched_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "anime_external_refs"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "external_id"], name="uniq_anime_external_ref"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.provider}:{self.external_id} -> {self.anime_id}"


class ExternalRating(models.Model):
    """Ultimo snapshot consentito del punteggio esterno, su scala normalizzata 0–10."""

    ref = models.OneToOneField(
        AnimeExternalRef, on_delete=models.CASCADE, related_name="rating"
    )
    raw_score = models.DecimalField(max_digits=8, decimal_places=3, null=True, blank=True)
    raw_scale_min = models.DecimalField(max_digits=8, decimal_places=3, null=True, blank=True)
    raw_scale_max = models.DecimalField(max_digits=8, decimal_places=3, null=True, blank=True)
    normalized_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    vote_count = models.PositiveBigIntegerField(null=True, blank=True)
    popularity = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    fetched_at = models.DateTimeField()
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "external_ratings"
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(normalized_score__isnull=True)
                | Q(normalized_score__gte=0, normalized_score__lte=10),
                name="external_rating_normalized_0_10",
            ),
            models.CheckConstraint(
                condition=Q(raw_scale_min__isnull=True)
                | Q(raw_scale_max__isnull=True)
                | Q(raw_scale_max__gt=models.F("raw_scale_min")),
                name="external_rating_scale_valid",
            ),
            models.CheckConstraint(
                condition=Q(raw_score__isnull=True) | Q(raw_score__gte=0),
                name="external_rating_raw_non_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.ref.provider}:{self.ref.external_id}={self.normalized_score}"
