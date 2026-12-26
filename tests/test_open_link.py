import sys

import pytest

from app import config, main

LOCAL = {"X-Shelf": "1", "Host": "127.0.0.1:8420"}


@pytest.fixture
def opened(api, monkeypatch):
    """Both ways of opening a link are replaced, so no real browser opens on any computer."""
    monkeypatch.setattr(config, "DESKTOP", True)
    seen = []
    monkeypatch.setattr(main.webbrowser, "open", lambda u: seen.append(("webbrowser", u)) or True)
    monkeypatch.setattr(main.os, "startfile", lambda u: seen.append(("startfile", u)), raising=False)
    return seen


@pytest.mark.parametrize("platform,way", [("win32", "startfile"), ("linux", "webbrowser")])
def test_opens_shop_links_in_the_default_browser(api, opened, monkeypatch, platform, way):
    url = "https://www.empik.com/szukaj/produkt?q=%C5%9Bwiat&x=1"
    monkeypatch.setattr(sys, "platform", platform)
    assert api.post("/api/open", json={"url": url}, headers=LOCAL).status_code == 200
    assert opened == [(way, url)]


@pytest.mark.parametrize("url", ["", "file:///C:/Windows/System32/calc.exe", "C:\\Windows\\notepad.exe", "calc.exe",
                                 "javascript:alert(1)", "ms-settings:", "https://", "https://a.pl/ --x", "https://a.pl/\n"])
def test_only_web_links(api, opened, url):
    assert api.post("/api/open", json={"url": url}, headers=LOCAL).status_code == 422
    assert opened == []


def test_not_from_other_sites_or_on_a_server(api, opened, monkeypatch):
    assert api.post("/api/open", json={"url": "https://a.pl"}, headers={"X-Shelf": "", "Host": "127.0.0.1"}).status_code == 403
    monkeypatch.setattr(config, "DESKTOP", False)
    assert api.post("/api/open", json={"url": "https://a.pl"}).status_code == 404
    assert opened == []


@pytest.mark.parametrize("platform", ["win32", "linux"])
def test_says_when_it_fails(api, opened, monkeypatch, platform):
    def fail(url):
        raise OSError("no browser")
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(main.os, "startfile", fail, raising=False)
    monkeypatch.setattr(main.webbrowser, "open", lambda u: False)
    assert api.post("/api/open", json={"url": "https://a.pl"}, headers=LOCAL).status_code == 502
