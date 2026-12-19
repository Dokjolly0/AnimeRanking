from __future__ import annotations

from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest

from apps.accounts.admin_site import admin_site
from apps.ops.models import AppSetting, AuditLog, OpsStatusEvent
from apps.ops.services import update_app_settings


@admin.register(AppSetting, site=admin_site)
class AppSettingAdmin(admin.ModelAdmin):
    list_display = ("registration_mode", "provider_name", "updated_at", "updated_by")
    readonly_fields = ("updated_at", "updated_by")
    fields = ("registration_mode", "provider_name", "feature_flags", "updated_at", "updated_by")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj=None) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj=None) -> bool:
        return bool(request.user.is_superuser and super().has_change_permission(request, obj))

    def save_model(self, request: HttpRequest, obj: AppSetting, form, change: bool) -> None:
        if not request.user.is_superuser:
            raise PermissionDenied("Solo un Super Admin può modificare la configurazione.")
        update_app_settings(
            request.user,
            registration_mode=form.cleaned_data["registration_mode"],
            provider_name=form.cleaned_data["provider_name"],
            feature_flags=form.cleaned_data["feature_flags"],
        )


@admin.register(AuditLog, site=admin_site)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor", "action", "target_type", "target_id", "outcome")
    list_filter = ("outcome", "action")
    search_fields = ("action", "target_type", "target_id", "request_id")
    readonly_fields = (
        "actor",
        "action",
        "target_type",
        "target_id",
        "outcome",
        "request_id",
        "created_at",
    )

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj=None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj=None) -> bool:
        return False

    def has_view_permission(self, request: HttpRequest, obj=None) -> bool:
        return bool(request.user.is_superuser and super().has_view_permission(request, obj))


@admin.register(OpsStatusEvent, site=admin_site)
class OpsStatusEventAdmin(admin.ModelAdmin):
    list_display = ("kind", "outcome", "occurred_at", "note")
    list_filter = ("kind", "outcome")
    readonly_fields = ("kind", "outcome", "occurred_at", "note", "created_at")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj=None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj=None) -> bool:
        return False

    def has_view_permission(self, request: HttpRequest, obj=None) -> bool:
        return bool(request.user.is_superuser and super().has_view_permission(request, obj))
