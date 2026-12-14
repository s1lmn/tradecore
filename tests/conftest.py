import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from api.db import connect, migrate
from api.main import app
from api.seed import reset, seed
from api.sync import queue


def login(role="admin") -> TestClient:
    client = TestClient(app)
    r = client.post("/session/login", json={"username": role, "password": f"demo-{role}"})
    assert r.status_code == 200, r.text
    client.headers.update({"X-CSRF-Token": r.json()["csrf"]})
    return client


@pytest.fixture
def db_setup():
    with connect() as db:
        if db.info.dbname != "tradecore_test" or os.getenv("APP_MODE", "local") != "local":
            raise RuntimeError("Tests operate on the isolated tradecore_test DB only")
        migrate(db)
        reset(db)
        seed(db)
    r = queue()
    if not os.environ["REDIS_URL"].endswith("/15"):
        raise RuntimeError("Use dedicated Redis DB 15 for tests")
    for key in r.scan_iter(match="tc:rate:*"):
        r.delete(key)
    yield


@pytest.fixture
def admin(db_setup) -> Iterator[TestClient]:
    with login() as client:
        yield client
