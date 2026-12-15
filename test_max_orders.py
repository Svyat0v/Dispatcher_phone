import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

import requests
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.database.connection import Base
from app.models.client import Client  # register FK target in metadata
from app.models.crew import Crew
from app.models.order import Order
from app.models.order_history import OrderHistory
from app.services import order_service as service
from migrate_max_orders import migrate


class MaxOrderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "test.db"
        engine = create_engine(f"sqlite:///{self.path.as_posix()}")
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        migrate(self.path)
        self.sessions = sessionmaker(bind=engine)
        patcher = patch.object(service, "SessionLocal", self.sessions)
        patcher.start()
        self.addCleanup(patcher.stop)
        with self.sessions() as session:
            crew = Crew(name="Тест", leader="Исполнитель", phone="+79000000000",
                        max_user_id=123456789012)
            session.add(crew)
            session.flush()
            self.crew_id = crew.id
            order = Order(client_name="Тестовый заявитель", phone="+79001112233",
                          address="Тестовый адрес", description="Проверка", priority="Срочная",
                          status="Новая", crew_id=crew.id)
            session.add(order)
            session.flush()
            self.order_id = order.id
            session.commit()
        self.client = Mock()
        self.client.send_message.return_value = {
            "message": {"recipient": {"chat_type": "dialog", "user_id": 123456789012},
                        "body": {"mid": "mid.test"}}
        }

    def send(self, **kw):
        return service.send_order_to_max(self.order_id, client=self.client, **kw)

    def order(self):
        return service.get_order_by_id(self.order_id)

    def change(self, cls, record_id, **values):
        with self.sessions() as session:
            record = session.get(cls, record_id)
            for key, value in values.items():
                setattr(record, key, value)
            session.commit()

    def test_success_and_history(self):
        self.assertTrue(self.send()[0])
        order = self.order()
        self.assertEqual(order.max_send_state, "sent")
        self.assertEqual(order.max_message_id, "mid.test")
        self.assertEqual(order.max_recipient_id, 123456789012)
        self.assertIsNotNone(order.max_sent_at)
        self.assertEqual(order.status, "Новая")
        with self.sessions() as session:
            self.assertEqual(session.query(OrderHistory).filter_by(order_id=self.order_id).count(), 1)
        user_id, message = self.client.send_message.call_args.args
        self.assertEqual(user_id, 123456789012)
        self.assertIn("Тестовый адрес", message)
        self.assertNotIn("+79001112233", message)
        self.assertNotIn("Тестовый заявитель", message)

    def test_duplicate(self):
        self.assertTrue(self.send()[0])
        self.assertFalse(self.send()[0])
        self.client.send_message.assert_called_once()

    def test_migration_guard_required(self):
        with self.sessions() as session:
            session.execute(text("DROP TRIGGER max_crew_busy_update"))
            session.commit()
        self.assertFalse(self.send()[0])
        self.client.send_message.assert_not_called()

    def test_no_assignment(self):
        self.change(Order, self.order_id, crew_id=None)
        self.assertFalse(self.send()[0])
        self.client.send_message.assert_not_called()

    def test_no_registration(self):
        self.change(Crew, self.crew_id, max_user_id=None)
        self.assertFalse(self.send()[0])
        self.client.send_message.assert_not_called()

    def test_closed_order(self):
        self.change(Order, self.order_id, status="Выполнена")
        self.assertFalse(self.send()[0])
        self.client.send_message.assert_not_called()

    def test_timeout_blocks_retry(self):
        self.client.send_message.side_effect = requests.Timeout()
        self.assertFalse(self.send()[0])
        self.assertEqual(self.order().max_send_state, "unknown")
        self.assertFalse(self.send()[0])
        self.client.send_message.assert_called_once()

    def test_rejected_then_manual_retry(self):
        response = requests.Response()
        response.status_code = 403
        self.client.send_message.side_effect = requests.HTTPError(response=response)
        self.assertFalse(self.send()[0])
        self.assertEqual(self.order().max_send_state, "failed")
        self.client.send_message.side_effect = None
        self.assertTrue(self.send()[0])
        self.assertEqual(self.client.send_message.call_count, 2)

    def test_500_unknown(self):
        response = requests.Response()
        response.status_code = 500
        self.client.send_message.side_effect = requests.HTTPError(response=response)
        self.assertFalse(self.send()[0])
        self.assertEqual(self.order().max_send_state, "unknown")

    def test_unexpected_response(self):
        self.client.send_message.return_value = {"success": False}
        self.assertFalse(self.send()[0])
        self.assertEqual(self.order().max_send_state, "unknown")

    def test_wrong_recipient(self):
        self.client.send_message.return_value["message"]["recipient"]["user_id"] = 99
        self.assertFalse(self.send()[0])
        self.assertEqual(self.order().max_send_state, "unknown")

    def test_snapshot_changed(self):
        snapshot = service.max_order_snapshot(self.order(), 123456789012)
        self.change(Order, self.order_id, address="Другой адрес")
        self.assertFalse(self.send(expected_snapshot=snapshot)[0])
        self.client.send_message.assert_not_called()

    def test_stale_after_edit(self):
        self.assertTrue(self.send()[0])
        self.change(Order, self.order_id, description="Уточнение")
        self.assertEqual(service.max_order_status(self.order(), 123456789012), "Отправлена ранее*")
        self.assertFalse(self.send()[0])

    def test_guard_during_send(self):
        result = self.client.send_message.return_value
        def in_flight(*args, **kwargs):
            self.assertEqual(self.order().max_send_state, "sending")
            second_client = Mock()
            self.assertFalse(service.send_order_to_max(self.order_id, client=second_client)[0])
            second_client.send_message.assert_not_called()
            with self.assertRaises(IntegrityError):
                self.change(Crew, self.crew_id, max_user_id=None)
            with self.assertRaises(IntegrityError):
                self.change(Order, self.order_id, description="Изменение")
            self.assertFalse(service.delete_order(self.order_id))
            return result
        self.client.send_message.side_effect = in_flight
        self.assertTrue(self.send()[0])
        self.assertEqual(self.order().max_send_state, "sent")

    def test_failed_result_write_blocks_retry(self):
        with patch.object(service, "_finish_max_send", side_effect=RuntimeError()):
            self.assertFalse(self.send()[0])
        self.assertEqual(self.order().max_send_state, "sending")
        self.assertFalse(self.send()[0])
        self.client.send_message.assert_called_once()
        migrate(self.path, recover_id=self.order_id)
        self.assertEqual(self.order().max_send_state, "unknown")
        self.assertFalse(self.send()[0])


class MigrationTests(unittest.TestCase):
    def test_existing_rows_preserved_and_repeatable(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "old.db"
            with closing(sqlite3.connect(path)) as conn, conn:
                conn.execute("CREATE TABLE crews (id INTEGER PRIMARY KEY, phone TEXT, max_user_id BIGINT)")
                conn.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, crew_id INTEGER, status TEXT, address TEXT, description TEXT, priority TEXT)")
                conn.execute("INSERT INTO crews VALUES (1, 'phone', 55)")
                conn.execute("INSERT INTO orders VALUES (7, 1, 'Новая', 'address', 'description', 'priority')")
            backup = migrate(path)
            migrate(path)
            with closing(sqlite3.connect(path)) as conn:
                self.assertEqual(conn.execute("SELECT id, address, max_send_state FROM orders").fetchall(), [(7, 'address', None)])
                self.assertEqual(conn.execute("SELECT max_user_id FROM crews").fetchone()[0], 55)
                self.assertEqual(conn.execute("SELECT count(*) FROM sqlite_master WHERE type='trigger' AND name LIKE 'max_%'").fetchone()[0], 4)
            with closing(sqlite3.connect(backup)) as conn:
                self.assertNotIn("max_send_state", [r[1] for r in conn.execute("PRAGMA table_info(orders)")])


if __name__ == "__main__":
    unittest.main(verbosity=2)
