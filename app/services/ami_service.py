import socket
from getpass import getpass


HOST = "127.0.0.1"
PORT = 5038
USERNAME = "dispatcher"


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
            data = client.recv(4096)

            if not data:
                break

            print(data.decode("utf-8", errors="replace"))


if __name__ == "__main__":
    connect_ami()
