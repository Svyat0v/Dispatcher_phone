import logging

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QComboBox,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QAbstractItemView,
    QMessageBox,
    QDialog,
    QLineEdit,
    QLabel,
    QSplitter,
    QFrame,
    QSizePolicy,
    QApplication
)
from PySide6.QtCore import (
    Qt, QTimer, QObject, Signal, Slot, QRunnable, QThreadPool,
    QPointF, QRectF, QSize
)
from pathlib import Path
from html import escape
from PySide6.QtGui import QColor, QPalette, QIcon, QPixmap, QPainter, QPen
from app.services.order_service import (
    get_all_orders,
    update_order_status,
    assign_crew,
    delete_order,
    send_order_to_max,
    max_order_status,
    max_order_snapshot
)
from app.services.crew_service import get_all_crews
from app.windows.order_dialog import OrderDialog, order_events
from app.windows.order_history_dialog import OrderHistoryDialog
from app.services.call_service import get_call_by_id
from app.windows.recording_dialog import RecordingDialog

# Qt WebEngine импортируется заранее, а само окно карты — только по запросу.
try:
    from app.windows.orders_map_widget import OrdersMapWidget
    MAP_IMPORT_ERROR = None
except (ImportError, OSError) as error:
    OrdersMapWidget = None
    MAP_IMPORT_ERROR = str(error)


class MaxSendSignals(QObject):
    finished = Signal(int, bool, str)


class MaxSendWorker(QRunnable):
    def __init__(self, order_id, snapshot):
        super().__init__()
        self.order_id = order_id
        self.snapshot = snapshot
        self.signals = MaxSendSignals()

    @Slot()
    def run(self):
        try:
            success, message = send_order_to_max(self.order_id, self.snapshot)
        except Exception:
            success, message = False, "Ошибка отправки. Проверьте статус MAX перед повтором."
        self.signals.finished.emit(self.order_id, success, message)


class OrdersTable(QTableWidget):
    """Автоматические стартовые размеры с возможностью ручной настройки."""

    # Порядок соответствует заголовкам в OrdersPage. ID и ID звонка
    # не участвуют в распределении свободного места.
    MIN_WIDTHS = (44, 122, 94, 103, 120, 130, 94, 84, 100, 76, 104)
    EXTRA_WEIGHTS = (0, 0, 2, 0, 5, 6, 0, 0, 2, 0, 1)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._layout_ready = False
        self._auto_resizing = False
        self._manual_widths = {}
        self._last_viewport_width = None
        self._fit_timer = QTimer(self)
        self._fit_timer.setSingleShot(True)
        self._fit_timer.setInterval(0)
        self._fit_timer.timeout.connect(self.fit_columns)
        self._row_timer = QTimer(self)
        self._row_timer.setSingleShot(True)
        self._row_timer.setInterval(60)
        self._row_timer.timeout.connect(self.fit_rows)

    def setup_sizes(self):
        header = self.horizontalHeader()
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(34)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.setWordWrap(True)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.verticalHeader().setMinimumSectionSize(32)
        self.verticalHeader().setDefaultSectionSize(36)
        header.sectionResized.connect(self._column_resized)
        self._layout_ready = True
        self._fit_timer.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "_layout_ready", False):
            if self.viewport().width() != self._last_viewport_width:
                self._fit_timer.start()

    def _column_resized(self, column, old_size, new_size):
        if not self._auto_resizing:
            self._manual_widths[column] = new_size
            self._row_timer.start()

    @staticmethod
    def distribute_widths(available, minimums, weights, manual):
        widths = [manual.get(i, width) for i, width in enumerate(minimums)]
        flexible = [i for i, weight in enumerate(weights)
                    if weight and i not in manual]
        extra = max(0, available - sum(widths))
        total_weight = sum(weights[i] for i in flexible)
        if total_weight:
            for i in flexible:
                addition = extra * weights[i] // total_weight
                widths[i] += addition
            # Последний пиксель округления отдаём самому широкому столбцу.
            remainder = max(0, available - sum(widths))
            widths[max(flexible, key=lambda i: weights[i])] += remainder
        return widths

    def fit_columns(self):
        if not self._layout_ready:
            return
        available = self.viewport().width()
        if available <= 0:
            return
        self._last_viewport_width = available
        header = self.horizontalHeader()
        minimums = [max(width, header.sectionSizeHint(i))
                    for i, width in enumerate(self.MIN_WIDTHS)]
        metrics = self.fontMetrics()
        # Учитываем реальный шрифт, в том числе масштабирование Windows.
        minimums[1] = max(minimums[1], metrics.horizontalAdvance("15.12.2026 09:30") + 14)
        minimums[3] = max(minimums[3], metrics.horizontalAdvance("+79001234567") + 14)
        widths = self.distribute_widths(
            available, minimums, self.EXTRA_WEIGHTS, self._manual_widths
        )
        self._auto_resizing = True
        try:
            for i, width in enumerate(widths):
                if self.columnWidth(i) != width:
                    self.setColumnWidth(i, width)
        finally:
            self._auto_resizing = False
        self._row_timer.start()

    def fit_rows(self):
        # Перенос текста с ограничением высоты, чтобы длинная заявка
        # не занимала весь экран. Полный текст доступен в подсказке.
        self.resizeRowsToContents()
        maximum = max(36, self.fontMetrics().lineSpacing() * 4 + 16)
        for row in range(self.rowCount()):
            height = min(maximum, max(36, self.rowHeight(row)))
            if self.rowHeight(row) != height:
                self.setRowHeight(row, height)

    def refresh_row_sizes(self):
        self._row_timer.start()

    def format_item(self, column, item):
        value = item.text()
        if value:
            item.setToolTip("<qt>" + escape(value).replace("\n", "<br>") + "</qt>")
        item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter | (
            Qt.AlignmentFlag.AlignHCenter if column in (0, 9, 10)
            else Qt.AlignmentFlag.AlignLeft
        ))
        dark = self.palette().color(QPalette.ColorRole.Base).lightness() < 128
        green = "#86d5a4" if dark else "#176b3a"
        orange = "#ffc078" if dark else "#995000"
        red = "#ffa8a8" if dark else "#ad2626"
        blue = "#a5c9ff" if dark else "#205ba5"
        if column == 6:
            color = {"Обычная": green, "Срочная": orange, "Аварийная": red}.get(value)
        elif column == 10:
            color = {"Отправлена": green, "Отправлена ранее*": orange,
                     "Ошибка отправки": red, "Не подтверждена": orange,
                     "Отправляется": blue, "Принята": green, "В работе": blue,
                     "Выполнена": green, "Отменена": orange}.get(value)
        else:
            color = None
        if color:
            item.setForeground(QColor(color))


class OrdersPage(QWidget):

    def __init__(self):
        super().__init__()

        layout = QVBoxLayout(self)

        # Кнопка создания заявки
        self.add_button = QPushButton("Создать заявку")

        # Выбор статуса заявки
        self.status_combo = QComboBox()

        self.status_combo.addItems([
            "Новая",
            "В работе",
            "Выполнена",
            "Отменена"
        ])

        # Кнопка изменения статуса
        self.change_status_button = QPushButton(
            "Изменить статус"
        )

        self.crew_combo = QComboBox()

        self.assign_crew_button = QPushButton(
            "Назначить исполнителя"
        )

        self.play_recording_button = QPushButton(
            "Прослушать звонок"
        )

        self.edit_button = QPushButton("Редактировать заявку")
        self.history_button = QPushButton("История заявки")
        self.delete_button = QPushButton("Удалить заявку")
        self.send_max_button = QPushButton("Отправить в MAX")
        self._max_worker = None
        self._max_snapshots = {}
        self.send_max_button.clicked.connect(self.send_selected_to_max)
        self.refresh_orders_button = QPushButton("Обновить")
        self.refresh_orders_button.clicked.connect(self.refresh_orders)

        # Поиск и фильтрация (отдельно от изменения статуса)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(
            "Поиск: ID, ФИО, телефон, адрес, описание"
        )
        self.status_filter = QComboBox()
        self.status_filter.addItem("Все статусы", None)
        for status in ("Новая", "В работе", "Выполнена", "Отменена"):
            self.status_filter.addItem(status, status)

        self.priority_filter = QComboBox()
        self.priority_filter.addItem("Все приоритеты", None)
        for priority in ("Обычная", "Срочная", "Аварийная"):
            self.priority_filter.addItem(priority, priority)

        self.crew_filter = QComboBox()
        self.crew_filter.addItem("Все исполнители", None)
        self.crew_filter.addItem("Не назначена", 0)
        self.reset_filters_button = QPushButton("Сбросить")
        self.count_label = QLabel()

        # Создание таблицы заявок
        self.table = OrdersTable()

        self.table.setColumnCount(11)

        self.table.setHorizontalHeaderLabels([
            "ID",
            "Дата",
            "Заявитель",
            "Телефон",
            "Адрес",
            "Описание",
            "Приоритет",
            "Статус",
            "Исполнитель",
            "ID звонка",
            "MAX"
        ])

        # Компактные ID и ID звонка, свободное место — длинным полям.
        self.table.setup_sizes()

        # Выделение всей строки
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        # Можно выбрать только одну заявку
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )

        # Запрещаем ручное редактирование таблицы
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        # Панель действий отделена от таблицы и карты.
        self.map_button = QPushButton("Показать карту")
        self.map_button.setCheckable(True)
        layout.addWidget(self.build_orders_toolbar())

        # Карта снизу: таблица сохраняет всю доступную ширину.
        self.map_splitter = QSplitter(Qt.Orientation.Vertical)
        self.map_splitter.setChildrenCollapsible(False)
        self.table.setMinimumHeight(110)
        self.map_splitter.addWidget(self.table)
        self.map_panel = QWidget()
        self.map_panel_layout = QVBoxLayout(self.map_panel)
        self.map_panel_layout.setContentsMargins(0, 0, 0, 0)
        self.map_splitter.addWidget(self.map_panel)
        self.map_splitter.setStretchFactor(0, 1)
        self.map_splitter.setStretchFactor(1, 1)
        layout.addWidget(self.map_splitter, 1)
        self.map_panel.hide()

        # Не создаём браузер и не загружаем карту до нажатия кнопки.
        self.map_widget = None
        self.map_orders = []
        self.map_visible_orders = []
        self.map_button.toggled.connect(self.toggle_map)
        self.table.itemSelectionChanged.connect(self.sync_map_selection)

        # Подключение кнопок
        self.add_button.clicked.connect(
            self.open_order_dialog
        )

        self.change_status_button.clicked.connect(
            self.change_order_status
        )

        self.assign_crew_button.clicked.connect(
            self.assign_selected_crew
        )

        self.play_recording_button.clicked.connect(
            self.play_call_recording
        )

        self.edit_button.clicked.connect(
            self.edit_order
        )

        self.history_button.clicked.connect(self.open_order_history)
        self.delete_button.clicked.connect(self.delete_selected_order)

        self.search_input.textChanged.connect(self.load_orders)
        self.status_filter.currentIndexChanged.connect(self.load_orders)
        self.priority_filter.currentIndexChanged.connect(self.load_orders)
        self.crew_filter.currentIndexChanged.connect(self.load_orders)
        self.reset_filters_button.clicked.connect(self.reset_filters)

        order_events().saved.connect(self.on_order_saved)

        # Загружаем заявки при открытии
        self.load_orders()

        self.load_crews_combo()
        self._feedback_timer = QTimer(self)
        self._feedback_timer.setInterval(5000)
        self._feedback_timer.timeout.connect(self.refresh_external_changes)
        self._feedback_timer.start()

    @staticmethod
    def _orders_revision(orders, crews):
        return (
            tuple((o.id, o.created_at, o.client_name, o.phone, o.address, o.description,
                   o.priority, o.status, o.crew_id, o.call_id, o.max_send_state,
                   o.max_recipient_id, o.max_payload_hash, o.max_message_id,
                   o.max_accepted_at, o.max_sent_at) for o in orders),
            tuple((c.id, c.name, c.max_user_id) for c in crews),
        )

    def refresh_external_changes(self):
        if (not self.isVisible() or self._max_worker is not None or
                QApplication.activeModalWidget() is not None):
            return
        try:
            revision = self._orders_revision(get_all_orders(), get_all_crews())
            if revision != self._last_orders_revision:
                self.refresh_orders()
        except Exception as error:
            logging.getLogger(__name__).warning("Ошибка обновления заявок (%s)", type(error).__name__)

    @staticmethod
    def toolbar_icon(kind, color):
        """Векторные иконки без внешних файлов и дополнительных библиотек."""
        pixmap = QPixmap(36, 36)
        pixmap.setDevicePixelRatio(2.0)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.scale(18 / 24, 18 / 24)
            pen = QPen(QColor(color), 1.8)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)

            def line(*points):
                for a, b in zip(points, points[1:]):
                    painter.drawLine(QPointF(*a), QPointF(*b))

            def arc(x, y, w, h, start, span):
                painter.drawArc(QRectF(x, y, w, h), start * 16, span * 16)

            if kind == "plus":
                line((12, 4), (12, 20)); line((4, 12), (20, 12))
            elif kind == "edit":
                line((4, 20), (5, 15), (16, 4), (20, 8), (9, 19), (4, 20))
                line((14, 6), (18, 10))
            elif kind == "history":
                arc(4, 4, 16, 16, 180, 300)
                line((4, 5), (4, 11), (10, 11))
                line((12, 7), (12, 12), (16, 14))
            elif kind == "headphones":
                arc(4, 3, 16, 17, 0, 180)
                painter.drawRoundedRect(QRectF(3, 12, 5, 8), 1.5, 1.5)
                painter.drawRoundedRect(QRectF(16, 12, 5, 8), 1.5, 1.5)
            elif kind == "trash":
                line((3, 6), (21, 6)); line((9, 6), (9, 3), (15, 3), (15, 6))
                line((6, 6), (7, 21), (17, 21), (18, 6))
                line((10, 10), (10, 17)); line((14, 10), (14, 17))
            elif kind == "check":
                line((4, 12), (9, 17), (20, 6))
            elif kind == "assign":
                painter.drawEllipse(QRectF(8, 3, 8, 8))
                arc(3, 12, 18, 16, 0, 180)
            elif kind == "send":
                line((3, 4), (21, 3), (17, 21), (11, 13), (3, 4))
                line((11, 13), (21, 3))
            elif kind == "refresh":
                arc(4, 4, 16, 16, 20, 290)
                line((20, 4), (20, 9), (15, 9))
            elif kind == "map":
                line((3, 6), (9, 3), (15, 6), (21, 3), (21, 18),
                     (15, 21), (9, 18), (3, 21), (3, 6))
                line((9, 3), (9, 18)); line((15, 6), (15, 21))
            elif kind == "reset":
                line((6, 6), (18, 18)); line((6, 18), (18, 6))
        finally:
            painter.end()
        return QIcon(pixmap)

    def build_orders_toolbar(self):
        toolbar = QWidget(self)
        toolbar.setObjectName("ordersToolbar")
        toolbar.setStyleSheet("""
            QWidget#ordersToolbar { background: transparent; }
            QFrame#ordersControlCard {
                background: #ffffff; border: 1px solid #d6e0ea;
                border-radius: 9px;
            }
            QLabel#ordersGroupTitle {
                color: #53677d; background: transparent;
                font-weight: 600; font-size: 11px; border: none;
            }
            QPushButton {
                background: #ffffff; color: #263c52;
                border: 1px solid #ced9e5; border-radius: 6px;
                padding: 7px 12px; min-height: 20px; font-weight: 500;
            }
            QPushButton:hover { background: #eaf1f8; border-color: #9eb6ce; }
            QPushButton:pressed, QPushButton:checked { background: #dce8f5; }
            QPushButton:focus { border-color: #3974b8; }
            QPushButton[toolbarRole="primary"] {
                background: #235da5; border-color: #235da5; color: white;
                font-weight: 600;
            }
            QPushButton[toolbarRole="primary"]:hover { background: #1c4f91; }
            QPushButton[toolbarRole="max"] {
                background: #625bd9; border-color: #625bd9; color: white;
                font-weight: 600;
            }
            QPushButton[toolbarRole="max"]:hover { background: #534cc3; }
            QPushButton[toolbarRole="primary"]:pressed { background: #17437c; }
            QPushButton[toolbarRole="max"]:pressed { background: #433da9; }
            QPushButton[toolbarRole="danger"] { color: #ad3038; }
            QPushButton[toolbarRole="danger"]:hover {
                background: #fff0f0; border-color: #e2b1b5;
            }
            QPushButton[toolbarRole="soft"] {
                background: #e9f0f8; color: #235da5; border-color: #d4e2f1;
            }
            QPushButton[toolbarRole="soft"]:hover { background: #dae8f7; }
            QPushButton:disabled, QPushButton[toolbarRole="max"]:disabled,
            QPushButton[toolbarRole="primary"]:disabled {
                background: #e8edf2; color: #8997a6; border-color: #d7dfe7;
            }
            QLineEdit, QComboBox {
                background: white; color: #263c52; border: 1px solid #ced9e5;
                border-radius: 6px; padding: 7px 9px; min-height: 20px;
            }
            QLineEdit:focus, QComboBox:focus { border-color: #3974b8; }
            QLabel#ordersCount { color: #53677d; }
        """)
        root = QVBoxLayout(toolbar)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        def prepare(button, kind, role="normal", expand=False):
            button.setProperty("toolbarRole", role)
            color = {"primary": "#ffffff", "max": "#ffffff",
                     "danger": "#ad3038", "soft": "#235da5"}.get(role, "#435e7a")
            button.setIcon(self.toolbar_icon(kind, color))
            button.setIconSize(QSize(18, 18))
            button.setMinimumHeight(36)
            button.setSizePolicy(QSizePolicy.Policy.Expanding if expand else
                                 QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)

        # Основные действия: компактно слева, создание — отдельно справа.
        self.edit_button.setText("Редактировать")
        self.history_button.setText("История")
        self.play_recording_button.setText("Запись звонка")
        self.delete_button.setText("Удалить")
        actions = QHBoxLayout()
        actions.setSpacing(7)
        for button, kind, role, tooltip in (
            (self.edit_button, "edit", "normal", "Редактировать заявку"),
            (self.history_button, "history", "normal", "История заявки"),
            (self.play_recording_button, "headphones", "normal", "Прослушать звонок"),
            (self.delete_button, "trash", "danger", "Удалить заявку"),
        ):
            prepare(button, kind, role)
            button.setToolTip(tooltip)
            actions.addWidget(button)
        actions.addStretch(1)
        prepare(self.add_button, "plus", "primary")
        actions.addWidget(self.add_button)
        root.addLayout(actions)

        # Два смысловых блока: статус и исполнитель, с одинаковыми отступами.
        def make_card(title, combo, buttons):
            panel = QFrame(toolbar)
            panel.setObjectName("ordersControlCard")
            card = QVBoxLayout(panel)
            card.setContentsMargins(12, 8, 12, 8)
            card.setSpacing(6)
            heading = QLabel(title)
            heading.setObjectName("ordersGroupTitle")
            card.addWidget(heading)
            combo.setMinimumHeight(36)
            card.addWidget(combo)
            controls = QHBoxLayout()
            controls.setSpacing(7)
            for button in buttons:
                controls.addWidget(button, 1)
            card.addLayout(controls)
            return panel

        prepare(self.change_status_button, "check", "soft", True)
        prepare(self.assign_crew_button, "assign", "soft", True)
        prepare(self.send_max_button, "send", "max", True)
        groups = QHBoxLayout()
        groups.setSpacing(8)
        groups.addWidget(make_card("УПРАВЛЕНИЕ СТАТУСОМ", self.status_combo,
                                   (self.change_status_button,)), 1)
        groups.addWidget(make_card("ИСПОЛНИТЕЛЬ", self.crew_combo,
                                   (self.assign_crew_button, self.send_max_button)), 1)
        root.addLayout(groups)

        # Фильтры остаются видимыми; карта и обновление — отдельные действия.
        filters = QHBoxLayout()
        filters.setSpacing(7)
        self.search_input.setMinimumHeight(36)
        self.search_input.setMinimumWidth(140)
        filters.addWidget(self.search_input, 3)
        for combo in (self.status_filter, self.priority_filter, self.crew_filter):
            combo.setMinimumHeight(36)
            filters.addWidget(combo, 1)
        prepare(self.reset_filters_button, "reset")
        filters.addWidget(self.reset_filters_button)
        root.addLayout(filters)

        count = QHBoxLayout()
        count.setSpacing(7)
        self.count_label.setObjectName("ordersCount")
        count.addWidget(self.count_label)
        count.addStretch(1)
        prepare(self.refresh_orders_button, "refresh")
        prepare(self.map_button, "map")
        count.addWidget(self.refresh_orders_button)
        count.addWidget(self.map_button)
        root.addLayout(count)
        return toolbar

    def change_order_status(self):

        row = self.table.currentRow()

        if row == -1 or not self.table.selectedItems():
            QMessageBox.warning(
                self,
                "Ошибка",
                "Сначала выберите заявку!"
            )
            return

        order_id = int(
            self.table.item(row, 0).text()
        )

        new_status = self.status_combo.currentText()

        success = update_order_status(
            order_id=order_id,
            new_status=new_status
        )

        if success:

            self.load_orders()

            QMessageBox.information(
                self,
                "Успешно",
                "Статус заявки обновлён!"
            )

        else:

            QMessageBox.warning(
                self,
                "Ошибка",
                "Не удалось изменить статус заявки!"
            )

    def load_orders(self):

        orders = get_all_orders()

        crews = get_all_crews()
        self._last_orders_revision = self._orders_revision(orders, crews)

        crew_names = {
            crew.id: crew.name
            for crew in crews
        }

        crew_max_ids = {crew.id: crew.max_user_id for crew in crews}

        # Обновляем варианты бригад, сохраняя выбранный фильтр.
        selected_crew = self.crew_filter.currentData()
        previous_block = self.crew_filter.blockSignals(True)
        try:
            self.crew_filter.clear()
            self.crew_filter.addItem("Все исполнители", None)
            self.crew_filter.addItem("Не назначена", 0)
            for crew in crews:
                self.crew_filter.addItem(crew.name, crew.id)
            index = self.crew_filter.findData(selected_crew)
            self.crew_filter.setCurrentIndex(max(0, index))
        finally:
            self.crew_filter.blockSignals(previous_block)

        search = self.search_input.text().strip().casefold()
        status = self.status_filter.currentData()
        priority = self.priority_filter.currentData()
        crew_id = self.crew_filter.currentData()
        filtered_orders = []

        for order in orders:
            if status is not None and order.status != status:
                continue
            if priority is not None and order.priority != priority:
                continue
            if crew_id == 0 and order.crew_id is not None:
                continue
            if crew_id not in (None, 0) and order.crew_id != crew_id:
                continue

            fields = (
                order.id, order.client_name, order.phone,
                order.address, order.description
            )
            if search and not any(
                search in str(value or "").casefold() for value in fields
            ):
                continue
            filtered_orders.append(order)

        # Сбрасываем выделение, чтобы случайно не изменить другую заявку.
        self.table.clearSelection()
        self.table.setCurrentCell(-1, -1)
        self.table.setRowCount(len(filtered_orders))
        self._max_snapshots.clear()
        self.count_label.setText(
            f"Показано: {len(filtered_orders)} из {len(orders)}"
        )

        for row, order in enumerate(filtered_orders):

            values = [
                str(order.id),
                order.created_at.strftime("%d.%m.%Y %H:%M"),
                order.client_name,
                order.phone,
                order.address,
                order.description,
                order.priority,
                order.status,
                crew_names.get(order.crew_id, "Не назначена"),
                str(order.call_id) if order.call_id is not None else "—",
                max_order_status(order, crew_max_ids.get(order.crew_id))
            ]

            for column, value in enumerate(values):

                item = QTableWidgetItem(str(value) if value is not None else "")
                self.table.format_item(column, item)
                self.table.setItem(row, column, item)

            max_item = self.table.item(row, 10)
            user_id = crew_max_ids.get(order.crew_id)
            self._max_snapshots[order.id] = (max_order_snapshot(order, user_id), order.max_send_state)
            if max_item.text() == "Отправлена ранее*":
                max_item.setToolTip("Отправлена ранее*. После отправки изменились данные или исполнитель. Повтор пока запрещён.")
            elif order.max_send_state == "unknown":
                max_item.setToolTip("Не подтверждена. Проверьте чат: сообщение могло уйти. Повтор запрещён.")
            elif order.max_send_state == "sending":
                max_item.setToolTip("Отправляется. Отправка зарезервирована. При сбое обратитесь к администратору.")
            elif not user_id:
                max_item.setToolTip(max_item.text() + ". Исполнитель не привязан к MAX.")

        self.table.refresh_row_sizes()

        # Карта использует тот же результат фильтрации, что и таблица.
        self.map_orders = orders
        self.map_visible_orders = filtered_orders
        if self.map_widget is not None:
            self.map_widget.set_orders(orders, filtered_orders)
            self.sync_map_selection()

    def send_selected_to_max(self):
        if self._max_worker is not None:
            return
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        if item is None or not self.table.selectedItems():
            QMessageBox.warning(self, "MAX", "Сначала выберите заявку.")
            return
        order_id = int(item.text())
        saved = self._max_snapshots.get(order_id)
        if saved is None:
            self.load_orders()
            return
        snapshot, state = saved
        if state not in (None, "failed"):
            QMessageBox.warning(self, "MAX", "Повторная отправка запрещена. Проверьте статус MAX.")
            return
        if snapshot[0] is None:
            QMessageBox.warning(self, "MAX", "Сначала назначьте исполнителя.")
            return
        if not snapshot[1]:
            QMessageBox.warning(self, "MAX", "Исполнитель не привязан к MAX.")
            return
        if self.table.item(row, 7).text() not in ("Новая", "В работе"):
            QMessageBox.warning(self, "MAX", "Закрытую заявку отправлять нельзя.")
            return
        answer = QMessageBox.question(
            self, "Отправка в MAX",
            f"Отправить заявку №{order_id} назначенному исполнителю в MAX?\n"
            "Будут переданы адрес, описание и приоритет.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._max_worker = MaxSendWorker(order_id, tuple(snapshot))
        self._max_worker.signals.finished.connect(
            self.on_max_send_finished, Qt.ConnectionType.QueuedConnection
        )
        self.send_max_button.setEnabled(False)
        self.send_max_button.setText("Отправка…")
        QThreadPool.globalInstance().start(self._max_worker)

    @Slot(int, bool, str)
    def on_max_send_finished(self, order_id, success, message):
        self._max_worker = None
        self.send_max_button.setEnabled(True)
        self.send_max_button.setText("Отправить в MAX")
        self.refresh_orders()
        if success:
            QMessageBox.information(self, "MAX", f"Заявка №{order_id}: {message}")
        else:
            QMessageBox.warning(self, "MAX", f"Заявка №{order_id}: {message}")

    def refresh_orders(self):
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 and self.table.selectedItems() else None
        selected_id = int(item.text()) if item is not None else None
        self.load_orders()
        self.load_crews_combo()
        if selected_id is not None:
            for row in range(self.table.rowCount()):
                item = self.table.item(row, 0)
                if item is not None and item.text() == str(selected_id):
                    self.table.setCurrentCell(row, 0)
                    break

    def toggle_map(self, visible):
        if not visible:
            self.map_panel.hide()
            self.map_button.setText("Показать карту")
            return

        if self.map_widget is None:
            try:
                if OrdersMapWidget is None:
                    raise ImportError(MAP_IMPORT_ERROR)
                self.map_widget = OrdersMapWidget(self.map_panel)
            except (ImportError, OSError) as error:
                self.map_button.setChecked(False)
                QMessageBox.warning(
                    self, "Карта недоступна",
                    f"Не удалось открыть карту: {error}"
                )
                return
            self.map_widget.marker_clicked.connect(self.select_from_map)
            self.map_panel_layout.addWidget(self.map_widget)
            self.map_widget.set_orders(self.map_orders, self.map_visible_orders)

        self.map_panel.show()
        self.map_button.setText("Скрыть карту")
        height = max(300, self.map_splitter.height())
        self.map_splitter.setSizes([height * 55 // 100, height * 45 // 100])
        self.sync_map_selection()
        QTimer.singleShot(0, self.map_widget.refresh_view)

    def sync_map_selection(self):
        if self.map_widget is None:
            return
        # Используем ID выделенной строки, а не порядковый номер.
        selected = self.table.selectedItems()
        item = self.table.item(selected[0].row(), 0) if selected else None
        order_id = int(item.text()) if item is not None else None
        self.map_widget.select_order(order_id, focus=self.map_button.isChecked())

    def select_from_map(self, order_id):
        # Map contains filtered rows only. Never change filters or select by row index.
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item is not None and item.text() == str(order_id):
                # Avoid redundant map focus when the user clicked a visible marker.
                previous = self.table.blockSignals(True)
                try:
                    self.table.setCurrentCell(row, 0)
                    self.table.scrollToItem(item)
                finally:
                    self.table.blockSignals(previous)
                self.map_widget.select_order(order_id, focus=False)
                break

    def reset_filters(self):
        widgets = (
            self.search_input, self.status_filter,
            self.priority_filter, self.crew_filter
        )
        previous = [widget.blockSignals(True) for widget in widgets]
        try:
            self.search_input.clear()
            self.status_filter.setCurrentIndex(0)
            self.priority_filter.setCurrentIndex(0)
            self.crew_filter.setCurrentIndex(0)
        finally:
            for widget, state in zip(widgets, previous):
                widget.blockSignals(state)
        self.load_orders()

    def load_crews_combo(self):

        selected_id = self.crew_combo.currentData()
        self.crew_combo.clear()

        crews = get_all_crews()

        for crew in crews:
            self.crew_combo.addItem(
                crew.name,
                crew.id
            )

        index = self.crew_combo.findData(selected_id)
        if index >= 0:
            self.crew_combo.setCurrentIndex(index)

    def assign_selected_crew(self):

        row = self.table.currentRow()

        if row == -1 or not self.table.selectedItems():
            QMessageBox.warning(
                self,
                "Ошибка",
                "Сначала выберите заявку"
            )
            return

        order_id = int(
            self.table.item(row, 0).text()
        )

        crew_id = self.crew_combo.currentData()

        if crew_id is None:
            QMessageBox.warning(
                self,
                "Ошибка",
                "Нет доступных исполнителей для выбора!"
            )
            return

        success = assign_crew(
            order_id=order_id,
            crew_id=crew_id
        )

        if success:
            self.load_orders()

            QMessageBox.information(
                self,
                "Успешно",
                "Исполнитель назначен на заявку!"
            )

        else:
            QMessageBox.warning(
                self,
                "Ошибка",
                "Не удалось назначить исполнителя!"
            )


    def open_order_dialog(self):

        dialog = OrderDialog(self)

        dialog.exec()

    def on_order_saved(self, order_id):
        self.load_orders()
        if self.isVisible():
            for row in range(self.table.rowCount()):
                item = self.table.item(row, 0)
                if item is not None and item.text() == str(order_id):
                    self.table.setCurrentCell(row, 0)
                    self.table.scrollToItem(item)
                    break

    def play_call_recording(self):

        row = self.table.currentRow()

        if row == -1 or not self.table.selectedItems():
            QMessageBox.warning(
                self,
                "Ошибка",
                "Выберите заявку!"
            )
            return

        call_id = self.table.item(row, 9).text()

        if call_id == "—":
            QMessageBox.information(
                self,
                "Информация",
                "Заявка создана без звонка."
            )
            return

        call = get_call_by_id(int(call_id))

        if not call or not call.recording_path:
            QMessageBox.warning(
                self,
                "Ошибка",
                "Запись разговора отсутствует!"
            )
            return

        if not Path(call.recording_path).is_file():
            QMessageBox.warning(
                self,
                "Ошибка",
                "Аудиофайл не найден!"
            )
            return

        dialog = RecordingDialog(
            call.recording_path,
            parent=self
        )

        dialog.exec()

    def edit_order(self):

        row = self.table.currentRow()

        if row == -1 or not self.table.selectedItems():
            QMessageBox.warning(
                self,
                "Ошибка",
                "Выберите заявку!"
            )
            return

        order_id = int(
            self.table.item(row, 0).text()
        )

        dialog = OrderDialog(
            parent=self,
            order_id=order_id
        )

        dialog.exec()

    def open_order_history(self):
        row = self.table.currentRow()

        if row == -1 or not self.table.selectedItems():
            QMessageBox.warning(self, "Ошибка", "Выберите заявку!")
            return

        order_id = int(self.table.item(row, 0).text())
        dialog = OrderHistoryDialog(order_id=order_id, parent=self)
        dialog.exec()

    def delete_selected_order(self):
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        if item is None or not self.table.selectedItems():
            QMessageBox.warning(self, "Ошибка", "Выберите заявку!")
            return
        order_id = int(item.text())
        address = self.table.item(row, 4).text()
        dialog = QMessageBox(self)
        dialog.setIcon(QMessageBox.Icon.Warning)
        dialog.setWindowTitle("Удаление заявки")
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText(f"Удалить заявку № {order_id}?\n{address}\n\n"
                       "История заявки и метка будут удалены. "
                       "Клиент, звонок и аудиозапись сохранятся. "
                       "Сообщения в MAX не удаляются.")
        dialog.setInformativeText("Отменить удаление после подтверждения нельзя.")
        dialog.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        dialog.button(QMessageBox.StandardButton.Yes).setText("Удалить")
        dialog.button(QMessageBox.StandardButton.No).setText("Отмена")
        dialog.setDefaultButton(QMessageBox.StandardButton.No)
        dialog.setEscapeButton(QMessageBox.StandardButton.No)
        if dialog.exec() != QMessageBox.StandardButton.Yes:
            return
        if not delete_order(order_id):
            QMessageBox.warning(self, "Ошибка", "Не удалось удалить заявку.")
            return
        self.load_orders()  # Обновляет таблицу, счётчик, карту и удаляет устаревшие точки.
        QMessageBox.information(self, "Успешно", "Заявка удалена.")
