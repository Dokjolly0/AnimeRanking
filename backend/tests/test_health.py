from __future__ import annotations

import pytest
from django.db import OperationalError


def test_health_live_is_public_and_minimal(client) -> None:
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.django_db
def test_health_ready_checks_database(client) -> None:
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.django_db
def test_health_ready_returns_503_without_leaking_details(client, monkeypatch) -> None:
    class BrokenConnection:
        def cursor(self):
            raise OperationalError("connection down: secret dsn")

    monkeypatch.setattr("api.health.connection", BrokenConnection())
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
    assert "secret" not in response.content.decode().lower()
