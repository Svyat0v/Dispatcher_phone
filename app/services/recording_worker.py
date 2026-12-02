import logging

logger = logging.getLogger(__name__)

from PySide6.QtCore import QThread, Signal

from app.services.recording_service import RecordingService


class RecordingWorker(QThread):

    downloaded = Signal(int, str)
    error_occurred = Signal(str)

    def __init__(
        self,
        call_id,
        filename,
        host,
        username,
        password,
        port=22
    ):
        super().__init__()

        self.call_id = call_id
        self.filename = filename

        self.service = RecordingService(
            host=host,
            username=username,
            password=password,
            port=port
        )

    def run(self):

        try:

            path = self.service.download_recording(
                self.filename
            )

            if path:
                self.downloaded.emit(
                    self.call_id,
                    path
                )
            else:
                self.error_occurred.emit(
                    "Не удалось скачать запись"
                )

        except Exception as error:
            logger.error("Ошибка рабочего потока (%s)", type(error).__name__)

            self.error_occurred.emit(str(error))
