"""Тесты новых функций. Используют только отдельную временную SQLite."""
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from app.database.connection import Base
from app.models.client import Client
from app.models.call import Call
from app.models.crew import Crew
from app.models.order import Order
from app.models.order_history import OrderHistory
from app.services import order_service as orders, client_service as clients
from app.services.client_phone import phone_key


@pytest.fixture
def db(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'isolated.sqlite').as_posix()}")
    @event.listens_for(engine, 'connect')
    def enable_fk(conn, _):
        conn.execute('PRAGMA foreign_keys=ON')
    factory = sessionmaker(bind=engine, autoflush=False)
    monkeypatch.setattr(orders, 'SessionLocal', factory)
    monkeypatch.setattr(clients, 'SessionLocal', factory)
    Base.metadata.create_all(engine)
    yield factory
    engine.dispose()


def new_order(phone='89001234567', name='Иванов Иван', address='Тверь, дом 1', call_id=None):
    return orders.add_order(name, phone, address, 'Утечка', 'Срочная', call_id=call_id)


def test_create_client_and_match_phone(db):
    assert new_order()
    client = clients.get_client_by_phone('+7 (900) 123-45-67')
    assert client.full_name == 'Иванов Иван' and client.address == 'Тверь, дом 1'
    assert new_order('+79001234567', 'Другое имя', 'Другой адрес')
    assert len(clients.get_all_clients()) == 1
    assert clients.get_client_by_phone('79001234567').address == 'Тверь, дом 1'
    assert clients.get_client_by_phone('79001234567').full_name == 'Иванов Иван'


def test_existing_blank_fields(db):
    assert clients.add_client('Неизвестный клиент', '79001234567', email='test@example.com')
    assert new_order()
    client = clients.get_client_by_phone('79001234567')
    assert client.full_name == 'Иванов Иван' and client.address == 'Тверь, дом 1'
    assert client.email == 'test@example.com'


def test_delete_order_preserves_call_and_client(db):
    with db() as session:
        call = Call(phone='79001234567', call_type='incoming', status='answered', recording_path='record.wav')
        session.add(call)
        session.commit()
        call_id = call.id
    order_id = new_order(call_id=call_id)
    assert order_id
    with db() as session:
        client_id = session.get(Call, call_id).client_id
        assert client_id is not None
        assert session.query(OrderHistory).filter_by(order_id=order_id).count() == 1
    assert orders.delete_order(order_id)
    assert not orders.delete_order(order_id)
    with db() as session:
        assert session.get(Order, order_id) is None
        assert session.query(OrderHistory).filter_by(order_id=order_id).count() == 0
        assert session.get(Call, call_id).recording_path == 'record.wav'
        assert session.get(Client, client_id) is not None


def test_invalid_call_does_not_create_client(db):
    assert not new_order(call_id=999)
    assert not clients.get_all_clients()


def test_placeholder_phone(db):
    assert new_order('-')
    assert not clients.get_all_clients()


def test_ambiguous_numbers_do_not_merge(db):
    assert clients.add_client('Первый', '89001234567')
    assert clients.add_client('Второй', '79001234567')
    assert new_order('+7 900 1234567')
    assert len(clients.get_all_clients()) == 2
    assert clients.get_client_by_phone('+7 900 1234567') is None
    assert clients.get_client_by_phone('79001234567').full_name == 'Второй'


def test_phone_normalization():
    assert phone_key('8 (900) 123-45-67') == phone_key('79001234567') == phone_key('+7 900 1234567')
    assert phone_key('-') is None
    assert phone_key('неизвестен') is None


def test_atomic_rollback(db, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError('test rollback')
    monkeypatch.setattr(orders, 'add_order_history', fail)
    assert not new_order()
    assert not clients.get_all_clients()
    assert not orders.get_all_orders()


def test_logging_after_commit(db, caplog, monkeypatch):
    import logging
    caplog.set_level(logging.INFO, logger="app")
    order_id = new_order()
    assert order_id
    assert "Создана заявка ID=" in caplog.text
    assert "Автоматически создан клиент ID=" in caplog.text
    assert "89001234567" not in caplog.text and "Иванов Иван" not in caplog.text
    assert orders.delete_order(order_id)
    assert "Удалена заявка ID=" in caplog.text
    caplog.clear()
    def fail(*args, **kwargs):
        raise RuntimeError("private data")
    monkeypatch.setattr(orders, "add_order_history", fail)
    assert not new_order()
    assert "Создана заявка" not in caplog.text
    assert "Автоматически создан клиент" not in caplog.text
    assert "private data" not in caplog.text
    assert "Ошибка создания заявки" in caplog.text
