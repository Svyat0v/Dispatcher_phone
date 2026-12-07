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
    QLabel
)
from pathlib import Path
from app.services.order_service import (
    get_all_orders,
    update_order_status,
    assign_crew
)
from app.services.crew_service import get_all_crews
from app.windows.order_dialog import OrderDialog
from app.windows.order_history_dialog import OrderHistoryDialog
from app.services.call_service import get_call_by_id
from app.windows.recording_dialog import RecordingDialog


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

        # Расположение элементов
        layout.addWidget(self.add_button)
        layout.addWidget(self.edit_button)
        layout.addWidget(self.history_button)
        layout.addLayout(status_layout)
        layout.addLayout(crew_layout)
        layout.addLayout(filter_layout)
        layout.addWidget(self.count_label)
        layout.addWidget(self.table)
        layout.addWidget(self.play_recording_button)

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

        self.search_input.textChanged.connect(self.load_orders)
        self.status_filter.currentIndexChanged.connect(self.load_orders)
        self.priority_filter.currentIndexChanged.connect(self.load_orders)
        self.crew_filter.currentIndexChanged.connect(self.load_orders)
        self.reset_filters_button.clicked.connect(self.reset_filters)

        # Загружаем заявки при открытии
        self.load_orders()

        self.load_crews_combo()

    def change_order_status(self):

        row = self.table.currentRow()

        if row == -1:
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

        if row == -1:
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

        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.load_orders()

    def play_call_recording(self):

        row = self.table.currentRow()

        if row == -1:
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

        if row == -1:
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

        if dialog.exec() == QDialog.DialogCode.Accepted:

            self.load_orders()

    def open_order_history(self):
        row = self.table.currentRow()

        if row == -1:
            QMessageBox.warning(self, "Ошибка", "Выберите заявку!")
            return

        order_id = int(self.table.item(row, 0).text())
        dialog = OrderHistoryDialog(order_id=order_id, parent=self)
        dialog.exec()
