"""Starts the FastAPI backend inside the Streamlit process (one deployment)."""
import os
import threading
import time

import requests

PORT = int(os.environ.get("BACKEND_PORT", "8765"))
_started = False
_lock = threading.Lock()


def backend_url() -> str:
    """Use API_URL if the backend is hosted elsewhere, else run it in-process."""
    global _started
    if os.environ.get("API_URL"):
        return os.environ["API_URL"]
    with _lock:
        if not _started:
            import uvicorn
            from backend.main import app

            server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning"))
            threading.Thread(target=server.run, daemon=True).start()
            _started = True
    url = f"http://127.0.0.1:{PORT}"
    for _ in range(50):
        try:
            if requests.get(url + "/health", timeout=1).ok:
                return url
        except requests.RequestException:
            time.sleep(0.2)
    raise RuntimeError("Backend did not start.")
