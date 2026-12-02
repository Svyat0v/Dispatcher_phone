import socket
from threading import Thread

import pytest

from app.services.ami_service import AMIService, AMIAuthenticationError


def start_server(handler):
    listener = socket.socket()
    listener.bind(('127.0.0.1', 0))
    listener.listen()
    port = listener.getsockname()[1]
    errors = []

    def run():
        try:
            with listener, listener.accept()[0] as conn:
                conn.settimeout(4)
                handler(conn)
        except Exception as error:
            errors.append(error)

    thread = Thread(target=run, daemon=True)
    thread.start()
    return port, thread, errors


def read_frame(conn):
    data = b''
    while not data.endswith(b'\r\n\r\n'):
        part = conn.recv(1)
        if not part:
            raise ConnectionError('EOF')
        data += part
    return AMIService.parse_event(data.decode())


def send_response(conn, action_id, response='Success'):
    conn.sendall(f'Response: {response}\r\nActionID: {action_id}\r\n\r\n'.encode())


def test_ami_login_and_ping():
    def handler(conn):
        login = read_frame(conn)
        assert login['Action'] == 'Login'
        conn.sendall(b'Asterisk Call Manager/7.0.0\r\n')
        send_response(conn, login['ActionID'])
        ping = read_frame(conn)
        assert ping['Action'] == 'Ping'
        send_response(conn, ping['ActionID'])
        conn.sendall(b'Event: Hangup\r\nUniqueid: 123.1\r\n\r\n')

    port, thread, errors = start_server(handler)
    service = AMIService('127.0.0.1', port, 'test', 'test')
    service.PING_INTERVAL = 0
    try:
        service.connect()
        events = service.listen()
        assert next(events)['Response'] == 'Success'
        assert next(events)['Event'] == 'Hangup'
    finally:
        service.disconnect()
        thread.join(5)
    assert not errors


def test_ami_bad_password():
    def handler(conn):
        login = read_frame(conn)
        send_response(conn, login['ActionID'], 'Error')

    port, thread, errors = start_server(handler)
    service = AMIService('127.0.0.1', port, 'test', 'bad')
    try:
        service.connect()
        with pytest.raises(AMIAuthenticationError):
            next(service.listen())
    finally:
        service.disconnect()
        thread.join(5)
    assert not errors


def test_ami_connection_closed():
    def handler(conn):
        login = read_frame(conn)
        send_response(conn, login['ActionID'])

    port, thread, errors = start_server(handler)
    service = AMIService('127.0.0.1', port, 'test', 'test')
    try:
        service.connect()
        events = service.listen()
        next(events)
        with pytest.raises(ConnectionError):
            next(events)
    finally:
        service.disconnect()
        thread.join(5)
    assert not errors
