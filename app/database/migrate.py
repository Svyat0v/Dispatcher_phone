from sqlalchemy import inspect, text

from app.database.connection import engine


def migrate_calls():

    inspector = inspect(engine)

    if not inspector.has_table("calls"):
        print("Таблица calls отсутствует")
        return

    columns = {
        column["name"]
        for column in inspector.get_columns("calls")
    }

    new_columns = {
        "answered_at": "DATETIME",
        "ended_at": "DATETIME",
        "duration": "INTEGER",
        "client_id": "INTEGER REFERENCES clients(id)",
        "asterisk_id": "VARCHAR(100)",
        "recording_path": "VARCHAR(500)"
    }

    with engine.begin() as connection:

        for name, column_type in new_columns.items():

            if name not in columns:

                connection.execute(
                    text(
                        f"ALTER TABLE calls "
                        f"ADD COLUMN {name} {column_type}"
                    )
                )

                print(f"Добавлено поле: {name}")

    print("Миграция завершена")

def migrate_orders():

    inspector = inspect(engine)

    if not inspector.has_table("orders"):
        return

    columns = {
        column["name"]
        for column in inspector.get_columns("orders")
    }

    if "call_id" not in columns:

        with engine.begin() as connection:

            connection.execute(
                text(
                    "ALTER TABLE orders "
                    "ADD COLUMN call_id "
                    "INTEGER REFERENCES calls(id)"
                )
            )

        print("Добавлено поле orders.call_id")

if __name__ == "__main__":
    migrate_calls()
    migrate_orders()
