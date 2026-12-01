from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QPushButton,
    QStackedWidget,
    QLabel
)
from app.windows.clients_page import ClientsPage
from app.windows.calls_page import CallsPage
from app.windows.orders_page import OrdersPage
from app.windows.crews_page import CrewsPage
from app.telephony.ami_simulator import AmiSimulator
from PySide6.QtCore import QTimer
from app.windows.incoming_call_dialog import IncomingCallDialog
from app.services.client_service import get_client_by_phone
from app.services.call_service import (
    add_call,
    update_call_status
)
from app.services.ami_worker import AMIWorker
from PySide6.QtWidgets import QInputDialog, QLineEdit
from app.telephony.call_handler import CallHandler


class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("Диспетчерская система МУП")
        self.resize(1200, 750)

        # Главное окно
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QHBoxLayout(central_widget)

        # Боковое меню
        sidebar = QVBoxLayout()

        self.clients_button = QPushButton("Клиенты")
        self.calls_button = QPushButton("Звонки")
        self.orders_button = QPushButton("Заявки")
        self.crews_button = QPushButton("Бригады")
        self.reports_button = QPushButton("Отчёты")

        sidebar.addWidget(self.clients_button)
        sidebar.addWidget(self.calls_button)
        sidebar.addWidget(self.orders_button)
        sidebar.addWidget(self.crews_button)
        sidebar.addWidget(self.reports_button)

        sidebar.addStretch()

        # Страницы приложения
        self.pages = QStackedWidget()

        self.clients_page = ClientsPage()
        self.calls_page = CallsPage()
        self.orders_page = OrdersPage()
        self.crews_page = CrewsPage()

        self.reports_page = QWidget()
        reports_layout = QVBoxLayout(self.reports_page)
        reports_layout.addWidget(
            QLabel("Раздел отчётов находится в разработке")
        )

        self.pages.addWidget(self.clients_page)  # 0
        self.pages.addWidget(self.calls_page)    # 1
        self.pages.addWidget(self.orders_page)   # 2
        self.pages.addWidget(self.crews_page)    # 3
        self.pages.addWidget(self.reports_page)  # 4

        # Размещаем меню и страницы
        main_layout.addLayout(sidebar, 1)
        main_layout.addWidget(self.pages, 4)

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

        self.call_handler = CallHandler()

        self.active_dialogs = {}
        self.active_call_records = {}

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

        sidebar.addWidget(self.telephony_status)

        self.connect_ami_button = QPushButton(
            "Подключить Asterisk"
        )

        sidebar.addWidget(self.connect_ami_button)

        self.connect_ami_button.clicked.connect(
            self.start_ami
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

    def refresh_current_page(self, index):

        page = self.pages.widget(index)

        if isinstance(page, ClientsPage):
            page.load_clients()

        elif isinstance(page, CallsPage):
            page.load_calls()

        elif isinstance(page, OrdersPage):
            page.load_orders()

        elif isinstance(page, CrewsPage):
            page.load_crews()

    def start_ami(self):

        if self.ami_worker and self.ami_worker.isRunning():
            return

        password, ok = QInputDialog.getText(
            self,
            "Подключение к Asterisk",
            "Введите пароль AMI:",
            QLineEdit.EchoMode.Password
        )

        if not ok or not password:
            return

        self.ami_worker = AMIWorker(
            host="127.0.0.1",
            port=5038,
            username="dispatcher",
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

        self.telephony_status.setText(
            "Asterisk: подключение..."
        )

        self.connect_ami_button.setEnabled(False)

        self.ami_worker.start()

    def on_ami_connected(self):

        self.telephony_status.setText(
            "Asterisk: подключён"
        )

        print("Подключение к Asterisk успешно")

    def on_ami_disconnected(self):

        self.telephony_status.setText(
            "Asterisk: отключён"
        )

        self.connect_ami_button.setEnabled(True)

    def on_ami_error(self, error):

        self.telephony_status.setText(
            f"Asterisk: ошибка — {error}"
        )

        print(f"Ошибка AMI: {error}")

    def handle_real_ami_event(self, event):

        self.call_handler.handle_event(event)

    def on_incoming_call(self, call):

        call_id = call["id"]
        phone = call["phone"]

        if call_id in self.active_call_records:
            return

        # Сохраняем звонок в БД
        db_call_id = add_call(
            phone=phone,
            call_type="incoming",
            status="ringing"
        )

        if db_call_id:
            self.active_call_records[call_id] = db_call_id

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

        # Создаём окно звонка
        dialog = IncomingCallDialog(
            phone=phone,
            client_name=client_name,
            address=address,
            client_id=client_id,
            parent=self
        )

        self.active_dialogs[call_id] = dialog

        dialog.show()

        self.calls_page.load_calls()

        print(f"Входящий звонок: {phone}")

    def on_call_answered(self, call_id):

        db_call_id = self.active_call_records.get(call_id)

        if db_call_id:
            update_call_status(
                db_call_id,
                "answered"
            )

        dialog = self.active_dialogs.get(call_id)

        if dialog:
            dialog.setWindowTitle("Разговор начат")

        self.calls_page.load_calls()

        print(f"Звонок принят: {call_id}")

    def on_call_finished(self, call_id, status):

        db_call_id = self.active_call_records.pop(
            call_id, None
        )

        if db_call_id:
            update_call_status(
                db_call_id,
                status
            )

        dialog = self.active_dialogs.pop(
            call_id, None
        )

        if dialog:
            dialog.close()
            dialog.deleteLater()

        self.calls_page.load_calls()

        print(f"Звонок завершён: {status}")

    def handle_ami_event(self, event):

        event_type = event.get("Event")

        if event_type != "Newchannel":
            return

        phone = event.get("CallerIDNum", "")

        if not phone or phone == "<unknown>":
            print("Номер звонящего неизвестен")
            return

        print(f"Входящий звонок: {phone}")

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
            status="ringing"
        )

        if not call_id:
            print("Не удалось сохранить входящий звонок")
            return

        # Показываем окно
        dialog = IncomingCallDialog(
            phone=phone,
            client_name=client_name,
            address=address,
            client_id=client_id,
            parent=self
        )

        result = dialog.exec()

        # Обрабатываем результат
        if result == 1:
            update_call_status(call_id, "answered")
            print("Звонок принят")

        else:
            update_call_status(call_id, "missed")
            print("Звонок пропущен")

        # Обновляем историю
        self.calls_page.load_calls()

