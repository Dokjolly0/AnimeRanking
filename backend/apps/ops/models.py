from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone


class AppSetting(models.Model):
    """Configurazione di piattaforma singleton (id=1), modificabile solo via service."""

    class RegistrationMode(models.TextChoices):
        PRIVATE = "PRIVATE", "Privata"
        INVITE_ONLY = "INVITE_ONLY", "Solo su invito"
        PUBLIC = "PUBLIC", "Pubblica"

    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    registration_mode = models.CharField(
        max_length=20,
        choices=RegistrationMode.choices,
        default=RegistrationMode.PRIVATE,
    )
    provider_name = models.CharField(max_length=50, default="manual")
    feature_flags = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        db_table = "app_settings"
        verbose_name = "impostazioni piattaforma"
        verbose_name_plural = "impostazioni piattaforma"

    def save(self, *args, **kwargs):
        if self.pk not in (None, 1):
            self.pk = 1
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"AppSetting({self.registration_mode})"


class AuditLogQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise TypeError("AuditLog è append-only: update non consentito.")

    def delete(self):
        raise TypeError("AuditLog è append-only: delete non consentito.")


class AuditLog(models.Model):
    """Registro audit append-only delle azioni privilegiate (senza segreti/note)."""

    class Outcome(models.TextChoices):
        SUCCESS = "SUCCESS", "Successo"
        DENIED = "DENIED", "Negato"
        FAILURE = "FAILURE", "Fallimento"

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    action = models.CharField(max_length=100, db_index=True)
    target_type = models.CharField(max_length=100, blank=True)
    target_id = models.CharField(max_length=100, blank=True)
    outcome = models.CharField(max_length=20, choices=Outcome.choices, default=Outcome.SUCCESS)
    request_id = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    objects = AuditLogQuerySet.as_manager()

    class Meta:
        db_table = "audit_logs"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["action", "created_at"], name="audit_log_action_created_idx"),
        ]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise TypeError("AuditLog è append-only: modifica non consentita.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise TypeError("AuditLog è append-only: eliminazione non consentita.")

    def __str__(self) -> str:
        return f"{self.action}:{self.target_type}:{self.target_id}:{self.outcome}"


class OpsStatusEvent(models.Model):
    """Esito sintetico di backup/restore-check per la dashboard admin (senza contenuti)."""

    class Kind(models.TextChoices):
        BACKUP = "BACKUP", "Backup"
        RESTORE_CHECK = "RESTORE_CHECK", "Prova di restore"

    class Outcome(models.TextChoices):
        SUCCESS = "SUCCESS", "Successo"
        FAILURE = "FAILURE", "Fallimento"

    kind = models.CharField(max_length=20, choices=Kind.choices, db_index=True)
    outcome = models.CharField(max_length=10, choices=Outcome.choices)
    occurred_at = models.DateTimeField(default=timezone.now)
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ops_status_events"
        ordering = ["-occurred_at", "-id"]

    def __str__(self) -> str:
        return f"{self.kind}:{self.outcome}:{self.occurred_at.isoformat()}"
