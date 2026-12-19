from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q


class Collection(models.Model):
    """Collezione personale: ranking manuale (MANUAL) o filtro salvato (DYNAMIC)."""

    class Kind(models.TextChoices):
        DYNAMIC = "DYNAMIC", "Dinamica"
        MANUAL = "MANUAL", "Manuale"

    class Visibility(models.TextChoices):
        PRIVATE = "PRIVATE", "Privata"
        FRIENDS = "FRIENDS", "Amici"
        PUBLIC = "PUBLIC", "Pubblica"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="collections"
    )
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    filter_config = models.JSONField(null=True, blank=True)
    visibility = models.CharField(
        max_length=10, choices=Visibility.choices, default=Visibility.PRIVATE
    )
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "collections"
        ordering = ["-updated_at", "-id"]
        indexes = [
            models.Index(fields=["user", "kind"], name="collection_user_kind_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(version__gte=1), name="collection_version_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user_id}:{self.kind}:{self.name}"


class CollectionItem(models.Model):
    collection = models.ForeignKey(
        Collection, on_delete=models.CASCADE, related_name="items"
    )
    anime = models.ForeignKey(
        "catalog.Anime", on_delete=models.CASCADE, related_name="collection_items"
    )
    position = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "collection_items"
        ordering = ["position", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["collection", "anime"], name="uniq_collection_item_anime"
            ),
            models.UniqueConstraint(
                fields=["collection", "position"], name="uniq_collection_item_position"
            ),
            models.CheckConstraint(
                condition=Q(position__gte=0), name="collection_item_position_non_negative"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.collection_id}:{self.position}:{self.anime_id}"
