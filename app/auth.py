"""Optional single-password login with a signed, expiring cookie."""
import hashlib
import hmac
import secrets
import time

from . import config

COOKIE = "shelf_session"
_failures: dict[str, tuple[int, float]] = {}


def enabled() -> bool:
    return bool(config.APP_PASSWORD)


def _key() -> bytes:
    path = config.DATA_DIR / "session.key"
    if not path.exists():
        path.touch(mode=0o600)
        path.write_text(secrets.token_hex(32))
    # Mixing the password in means changing it signs every device out.
    return hashlib.sha256(path.read_bytes() + config.APP_PASSWORD.encode()).digest()


def _sign(payload: str) -> str:
    return hmac.new(_key(), payload.encode(), hashlib.sha256).hexdigest()


def issue() -> str:
    payload = f"{int(time.time()) + config.SESSION_DAYS * 86400}.{secrets.token_hex(8)}"
    return f"{payload}.{_sign(payload)}"


def valid(token: str | None) -> bool:
    if not enabled():
        return True
    payload, _, sig = (token or "").rpartition(".")
    if not payload or not hmac.compare_digest(sig.encode(), _sign(payload).encode()):
        return False
    return int(payload.split(".")[0]) > time.time()


def locked_for(client: str) -> int:
    count, until = _failures.get(client, (0, 0.0))
    return max(0, int(until - time.monotonic()) + 1) if until > time.monotonic() else 0


def check_password(client: str, password: str) -> bool:
    ok = hmac.compare_digest(password.encode(), config.APP_PASSWORD.encode())
    if ok:
        _failures.pop(client, None)
        return True
    if len(_failures) > 10_000:
        _failures.clear()
    count = _failures.get(client, (0, 0.0))[0] + 1
    wait = min(30 * 2 ** (count - 5), 900) if count >= 5 else 0
    _failures[client] = (count, time.monotonic() + wait)
    return False
