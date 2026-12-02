"""Единая светлая тема Dispatcher Phone на стандартных виджетах Qt."""

from PySide6.QtWidgets import QApplication


STYLE = """
QWidget {
    font-family: "Segoe UI";
    font-size: 13px;
    color: #233247;
}
QMainWindow, QDialog { background: #f3f6fa; }
QWidget#dispatcherSidebar { background: #17283e; border-radius: 10px; }
QLabel#brandTitle { color: #ffffff; font-size: 19px; font-weight: 700; }
QLabel#brandSubtitle { color: #b7c8dc; font-size: 12px; }
QLabel#sectionTitle { font-size: 24px; font-weight: 700; color: #17283e; }
QLabel#telephonyStatus { color: #e4edf7; background: #243b55; padding: 9px; border-radius: 6px; }
QPushButton {
    background: #ffffff; border: 1px solid #c9d4e2;
    border-radius: 6px; padding: 7px 10px; min-height: 20px;
}
QPushButton:hover { background: #edf4fd; border-color: #7d9cc5; }
QPushButton:pressed { background: #dce9f8; }
QPushButton:focus { border: 1px solid #346cc1; }
QPushButton:disabled { color: #8895a6; background: #e9edf3; border-color: #dbe2eb; }
QPushButton[primary="true"] { background: #245eb0; color: white; border-color: #245eb0; font-weight: 600; }
QPushButton[primary="true"]:hover { background: #194d99; }
QPushButton[primary="true"]:disabled { background: #d5deeb; color: #65768c; border-color: #d5deeb; }
QWidget#dispatcherSidebar QPushButton { background: #243b55; color: #e4edf7; border: 1px solid #344d68; text-align: left; padding: 8px 12px; }
QWidget#dispatcherSidebar QPushButton:hover { background: #344f70; }
QWidget#dispatcherSidebar QPushButton:checked { background: #2867ba; color: #ffffff; border-color: #69a3f0; font-weight: 600; }
QWidget#dispatcherSidebar QPushButton:disabled { background: #243b55; color: #8c9fb6; }
QLineEdit, QTextEdit, QComboBox, QDateEdit, QDateTimeEdit, QSpinBox {
    background: #ffffff; border: 1px solid #c9d4e2; border-radius: 6px;
    padding: 5px 7px; selection-background-color: #2867ba; selection-color: white;
}
QLineEdit:focus, QTextEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus { border-color: #346cc1; }
QComboBox, QDateEdit, QDateTimeEdit, QSpinBox { padding-right: 22px; }
QComboBox::drop-down, QDateEdit::drop-down, QDateTimeEdit::drop-down { width: 20px; border: none; }
QComboBox QAbstractItemView { background: #ffffff; selection-background-color: #2867ba; selection-color: white; }
QTableWidget { background: #ffffff; alternate-background-color: #f1f5fa; border: 1px solid #d5deea; border-radius: 6px; gridline-color: #e4eaf2; selection-background-color: #dceaff; selection-color: #17283e; }
QTableWidget::item { padding: 5px; }
QHeaderView::section { background: #e3eaf3; color: #283d55; border: none; border-right: 1px solid #d5deea; border-bottom: 1px solid #d5deea; padding: 7px; font-weight: 600; }
QTableCornerButton::section { background: #e3eaf3; border: none; }
QGroupBox { background: #ffffff; border: 1px solid #d5deea; border-radius: 8px; margin-top: 16px; padding: 12px 8px 8px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }
QTabWidget::pane { border: 1px solid #d5deea; background: #ffffff; }
QTabBar::tab { background: #e3eaf3; border: 1px solid #d5deea; padding: 8px 16px; }
QTabBar::tab:selected { background: #ffffff; color: #245eb0; font-weight: 600; }
QToolTip { background: #17283e; color: white; border: 1px solid #344d68; padding: 5px; }
"""


def apply_theme():
    app = QApplication.instance()
    if app is not None:
        app.setStyleSheet(STYLE)
