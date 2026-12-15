import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

import requests
import test_max_orders as old_tests
from app.models.crew import Crew
from app.models.order import Order
from app.models.order_history import OrderHistory
from app.services import order_service as service
from app.integrations.max_bot.handlers import MaxHandler
from migrate_max_orders import migrate

USER = 123456789012
MID = "mid.test"


class FeedbackTests(unittest.TestCase):
    setUp = old_tests.MaxOrderTests.setUp
    order = old_tests.MaxOrderTests.order
    change = old_tests.MaxOrderTests.change
    send = old_tests.MaxOrderTests.send

    def callback(self, action, user=USER, mid=MID, order_id=None):
        return {
            "update_type": "message_callback",
            "callback": {"callback_id": "cb-1", "user": {"user_id": user},
                         "payload": f"order:{self.order_id if order_id is None else order_id}:{action}"},
            "message": {"recipient": {"chat_type": "dialog", "user_id": user},
                        "body": {"mid": mid}}
        }

    def act(self, action, **kw):
        MaxHandler(self.client).handle_update(self.callback(action, **kw))

    def next_button(self):
        card = self.client.answer_callback.call_args.kwargs['message']
        return card['attachments'][0]['payload']['buttons'][0][0]['payload']

    def history_count(self):
        with self.sessions() as session:
            return session.query(OrderHistory).filter_by(order_id=self.order_id).count()

    def test_full_lifecycle(self):
        self.assertTrue(self.send()[0])
        button = self.client.send_message.call_args.kwargs['attachments'][0]['payload']['buttons'][0][0]
        self.assertEqual(button['payload'], f'order:{self.order_id}:accept')
        self.act('accept')
        self.assertEqual(self.order().status, 'Новая')
        self.assertIsNotNone(self.order().max_accepted_at)
        self.assertEqual(service.max_order_status(self.order(), USER), 'Принята')
        self.assertTrue(self.next_button().endswith(':start'))
        self.act('start')
        self.assertEqual(self.order().status, 'В работе')
        self.assertEqual(service.max_order_status(self.order(), USER), 'В работе')
        self.assertTrue(self.next_button().endswith(':finish'))
        self.act('finish')
        self.assertEqual(self.order().status, 'Выполнена')
        self.assertEqual(self.client.answer_callback.call_args.kwargs['message']['attachments'], [])
        self.assertEqual(self.history_count(), 4)
        self.assertEqual(self.client.send_message.call_count, 1)

    def test_repeat_is_idempotent(self):
        self.assertTrue(self.send()[0])
        for action in ('accept','accept','start','start','finish','finish'):
            self.act(action)
        self.assertEqual(self.history_count(), 4)
        self.assertEqual(self.order().status, 'Выполнена')

    def test_cannot_skip_accept(self):
        self.assertTrue(self.send()[0])
        self.act('start')
        self.act('finish')
        self.assertIsNone(self.order().max_accepted_at)
        self.assertEqual(self.order().status, 'Новая')
        self.assertEqual(self.history_count(), 1)
        self.assertTrue(self.next_button().endswith(':accept'))

    def test_wrong_user(self):
        self.assertTrue(self.send()[0])
        self.act('accept', user=42)
        self.assertIsNone(self.order().max_accepted_at)
        self.assertNotIn('message', self.client.answer_callback.call_args.kwargs)

    def test_wrong_message(self):
        self.assertTrue(self.send()[0])
        self.act('accept', mid='other')
        self.assertIsNone(self.order().max_accepted_at)

    def test_unbound_account(self):
        self.assertTrue(self.send()[0])
        self.change(Crew, self.crew_id, max_user_id=None)
        self.act('accept')
        self.assertIsNone(self.order().max_accepted_at)

    def test_changed_payload(self):
        self.assertTrue(self.send()[0])
        self.change(Order, self.order_id, description='Изменено')
        self.act('accept')
        self.assertIsNone(self.order().max_accepted_at)
        self.assertEqual(service.max_order_status(self.order(), USER), 'Отправлена ранее*')

    def test_cancelled(self):
        self.assertTrue(self.send()[0])
        self.change(Order, self.order_id, status='Отменена')
        self.act('accept')
        self.assertIsNone(self.order().max_accepted_at)
        self.assertEqual(self.order().status, 'Отменена')
        self.assertEqual(self.client.answer_callback.call_args.kwargs['message']['attachments'], [])

    def test_busy_crew(self):
        self.assertTrue(self.send()[0])
        self.act('accept')
        with self.sessions() as session:
            session.add(Order(client_name='Другой', phone='1', address='A', description='B',
                              priority='Обычная', status='В работе', crew_id=self.crew_id))
            session.commit()
        self.act('start')
        self.assertEqual(self.order().status, 'Новая')
        self.assertIn('другую активную', self.client.answer_callback.call_args.kwargs['message']['text'])
        self.assertEqual(self.history_count(), 2)

    def test_failed_answer_recovers_on_repeat(self):
        self.assertTrue(self.send()[0])
        self.client.answer_callback.side_effect = requests.Timeout()
        self.act('accept')
        self.assertIsNotNone(self.order().max_accepted_at)
        self.client.answer_callback.side_effect = None
        self.act('accept')
        self.assertTrue(self.next_button().endswith(':start'))
        self.assertEqual(self.history_count(), 2)

    def test_malformed_and_group_callback(self):
        self.assertTrue(self.send()[0])
        handler = MaxHandler(self.client)
        update = self.callback('accept')
        update['message']['recipient']['chat_type'] = 'chat'
        handler.handle_update(update)
        update = self.callback('accept')
        update['message'] = None
        handler.handle_update(update)
        self.assertIsNone(self.order().max_accepted_at)
        self.client.answer_callback.assert_not_called()

    def test_existing_message_add_buttons_without_duplicate(self):
        self.assertTrue(self.send()[0])
        self.assertTrue(service.restore_max_order_buttons(self.order_id, self.client)[0])
        args = self.client.edit_message.call_args.args
        self.assertEqual(args[0], MID)
        self.assertEqual(args[2][0]['payload']['buttons'][0][0]['payload'], f'order:{self.order_id}:accept')
        self.client.send_message.assert_called_once()
        self.assertEqual(self.history_count(), 1)

    def test_refuse_restore_stale_message(self):
        self.assertTrue(self.send()[0])
        self.change(Order, self.order_id, address='Другой адрес')
        self.assertFalse(service.restore_max_order_buttons(self.order_id, self.client)[0])
        self.client.edit_message.assert_not_called()

    def test_api_edit_failure_no_duplicate(self):
        self.assertTrue(self.send()[0])
        self.client.edit_message.side_effect = requests.Timeout()
        self.assertFalse(service.restore_max_order_buttons(self.order_id, self.client)[0])
        self.client.send_message.assert_called_once()

    def test_manual_start_then_accept(self):
        self.assertTrue(self.send()[0])
        self.assertTrue(service.update_order_status(self.order_id, 'В работе'))
        self.act('accept')
        self.assertTrue(self.next_button().endswith(':finish'))
        self.assertEqual(self.order().status, 'В работе')

    def test_unknown_send_cannot_accept(self):
        self.client.send_message.side_effect = requests.Timeout()
        self.assertFalse(self.send()[0])
        result, card = service.apply_max_order_action(self.order_id, USER, MID, 'accept')
        self.assertEqual(result, 'denied')
        self.assertIsNone(card)


class FeedbackMigrationTests(unittest.TestCase):
    def test_old_sent_message_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'old.db'
            with closing(sqlite3.connect(path)) as conn, conn:
                conn.execute('CREATE TABLE crews (id INTEGER PRIMARY KEY, phone TEXT, max_user_id BIGINT)')
                conn.execute('CREATE TABLE orders (id INTEGER PRIMARY KEY, crew_id INTEGER, status TEXT, address TEXT, description TEXT, priority TEXT, max_send_state TEXT, max_message_id TEXT, max_recipient_id BIGINT, max_payload_hash TEXT, max_sent_at DATETIME)')
                conn.execute("INSERT INTO crews VALUES (1, 'phone', 55)")
                conn.execute("INSERT INTO orders VALUES (7, 1, 'Новая', 'address', 'description', 'priority', 'sent', 'mid.old', 55, 'hash', '2026-12-15 09:00:00')")
            backup = migrate(path)
            migrate(path)
            with closing(sqlite3.connect(path)) as conn:
                self.assertEqual(conn.execute('SELECT max_send_state, max_message_id, max_recipient_id, max_accepted_at FROM orders').fetchone(), ('sent', 'mid.old', 55, None))
            with closing(sqlite3.connect(backup)) as conn:
                self.assertNotIn('max_accepted_at', [r[1] for r in conn.execute('PRAGMA table_info(orders)')])


class ClientRequestTests(unittest.TestCase):
    def setUp(self):
        from app.integrations.max_bot.client import MaxClient
        # No real token, network or filesystem certificates required for this test.
        self.client = MaxClient.__new__(MaxClient)
        self.client.base_url = "https://example.invalid"
        self.client.headers = {"Authorization": "fake-token"}
        self.client.ca_bundle = "test-ca.crt"

    def test_callback_uses_tls_and_json(self):
        with patch("app.integrations.max_bot.client.requests.post") as post:
            post.return_value.json.return_value = {"success": True}
            card = {"text": "Принята", "attachments": []}
            self.client.answer_callback("cb-test", card)
            post.assert_called_once_with(
                "https://example.invalid/answers", headers=self.client.headers,
                params={"callback_id": "cb-test"}, json={"message": card},
                timeout=10, verify="test-ca.crt")

    def test_edit_uses_existing_message_id(self):
        with patch("app.integrations.max_bot.client.requests.put") as put:
            put.return_value.json.return_value = {"success": True}
            self.client.edit_message("mid.old", "Текст", [])
            put.assert_called_once_with(
                "https://example.invalid/messages", headers=self.client.headers,
                params={"message_id": "mid.old"},
                json={"text": "Текст", "attachments": [], "notify": False},
                timeout=10, verify="test-ca.crt")

    def test_http_success_with_application_error_is_failure(self):
        with patch("app.integrations.max_bot.client.requests.post") as post:
            post.return_value.json.return_value = {"success": False}
            with self.assertRaises(RuntimeError):
                self.client.answer_callback("cb-test")


if __name__ == '__main__':
    unittest.main(verbosity=2)
