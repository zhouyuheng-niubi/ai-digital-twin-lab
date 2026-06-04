import os
import shutil
import tempfile

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True, scope="session")
def _test_db():
    tmp = tempfile.mkdtemp()
    os.environ["DATABASE_URL"] = f"sqlite:///{tmp}/test.db"
    from backend.app import database
    database.DB_PATH = os.path.join(tmp, "test.db")
    database.init_db()
    from backend.app.services.auth_service import auth_service
    auth_service.seed_defaults()
    from backend.app.services.alert_service import alert_service
    alert_service._seed_default_rules()
    yield
    shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope="session")
def client():
    from backend.app.main import app
    return TestClient(app)


@pytest.fixture(scope="session")
def auth_headers(client):
    res = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session")
def api_key_headers():
    return {"X-API-Key": "aidt-v2-demo-key"}
