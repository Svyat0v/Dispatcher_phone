"""Regression tests. All database operations use an isolated temporary SQLite file."""
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import connection, init_db, migrate
from app.services import (
    call_service as calls, client_service as clients, crew_service as crews,
    order_service as orders, order_history_service as history,
    report_service as reports,
)
from app.services.report_export_service import export_report
from app.models.call import Call
from app.models.order import Order
from app.telephony.ami_protocol import parse_ami_frames


@pytest.fixture
def db(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    factory = sessionmaker(bind=engine, autoflush=False)
    # Patch both original and directly imported session factories.
    for module in (connection, calls, clients, crews, orders, history, reports):
        monkeypatch.setattr(module, "SessionLocal", factory)
    for module in (connection, init_db, migrate):
        monkeypatch.setattr(module, "engine", engine)
    try:
        init_db.create_database()
        yield factory
    finally:
        engine.dispose()


def new_order(call_id=None):
    result = orders.add_order("Тестовый клиент", "89001234567", "Тестовая 1",
                              "Утечка", "Обычная", call_id=call_id)
    assert result
    return result


def test_client_duplicate(db):
    assert clients.add_client("Тест", "89001234567")
    assert not clients.add_client("Дубликат", "89001234567")
    assert len(clients.get_all_clients()) == 1


def test_client_delete_preserves_call(db):
    assert clients.add_client("Тест", "89001234567")
    client = clients.get_client_by_phone("89001234567")
    call = calls.add_call(client.phone, "incoming", "ringing", client_id=client.id)
    assert clients.delete_client(client.id)
    assert calls.get_call_by_id(call).client_id is None


def test_call_lifecycle(db):
    call = calls.add_call("89001234567", "incoming", "ringing", asterisk_id="test.1")
    assert calls.answer_call(call)
    with db() as session:
        row = session.get(Call, call)
        row.answered_at = datetime.now() - timedelta(seconds=65)
        session.commit()
    assert calls.finish_call(call, "answered")
    result = calls.get_call_by_asterisk_id("test.1")
    assert result.status == "answered" and result.duration >= 65
    assert calls.finish_call(call, "missed")
    assert calls.get_call_by_id(call).status == "answered"
    assert calls.update_recording_path(call, "test.wav")
    assert calls.get_call_by_id(call).recording_path == "test.wav"


def test_missed_call(db):
    call = calls.add_call("89001234567", "incoming", "ringing")
    assert calls.finish_call(call, "missed")
    result = calls.get_call_by_id(call)
    assert result.duration == 0 and result.ended_at is not None


def test_order_edit_history(db):
    call = calls.add_call("89001234567", "incoming", "answered")
    order = new_order(call)
    assert orders.update_order(order, "Тестовый клиент", "89001234567", "Тестовая 1", "Ремонт", "Срочная")
    assert orders.get_order_by_id(order).call_id == call
    events = history.get_order_history(order)
    assert [e.action for e in events] == ["Создание заявки", "Изменение описания", "Изменение приоритета"]
    assert orders.update_order(order, "Тестовый клиент", "89001234567", "Тестовая 1", "Ремонт", "Срочная")
    assert len(history.get_order_history(order)) == 3


def test_order_invalid_call(db):
    assert not orders.add_order("Тест", "123", "Адрес", "Описание", "Обычная", call_id=999)
    assert not orders.get_all_orders()


def test_crew_assignment(db):
    crew = crews.add_crew("Бригада 1", "Тест")
    a, b = new_order(), new_order()
    assert not orders.update_order_status(a, "В работе")
    assert orders.assign_crew(a, crew)
    assert orders.update_order_status(a, "В работе")
    assert not orders.assign_crew(b, crew)
    assert orders.update_order_status(a, "Выполнена")
    assert orders.assign_crew(b, crew)
    assert {o.id for o in crews.get_crew_orders(crew)} == {a, b}
    assert any(e.action == "Изменение статуса" for e in history.get_order_history(a))


def test_crew_edit_and_delete(db):
    a = crews.add_crew("Первая", "Тест")
    b = crews.add_crew("Вторая", "Тест")
    assert not crews.update_crew(a, "Вторая", "Тест")
    assert crews.update_crew(a, "Новая первая", "Тест")
    order = new_order()
    assert orders.assign_crew(order, a)
    assert not crews.delete_crew(a)[0]
    assert crews.delete_crew(b)[0]
    assert orders.get_order_by_id(order).crew_id == a


def test_reports_and_excel(db, tmp_path):
    from openpyxl import load_workbook
    today = date.today()
    call = calls.add_call("123", "incoming", "answered")
    order = new_order(call)
    with db() as session:
        session.get(Call, call).duration = 60
        session.commit()
    data = reports.get_report(today, today)
    assert data["calls_total"] == 1 and data["orders_total"] == 1
    assert data["avg_duration"] == 60
    assert reports.get_report(today-timedelta(days=1), today-timedelta(days=1))["orders_total"] == 0
    path = export_report(tmp_path / "report.xlsx", data, today, today)
    workbook = load_workbook(path)
    try:
        assert workbook.sheetnames == ["Сводка", "Звонки", "Заявки", "Бригады"]
        assert workbook["Сводка"]["B4"].value == 1
    finally:
        workbook.close()


def test_migrations_repeat(db):
    for _ in range(2):
        migrate.migrate_calls()
        migrate.migrate_orders()
        migrate.migrate_order_history()
    assert new_order()


def test_ami_partial_frames():
    first, rest = parse_ami_frames(b"Event: DialBegin\r\nUniqueid: 123")
    assert first == []
    messages, rest = parse_ami_frames(rest + b"\r\n\r\nEvent: Hangup\r\n\r\n")
    assert [m["Event"] for m in messages] == ["DialBegin", "Hangup"]
    assert rest == b""
