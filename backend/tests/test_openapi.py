from __future__ import annotations

import json
from pathlib import Path

from django.conf import settings
from django.core.management import call_command


def test_committed_openapi_schema_is_in_sync_and_covers_v01_endpoints(tmp_path: Path) -> None:
    generated = tmp_path / "openapi.json"
    call_command("export_openapi", output=str(generated))

    committed = Path(settings.BASE_DIR) / "openapi.json"
    assert committed.is_file(), "backend/openapi.json mancante: eseguire export_openapi"
    generated_text = generated.read_text(encoding="utf-8")
    assert generated_text == committed.read_text(encoding="utf-8"), (
        "OpenAPI non allineato: eseguire `python manage.py export_openapi` e committare"
    )

    schema = json.loads(generated_text)
    paths = set(schema["paths"])
    expected = {
        "/api/v1/health/live",
        "/api/v1/health/ready",
        "/api/v1/auth/csrf",
        "/api/v1/auth/logout",
        "/api/v1/auth/logout-all",
        "/api/v1/me",
        "/api/v1/me/export",
        "/api/v1/anime/search",
        "/api/v1/anime/{anime_id}",
        "/api/v1/anime/genres",
        "/api/v1/anime",
        "/api/v1/library",
        "/api/v1/library/{anime_id}",
        "/api/v1/library/{anime_id}/progress",
        "/api/v1/rankings",
        "/api/v1/dashboard",
        "/api/v1/stats/me",
    }
    assert expected <= paths, f"Endpoint mancanti dall'OpenAPI: {sorted(expected - paths)}"
    # GET singolo record libreria (stesso path del PUT/PATCH/DELETE).
    assert "get" in schema["paths"]["/api/v1/library/{anime_id}"]
    assert schema.get("info", {}).get("version") == "0.1.0"
    # Le operationId sono deterministiche e uniche.
    operation_ids: list[str] = []
    for path_item in schema["paths"].values():
        for method in ("get", "post", "put", "patch", "delete"):
            operation = path_item.get(method)
            if operation:
                operation_ids.append(operation["operationId"])
    assert len(operation_ids) == len(set(operation_ids))
    # Le risposte di errore/schema non devono esporre segreti o credenziali.
    lowered = generated_text.lower()
    for forbidden in ("client_secret", "django_secret_key", "secret_key"):
        assert forbidden not in lowered
