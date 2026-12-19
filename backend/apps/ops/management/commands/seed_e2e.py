"""Seed deterministico per la suite E2E Playwright. Rifiuta ambienti non E2E."""

from __future__ import annotations

import os
from datetime import UTC, date, datetime
from decimal import Decimal

from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.catalog.models import Anime, AnimeTitle
from apps.catalog.providers.base import ProviderRating
from apps.catalog.services import (
    create_manual_anime,
    link_external_ref,
    record_external_rating,
)

OWNER_USERNAME = "e2e_owner"
OWNER_PASSWORD = "E2E-Owner-Password-2026!"
VIEWER_USERNAME = "e2e_viewer"
VIEWER_PASSWORD = "E2E-Viewer-Password-2026!"
FIXED_FETCHED_AT = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)


class Command(BaseCommand):
    help = (
        "Crea utenti e catalogo dimostrativi per gli E2E Playwright "
        "(solo DJANGO_SETTINGS_MODULE e2e)."
    )

    def handle(self, *args, **options) -> None:
        settings_module = os.environ.get("DJANGO_SETTINGS_MODULE", "")
        if "e2e" not in settings_module:
            raise CommandError(
                "seed_e2e può essere eseguito solo con DJANGO_SETTINGS_MODULE contenente 'e2e'."
            )

        User = get_user_model()
        owner = User.objects.create_superuser(
            username=OWNER_USERNAME,
            email="e2e_owner@example.com",
            password=OWNER_PASSWORD,
            display_name="E2E Owner",
        )
        viewer = User.objects.create_user(
            username=VIEWER_USERNAME,
            email="e2e_viewer@example.com",
            password=VIEWER_PASSWORD,
            display_name="E2E Viewer",
        )
        for user in (owner, viewer):
            EmailAddress.objects.update_or_create(
                user=user,
                email=user.email,
                defaults={"primary": True, "verified": True},
            )
        from apps.ops.services import update_app_settings

        # Ambiente E2E: abilita il riscatto inviti per il test di registrazione.
        update_app_settings(owner, registration_mode="INVITE_ONLY")

        fixtures = [
            {
                "title": "Romance E2E Uno",
                "original": "Koi E2E Ichi",
                "format": Anime.Format.TV,
                "status": Anime.ReleaseStatus.FINISHED,
                "start_date": date(2022, 1, 8),
                "episode_count": 12,
                "duration_minutes": 24,
                "genres": ["romance", "comedy"],
                "synopsis": "Fixture creata per i test end-to-end di AnimeRank.",
                "raw_score": 85,
                "votes": 500,
                "popularity": 1200,
                "external_id": "e2e-1",
            },
            {
                "title": "Romance E2E Due",
                "original": "Koi E2E Ni",
                "format": Anime.Format.TV,
                "status": Anime.ReleaseStatus.FINISHED,
                "start_date": date(2023, 1, 7),
                "episode_count": 11,
                "duration_minutes": 24,
                "genres": ["romance", "drama"],
                "synopsis": "Seconda fixture E2E per ranking e ricerca.",
                "raw_score": 90,
                "votes": 120,
                "popularity": 800,
                "external_id": "e2e-2",
            },
            {
                "title": "Azione E2E",
                "original": "",
                "format": Anime.Format.MOVIE,
                "status": Anime.ReleaseStatus.FINISHED,
                "start_date": date(2021, 6, 1),
                "episode_count": None,
                "duration_minutes": 105,
                "genres": ["action"],
                "synopsis": "Fixture E2E per formato film e genere azione.",
                "raw_score": 70,
                "votes": 30,
                "popularity": 300,
                "external_id": "e2e-3",
            },
        ]
        for fixture in fixtures:
            anime = create_manual_anime(
                actor=owner,
                title_display=fixture["title"],
                title_original=fixture["original"],
                format=fixture["format"],
                release_status=fixture["status"],
                start_date=fixture["start_date"],
                episode_count=fixture["episode_count"],
                duration_minutes=fixture["duration_minutes"],
                genre_slugs=fixture["genres"],
                synopsis=fixture["synopsis"],
            )
            ref = link_external_ref(
                anime=anime,
                provider="fake",
                external_id=fixture["external_id"],
                source_url=f"https://example.invalid/{fixture['external_id']}",
            )
            record_external_rating(
                ref,
                ProviderRating(
                    raw_score=Decimal(fixture["raw_score"]),
                    raw_scale_min=Decimal("0"),
                    raw_scale_max=Decimal("100"),
                    vote_count=fixture["votes"],
                    popularity=Decimal(fixture["popularity"]),
                    fetched_at=FIXED_FETCHED_AT,
                ),
            )
        self.stdout.write(
            self.style.SUCCESS(
                f"Seed E2E completato: utenti {OWNER_USERNAME}, {VIEWER_USERNAME}; "
                f"{len(fixtures)} anime, {AnimeTitle.objects.count()} titoli."
            )
        )
