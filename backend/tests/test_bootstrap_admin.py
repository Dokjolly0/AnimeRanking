from __future__ import annotations

import io
import sys

import pytest
from allauth.account.models import EmailAddress
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.accounts.models import User

pytestmark = pytest.mark.django_db

STRONG_PASSWORD = "Str0ng-Passw0rd!2026"


def _no_tty(monkeypatch) -> None:
    class NonInteractiveStdin:
        def isatty(self) -> bool:
            return False

    monkeypatch.setattr(sys, "stdin", NonInteractiveStdin())


def test_bootstrap_creates_first_superuser_without_default_credentials(monkeypatch) -> None:
    monkeypatch.setenv("BOOTSTRAP_ADMIN_PASSWORD", STRONG_PASSWORD)
    out = io.StringIO()

    call_command(
        "bootstrap_admin",
        "--username",
        "owner",
        "--email",
        "Owner@Example.com",
        stdout=out,
    )

    owner = User.objects.get(username="owner")
    assert owner.email == "owner@example.com"
    assert owner.display_name == "owner"
    assert owner.is_superuser is True
    assert owner.is_staff is True
    assert owner.is_active is True
    assert owner.status == User.Status.ACTIVE
    assert owner.check_password(STRONG_PASSWORD)
    assert "Super Admin creato" in out.getvalue()
    email_address = EmailAddress.objects.get(user=owner)
    assert email_address.email == "owner@example.com"
    assert email_address.primary is True
    assert email_address.verified is True


def test_bootstrap_refuses_second_superuser_without_force(monkeypatch) -> None:
    monkeypatch.setenv("BOOTSTRAP_ADMIN_PASSWORD", STRONG_PASSWORD)
    call_command("bootstrap_admin", "--username", "owner", "--email", "owner@example.com")

    with pytest.raises(CommandError, match="Esiste già un Super Admin"):
        call_command("bootstrap_admin", "--username", "other", "--email", "other@example.com")

    assert User.objects.filter(is_superuser=True).count() == 1


def test_bootstrap_force_creates_another_superuser(monkeypatch) -> None:
    monkeypatch.setenv("BOOTSTRAP_ADMIN_PASSWORD", STRONG_PASSWORD)
    call_command("bootstrap_admin", "--username", "owner", "--email", "owner@example.com")
    call_command(
        "bootstrap_admin",
        "--username",
        "second",
        "--email",
        "second@example.com",
        "--display-name",
        "Secondo Proprietario",
        "--force",
    )

    second = User.objects.get(username="second")
    assert second.is_superuser is True
    assert second.display_name == "Secondo Proprietario"
    assert User.objects.filter(is_superuser=True).count() == 2


def test_bootstrap_rejects_invalid_email(monkeypatch) -> None:
    monkeypatch.setenv("BOOTSTRAP_ADMIN_PASSWORD", STRONG_PASSWORD)
    with pytest.raises(CommandError, match="Dati non validi"):
        call_command("bootstrap_admin", "--username", "owner", "--email", "not-an-email")
    assert User.objects.count() == 0


def test_bootstrap_rejects_weak_password(monkeypatch) -> None:
    monkeypatch.setenv("BOOTSTRAP_ADMIN_PASSWORD", "12345678")
    with pytest.raises(CommandError, match="Password non valida"):
        call_command("bootstrap_admin", "--username", "owner", "--email", "owner@example.com")
    assert User.objects.count() == 0


def test_bootstrap_without_password_fails_non_interactively(monkeypatch) -> None:
    monkeypatch.delenv("BOOTSTRAP_ADMIN_PASSWORD", raising=False)
    _no_tty(monkeypatch)
    with pytest.raises(CommandError, match="Nessuna password fornita"):
        call_command("bootstrap_admin", "--username", "owner", "--email", "owner@example.com")
    assert User.objects.count() == 0


def test_bootstrap_interactive_prompt(monkeypatch) -> None:
    monkeypatch.delenv("BOOTSTRAP_ADMIN_PASSWORD", raising=False)

    class TtyStdin:
        def isatty(self) -> bool:
            return True

    monkeypatch.setattr(sys, "stdin", TtyStdin())
    responses = iter([STRONG_PASSWORD, STRONG_PASSWORD])
    monkeypatch.setattr("getpass.getpass", lambda _prompt="": next(responses))

    call_command("bootstrap_admin", "--username", "owner", "--email", "owner@example.com")
    assert User.objects.get(username="owner").check_password(STRONG_PASSWORD)
