from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTabWidget, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QMessageBox
)

from app.services.crew_service import get_crew_by_id, get_crew_orders
from app.windows.order_history_dialog import OrderHistoryDialog


class CrewOrdersDialog(QDialog):
    def __init__(self, crew_id, parent=None):
        super().__init__(parent)
        self.crew_id = crew_id
        crew = get_crew_by_id(crew_id)
        self.setWindowTitle("Заявки исполнителя")
        self.resize(1000, 550)
        layout = QVBoxLayout(self)
        self.title = QLabel(crew.name if crew else "Исполнитель не найден")
        layout.addWidget(self.title)
        self.tabs = QTabWidget()
        self.current_table = self.create_table()
        self.history_table = self.create_table()
        self.tabs.addTab(self.current_table, "Текущие заявки")
        self.tabs.addTab(self.history_table, "Завершённые заявки")
        layout.addWidget(self.tabs)

        buttons = QHBoxLayout()
        refresh_button = QPushButton("Обновить")
        refresh_button.clicked.connect(self.load_orders)
        history_button = QPushButton("История выбранной заявки")
        history_button.clicked.connect(self.open_order_history)
        close_button = QPushButton("Закрыть")
        close_button.clicked.connect(self.accept)
        buttons.addWidget(refresh_button)
        buttons.addWidget(history_button)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)
        self.load_orders()

    @staticmethod
    def create_table():
        table = QTableWidget()
        table.setColumnCount(8)
        table.setHorizontalHeaderLabels([
            "ID", "Дата создания", "Заявитель", "Телефон", "Адрес",
            "Описание", "Приоритет", "Статус"
        ])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        return table

    def load_orders(self):
        orders = get_crew_orders(self.crew_id)
        current = [o for o in orders if o.status not in ("Выполнена", "Отменена")]
        history = [o for o in orders if o.status in ("Выполнена", "Отменена")]
        self.fill_table(self.current_table, current)
        self.fill_table(self.history_table, history)
        self.tabs.setTabText(0, f"Текущие заявки ({len(current)})")
        self.tabs.setTabText(1, f"Завершённые заявки ({len(history)})")

    @staticmethod
    def fill_table(table, orders):
        table.clearSelection()
        table.setRowCount(len(orders))
        for row, order in enumerate(orders):
            values = [
                order.id,
                order.created_at.strftime("%d.%m.%Y %H:%M") if order.created_at else "—",
                order.client_name, order.phone, order.address,
                order.description, order.priority, order.status
            ]
            for column, value in enumerate(values):
                table.setItem(row, column, QTableWidgetItem(str(value or "")))

    def open_order_history(self):
        table = self.tabs.currentWidget()
        row = table.currentRow()
        item = table.item(row, 0) if row >= 0 else None
        if item is None or not table.selectedItems():
            QMessageBox.warning(self, "Внимание", "Выберите заявку!")
            return
        dialog = OrderHistoryDialog(int(item.text()), parent=self)
        dialog.exec()
