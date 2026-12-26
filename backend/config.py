"""Runtime configuration, read from environment variables.

On Streamlit Community Cloud, values placed in the app's Secrets are copied
into the environment by streamlit_app.py before the backend starts.
"""
import os


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


# "github" -> data lives in a JSON file in a GitHub repo (production/demo)
# "local"  -> data lives in a JSON file on disk (development and tests)
STORAGE = lambda: env("STORAGE", "github" if env("GITHUB_TOKEN") else "local")  # noqa: E731

GITHUB_TOKEN = lambda: env("GITHUB_TOKEN")  # noqa: E731
GITHUB_REPO = lambda: env("GITHUB_REPO")  # "owner/skillbridge-data"  # noqa: E731
GITHUB_BRANCH = lambda: env("GITHUB_BRANCH", "main")  # noqa: E731
GITHUB_DATA_PATH = lambda: env("GITHUB_DATA_PATH", "data/db.json")  # noqa: E731
LOCAL_DATA_FILE = lambda: env("LOCAL_DATA_FILE", "data/db.json")  # noqa: E731

SECRET_KEY = lambda: env("SECRET_KEY", "dev-only-change-me")  # noqa: E731
TOKEN_TTL_SECONDS = 12 * 3600
CACHE_TTL_SECONDS = float(env("CACHE_TTL_SECONDS", "5"))
DEMO_PASSWORD = "demo1234"
