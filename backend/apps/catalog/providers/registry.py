from __future__ import annotations

from django.conf import settings

from apps.catalog.providers.fake import FakeProvider
from apps.catalog.providers.manual import ManualCatalogProvider

PROVIDERS = {
    "manual": ManualCatalogProvider,
    "fake": FakeProvider,
}


class ProviderNotConfigured(Exception):
    """Provider richiesto non registrato/approvato."""


def available_provider_names() -> tuple[str, ...]:
    return tuple(PROVIDERS)


def get_provider(name: str | None = None):
    selected = (name or getattr(settings, "CATALOG_PROVIDER", "manual") or "manual").strip()
    provider_class = PROVIDERS.get(selected)
    if provider_class is None:
        raise ProviderNotConfigured(f"Provider non configurato: {selected}")
    return provider_class()
