from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QLabel,
    QLineEdit,
    QTextEdit,
    QPushButton
)
from app.services.client_service import add_client, update_client
from PySide6.QtWidgets import QMessageBox


class AddClientDialog(QDialog):

    def __init__(self, parent=None, client=None):
        super().__init__(parent)

        self.client = client

        self.setWindowTitle("Добавление клиента")
        self.resize(460, 420)

        layout = QVBoxLayout(self)

        self.name_input = QLineEdit()
        self.phone_input = QLineEdit()
        self.address_input = QLineEdit()
        self.comment_input = QTextEdit()
        self.comment_input.setPlaceholderText("Особенности обращения, предпочтительный способ связи…")
        self.comment_input.setMinimumHeight(90)

        if self.client:
            self.setWindowTitle("Редактирование клиента")
            self.name_input.setText(self.client.full_name)
            self.phone_input.setText(self.client.phone)
            self.address_input.setText(self.client.address or "")
            self.comment_input.setPlainText(self.client.comment or "")

        layout.addWidget(QLabel("ФИО:"))
        layout.addWidget(self.name_input)

        layout.addWidget(QLabel("Телефон:"))
        layout.addWidget(self.phone_input)

        layout.addWidget(QLabel("Адрес:"))
        layout.addWidget(self.address_input)

        layout.addWidget(QLabel("Описание клиента (до 500 символов):"))
        layout.addWidget(self.comment_input)

        self.save_button = QPushButton("Сохранить")
        self.save_button.clicked.connect(self.save_client)
        layout.addWidget(self.save_button)

    def save_client(self):
        name = self.name_input.text().strip()
        phone = self.phone_input.text().strip()
        address = self.address_input.text().strip()
        comment = self.comment_input.toPlainText().strip()

        if not name or not phone:
            QMessageBox.warning(self, "Ошибка", "Заполните ФИО и телефон!")
            return

        if len(comment) > 500:
            QMessageBox.warning(self, "Ошибка", "Описание должно содержать не более 500 символов.")
            return

        if self.client:
            success = update_client(
                client_id=self.client.id,
                full_name=name,
                phone=phone,
                address=address,
                comment=comment
            )
        else:
            success = add_client(
                full_name=name,
                phone=phone,
                address=address,
                comment=comment
            )

        if success:
            self.accept()
        else:
            QMessageBox.warning(
                self,
                "Ошибка сохранения",
                "Не удалось сохранить клиента. Возможно, номер телефона уже существует."
            )
