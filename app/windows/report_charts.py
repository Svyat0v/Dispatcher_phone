from PySide6.QtWidgets import (
    QGroupBox, QVBoxLayout, QHBoxLayout, QLabel, QProgressBar, QWidget
)


class ReportChart(QGroupBox):
    """Горизонтальные диаграммы на стандартных виджетах Qt."""

    def __init__(self, title, parent=None):
        super().__init__(title, parent)
        self.rows_layout = QVBoxLayout(self)
        self.set_data([])

    def set_data(self, rows, total=None):
        while self.rows_layout.count():
            item = self.rows_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()

        known_total = sum(count for _, count, _ in rows)
        total = known_total if total is None else total
        if total > known_total:
            rows = [*rows, ("Другие", total - known_total, "#777d85")]
        if not total:
            self.rows_layout.addWidget(QLabel("Нет данных за период"))
            return

        for name, count, color in rows:
            row = QWidget(self)
            layout = QVBoxLayout(row)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(2)
            header = QHBoxLayout()
            header.addWidget(QLabel(name))
            header.addStretch()
            percent = count * 100 / total
            header.addWidget(QLabel(f"{count} ({percent:.1f}%)"))
            layout.addLayout(header)
            bar = QProgressBar(row)
            bar.setRange(0, 1000)
            bar.setValue(round(percent * 10))
            bar.setTextVisible(False)
            bar.setFixedHeight(8)
            bar.setStyleSheet(
                "QProgressBar { border: 0; border-radius: 4px; background: palette(midlight); }"
                f"QProgressBar::chunk {{ background: {color}; border-radius: 4px; }}"
            )
            layout.addWidget(bar)
            self.rows_layout.addWidget(row)
        self.rows_layout.addStretch()
