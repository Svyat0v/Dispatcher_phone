import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from app.database.init_db import create_database
from app.database.migrate import (
    migrate_calls,
    migrate_orders,
    migrate_order_history
)
from app.windows.main_window import MainWindow
from app.database.max_schema import ensure_max_schema


def main():

    app = QApplication(sys.argv)

    try:
        create_database()
        migrate_calls()
        migrate_orders()
        migrate_order_history()
        ensure_max_schema()
    except Exception as error:
        QMessageBox.critical(None, "База данных",
                             f"Не удалось подготовить базу ({type(error).__name__}). "
                             "Закройте другие экземпляры программы и проверьте резервные копии.")
        return 1

    if getattr(sys, "frozen", False):

        resource_dir = Path(sys._MEIPASS)

    else:

        resource_dir = Path(__file__).resolve().parents[1]

    icon_path = resource_dir / "assets" / "dispatcher.ico"

    app.setWindowIcon(QIcon(str(icon_path)))

    window = MainWindow()
    window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())