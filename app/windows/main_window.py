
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

        # Эмулятор телефонной станции Asterisk
        self.ami_simulator = AmiSimulator()

        self.ami_simulator.event_received.connect(
            self.handle_ami_event
        )

        # Тестовый входящий звонок
        QTimer.singleShot(
            1000,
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

