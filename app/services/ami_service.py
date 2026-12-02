import socket
from time import monotonic
from uuid import uuid4


class AMIAuthenticationError(ConnectionError):
    pass


class AMIService:
    LOGIN_TIMEOUT = 10
    PING_INTERVAL = 15
    PING_TIMEOUT = 10
    MAX_BUFFER = 1024 * 1024

    def __init__(self, host, port, username, password):
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.client = None
        self.running = False
        self.login_id = None

    def connect(self):
        if any(c in value for value in (self.username, self.password)
               for c in ('\r', '\n')):
            raise AMIAuthenticationError('Недопустимые символы в данных AMI')
        self.client = socket.create_connection(
            (self.host, self.port), timeout=10
        )
        self.client.settimeout(1)
        self.running = True
        self.login_id = uuid4().hex
        self.client.sendall((
            'Action: Login\r\n'
            f'ActionID: {self.login_id}\r\n'
            f'Username: {self.username}\r\n'
            f'Secret: {self.password}\r\n'
            'Events: on\r\n\r\n'
        ).encode('utf-8'))

    @staticmethod
    def parse_event(message):
        event = {}
        for line in message.split('\r\n'):
            if ':' in line:
                key, value = line.split(':', 1)
                event[key.strip()] = value.strip()
        return event

    def listen(self):
        buffer = b''
        authenticated = False
        login_deadline = monotonic() + self.LOGIN_TIMEOUT
        next_ping = None
        ping_id = None
        ping_deadline = None

        while self.running:
            now = monotonic()
            if not authenticated and now >= login_deadline:
                raise TimeoutError('Нет ответа на авторизацию AMI')
            if ping_id is not None and now >= ping_deadline:
                raise TimeoutError('Asterisk не ответил на Ping')
            if authenticated and ping_id is None and now >= next_ping:
                ping_id = uuid4().hex
                self.client.sendall((
                    f'Action: Ping\r\nActionID: {ping_id}\r\n\r\n'
                ).encode('ascii'))
                ping_deadline = monotonic() + self.PING_TIMEOUT

            try:
                data = self.client.recv(4096)
            except socket.timeout:
                continue
            if not data:
                if self.running:
                    raise ConnectionError('Соединение AMI закрыто сервером')
                break

            buffer += data
            if len(buffer) > self.MAX_BUFFER:
                raise ConnectionError('Слишком большой буфер AMI')
            while self.running and b'\r\n\r\n' in buffer:
                message, buffer = buffer.split(b'\r\n\r\n', 1)
                event = self.parse_event(message.decode('utf-8', errors='replace'))
                response = event.get('Response')
                action_id = event.get('ActionID')
                if not authenticated:
                    if response == 'Error' and action_id in (None, self.login_id):
                        raise AMIAuthenticationError('Asterisk отклонил авторизацию AMI')
                    if response == 'Success' and action_id == self.login_id:
                        authenticated = True
                        next_ping = monotonic() + self.PING_INTERVAL
                        yield event
                    continue

                if ping_id is not None and action_id == ping_id:
                    if response == 'Success':
                        ping_id = None
                        ping_deadline = None
                        next_ping = monotonic() + self.PING_INTERVAL
                    elif response == 'Error':
                        raise ConnectionError('Asterisk отклонил Ping')
                    continue

                if 'Event' in event:
                    yield event

    def disconnect(self):
        self.running = False
        if self.client is not None:
            try:
                self.client.close()
            finally:
                self.client = None
