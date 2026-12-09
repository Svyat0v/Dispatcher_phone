from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTableWidget,
    QTableWidgetItem, QHeaderView, QTextEdit, QMessageBox
)
from app.services.client_service import get_client_by_id
from app.services.client_orders_service import get_client_orders
from app.windows.table_copy import enable_table_copy


class ClientOrdersDialog(QDialog):
    def __init__(self, client_id, parent=None):
        super().__init__(parent)
        self.setWindowTitle("История заявок клиента")
        self.resize(960, 520)
        layout = QVBoxLayout(self)
        client = get_client_by_id(client_id)
        title = QLabel()
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setWordWrap(True)
        title.setText(f"{client.full_name} | {client.phone}" if client else "Клиент не найден")
        layout.addWidget(title)
        orders = get_client_orders(client_id) if client else []
        layout.addWidget(QLabel(f"Всего заявок: {len(orders)}"))
        self.table = QTableWidget(len(orders), 6)
        self.table.setHorizontalHeaderLabels(["ID", "Дата", "Адрес", "Описание", "Приоритет", "Статус"])
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        enable_table_copy(self.table)
        for row, order in enumerate(orders):
            values = [str(order.id), order.created_at.strftime("%d.%m.%Y %H:%M") if order.created_at else "",
                      order.address or "", order.description or "", order.priority or "", order.status or ""]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                self.table.setItem(row, col, item)
        layout.addWidget(self.table, 1)
        self.details = QTextEdit()
        self.details.setReadOnly(True)
        self.details.setMaximumHeight(110)
        self.details.setPlaceholderText("Выберите заявку для просмотра полного описания")
        layout.addWidget(self.details)
        self.table.itemSelectionChanged.connect(self.show_details)
        buttons = QHBoxLayout()
        self.history_button = QPushButton("История выбранной заявки")
        self.history_button.setEnabled(False)
        self.history_button.clicked.connect(self.open_selected_history)
        buttons.addWidget(self.history_button)
        buttons.addStretch()
        close_button = QPushButton("Закрыть")
        close_button.clicked.connect(self.accept)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)
        self.table.cellDoubleClicked.connect(lambda _row, _col: self.open_selected_history())

    def show_details(self):
        row = self.table.currentRow()
        selected = row >= 0 and bool(self.table.selectedItems())
        self.history_button.setEnabled(selected)
        self.details.setPlainText(self.table.item(row, 3).text() if selected else "")

    def open_selected_history(self):
        row = self.table.currentRow()
        if row < 0 or not self.table.selectedItems():
            return
        # Повторно используем существующий журнал изменений заявки.
        from app.windows.order_history_dialog import OrderHistoryDialog
        OrderHistoryDialog(order_id=int(self.table.item(row, 0).text()), parent=self).exec()
