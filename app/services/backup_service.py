import os
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from app.database.connection import BASE_DIR, DATABASE_PATH

BACKUP_DIR = BASE_DIR / "backups"


def create_backup(daily=False):
    """Return the verified backup path, or None if today's copy exists."""
    source = Path(DATABASE_PATH)
    if not source.is_file():
        raise FileNotFoundError(source)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    name = (f"daily_{now:%Y-%m-%d}.db" if daily else
            f"manual_{now:%Y-%m-%d_%H-%M-%S}_{uuid4().hex[:8]}.db")
    target = BACKUP_DIR / name
    if daily and target.exists():
        with closing(sqlite3.connect(target.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            if db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]:
                return None
    temp = BACKUP_DIR / f".{uuid4().hex}.part"
    try:
        src = sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
        try:
            dst = sqlite3.connect(temp)
            try:
                src.backup(dst, pages=128, sleep=0.1)
                if dst.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise RuntimeError("Проверка целостности копии не пройдена")
            finally:
                dst.close()
        finally:
            src.close()
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)
    if daily:
        copies = sorted(BACKUP_DIR.glob("daily_????-??-??.db"), reverse=True)
        for old in copies[30:]:
            old.unlink()
    return target
