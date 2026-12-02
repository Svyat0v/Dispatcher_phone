from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QFormLayout, QGroupBox, QLineEdit,
    QSpinBox, QLabel, QDialogButtonBox, QMessageBox
)
from app.services.settings_service import ConnectionSettings, save_settings


class SettingsDialog(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Настройки подключения")
        self.resize(460, 340)
        layout = QVBoxLayout(self)

        ami_group = QGroupBox("Asterisk (AMI)")
        ami_form = QFormLayout(ami_group)
        self.ami_host = QLineEdit(settings.ami_host)
        self.ami_port = QSpinBox()
        self.ami_port.setRange(1, 65535)
        self.ami_port.setValue(settings.ami_port)
        self.ami_username = QLineEdit(settings.ami_username)
        ami_form.addRow("Адрес:", self.ami_host)
        ami_form.addRow("Порт:", self.ami_port)
        ami_form.addRow("Пользователь:", self.ami_username)
        layout.addWidget(ami_group)

        ssh_group = QGroupBox("Сервер записей (SFTP)")
        ssh_form = QFormLayout(ssh_group)
        self.ssh_host = QLineEdit(settings.ssh_host)
        self.ssh_port = QSpinBox()
        self.ssh_port.setRange(1, 65535)
        self.ssh_port.setValue(settings.ssh_port)
        self.ssh_username = QLineEdit(settings.ssh_username)
        ssh_form.addRow("Адрес:", self.ssh_host)
        ssh_form.addRow("Порт:", self.ssh_port)
        ssh_form.addRow("Пользователь:", self.ssh_username)
        layout.addWidget(ssh_group)

        hint = QLabel("При SSH-туннеле адрес AMI — 127.0.0.1. Пароли вводятся при подключении и не сохраняются.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Сохранить")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Отмена")
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def save(self):
        try:
            settings = ConnectionSettings(
                ami_host=self.ami_host.text().strip(),
                ami_port=self.ami_port.value(),
                ami_username=self.ami_username.text().strip(),
                ssh_host=self.ssh_host.text().strip(),
                ssh_port=self.ssh_port.value(),
                ssh_username=self.ssh_username.text().strip()
            )
            save_settings(settings)
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, "Ошибка настроек", str(error))
            return
        self.settings = settings
        self.accept()
