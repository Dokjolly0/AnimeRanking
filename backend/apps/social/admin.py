from __future__ import annotations

from django.contrib import admin, messages
from django.http import HttpRequest

from apps.accounts.admin_site import admin_site
from apps.social.models import Invite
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
