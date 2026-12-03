from PySide6.QtWidgets import (
    QDialog,
    QMessageBox,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton
)
from PySide6.QtCore import Qt
from app.windows.client_card_dialog import ClientCardDialog
from app.windows.order_dialog import OrderDialog



class IncomingCallDialog(QDialog):

    def __init__(
        self,
        phone,
        client_name,
        address=None,
        client_id=None,
        parent=None,
        call_id=None,
        real_call=False,
    ):
        super().__init__(parent)

        self.phone = phone
        self.client_name = client_name
        self.address = address
        self.client_id = client_id
        self.call_id = call_id
        self.real_call = real_call

        self.setWindowTitle("Входящий звонок")
        self.resize(400, 220)

        layout = QVBoxLayout(self)

        self.phone_label = QLabel(f"Номер: {phone}")
        self.client_label = QLabel(f"Клиент: {client_name}")
        self.address_label = QLabel(
            f"Адрес: {address or 'Не указан'}"
            )

        buttons_layout = QHBoxLayout()

        self.answer_button = QPushButton("Принять")
        self.reject_button = QPushButton("Отклонить")
        self.client_button = QPushButton("Карточка клиента")

        buttons_layout.addWidget(self.answer_button)
        buttons_layout.addWidget(self.reject_button)

        self.answer_button.clicked.connect(self.answer_call)
        self.reject_button.clicked.connect(self.reject_call)
        self.client_button.clicked.connect(self.open_client_card)

        self.create_order_button = QPushButton(
            "Создать заявку"
        )

        layout.addWidget(self.create_order_button)

        self.create_order_button.clicked.connect(
            self.create_order
        )

        layout.addWidget(self.client_button)
        layout.addWidget(self.address_label)
        layout.addWidget(self.phone_label)
        layout.addWidget(self.client_label)
        layout.addLayout(buttons_layout)

        if self.real_call:
            self.answer_button.hide()
            self.reject_button.hide()
            self.close_button = QPushButton("Закрыть")
            self.close_button.clicked.connect(self.reject)
            buttons_layout.addWidget(self.close_button)
            layout.addWidget(QLabel("Управление звонком — на телефоне."))

    def mark_finished(self):
        self.setWindowTitle("Разговор завершён")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)


    def answer_call(self):
        self.done(1)


    def reject_call(self):
        self.done(2)

    def open_client_card(self):

        if self.client_id is None:
            QMessageBox.warning(
                self,
                "Клиент не найден",
                "Этот номер отсутствует в базе клиентов."
            )
            return

        dialog = ClientCardDialog(
            client_id=self.client_id,
            parent=self
        )

        dialog.exec()

    def create_order(self):

        if self.client_id is not None:
            name = self.client_name
        else:
            name = ""

        dialog = OrderDialog(
            parent=self,
            initial_name=name,
            initial_phone=self.phone,
            initial_address=self.address or "",
            call_id=self.call_id
        )

        dialog.exec()
