"""Capture Shelf with a temporary, fictional library for the 1.14 README."""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import date, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright


def seed():
    from app import db, repo
    db.migrate()
    today = date.today()
    titles = [
        ("Paper Skies", "manga", "Hana Ito", 5, 24, ""),
        ("The Salt Road", "other", "Avery Bell", 4, 16, ""),
        ("The Glass Sea", "light_novel", "Emi Mori", 7, 14, ""),
        ("The Salt Road", "audiobook", "Avery Bell", 3, 20, "Jon Lane"),
        ("After Midnight", "manga", "Kei Ogawa", 9, 12, ""),
        ("Lantern House", "other", "Iris Finch", 3, 9, ""),
        ("The Glass Sea", "audiobook", "Emi Mori", 6, 6, "Maya Brooks"),
    ]
    with db.write() as con:
        repo.init_defaults(con)
        repo.update_settings(con, {"auto_lookup": False})
        for title, media, author, last, delay, narrator in titles:
            sid = repo.save_series(con, dict(title=title, media_type=media, author=author))
            audio = media == "audiobook"
            if audio:
                source = dict(provider="audiosilo", name=title, slug=title.lower().replace(" ", "-"),
                              pages=[], recordings={}, checked=today.isoformat(), changes=[])
                con.execute("UPDATE series SET source=? WHERE id=?", (json.dumps(source), sid))
            for n in range(1, last + 1):
                if sid == 1 and n == 3:
                    continue
                days = delay - 45 * (last - n)
                status = "owned" if n < last else "preorder" if sid in (1, 7) else "wishlist"
                price = (1499 if audio else 899 + (sid % 4) * 100) if status != "wishlist" else None
                repo.save_volume(con, dict(series_id=sid, number=n, format="digital" if audio else "physical",
                    title=f"{title}, Vol. {n}" if audio else "", narrator=narrator,
                    status=status, price_paid=price, currency="GBP",
                    purchase_date=(today+timedelta(days=days+2)).isoformat() if n < last else None,
                    release_date=(today+timedelta(days=days)).isoformat()))


def capture():
    base = "http://127.0.0.1:8021"
    for _ in range(60):
        try:
            with urllib.request.urlopen(base + "/api/health", timeout=1):
                break
        except OSError:
            time.sleep(.3)
    pages = [("dashboard", "/", ".recent"), ("library", "/library", ".book-grid"),
             ("series", "/series/1", "main ul.grid"), ("audiobooks", "/audiobooks", ".release-row"),
             ("upcoming", "/upcoming", ".release-row")]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("google-chrome") or shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 1300, "height": 950}, reduced_motion="reduce")
        page.on("pageerror", lambda error: print("Page error", error))
        for name, path, selector in pages:
            page.goto(base + path, wait_until="networkidle")
            if name == "audiobooks":
                page.locator("summary", has_text="Tracked series").click(timeout=5000)
                page.mouse.move(0, 0)
            locator = page.locator(selector)
            if locator.count():
                box = locator.nth(min(3, locator.count()-1) if name == "upcoming" else 0).bounding_box()
                height = round(box["y"] + box["height"]) + (18 if name == "dashboard" else 12)
                page.set_viewport_size({"width": 1300, "height": max(650, min(1200, height))})
            page.evaluate("window.scrollTo(0,0)")
            page.wait_for_timeout(250)
            print(name, page.title(), page.viewport_size)
            data = page.screenshot(path=name+".png", animations="disabled")
            encoded = base64.b64encode(data).decode()
            for i in range(0, len(encoded), 3000):
                print(f"SCREEN_{name}_{i} {encoded[i:i+3000]}")
        browser.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(DATA_DIR=tmp, DEFAULT_REGION="GB", WEB_DIR=str(Path("web/dist").resolve()))
        seed()
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", "8021"])
        try:
            capture()
        finally:
            server.terminate()
            server.wait()
