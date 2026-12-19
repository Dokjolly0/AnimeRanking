from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone


class Invite(models.Model):
    """Invito monouso (v0.4): solo hash del token, scadenza e revoca server-side."""

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Attivo"
        REDEEMED = "REDEEMED", "Riscattato"
        REVOKED = "REVOKED", "Revocato"
        EXPIRED = "EXPIRED", "Scaduto"

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_invites",
    )
    token_hash = models.CharField(max_length=64, unique=True)
    email_binding = models.EmailField(blank=True)
    expires_at = models.DateTimeField()
    redeemed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="redeemed_invites",
    )
    redeemed_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "invites"
        ordering = ["-created_at", "-id"]

    @property
    def status(self) -> str:
        if self.redeemed_at is not None:
            return self.Status.REDEEMED
        if self.revoked_at is not None:
            return self.Status.REVOKED
        if self.expires_at <= timezone.now():
            return self.Status.EXPIRED
        return self.Status.ACTIVE

    def __str__(self) -> str:
        return f"Invite({self.pk}:{self.status})"
