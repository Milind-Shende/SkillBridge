"""Thin HTTP client the Streamlit UI uses to talk to the FastAPI backend."""
import requests


class ApiError(Exception):
    def __init__(self, status: int, detail):
        self.status = status
        self.detail = detail if isinstance(detail, dict) else {"message": str(detail)}
        self.message = self.detail.get("message", "Something went wrong.")
        super().__init__(self.message)


class Api:
    def __init__(self, base_url: str, token: str | None = None):
        self.base, self.token = base_url.rstrip("/"), token

    def _call(self, method, path, **kw):
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        try:
            r = requests.request(method, self.base + path, headers=headers, timeout=60, **kw)
        except requests.RequestException as e:
            raise ApiError(503, f"Cannot reach the backend: {e}")
        if r.status_code >= 400:
            try:
                detail = r.json().get("detail", r.text)
            except ValueError:
                detail = r.text
            raise ApiError(r.status_code, detail)
        return r.json()

    get = lambda self, p, **kw: self._call("GET", p, **kw)  # noqa: E731
    post = lambda self, p, json=None, **kw: self._call("POST", p, json=json, **kw)  # noqa: E731
    put = lambda self, p, json=None, **kw: self._call("PUT", p, json=json, **kw)  # noqa: E731
    patch = lambda self, p, json=None, **kw: self._call("PATCH", p, json=json, **kw)  # noqa: E731
