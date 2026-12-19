"""Elimina i job di importazione vecchi e i relativi dati di anteprima (v0.3)."""

from __future__ import annotations

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.library.models import ImportJob

DEFAULT_RETENTION_HOURS = 24


class Command(BaseCommand):
    help = "Elimina i job di importazione più vecchi della retention (default 24 ore)."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--retention-hours",
            type=int,
            default=DEFAULT_RETENTION_HOURS,
            help="Ore di conservazione dei job di importazione (minimo 1).",
        )

    def handle(self, *args, **options) -> None:
        hours = options["retention_hours"]
        if hours < 1:
            self.stderr.write(self.style.ERROR("La retention minima è di 1 ora."))
            return
        cutoff = timezone.now() - timedelta(hours=hours)
        deleted, _ = ImportJob.objects.filter(created_at__lt=cutoff).delete()
        self.stdout.write(
            self.style.SUCCESS(
                f"Job di importazione eliminati: {deleted} (più vecchi di {hours} ore)."
            )
        )
