from __future__ import annotations

from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Modello utente custom di AnimeRank.

    Non esiste una colonna ``role``: ruoli e permessi derivano dall'auth nativa
    Django (``is_superuser``, ``is_staff``, ``Group`` e ``Permission``), come
    deciso in ADR-0003.
    """

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Attivo"
        SUSPENDED = "SUSPENDED", "Sospeso"
        DELETING = "DELETING", "In eliminazione"

    email = models.EmailField("email", unique=True)
    display_name = models.CharField("nome visualizzato", max_length=150, blank=True)
    avatar_url = models.URLField("avatar", blank=True)
    status = models.CharField(
        "stato", max_length=20, choices=Status.choices, default=Status.ACTIVE
    )
    locale = models.CharField("lingua", max_length=10, default="it")
    timezone = models.CharField("timezone IANA", max_length=64, default="UTC")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "utente"
        verbose_name_plural = "utenti"

    def __str__(self) -> str:
        return self.display_name or self.username

    @property
    def public_name(self) -> str:
        return self.display_name or self.username

    @property
    def role_label(self) -> str:
        """Etichetta derivata per la UI; non è una fonte di autorizzazione."""
        if self.is_superuser:
            return "Super Admin"
        if self.is_staff:
            return "Admin"
        return "User"
