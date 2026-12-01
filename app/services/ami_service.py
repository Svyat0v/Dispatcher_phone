import socket
from getpass import getpass


class AMIService:

    def __init__(self, host, port, username, password):
        self.host = host
        self.port = port
        self.username = username
        self.password = password

        self.client = None
        self.running = False

    def connect(self):
        self.client = socket.create_connection(
            (self.host, self.port),
            timeout=10
        )

        self.client.settimeout(1)
        self.running = True

        login = (
            "Action: Login\r\n"
            f"Username: {self.username}\r\n"
            f"Secret: {self.password}\r\n"
            "Events: on\r\n"
            "\r\n"
        )

        self.client.sendall(login.encode("utf-8"))

    @staticmethod
    def parse_event(message):
        event = {}

        for line in message.split("\r\n"):
            if ": " in line:
                key, value = line.split(": ", 1)
                event[key] = value

        return event

    def listen(self):
        buffer = b""

        while self.running:

            try:
                data = self.client.recv(4096)

            except socket.timeout:
                continue

            if not data:
                break

            buffer += data

            while b"\r\n\r\n" in buffer:
                message, buffer = buffer.split(
                    b"\r\n\r\n", 1
                )

                event = self.parse_event(
                    message.decode(
                        "utf-8", errors="replace"
                    )
                )

                if event.get("Response") == "Error":
                    raise ConnectionError(
                        event.get("Message")
                    )

                yield event

    def disconnect(self):
        self.running = False

        if self.client is not None:
            self.client.close()
            self.client = None


if __name__ == "__main__":

    service = AMIService(
        host="127.0.0.1",
        port=5038,
        username="dispatcher",
        password=getpass("AMI password: ")
    )

    try:
        service.connect()

        for event in service.listen():

            if event.get("Response") == "Success":
                print("Авторизация успешна")

            elif event.get("Event") == "Newchannel":
                print(
                    "Новый канал:",
                    event.get("CallerIDNum")
                )

            elif event.get("Event") == "Newstate":
                print(
                    "Состояние:",
                    event.get("ChannelStateDesc")
                )

            elif event.get("Event") == "Hangup":
                print("Канал завершён")

    except KeyboardInterrupt:
        print("Отключение от Asterisk")

    except OSError as error:
        print(f"Ошибка: {error}")

    finally:
        service.disconnect()
