"""Cover images: validated, content-addressed files in DATA_DIR/covers."""
import hashlib
import http.client
import ipaddress
import re
import socket
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from . import config
from .providers import TLS, UA

NAME = re.compile(r"^[0-9a-f]{32}\.(jpg|png|webp|gif)$")
TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp", "gif": "image/gif"}


def _kind(data: bytes) -> str | None:
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    return None


def store(data: bytes) -> str:
    if len(data) > config.MAX_COVER_BYTES:
        raise ValueError("Cover images can be up to 8 MB")
    kind = _kind(data)
    if not kind:
        raise ValueError("Use a JPEG, PNG, WebP or GIF image")
    name = f"{hashlib.sha256(data).hexdigest()[:32]}.{kind}"
    path = config.COVERS_DIR / name
    if not path.exists():
        tmp = path.with_suffix(".part")
        tmp.write_bytes(data)
        tmp.replace(path)
    path.touch()  # restarts the grace period in prune()
    return name


def _require_public(url: str) -> None:
    """A pasted cover link must not be able to reach other machines on the LAN."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("Cover links must start with http:// or https://")
    try:
        found = socket.getaddrinfo(parts.hostname, parts.port or 443, proto=socket.IPPROTO_TCP)
    except OSError:
        raise ValueError("That cover address could not be reached") from None
    if any(not ipaddress.ip_address(a[4][0].split("%")[0]).is_global for a in found):
        raise ValueError("Cover links must point to a public website")


class _CheckedRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _require_public(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url: str) -> str:
    _require_public(url)
    opener = urllib.request.build_opener(_CheckedRedirects, urllib.request.HTTPSHandler(context=TLS))
    for last in (False, True):
        try:
            with opener.open(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=15) as r:
                data = r.read(config.MAX_COVER_BYTES + 1)
            break
        except urllib.error.HTTPError:
            raise ValueError("That cover could not be downloaded") from None
        except (OSError, http.client.HTTPException):
            if last:
                raise ValueError("That cover could not be downloaded") from None
            time.sleep(1)
    return store(data)


def prune(in_use: set[str]) -> None:
    cutoff = time.time() - 3600  # a file this new may be about to be attached
    for p in config.COVERS_DIR.iterdir():
        if NAME.match(p.name) and p.name not in in_use and p.stat().st_mtime < cutoff:
            p.unlink(missing_ok=True)
