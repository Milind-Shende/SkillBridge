import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
os.environ["STORAGE"] = "local"
os.environ["LOCAL_DATA_FILE"] = os.path.join(tempfile.mkdtemp(), "db.json")
os.environ["CACHE_TTL_SECONDS"] = "0"
import pytest
from fastapi.testclient import TestClient
from backend import main, seed

PW = "demo1234"

@pytest.fixture()
def client():
    main.db.replace(seed.build_seed())
    return TestClient(main.app)

@pytest.fixture()
def login(client):
    def _login(email):
        r = client.post("/auth/login", json={"email": email, "password": PW})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['token']}"}
    return _login
