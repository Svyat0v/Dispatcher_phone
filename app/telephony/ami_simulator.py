from PySide6.QtCore import QObject, Signal


class AmiSimulator(QObject):

    event_received = Signal(object)

    def simulate_incoming_call(self, phone):

        event = {
            "Event": "Newchannel",
            "Channel": "PJSIP/rostelecom-00000001",
            "CallerIDNum": phone,
            "Uniqueid": "test-call-001"
        }

        self.event_received.emit(event)
