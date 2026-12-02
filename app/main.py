import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from app.database.init_db import create_database
from app.database.migrate import (
    migrate_calls,
    migrate_orders,
    migrate_order_history
)
from app.windows.main_window import MainWindow


def main():

    create_database()

    migrate_calls()
    migrate_orders()
    migrate_order_history()

    app = QApplication(sys.argv)

    if getattr(sys, "frozen", False):

        resource_dir = Path(sys._MEIPASS)

    else:

        resource_dir = Path(__file__).resolve().parents[1]

    icon_path = resource_dir / "assets" / "dispatcher.ico"

    app.setWindowIcon(QIcon(str(icon_path)))

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()