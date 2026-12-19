from __future__ import annotations

import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


def validate_tag_color(value: str) -> None:
    if value and not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
        raise ValidationError("Il colore deve essere nel formato #RRGGBB.")


class PersonalTag(models.Model):
    """Tag privato creato dall'utente (v0.2), univoco per owner dopo normalizzazione."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="personal_tags"
    )
    name = models.CharField(max_length=60)
    normalized_name = models.CharField(max_length=60, db_index=True)
    color = models.CharField(max_length=7, blank=True, validators=[validate_tag_color])
    spoiler = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "personal_tags"
        ordering = ["normalized_name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "normalized_name"], name="uniq_personal_tag_user_normalized"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user_id}:{self.name}"


class UserAnimeTag(models.Model):
    """Appartenenza di un tag a un record personale; stesso owner verificato in service."""

    user_anime = models.ForeignKey(
        "library.UserAnime", on_delete=models.CASCADE, related_name="tags"
    )
    personal_tag = models.ForeignKey(
        PersonalTag, on_delete=models.CASCADE, related_name="entries"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "user_anime_tags"
        ordering = ["personal_tag__normalized_name", "personal_tag_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user_anime", "personal_tag"], name="uniq_user_anime_personal_tag"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user_anime_id}:{self.personal_tag_id}"
