from PySide6.QtCore import QObject, Signal


class CallHandler(QObject):

    incoming_call = Signal(dict)
    call_answered = Signal(str)
    call_finished = Signal(str, str)

    def __init__(self):
        super().__init__()

        self.active_calls = {}

    def handle_event(self, event):

        event_type = event.get("Event")

        if event_type == "DialBegin":
            self.handle_incoming(event)

        elif event_type == "DialEnd":
            self.handle_dial_end(event)

        elif event_type == "Hangup":
            self.handle_hangup(event)

    def handle_incoming(self, event):

        destination = event.get("DestChannel", "")
        call_id = event.get("DestUniqueid")
        phone = event.get("CallerIDNum", "")

        if not destination.startswith("PJSIP/1001-"):
            return

        if not call_id or call_id in self.active_calls:
            return

        if not phone or phone == "<unknown>":
            phone = "Неизвестный"

        call = {
            "id": call_id,
            "phone": phone,
            "status": "ringing"
        }

        self.active_calls[call_id] = call

        self.incoming_call.emit(call.copy())

    def handle_dial_end(self, event):

        call_id = event.get("DestUniqueid")

        if call_id not in self.active_calls:
            return

        status = event.get("DialStatus")

        if status == "ANSWER":

            self.active_calls[call_id]["status"] = "answered"

            self.call_answered.emit(call_id)

        elif status in (
            "NOANSWER",
            "CANCEL",
            "BUSY",
            "CHANUNAVAIL",
            "CONGESTION",
            "ABORT"
        ):

            self.finish_call(call_id)

    def handle_hangup(self, event):

        call_id = event.get("Uniqueid")

        if call_id in self.active_calls:
            self.finish_call(call_id)

    def finish_call(self, call_id):

        call = self.active_calls.pop(call_id, None)

        if call is None:
            return

        status = call["status"]

        if status != "answered":
            status = "missed"

        self.call_finished.emit(call_id, status)
