"""Voti visibili degli amici, confronto e aggregato community con consenso (v0.5)."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from django.contrib.auth import get_user_model
from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce

from apps.catalog.models import Anime
from apps.library.models import UserAnime
from apps.ops.services import get_app_settings
from apps.social import graph
from apps.social.models import Friendship, PrivacySetting, UserBlock

COMMUNITY_MIN_CONTRIBUTORS = 5
AFFINITY_MIN_COMMON = 5
COMMUNITY_FLAG_KEY = "community_enabled"
SHARED_RATING_VISIBILITIES = ("FRIENDS", "PUBLIC")


class CommunityError(graph.GraphError):
    """Errore di dominio della community."""


def community_feature_enabled() -> bool:
    settings_obj = get_app_settings()
    flags = settings_obj.feature_flags if isinstance(settings_obj.feature_flags, dict) else {}
    return flags.get(COMMUNITY_FLAG_KEY) is True


def visible_friend_ids(requester) -> set[int]:
    """Amici accettati, attivi, non bloccati e con voti condivisibili."""
    rows = (
        Friendship.objects.filter(
            Q(user_low=requester) | Q(user_high=requester),
            status=Friendship.Status.ACCEPTED,
        )
        .values_list("user_low_id", "user_high_id")
    )
    friend_ids: set[int] = set()
    for low_id, high_id in rows:
        other_id = high_id if low_id == requester.pk else low_id
        if other_id != requester.pk:
            friend_ids.add(other_id)
    if not friend_ids:
        return set()
    blocked_other = set(
        UserBlock.objects.filter(Q(blocker=requester) | Q(blocked=requester)).values_list(
            "blocker_id", "blocked_id"
        )
    )
    blocked_ids = set()
    for blocker_id, blocked_id in blocked_other:
        blocked_ids.add(blocker_id)
        blocked_ids.add(blocked_id)
    candidate_ids = friend_ids - blocked_ids
    if not candidate_ids:
        return set()
    return set(
        PrivacySetting.objects.filter(
            user_id__in=candidate_ids,
            user__is_active=True,
            ratings_visibility__in=SHARED_RATING_VISIBILITIES,
        ).values_list("user_id", flat=True)
    )


def get_friend_ratings_for_anime(requester, anime_id: int) -> list[dict]:
    if not Anime.objects.filter(pk=anime_id).exists():
        raise graph.GraphNotFoundError("Anime non trovato.")
    friend_ids = visible_friend_ids(requester)
    if not friend_ids:
        return []
    entries = (
        UserAnime.objects.filter(
            user_id__in=friend_ids, anime_id=anime_id, score_tenths__isnull=False
        )
        .select_related("user")
        .order_by("user__username")
    )
    items = []
    for entry in entries:
        items.append(
            {
                "username": entry.user.username,
                "display_name": entry.user.public_name,
                "avatar_url": entry.user.avatar_url or None,
                "score": float(Decimal(entry.score_tenths) / Decimal("10")),
            }
        )
    return items


def compare_users(requester, username: str) -> dict:
    User = get_user_model()
    clean = (username or "").strip()
    target = (
        User.objects.filter(username__iexact=clean, is_active=True)
        .select_related("privacy")
        .first()
        if clean
        else None
    )
    if target is None:
        raise graph.GraphNotFoundError("Confronto non disponibile.")
    if target.pk == requester.pk:
        raise graph.GraphValidationError("Non puoi confrontare i tuoi voti con te stesso.")
    if graph.is_blocked_between(requester.pk, target.pk):
        raise graph.GraphNotFoundError("Confronto non disponibile.")
    privacy = graph.get_privacy(target)
    if not graph.can_view(requester, target, privacy.profile_visibility) or not graph.can_view(
        requester, target, privacy.ratings_visibility
    ):
        raise graph.GraphNotFoundError("Confronto non disponibile.")

    my_entries = {
        entry.anime_id: entry
        for entry in UserAnime.objects.filter(
            user=requester, score_tenths__isnull=False
        ).select_related("anime")
    }
    their_entries = {
        entry.anime_id: entry
        for entry in UserAnime.objects.filter(
            user=target, score_tenths__isnull=False
        ).select_related("anime")
    }
    common_ids = sorted(set(my_entries) & set(their_entries))
    items: list[dict] = []
    differences: list[Decimal] = []
    for anime_id in common_ids:
        mine = my_entries[anime_id]
        theirs = their_entries[anime_id]
        my_score = Decimal(mine.score_tenths) / Decimal("10")
        their_score = Decimal(theirs.score_tenths) / Decimal("10")
        difference = (my_score - their_score).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        differences.append(abs(difference))
        items.append(
            {
                "anime_id": anime_id,
                "title": mine.anime.title_display,
                "title_original": mine.anime.title_original,
                "my_score": float(my_score),
                "their_score": float(their_score),
                "difference": float(difference),
            }
        )
    items.sort(
        key=lambda row: (row["title"].casefold(), row["anime_id"])
    )
    average_difference = None
    affinity = None
    if items:
        total_signed = sum(
            (Decimal(str(row["difference"])) for row in items), Decimal("0")
        )
        average_difference = float(
            (total_signed / Decimal(len(items))).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
        )
    if len(items) >= AFFINITY_MIN_COMMON:
        mae = sum(differences, Decimal("0")) / Decimal(len(differences))
        raw = Decimal("100") * (Decimal("1") - mae / Decimal("9"))
        affinity = float(
            max(Decimal("0"), min(Decimal("100"), raw)).quantize(
                Decimal("0.1"), rounding=ROUND_HALF_UP
            )
        )
    return {
        "username": target.username,
        "display_name": target.public_name,
        "common_count": len(items),
        "average_difference": average_difference,
        "affinity": affinity,
        "affinity_min_common": AFFINITY_MIN_COMMON,
        "items": items,
    }


def eligible_community_totals() -> dict[int, dict]:
    """Totali per anime dei soli voti con consenso aggregato esplicito e utenti attivi."""
    rows = (
        UserAnime.objects.filter(
            score_tenths__isnull=False,
            user__is_active=True,
            user__status="ACTIVE",
            user__privacy__aggregate_contribution=True,
        )
        .values("anime_id")
        .annotate(
            sum_tenths=Coalesce(Sum("score_tenths"), 0),
            contributor_count=Count("user_id", distinct=True),
        )
        .order_by()
    )
    return {
        row["anime_id"]: {
            "sum_tenths": int(row["sum_tenths"]),
            "contributor_count": int(row["contributor_count"]),
        }
        for row in rows
    }


def get_community_rating(anime_id: int) -> dict:
    if not Anime.objects.filter(pk=anime_id).exists():
        raise graph.GraphNotFoundError("Anime non trovato.")
    enabled = community_feature_enabled()
    payload = {
        "anime_id": anime_id,
        "enabled": enabled,
        "threshold": COMMUNITY_MIN_CONTRIBUTORS,
        "sufficient": False,
        "eligible_count": None,
        "average_score": None,
    }
    if not enabled:
        return payload
    totals = eligible_community_totals().get(anime_id)
    count = totals["contributor_count"] if totals else 0
    if count < COMMUNITY_MIN_CONTRIBUTORS:
        # Sotto soglia non si espongono né media né conteggio (anti-identificazione).
        return payload
    average = (
        Decimal(totals["sum_tenths"]) / Decimal(count) / Decimal("10")
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    payload.update(
        {
            "sufficient": True,
            "eligible_count": count,
            "average_score": float(average),
        }
    )
    return payload
