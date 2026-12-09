import logging

from PySide6.QtCore import QObject, Signal, Qt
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
from app.services.order_duplicate_service import address_key, find_active_duplicates
from app.services.client_phone import phone_key
from app.services.client_service import get_client_by_phone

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
        self._original_address = None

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

        if (self.order_id is None or
                address_key(address) != address_key(self._original_address)):
            if not self.confirm_address(address):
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

        message = "Заявка сохранена!"
        if self.order_id is None:
            if phone_key(phone) is None:
                message += "\nКарточка клиента не создана: не указан корректный телефон."
            else:
                try:
                    client = get_client_by_phone(phone)
                except Exception as error:
                    logging.getLogger(__name__).error(
                        "Не удалось проверить карточку клиента (%s)", type(error).__name__
                    )
                    message += "\nПроверьте карточку клиента в разделе «Клиенты»."
                else:
                    if client is None:
                        message += "\nКарточка клиента не создана: неоднозначный номер. Проверьте раздел «Клиенты»."
                    else:
                        message += "\nКарточка клиента доступна в разделе «Клиенты»."
        QMessageBox.information(self, "Успешно", message)

        saved_id = self.order_id if self.order_id is not None else int(result)
        self.accept()
        order_events().saved.emit(saved_id)

    def confirm_address(self, address):
        try:
            duplicates = find_active_duplicates(address, exclude_id=self.order_id)
        except Exception as error:
            logging.getLogger(__name__).error(
                "Не удалось проверить повторные заявки (%s)", type(error).__name__
            )
            text = "Не удалось проверить наличие повторных заявок. Сохранить без проверки?"
            title = "Проверка адреса недоступна"
        else:
            if not duplicates:
                return True
            lines = []
            for row in duplicates[:8]:
                description = " ".join((row.description or "").split())
                if len(description) > 160:
                    description = description[:157] + "..."
                lines.append(f"№ {row.id} — {row.status}\n{row.address}\n{description}")
            if len(duplicates) > 8:
                lines.append(f"И ещё {len(duplicates) - 8} заявок.")
            title = "Возможная повторная заявка"
            text = ("По этому адресу уже есть активные заявки:\n\n"
                    + "\n\n".join(lines)
                    + "\n\nВсё равно сохранить заявку?")
        dialog = QMessageBox(self)
        dialog.setIcon(QMessageBox.Icon.Warning)
        dialog.setWindowTitle(title)
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText(text)
        dialog.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        dialog.button(QMessageBox.StandardButton.Yes).setText("Всё равно сохранить")
        dialog.button(QMessageBox.StandardButton.No).setText("Вернуться")
        dialog.setDefaultButton(QMessageBox.StandardButton.No)
        dialog.setEscapeButton(QMessageBox.StandardButton.No)
        return dialog.exec() == QMessageBox.StandardButton.Yes

    def load_order(self):

        order = get_order_by_id(self.order_id)

        if order is None:
            self.save_button.setEnabled(False)
            return

        self.name_input.setText(order.client_name)
        self.phone_input.setText(order.phone)
        self._original_address = order.address
        self.address_input.setText(order.address)

        self.description_input.setPlainText(
            order.description
        )

        self.priority_input.setCurrentText(
            order.priority
        )