"""Collezioni personali v0.3: ranking manuali e filtri dinamici salvati."""

from __future__ import annotations

from decimal import Decimal

from django.db import transaction
from django.db.models import F, Max

from apps.catalog.models import Anime
from apps.library.models import UserAnime
from apps.rankings.models import Collection, CollectionItem
from apps.rankings.services import (
    RankingResult,
    RankingValidationError,
    get_community_ranking,
    get_criterion_ranking,
    get_difference_ranking,
    get_external_ranking,
    get_friends_ranking,
    get_hidden_gems_ranking,
    get_personal_ranking,
    normalize_genre_slugs,
)
from apps.ratings.models import RatingCriterion
from apps.tags.filters import (
    TagFilterError,
    parse_spoiler_tags,
    parse_tag_mode,
    validate_owned_tag_ids,
)

SUPPORTED_SOURCES = (
    "personal",
    "external",
    "criterion",
    "difference",
    "hidden-gems",
    "friends",
    "community",
)
ALLOWED_CONFIG_KEYS = {
    "schemaVersion",
    "source",
    "genres",
    "genreMode",
    "status",
    "favorite",
    "yearFrom",
    "yearTo",
    "format",
    "provider",
    "criterion",
    "tags",
    "tagMode",
    "spoilerTags",
    "differenceSign",
    "minExternalScore",
    "maxPopularity",
    "minVoteCount",
}


class CollectionError(Exception):
    """Errore di dominio delle collezioni."""


class CollectionValidationError(CollectionError):
    """Configurazione, nome o ordine della collezione non validi."""


class CollectionNotFoundError(CollectionError):
    """Collezione, elemento o anime non trovato per l'utente."""


class CollectionVersionConflictError(CollectionError):
    def __init__(self, current_version: int) -> None:
        super().__init__("Versione della collezione obsoleta.")
        self.current_version = current_version


def validate_filter_config(user, raw: object) -> dict:
    """Valida e normalizza la configurazione filtro versionata (schemaVersion=1)."""
    if not isinstance(raw, dict):
        raise CollectionValidationError("filterConfig deve essere un oggetto.")
    unknown = sorted(set(raw) - ALLOWED_CONFIG_KEYS)
    if unknown:
        raise CollectionValidationError(
            "Chiavi filterConfig non supportate: " + ", ".join(unknown)
        )
    if "schemaVersion" in raw and raw["schemaVersion"] not in (1, "1"):
        raise CollectionValidationError("schemaVersion di filterConfig non supportato.")
    source = str(raw.get("source", "personal")).strip().lower()
    if source not in SUPPORTED_SOURCES:
        raise CollectionValidationError(
            "source della collezione dinamica non supportato: " + source
        )
    raw_genres = raw.get("genres") or []
    if isinstance(raw_genres, str):
        raw_genres = [part.strip() for part in raw_genres.split(",") if part.strip()]
    if not isinstance(raw_genres, (list, tuple)):
        raise CollectionValidationError("genres deve essere una lista di slug.")
    try:
        genres = list(normalize_genre_slugs(tuple(str(item) for item in raw_genres)))
    except RankingValidationError as exc:
        raise CollectionValidationError(str(exc)) from exc
    try:
        genre_mode = str(raw.get("genreMode", "all")).strip().lower()
        if genre_mode not in ("all", "any"):
            raise CollectionValidationError("genreMode deve essere 'all' oppure 'any'.")
        status = raw.get("status")
        if status is not None and status not in UserAnime.Status.values:
            raise CollectionValidationError("Stato personale non valido.")
        anime_format = raw.get("format")
        if anime_format is not None and anime_format not in Anime.Format.values:
            raise CollectionValidationError("Formato non valido.")
        favorite = raw.get("favorite")
        if favorite is not None and not isinstance(favorite, bool):
            raise CollectionValidationError("favorite deve essere booleano o null.")
        year_from = raw.get("yearFrom")
        year_to = raw.get("yearTo")
        for label, value in (("yearFrom", year_from), ("yearTo", year_to)):
            if value is not None:
                if isinstance(value, bool) or not isinstance(value, int):
                    raise CollectionValidationError(f"{label} deve essere un intero.")
                if value < 1900 or value > 2100:
                    raise CollectionValidationError(f"{label} deve essere tra 1900 e 2100.")
        if year_from is not None and year_to is not None and year_from > year_to:
            raise CollectionValidationError("yearFrom non può essere maggiore di yearTo.")
        provider = raw.get("provider")
        if provider is not None:
            provider = str(provider).strip() or None
            if provider and len(provider) > 50:
                raise CollectionValidationError("provider troppo lungo (massimo 50).")
        criterion_key = None
        if source == "criterion":
            criterion_key = str(raw.get("criterion") or "").strip()
            if not criterion_key:
                raise CollectionValidationError(
                    "Una collezione con source=criterion richiede criterion."
                )
            if not RatingCriterion.objects.filter(key=criterion_key, active=True).exists():
                raise CollectionValidationError(
                    f"Criterio sconosciuto o non attivo: {criterion_key}"
                )
        elif raw.get("criterion"):
            raise CollectionValidationError("criterion è valido solo con source=criterion.")
        raw_difference_sign = str(raw.get("differenceSign") or "all").strip().lower()
        difference_sign = {"positive": "above", "negative": "below"}.get(
            raw_difference_sign, raw_difference_sign
        )
        if difference_sign not in ("all", "above", "below", "equal"):
            raise CollectionValidationError(
                "differenceSign deve essere all, above, below oppure equal."
            )
        if source != "difference" and difference_sign != "all":
            raise CollectionValidationError(
                "differenceSign è valido solo con source=difference."
            )
        hidden_keys_present = any(
            key in raw and raw[key] is not None
            for key in ("minExternalScore", "maxPopularity", "minVoteCount")
        )
        if source != "hidden-gems" and hidden_keys_present:
            raise CollectionValidationError(
                "minExternalScore, maxPopularity e minVoteCount sono validi solo "
                "con source=hidden-gems."
            )
        min_external_score = None
        max_popularity = None
        min_vote_count = None
        if source == "hidden-gems":
            raw_min_score = raw.get("minExternalScore")
            if raw_min_score is None:
                min_external_score = 8.0
            else:
                if isinstance(raw_min_score, bool) or not isinstance(raw_min_score, (int, float)):
                    raise CollectionValidationError("minExternalScore deve essere numerico.")
                min_external_score = float(raw_min_score)
                if min_external_score < 0 or min_external_score > 10:
                    raise CollectionValidationError("minExternalScore deve essere tra 0 e 10.")
            raw_max_pop = raw.get("maxPopularity")
            if raw_max_pop is None:
                max_popularity = 5000.0
            else:
                if isinstance(raw_max_pop, bool) or not isinstance(raw_max_pop, (int, float)):
                    raise CollectionValidationError("maxPopularity deve essere numerico.")
                max_popularity = float(raw_max_pop)
                if max_popularity <= 0 or max_popularity > 1_000_000_000:
                    raise CollectionValidationError("maxPopularity deve essere maggiore di zero.")
            raw_min_votes = raw.get("minVoteCount")
            if raw_min_votes is None:
                min_vote_count = 100
            else:
                if isinstance(raw_min_votes, bool) or not isinstance(raw_min_votes, int):
                    raise CollectionValidationError("minVoteCount deve essere un intero.")
                min_vote_count = raw_min_votes
                if min_vote_count < 0:
                    raise CollectionValidationError("minVoteCount non può essere negativo.")
        raw_tags = raw.get("tags") or []
        if not isinstance(raw_tags, (list, tuple)):
            raise CollectionValidationError("tags deve essere una lista di ID interi.")
        tag_ids: list[int] = []
        for item in raw_tags:
            if isinstance(item, bool) or not isinstance(item, int) or item < 1:
                raise CollectionValidationError("tags deve contenere ID interi positivi.")
            if item not in tag_ids:
                tag_ids.append(item)
        if len(tag_ids) > 20:
            raise CollectionValidationError("Troppi tag nel filtro (massimo 20).")
        validate_owned_tag_ids(user, tuple(tag_ids))
        tag_mode = parse_tag_mode(str(raw.get("tagMode", "all")))
        spoiler_tags = parse_spoiler_tags(str(raw.get("spoilerTags", "include")))
    except TagFilterError as exc:
        raise CollectionValidationError(str(exc)) from exc

    normalized: dict = {
        "schemaVersion": 1,
        "source": source,
        "genres": genres,
        "genreMode": genre_mode,
        "status": status or None,
        "favorite": favorite,
        "yearFrom": year_from,
        "yearTo": year_to,
        "format": anime_format or None,
        "provider": provider if source in ("external", "difference", "hidden-gems") else None,
        "criterion": criterion_key,
        "tags": tag_ids,
        "tagMode": tag_mode,
        "spoilerTags": spoiler_tags,
        "differenceSign": difference_sign if source == "difference" else None,
        "minExternalScore": min_external_score,
        "maxPopularity": max_popularity,
        "minVoteCount": min_vote_count,
    }
    return normalized


def serialize_collection(collection: Collection) -> dict:
    return {
        "id": collection.pk,
        "name": collection.name,
        "description": collection.description,
        "kind": collection.kind,
        "visibility": collection.visibility,
        "filter_config": collection.filter_config,
        "version": collection.version,
        "created_at": collection.created_at.isoformat(),
        "updated_at": collection.updated_at.isoformat(),
    }


def _clean_name(name: str) -> str:
    cleaned = (name or "").strip()
    if not cleaned:
        raise CollectionValidationError("Il nome della collezione è obbligatorio.")
    if len(cleaned) > 120:
        raise CollectionValidationError("Nome troppo lungo (massimo 120 caratteri).")
    return cleaned


def _clean_description(description: str | None) -> str:
    cleaned = (description or "").strip()
    if len(cleaned) > 5000:
        raise CollectionValidationError("Descrizione troppo lunga (massimo 5000 caratteri).")
    return cleaned


def list_collections(user) -> list[Collection]:
    return list(Collection.objects.filter(user=user).order_by("-updated_at", "-id"))


def get_collection(user, collection_id: int, *, lock: bool = False) -> Collection:
    qs = Collection.objects.select_for_update() if lock else Collection.objects
    collection = qs.filter(pk=collection_id, user=user).first()
    if collection is None:
        raise CollectionNotFoundError("Collezione non trovata.")
    return collection


def get_collection_items(collection: Collection) -> list[CollectionItem]:
    return list(
        CollectionItem.objects.filter(collection=collection)
        .select_related("anime")
        .prefetch_related("anime__genres")
        .order_by("position", "id")
    )


@transaction.atomic
def create_collection(
    user,
    *,
    name: str,
    description: str = "",
    kind: str,
    visibility: str = Collection.Visibility.PRIVATE,
    filter_config: object = None,
) -> Collection:
    clean_name = _clean_name(name)
    if kind not in Collection.Kind.values:
        raise CollectionValidationError("Tipo di collezione non valido.")
    if visibility not in Collection.Visibility.values:
        raise CollectionValidationError("Visibilità non valida.")
    if kind == Collection.Kind.DYNAMIC:
        if filter_config is None:
            raise CollectionValidationError(
                "Una collezione dinamica richiede filterConfig."
            )
        stored_config = validate_filter_config(user, filter_config)
    else:
        if filter_config is not None:
            raise CollectionValidationError(
                "Una collezione manuale non accetta filterConfig."
            )
        stored_config = None
    return Collection.objects.create(
        user=user,
        name=clean_name,
        description=_clean_description(description),
        kind=kind,
        visibility=visibility,
        filter_config=stored_config,
        version=1,
    )


@transaction.atomic
def update_collection(
    user,
    collection_id: int,
    *,
    version: int,
    name=...,
    description=...,
    visibility=...,
    filter_config=...,
) -> Collection:
    collection = get_collection(user, collection_id, lock=True)
    if collection.version != version:
        raise CollectionVersionConflictError(collection.version)
    if name is not ...:
        collection.name = _clean_name(name)
    if description is not ...:
        collection.description = _clean_description(description)
    if visibility is not ...:
        if visibility not in Collection.Visibility.values:
            raise CollectionValidationError("Visibilità non valida.")
        collection.visibility = visibility
    if filter_config is not ...:
        if collection.kind != Collection.Kind.DYNAMIC:
            raise CollectionValidationError(
                "Una collezione manuale non accetta filterConfig."
            )
        if filter_config is None:
            raise CollectionValidationError(
                "Una collezione dinamica richiede filterConfig."
            )
        collection.filter_config = validate_filter_config(user, filter_config)
    collection.version = F("version") + 1
    collection.save()
    collection.refresh_from_db(fields=["version", "updated_at"])
    return collection


@transaction.atomic
def delete_collection(user, collection_id: int) -> None:
    collection = get_collection(user, collection_id, lock=True)
    collection.delete()


@transaction.atomic
def add_collection_item(
    user, collection_id: int, *, version: int, anime_id: int
) -> Collection:
    collection = get_collection(user, collection_id, lock=True)
    if collection.kind != Collection.Kind.MANUAL:
        raise CollectionValidationError(
            "Solo le collezioni manuali accettano elementi espliciti."
        )
    if collection.version != version:
        raise CollectionVersionConflictError(collection.version)
    anime = Anime.objects.filter(pk=anime_id).first()
    if anime is None:
        raise CollectionNotFoundError("Anime non trovato.")
    if CollectionItem.objects.filter(collection=collection, anime=anime).exists():
        raise CollectionValidationError("L'anime è già presente nella collezione.")
    max_position = (
        CollectionItem.objects.filter(collection=collection).aggregate(m=Max("position"))["m"]
    )
    next_position = 0 if max_position is None else max_position + 1
    CollectionItem.objects.create(
        collection=collection, anime=anime, position=next_position
    )
    collection.version = F("version") + 1
    collection.save(update_fields=["version", "updated_at"])
    collection.refresh_from_db(fields=["version", "updated_at"])
    return collection


def _renumber(collection: Collection, ordered_ids: list[int]) -> None:
    # Sposta prima tutte le posizioni oltre il massimo per evitare collisioni
    # con il vincolo unique(collection, position) durante lo spostamento.
    existing = list(
        CollectionItem.objects.filter(collection=collection).order_by("position", "id")
    )
    if not existing:
        return
    offset = len(existing) + 1
    CollectionItem.objects.filter(collection=collection).update(
        position=F("position") + offset
    )
    by_id = {item.pk: item for item in existing}
    for index, item_id in enumerate(ordered_ids):
        item = by_id[item_id]
        item.position = index
        item.save(update_fields=["position"])


@transaction.atomic
def remove_collection_item(
    user, collection_id: int, anime_id: int, *, version: int
) -> Collection:
    collection = get_collection(user, collection_id, lock=True)
    if collection.kind != Collection.Kind.MANUAL:
        raise CollectionValidationError(
            "Solo le collezioni manuali accettano elementi espliciti."
        )
    if collection.version != version:
        raise CollectionVersionConflictError(collection.version)
    item = (
        CollectionItem.objects.select_for_update()
        .filter(collection=collection, anime_id=anime_id)
        .first()
    )
    if item is None:
        raise CollectionNotFoundError("Elemento della collezione non trovato.")
    item.delete()
    remaining_ids = list(
        CollectionItem.objects.filter(collection=collection)
        .order_by("position", "id")
        .values_list("pk", flat=True)
    )
    _renumber(collection, remaining_ids)
    collection.version = F("version") + 1
    collection.save(update_fields=["version", "updated_at"])
    collection.refresh_from_db(fields=["version", "updated_at"])
    return collection


@transaction.atomic
def reorder_collection(
    user, collection_id: int, *, version: int, anime_ids: list[int]
) -> Collection:
    collection = get_collection(user, collection_id, lock=True)
    if collection.kind != Collection.Kind.MANUAL:
        raise CollectionValidationError(
            "Solo le collezioni manuali si possono riordinare."
        )
    if collection.version != version:
        raise CollectionVersionConflictError(collection.version)
    items = list(
        CollectionItem.objects.select_for_update()
        .filter(collection=collection)
        .order_by("position", "id")
    )
    item_by_anime = {item.anime_id: item for item in items}
    if len(anime_ids) != len(set(anime_ids)):
        raise CollectionValidationError("animeIds contiene duplicati.")
    if set(anime_ids) != set(item_by_anime):
        raise CollectionValidationError(
            "animeIds deve essere una permutazione esatta degli elementi della collezione."
        )
    ordered_item_ids = [item_by_anime[anime_id].pk for anime_id in anime_ids]
    _renumber(collection, ordered_item_ids)
    collection.version = F("version") + 1
    collection.save(update_fields=["version", "updated_at"])
    collection.refresh_from_db(fields=["version", "updated_at"])
    return collection


def resolve_dynamic_collection(
    user, collection: Collection, *, limit: int = 20, after: dict | None = None
) -> tuple[RankingResult, RatingCriterion | None]:
    if collection.kind != Collection.Kind.DYNAMIC or not collection.filter_config:
        raise CollectionValidationError("La collezione non è dinamica.")
    config = validate_filter_config(user, collection.filter_config)
    source = config["source"]
    genre_mode = config["genreMode"]
    status = config["status"]
    favorite = config["favorite"]
    year_from = config["yearFrom"]
    year_to = config["yearTo"]
    anime_format = config["format"]
    provider = config["provider"]
    tag_ids = tuple(config["tags"])
    tag_mode = config["tagMode"]
    spoiler_tags = config["spoilerTags"]
    common = {
        "genres": tuple(config["genres"]),
        "genre_mode": genre_mode,
        "status": status,
        "favorite": favorite,
        "year_from": year_from,
        "year_to": year_to,
        "anime_format": anime_format,
        "tag_ids": tag_ids,
        "tag_mode": tag_mode,
        "spoiler_tags": spoiler_tags,
        "limit": limit,
        "after": after,
    }
    try:
        if source == "personal":
            return get_personal_ranking(user, **common), None
        if source == "external":
            return get_external_ranking(user, provider=provider, **common), None
        if source == "difference":
            return (
                get_difference_ranking(
                    user,
                    provider=provider,
                    difference_sign=config.get("differenceSign") or "all",
                    **common,
                ),
                None,
            )
        if source == "friends":
            return get_friends_ranking(user, **common), None
        if source == "community":
            return get_community_ranking(user, **common), None
        if source == "hidden-gems":
            return (
                get_hidden_gems_ranking(
                    user,
                    provider=provider,
                    min_external_score=Decimal(str(config.get("minExternalScore", 8.0))),
                    max_popularity=Decimal(str(config.get("maxPopularity", 5000.0))),
                    min_vote_count=int(config.get("minVoteCount", 100)),
                    **common,
                ),
                None,
            )
        criterion = RatingCriterion.objects.filter(
            key=config["criterion"], active=True
        ).first()
        if criterion is None:
            raise CollectionValidationError(
                f"Criterio sconosciuto o non attivo: {config['criterion']}"
            )
        return get_criterion_ranking(user, criterion, **common), criterion
    except RankingValidationError as exc:
        raise CollectionValidationError(str(exc)) from exc
