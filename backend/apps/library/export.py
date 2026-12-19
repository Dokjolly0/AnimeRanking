"""Export JSON versionato dei dati personali dell'utente (plan.md §19.1, v0.1)."""

from __future__ import annotations

from django.utils import timezone

from apps.library.models import UserAnime
from apps.library.services import tenths_to_score

EXPORT_SCHEMA_VERSION = 1


def build_user_export(user) -> dict:
    """Costruisce l'export completo dei soli dati dell'utente autenticato.

    Non include credenziali, token, sessioni, dati altrui o contenuti di
    catalogo non esportabili; i record sono ordinati in modo deterministico.
    """
    entries = (
        UserAnime.objects.filter(user=user)
        .select_related("anime")
        .prefetch_related("anime__external_refs")
        .order_by("created_at", "id")
    )

    exported_entries: list[dict] = []
    for entry in entries:
        anime = entry.anime
        score = tenths_to_score(entry.score_tenths)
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
                "createdAt": entry.created_at.isoformat(),
                "updatedAt": entry.updated_at.isoformat(),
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
    }
