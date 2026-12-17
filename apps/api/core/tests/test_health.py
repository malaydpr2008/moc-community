"""Contract and unit tests for GET /api/v1/health/."""

from unittest.mock import patch

import pytest
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_health_check_returns_200_when_dependencies_healthy() -> None:
    client = APIClient()
    response = client.get("/api/v1/health/")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "moc-community-api"
    assert data["checks"] == {"database": "ok", "cache": "ok"}
    assert "version" in data
    assert "timestamp" in data


@pytest.mark.django_db
def test_health_check_returns_503_when_database_fails() -> None:
    client = APIClient()
    with patch("core.views.check_database", return_value=False):
        response = client.get("/api/v1/health/")

    assert response.status_code == 503
    data = response.json()
    assert data["status"] == "unhealthy"
    assert data["checks"]["database"] == "error"
    assert data["checks"]["cache"] == "ok"


@pytest.mark.django_db
def test_health_check_returns_503_when_cache_fails() -> None:
    client = APIClient()
    with patch("core.views.check_cache", return_value=False):
        response = client.get("/api/v1/health/")

    assert response.status_code == 503
    data = response.json()
    assert data["status"] == "unhealthy"
    assert data["checks"]["database"] == "ok"
    assert data["checks"]["cache"] == "error"


@pytest.mark.django_db
def test_health_check_never_leaks_credentials() -> None:
    client = APIClient()
    response = client.get("/api/v1/health/")
    raw = response.content.decode("utf-8").lower()
    assert "password" not in raw
    assert "secret" not in raw
    assert "postgres://" not in raw
    assert "redis://" not in raw
