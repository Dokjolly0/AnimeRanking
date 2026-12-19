"""Filtri condivisi per tag personali (libreria e ranking, v0.2)."""

from __future__ import annotations

from apps.tags.models import PersonalTag

SPOILER_TAG_MODES = ("include", "exclude", "only")
TAG_MODES = ("all", "any")


class TagFilterError(ValueError):
    """Parametri di filtro tag non validi."""


def parse_tag_ids(raw: str | None) -> tuple[int, ...]:
    if raw is None:
        return ()
    cleaned = raw.strip()
    if not cleaned:
        return ()
    parts = [part.strip() for part in cleaned.split(",")]
    if len(parts) > 20:
        raise TagFilterError("Troppi tag nel filtro (massimo 20).")
    ids: list[int] = []
    for part in parts:
        if not part:
            raise TagFilterError("Elenco tag non valido.")
        try:
            value = int(part)
        except ValueError as exc:
            raise TagFilterError("Gli ID dei tag devono essere interi.") from exc
        if value < 1:
            raise TagFilterError("Gli ID dei tag devono essere positivi.")
        if value not in ids:
            ids.append(value)
    return tuple(ids)


def parse_tag_mode(value: str | None) -> str:
    mode = (value or "all").strip().lower()
    if mode not in TAG_MODES:
        raise TagFilterError("tagMode deve essere 'all' oppure 'any'.")
    return mode


def parse_spoiler_tags(value: str | None) -> str:
    mode = (value or "include").strip().lower()
    if mode not in SPOILER_TAG_MODES:
        raise TagFilterError("spoilerTags deve essere 'include', 'exclude' oppure 'only'.")
    return mode


def validate_owned_tag_ids(user, tag_ids: tuple[int, ...]) -> None:
    if not tag_ids:
        return
    known = set(
        PersonalTag.objects.filter(user=user, pk__in=tag_ids).values_list("pk", flat=True)
    )
    missing = [tag_id for tag_id in tag_ids if tag_id not in known]
    if missing:
        raise TagFilterError("Tag personali sconosciuti: " + ", ".join(map(str, missing)))


def apply_entry_tag_filters(
    queryset,
    *,
    tag_ids: tuple[int, ...],
    tag_mode: str,
    spoiler_tags: str,
):
    """Filtra un queryset di ``UserAnime`` per tag personali e spoiler."""
    if tag_ids:
        if tag_mode == "all":
            for tag_id in tag_ids:
                queryset = queryset.filter(tags__personal_tag_id=tag_id)
        else:
            queryset = queryset.filter(tags__personal_tag_id__in=tag_ids)
    if spoiler_tags == "exclude":
        queryset = queryset.exclude(tags__personal_tag__spoiler=True)
    elif spoiler_tags == "only":
        queryset = queryset.filter(tags__personal_tag__spoiler=True)
    if tag_ids or spoiler_tags != "include":
        queryset = queryset.distinct()
    return queryset
