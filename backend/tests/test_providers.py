from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.test import Client, override_settings

from apps.catalog.models import AnimeExternalRef, AnimeTitle, ExternalRating
from apps.catalog.providers import (
    FakeProvider,
    ManualCatalogProvider,
    ProviderNotConfigured,
    ProviderRating,
    RankingFilters,
    SearchQuery,
    available_provider_names,
    get_provider,
)
from apps.catalog.providers.base import AnimeProvider
from apps.catalog.providers.fake import default_fixtures
from apps.catalog.rating_utils import RatingConversionError, normalize_external_score
from apps.catalog.services import (
    CatalogValidationError,
    create_manual_anime,
    link_external_ref,
    record_external_rating,
)

pytestmark = pytest.mark.django_db

PASSWORD = "Str0ng-Passw0rd!2026"
HEADLESS = "/api/v1/auth/browser/v1"
FIXED_TIME = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)


def make_user(username: str, *, superuser: bool = False):
    User = get_user_model()
    email = f"{username}@example.com"
    if superuser:
        user = User.objects.create_superuser(username=username, email=email, password=PASSWORD)
    else:
        user = User.objects.create_user(username=username, email=email, password=PASSWORD)
    EmailAddress.objects.update_or_create(
        user=user, email=email, defaults={"primary": True, "verified": True}
    )
    return user


def logged_client(username: str) -> Client:
    client = Client(enforce_csrf_checks=True)
    response = client.post(
        f"{HEADLESS}/auth/login",
        data=json.dumps({"username": username, "password": PASSWORD}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=client.get("/api/v1/auth/csrf").json()["csrfToken"],
    )
    assert response.status_code == 200, response.content
    return client


def test_normalize_external_score_respects_scale_and_handles_missing() -> None:
    assert normalize_external_score(Decimal("87"), Decimal("0"), Decimal("100")) == Decimal(
        "8.70"
    )
    assert normalize_external_score(Decimal("4.5"), Decimal("0"), Decimal("5")) == Decimal(
        "9.00"
    )
    assert normalize_external_score(Decimal("8.2"), 0, 10) == Decimal("8.20")
    assert normalize_external_score(None, 0, 10) is None
    assert normalize_external_score(8.0, None, 10) is None
    assert normalize_external_score(0, 0, 10) == Decimal("0.00")

    with pytest.raises(RatingConversionError, match="scala"):
        normalize_external_score(5, 10, 10)
    with pytest.raises(RatingConversionError, match="fuori dalla scala"):
        normalize_external_score(101, 0, 100)


def test_fake_provider_is_deterministic_and_declares_capabilities() -> None:
    provider = FakeProvider()
    assert isinstance(provider, AnimeProvider)
    assert provider.capabilities.search is True
    assert provider.capabilities.external_ratings is True
    assert provider.capabilities.cache_allowed is False

    page = provider.search(SearchQuery(query="fixture", limit=10))
    assert [item.external_id for item in page.items] == ["fake-romance-1", "fake-drama-1"]
    assert page == provider.search(SearchQuery(query="fixture", limit=10))

    romance = provider.get_anime("fake-romance-1")
    assert romance is not None
    assert romance.external_id == "fake-romance-1"
    assert romance.genres == ["romance", "comedy"]
    assert romance.rating is not None
    assert romance.rating.normalized_score == Decimal("8.70")
    assert provider.get_anime("missing") is None

    ranking = provider.get_ranking(RankingFilters(genres=("romance",), limit=10))
    assert ranking is not None
    assert ranking.scope == "fake-fixtures"
    assert ranking.total == 2
    assert [item.external_id for item in ranking.items] == ["fake-drama-1", "fake-romance-1"]

    # Fixture personalizzate per test.
    fixtures = default_fixtures()
    custom = FakeProvider({"custom": fixtures["fake-romance-1"]})
    assert [item.external_id for item in custom.search(SearchQuery(query="fixture")).items] == [
        "fake-romance-1"
    ]
    assert custom.get_anime("fake-drama-1") is None


def test_manual_catalog_provider_maps_local_records_without_external_scores() -> None:
    owner = make_user("owner", superuser=True)
    anime = create_manual_anime(
        actor=owner,
        title_display="Anime Locale",
        title_original="Locale Originale",
        genre_slugs=["romance", "comedy"],
        episode_count=12,
    )
    provider = ManualCatalogProvider()
    assert isinstance(provider, AnimeProvider)
    assert provider.capabilities.external_ratings is False

    page = provider.search(SearchQuery(query="locale"))
    assert len(page.items) == 1
    item = page.items[0]
    assert item.provider == "manual"
    assert item.external_id == f"manual-{anime.pk}"
    assert item.title_display == "Anime Locale"
    assert item.genres == ["comedy", "romance"]
    assert item.rating is None

    assert provider.get_anime(f"manual-{anime.pk}") is not None
    assert provider.get_anime("manual-not-a-number") is None
    assert provider.get_anime("other-1") is None
    assert provider.get_ranking(RankingFilters()) is None


def test_provider_registry_honours_setting_and_rejects_unknown_or_fake_in_prod(settings) -> None:
    assert "manual" in available_provider_names()
    assert "fake" in available_provider_names()
    settings.CATALOG_PROVIDER = "manual"
    assert isinstance(get_provider(), ManualCatalogProvider)
    with override_settings(CATALOG_PROVIDER="fake"):
        assert isinstance(get_provider(), FakeProvider)
    with override_settings(CATALOG_PROVIDER="sconosciuto"):
        with pytest.raises(ProviderNotConfigured):
            get_provider()


def test_link_external_ref_and_record_rating_update_snapshot() -> None:
    owner = make_user("owner", superuser=True)
    anime = create_manual_anime(actor=owner, title_display="Anime Mappato")
    other = create_manual_anime(actor=owner, title_display="Altro Anime")

    ref = link_external_ref(
        anime=anime,
        provider="fake",
        external_id="fake-romance-1",
        source_url="https://example.invalid/fake-romance-1",
    )
    assert ref.anime_id == anime.pk
    # Stesso mapping con URL aggiornato: idempotente.
    ref_again = link_external_ref(
        anime=anime,
        provider="fake",
        external_id="fake-romance-1",
        source_url="https://example.invalid/new-url",
    )
    assert ref_again.pk == ref.pk
    assert ref_again.source_url == "https://example.invalid/new-url"

    # Lo stesso external_id non può essere associato a un altro Anime.
    with pytest.raises(CatalogValidationError, match="già associato"):
        link_external_ref(anime=other, provider="fake", external_id="fake-romance-1")
    with pytest.raises(CatalogValidationError, match="obbligatori"):
        link_external_ref(anime=anime, provider="", external_id="x")
    assert AnimeExternalRef.objects.count() == 1

    rating_row = record_external_rating(
        ref,
        ProviderRating(
            raw_score=Decimal("87"),
            raw_scale_min=Decimal("0"),
            raw_scale_max=Decimal("100"),
            vote_count=1200,
            popularity=Decimal("500.00"),
            fetched_at=FIXED_TIME,
        ),
    )
    assert rating_row.normalized_score == Decimal("8.70")
    assert rating_row.vote_count == 1200
    assert rating_row.fetched_at == FIXED_TIME

    # Secondo snapshot: aggiorna la stessa riga, non duplica.
    updated = record_external_rating(
        ref,
        ProviderRating(
            raw_score=Decimal("9.0"),
            raw_scale_min=Decimal("0"),
            raw_scale_max=Decimal("10"),
            vote_count=1300,
            fetched_at=FIXED_TIME,
        ),
    )
    assert ExternalRating.objects.count() == 1
    assert updated.pk == rating_row.pk
    assert updated.normalized_score == Decimal("9.00")
    assert updated.vote_count == 1300

    # Dato mancante resta None (mai 0).
    missing = record_external_rating(
        ref,
        ProviderRating(fetched_at=FIXED_TIME),
    )
    assert missing.normalized_score is None

    with pytest.raises(CatalogValidationError, match="tra 0 e 10"):
        record_external_rating(
            ref,
            ProviderRating(normalized_score=Decimal("11"), fetched_at=FIXED_TIME),
        )


def test_anime_detail_api_exposes_external_rating_or_null_and_never_invents_zero() -> None:
    owner = make_user("owner", superuser=True)
    viewer = make_user("viewer")
    viewer_client = logged_client(viewer.username)
    mapped = create_manual_anime(actor=owner, title_display="Anime con voto esterno")
    unmapped = create_manual_anime(actor=owner, title_display="Anime senza voto")

    ref = link_external_ref(
        anime=mapped,
        provider="fake",
        external_id="fake-romance-1",
        source_url="https://example.invalid/fake-romance-1",
    )
    record_external_rating(
        ref,
        ProviderRating(
            raw_score=Decimal("87"),
            raw_scale_min=Decimal("0"),
            raw_scale_max=Decimal("100"),
            vote_count=1200,
            popularity=Decimal("500.00"),
            fetched_at=FIXED_TIME,
            expires_at=datetime(2026, 12, 20, 12, 0, tzinfo=UTC),
        ),
    )

    with_rating = viewer_client.get(f"/api/v1/anime/{mapped.pk}")
    assert with_rating.status_code == 200
    external = with_rating.json()["externalRating"]
    assert external["provider"] == "fake"
    assert external["score"] == 8.7
    assert external["voteCount"] == 1200
    assert external["popularity"] == 500.0
    assert external["sourceUrl"] == "https://example.invalid/fake-romance-1"
    assert external["fetchedAt"].startswith("2026-12-19T12:00:00")

    without_rating = viewer_client.get(f"/api/v1/anime/{unmapped.pk}")
    assert without_rating.status_code == 200
    assert without_rating.json()["externalRating"] is None

    # Un rating senza punteggio non viene mostrato come 0.
    link_external_ref(anime=unmapped, provider="fake", external_id="fake-drama-1")
    record_external_rating(
        unmapped.external_refs.get(),
        ProviderRating(fetched_at=FIXED_TIME),
    )
    still_null = viewer_client.get(f"/api/v1/anime/{unmapped.pk}")
    assert still_null.json()["externalRating"] is None
    assert AnimeTitle.objects.filter(anime=mapped).count() == 1
