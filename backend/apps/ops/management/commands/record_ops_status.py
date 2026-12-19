"""Registra l'esito sintetico di backup/restore-check per la dashboard admin (v1.0)."""

from __future__ import annotations

from datetime import datetime

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.ops.models import OpsStatusEvent


class Command(BaseCommand):
    help = "Registra esito backup o restore-check (solo metadati, senza contenuti)."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--kind", required=True, choices=["backup", "restore-check"])
        parser.add_argument("--outcome", required=True, choices=["success", "failure"])
        parser.add_argument(
            "--note",
            default="",
            help="Nota breve senza segreti né contenuti personali (max 255).",
        )
        parser.add_argument(
            "--occurred-at",
            default="",
            help="Timestamp ISO 8601 opzionale (default: adesso).",
        )

    def handle(self, *args, **options) -> None:
        note = (options["note"] or "").strip()
        if len(note) > 255:
            raise CommandError("La nota è troppo lunga (massimo 255 caratteri).")
        kind = (
            OpsStatusEvent.Kind.BACKUP
            if options["kind"] == "backup"
            else OpsStatusEvent.Kind.RESTORE_CHECK
        )
        outcome = (
            OpsStatusEvent.Outcome.SUCCESS
            if options["outcome"] == "success"
            else OpsStatusEvent.Outcome.FAILURE
        )
        occurred_at = timezone.now()
        if options["occurred_at"]:
            parsed = parse_datetime(options["occurred_at"])
            if not isinstance(parsed, datetime):
                raise CommandError("--occurred-at deve essere un timestamp ISO 8601 valido.")
            if timezone.is_naive(parsed):
                parsed = timezone.make_aware(parsed, timezone.get_current_timezone())
            occurred_at = parsed
        event = OpsStatusEvent.objects.create(
            kind=kind, outcome=outcome, occurred_at=occurred_at, note=note
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Evento registrato: {event.get_kind_display()} - "
                f"{event.get_outcome_display()} ({event.occurred_at.isoformat()})."
            )
        )
