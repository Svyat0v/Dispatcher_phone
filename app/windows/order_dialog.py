from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QFormLayout,
    QLineEdit,
    QTextEdit,
    QComboBox,
    QPushButton,
    QMessageBox,
    QLabel
)

from app.windows.address_completion import AddressCompletion

from app.services.order_service import (
    add_order,
    get_order_by_id,
    update_order,
)


class _OrderEvents(QObject):
    saved = Signal(int)


def order_events():
    """Один сигнал для всех форм заявок, включая карточку звонка."""
    app = QApplication.instance()
    events = getattr(app, "_dispatcher_order_events", None)
    if events is None:
        events = _OrderEvents(app)
        app._dispatcher_order_events = events
    return events


class OrderDialog(QDialog):

    def __init__(
            self,
            parent=None,
            initial_name="",
            initial_phone="",
            initial_address="",
            call_id=None,
            order_id=None
    ):
        super().__init__(parent)

        self.call_id = call_id
        self.order_id = order_id

        self.setWindowTitle("Новая заявка")
        self.resize(500, 450)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.name_input = QLineEdit()
        self.phone_input = QLineEdit()
        self.address_input = QLineEdit()
        self.address_input.setPlaceholderText("Тверь, ул. Советская, д. 10")

        self.name_input.setText(initial_name)
        self.phone_input.setText(initial_phone)
        self.address_input.setText(initial_address)

        self.description_input = QTextEdit()

        self.priority_input = QComboBox()
        self.priority_input.addItems([
            "Обычная",
            "Срочная",
            "Аварийная"
        ])

        form.addRow("ФИО:", self.name_input)
        form.addRow("Телефон:", self.phone_input)
        form.addRow("Адрес:", self.address_input)
        self.address_hint = QLabel()
        form.addRow("", self.address_hint)
        self.address_completion = AddressCompletion(self.address_input, self.address_hint, self)
        form.addRow("Описание:", self.description_input)
        form.addRow("Приоритет:", self.priority_input)

        layout.addLayout(form)

        self.save_button = QPushButton("Создать заявку")
        layout.addWidget(self.save_button)

        self.save_button.clicked.connect(self.save_order)

        if self.order_id is not None:

            self.setWindowTitle("Редактирование заявки")
            self.save_button.setText("Сохранить изменения")

            self.load_order()

        if self.address_input.text():
            self.address_completion.timer.start()

    def save_order(self):

        name = self.name_input.text().strip()
        phone = self.phone_input.text().strip()
        address = self.address_input.text().strip()
        description = self.description_input.toPlainText().strip()
        priority = self.priority_input.currentText()

        if not name or not phone or not address or not description:
            QMessageBox.warning(
                self,
                "Ошибка",
                "Заполните все обязательные поля!"
            )
            return

        if self.order_id is None:

            result = add_order(
                client_name=name,
                phone=phone,
                address=address,
                description=description,
                priority=priority,
                call_id=self.call_id
            )

        else:

            result = update_order(
                order_id=self.order_id,
                client_name=name,
                phone=phone,
                address=address,
                description=description,
                priority=priority
            )

        if not result:

            QMessageBox.warning(
                self,
                "Ошибка",
                "Не удалось сохранить заявку!"
            )
            return

        QMessageBox.information(
            self,
            "Успешно",
            "Заявка сохранена!"
        )

        saved_id = self.order_id if self.order_id is not None else int(result)
        self.accept()
        order_events().saved.emit(saved_id)

    def load_order(self):

        order = get_order_by_id(self.order_id)

        if order is None:
            self.save_button.setEnabled(False)
            return

        self.name_input.setText(order.client_name)
        self.phone_input.setText(order.phone)
        self.address_input.setText(order.address)

        self.description_input.setPlainText(
            order.description
        )

        self.priority_input.setCurrentText(
            order.priority
        )