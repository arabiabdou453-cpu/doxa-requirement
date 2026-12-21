import os
import sys
import tempfile
from pathlib import Path

import pytest

_tmp = Path(tempfile.mkdtemp(prefix="doxa_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_tmp / 'test.db').as_posix()}"
os.environ["UPLOAD_DIR"] = str(_tmp / "uploads")
os.environ["ANTHROPIC_API_KEY"] = ""  # tests run the deterministic paths
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from backend.main import app  # noqa: E402
from backend.seed import reset_and_seed  # noqa: E402


@pytest.fixture()
def client():
    reset_and_seed()
    with TestClient(app) as c:
        yield c


class Api:
    def __init__(self, client, email):
        r = client.post("/api/auth/login", json={"email": email, "password": "demo"})
        assert r.status_code == 200, r.text
        self.c, self.h, self.user = client, {"Authorization": f"Bearer {r.json()['access_token']}"}, r.json()["user"]

    def get(self, url, **kw):
        return self.c.get(url, headers=self.h, **kw)

    def post(self, url, json=None):
        return self.c.post(url, headers=self.h, json=json if json is not None else {})

    def patch(self, url, json):
        return self.c.patch(url, headers=self.h, json=json)

    def act(self, etype, eid, action, payload=None):
        return self.post(f"/api/entities/{etype}/{eid}/actions/{action}", payload or {})


@pytest.fixture()
def as_():
    def make(client, who):
        return Api(client, f"{who}@doxa.dz")
    return make
