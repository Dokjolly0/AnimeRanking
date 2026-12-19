from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class UserAnime(models.Model):
    class Status(models.TextChoices):
        PLANNING = "PLANNING", "Da guardare"
        WATCHING = "WATCHING", "In visione"
        COMPLETED = "COMPLETED", "Completato"
        PAUSED = "PAUSED", "In pausa"
        DROPPED = "DROPPED", "Abbandonato"

    class Priority(models.TextChoices):
        LOW = "LOW", "Bassa"
        NORMAL = "NORMAL", "Normale"
        HIGH = "HIGH", "Alta"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="library_entries"
    )
    anime = models.ForeignKey(
        "catalog.Anime", on_delete=models.CASCADE, related_name="user_entries"
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PLANNING, db_index=True
    )
    progress = models.PositiveIntegerField(default=0)
    score_tenths = models.PositiveSmallIntegerField(null=True, blank=True)
    favorite = models.BooleanField(default=False)
    priority = models.CharField(
        max_length=10, choices=Priority.choices, default=Priority.NORMAL
    )
    started_on = models.DateField(null=True, blank=True)
    completed_on = models.DateField(null=True, blank=True)
    private_note = models.TextField(blank=True)
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "user_anime"
        ordering = ["-updated_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["user", "anime"], name="uniq_user_anime"),
            models.CheckConstraint(
                condition=Q(score_tenths__isnull=True)
                | Q(score_tenths__gte=10, score_tenths__lte=100),
                name="user_anime_score_tenths_10_100",
            ),
            models.CheckConstraint(
                condition=Q(version__gte=1), name="user_anime_version_positive"
            ),
        ]
        indexes = [
            models.Index(fields=["user", "status", "updated_at"], name="user_anime_status_idx"),
            models.Index(fields=["user", "score_tenths"], name="user_anime_score_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.user_id}:{self.anime_id}:{self.status}:{self.progress}"


class WatchCycle(models.Model):
    """Ciclo di visione del record personale (v0.3, rewatch opzionale).

    Il ciclo con ``cycle_number`` massimo rappresenta il ciclo corrente e
    rispecchia ``UserAnime.progress``; i cicli precedenti conservano lo storico.
    """

    user_anime = models.ForeignKey(
        UserAnime, on_delete=models.CASCADE, related_name="cycles"
    )
    cycle_number = models.PositiveIntegerField()
    progress = models.PositiveIntegerField(default=0)
    started_on = models.DateField(null=True, blank=True)
    completed_on = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "watch_cycles"
        ordering = ["cycle_number", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user_anime", "cycle_number"], name="uniq_watch_cycle_number"
            ),
            models.CheckConstraint(
                condition=Q(progress__gte=0), name="watch_cycle_progress_non_negative"
            ),
            models.CheckConstraint(
                condition=Q(cycle_number__gte=1), name="watch_cycle_number_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user_anime_id}:c{self.cycle_number}:{self.progress}"


class IdempotencyKey(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="idempotency_keys"
    )
    action_key = models.CharField(max_length=128)
    request_hash = models.CharField(max_length=64)
    response_status = models.PositiveSmallIntegerField(null=True, blank=True)
    response_metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    class Meta:
        db_table = "idempotency_keys"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "action_key"], name="uniq_idempotency_user_action"
            ),
        ]
        indexes = [
            models.Index(fields=["expires_at"], name="idempotency_expires_idx"),
        ]

    def is_expired(self) -> bool:
        return self.expires_at <= timezone.now()


class UserActivity(models.Model):
    """Eventi minimi per le statistiche temporali (plan.md §15.1, v0.3).

    Nessun dato sensibile (note, voti, testi) nel payload: solo stato/progresso.
    """

    class EventType(models.TextChoices):
        CREATED = "CREATED", "Creazione"
        STATUS_CHANGED = "STATUS_CHANGED", "Cambio stato"
        PROGRESS_INCREMENTED = "PROGRESS_INCREMENTED", "Progresso +1"
        DELETED = "DELETED", "Rimozione"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="activities"
    )
    anime = models.ForeignKey(
        "catalog.Anime",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="activities",
    )
    event_type = models.CharField(max_length=30, choices=EventType.choices)
    payload_minimal = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "user_activity"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["user", "created_at"], name="user_activity_user_created_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.user_id}:{self.event_type}:{self.created_at.isoformat()}"


class ImportJob(models.Model):
    """Job di importazione in due fasi: preview persistita e commit confermato."""

    class Status(models.TextChoices):
        PREVIEWED = "PREVIEWED", "In anteprima"
        COMMITTED = "COMMITTED", "Confermato"
        FAILED = "FAILED", "Fallito"

    class SourceFormat(models.TextChoices):
        JSON = "JSON", "JSON"
        CSV = "CSV", "CSV"

    class ConflictStrategy(models.TextChoices):
        KEEP_LOCAL = "keep_local", "Conserva locale"
        OVERWRITE = "overwrite", "Sovrascrivi"
        MANUAL = "manual", "Seleziona manualmente"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="import_jobs"
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PREVIEWED, db_index=True
    )
    source_format = models.CharField(max_length=10, choices=SourceFormat.choices)
    filename = models.CharField(max_length=255)
    conflict_strategy = models.CharField(
        max_length=20,
        choices=ConflictStrategy.choices,
        default=ConflictStrategy.KEEP_LOCAL,
    )
    mapping_config = models.JSONField(default=dict, blank=True)
    counts = models.JSONField(default=dict, blank=True)
    errors = models.JSONField(default=list, blank=True)
    preview_rows = models.JSONField(default=list, blank=True)
    preview_data = models.JSONField(default=dict, blank=True)
    commit_result = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "import_jobs"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["user", "created_at"], name="import_job_user_created_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.user_id}:{self.status}:{self.filename}"
