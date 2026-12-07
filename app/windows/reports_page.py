import logging

logger = logging.getLogger(__name__)

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QDateEdit, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QMessageBox, QGroupBox, QFileDialog
)
from app.services.report_service import get_report
from app.services.report_export_service import export_report
from app.windows.report_charts import ReportChart


class ReportsPage(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Отчёты и статистика"))
        period = QHBoxLayout()
        today = QDate.currentDate()
        self.start_date = QDateEdit(QDate(today.year(), today.month(), 1))
        self.end_date = QDateEdit(today)
        for field in (self.start_date, self.end_date):
            field.setCalendarPopup(True)
            field.setDisplayFormat("dd.MM.yyyy")
        period.addWidget(QLabel("С:"))
        period.addWidget(self.start_date)
        period.addWidget(QLabel("По:"))
        period.addWidget(self.end_date)
        self.refresh_button = QPushButton("Сформировать отчёт")
        period.addWidget(self.refresh_button)
        self.export_button = QPushButton("Экспорт в Excel")
        self.export_button.setEnabled(False)
        period.addWidget(self.export_button)
        layout.addLayout(period)
        self.note = QLabel("Период по дате создания. Статусы и исполнители — текущие.")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)

        summary = QHBoxLayout()
        self.calls_label = QLabel()
        self.orders_label = QLabel()
        for title, label in (("Звонки", self.calls_label), ("Заявки", self.orders_label)):
            group = QGroupBox(title)
            group_layout = QVBoxLayout(group)
            group_layout.addWidget(label)
            summary.addWidget(group, 1)
        layout.addLayout(summary)
        charts = QHBoxLayout()
        self.call_chart = ReportChart("Статусы звонков")
        self.order_chart = ReportChart("Статусы заявок")
        self.priority_chart = ReportChart("Приоритеты заявок")
        for chart in (self.call_chart, self.order_chart, self.priority_chart):
            charts.addWidget(chart, 1)
        layout.addLayout(charts)
        layout.addWidget(QLabel("Заявки по исполнителям"))
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels([
            "Исполнитель", "Всего", "Новые", "В работе", "Выполнены", "Отменены"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table)
        self.refresh_button.clicked.connect(self.load_report)
        self.export_button.clicked.connect(self.save_excel)
        self.start_date.dateChanged.connect(self.invalidate_export)
        self.end_date.dateChanged.connect(self.invalidate_export)
        self.report_data = None
        self.report_period = None

    def invalidate_export(self):
        self.report_data = None
        self.export_button.setEnabled(False)

    def load_report(self):
        self.invalidate_export()
        start = self.start_date.date().toPython()
        end = self.end_date.date().toPython()
        try:
            data = get_report(start, end)
        except Exception as error:
            logger.error("Ошибка формирования отчёта (%s)", type(error).__name__)
            self.calls_label.clear()
            self.orders_label.clear()
            self.table.setRowCount(0)
            for chart in (self.call_chart, self.order_chart, self.priority_chart):
                chart.set_data([])
            QMessageBox.warning(self, "Ошибка отчёта", str(error))
            return

        calls = data["calls"]
        orders = data["orders"]
        priorities = data["priorities"]
        self.call_chart.set_data([
            ("Принятые", calls.get("answered", 0), "#26845c"),
            ("Пропущенные", calls.get("missed", 0), "#c84b4b"),
            ("Отклонённые", calls.get("rejected", 0), "#a76a30"),
            ("Ожидание", calls.get("ringing", 0), "#497ec3"),
        ], data["calls_total"])
        self.order_chart.set_data([
            ("Новые", orders.get("Новая", 0), "#497ec3"),
            ("В работе", orders.get("В работе", 0), "#b47a2c"),
            ("Выполнены", orders.get("Выполнена", 0), "#26845c"),
            ("Отменены", orders.get("Отменена", 0), "#777d85"),
        ], data["orders_total"])
        self.priority_chart.set_data([
            ("Обычные", priorities.get("Обычная", 0), "#497ec3"),
            ("Срочные", priorities.get("Срочная", 0), "#b47a2c"),
            ("Аварийные", priorities.get("Аварийная", 0), "#c84b4b"),
        ], data["orders_total"])
        avg = data["avg_duration"]
        if avg is None:
            duration = "—"
        else:
            hours, rest = divmod(round(avg), 3600)
            minutes, seconds = divmod(rest, 60)
            duration = f"{hours:02}:{minutes:02}:{seconds:02}"
        self.calls_label.setText("\n".join([
            f"Всего: {data['calls_total']}",
            f"Принятые: {calls.get('answered', 0)}",
            f"Пропущенные: {calls.get('missed', 0)}",
            f"Отклонённые: {calls.get('rejected', 0)}",
            f"Входящие (ожидание): {calls.get('ringing', 0)}",
            f"Средняя длительность: {duration}",
        ]))
        self.orders_label.setText("\n".join([
            f"Всего: {data['orders_total']}",
            f"Новые: {orders.get('Новая', 0)}",
            f"В работе: {orders.get('В работе', 0)}",
            f"Выполненные: {orders.get('Выполнена', 0)}",
            f"Отменённые: {orders.get('Отменена', 0)}",
            f"Аварийные: {priorities.get('Аварийная', 0)}",
            f"Срочные: {priorities.get('Срочная', 0)}",
            f"Обычные: {priorities.get('Обычная', 0)}",
        ]))
        self.table.setRowCount(len(data["crews"]))
        for row, values in enumerate(data["crews"]):
            for col, value in enumerate(values):
                self.table.setItem(row, col, QTableWidgetItem(str(value)))

        self.report_data = data
        self.report_period = (start, end)
        self.export_button.setEnabled(True)

    def save_excel(self):
        if self.report_data is None:
            return
        data = self.report_data
        start, end = self.report_period
        filename = f"Отчёт_{start:%Y-%m-%d}_{end:%Y-%m-%d}.xlsx"
        path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить отчёт", filename, "Excel (*.xlsx)"
        )
        if not path:
            return
        try:
            saved = export_report(path, data, start, end)
        except ImportError:
            logger.error("Не установлена библиотека экспорта Excel")
            QMessageBox.warning(self, "Ошибка", "Установите openpyxl: python -m pip install openpyxl")
        except Exception as error:
            logger.error("Ошибка экспорта (%s)", type(error).__name__)
            QMessageBox.warning(self, "Ошибка экспорта", str(error))
        else:
            logger.info("Отчёт экспортирован в Excel")
            QMessageBox.information(self, "Отчёт сохранён", str(saved))
