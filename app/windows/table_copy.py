"""Копирование без изменения содержимого таблицы."""
import csv
import io
from PySide6.QtCore import Qt, QPoint, QItemSelectionModel
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QAbstractItemView, QMenu


def copy_cell(table):
    item = table.currentItem()
    if item is not None and item.isSelected():
        QApplication.clipboard().setText(item.text())


def copy_row(table):
    item = table.currentItem()
    if item is None or not item.isSelected():
        return
    values = [table.item(item.row(), col).text() if table.item(item.row(), col) else ''
              for col in range(table.columnCount()) if not table.isColumnHidden(col)]
    buffer = io.StringIO(newline='')
    csv.writer(buffer, delimiter='\t', lineterminator='\n').writerow(values)
    QApplication.clipboard().setText(buffer.getvalue().removesuffix('\n'))


def enable_table_copy(table):
    # Визуально выделяем всю строку, но текущая ячейка остаётся доступной для Ctrl+C.
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    # Запрещаем любое пользовательское редактирование непосредственно в таблице.
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    if getattr(table, '_dispatcher_copy_enabled', False):
        return
    table._dispatcher_copy_enabled = True
    shortcut = QShortcut(QKeySequence(QKeySequence.StandardKey.Copy), table)
    shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
    shortcut.activated.connect(lambda: copy_cell(table))
    table._dispatcher_copy_shortcut = shortcut
    table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

    def menu_at(pos: QPoint):
        item = table.itemAt(pos)
        if item is None:
            return
        flags = QItemSelectionModel.SelectionFlag
        table.setCurrentItem(item, flags.ClearAndSelect | flags.Rows)
        menu = QMenu(table)
        cell = menu.addAction('Копировать ячейку')
        row = menu.addAction('Копировать строку')
        chosen = menu.exec(table.viewport().mapToGlobal(pos))
        if chosen == cell:
            copy_cell(table)
        elif chosen == row:
            copy_row(table)

    table.customContextMenuRequested.connect(menu_at)
