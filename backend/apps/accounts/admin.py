from __future__ import annotations

from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from apps.accounts.admin_site import admin_site
from apps.accounts.models import User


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


admin_site.register(User, UserAdmin)
