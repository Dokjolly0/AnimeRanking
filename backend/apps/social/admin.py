from __future__ import annotations

from django.contrib import admin, messages
from django.http import HttpRequest

from apps.accounts.admin_site import admin_site
from apps.social.models import ContentReport, Invite
from apps.social.reports import ReportError, moderate_report
from apps.social.services import SocialError, revoke_invite


@admin.register(Invite, site=admin_site)
class InviteAdmin(admin.ModelAdmin):
    list_display = ("id", "status", "email_binding", "created_by", "expires_at", "redeemed_by")
    list_filter = ("created_at",)
    search_fields = ("email_binding", "created_by__username", "redeemed_by__username")
    readonly_fields = (
        "created_by",
        "email_binding",
        "expires_at",
        "redeemed_by",
        "redeemed_at",
        "revoked_at",
        "created_at",
    )
    exclude = ("token_hash",)
    actions = ["revoke_invites"]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj=None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj=None) -> bool:
        return False

    @admin.action(description="Revoca gli inviti selezionati non riscattati")
    def revoke_invites(self, request: HttpRequest, queryset):
        revoked = 0
        for invite in queryset:
            try:
                revoke_invite(request.user, invite.pk)
                revoked += 1
            except SocialError as exc:
                self.message_user(request, str(exc), level=messages.WARNING)
        self.message_user(request, f"Inviti revocati: {revoked}.", level=messages.SUCCESS)


@admin.register(ContentReport, site=admin_site)
class ContentReportAdmin(admin.ModelAdmin):
    list_display = ("id", "status", "target_type", "target_id", "reporter", "created_at")
    list_filter = ("status", "target_type", "created_at")
    search_fields = ("reason", "reporter__username")
    readonly_fields = (
        "reporter",
        "target_type",
        "target_id",
        "reason",
        "status",
        "moderator",
        "created_at",
        "updated_at",
        "resolved_at",
    )
    actions = ["dismiss_reports", "take_action_reports"]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj=None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj=None) -> bool:
        return False

    def has_view_permission(self, request: HttpRequest, obj=None) -> bool:
        return bool(
            request.user.is_active
            and request.user.is_staff
            and request.user.has_perm("social.view_contentreport")
        )

    def _moderate(self, request: HttpRequest, queryset, action: str, label: str):
        done = 0
        for report in queryset:
            try:
                moderate_report(request.user, report.pk, action=action)
                done += 1
            except ReportError as exc:
                self.message_user(request, str(exc), level=messages.WARNING)
        self.message_user(request, f"{label}: {done}.", level=messages.SUCCESS)

    @admin.action(description="Respingi le segnalazioni selezionate")
    def dismiss_reports(self, request: HttpRequest, queryset):
        self._moderate(request, queryset, "dismiss", "Segnalazioni respinte")

    @admin.action(description="Nascondi i contenuti segnalati e registra azione")
    def take_action_reports(self, request: HttpRequest, queryset):
        self._moderate(request, queryset, "action_taken", "Azioni registrate")
