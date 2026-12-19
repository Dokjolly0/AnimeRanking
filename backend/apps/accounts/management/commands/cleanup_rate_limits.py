from __future__ import annotations

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.models import RateLimitCounter


class Command(BaseCommand):
    help = "Elimina i contatori di rate limiting oltre la retention (default 24 ore)."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--retention-hours",
            type=int,
            default=24,
            help="Età minima (ore) dei bucket da eliminare (default 24).",
        )

    def handle(self, *args, **options) -> None:
        hours = max(1, int(options["retention_hours"]))
        cutoff = timezone.now() - timedelta(hours=hours)
        deleted, _ = RateLimitCounter.objects.filter(window_start__lt=cutoff).delete()
        self.stdout.write(self.style.SUCCESS(f"Contatori rate limit eliminati: {deleted}."))
