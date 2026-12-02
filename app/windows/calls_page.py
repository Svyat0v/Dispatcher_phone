from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QHeaderView,
    QMessageBox,
	QLineEdit,
	QComboBox,
	QHBoxLayout,
	QAbstractItemView
)
from PySide6.QtWidgets import QTableWidgetItem
from pathlib import Path

from app.services.client_service import get_client_by_phone, get_client_by_id
from app.services.call_service import get_all_calls, add_call, update_call_status
from app.windows.incoming_call_dialog import IncomingCallDialog
from app.windows.recording_dialog import RecordingDialog
from app.services.call_service import get_call_by_id


class CallsPage(QWidget):

	def __init__(self):
		super().__init__()

		layout = QVBoxLayout(self)

		title = QLabel("Управлегие звонками")

		self.test_button = QPushButton(
			"Имитировать входящих звонок"
		)

		self.table = QTableWidget()

		self.table.setColumnCount(7)

		self.table.setHorizontalHeaderLabels([
			"ID",
			"Номер телефон",
			"Клиента",
			"Дата и время",
			"Статус",
			"Тип звонка",
			"Длительность"
		])

		self.table.horizontalHeader().setSectionResizeMode(
			QHeaderView.ResizeMode.Stretch
		)
		# Панель поиска и фильтрации
		filter_layout = QHBoxLayout()

		self.search_input = QLineEdit()

		self.search_input.setPlaceholderText(
			"Поиск по номеру или ФИО клиента"
		)

		self.status_filter = QComboBox()

		self.status_filter.addItem(
			"Все статусы", None
		)
		self.status_filter.addItem(
			"Входящий", "ringing"
		)
		self.status_filter.addItem(
			"Принятые", "answered"
		)
		self.status_filter.addItem(
			"Пропущенные", "missed"
		)
		self.status_filter.addItem(
			"Отклонённые", "rejected"
		)

		self.type_filter = QComboBox()

		self.type_filter.addItem(
			"Все типы", None
		)
		self.type_filter.addItem(
			"Входящие", "incoming"
		)
		self.type_filter.addItem(
			"Исходящие", "outgoing"
		)

		self.reset_button = QPushButton("Сбросить")

		filter_layout.addWidget(self.search_input, 3)
		filter_layout.addWidget(self.status_filter, 1)
		filter_layout.addWidget(self.type_filter, 1)
		filter_layout.addWidget(self.reset_button)

		layout.addWidget(title)
		layout.addLayout(filter_layout)
		layout.addWidget(self.test_button)

		self.play_recording_button = QPushButton(
			"Прослушать запись"
		)

		layout.addWidget(self.play_recording_button)

		self.play_recording_button.clicked.connect(
			self.play_recording
		)

		layout.addWidget(self.table)

		self.test_button.clicked.connect(
			self.simulate_call
		)

		self.search_input.textChanged.connect(
			self.load_calls
		)

		self.status_filter.currentIndexChanged.connect(
			self.load_calls
		)

		self.type_filter.currentIndexChanged.connect(
			self.load_calls
		)

		self.reset_button.clicked.connect(
			self.reset_filters
		)

		self.table.setEditTriggers(
			QAbstractItemView.EditTrigger.NoEditTriggers
		)

		self.table.setSelectionBehavior(
			QAbstractItemView.SelectionBehavior.SelectRows
		)

		self.load_calls()


	def simulate_call(self):
		phone = "+7900123456"

		# Сохраняем новый звонок
		call_id = add_call(
	        phone=phone,
	        call_type="incoming",
	        status="ringing"
	    )

		if call_id is False:
			QMessageBox.warning(
	            self,
	            "Ошибка",
	            "Не удалось сохранить звонок!"
	        )
			return

		self.load_calls()

	    # Определяем звонящего
		client = get_client_by_phone(phone)
		print("Номер входящего звонка:", repr(phone))
		print("Клиент найден:", client)

		if client:
			print("ID:", client.id)
			print("ФИО:", client.full_name)
			print("Телефон из базы:", repr(client.phone))
			print("Адрес:", client.address)
		else:
		    print("Клиент с таким номером отсутствует!")

		client_name = (
	        client.full_name if client else "Неизвестный клиент"
	    )

		client_address = client.address if client else None
		client_id = client.id if client else None

	    # Показываем окно входящего звонка
		dialog = IncomingCallDialog(
		    phone=phone,
		    client_name=client_name,
		    address=client_address,
		    client_id=client_id,
		    parent=self
		)
		result = dialog.exec()

	    # Определяем новый статус
		if result == 1:
			new_status = "answered"

		elif result == 2:
			new_status = "rejected"

		else:
			new_status = "missed"

	    # Обновляем запись в SQLite
		success = update_call_status(call_id, new_status)

		if not success:
			QMessageBox.warning(
	            self,
	            "Ошибка",
	            "Не удалось обновить статус звонка!"
	        )

		self.load_calls()

	def load_calls(self):

		calls = get_all_calls()

		search_text = (
			self.search_input.text().strip().lower()
		)

		selected_status = (
			self.status_filter.currentData()
		)

		selected_type = (
			self.type_filter.currentData()
		)

		statuses = {
			"ringing": "Входящий",
			"answered": "Принят",
			"missed": "Пропущен",
			"rejected": "Отклонён"
		}

		call_types = {
			"incoming": "Входящий",
			"outgoing": "Исходящий"
		}

		filtered_calls = []

		for call in calls:

			# Фильтрация по статусу
			if selected_status is not None:

				if call.status != selected_status:
					continue

			# Фильтрация по типу
			if selected_type is not None:

				if call.call_type != selected_type:
					continue

			# Получаем клиента
			if call.client_id is not None:

				client = get_client_by_id(
					call.client_id
				)

			else:

				client = get_client_by_phone(
					call.phone
				)

			client_name = (
				client.full_name
				if client else "Неизвестный клиент"
			)

			# Поиск по номеру и имени
			if search_text:

				if (
						search_text not in call.phone.lower()
						and
						search_text not in client_name.lower()
				):
					continue

			filtered_calls.append(
				(call, client_name)
			)

		self.table.setRowCount(len(filtered_calls))

		for row, (call, client_name) in enumerate(
				filtered_calls
		):

			values = [
				str(call.id),
				call.phone,
				client_name,
				call.created_at.strftime(
					"%d.%m.%Y %H:%M:%S"
				),
				statuses.get(call.status, call.status),
				call_types.get(call.call_type, call.call_type),
				self.format_duration(call.duration)
			]

			for column, value in enumerate(values):
				self.table.setItem(
					row,
					column,
					QTableWidgetItem(str(value))
				)

	@staticmethod
	def format_duration(duration):

		if duration is None:
			return "—"

		hours, remainder = divmod(duration, 3600)
		minutes, seconds = divmod(remainder, 60)

		return f"{hours:02}:{minutes:02}:{seconds:02}"


	def reset_filters(self):
		self.search_input.clear()

		self.status_filter.setCurrentIndex(0)

		self.type_filter.setCurrentIndex(0)

	def play_recording(self):

		row = self.table.currentRow()

		if row < 0:
			QMessageBox.warning(
				self,
				"Внимание",
				"Выберите звонок"
			)

			return

		call_id = int(
			self.table.item(row, 0).text()
		)

		call = get_call_by_id(call_id)

		if not call or not call.recording_path:
			QMessageBox.information(
				self,
				"Запись отсутствует",
				"У этого звонка нет аудиозаписи"
			)

			return

		if not Path(call.recording_path).is_file():
			QMessageBox.warning(
				self,
				"Ошибка",
				"Аудиофайл не найден"
			)

			return

		dialog = RecordingDialog(
			recording_path=call.recording_path,
			parent=self
		)

		dialog.exec()
