import logging
from threading import Event

from PySide6.QtCore import QThread, Signal

from app.services.ami_service import AMIService, AMIAuthenticationError

logger = logging.getLogger(__name__)


class AMIWorker(QThread):
    event_received = Signal(dict)
    connected = Signal()
    disconnected = Signal()
    error_occurred = Signal(str)
    retrying = Signal(int)

    def __init__(self, host, port, username, password):
        super().__init__()
        self.service = AMIService(host, port, username, password)
        self._stop_event = Event()

    def run(self):
        delay = 5
        while not self._stop_event.is_set():
            authenticated = False
            fatal_error = None
            try:
                self.service.connect()
                if self._stop_event.is_set():
                    break
                for event in self.service.listen():
                    if self._stop_event.is_set():
                        break
                    if event.get('Response') == 'Success' and not authenticated:
                        authenticated = True
                        delay = 5
                        self.connected.emit()
                    if authenticated and 'Event' in event:
                        self.event_received.emit(event)
            except AMIAuthenticationError as error:
                fatal_error = str(error)
            except OSError as error:
                if not self._stop_event.is_set():
                    logger.warning('Связь AMI недоступна (%s)', type(error).__name__)
            except Exception as error:
                logger.error('Ошибка рабочего потока AMI (%s)', type(error).__name__)
                fatal_error = 'Внутренняя ошибка AMI'
            finally:
                self.service.disconnect()
                if authenticated:
                    self.disconnected.emit()

            if self._stop_event.is_set():
                break
            if fatal_error:
                self.error_occurred.emit(fatal_error)
                break
            self.retrying.emit(delay)
            if self._stop_event.wait(delay):
                break
            delay = min(delay * 2, 30)

    def stop(self):
        self._stop_event.set()
        self.service.running = False
