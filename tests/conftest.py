import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import auth, books, config, discover, main, pictures, poland, prices, providers, repo  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name, path in {"DATA_DIR": "", "DB_PATH": "shelf.db", "COVERS_DIR": "covers", "BACKUPS_DIR": "backups"}.items():
        monkeypatch.setattr(config, name, tmp_path / path)
    monkeypatch.setattr(config, "APP_PASSWORD", "")
    monkeypatch.setitem(repo.DEFAULT_SETTINGS, "auto_lookup", False)  # no background lookups during tests
    for key, value in (("region", "GB"), ("currency", "GBP"), ("amazon_domain", "amazon.co.uk")):
        monkeypatch.setitem(repo.DEFAULT_SETTINGS, key, value)
    monkeypatch.setattr(providers.time, "sleep", lambda s: None)
    monkeypatch.setattr(discover.WIKIPEDIA, "pace", providers.Pace(10_000, 10_000))  # no waiting
    providers.stopping.clear()  # the test before this one closed the app
    pictures.YATTA._rest_until = 0
    auth._failures.clear()
    for p in [*providers.PROVIDERS, discover.WIKIPEDIA, discover.GOOGLE, poland.LIBRARY, poland.REGISTRY, books.OPEN_LIBRARY, books.GOOGLE, prices.SOURCE]:
        p._rest_until = 0

    def offline(*a, **k):
        raise OSError("offline")
    monkeypatch.setattr(providers, "http_json", offline)
    monkeypatch.setattr(providers, "http_text", offline)
    # Never open a real browser. Windows uses the first, everything else the second.
    monkeypatch.setattr(main.os, "startfile", offline, raising=False)
    monkeypatch.setattr(main.webbrowser, "open", offline)
    return monkeypatch


@pytest.fixture
def api(env):
    with TestClient(main.app, headers={"X-Shelf": "1"}) as c:
        yield c
