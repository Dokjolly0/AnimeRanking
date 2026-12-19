"""Tag personali privati (plan.md §10.1, v0.2)."""

from __future__ import annotations

import re

from django.db import IntegrityError, transaction

from apps.catalog.normalization import normalize_title
from apps.library.models import UserAnime
from apps.tags.models import PersonalTag, UserAnimeTag

TAG_NAME_MAX = 60


class TagsError(Exception):
    """Errore di dominio dei tag personali."""


class TagsValidationError(TagsError):
    """Nome, colore o insieme di tag non validi."""


class TagNotFoundError(TagsError):
    """Tag o record personale non trovato per l'utente."""


def _clean_name(name: str) -> tuple[str, str]:
    cleaned = (name or "").strip()
    if not cleaned:
        raise TagsValidationError("Il nome del tag è obbligatorio.")
    if len(cleaned) > TAG_NAME_MAX:
        raise TagsValidationError("Il nome del tag è troppo lungo (massimo 60 caratteri).")
    normalized = normalize_title(cleaned)
    if not normalized:
        raise TagsValidationError("Il nome del tag non è valido.")
    return cleaned, normalized


def _clean_color(color: str | None) -> str:
    cleaned = (color or "").strip()
    if not cleaned:
        return ""
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", cleaned):
        raise TagsValidationError("Il colore deve essere nel formato #RRGGBB.")
    return cleaned.upper()


def serialize_tag(tag: PersonalTag) -> dict:
    return {
        "id": tag.pk,
        "name": tag.name,
        "color": tag.color,
        "spoiler": tag.spoiler,
        "created_at": tag.created_at.isoformat(),
    }


def list_tags(user) -> list[PersonalTag]:
    return list(PersonalTag.objects.filter(user=user).order_by("normalized_name", "id"))


@transaction.atomic
def create_tag(user, *, name: str, color: str = "", spoiler: bool = False) -> PersonalTag:
    cleaned, normalized = _clean_name(name)
    color_value = _clean_color(color)
    if PersonalTag.objects.filter(user=user, normalized_name=normalized).exists():
        raise TagsValidationError("Esiste già un tag con questo nome.")
    try:
        return PersonalTag.objects.create(
            user=user,
            name=cleaned,
            normalized_name=normalized,
            color=color_value,
            spoiler=bool(spoiler),
        )
    except IntegrityError as exc:
        raise TagsValidationError("Esiste già un tag con questo nome.") from exc


@transaction.atomic
def update_tag(
    user,
    tag_id: int,
    *,
    name=...,
    color=...,
    spoiler=...,
) -> PersonalTag:
    tag = PersonalTag.objects.select_for_update().filter(pk=tag_id, user=user).first()
    if tag is None:
        raise TagNotFoundError("Tag non trovato.")
    if name is not ...:
        cleaned, normalized = _clean_name(name)
        duplicate = (
            PersonalTag.objects.filter(user=user, normalized_name=normalized)
            .exclude(pk=tag.pk)
            .exists()
        )
        if duplicate:
            raise TagsValidationError("Esiste già un tag con questo nome.")
        tag.name = cleaned
        tag.normalized_name = normalized
    if color is not ...:
        tag.color = _clean_color(color)
    if spoiler is not ...:
        tag.spoiler = bool(spoiler)
    tag.save(update_fields=["name", "normalized_name", "color", "spoiler"])
    return tag


@transaction.atomic
def delete_tag(user, tag_id: int) -> None:
    tag = PersonalTag.objects.select_for_update().filter(pk=tag_id, user=user).first()
    if tag is None:
        raise TagNotFoundError("Tag non trovato.")
    # Le righe di appartenenza cadono per CASCADE; gli anime e i record personali restano.
    tag.delete()


def _entry(user, anime_id: int, *, lock: bool = False) -> UserAnime:
    qs = UserAnime.objects.select_for_update() if lock else UserAnime.objects
    entry = qs.filter(user=user, anime_id=anime_id).first()
    if entry is None:
        raise TagNotFoundError("Record personale non trovato.")
    return entry


def get_entry_tags(user, anime_id: int) -> list[PersonalTag]:
    entry = _entry(user, anime_id)
    return list(
        PersonalTag.objects.filter(entries__user_anime=entry, user=user).order_by(
            "normalized_name", "id"
        )
    )


@transaction.atomic
def set_entry_tags(user, anime_id: int, tag_ids: list[int]) -> list[PersonalTag]:
    """Sostituisce l'insieme dei tag del record; solo tag dell'utente."""
    entry = _entry(user, anime_id, lock=True)
    unique_ids = list(dict.fromkeys(int(tag_id) for tag_id in tag_ids))
    tags = list(PersonalTag.objects.filter(user=user, pk__in=unique_ids))
    if len(tags) != len(unique_ids):
        raise TagNotFoundError("Uno o più tag non sono stati trovati.")
    UserAnimeTag.objects.filter(user_anime=entry).delete()
    UserAnimeTag.objects.bulk_create(
        [UserAnimeTag(user_anime=entry, personal_tag=tag) for tag in tags]
    )
    return sorted(tags, key=lambda tag: (tag.normalized_name, tag.pk))
