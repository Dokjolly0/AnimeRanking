from __future__ import annotations

from django.contrib import admin

from apps.accounts.admin_site import admin_site
from apps.catalog.models import Anime, AnimeTitle, Genre


class AnimeTitleInline(admin.TabularInline):
    model = AnimeTitle
    extra = 0
    readonly_fields = ("normalized_title",)
    can_delete = True


@admin.register(Anime, site=admin_site)
class AnimeAdmin(admin.ModelAdmin):
    list_display = (
        "title_display",
        "origin",
        "format",
        "release_status",
        "start_date",
        "episode_count",
    )
    list_filter = ("origin", "format", "release_status")
    search_fields = ("title_display", "title_original", "titles__normalized_title")
    filter_horizontal = ("genres",)
    inlines = [AnimeTitleInline]
    readonly_fields = ("created_at", "updated_at")
    fieldsets = (
        ("Titoli", {"fields": ("title_display", "title_original", "origin")}),
        (
            "Metadati",
            {
                "fields": (
                    "synopsis",
                    "cover_url",
                    "format",
                    "release_status",
                    "start_date",
                    "end_date",
                    "episode_count",
                    "duration_minutes",
                    "adult_content",
                    "genres",
                )
            },
        ),
        ("Date tecniche", {"fields": ("created_at", "updated_at")}),
    )


@admin.register(Genre, site=admin_site)
class GenreAdmin(admin.ModelAdmin):
    list_display = ("slug", "display_name")
    search_fields = ("slug", "display_name")
