import logging

logger = logging.getLogger(__name__)

from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QPushButton,
    QStackedWidget,
    QLabel,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QDialog,
    QMenu
)
from PySide6.QtCore import QTimer
from app.services.backup_service import create_backup
from app.services.logging_service import setup_logging
from app.services.settings_service import ConnectionSettings, load_settings
from app.windows.settings_dialog import SettingsDialog
from app.windows.theme import apply_theme
from app.windows.clients_page import ClientsPage
from app.windows.calls_page import CallsPage
from app.windows.orders_page import OrdersPage
from app.windows.order_dialog import order_events
from app.windows.table_copy import enable_table_copy
from app.windows.crews_page import CrewsPage
from app.windows.reports_page import ReportsPage
from app.windows.incoming_call_dialog import IncomingCallDialog
from app.services.client_service import get_client_by_phone
from app.services.call_service import (
    add_call,
    answer_call,
    finish_call,
    update_recording_path,
    get_call_by_asterisk_id
)
from app.services.ami_worker import AMIWorker
from app.services.recording_worker import RecordingWorker
from app.telephony.ami_simulator import AmiSimulator
from app.telephony.call_handler import CallHandler


class MainWindow(QMainWindow):

    def __init__(self):
        setup_logging()
        super().__init__()
        logger.info("Главное окно запущено")

        self.setWindowTitle("Диспетчерская система МУП")
        self.resize(1200, 750)
        apply_theme()

        # Главное окно
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QHBoxLayout(central_widget)

        # Боковое меню
        sidebar_widget = QWidget()
        sidebar_widget.setObjectName("dispatcherSidebar")
        sidebar_widget.setFixedWidth(218)
        sidebar = QVBoxLayout(sidebar_widget)
        sidebar.setContentsMargins(12, 16, 12, 12)
        sidebar.setSpacing(7)

        brand = QLabel("Диспетчер 24")
        brand.setObjectName("brandTitle")
        sidebar.addWidget(brand)
        subtitle = QLabel("Диспетчерская служба МУП")
        subtitle.setObjectName("brandSubtitle")
        subtitle.setWordWrap(True)
        sidebar.addWidget(subtitle)
        sidebar.addSpacing(12)

        self.clients_button = QPushButton("Клиенты")
        self.calls_button = QPushButton("Звонки")
        self.orders_button = QPushButton("Заявки")
        self.crews_button = QPushButton("Исполнители")
        self.reports_button = QPushButton("Отчёты")

        sidebar.addWidget(self.clients_button)
        sidebar.addWidget(self.calls_button)
        sidebar.addWidget(self.orders_button)
        sidebar.addWidget(self.crews_button)
        sidebar.addWidget(self.reports_button)

        self.backup_button = QPushButton("Резервная копия БД")
        sidebar.addWidget(self.backup_button)
        self.backup_button.clicked.connect(self.backup_now)

        self.settings_button = QPushButton("Настройки")
        sidebar.addWidget(self.settings_button)
        settings_menu = QMenu(self.settings_button)
        settings_menu.addAction("Телефония / Asterisk", self.open_settings)
        settings_menu.addAction("Интеграция MAX", self.open_max_settings)
        self.settings_button.setMenu(settings_menu)

        self.max_worker = None
        self._closing_for_max = False
        self.max_status = QLabel("MAX: не запущен")
        self.max_status.setObjectName("telephonyStatus")
        self.max_status.setWordWrap(True)
        sidebar.addWidget(self.max_status)

        sidebar.addStretch()

        # Страницы приложения
        self.pages = QStackedWidget()

        self.clients_page = ClientsPage()
        self.calls_page = CallsPage()
        self.orders_page = OrdersPage()
        self.crews_page = CrewsPage()

        self.reports_page = ReportsPage()

        self.pages.addWidget(self.clients_page)  # 0
        self.pages.addWidget(self.calls_page)    # 1
        self.pages.addWidget(self.orders_page)   # 2
        self.pages.addWidget(self.crews_page)    # 3
        self.pages.addWidget(self.reports_page)  # 4

        # Размещаем меню и страницы
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(12)
        main_layout.addWidget(sidebar_widget)
        content_layout = QVBoxLayout()
        self.section_title = QLabel("Клиенты")
        self.section_title.setObjectName("sectionTitle")
        content_layout.addWidget(self.section_title)
        content_layout.addWidget(self.pages, 1)
        main_layout.addLayout(content_layout, 1)

        self.navigation_buttons = (
            self.clients_button, self.calls_button, self.orders_button,
            self.crews_button, self.reports_button
        )
        for button in self.navigation_buttons:
            button.setCheckable(True)
            button.setAutoExclusive(True)
        self.clients_button.setChecked(True)
        self.pages.currentChanged.connect(self.update_navigation)

        # Чередование строк и основные действия на существующих страницах.
        for page in (self.clients_page, self.calls_page, self.orders_page,
                     self.crews_page, self.reports_page):
            enable_table_copy(page.table)
            page.table.setAlternatingRowColors(True)
            page.table.verticalHeader().setDefaultSectionSize(34)
            page.table.verticalHeader().setVisible(False)
            for name in ("add_button", "refresh_button"):
                button = getattr(page, name, None)
                if button is not None:
                    button.setProperty("primary", True)

        # Подключаем кнопки меню
        self.clients_button.clicked.connect(
            lambda: self.pages.setCurrentIndex(0)
        )

        self.calls_button.clicked.connect(
            lambda: self.pages.setCurrentIndex(1)
        )

        self.orders_button.clicked.connect(
            lambda: self.pages.setCurrentIndex(2)
        )

        self.crews_button.clicked.connect(
            lambda: self.pages.setCurrentIndex(3)
        )

        self.reports_button.clicked.connect(
            lambda: self.pages.setCurrentIndex(4)
        )

        # Автоматическое обновление разделов
        self.pages.currentChanged.connect(
            self.refresh_current_page
        )

        # Настройки телефонии
        self.ami_worker = None
        self.ami_stopping = False
        self.ami_error = None

        self.call_handler = CallHandler()

        self.active_dialogs = {}
        self.active_call_records = {}
        self.recording_workers = {}

        self.settings_valid = True
        try:
            self.connection_settings = load_settings()
        except (ValueError, OSError) as error:
            self.connection_settings = ConnectionSettings()
            self.settings_valid = False
            logger.warning("Не удалось прочитать настройки (%s)", type(error).__name__)
            QTimer.singleShot(0, self.warn_settings)
        self.ssh_password = None

        self.call_handler.incoming_call.connect(
            self.on_incoming_call
        )

        self.call_handler.call_answered.connect(
            self.on_call_answered
        )

        self.call_handler.call_finished.connect(
            self.on_call_finished
        )

        self.telephony_status = QLabel(
            "Asterisk: не подключён"
        )

        self.telephony_status.setObjectName("telephonyStatus")
        self.telephony_status.setWordWrap(True)
        sidebar.addWidget(self.telephony_status)

        self.connect_ami_button = QPushButton(
            "Подключить Asterisk"
        )

        sidebar.addWidget(self.connect_ami_button)

        self.connect_ami_button.clicked.connect(
            self.toggle_ami
        )

        # Симулятор для разработки на ноутбуке
        self.ami_simulator = AmiSimulator()

        self.ami_simulator.event_received.connect(
            self.handle_ami_event
        )

        self.simulate_button = QPushButton(
            "Тестовый звонок"
        )

        sidebar.addWidget(self.simulate_button)

        self.simulate_button.clicked.connect(
            lambda: self.ami_simulator.simulate_incoming_call(
                "89001234567"
            )
        )

        order_events().saved.connect(self.refresh_client_after_order)
        QTimer.singleShot(0, self.backup_daily)
        QTimer.singleShot(0, self.start_max)

    def refresh_client_after_order(self, _order_id):
        index = self.pages.currentIndex()
        if index in (0, 1):
            self.refresh_current_page(index)

    def update_navigation(self, index):
        if 0 <= index < len(self.navigation_buttons):
            button = self.navigation_buttons[index]
            button.setChecked(True)
            self.section_title.setText(button.text())

    def warn_settings(self):
        QMessageBox.warning(self, "Настройки", "Не удалось прочитать settings.json. Откройте настройки, проверьте параметры и сохраните их перед подключением.")

    def open_settings(self):
        if self.ami_worker is not None or self.recording_workers:
            QMessageBox.information(self, "Настройки", "Сначала завершите подключение к Asterisk и загрузку записей. При необходимости перезапустите программу.")
            return
        dialog = SettingsDialog(self.connection_settings, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.connection_settings = dialog.settings
            self.settings_valid = True
            self.ssh_password = None
            logger.info("Настройки подключения сохранены")

    def open_max_settings(self):
        from app.windows.max_settings_dialog import MaxSettingsDialog
        dialog = MaxSettingsDialog(self)
        dialog.exec()

    def start_max(self):
        if self.max_worker is not None or self._closing_for_max:
            return
        try:
            from app.integrations.max_bot.config import active_settings
            from app.integrations.max_bot.worker import MaxWorker
            settings = active_settings()
            if not settings.token:
                self.max_status.setText("MAX: укажите токен в настройках")
                return
            if not settings.auto_start:
                self.max_status.setText("MAX: автозапуск отключён")
                return
            self.max_worker = MaxWorker(settings, self)
            self.max_worker.status.connect(self.on_max_status)
            self.max_worker.finished.connect(self.on_max_finished)
            self.max_worker.start()
        except Exception as error:
            logger.warning("Ошибка запуска MAX (%s)", type(error).__name__)
            self.max_status.setText("MAX: проверьте настройки")

    def on_max_status(self, status):
        if not self._closing_for_max:
            self.max_status.setText(f"MAX: {status}")

    def on_max_finished(self):
        if self.max_worker is not None:
            self.max_worker.deleteLater()
            self.max_worker = None
        if self._closing_for_max:
            self._closing_for_max = False
            QTimer.singleShot(0, self.close)

    def backup_daily(self):
        try:
            path = create_backup(daily=True)
            if path:
                logger.info("Ежедневная резервная копия создана")
        except Exception as error:
            logger.error("Ошибка резервного копирования (%s)", type(error).__name__)
            QMessageBox.warning(self, "Ошибка резервного копирования", str(error))

    def backup_now(self):
        try:
            path = create_backup()
            logger.info("Ручная резервная копия создана")
            QMessageBox.information(self, "Резервная копия создана", str(path))
        except Exception as error:
            logger.error("Ошибка резервного копирования (%s)", type(error).__name__)
            QMessageBox.warning(self, "Ошибка резервного копирования", str(error))

    def refresh_current_page(self, index):

        page = self.pages.widget(index)

        if isinstance(page, ClientsPage):
            page.load_clients()

        elif isinstance(page, CallsPage):
            page.load_calls()

        elif isinstance(page, OrdersPage):
            page.load_orders()
            page.load_crews_combo()

        elif isinstance(page, CrewsPage):
            page.load_crews()

        elif isinstance(page, ReportsPage):
            page.load_report()

    def toggle_ami(self):
        if self.ami_worker is None:
            self.start_ami()
        else:
            self.ami_stopping = True
            self.connect_ami_button.setEnabled(False)
            self.telephony_status.setText("Asterisk: отключение...")
            self.ami_worker.stop()

    def start_ami(self):

        if self.ami_worker is not None:
            return
        if not self.settings_valid:
            self.warn_settings()
            return

        password, ok = QInputDialog.getText(
            self,
            "Подключение к Asterisk",
            "Введите пароль AMI:",
            QLineEdit.EchoMode.Password
        )

        if not ok or not password:
            return

        ssh_password, ssh_ok = QInputDialog.getText(
            self,
            "Подключение SFTP",
            "Введите пароль Ubuntu:",
            QLineEdit.EchoMode.Password
        )

        if ssh_ok and ssh_password:
            self.ssh_password = ssh_password
        else:
            self.ssh_password = None

        self.ami_stopping = False
        self.ami_error = None
        self.ami_worker = AMIWorker(
            host=self.connection_settings.ami_host,
            port=self.connection_settings.ami_port,
            username=self.connection_settings.ami_username,
            password=password
        )

        self.ami_worker.event_received.connect(
            self.handle_real_ami_event
        )

        self.ami_worker.connected.connect(
            self.on_ami_connected
        )

        self.ami_worker.disconnected.connect(
            self.on_ami_disconnected
        )

        self.ami_worker.error_occurred.connect(
            self.on_ami_error
        )

        self.ami_worker.retrying.connect(
            self.on_ami_retrying
        )

        self.ami_worker.finished.connect(
            self.on_ami_thread_finished
        )

        self.telephony_status.setText(
            "Asterisk: подключение..."
        )

        self.connect_ami_button.setText("Отключить Asterisk")
        self.connect_ami_button.setEnabled(True)

        self.ami_worker.start()

    def on_ami_connected(self):

        if self.ami_stopping:
            return

        self.telephony_status.setText(
            "Asterisk: подключён"
        )

        logger.info("Подключение к Asterisk успешно")

    def on_ami_disconnected(self):
        logger.info("Asterisk отключён")
        if self.active_call_records:
            logger.warning("Связь потеряна при активных звонках; история может быть неполной")
            for dialog in self.active_dialogs.values():
                dialog.setWindowTitle("Связь с Asterisk потеряна")
        if not self.ami_stopping:
            self.telephony_status.setText("Asterisk: связь потеряна")

    def on_ami_retrying(self, delay):
        if not self.ami_stopping:
            self.telephony_status.setText(
                f"Asterisk: повтор через {delay} сек."
            )
            logger.info("Повтор подключения AMI через %s сек.", delay)

    def on_ami_error(self, error):
        self.ami_error = error
        if not self.ami_stopping:
            self.telephony_status.setText(f"Asterisk: ошибка — {error}")
        logger.error("Ошибка AMI (подробности в интерфейсе)")

    def handle_real_ami_event(self, event):

        self.call_handler.handle_event(event)

        if event.get("Event") == "MixMonitorStop":

            asterisk_id = event.get("Uniqueid")

            if not asterisk_id:
                return

            call = get_call_by_asterisk_id(
                asterisk_id
            )

            if call:
                self.download_recording(
                    call.id,
                    f"{asterisk_id}.wav"
                )

    def on_incoming_call(self, call):

        call_id = call["id"]
        phone = call["phone"]

        if call_id in self.active_call_records:
            return

        # Поиск клиента
        client = get_client_by_phone(phone)

        if client:
            client_name = client.full_name
            address = client.address
            client_id = client.id
        else:
            client_name = "Неизвестный клиент"
            address = None
            client_id = None

        # Сохранение звонка
        db_call_id = add_call(
            phone=phone,
            call_type="incoming",
            status="ringing",
            client_id=client_id,
            asterisk_id=call_id
        )

        if db_call_id:
            self.active_call_records[call_id] = db_call_id
        else:
            self.telephony_status.setText("Не удалось сохранить звонок в БД")

        # Создание окна звонка
        dialog = IncomingCallDialog(
            phone=phone,
            client_name=client_name,
            address=address,
            client_id=client_id,
            call_id=db_call_id or None,
            real_call=True,
            parent=self,
        )

        self.active_dialogs[call_id] = dialog

        dialog.show()

        self.calls_page.load_calls()

        logger.info("Входящий звонок")

    def on_call_answered(self, call_id):

        db_call_id = self.active_call_records.get(call_id)

        if db_call_id:
            answer_call(db_call_id)

        dialog = self.active_dialogs.get(call_id)

        if dialog:
            dialog.setWindowTitle("Разговор начат")

        self.calls_page.load_calls()

        logger.info("Звонок принят")

    def on_call_finished(self, call_id, status):

        db_call_id = self.active_call_records.pop(
            call_id, None
        )

        if db_call_id:
            finish_call(db_call_id, status)

        dialog = self.active_dialogs.pop(
            call_id, None
        )

        if dialog:
            if dialog.isVisible():
                dialog.mark_finished()
            else:
                dialog.deleteLater()

        self.calls_page.load_calls()

        logger.info("Звонок завершён: %s", status)

    def on_ami_thread_finished(self):
        if self.ami_worker is not None:
            self.ami_worker.deleteLater()
            self.ami_worker = None
        if self.ami_stopping or not self.ami_error:
            self.telephony_status.setText("Asterisk: отключён")
        self.ami_stopping = False
        self.connect_ami_button.setText("Подключить Asterisk")
        self.connect_ami_button.setEnabled(True)

    def handle_ami_event(self, event):

        event_type = event.get("Event")

        if event_type != "Newchannel":
            return

        phone = event.get("CallerIDNum", "")

        if not phone or phone == "<unknown>":
            logger.warning("Номер звонящего неизвестен")
            return

        logger.info("Входящий звонок")

        # Ищем клиента в базе данных
        client = get_client_by_phone(phone)

        if client:
            client_name = client.full_name
            address = client.address
            client_id = client.id
        else:
            client_name = "Неизвестный клиент"
            address = None
            client_id = None

        # Сохраняем звонок
        call_id = add_call(
            phone=phone,
            call_type="incoming",
            status="ringing",
            client_id=client_id
        )

        if not call_id:
            logger.error("Не удалось сохранить входящий звонок")
            return

        # Показываем окно
        dialog = IncomingCallDialog(
            phone=phone,
            client_name=client_name,
            address=address,
            client_id=client_id,
            call_id=call_id,
            parent=self
        )

        result = dialog.exec()

        # Обрабатываем результат
        if result == 1:
            answer_call(call_id)
            finish_call(call_id, "answered")
            logger.info("Тестовый звонок принят")

        else:
            finish_call(call_id, "rejected" if result == 2 else "missed")
            logger.info("Тестовый звонок завершён без ответа")

        # Обновляем историю
        self.calls_page.load_calls()

    def closeEvent(self, event):

        if self.recording_workers:
            self.telephony_status.setText(
                "Дождитесь загрузки записей"
            )
            event.ignore()
            return

        if getattr(self.orders_page, "_max_worker", None) is not None:
            self.max_status.setText("MAX: дождитесь окончания отправки заявки")
            event.ignore()
            return

        if self.max_worker is not None:
            self._closing_for_max = True
            self.max_status.setText("MAX: завершение работы…")
            self.max_worker.stop()
            event.ignore()
            return

        if self.ami_worker is not None:

            self.ami_worker.stop()

            if not self.ami_worker.wait(12000):
                event.ignore()
                return

        event.accept()

    def download_recording(self, call_id, filename):

        if not self.ssh_password:
            return

        if call_id in self.recording_workers:
            return

        worker = RecordingWorker(
            call_id=call_id,
            filename=filename,
            host=self.connection_settings.ssh_host,
            port=self.connection_settings.ssh_port,
            username=self.connection_settings.ssh_username,
            password=self.ssh_password
        )

        self.recording_workers[call_id] = worker

        worker.downloaded.connect(
            self.on_recording_downloaded
        )

        worker.error_occurred.connect(
            self.on_recording_error
        )

        worker.finished.connect(
            self.on_recording_worker_finished
        )

        worker.start()

    def on_recording_downloaded(self, call_id, path):

        if not update_recording_path(call_id, path):
            logger.error("Не удалось сохранить путь к записи")
            return

        self.calls_page.load_calls()

        logger.info("Запись разговора сохранена")

    def on_recording_error(self, error):

        logger.error("Не удалось загрузить запись разговора")

    def on_recording_worker_finished(self):

        worker = self.sender()

        self.recording_workers.pop(
            worker.call_id, None
        )

        worker.deleteLater()
