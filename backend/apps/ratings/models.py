from __future__ import annotations

from django.db import models
from django.db.models import Q


class RatingCriterion(models.Model):
    """Criterio di valutazione secondaria (v0.2): sistema, non personale."""

    key = models.CharField(max_length=50, unique=True)
    label = models.CharField(max_length=100)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "rating_criteria"
        ordering = ["id"]

    def __str__(self) -> str:
        return self.label


class UserAnimeRating(models.Model):
    """Voto secondario dell'utente su un proprio record, in decimi 10..100."""

    user_anime = models.ForeignKey(
        "library.UserAnime", on_delete=models.CASCADE, related_name="secondary_ratings"
    )
    criterion = models.ForeignKey(
        RatingCriterion, on_delete=models.PROTECT, related_name="user_ratings"
    )
    score_tenths = models.PositiveSmallIntegerField()

    class Meta:
        db_table = "user_anime_ratings"
        ordering = ["criterion_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user_anime", "criterion"], name="uniq_user_anime_criterion"
            ),
            models.CheckConstraint(
                condition=Q(score_tenths__gte=10, score_tenths__lte=100),
                name="user_anime_rating_score_10_100",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user_anime_id}:{self.criterion_id}={self.score_tenths}"


class Review(models.Model):
    """Recensione separata dalla nota privata (v0.2), con spoiler e visibilità."""

    class Visibility(models.TextChoices):
        PRIVATE = "PRIVATE", "Privata"
        FRIENDS = "FRIENDS", "Amici"
        PUBLIC = "PUBLIC", "Pubblica"

    user_anime = models.OneToOneField(
        "library.UserAnime", on_delete=models.CASCADE, related_name="review"
    )
    body = models.TextField()
    spoiler = models.BooleanField(default=False)
    visibility = models.CharField(
        max_length=10, choices=Visibility.choices, default=Visibility.PRIVATE
    )
    # Moderazione v0.5: nasconde la recensione dalle viste condivise senza distruggerla.
    hidden_by_moderation = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "reviews"
        ordering = ["id"]

    def __str__(self) -> str:
        return f"review:{self.user_anime_id}"
