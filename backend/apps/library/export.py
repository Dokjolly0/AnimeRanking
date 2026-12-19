"""Export JSON versionato dei dati personali dell'utente (plan.md §19.1, v0.1)."""

from __future__ import annotations

import csv
import io

from django.core.exceptions import ObjectDoesNotExist
from django.utils import timezone

from apps.library.models import UserAnime
from apps.library.services import tenths_to_score
from apps.rankings.models import Collection
from apps.ratings.services import compute_average

EXPORT_SCHEMA_VERSION = 1
CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
CSV_HEADERS = [
    "animeId",
    "title",
    "titleOriginal",
    "format",
    "year",
    "status",
    "progress",
    "score",
    "startedOn",
    "completedOn",
    "favorite",
    "priority",
    "privateNote",
    "tags",
    "secondaryRatings",
    "reviewSpoiler",
    "reviewVisibility",
    "reviewBody",
    "externalProvider",
    "externalId",
]


def neutralize_csv_value(value: object) -> str:
    """Neutralizza formule spreadsheet in campi testuali non fidati (plan.md §19.1)."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in CSV_FORMULA_PREFIXES:
        return "'" + text
    return text


def build_user_export_csv(user) -> str:
    """Export CSV UTF-8 leggibile con quoting corretto e neutralizzazione formule."""
    payload = build_user_export(user)
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
    writer.writerow(CSV_HEADERS)
    for entry in payload["entries"]:
        anime_ref = entry["animeRef"]
        external_refs = anime_ref.get("externalRefs") or []
        first_ref = external_refs[0] if external_refs else {}
        tags_text = ";".join(tag["name"] for tag in entry.get("tags", []))
        secondary_text = ";".join(
            f"{row['criterionKey']}={row['score']}" for row in entry.get("secondaryRatings", [])
        )
        review = entry.get("review") or {}
        writer.writerow(
            [
                anime_ref.get("internalId", ""),
                neutralize_csv_value(entry.get("title", "")),
                neutralize_csv_value(entry.get("titleOriginal", "")),
                neutralize_csv_value(entry.get("format") or ""),
                entry.get("year") if entry.get("year") is not None else "",
                entry.get("status", ""),
                entry.get("progress", 0),
                entry.get("score") if entry.get("score") is not None else "",
                entry.get("startedOn") or "",
                entry.get("completedOn") or "",
                "true" if entry.get("favorite") else "false",
                entry.get("priority", ""),
                neutralize_csv_value(entry.get("privateNote", "")),
                neutralize_csv_value(tags_text),
                neutralize_csv_value(secondary_text),
                "true" if review.get("spoiler") else "false" if review else "",
                review.get("visibility", "") if review else "",
                neutralize_csv_value(review.get("body", "")) if review else "",
                neutralize_csv_value(first_ref.get("provider", "")),
                neutralize_csv_value(first_ref.get("externalId", "")),
            ]
        )
    return buffer.getvalue()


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
            "cycles",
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
                "format": anime.format,
                "year": anime.start_date.year if anime.start_date else None,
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
                "watchCycles": [
                    {
                        "cycleNumber": cycle.cycle_number,
                        "progress": cycle.progress,
                        "startedOn": cycle.started_on.isoformat() if cycle.started_on else None,
                        "completedOn": (
                            cycle.completed_on.isoformat() if cycle.completed_on else None
                        ),
                    }
                    for cycle in sorted(
                        entry.cycles.all(), key=lambda row: row.cycle_number
                    )
                ],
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
