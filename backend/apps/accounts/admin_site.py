"""AdminSite personalizzato: Django Admin protetto dallo stesso login + MFA.

Il form di login nativo di Django Admin non passa da tutte le protezioni di
django-allauth. Qui viene disabilitato/rediretto e l'accesso richiede sessione
autenticata e MFA attiva per l'utente staff.
"""

from __future__ import annotations

from urllib.parse import urlencode

from allauth.mfa.utils import is_mfa_enabled
from django.conf import settings
from django.contrib.admin import AdminSite
from django.http import HttpRequest, HttpResponseNotAllowed, HttpResponseRedirect
from django.urls import reverse


def is_admin_mfa_verified(request: HttpRequest) -> bool:
    """True solo per utenti staff attivi con MFA attiva.

    La verifica avviene a ogni richiesta admin: un account staff senza MFA
    (o un tentativo di aggirare il flusso con il login nativo) non passa.
    """
    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if not getattr(user, "is_active", False) or not getattr(user, "is_staff", False):
        return False
    return bool(is_mfa_enabled(user))


class AnimeRankAdminSite(AdminSite):
    site_header = "AnimeRank - Amministrazione"
    site_title = "AnimeRank Admin"
    index_title = "Amministrazione"
    index_template = "admin/animerank_index.html"

    def has_permission(self, request: HttpRequest) -> bool:
        return is_admin_mfa_verified(request)

    def index(self, request: HttpRequest, extra_context=None):
        context = dict(extra_context or {})
        if self.has_permission(request):
            from django.db import connection

            from apps.accounts.models import User
            from apps.catalog.models import Anime
            from apps.ops.models import AuditLog, OpsStatusEvent
            from apps.ops.services import get_app_settings

            db_status = "non disponibile"
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT 1")
                    if cursor.fetchone()[0] == 1:
                        db_status = "operativo"
            except Exception:  # pragma: no cover - difensivo
                db_status = "non disponibile"
            app_settings = get_app_settings()
            latest_backup = (
                OpsStatusEvent.objects.filter(kind=OpsStatusEvent.Kind.BACKUP).first()
            )
            latest_restore = (
                OpsStatusEvent.objects.filter(kind=OpsStatusEvent.Kind.RESTORE_CHECK).first()
            )
            context.update(
                {
                    "dashboard_stats": {
                        "active_users": User.objects.filter(is_active=True).count(),
                        "suspended_users": User.objects.filter(
                            status=User.Status.SUSPENDED
                        ).count(),
                        "catalog_titles": Anime.objects.count(),
                        "db_status": db_status,
                        "provider_name": app_settings.provider_name,
                        "registration_mode": app_settings.get_registration_mode_display(),
                        "community_enabled": bool(
                            isinstance(app_settings.feature_flags, dict)
                            and app_settings.feature_flags.get("community_enabled") is True
                        ),
                        "failed_audit_events": AuditLog.objects.filter(
                            outcome=AuditLog.Outcome.FAILURE
                        ).count(),
                        "latest_backup": latest_backup,
                        "latest_restore": latest_restore,
                    }
                }
            )
        return super().index(request, extra_context=context)

    def login(self, request: HttpRequest, extra_context=None):
        """Nessun form nativo: redirige al login dell'app; POST non ammesso."""
        if request.method not in ("GET", "HEAD"):
            return HttpResponseNotAllowed(["GET", "HEAD"])
        if self.has_permission(request):
            return HttpResponseRedirect(reverse("admin:index", current_app=self.name))
        login_url = f"{settings.APP_BASE_URL}/login"
        next_path = request.GET.get("next", "")
        if next_path:
            login_url = f"{login_url}?{urlencode({'next': next_path})}"
        return HttpResponseRedirect(login_url)


admin_site = AnimeRankAdminSite(name="admin")
