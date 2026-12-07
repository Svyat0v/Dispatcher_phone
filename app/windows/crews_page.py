from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QDialog,
    QAbstractItemView,
    QMessageBox
)

from app.services.crew_service import get_all_crews, delete_crew
from app.windows.crew_dialog import CrewDialog
from app.windows.crew_orders_dialog import CrewOrdersDialog
from app.services.order_service import get_active_orders_by_crew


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

        self.table = QTableWidget()

        self.table.setColumnCount(5)

        self.table.setHorizontalHeaderLabels([
            "ID",
            "Название",
            "Ответственный",
            "Телефон",
            "Статус"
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
        layout.addWidget(self.table)

        self.load_crews()

    def load_crews(self):

        crews = get_all_crews()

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
                status
            ]

            for column, value in enumerate(values):
                self.table.setItem(
                    row,
                    column,
                    QTableWidgetItem(value)
                )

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
