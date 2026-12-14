import sqlite3

from pathlib import Path
from datetime import datetime
from contextlib import closing


db_path = Path("dispatcher.db").resolve()

if not db_path.is_file():
    raise FileNotFoundError(db_path)

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

backup_path = db_path.with_name(
    f"dispatcher_backup_{timestamp}.db"
)

with closing(sqlite3.connect(db_path)) as conn:

    columns = conn.execute(
        "PRAGMA table_info(crews)"
    ).fetchall()

    if not columns:
        raise RuntimeError("Таблица crews не найдена")

    with closing(sqlite3.connect(backup_path)) as backup:
        conn.backup(backup)

    with conn:
        conn.execute("BEGIN IMMEDIATE")

        column_names = [column[1] for column in columns]

        if "max_user_id" not in column_names:
            conn.execute("""
                ALTER TABLE crews
                ADD COLUMN max_user_id BIGINT
            """)

        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
            ix_crews_max_user_id
            ON crews(max_user_id)
        """)

print("Миграция успешно выполнена!")
print("Резервная копия:", backup_path)