from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import F, Q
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


class Visibility(models.TextChoices):
    PRIVATE = "PRIVATE", "Privato"
    FRIENDS = "FRIENDS", "Amici"
    PUBLIC = "PUBLIC", "Utenti autenticati"


class PrivacySetting(models.Model):
    """Impostazioni privacy per utente (default tutto PRIVATE, contributo off)."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="privacy",
    )
    profile_visibility = models.CharField(
        max_length=10, choices=Visibility.choices, default=Visibility.PRIVATE
    )
    ratings_visibility = models.CharField(
        max_length=10, choices=Visibility.choices, default=Visibility.PRIVATE
    )
    lists_visibility = models.CharField(
        max_length=10, choices=Visibility.choices, default=Visibility.PRIVATE
    )
    watchlist_visibility = models.CharField(
        max_length=10, choices=Visibility.choices, default=Visibility.PRIVATE
    )
    stats_visibility = models.CharField(
        max_length=10, choices=Visibility.choices, default=Visibility.PRIVATE
    )
    reviews_visibility = models.CharField(
        max_length=10, choices=Visibility.choices, default=Visibility.PRIVATE
    )
    rankings_visibility = models.CharField(
        max_length=10, choices=Visibility.choices, default=Visibility.PRIVATE
    )
    profile_searchable = models.BooleanField(default=False)
    aggregate_contribution = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "privacy_settings"

    def __str__(self) -> str:
        return f"PrivacySetting({self.user_id})"


class Friendship(models.Model):
    """Relazione unica per coppia canonica (user_low < user_high)."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "In attesa"
        ACCEPTED = "ACCEPTED", "Accettata"

    user_low = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="friendships_low"
    )
    user_high = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="friendships_high"
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sent_friend_requests",
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    accepted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "friendships"
        ordering = ["-updated_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["user_low", "user_high"], name="uniq_friendship_pair"),
            models.CheckConstraint(
                condition=Q(user_low__lt=F("user_high")), name="friendship_pair_ordered"
            ),
        ]
        indexes = [
            models.Index(fields=["user_high", "status"], name="friendship_high_status_idx"),
        ]

    def other_user_id(self, user_id: int) -> int:
        return self.user_high_id if self.user_low_id == user_id else self.user_low_id

    def __str__(self) -> str:
        return f"Friendship({self.pk}:{self.status})"


class UserBlock(models.Model):
    blocker = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="blocks_made"
    )
    blocked = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="blocks_received"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "user_blocks"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["blocker", "blocked"], name="uniq_user_block_pair"),
            models.CheckConstraint(
                condition=~Q(blocker=F("blocked")), name="user_block_no_self_block"
            ),
        ]

    def __str__(self) -> str:
        return f"Block({self.blocker_id}->{self.blocked_id})"


class ContentReport(models.Model):
    """Segnalazione di contenuto pubblico (v0.5) gestita da Admin/Super Admin."""

    class TargetType(models.TextChoices):
        REVIEW = "REVIEW", "Recensione"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Aperta"
        DISMISSED = "DISMISSED", "Respinta"
        ACTION_TAKEN = "ACTION_TAKEN", "Azione intrapresa"

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="content_reports_made"
    )
    target_type = models.CharField(max_length=20, choices=TargetType.choices)
    target_id = models.PositiveBigIntegerField()
    reason = models.TextField(max_length=1000)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    moderator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="content_reports_moderated",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "content_reports"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["status", "created_at"], name="content_report_status_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["reporter", "target_type", "target_id"],
                condition=Q(status="OPEN"),
                name="uniq_open_report_reporter_target",
            ),
        ]

    def __str__(self) -> str:
        return f"Report({self.pk}:{self.target_type}:{self.target_id}:{self.status})"
