"""GitHubStore against a fake GitHub Contents API (no network)."""
import base64, json
import pytest
from backend.storage import GitHubStore, Database, ConflictError

class FakeResp:
    def __init__(self, code, body): self.status_code, self._b, self.text = code, body, json.dumps(body)
    def json(self): return self._b

class FakeGitHub:
    def __init__(self): self.file, self.sha_n, self.puts, self.inject_conflicts = None, 0, 0, 0; self.headers = {}
    def update(self, h): self.headers.update(h)
    def get(self, url, params=None, timeout=0):
        if self.file is None: return FakeResp(404, {})
        return FakeResp(200, {"encoding": "base64", "content": base64.b64encode(self.file).decode(), "sha": f"sha{self.sha_n}"})
    def put(self, url, json=None, timeout=0):
        self.puts += 1
        if self.inject_conflicts > 0:
            self.inject_conflicts -= 1; return FakeResp(409, {})
        cur = f"sha{self.sha_n}" if self.file is not None else None
        if json.get("sha") != cur: return FakeResp(409, {})
        self.file = base64.b64decode(json["content"]); self.sha_n += 1
        return FakeResp(200 if cur else 201, {"content": {"sha": f"sha{self.sha_n}"}})

def make(fake):
    s = GitHubStore("tok", "me/data", "main", "data/db.json"); s.s = fake; return s

def test_creates_seed_then_roundtrips():
    fake = FakeGitHub(); db = Database(make(fake), lambda: {"n": 0}, ttl=0)
    assert db.read() == {"n": 0}
    db.transact(lambda d: d.update(n=d["n"] + 1))
    assert json.loads(fake.file) == {"n": 1}

def test_retries_on_conflict_and_reapplies_on_fresh_data():
    fake = FakeGitHub(); db = Database(make(fake), lambda: {"n": 0}, ttl=0); db.read()
    fake.inject_conflicts = 2
    db.transact(lambda d: d.update(n=d["n"] + 1))
    assert json.loads(fake.file)["n"] == 1 and fake.puts >= 3

def test_stale_sha_is_rejected():
    fake = FakeGitHub(); s = make(fake); s.write({"a": 1}, None, "init")
    with pytest.raises(ConflictError): s.write({"a": 2}, "stale", "x")
