import os
import tempfile

_tmp = tempfile.mkdtemp()
# Set TEST_DATABASE_URL to run the suite against PostgreSQL (CI does).
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_tmp}/test.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["RUN_BACKGROUND_JOBS"] = "0"
os.environ["PUBLIC_RATE_LIMIT_PER_MINUTE"] = "1000"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from sqlalchemy import text  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    with TestClient(app) as c:  # lifespan runs migrations + seeds
        yield c


def login(client, user):
    r = client.post("/api/auth/login", json={"username": f"{user}@pilot.local", "password": "pilot123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}
