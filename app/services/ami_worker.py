from PySide6.QtCore import QThread, Signal

from app.services.ami_service import AMIService


class AMIWorker(QThread):

    event_received = Signal(dict)
    connected = Signal()
    disconnected = Signal()
    error_occurred = Signal(str)

    def __init__(self, host, port, username, password):
        super().__init__()

        self.service = AMIService(
            host=host,
            port=port,
            username=username,
            password=password
        )

        self.running = True

    def run(self):

        try:
            self.service.connect()

            if not self.running:
                return

            for event in self.service.listen():

                if not self.running:
                    break

                if event.get("Response") == "Success":
                    self.connected.emit()

                if "Event" in event:
                    self.event_received.emit(event)

        except Exception as error:
            if self.running:
                self.error_occurred.emit(str(error))

        finally:
            self.service.disconnect()
            self.disconnected.emit()

    def stop(self):
        self.running = False
        self.service.running = False

    def closeEvent(self, event):

        if self.ami_worker and self.ami_worker.isRunning():

            self.ami_worker.stop()

            if not self.ami_worker.wait(12000):
                event.ignore()
                return

        event.accept()
