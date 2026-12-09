from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QPushButton, QMessageBox, QTextEdit
)
from app.services.client_service import get_client_by_id
from app.windows.client_orders_dialog import ClientOrdersDialog


class ClientCardDialog(QDialog):
    def __init__(self, client_id, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Карточка клиента")
        self.resize(500, 360)
        layout = QVBoxLayout(self)
        client = get_client_by_id(client_id)
        if client is None:
            layout.addWidget(QLabel("Клиент не найден."))
        else:
            for text in (f"ID: {client.id}", f"ФИО: {client.full_name}",
                         f"Телефон: {client.phone}", f"Адрес: {client.address or 'Не указан'}"):
                label = QLabel()
                label.setTextFormat(Qt.TextFormat.PlainText)
                label.setText(text)
                label.setWordWrap(True)
                label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                layout.addWidget(label)
            layout.addWidget(QLabel("Описание клиента:"))
            description = QTextEdit()
            description.setReadOnly(True)
            description.setPlainText(client.comment or "Описание не заполнено.")
            layout.addWidget(description, 1)
            self.history_button = QPushButton("История заявок")
            self.history_button.clicked.connect(self.open_order_history)
            layout.addWidget(self.history_button)
        self.client_id = client_id
        self.close_button = QPushButton("Закрыть")
        layout.addWidget(self.close_button)
        self.close_button.clicked.connect(self.accept)

    def open_order_history(self):
        ClientOrdersDialog(client_id=self.client_id, parent=self).exec()
