
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QFormLayout,
    QLineEdit,
    QPushButton,
    QMessageBox
)

from app.services.crew_service import add_crew, get_crew_by_id, update_crew


class CrewDialog(QDialog):

    def __init__(self, parent=None, crew_id=None):
        super().__init__(parent)

        self.crew_id = crew_id
        self.setWindowTitle("Добавление исполнителя")
        self.resize(400, 250)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.name_input = QLineEdit()
        self.leader_input = QLineEdit()
        self.phone_input = QLineEdit()

        form.addRow("Название:", self.name_input)
        form.addRow("Ответственный:", self.leader_input)
        form.addRow("Телефон:", self.phone_input)

        layout.addLayout(form)

        self.save_button = QPushButton("Сохранить")
        layout.addWidget(self.save_button)

        self.save_button.clicked.connect(self.save_crew)

        if self.crew_id is not None:
            self.setWindowTitle("Редактирование исполнителя")
            self.load_crew()

    def load_crew(self):
        crew = get_crew_by_id(self.crew_id)
        if crew is None:
            self.save_button.setEnabled(False)
            QMessageBox.warning(self, "Ошибка", "Исполнитель не найден!")
            return

        self.name_input.setText(crew.name)
        self.leader_input.setText(crew.leader)
        self.phone_input.setText(crew.phone or "")

    def save_crew(self):
        name = self.name_input.text().strip()
        leader = self.leader_input.text().strip()
        phone = self.phone_input.text().strip()

        if not name or not leader:
            QMessageBox.warning(
                self,
                "Ошибка",
                "Заполните название и ответственного!"
            )
            return

        if self.crew_id is None:
            success = add_crew(name, leader, phone or None) is not None
        else:
            success = update_crew(self.crew_id, name, leader, phone or None)

        if not success:
            QMessageBox.warning(
                self,
                "Ошибка",
                "Не удалось сохранить исполнителя. Проверьте название: оно должно быть уникальным."
            )
            return

        self.accept()
