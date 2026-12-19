"""Valutazioni secondarie per criterio (plan.md §8.2, v0.2).

- Ogni criterio e' facoltativo, stessa scala 1,0-10,0 salvata in decimi 10..100.
- La media dei soli criteri compilati e' calcolata dal backend e non sovrascrive
  il voto personale principale.
- I criteri non applicabili all'anime vengono rifiutati in scrittura e mostrati
  come non applicabili in lettura.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction

from apps.library.models import UserAnime
from apps.library.services import LibraryNotFoundError, score_to_tenths, tenths_to_score
from apps.ratings.models import RatingCriterion, Review, UserAnimeRating

ROMANCE_GENRE_SLUG = "romance"
ROMANCE_CRITERION_KEY = "romance_relationship"
CRITERION_REQUIRES_ROMANCE = {ROMANCE_CRITERION_KEY}
REVIEW_BODY_MAX = 10_000


class RatingsError(Exception):
    """Errore di dominio delle valutazioni secondarie."""


class RatingsValidationError(RatingsError):
    """Criterio o punteggio non valido, oppure criterio non applicabile."""


def criteria_queryset():
    return RatingCriterion.objects.filter(active=True).order_by("id")


def criterion_is_applicable(criterion: RatingCriterion, entry: UserAnime) -> bool:
    if criterion.key in CRITERION_REQUIRES_ROMANCE:
        has_romance = entry.anime.genres.filter(slug=ROMANCE_GENRE_SLUG).exists()
        if not has_romance:
            # In v0.2 un tag personale pertinente (es. "romance" o "romantico")
            # puo' rendere applicabile il criterio anche senza genere Romance.
            tags_manager = getattr(entry, "tags", None)
            if tags_manager is not None:
                tag_values = list(
                    tags_manager.values_list("personal_tag__normalized_name", flat=True)
                )
                has_romance = any(
                    "romance" in name or "romant" in name for name in tag_values if name
                )
        return has_romance
    return True


def _entry_for_update(user, anime_id: int, *, lock: bool = False) -> UserAnime:
    qs = UserAnime.objects.select_related("anime")
    if lock:
        qs = qs.select_for_update()
    entry = qs.filter(user=user, anime_id=anime_id).first()
    if entry is None:
        raise LibraryNotFoundError("Record personale non trovato.")
    return entry


def compute_average(ratings: list[UserAnimeRating]) -> float | None:
    if not ratings:
        return None
    total = sum(row.score_tenths for row in ratings)
    average = (Decimal(total) / Decimal(len(ratings)) / Decimal("10")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return float(average)


def serialize_secondary_ratings(user, anime_id: int) -> dict:
    entry = _entry_for_update(user, anime_id)
    criteria = list(criteria_queryset())
    rows = {
        row.criterion_id: row
        for row in UserAnimeRating.objects.filter(
            user_anime=entry, criterion__in=criteria
        ).order_by("criterion_id")
    }
    items: list[dict] = []
    compiled: list[UserAnimeRating] = []
    for criterion in criteria:
        row = rows.get(criterion.pk)
        applicable = criterion_is_applicable(criterion, entry)
        if row is not None:
            compiled.append(row)
        score = tenths_to_score(row.score_tenths) if row is not None else None
        items.append(
            {
                "criterion_key": criterion.key,
                "label": criterion.label,
                "applicable": applicable,
                "score": float(score) if score is not None else None,
            }
        )
    return {
        "anime_id": entry.anime_id,
        "items": items,
        "average_score": compute_average(compiled),
        "compiled_count": len(compiled),
    }


def _parse_score(value) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise RatingsValidationError("Punteggio non valido.")
    raw = str(value).strip().replace(",", ".")
    if not raw:
        return None
    try:
        score = Decimal(raw)
    except Exception as exc:  # InvalidOperation / ValueError
        raise RatingsValidationError("Punteggio non valido.") from exc
    if not score.is_finite():
        raise RatingsValidationError("Punteggio non valido.")
    try:
        return score_to_tenths(score)
    except Exception as exc:  # LibraryValidationError
        raise RatingsValidationError(str(exc)) from exc


@transaction.atomic
def set_secondary_ratings(
    user, anime_id: int, scores: dict[str, object]
) -> dict:
    """Applica aggiornamenti parziali per chiave: null/stringa vuota cancellano."""
    entry = _entry_for_update(user, anime_id, lock=True)
    criteria = {criterion.key: criterion for criterion in criteria_queryset()}
    if not isinstance(scores, dict):
        raise RatingsValidationError("Il campo scores deve essere un oggetto.")
    parsed: list[tuple[RatingCriterion, int | None]] = []
    for raw_key, raw_value in scores.items():
        key = str(raw_key).strip()
        criterion = criteria.get(key)
        if criterion is None:
            raise RatingsValidationError(f"Criterio sconosciuto o non attivo: {key}")
        tenths = _parse_score(raw_value)
        if tenths is not None and not criterion_is_applicable(criterion, entry):
            raise RatingsValidationError(
                f"Il criterio «{criterion.label}» non è applicabile a questo anime."
            )
        parsed.append((criterion, tenths))
    for criterion, tenths in parsed:
        if tenths is None:
            UserAnimeRating.objects.filter(user_anime=entry, criterion=criterion).delete()
        else:
            UserAnimeRating.objects.update_or_create(
                user_anime=entry,
                criterion=criterion,
                defaults={"score_tenths": tenths},
            )
    return serialize_secondary_ratings(user, anime_id)


# --- Recensioni (v0.2, plan.md §8.4) ---------------------------------------


class ReviewValidationError(RatingsError):
    """Testo o visibilità della recensione non validi."""


class ReviewNotFoundError(RatingsError):
    """Recensione assente per il record personale."""


def serialize_review(review: Review) -> dict:
    return {
        "body": review.body,
        "spoiler": review.spoiler,
        "visibility": review.visibility,
        "created_at": review.created_at.isoformat(),
        "updated_at": review.updated_at.isoformat(),
    }


def _clean_review_body(body: str) -> str:
    cleaned = (body or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not cleaned:
        raise ReviewValidationError("Il testo della recensione è obbligatorio.")
    if len(cleaned) > REVIEW_BODY_MAX:
        raise ReviewValidationError(
            f"La recensione è troppo lunga (massimo {REVIEW_BODY_MAX} caratteri)."
        )
    return cleaned


def get_review(user, anime_id: int) -> Review:
    entry = _entry_for_update(user, anime_id)
    review = Review.objects.filter(user_anime=entry).first()
    if review is None:
        raise ReviewNotFoundError("Recensione non trovata.")
    return review


@transaction.atomic
def set_review(
    user,
    anime_id: int,
    *,
    body: str,
    spoiler: bool = False,
    visibility: str = Review.Visibility.PRIVATE,
) -> Review:
    entry = _entry_for_update(user, anime_id, lock=True)
    cleaned = _clean_review_body(body)
    if visibility not in Review.Visibility.values:
        raise ReviewValidationError("Visibilità della recensione non valida.")
    review, _ = Review.objects.update_or_create(
        user_anime=entry,
        defaults={"body": cleaned, "spoiler": bool(spoiler), "visibility": visibility},
    )
    return review


@transaction.atomic
def delete_review(user, anime_id: int) -> None:
    entry = _entry_for_update(user, anime_id, lock=True)
    deleted, _ = Review.objects.filter(user_anime=entry).delete()
    if not deleted:
        raise ReviewNotFoundError("Recensione non trovata.")
