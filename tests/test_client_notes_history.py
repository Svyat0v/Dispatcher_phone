import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.database.connection import Base
from app.models.client import Client
from app.models.call import Call
from app.models.crew import Crew
from app.models.order import Order
from app.services import client_service as clients, client_orders_service as history


@pytest.fixture
def db(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'clients.sqlite').as_posix()}")
    factory = sessionmaker(bind=engine, autoflush=False)
    monkeypatch.setattr(clients, 'SessionLocal', factory)
    monkeypatch.setattr(history, 'SessionLocal', factory)
    Base.metadata.create_all(engine)
    yield factory
    engine.dispose()


def create_client(phone='89001234567'):
    assert clients.add_client('Иванов', phone, email='old@example.com', comment='Первичная заметка')
    return clients.get_client_by_phone(phone).id


def add_order(db, phone, status='Новая'):
    with db() as session:
        order = Order(client_name='Заявитель', phone=phone, address='Тверь', description='Тест', priority='Срочная', status=status)
        session.add(order)
        session.commit()
        return order.id


def test_description_and_email_preserved(db):
    client_id = create_client()
    assert clients.update_client(client_id, 'Иванов', '89001234567', 'Тверь', comment='Уточнять детали')
    client = clients.get_client_by_id(client_id)
    assert client.comment == 'Уточнять детали' and client.email == 'old@example.com'
    assert clients.update_client(client_id, 'Иванов', '89001234567', 'Тверь', comment='')
    assert clients.get_client_by_id(client_id).comment == ''


def test_old_update_signature(db):
    client_id = create_client()
    assert clients.update_client(client_id, 'Иванов', '89001234567', 'Тверь', 'new@example.com')
    client = clients.get_client_by_id(client_id)
    assert client.comment == 'Первичная заметка' and client.email == 'new@example.com'


def test_history_all_statuses_and_phone_formats(db):
    client_id = create_client()
    a = add_order(db, '+7 (900) 123-45-67', 'Выполнена')
    b = add_order(db, '79001234567', 'Отменена')
    c = add_order(db, '89001234567', 'В работе')
    add_order(db, '89001234568')
    assert [o.id for o in history.get_client_orders(client_id)] == [c, b, a]


def test_ambiguous_numbers(db):
    first = create_client()
    second = create_client('79001234567')
    a = add_order(db, '89001234567')
    b = add_order(db, '79001234567')
    add_order(db, '+79001234567')
    assert [o.id for o in history.get_client_orders(first)] == [a]
    assert [o.id for o in history.get_client_orders(second)] == [b]


def test_invalid_phone_and_missing_client(db):
    client_id = create_client('-')
    add_order(db, '-')
    assert not history.get_client_orders(client_id)
    assert not history.get_client_orders(999)


def test_log_client_note_and_history(db, caplog):
    import logging
    caplog.set_level(logging.INFO, logger="app")
    client_id = create_client()
    assert clients.update_client(client_id, 'Иванов', '89001234567', 'Тверь', comment='private note')
    add_order(db, '89001234567')
    assert len(history.get_client_orders(client_id)) == 1
    assert 'Создан клиент ID=' in caplog.text
    assert 'Изменено описание клиента ID=' in caplog.text
    assert 'Загружена история заявок клиента ID=' in caplog.text
    for secret in ('private note', '89001234567', 'Иванов', 'old@example.com'):
        assert secret not in caplog.text
