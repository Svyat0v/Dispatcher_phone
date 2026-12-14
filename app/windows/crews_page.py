import logging

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QDialog,
    QAbstractItemView,
    QMessageBox
)

from PySide6.QtCore import QCollator, QLocale, QTimer
from functools import cmp_to_key

from app.services.crew_service import get_all_crews, delete_crew, unbind_max_user
from app.windows.crew_dialog import CrewDialog
from app.windows.crew_orders_dialog import CrewOrdersDialog
from app.services.order_service import get_active_orders_by_crew


logger = logging.getLogger(__name__)


class CrewsPage(QWidget):

    def __init__(self):
        super().__init__()

        layout = QVBoxLayout(self)

        title = QLabel("Управление исполнителями")

        self.add_button = QPushButton("Добавить исполнителя")
        self.add_button.clicked.connect(self.open_crew_dialog)

        self.edit_button = QPushButton("Редактировать исполнителя")
        self.edit_button.clicked.connect(self.edit_selected_crew)

        self.delete_button = QPushButton("Удалить исполнителя")
        self.delete_button.clicked.connect(self.delete_selected_crew)

        self.orders_button = QPushButton("Заявки исполнителя")
        self.orders_button.clicked.connect(self.open_crew_orders)

        self.unlink_max_button = QPushButton("Отвязать MAX")
        self.unlink_max_button.setEnabled(False)
        self.unlink_max_button.clicked.connect(self.unlink_selected_max)
        self._max_links = {}

        self._sort_by = "name"
        self._collator = QCollator(QLocale("ru_RU"))
        self._collator.setNumericMode(True)
        sort_layout = QHBoxLayout()
        self.sort_fio_button = QPushButton("По ФИО")
        self.sort_position_button = QPushButton("По должности")
        for button in (self.sort_fio_button, self.sort_position_button):
            button.setCheckable(True)
            button.setAutoExclusive(True)
            sort_layout.addWidget(button)
        self.sort_position_button.setChecked(True)
        self.sort_fio_button.clicked.connect(lambda: self.set_sort("leader"))
        self.sort_position_button.clicked.connect(lambda: self.set_sort("name"))

        self.table = QTableWidget()

        self.table.setColumnCount(6)

        self.table.setHorizontalHeaderLabels([
            "ID",
            "Должность",
            "ФИО",
            "Телефон",
            "Статус",
            "MAX"
        ])

        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )

        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)

        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)

        layout.addWidget(title)
        layout.addWidget(self.add_button)
        layout.addWidget(self.edit_button)
        layout.addWidget(self.delete_button)
        layout.addWidget(self.orders_button)
        layout.addWidget(self.unlink_max_button)
        layout.addLayout(sort_layout)
        layout.addWidget(self.table)

        self.table.itemSelectionChanged.connect(self.update_max_button)
        self.load_crews()

        self.max_timer = QTimer(self)
        self.max_timer.setInterval(5000)
        self.max_timer.timeout.connect(self.refresh_max_statuses)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh_max_statuses()
        self.max_timer.start()

    def hideEvent(self, event):
        self.max_timer.stop()
        super().hideEvent(event)

    def set_sort(self, field):
        self._sort_by = field
        self.load_crews()

    def load_crews(self):

        crews = get_all_crews()
        self._max_links = {crew.id: crew.max_user_id for crew in crews}
        def compare(a, b):
            first = self._collator.compare(
                str(getattr(a, self._sort_by) or "").casefold(),
                str(getattr(b, self._sort_by) or "").casefold())
            if first:
                return first
            other = "leader" if self._sort_by == "name" else "name"
            second = self._collator.compare(str(getattr(a, other) or "").casefold(),
                                            str(getattr(b, other) or "").casefold())
            return second or (a.id > b.id) - (a.id < b.id)
        crews = sorted(crews, key=cmp_to_key(compare))
        self.table.clearSelection()
        self.table.setCurrentCell(-1, -1)

        self.table.setRowCount(len(crews))

        for row, crew in enumerate(crews):

            active_orders = get_active_orders_by_crew(crew.id)

            if active_orders:
                status = "На выезде"
            else:
                status = "Свободен"

            values = [
                str(crew.id),
                crew.name,
                crew.leader,
                crew.phone or "",
                status,
                self.max_status_text(crew.max_user_id)
            ]

            for column, value in enumerate(values):
                self.table.setItem(
                    row,
                    column,
                    QTableWidgetItem(value)
                )

        self.update_max_button()

    @staticmethod
    def max_status_text(user_id):
        return "Привязан" if user_id is not None else "Не привязан"

    def selected_crew_id(self):
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        if item is None or not self.table.selectedItems():
            return None
        return int(item.text())

    def update_max_button(self):
        crew_id = self.selected_crew_id()
        self.unlink_max_button.setEnabled(
            crew_id is not None and self._max_links.get(crew_id) is not None
        )

    def refresh_max_statuses(self):
        """Refresh only the MAX column, preserving selection and sorting."""
        try:
            links = {crew.id: crew.max_user_id for crew in get_all_crews()}
        except Exception as error:
            logger.warning("Не удалось обновить статусы MAX (%s)", type(error).__name__)
            self._max_links = {}
            for row in range(self.table.rowCount()):
                item = self.table.item(row, 5)
                if item is not None:
                    item.setText("Неизвестно")
            self.update_max_button()
            return

        self._max_links = links
        for row in range(self.table.rowCount()):
            id_item = self.table.item(row, 0)
            if id_item is None:
                continue
            crew_id = int(id_item.text())
            status = (self.max_status_text(links[crew_id])
                      if crew_id in links else "Неизвестно")
            item = self.table.item(row, 5)
            if item is None:
                self.table.setItem(row, 5, QTableWidgetItem(status))
            elif item.text() != status:
                item.setText(status)

        self.update_max_button()

    def unlink_selected_max(self):
        crew_id = self.selected_crew_id()
        expected_user_id = self._max_links.get(crew_id)
        if crew_id is None or expected_user_id is None:
            QMessageBox.warning(self, "MAX", "Выберите исполнителя с привязанным MAX.")
            return

        row = self.table.currentRow()
        leader = self.table.item(row, 2).text()
        answer = QMessageBox.question(
            self,
            "Отвязать MAX",
            f"Отвязать аккаунт MAX исполнителя «{leader}»?\n\n"
            "Исполнитель сможет повторно зарегистрироваться по своему номеру.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        # Do not unlink a different account if the binding changed meanwhile.
        success, message = unbind_max_user(crew_id, expected_user_id)
        self.refresh_max_statuses()
        if success:
            QMessageBox.information(self, "MAX", message)
        else:
            QMessageBox.warning(self, "MAX", message)

    def open_crew_dialog(self):
        dialog = CrewDialog(self)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.load_crews()

    def edit_selected_crew(self):
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        if item is None or not self.table.selectedItems():
            QMessageBox.warning(self, "Ошибка", "Выберите исполнителя!")
            return

        crew_id = int(item.text())
        dialog = CrewDialog(parent=self, crew_id=crew_id)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.load_crews()


    def delete_selected_crew(self):
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        if item is None or not self.table.selectedItems():
            QMessageBox.warning(self, "Ошибка", "Выберите исполнителя!")
            return

        crew_id = int(item.text())
        name = self.table.item(row, 1).text()
        answer = QMessageBox.question(
            self,
            "Подтверждение удаления",
            f"Удалить исполнителя «{name}»?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        success, message = delete_crew(crew_id)
        if success:
            self.load_crews()
            QMessageBox.information(self, "Успешно", message)
        else:
            QMessageBox.warning(self, "Удаление невозможно", message)


    def open_crew_orders(self):
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        if item is None or not self.table.selectedItems():
            QMessageBox.warning(self, "Ошибка", "Выберите исполнителя!")
            return

        dialog = CrewOrdersDialog(int(item.text()), parent=self)
        dialog.exec()
        self.load_crews()
