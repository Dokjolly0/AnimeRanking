from __future__ import annotations

from datetime import date

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import Anime, AnimeExternalRef, AnimeTitle, ExternalRating, Genre
from apps.catalog.normalization import normalize_title
from apps.catalog.providers.base import ProviderRating
from apps.catalog.rating_utils import normalize_external_score
from apps.ops.services import log_audit


class CatalogPermissionError(PermissionError):
    """L'attore non può creare o modificare record di catalogo manuale."""


class CatalogValidationError(ValueError):
    """Dati di catalogo non coerenti (titolo mancante, generi sconosciuti, date)."""


def can_add_manual_anime(actor: User | None) -> bool:
    if actor is None or not getattr(actor, "is_authenticated", False) or not actor.is_active:
        return False
    # Super Admin ha tutti i permessi; in futuro il permesso nativo può essere
    # concesso esplicitamente ad altri ruoli senza cambiare il service.
    return bool(actor.is_superuser or actor.has_perm("catalog.add_anime"))


@transaction.atomic
def create_manual_anime(
    *,
    actor: User,
    title_display: str,
    title_original: str = "",
    alternative_titles: list[str] | tuple[str, ...] = (),
    synopsis: str = "",
    cover_url: str = "",
    format: str = Anime.Format.UNKNOWN,
    release_status: str = Anime.ReleaseStatus.UNKNOWN,
    start_date: date | None = None,
    end_date: date | None = None,
    episode_count: int | None = None,
    duration_minutes: int | None = None,
    adult_content: bool = False,
    genre_slugs: list[str] | tuple[str, ...] = (),
) -> Anime:
    """Crea un record manuale di catalogo (form rapido UI o Django Admin).

    L'identità resta interna; i titoli ricercabili sono normalizzati in
    ``AnimeTitle``. Nessun dato viene scaricato da URL esterni.
    """
    if not can_add_manual_anime(actor):
        raise CatalogPermissionError("Permesso catalog.add_anime richiesto.")

    title_display = (title_display or "").strip()
    if not title_display:
        raise CatalogValidationError("Il titolo è obbligatorio.")
    if len(title_display) > 255:
        raise CatalogValidationError("Titolo troppo lungo (massimo 255 caratteri).")
    if start_date and end_date and end_date < start_date:
        raise CatalogValidationError("La data di fine non può precedere la data di inizio.")
    if episode_count is not None and episode_count < 1:
        raise CatalogValidationError("Il numero di episodi deve essere almeno 1.")
    if duration_minutes is not None and duration_minutes < 1:
        raise CatalogValidationError("La durata deve essere almeno 1 minuto.")
    if format not in Anime.Format.values:
        raise CatalogValidationError("Formato non valido.")
    if release_status not in Anime.ReleaseStatus.values:
        raise CatalogValidationError("Stato di pubblicazione non valido.")

    unique_slugs = [slug.strip() for slug in dict.fromkeys(genre_slugs) if slug and slug.strip()]
    genres = list(Genre.objects.filter(slug__in=unique_slugs))
    if len(genres) != len(unique_slugs):
        known = {genre.slug for genre in genres}
        unknown = [slug for slug in unique_slugs if slug not in known]
        raise CatalogValidationError("Generi sconosciuti: " + ", ".join(unknown))

    anime = Anime.objects.create(
        origin=Anime.Origin.MANUAL,
        title_display=title_display,
        title_original=(title_original or "").strip(),
        synopsis=(synopsis or "").strip(),
        cover_url=(cover_url or "").strip(),
        format=format,
        release_status=release_status,
        start_date=start_date,
        end_date=end_date,
        episode_count=episode_count,
        duration_minutes=duration_minutes,
        adult_content=bool(adult_content),
    )

    titles_to_create: list[AnimeTitle] = []

    def add_title(raw_title: str, kind: str) -> None:
        cleaned = (raw_title or "").strip()
        normalized = normalize_title(cleaned)
        if not cleaned or not normalized:
            return
        if any(t.kind == kind and t.normalized_title == normalized for t in titles_to_create):
            return
        titles_to_create.append(
            AnimeTitle(anime=anime, kind=kind, title=cleaned, normalized_title=normalized)
        )

    add_title(title_display, AnimeTitle.Kind.DISPLAY)
    add_title(title_original, AnimeTitle.Kind.ORIGINAL)
    for alternative in alternative_titles:
        add_title(alternative, AnimeTitle.Kind.SYNONYM)

    AnimeTitle.objects.bulk_create(titles_to_create)
    if genres:
        anime.genres.set(genres)
    log_audit(
        actor=actor,
        action="MANUAL_ANIME_CREATED",
        target_type="anime",
        target_id=anime.pk,
    )
    return anime


@transaction.atomic
def link_external_ref(
    *,
    anime: Anime,
    provider: str,
    external_id: str,
    source_url: str = "",
) -> AnimeExternalRef:
    """Crea/aggiorna un mapping curato anime interno ↔ provider esterno.

    Non fonde mai per solo titolo: un external_id già associato a un altro Anime
    produce ``CatalogValidationError``.
    """
    provider = (provider or "").strip()
    external_id = (external_id or "").strip()
    if not provider or not external_id:
        raise CatalogValidationError("provider ed external_id sono obbligatori.")
    existing = AnimeExternalRef.objects.filter(
        provider=provider, external_id=external_id
    ).first()
    if existing is not None and existing.anime_id != anime.pk:
        raise CatalogValidationError("external_id già associato a un altro anime.")
    if existing is not None:
        if source_url and existing.source_url != source_url:
            existing.source_url = source_url
            existing.save(update_fields=["source_url", "updated_at"])
        return existing
    return AnimeExternalRef.objects.create(
        anime=anime,
        provider=provider,
        external_id=external_id,
        source_url=(source_url or "").strip(),
    )


@transaction.atomic
def record_external_rating(
    ref: AnimeExternalRef,
    rating: ProviderRating,
    *,
    fetched_at=None,
) -> ExternalRating:
    """Salva l'ultimo snapshot di punteggio esterno per un mapping esistente."""
    normalized = rating.normalized_score
    if normalized is None:
        normalized = normalize_external_score(
            rating.raw_score, rating.raw_scale_min, rating.raw_scale_max
        )
    elif normalized < 0 or normalized > 10:
        raise CatalogValidationError("normalized_score deve essere tra 0 e 10.")
    when = rating.fetched_at or fetched_at or timezone.now()
    if fetched_at is not None and rating.fetched_at is None:
        when = fetched_at
    rating_row, _ = ExternalRating.objects.update_or_create(
        ref=ref,
        defaults={
            "raw_score": rating.raw_score,
            "raw_scale_min": rating.raw_scale_min,
            "raw_scale_max": rating.raw_scale_max,
            "normalized_score": normalized,
            "vote_count": rating.vote_count,
            "popularity": rating.popularity,
            "fetched_at": when,
            "expires_at": rating.expires_at,
        },
    )
    ref.fetched_at = when
    ref.expires_at = rating.expires_at
    ref.save(update_fields=["fetched_at", "expires_at", "updated_at"])
    return rating_row
