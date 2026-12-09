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
    QSplitter
)
from PySide6.QtCore import Qt, QTimer
from pathlib import Path
from app.services.order_service import (
    get_all_orders,
    update_order_status,
    assign_crew,
    delete_order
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

        crew_layout = QHBoxLayout()
        crew_layout.addWidget(self.crew_combo)
        crew_layout.addWidget(self.assign_crew_button)

        status_layout = QHBoxLayout()
        status_layout.addWidget(self.status_combo)
        status_layout.addWidget(self.change_status_button)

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

        filter_layout = QHBoxLayout()
        filter_layout.addWidget(self.search_input, 3)
        filter_layout.addWidget(self.status_filter)
        filter_layout.addWidget(self.priority_filter)
        filter_layout.addWidget(self.crew_filter)
        filter_layout.addWidget(self.reset_filters_button)

        # Создание таблицы заявок
        self.table = QTableWidget()

        self.table.setColumnCount(10)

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
            "ID звонка"
        ])

        # Растягиваем столбцы
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )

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

        # Компактная панель действий: все прежние кнопки остаются.
        actions_layout = QHBoxLayout()
        for button in (self.add_button, self.edit_button,
                       self.history_button, self.play_recording_button,
                       self.delete_button):
            actions_layout.addWidget(button)
        layout.addLayout(actions_layout)
        layout.addLayout(status_layout)
        layout.addLayout(crew_layout)
        layout.addLayout(filter_layout)

        # Счётчик заявок и переключатель карты.
        self.map_button = QPushButton("Показать карту")
        self.map_button.setCheckable(True)
        count_layout = QHBoxLayout()
        count_layout.addWidget(self.count_label)
        count_layout.addStretch()
        count_layout.addWidget(self.map_button)
        layout.addLayout(count_layout)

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

        crew_names = {
            crew.id: crew.name
            for crew in crews
        }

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
                str(order.call_id) if order.call_id is not None else "—"
            ]

            for column, value in enumerate(values):

                self.table.setItem(
                    row,
                    column,
                    QTableWidgetItem(value)
                )

        # Карта использует тот же результат фильтрации, что и таблица.
        self.map_orders = orders
        self.map_visible_orders = filtered_orders
        if self.map_widget is not None:
            self.map_widget.set_orders(orders, filtered_orders)
            self.sync_map_selection()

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
                       "Клиент, звонок и аудиозапись сохранятся.")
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
