"""Офлайн-подсказки: поиск вне GUI-потока, ручной ввод остаётся доступен."""
from PySide6.QtCore import QObject, QTimer, QStringListModel, Qt, Signal, Slot, QRunnable, QThreadPool
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QCompleter
from app.windows.offline_geocoder import OfflineData, data_dir


class SearchSignals(QObject):
    finished = Signal(str, object, str)


class SearchTask(QRunnable):
    def __init__(self, path, query):
        super().__init__()
        self.path, self.query = path, query
        self.signals = SearchSignals()

    def run(self):
        data = None
        try:
            data = OfflineData(self.path)
            result = data.suggest(self.query)
            exact = data.locate(self.query)
            status = 'Адрес найден на карте' if exact else ('Выберите адрес из списка или продолжите ввод' if result else 'Точный адрес не найден — можно указать точку вручную')
        except Exception:
            result, status = [], 'Локальный справочник недоступен — введите адрес вручную'
        finally:
            if data is not None:
                data.db.close()
        self.signals.finished.emit(self.query, result, status)


class AddressCompletion(QObject):
    def __init__(self, field, label, parent=None):
        super().__init__(parent)
        self.field, self.label = field, label
        self.path = data_dir() / 'offline_map.sqlite'
        self.model = QStringListModel(self)
        self.completer = QCompleter(self.model, self)
        self.completer.setCompletionMode(QCompleter.CompletionMode.UnfilteredPopupCompletion)
        self.completer.setMaxVisibleItems(8)
        self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        field.setCompleter(self.completer)
        # QCompleter — отдельное всплывающее окно. Системная тёмная
        # палитра Windows не должна влиять на светлый интерфейс программы.
        popup = self.completer.popup()
        palette = popup.palette()
        for role, color in (
            (QPalette.ColorRole.Base, '#ffffff'),
            (QPalette.ColorRole.Window, '#ffffff'),
            (QPalette.ColorRole.AlternateBase, '#f1f5fa'),
            (QPalette.ColorRole.Text, '#233247'),
            (QPalette.ColorRole.WindowText, '#233247'),
            (QPalette.ColorRole.Highlight, '#2867ba'),
            (QPalette.ColorRole.HighlightedText, '#ffffff'),
        ):
            palette.setColor(role, QColor(color))
        popup.setPalette(palette)
        popup.setStyleSheet("""
            QAbstractItemView {
                background-color: #ffffff;
                color: #233247;
                border: 1px solid #c9d4e2;
                border-radius: 6px;
                padding: 3px;
                outline: none;
                selection-background-color: #2867ba;
                selection-color: #ffffff;
            }
            QAbstractItemView::item {
                background-color: #ffffff;
                color: #233247;
                padding: 6px 8px;
                min-height: 20px;
                border-radius: 4px;
            }
            QAbstractItemView::item:hover {
                background-color: #edf4fd;
                color: #233247;
            }
            QAbstractItemView::item:selected {
                background-color: #2867ba;
                color: #ffffff;
            }
        """)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(300)
        self.timer.timeout.connect(self.start)
        self.active = None
        self.pending = False
        self.allow_popup = False
        field.textEdited.connect(self.edited)
        self.completer.activated[str].connect(self.chosen)
        label.setWordWrap(True)
        label.setText('Введите населённый пункт, улицу и дом. Подсказки работают без интернета.' if self.path.is_file() else 'Локальный справочник недоступен — введите адрес вручную')

    def edited(self, _text):
        self.allow_popup = True
        self.model.setStringList([])
        self.completer.popup().hide()
        self.timer.start()

    def chosen(self, text):
        self.allow_popup = False
        self.field.setText(text)
        self.completer.popup().hide()
        self.timer.start()

    @Slot()
    def start(self):
        if self.active is not None:
            self.pending = True
            return
        self.pending = False
        query = self.field.text().strip()
        if len(query) < 3 or not self.path.is_file():
            self.model.setStringList([])
            self.label.setText('Введите минимум три символа адреса' if self.path.is_file() else 'Локальный справочник недоступен — введите адрес вручную')
            return
        self.active = SearchTask(self.path, query)
        self.active.signals.finished.connect(self.finished, Qt.ConnectionType.QueuedConnection)
        QThreadPool.globalInstance().start(self.active)

    @Slot(str, object, str)
    def finished(self, query, result, status):
        self.active = None
        if query == self.field.text().strip():
            self.label.setText(status)
            self.model.setStringList(result)
            if self.allow_popup and result and self.field.hasFocus() and self.field.isVisible() and result != [query]:
                self.completer.setCompletionPrefix('')
                self.completer.complete()
        if self.pending:
            self.start()
