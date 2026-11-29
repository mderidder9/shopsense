"""Shared test setup: every test gets its own empty database and log file, and the AI runs simulated.

Run the whole suite from the backend folder:  .venv/bin/python -m pytest
"""
import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

# Set before importing app: app.py signs cookies with this key and creates the database on import,
# so point both away from the real files first.
os.environ.setdefault("SHOPSENSE_SECRET_KEY", "test-secret")
import db  # noqa: E402

db.DB_FILE = Path(tempfile.mkdtemp()) / "import.db"

import ai  # noqa: E402
import ai_log  # noqa: E402
import app as app_module  # noqa: E402

TEST_CONFIG = {"mode": "simulated", "provider": "anthropic", "model": "simulated", "skip_sign_in": True, "port": 8000}

TELLURIDE = {"year": "2025", "make": "Kia", "model": "Telluride", "trim": "EX",
             "engine": "3.8L V6 GDi · FWD", "driving": "mixed", "mileage": 20000}


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """A fresh database and log per test, and the simulated AI with sign-in skipped."""
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "test.db")
    monkeypatch.setattr(ai_log, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(ai_log, "LOG_FILE", tmp_path / "logs" / "ai_log.jsonl")
    monkeypatch.setattr(ai, "load_config", lambda: dict(TEST_CONFIG))
    monkeypatch.setattr(app_module, "load_config", lambda: dict(TEST_CONFIG))
    db.init()


@pytest.fixture
def client():
    """A browser session signed in as the shared demo account."""
    return app_module.app.test_client()


@pytest.fixture
def car(client) -> dict:
    """The demo account's 2025 Telluride (the car with an owner's manual on file)."""
    j = client.post("/api/vehicles", json=TELLURIDE).get_json()
    assert j["ok"], j
    return j["vehicle"]
