"""Profilo condiviso con sezioni filtrate dalla privacy (v0.4)."""

from __future__ import annotations

from django.contrib.auth import get_user_model

from apps.library.models import UserAnime
from apps.library.services import tenths_to_score
from apps.rankings.collections import (
    CollectionError,
    get_collection_items,
    resolve_dynamic_collection,
)
from apps.rankings.models import Collection
from apps.ratings.models import Review
from apps.social import graph
from apps.stats.services import get_personal_stats


def _public_stats(stats: dict) -> dict:
    most_watched = stats.get("most_watched_genre")
    comparison = stats.get("community_comparison", {})
    return {
        "counts": stats["counts"],
        "episodes_watched": stats["episodes_watched"],
        "estimated_minutes": stats["estimated_minutes"],
        "entries_without_duration": stats["entries_without_duration"],
        "average_score": (
            float(stats["average_score"]) if stats["average_score"] is not None else None
        ),
        "score_distribution": stats["score_distribution"],
        "qualified_genre_preferences": [
            {
                "genre": {
                    "slug": row["genre"].slug,
                    "display_name": row["genre"].display_name,
                },
                "rated_count": row["rated_count"],
                "average_score": float(row["average_score"]),
            }
            for row in stats.get("qualified_genre_preferences", [])
        ],
        "most_watched_genre": (
            {
                "genre": {
                    "slug": most_watched["genre"].slug,
                    "display_name": most_watched["genre"].display_name,
                },
                "completed_count": most_watched["completed_count"],
            }
            if most_watched is not None
            else None
        ),
        "community_comparison": {
            "compared_count": comparison.get("compared_count", 0),
            "above_count": comparison.get("above_count", 0),
            "below_count": comparison.get("below_count", 0),
            "equal_count": comparison.get("equal_count", 0),
            "average_difference": comparison.get("average_difference"),
        },
        "average_completion_days": stats.get("average_completion_days"),
        "completion_samples": stats.get("completion_samples", 0),
    }


def _build_collections(requester, target) -> list[dict]:
    results: list[dict] = []
    collections = Collection.objects.filter(user=target).order_by("-updated_at", "-id")
    for collection in collections:
        if not graph.can_view(requester, target, collection.visibility):
            continue
        items: list[dict] = []
        scope: str | None = None
        if collection.kind == Collection.Kind.MANUAL:
            for index, item in enumerate(get_collection_items(collection)):
                items.append(
                    {
                        "rank": index + 1,
                        "anime_id": item.anime_id,
                        "title": item.anime.title_display,
                        "personal_score": None,
                        "external_score": None,
                        "difference": None,
                        "external_provider": None,
                        "friends_score": None,
                        "community_score": None,
                    }
                )
        else:
            try:
                result, _criterion = resolve_dynamic_collection(target, collection, limit=20)
                scope = result.scope
                for row in result.items:
                    items.append(
                        {
                            "rank": row["rank"],
                            "anime_id": row["anime_id"],
                            "title": row["title"],
                            "personal_score": row.get("personal_score"),
                            "external_score": row.get("external_score"),
                            "difference": row.get("difference"),
                            "external_provider": row.get("external_provider"),
                            "friends_score": row.get("friends_score"),
                            "community_score": row.get("community_score"),
                        }
                    )
            except CollectionError:
                items = []
                scope = None
        results.append(
            {
                "id": collection.pk,
                "name": collection.name,
                "description": collection.description,
                "kind": collection.kind,
                "scope": scope,
                "items": items,
                "updated_at": collection.updated_at.isoformat(),
            }
        )
    return results


def build_profile(requester, username: str) -> dict:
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
        raise graph.GraphNotFoundError("Profilo non disponibile.")
    is_self = requester.pk == target.pk
    privacy = graph.get_privacy(target)
    if not is_self:
        if graph.is_blocked_between(requester.pk, target.pk):
            raise graph.GraphNotFoundError("Profilo non disponibile.")
        if not graph.can_view(requester, target, privacy.profile_visibility):
            raise graph.GraphNotFoundError("Profilo non disponibile.")

    if is_self:
        relation = "SELF"
        friendship_id = None
    else:
        friendship = graph.get_friendship_between(requester.pk, target.pk)
        if friendship is None:
            relation = "NONE"
            friendship_id = None
        elif friendship.status == "ACCEPTED":
            relation = "FRIENDS"
            friendship_id = friendship.pk
        elif friendship.requested_by_id == requester.pk:
            relation = "OUTGOING_REQUEST"
            friendship_id = friendship.pk
        else:
            relation = "INCOMING_REQUEST"
            friendship_id = friendship.pk

    ratings = None
    if graph.can_view(requester, target, privacy.ratings_visibility):
        entries = (
            UserAnime.objects.filter(user=target, score_tenths__isnull=False)
            .select_related("anime")
            .order_by("-score_tenths", "anime__title_display", "anime_id")
        )
        ratings = [
            {
                "anime_id": entry.anime_id,
                "title": entry.anime.title_display,
                "title_original": entry.anime.title_original,
                "score": float(tenths_to_score(entry.score_tenths)),
            }
            for entry in entries
        ]

    lists = None
    if graph.can_view(requester, target, privacy.lists_visibility):
        entries = (
            UserAnime.objects.filter(user=target)
            .exclude(status=UserAnime.Status.PLANNING)
            .select_related("anime")
            .order_by("-updated_at", "-id")
        )
        lists = [
            {
                "anime_id": entry.anime_id,
                "title": entry.anime.title_display,
                "title_original": entry.anime.title_original,
                "status": entry.status,
                "progress": entry.progress,
                "episode_count": entry.anime.episode_count,
                "started_on": entry.started_on.isoformat() if entry.started_on else None,
                "completed_on": entry.completed_on.isoformat() if entry.completed_on else None,
            }
            for entry in entries
        ]

    watchlist = None
    if graph.can_view(requester, target, privacy.watchlist_visibility):
        entries = (
            UserAnime.objects.filter(user=target, status=UserAnime.Status.PLANNING)
            .select_related("anime")
            .order_by("-updated_at", "-id")
        )
        watchlist = [
            {
                "anime_id": entry.anime_id,
                "title": entry.anime.title_display,
                "title_original": entry.anime.title_original,
                "priority": entry.priority,
                "updated_at": entry.updated_at.isoformat(),
            }
            for entry in entries
        ]

    stats = None
    if graph.can_view(requester, target, privacy.stats_visibility):
        stats = _public_stats(get_personal_stats(target))

    reviews = None
    if graph.can_view(requester, target, privacy.reviews_visibility):
        rows = (
            Review.objects.filter(user_anime__user=target, hidden_by_moderation=False)
            .select_related("user_anime__anime")
            .order_by("-updated_at", "-id")
        )
        reviews = []
        for review in rows:
            if not graph.can_view(requester, target, review.visibility):
                continue
            reviews.append(
                {
                    "id": review.pk,
                    "anime_id": review.user_anime.anime_id,
                    "title": review.user_anime.anime.title_display,
                    "body": review.body,
                    "spoiler": review.spoiler,
                    "updated_at": review.updated_at.isoformat(),
                }
            )

    collections = None
    if graph.can_view(requester, target, privacy.rankings_visibility):
        collections = _build_collections(requester, target)

    return {
        "username": target.username,
        "display_name": target.public_name,
        "avatar_url": target.avatar_url or None,
        "is_self": is_self,
        "relation": relation,
        "friendship_id": friendship_id,
        "ratings": ratings,
        "lists": lists,
        "watchlist": watchlist,
        "stats": stats,
        "reviews": reviews,
        "collections": collections,
    }
