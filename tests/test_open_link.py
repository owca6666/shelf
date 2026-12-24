import sys

import pytest

from app import config, main

LOCAL = {"X-Shelf": "1", "Host": "127.0.0.1:8420"}


@pytest.fixture
def opened(api, monkeypatch):
    monkeypatch.setattr(config, "DESKTOP", True)
    seen = []
    monkeypatch.setattr(main.webbrowser, "open", lambda u: seen.append(u) or True)
    return seen


def test_opens_shop_links_in_the_default_browser(api, opened, monkeypatch):
    url = "https://www.empik.com/szukaj/produkt?q=%C5%9Bwiat&x=1"
    assert api.post("/api/open", json={"url": url}, headers=LOCAL).status_code == 200
    assert opened == [url]
    # The call Windows makes.
    started = []
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(main.os, "startfile", started.append, raising=False)
    assert api.post("/api/open", json={"url": url}, headers=LOCAL).status_code == 200
    assert started == [url] and opened == [url]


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


def test_says_when_it_fails(api, opened, monkeypatch):
    monkeypatch.setattr(main.webbrowser, "open", lambda u: False)
    assert api.post("/api/open", json={"url": "https://a.pl"}, headers=LOCAL).status_code == 502
