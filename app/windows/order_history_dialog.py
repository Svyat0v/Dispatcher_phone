from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QAbstractItemView,
    QPushButton,
    QLabel
)

from app.services.order_history_service import (
    get_order_history
)


class OrderHistoryDialog(QDialog):

    def __init__(self, order_id, parent=None):
        super().__init__(parent)

        self.order_id = order_id

        self.setWindowTitle(
            f"История заявки №{order_id}"
        )

        self.resize(800, 450)

        layout = QVBoxLayout(self)

        self.title = QLabel(
            f"История изменений заявки №{order_id}"
        )

        layout.addWidget(self.title)

        self.table = QTableWidget()

        self.table.setColumnCount(4)

        self.table.setHorizontalHeaderLabels([
            "Дата и время",
            "Действие",
            "Было",
            "Стало"
        ])

        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )

        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        layout.addWidget(self.table)

        self.close_button = QPushButton("Закрыть")

        self.close_button.clicked.connect(self.accept)

        layout.addWidget(self.close_button)

        self.load_history()

    def load_history(self):

        history = get_order_history(self.order_id)

        self.table.setRowCount(len(history))

        for row, item in enumerate(history):

            values = [
                item.created_at.strftime(
                    "%d.%m.%Y %H:%M:%S"
                ),
                item.action,
                item.old_value or "—",
                item.new_value or "—"
            ]

            for column, value in enumerate(values):

                self.table.setItem(
                    row,
                    column,
                    QTableWidgetItem(value)
                )
