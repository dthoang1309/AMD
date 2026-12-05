"""Versioned migrations, CORS and HTTP guards that need no database."""
import pytest
from fastapi.testclient import TestClient

from common import config
from common.db import load_migrations, pending_migrations
from services import document, job


@pytest.mark.parametrize("service", ["document", "job", "processing", "preview"])
def test_every_service_has_contiguous_migrations_with_an_outbox(service):
    migrations = load_migrations(service)
    assert [version for version, _, _ in migrations] == list(range(1, len(migrations) + 1))
    assert migrations[0][1] == "baseline" and "CREATE TABLE IF NOT EXISTS outbox" in migrations[0][2]


def test_migration_loader_rejects_gaps_and_bad_names(tmp_path):
    (tmp_path / "svc").mkdir()
    (tmp_path / "svc" / "0001_baseline.sql").write_text("SELECT 1;")
    (tmp_path / "svc" / "0003_later.sql").write_text("SELECT 3;")
    with pytest.raises(ValueError, match="contiguous"):
        load_migrations("svc", tmp_path)
    (tmp_path / "svc" / "0003_later.sql").rename(tmp_path / "svc" / "two.sql")
    with pytest.raises(ValueError, match="Unexpected migration file name"):
        load_migrations("svc", tmp_path)


def test_only_unapplied_migrations_are_pending():
    migrations = [(1, "baseline", ""), (2, "add_index", ""), (3, "add_column", "")]
    assert [version for version, _, _ in pending_migrations({1}, migrations)] == [2, 3]
    assert pending_migrations({1, 2, 3}, migrations) == []


# TestClient without a context manager skips the lifespan, so no database is touched.
@pytest.mark.parametrize("app", [document.app, job.app], ids=["document", "job"])
def test_cors_allows_only_the_application_origin(app):
    client = TestClient(app)
    preflight = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "Content-Type"}
    allowed = client.options("/api/jobs", headers={"Origin": config.PUBLIC_ORIGIN, **preflight})
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == config.PUBLIC_ORIGIN
    assert allowed.headers["access-control-allow-credentials"] == "true"
    denied = client.options("/api/jobs", headers={"Origin": "https://evil.example", **preflight})
    assert denied.status_code == 400 and "access-control-allow-origin" not in denied.headers


def test_delete_document_requires_the_application_origin_and_a_session():
    client = TestClient(document.app)
    identifier = "00000000-0000-0000-0000-000000000001"
    assert client.delete(f"/api/documents/{identifier}").status_code == 403
    assert client.delete(f"/api/documents/{identifier}", headers={"Origin": config.PUBLIC_ORIGIN}).status_code == 401


def test_release_is_internal_only():
    client = TestClient(job.app)
    response = client.post("/internal/documents/00000000-0000-0000-0000-000000000001/release")
    assert response.status_code == 403
