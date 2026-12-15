from PySide6.QtCore import Slot
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QVBoxLayout,
)
from app.integrations.max_bot.config import load_settings, save_settings, valid_token, MaxSettings
from app.integrations.max_bot.worker import MaxCheckWorker


class MaxSettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Настройки MAX')
        self.setMinimumWidth(440)
        self.worker = None
        self.checked = None
        self.settings_error = False
        try:
            self.initial = load_settings()
        except (ValueError, OSError):
            self.initial = MaxSettings()
            self.settings_error = True
        layout = QVBoxLayout(self)
        title = QLabel('Интеграция MAX')
        title.setObjectName('sectionTitle')
        layout.addWidget(title)
        note = QLabel('Ключ хранится в защищённом хранилище текущего пользователя Windows. '
                      'Изменения вступят в силу после перезапуска программы.')
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addWidget(QLabel('Токен бота'))
        self.token = QLineEdit(self.initial.token)
        self.token.setEchoMode(QLineEdit.EchoMode.Password)
        self.token.setPlaceholderText('Вставьте токен из MAX для бизнеса')
        self.token.setMaxLength(4096)
        self.token.textChanged.connect(self.invalidate_check)
        layout.addWidget(self.token)
        self.show_token = QCheckBox('Показать токен')
        self.show_token.toggled.connect(lambda checked: self.token.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password))
        layout.addWidget(self.show_token)
        self.auto = QCheckBox('Запускать бота вместе с программой')
        self.auto.setChecked(self.initial.auto_start)
        layout.addWidget(self.auto)
        self.status = QLabel('Проверьте подключение перед сохранением.')
        self.status.setWordWrap(True)
        from PySide6.QtCore import Qt
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        if self.settings_error:
            self.status.setText('Защищённые настройки не читаются. Обратитесь к администратору.')
        layout.addWidget(self.status)
        row = QHBoxLayout()
        self.check_button = QPushButton('Проверить подключение')
        self.save_button = QPushButton('Сохранить')
        self.save_button.setProperty('primary', True)
        self.cancel_button = QPushButton('Отмена')
        self.check_button.clicked.connect(self.check_connection)
        self.save_button.clicked.connect(self.save)
        self.cancel_button.clicked.connect(self.reject)
        for button in (self.check_button, self.save_button, self.cancel_button):
            row.addWidget(button)
        layout.addLayout(row)
        self.save_button.setEnabled(False)
        self.check_button.setEnabled(not self.settings_error)

    def invalidate_check(self):
        self.checked = None
        self.save_button.setEnabled(False)
        self.status.setText('Проверьте подключение перед сохранением.')

    def check_connection(self):
        if self.worker is not None or self.settings_error:
            return
        token = self.token.text().strip()
        if not valid_token(token):
            self.status.setText('Введите действительный токен без пробелов.')
            return
        if self.initial.token and self.initial.bot_id is None and token != self.initial.token:
            self.status.setText('Сначала сохраните прежний токен из .env, чтобы зафиксировать ID бота.')
            return
        self.checked = None
        self.save_button.setEnabled(False)
        self.status.setText('Проверка подключения…')
        self.token.setEnabled(False)
        self.check_button.setEnabled(False)
        self.cancel_button.setEnabled(False)
        self.worker = MaxCheckWorker(token, self)
        self.worker.result.connect(self.on_result)
        self.worker.finished.connect(self.on_finished)
        self.worker.start()

    @Slot(object, str)
    def on_result(self, info, error):
        if info is None:
            self.status.setText(error)
            return
        if self.initial.bot_id is not None and info['user_id'] != self.initial.bot_id:
            self.status.setText('Это другой бот. Замена запрещена: существующие заявки связаны со старым ботом.')
            return
        self.checked = (self.worker.token, info['user_id'])
        name = str(info.get('first_name') or info.get('username') or 'Бот MAX')[:100]
        self.status.setText(f'Подключение успешно: {name}')

    @Slot()
    def on_finished(self):
        worker = self.worker
        self.worker = None
        worker.deleteLater()
        self.token.setEnabled(True)
        self.check_button.setEnabled(True)
        self.cancel_button.setEnabled(True)
        self.save_button.setEnabled(self.checked is not None)

    def save(self):
        if self.worker is not None or self.checked is None:
            return
        token, bot_id = self.checked
        if token != self.token.text().strip():
            self.invalidate_check()
            return
        try:
            save_settings(token, self.auto.isChecked(), bot_id)
        except (ValueError, OSError):
            QMessageBox.warning(self, 'MAX', 'Не удалось сохранить защищённые настройки MAX.')
            return
        QMessageBox.information(self, 'MAX', 'Настройки сохранены. Перезапустите программу, чтобы применить их.')
        self.accept()

    def reject(self):
        if self.worker is None:
            super().reject()

    def closeEvent(self, event):
        if self.worker is not None:
            event.ignore()
        else:
            super().closeEvent(event)
