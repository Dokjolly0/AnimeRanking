from __future__ import annotations

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.library.models import IdempotencyKey


class Command(BaseCommand):
    help = "Elimina le chiavi di idempotenza scadute (retention 24 ore)."

    def handle(self, *args, **options) -> None:
        deleted, _ = IdempotencyKey.objects.filter(expires_at__lte=timezone.now()).delete()
        self.stdout.write(self.style.SUCCESS(f"Chiavi di idempotenza eliminate: {deleted}."))
