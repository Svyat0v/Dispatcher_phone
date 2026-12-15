"""Install the existing MAX schema on first launch, including older installed databases."""
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

COLUMNS = {
    "max_send_state": "VARCHAR(16)",
    "max_message_id": "VARCHAR",
    "max_recipient_id": "BIGINT",
    "max_payload_hash": "VARCHAR(64)",
    "max_sent_at": "DATETIME",
    "max_accepted_at": "DATETIME",
}

# Protect snapshots during the network call, even across SQLite connections.
TRIGGERS = (
    """CREATE TRIGGER IF NOT EXISTS max_order_busy_update
       BEFORE UPDATE OF crew_id, status, address, description, priority ON orders
       WHEN OLD.max_send_state = 'sending'
       BEGIN SELECT RAISE(ABORT, 'MAX send in progress'); END""",
    """CREATE TRIGGER IF NOT EXISTS max_order_busy_delete
       BEFORE DELETE ON orders WHEN OLD.max_send_state = 'sending'
       BEGIN SELECT RAISE(ABORT, 'MAX send in progress'); END""",
    """CREATE TRIGGER IF NOT EXISTS max_crew_busy_update
       BEFORE UPDATE OF max_user_id, phone ON crews
       WHEN (NEW.max_user_id IS NOT OLD.max_user_id OR NEW.phone IS NOT OLD.phone)
        AND EXISTS (SELECT 1 FROM orders WHERE crew_id = OLD.id AND max_send_state = 'sending')
       BEGIN SELECT RAISE(ABORT, 'MAX send in progress'); END""",
    """CREATE TRIGGER IF NOT EXISTS max_crew_busy_delete
       BEFORE DELETE ON crews
       WHEN EXISTS (SELECT 1 FROM orders WHERE crew_id = OLD.id AND max_send_state = 'sending')
       BEGIN SELECT RAISE(ABORT, 'MAX send in progress'); END""",
)



def _needs_update(conn):
    orders = {r[1] for r in conn.execute("PRAGMA table_info(orders)")}
    crews = {r[1] for r in conn.execute("PRAGMA table_info(crews)")}
    if not {"id", "crew_id", "status", "address", "description", "priority"} <= orders:
        raise RuntimeError("Не найдена таблица orders")
    if not {"id", "phone"} <= crews:
        raise RuntimeError("Не найдена таблица crews")
    triggers = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
    required_triggers = {"max_order_busy_update", "max_order_busy_delete", "max_crew_busy_update", "max_crew_busy_delete"}
    unique = False
    for row in conn.execute("PRAGMA index_list(crews)"):
        if row[2] and not row[4]:
            name = row[1].replace('"', '""')
            fields = [r[2] for r in conn.execute(f'PRAGMA index_info("{name}")')]
            if fields == ["max_user_id"]:
                unique = True
    return not (set(COLUMNS) <= orders and "max_user_id" in crews and unique and required_triggers <= triggers)


def ensure_max_schema(db_path=None):
    if db_path is None:
        from app.database.connection import DATABASE_PATH
        db_path = DATABASE_PATH
    db_path = Path(db_path).resolve()
    if not db_path.is_file():
        raise FileNotFoundError(db_path)
    with closing(sqlite3.connect(db_path, timeout=10)) as conn:
        if not _needs_update(conn):
            return None
        backup_path = db_path.with_name(f"{db_path.stem}_before_max_startup_{datetime.now():%Y%m%d_%H%M%S_%f}{db_path.suffix}")
        with closing(sqlite3.connect(backup_path)) as backup:
            conn.backup(backup)
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            crews = {r[1] for r in conn.execute("PRAGMA table_info(crews)")}
            if "max_user_id" not in crews:
                conn.execute("ALTER TABLE crews ADD COLUMN max_user_id BIGINT")
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_crews_max_user_id ON crews(max_user_id)")
            orders = {r[1] for r in conn.execute("PRAGMA table_info(orders)")}
            for name, sql_type in COLUMNS.items():
                if name not in orders:
                    conn.execute(f"ALTER TABLE orders ADD COLUMN {name} {sql_type}")
            for trigger in TRIGGERS:
                conn.execute(trigger)
            if _needs_update(conn):
                raise RuntimeError("Не удалось установить схему MAX")
        return backup_path
