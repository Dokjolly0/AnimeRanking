from __future__ import annotations

from django.contrib import admin

from apps.accounts.admin_site import admin_site
from apps.ratings.models import RatingCriterion


@admin.register(RatingCriterion, site=admin_site)
class RatingCriterionAdmin(admin.ModelAdmin):
    list_display = ("key", "label", "active")
    list_editable = ("label", "active")
    search_fields = ("key", "label")
    ordering = ("id",)
