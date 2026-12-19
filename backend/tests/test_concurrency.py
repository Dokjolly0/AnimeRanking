"""Test di concorrenza reali (PostgreSQL). Su SQLite vengono saltati.

In CI il job backend esegue l'intera suite con --ds=config.settings.test_postgres.
"""

from __future__ import annotations

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.db import close_old_connections, connection

from apps.accounts.models import User
from apps.accounts.services import (
    LastSuperAdminError,
    set_user_access,
)
from apps.catalog.services import create_manual_anime
from apps.library.models import IdempotencyKey, UserAnime
from apps.library.services import create_library_entry, increment_progress
from apps.ops.services import update_app_settings
from apps.rankings.collections import (
    CollectionVersionConflictError,
    add_collection_item,
    create_collection,
    reorder_collection,
)
from apps.rankings.models import Collection, CollectionItem
from apps.social.graph import GraphValidationError, send_friend_request
from apps.social.models import Friendship
from apps.social.services import (
    InviteInvalidError,
    create_invite,
    redeem_invite,
)

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(
        connection.vendor != "postgresql",
        reason="I test di concorrenza con lock di riga richiedono PostgreSQL reale.",
    ),
]

PASSWORD = "Str0ng-Passw0rd!2026"


def make_user(username: str, *, superuser: bool = False) -> User:
    UserModel = get_user_model()
    email = f"{username}@example.com"
    if superuser:
        user = UserModel.objects.create_superuser(username=username, email=email, password=PASSWORD)
    else:
        user = UserModel.objects.create_user(username=username, email=email, password=PASSWORD)
    EmailAddress.objects.update_or_create(
        user=user, email=email, defaults={"primary": True, "verified": True}
    )
    return user


def _run_concurrently(functions):
    barrier = threading.Barrier(len(functions))

    def wrap(fn):
        def runner():
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                return fn()
            finally:
                close_old_connections()

        return runner

    with ThreadPoolExecutor(max_workers=len(functions)) as executor:
        futures = [executor.submit(wrap(fn)) for fn in functions]
        results = []
        for future in futures:
            try:
                results.append(("ok", future.result(timeout=30)))
            except Exception as exc:  # noqa: BLE001 - raccogliamo l'esito per asserzioni
                results.append(("error", exc))
        return results


@pytest.fixture
def owner():
    return make_user("owner", superuser=True)


def test_parallel_progress_increments_with_distinct_keys(owner) -> None:
    viewer = make_user("viewer")
    anime = create_manual_anime(actor=owner, title_display="Concorrenza +1", episode_count=10)
    create_library_entry(viewer, anime.pk)
    user = User.objects.get(pk=viewer.pk)

    keys = [str(uuid.uuid4()), str(uuid.uuid4())]
    results = _run_concurrently(
        [lambda key=key: increment_progress(user, anime.pk, idempotency_key=key) for key in keys]
    )
    assert all(status == "ok" for status, _ in results), results
    snapshots = [value for _, value in results]
    assert {snapshot["progress"] for snapshot in snapshots} == {1, 2}

    entry = UserAnime.objects.get(user=user, anime=anime)
    assert entry.progress == 2
    assert entry.version == 3
    assert IdempotencyKey.objects.filter(user=user).count() == 2


def test_parallel_same_idempotency_key_counts_once(owner) -> None:
    viewer = make_user("viewer")
    anime = create_manual_anime(actor=owner, title_display="Concorrenza stessa chiave")
    create_library_entry(viewer, anime.pk)
    user = User.objects.get(pk=viewer.pk)
    key = str(uuid.uuid4())

    results = _run_concurrently(
        [
            lambda: increment_progress(user, anime.pk, idempotency_key=key),
            lambda: increment_progress(user, anime.pk, idempotency_key=key),
        ]
    )
    assert all(status == "ok" for status, _ in results), results
    first, second = (value for _, value in results)
    assert first == second
    assert first["progress"] == 1
    assert first["version"] == 2

    entry = UserAnime.objects.get(user=user, anime=anime)
    assert entry.progress == 1
    assert entry.version == 2
    assert IdempotencyKey.objects.filter(user=user, action_key=key).count() == 1


def test_two_super_admins_cannot_demote_each_other_concurrently() -> None:
    first = make_user("owner_a", superuser=True)
    second = make_user("owner_b", superuser=True)

    results = _run_concurrently(
        [
            lambda: set_user_access(first.pk, actor=second, is_superuser=False, is_staff=False),
            lambda: set_user_access(second.pk, actor=first, is_superuser=False, is_staff=False),
        ]
    )
    successes = [value for status, value in results if status == "ok"]
    errors = [value for status, value in results if status == "error"]
    assert len(successes) == 1, results
    assert len(errors) == 1, results
    assert isinstance(errors[0], LastSuperAdminError), errors[0]

    active_supers = User.objects.filter(is_superuser=True, is_active=True)
    assert active_supers.count() == 1


def test_concurrent_collection_reorder_rejects_stale_version(owner) -> None:
    viewer = make_user("viewer")
    first_anime = create_manual_anime(actor=owner, title_display="Ordine Primo")
    second_anime = create_manual_anime(actor=owner, title_display="Ordine Secondo")
    viewer = User.objects.get(pk=viewer.pk)

    collection = create_collection(viewer, name="Ordine concorrente", kind="MANUAL")
    collection = add_collection_item(
        viewer, collection.pk, version=collection.version, anime_id=first_anime.pk
    )
    collection = add_collection_item(
        viewer, collection.pk, version=collection.version, anime_id=second_anime.pk
    )
    base_version = collection.version

    results = _run_concurrently(
        [
            lambda: reorder_collection(
                viewer,
                collection.pk,
                version=base_version,
                anime_ids=[second_anime.pk, first_anime.pk],
            ),
            lambda: reorder_collection(
                viewer,
                collection.pk,
                version=base_version,
                anime_ids=[first_anime.pk, second_anime.pk],
            ),
        ]
    )
    successes = [value for status, value in results if status == "ok"]
    errors = [value for status, value in results if status == "error"]
    assert len(successes) == 1, results
    assert len(errors) == 1, results
    assert isinstance(errors[0], CollectionVersionConflictError), errors[0]
    assert errors[0].current_version == base_version + 1

    stored = Collection.objects.get(pk=collection.pk)
    assert stored.version == base_version + 1
    positions = list(
        CollectionItem.objects.filter(collection=stored)
        .order_by("position")
        .values_list("position", "anime_id")
    )
    assert [position for position, _ in positions] == [0, 1]
    assert [anime_id for _, anime_id in positions] == [
        item.anime_id for item in successes[0].items.order_by("position")
    ]


def test_opposite_friend_requests_concurrently_only_one_succeeds() -> None:
    alice = make_user("friend_a")
    bob = make_user("friend_b")
    results = _run_concurrently(
        [
            lambda: send_friend_request(User.objects.get(pk=alice.pk), "friend_b"),
            lambda: send_friend_request(User.objects.get(pk=bob.pk), "friend_a"),
        ]
    )
    successes = [value for status, value in results if status == "ok"]
    errors = [value for status, value in results if status == "error"]
    assert len(successes) == 1, results
    assert len(errors) == 1, results
    assert isinstance(errors[0], GraphValidationError), errors[0]
    friendships = list(Friendship.objects.all())
    assert len(friendships) == 1
    friendship = friendships[0]
    assert friendship.status == "PENDING"
    assert friendship.user_low_id < friendship.user_high_id
    assert friendship.requested_by_id in (friendship.user_low_id, friendship.user_high_id)


def test_same_invite_redeemed_concurrently_only_once(owner) -> None:
    update_app_settings(owner, registration_mode="INVITE_ONLY")
    invite, token = create_invite(owner)

    def redeem(username: str):
        return redeem_invite(
            token=token,
            username=username,
            email=f"{username}@example.com",
            password="Concurrency-Pass!2026",
            display_name=username,
        )

    results = _run_concurrently(
        [
            lambda: redeem("invite_one"),
            lambda: redeem("invite_two"),
        ]
    )
    successes = [value for status, value in results if status == "ok"]
    errors = [value for status, value in results if status == "error"]
    assert len(successes) == 1, results
    assert len(errors) == 1, results
    assert isinstance(errors[0], InviteInvalidError), errors[0]
    invite.refresh_from_db()
    assert invite.redeemed_by_id == successes[0].pk
    assert invite.redeemed_at is not None
    assert User.objects.filter(username__in=["invite_one", "invite_two"]).count() == 1


def test_score_conversion_is_independent_from_concurrency(owner) -> None:
    # Piccola verifica di sanitizzazione: Decimal non dipende dallo stato condiviso.
    viewer = make_user("viewer")
    anime = create_manual_anime(actor=owner, title_display="Voto concorrente")
    entry, _ = create_library_entry(viewer, anime.pk, score=Decimal("9.5"))
    assert entry.score_tenths == 95
