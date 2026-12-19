"""Export JSON versionato dei dati personali dell'utente (plan.md §19.1, v0.1)."""

from __future__ import annotations

from django.core.exceptions import ObjectDoesNotExist
from django.utils import timezone

from apps.library.models import UserAnime
from apps.library.services import tenths_to_score
from apps.rankings.models import Collection
from apps.ratings.services import compute_average

EXPORT_SCHEMA_VERSION = 1


def build_user_export(user) -> dict:
    """Costruisce l'export completo dei soli dati dell'utente autenticato.

    Non include credenziali, token, sessioni, dati altrui o contenuti di
    catalogo non esportabili; i record sono ordinati in modo deterministico.
    """
    entries = (
        UserAnime.objects.filter(user=user)
        .select_related("anime")
        .prefetch_related(
            "anime__external_refs",
            "tags__personal_tag",
            "secondary_ratings__criterion",
            "review",
        )
        .order_by("created_at", "id")
    )

    exported_entries: list[dict] = []
    for entry in entries:
        anime = entry.anime
        score = tenths_to_score(entry.score_tenths)
        tags = [
            {
                "id": membership.personal_tag_id,
                "name": membership.personal_tag.name,
                "color": membership.personal_tag.color,
                "spoiler": membership.personal_tag.spoiler,
                "normalizedName": membership.personal_tag.normalized_name,
            }
            for membership in sorted(
                entry.tags.all(),
                key=lambda row: (row.personal_tag.normalized_name, row.personal_tag_id),
            )
        ]
        secondary_rows = list(entry.secondary_ratings.all())
        secondary_ratings = [
            {
                "criterionKey": row.criterion.key,
                "score": float(tenths_to_score(row.score_tenths)),
            }
            for row in sorted(secondary_rows, key=lambda row: row.criterion_id)
        ]
        try:
            review = entry.review
        except ObjectDoesNotExist:
            review = None
        exported_review = (
            {
                "body": review.body,
                "spoiler": review.spoiler,
                "visibility": review.visibility,
                "createdAt": review.created_at.isoformat(),
                "updatedAt": review.updated_at.isoformat(),
            }
            if review is not None
            else None
        )
        exported_entries.append(
            {
                "animeRef": {
                    "internalId": anime.pk,
                    "externalRefs": [
                        {
                            "provider": ref.provider,
                            "externalId": ref.external_id,
                            "sourceUrl": ref.source_url or None,
                        }
                        for ref in anime.external_refs.all()
                    ],
                },
                "title": anime.title_display,
                "titleOriginal": anime.title_original,
                "status": entry.status,
                "progress": entry.progress,
                "score": float(score) if score is not None else None,
                "startedOn": entry.started_on.isoformat() if entry.started_on else None,
                "completedOn": entry.completed_on.isoformat() if entry.completed_on else None,
                "favorite": entry.favorite,
                "priority": entry.priority,
                "privateNote": entry.private_note,
                "tags": tags,
                "secondaryRatings": secondary_ratings,
                "secondaryRatingsAverage": compute_average(secondary_rows),
                "review": exported_review,
                "createdAt": entry.created_at.isoformat(),
                "updatedAt": entry.updated_at.isoformat(),
            }
        )

    collections = (
        Collection.objects.filter(user=user)
        .prefetch_related("items__anime")
        .order_by("created_at", "id")
    )
    exported_collections: list[dict] = []
    for collection in collections:
        exported_collections.append(
            {
                "id": collection.pk,
                "name": collection.name,
                "description": collection.description,
                "kind": collection.kind,
                "visibility": collection.visibility,
                "filterConfig": collection.filter_config,
                "version": collection.version,
                "items": [
                    {
                        "position": item.position,
                        "animeRef": {"internalId": item.anime_id},
                        "title": item.anime.title_display,
                    }
                    for item in sorted(collection.items.all(), key=lambda row: row.position)
                ],
            }
        )

    return {
        "schemaVersion": EXPORT_SCHEMA_VERSION,
        "exportedAt": timezone.now().isoformat(),
        "user": {
            "id": user.pk,
            "username": user.username,
            "email": user.email,
            "displayName": user.public_name,
            "locale": user.locale,
            "timezone": user.timezone,
        },
        "entries": exported_entries,
        "collections": exported_collections,
    }
