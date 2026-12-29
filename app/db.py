"""SQLite access: connections, transactions, migrations and backups."""
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from . import config

MIGRATIONS = Path(__file__).parent / "migrations"


def connect() -> sqlite3.Connection:
    con = sqlite3.connect(config.DB_PATH, timeout=10, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA synchronous=NORMAL")
    return con


@contextmanager
def read():
    con = connect()
    try:
        yield con
    finally:
        con.close()


@contextmanager
def write():
    """One all-or-nothing write transaction."""
    con = connect()
    try:
        con.execute("BEGIN IMMEDIATE")
        yield con
        con.execute("COMMIT")
    except BaseException:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise
    finally:
        con.close()


def snapshot(dest: Path) -> Path:
    """Consistent copy of the live database, safe while the app is running."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    src, out = connect(), sqlite3.connect(tmp)
    try:
        src.backup(out)
    finally:
        out.close()
        src.close()
    os.replace(tmp, dest)
    return dest


def daily_backup() -> None:
    dest = config.BACKUPS_DIR / f"shelf-{datetime.now():%Y-%m-%d}.db"
    if config.BACKUP_KEEP <= 0 or dest.exists():
        return
    snapshot(dest)
    for old in sorted(config.BACKUPS_DIR.glob("shelf-????-??-??.db"))[: -config.BACKUP_KEEP]:
        old.unlink(missing_ok=True)


def migrate() -> None:
    for d in (config.DATA_DIR, config.COVERS_DIR, config.BACKUPS_DIR):
        d.mkdir(parents=True, exist_ok=True)
    con = connect()
    try:
        con.execute("PRAGMA journal_mode=WAL")
        current = con.execute("PRAGMA user_version").fetchone()[0]
        steps = sorted((int(re.match(r"\d+", p.name)[0]), p) for p in MIGRATIONS.glob("*.sql"))
        pending = [(n, p) for n, p in steps if n > current]
        if current > steps[-1][0]:
            raise RuntimeError(
                f"The database is at schema {current} but this version only knows {steps[-1][0]}. "
                "Use a newer image, or restore an older backup."
            )
        if pending and current:
            snapshot(config.BACKUPS_DIR / f"pre-migration-{current:04d}.db")
        for n, path in pending:
            try:
                # Rebuilding series with foreign keys enabled would cascade-delete its volumes.
                if n == 8:
                    con.execute("PRAGMA foreign_keys=OFF")
                con.executescript(f"BEGIN IMMEDIATE;\n{path.read_text("utf-8")}\nPRAGMA user_version={n};")
                if n == 8 and con.execute("PRAGMA foreign_key_check").fetchone():
                    raise sqlite3.IntegrityError("Broken reference after rebuilding series")
                con.commit()
                con.execute("PRAGMA foreign_keys=ON")
            except BaseException:
                if con.in_transaction:
                    con.execute("ROLLBACK")
                raise
    finally:
        con.close()
