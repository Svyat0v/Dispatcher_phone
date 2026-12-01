import socket
from getpass import getpass


HOST = "127.0.0.1"
PORT = 5038
USERNAME = "dispatcher"

def parse_event(message):
    event = {}

    for line in message.split("\r\n"):
        if ": " in line:
            key, value = line.split(": ", 1)
            event[key] = value

    return event


def connect_ami():
    password = getpass("AMI password: ")

    with socket.create_connection((HOST, PORT)) as client:

        print("Подключение установлено")

        login = (
            "Action: Login\r\n"
            f"Username: {USERNAME}\r\n"
            f"Secret: {password}\r\n"
            "Events: on\r\n"
            "\r\n"
        )

        client.sendall(login.encode("utf-8"))

        while True:
            buffer = b""

            while True:
                data = client.recv(4096)

                if not data:
                    break

                buffer += data

                while b"\r\n\r\n" in buffer:
                    message, buffer = buffer.split(
                        b"\r\n\r\n", 1
                    )

                    event = parse_event(
                        message.decode("utf-8", errors="replace")
                    )

                    if event.get("Event") == "Newchannel":
                        phone = event.get("CallerIDNum")
                        print(f"Новый звонок: {phone}")

                    elif event.get("Event") == "Hangup":
                        print("Канал звонка закрыт")


if __name__ == "__main__":
    connect_ami()
