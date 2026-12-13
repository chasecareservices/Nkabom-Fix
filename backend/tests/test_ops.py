import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from app.config import Settings
from app.db import Base, engine


def test_migrations_match_models(client):
    """Fails if a model changed without a new migration (run: alembic revision --autogenerate)."""
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
    assert diff == []


def test_production_refuses_unsafe_defaults():
    with pytest.raises(RuntimeError) as exc:
        Settings(app_env="production", database_url="sqlite:///x.db", seed_demo_data=True).check_production_safety()
    msg = str(exc.value)
    for needle in ("JWT_SECRET", "CONTACT_ENCRYPTION_KEY", "PostgreSQL", "SEED_DEMO_DATA"):
        assert needle in msg
    Settings(app_env="production", jwt_secret="x" * 40, contact_encryption_key="k",
             database_url="postgresql+psycopg://db/x", seed_demo_data=False).check_production_safety()


def test_vercel_requirements_match_backend():
    """Vercel installs from the root requirements.txt, which cannot include the backend's list."""
    from pathlib import Path

    def deps(path):
        return sorted(line.strip() for line in Path(path).read_text().splitlines()
                      if line.strip() and not line.strip().startswith("#"))

    root = Path(__file__).resolve().parents[2]
    assert deps(root / "requirements.txt") == deps(root / "backend" / "requirements.txt")


def test_health_checks_the_database(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok" and body["database"] == "ok"


def test_health_names_a_database_problem_without_secrets(client, monkeypatch):
    from app import main

    class Broken:
        def __enter__(self):
            raise RuntimeError('connection failed: FATAL: password authentication failed for user "postgres.x"')

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(main, "SessionLocal", lambda: Broken())
    body = client.get("/api/health").json()
    assert body["status"] == "degraded"
    assert body["database"] == "error: wrong user or password in DATABASE_URL"
    assert "postgres.x" not in str(body)
