import unittest
from unittest.mock import Mock, call, patch

import requests

from app.integrations.max_bot.bot import process_batch, run_polling


def http_error(status):
    response = requests.Response()
    response.status_code = status
    return requests.HTTPError(response=response)


class TestMaxBot(unittest.TestCase):
    def test_batch(self):
        handler = Mock()
        updates = [{"update_type": "bot_started"}, {"update_type": "message_created"}]
        self.assertEqual(process_batch({"updates": updates, "marker": 42}, handler), 42)
        self.assertEqual(handler.handle_update.call_args_list, [call(u) for u in updates])

    def test_empty_batch(self):
        handler = Mock()
        self.assertEqual(process_batch({"updates": [], "marker": 7}, handler), 7)
        handler.handle_update.assert_not_called()

    def test_invalid_batch(self):
        handler = Mock()
        for data in ({"updates": []}, {"updates": [None], "marker": 7}, {"updates": [], "marker": True}):
            with self.assertRaises(ValueError):
                process_batch(data, handler)
        handler.handle_update.assert_not_called()

    @patch("app.integrations.max_bot.bot.time.sleep")
    def test_network_retry_and_marker(self, sleep):
        client, handler = Mock(), Mock()
        client.get_updates.side_effect = [
            {"updates": [{"update_type": "bot_started"}], "marker": 42},
            requests.Timeout(),
            {"updates": [], "marker": 43},
            KeyboardInterrupt(),
        ]
        with self.assertRaises(KeyboardInterrupt):
            run_polling(client, handler)
        self.assertEqual(client.get_updates.call_args_list, [call(marker=None), call(marker=42), call(marker=42), call(marker=43)])
        sleep.assert_any_call(2)

    def test_unauthorized_stops(self):
        client = Mock()
        client.get_updates.side_effect = http_error(401)
        self.assertEqual(run_polling(client, Mock()), 1)
        client.get_updates.assert_called_once()

    def test_handler_failure_stops_without_ack(self):
        client, handler = Mock(), Mock()
        client.get_updates.return_value = {"updates": [{}], "marker": 9}
        handler.handle_update.side_effect = RuntimeError()
        self.assertEqual(run_polling(client, handler), 1)
        client.get_updates.assert_called_once_with(marker=None)

    def test_tls_failure_stops(self):
        client = Mock()
        client.get_updates.side_effect = requests.exceptions.SSLError()
        self.assertEqual(run_polling(client, Mock()), 1)
        client.get_updates.assert_called_once()


if __name__ == "__main__":
    unittest.main()
