from __future__ import annotations

import getpass
import os
import sys

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import User

PASSWORD_ENV = "BOOTSTRAP_ADMIN_PASSWORD"


class Command(BaseCommand):
    help = (
        "Crea il primo Super Admin (is_superuser=True) senza credenziali predefinite. "
        "La password si legge da BOOTSTRAP_ADMIN_PASSWORD o, in terminale interattivo, "
        "viene richiesta senza eco."
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--username",
            default=os.environ.get("BOOTSTRAP_ADMIN_USERNAME", ""),
            help="Username del proprietario (oppure BOOTSTRAP_ADMIN_USERNAME).",
        )
        parser.add_argument(
            "--email",
            default=os.environ.get("BOOTSTRAP_ADMIN_EMAIL", ""),
            help="Email del proprietario (oppure BOOTSTRAP_ADMIN_EMAIL).",
        )
        parser.add_argument(
            "--display-name",
            default="",
            help="Nome visualizzato; se omesso usa lo username.",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Crea un altro Super Admin anche se ne esiste già uno.",
        )

    def _read_password(self) -> str:
        password = os.environ.get(PASSWORD_ENV, "")
        if password:
            return password

        if not sys.stdin.isatty():
            raise CommandError(
                f"Nessuna password fornita. Imposta {PASSWORD_ENV} oppure esegui il comando "
                "in un terminale interattivo."
            )

        password = getpass.getpass("Password del Super Admin: ")
        confirmation = getpass.getpass("Conferma password: ")
        if password != confirmation:
            raise CommandError("Le password non coincidono.")
        return password

    def handle(self, *args, **options) -> None:
        username = (options["username"] or "").strip()
        email = (options["email"] or "").strip().lower()
        display_name = (options["display_name"] or "").strip() or username

        if not username:
            raise CommandError("Specifica --username (o BOOTSTRAP_ADMIN_USERNAME).")
        if not email:
            raise CommandError("Specifica --email (o BOOTSTRAP_ADMIN_EMAIL).")

        password = self._read_password()

        candidate = User(
            username=username,
            email=User.objects.normalize_email(email).lower(),
            display_name=display_name,
        )
        try:
            candidate.full_clean(exclude=["password"])
        except ValidationError as exc:
            raise CommandError("Dati non validi: " + "; ".join(exc.messages)) from exc
        try:
            validate_password(password, user=candidate)
        except ValidationError as exc:
            raise CommandError("Password non valida: " + " ".join(exc.messages)) from exc

        with transaction.atomic():
            if User.objects.filter(is_superuser=True).exists() and not options["force"]:
                raise CommandError(
                    "Esiste già un Super Admin. Usa --force solo se vuoi crearne un altro "
                    "consapevolmente."
                )
            superuser = User.objects.create_superuser(
                username=candidate.username,
                email=candidate.email,
                password=password,
                display_name=candidate.display_name,
                status=User.Status.ACTIVE,
            )
            # django-allauth richiede un indirizzo email verificato per abilitare MFA.
            from allauth.account.models import EmailAddress

            EmailAddress.objects.update_or_create(
                user=superuser,
                email=superuser.email,
                defaults={"primary": True, "verified": True},
            )
            from apps.ops.services import log_audit

            log_audit(
                actor=None,
                action="BOOTSTRAP_ADMIN_CREATED",
                target_type="user",
                target_id=superuser.pk,
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Super Admin creato: {superuser.username} (id={superuser.pk})."
            )
        )
