from datetime import timedelta
from pathlib import Path


def export_report(path, data, start_date, end_date):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    summary = wb.active
    summary.title = 'Сводка'

    def fill(sheet, headings, rows, widths):
        sheet.append([f'Период: {start_date:%d.%m.%Y} — {end_date:%d.%m.%Y}'])
        sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headings))
        sheet['A1'].font = Font(bold=True, size=13)
        sheet.append(['По дате создания; статусы и исполнителя — текущие.'])
        sheet.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(headings))
        sheet['A2'].alignment = Alignment(wrap_text=True)
        sheet.row_dimensions[2].height = 30
        sheet.append(headings)
        for cell in sheet[3]:
            cell.fill = PatternFill('solid', fgColor='24476A')
            cell.font = Font(bold=True, color='FFFFFF')
        for values in rows:
            sheet.append(list(values))
            for cell in sheet[sheet.max_row]:
                # Названия бригад должны оставаться текстом, а не формулами.
                if isinstance(cell.value, str):
                    cell.data_type = 's'
                cell.alignment = Alignment(vertical='center', wrap_text=True)
                if sheet.max_row % 2 == 0:
                    cell.fill = PatternFill('solid', fgColor='EDF3F8')
        for i, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(i)].width = width
        sheet.freeze_panes = 'A4'
        sheet.sheet_view.showGridLines = False

    avg = data['avg_duration']
    fill(summary, ['Показатель', 'Значение'], [
        ('Всего звонков', data['calls_total']),
        ('Всего заявок', data['orders_total']),
        ('Средняя длительность принятого звонка', timedelta(seconds=round(avg)) if avg is not None else 'Нет данных'),
    ], [48, 24])
    if avg is not None:
        summary['B6'].number_format = '[h]:mm:ss'
    calls = data['calls']
    orders = data['orders']
    priorities = data['priorities']
    def counts(values, labels):
        return [(label, values.get(key, 0)) for key, label in labels.items()] + [(str(key or 'Не указан'), value) for key, value in values.items() if key not in labels]
    fill(wb.create_sheet('Звонки'), ['Статус', 'Количество'], [('Всего', data['calls_total'])] + counts(calls, {'answered':'Принятые', 'missed':'Пропущенные', 'rejected':'Отклонённые', 'ringing':'Ожидание'}), [45, 22])
    fill(wb.create_sheet('Заявки'), ['Показатель', 'Количество'], [('Всего', data['orders_total'])] + counts(orders, {s:s for s in ('Новая','В работе','Выполнена','Отменена')}) + [('Приоритет: ' + label, value) for label, value in counts(priorities, {s:s for s in ('Обычная','Срочная','Аварийная')})], [45, 22])
    crews = wb.create_sheet('Исполнители')
    fill(crews, ['Исполнитель','Всего','Новые','В работе','Выполнены','Отменены'], data['crews'], [38, 15, 15, 15, 17, 17])
    crews.auto_filter.ref = f'A3:F{crews.max_row}'
    path = Path(path)
    if path.suffix.lower() != '.xlsx':
        path = path.with_suffix('.xlsx')
    wb.save(path)
    return path
