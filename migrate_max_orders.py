"""SQLite migration for MAX order delivery. Close all application processes first."""
import argparse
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


def project_db_path():
    from app.database.connection import SessionLocal
    with SessionLocal() as session:
        url = session.get_bind().url
    if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
        raise RuntimeError("Ожидалась файловая база SQLite")
    if url.database.startswith("file:") or url.query.get("uri"):
        raise RuntimeError("SQLite URI не поддерживается миграцией")
    return Path(url.database).resolve()


def migrate(db_path, recover_id=None):
    db_path = Path(db_path).resolve()
    if not db_path.is_file():
        raise FileNotFoundError(db_path)
    backup_path = db_path.with_name(
        f"{db_path.stem}_before_max_orders_{datetime.now():%Y%m%d_%H%M%S_%f}{db_path.suffix}"
    )
    with closing(sqlite3.connect(db_path)) as conn:
        orders = {r[1] for r in conn.execute("PRAGMA table_info(orders)")}
        crews = {r[1] for r in conn.execute("PRAGMA table_info(crews)")}
        if not {"id", "crew_id", "status", "address", "description", "priority"} <= orders:
            raise RuntimeError("Не найдена ожидаемая таблица orders")
        if not {"id", "phone", "max_user_id"} <= crews:
            raise RuntimeError("Сначала выполните предыдущую миграцию MAX для crews")
        with closing(sqlite3.connect(backup_path)) as backup:
            conn.backup(backup)
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            orders = {r[1] for r in conn.execute("PRAGMA table_info(orders)")}
            for name, sql_type in COLUMNS.items():
                if name not in orders:
                    conn.execute(f"ALTER TABLE orders ADD COLUMN {name} {sql_type}")
            for trigger in TRIGGERS:
                conn.execute(trigger)
            if recover_id is not None:
                count = conn.execute(
                    "UPDATE orders SET max_send_state = 'unknown' WHERE id = ? AND max_send_state = 'sending'",
                    (recover_id,),
                ).rowcount
                print(f"Снята зависшая блокировка: {count}. Повторная отправка остаётся запрещена.")
    return backup_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recover", type=int, metavar="ORDER_ID",
                        help="Только после остановки ВСЕХ процессов: sending -> unknown")
    args = parser.parse_args()
    path = project_db_path()
    print("База:", path)
    print("Резервная копия:", migrate(path, args.recover))
    print("Миграция MAX для заявок успешно выполнена!")
