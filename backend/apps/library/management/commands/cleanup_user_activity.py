"""Pulizia degli eventi di attività oltre la retention configurabile (v0.3)."""

from __future__ import annotations

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.library.models import UserActivity

DEFAULT_RETENTION_DAYS = 730


class Command(BaseCommand):
    help = "Elimina gli eventi UserActivity più vecchi della retention (default 730 giorni)."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--retention-days",
            type=int,
            default=DEFAULT_RETENTION_DAYS,
            help="Giorni di conservazione degli eventi (minimo 30).",
        )

    def handle(self, *args, **options) -> None:
        days = options["retention_days"]
        if days < 30:
            self.stderr.write(self.style.ERROR("La retention minima è di 30 giorni."))
            return
        cutoff = timezone.now() - timedelta(days=days)
        deleted, _ = UserActivity.objects.filter(created_at__lt=cutoff).delete()
        self.stdout.write(
            self.style.SUCCESS(
                f"Eventi di attività eliminati: {deleted} (più vecchi di {days} giorni)."
            )
        )
