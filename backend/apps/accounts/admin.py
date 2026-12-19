from __future__ import annotations

from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest

from apps.accounts.admin_site import admin_site
from apps.accounts.models import User
from apps.accounts.services import revoke_all_sessions


class UserAdmin(DjangoUserAdmin):
    list_display = (
        "username",
        "email",
        "display_name",
        "status",
        "is_staff",
        "is_superuser",
        "is_active",
    )
    list_filter = ("status", "is_active", "is_staff", "is_superuser", "groups")
    search_fields = ("username", "email", "display_name")
    ordering = ("username",)
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        (
            "Dati personali",
            {"fields": ("display_name", "email", "avatar_url", "locale", "timezone")},
        ),
        (
            "Stato e permessi",
            {
                "fields": (
                    "status",
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        ("Date importanti", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "username",
                    "email",
                    "display_name",
                    "password1",
                    "password2",
                    "is_staff",
                    "is_superuser",
                    "is_active",
                ),
            },
        ),
    )

    def get_queryset(self, request: HttpRequest):
        queryset = super().get_queryset(request)
        if not request.user.is_superuser:
            # Un Admin gestisce solo utenti ordinari, mai staff o Super Admin.
            queryset = queryset.filter(is_staff=False, is_superuser=False)
        return queryset

    def get_readonly_fields(self, request: HttpRequest, obj: User | None = None):
        if request.user.is_superuser:
            return super().get_readonly_fields(request, obj)
        return (
            "username",
            "is_staff",
            "is_superuser",
            "groups",
            "user_permissions",
            "last_login",
            "date_joined",
        )

    def has_change_permission(self, request: HttpRequest, obj: User | None = None) -> bool:
        if (
            obj is not None
            and not request.user.is_superuser
            and (obj.is_staff or obj.is_superuser)
        ):
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request: HttpRequest, obj: User | None = None) -> bool:
        return bool(request.user.is_superuser and super().has_delete_permission(request, obj))

    def save_model(self, request: HttpRequest, obj: User, form, change: bool) -> None:
        before: User | None = None
        before_group_ids: set[int] = set()
        if change and obj.pk:
            before = User.objects.filter(pk=obj.pk).first()
            if before is not None:
                before_group_ids = set(before.groups.values_list("pk", flat=True))
                if (
                    before.is_superuser
                    and before.is_active
                    and (not obj.is_superuser or not obj.is_staff or not obj.is_active)
                    and not User.objects.filter(is_superuser=True, is_active=True)
                    .exclude(pk=obj.pk)
                    .exists()
                ):
                    raise PermissionDenied(
                        "Non puoi disattivare o retrocedere l'ultimo Super Admin attivo."
                    )

        super().save_model(request, obj, form, change)

        if before is not None:
            status_changed = False
            if before.is_active and not obj.is_active:
                obj.status = User.Status.SUSPENDED
                status_changed = True
            elif (
                not before.is_active
                and obj.is_active
                and obj.status == User.Status.SUSPENDED
            ):
                obj.status = User.Status.ACTIVE
                status_changed = True
            if status_changed:
                obj.save(update_fields=["status"])

            after_group_ids = set(obj.groups.values_list("pk", flat=True))
            access_changed = (
                before.is_active != obj.is_active
                or before.is_staff != obj.is_staff
                or before.is_superuser != obj.is_superuser
                or before_group_ids != after_group_ids
            )
            if access_changed:
                revoke_all_sessions(obj)

    def delete_model(self, request: HttpRequest, obj: User) -> None:
        if (
            obj.is_superuser
            and obj.is_active
            and not User.objects.filter(is_superuser=True, is_active=True)
            .exclude(pk=obj.pk)
            .exists()
        ):
            raise PermissionDenied("Non puoi eliminare l'ultimo Super Admin attivo.")
        revoke_all_sessions(obj)
        super().delete_model(request, obj)

    def delete_queryset(self, request: HttpRequest, queryset) -> None:
        ids = set(queryset.values_list("pk", flat=True))
        if ids:
            remaining = User.objects.filter(is_superuser=True, is_active=True).exclude(pk__in=ids)
            if not remaining.exists():
                raise PermissionDenied(
                    "Non puoi eliminare tutti i Super Admin attivi della piattaforma."
                )
        for user in queryset:
            revoke_all_sessions(user)
        super().delete_queryset(request, queryset)


admin_site.register(User, UserAdmin)
