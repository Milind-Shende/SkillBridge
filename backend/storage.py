"""Storage backends and a small transactional Database wrapper.

The whole dataset is ONE JSON document (profiles, employers, listings, ...).
One file means every change is one atomic GitHub commit, and GitHub's file
`sha` gives us optimistic locking: if two writers collide, the second gets a
conflict, re-reads, re-applies its change and retries.
"""
from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
import tempfile
import threading
import time
from typing import Callable

import requests

from . import config


class ConflictError(Exception):
    """The stored file changed since we read it."""


class StorageError(Exception):
    pass


class LocalStore:
    def __init__(self, path: str):
        self.path = path

    def read(self):
        if not os.path.exists(self.path):
            return None, None
        with open(self.path, "r", encoding="utf-8") as f:
            raw = f.read()
        return json.loads(raw), hashlib.sha1(raw.encode()).hexdigest()

    def write(self, data: dict, sha: str | None, message: str) -> str:
        current = self.read()[1]
        if sha is not None and current is not None and current != sha:
            raise ConflictError()
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        raw = json.dumps(data, indent=2, ensure_ascii=False)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(self.path)))
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(raw)
        os.replace(tmp, self.path)
        return hashlib.sha1(raw.encode()).hexdigest()


class GitHubStore:
    """Reads/writes one JSON file through the GitHub Contents API."""

    API = "https://api.github.com"

    def __init__(self, token: str, repo: str, branch: str, path: str):
        if not (token and repo):
            raise StorageError("GITHUB_TOKEN and GITHUB_REPO must be set for GitHub storage.")
        self.repo, self.branch, self.path = repo, branch, path
        self.s = requests.Session()
        self.s.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            }
        )

    @property
    def _url(self) -> str:
        return f"{self.API}/repos/{self.repo}/contents/{self.path}"

    def read(self):
        r = self.s.get(self._url, params={"ref": self.branch}, timeout=20)
        if r.status_code == 404:
            return None, None
        if r.status_code != 200:
            raise StorageError(f"GitHub read failed ({r.status_code}): {r.text[:200]}")
        body = r.json()
        if body.get("encoding") != "base64" or body.get("content") is None:
            raise StorageError("Data file is too large for the Contents API (limit ~1 MB).")
        data = json.loads(base64.b64decode(body["content"]).decode("utf-8"))
        return data, body["sha"]

    def write(self, data: dict, sha: str | None, message: str) -> str:
        payload = {
            "message": message,
            "branch": self.branch,
            "content": base64.b64encode(
                json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")
            ).decode("ascii"),
        }
        if sha:
            payload["sha"] = sha
        r = self.s.put(self._url, json=payload, timeout=30)
        if r.status_code in (409, 422):  # stale sha / file already exists
            raise ConflictError()
        if r.status_code not in (200, 201):
            raise StorageError(f"GitHub write failed ({r.status_code}): {r.text[:200]}")
        return r.json()["content"]["sha"]


def make_store():
    if config.STORAGE() == "github":
        return GitHubStore(
            config.GITHUB_TOKEN(), config.GITHUB_REPO(), config.GITHUB_BRANCH(), config.GITHUB_DATA_PATH()
        )
    return LocalStore(config.LOCAL_DATA_FILE())


class Database:
    """Cached reads + serialized read-modify-write transactions."""

    def __init__(self, store, seed_factory: Callable[[], dict], ttl: float | None = None):
        self.store = store
        self.seed_factory = seed_factory
        self.ttl = config.CACHE_TTL_SECONDS if ttl is None else ttl
        self._lock = threading.RLock()
        self._data: dict | None = None
        self._sha: str | None = None
        self._loaded_at = 0.0

    def _load(self, force: bool = False):
        fresh = self._data is not None and (time.time() - self._loaded_at) < self.ttl
        if fresh and not force:
            return
        data, sha = self.store.read()
        if data is None:  # first run: create the file from seed data
            data = self.seed_factory()
            sha = self.store.write(data, None, "SkillBridge: initial demo data")
        self._data, self._sha, self._loaded_at = data, sha, time.time()

    def read(self) -> dict:
        """A private copy of the current data (safe to inspect, not saved)."""
        with self._lock:
            self._load()
            return copy.deepcopy(self._data)

    def transact(self, fn: Callable[[dict], object], message: str = "SkillBridge update"):
        """Run fn(data) against fresh data and save. Exceptions raised by fn abort the write."""
        with self._lock:
            for attempt in range(5):
                self._load(force=True)
                working = copy.deepcopy(self._data)
                result = fn(working)
                try:
                    self._sha = self.store.write(working, self._sha, message)
                except ConflictError:
                    time.sleep(0.2 * (attempt + 1))
                    continue
                self._data, self._loaded_at = working, time.time()
                return result
            raise StorageError("Could not save after several attempts; please retry.")

    def replace(self, data: dict, message: str = "SkillBridge: reset demo data"):
        def _swap(working: dict):
            working.clear()
            working.update(data)

        return self.transact(_swap, message)
