import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

import requests
from app.database.max_schema import ensure_max_schema, COLUMNS
from app.integrations.max_bot import config
from app.integrations.max_bot.bot import run_polling
from app.integrations.max_bot.client import MaxClient


@unittest.skipUnless(os.name == 'nt', 'DPAPI доступен только на Windows')
class RealDpapiTests(unittest.TestCase):
    def test_roundtrip(self):
        from app.integrations.max_bot.secret_store import protect, unprotect
        value = b'test-token-not-real'
        encrypted = protect(value)
        self.assertNotEqual(encrypted, value)
        self.assertEqual(unprotect(encrypted), value)


class SettingsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name)
        for name, value in [('SETTINGS_DIR', path), ('SETTINGS_PATH', path / 'max_settings.json'),
                            ('BASE_DIR', path), ('FROZEN', False)]:
            patcher = patch.object(config, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        env = patch.dict('os.environ', {}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(config.active_settings.cache_clear)
        config.active_settings.cache_clear()
        # DPAPI is Windows-only: mock encryption/decryption for storage tests.
        for name, function in [('protect', lambda b: b'cipher:' + b[::-1]),
                               ('unprotect', lambda b: b[7:][::-1])]:
            patcher = patch.object(config, name, side_effect=function)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_missing(self):
        self.assertEqual(config.load_settings().token, '')

    def test_legacy_env(self):
        (config.BASE_DIR / '.env').write_text('MAX_BOT_TOKEN=legacy-token\n')
        self.assertEqual(config.load_settings().token, 'legacy-token')

    def test_installed_no_env(self):
        (config.BASE_DIR / '.env').write_text('MAX_BOT_TOKEN=legacy-token\n')
        with patch.object(config, 'FROZEN', True):
            self.assertEqual(config.load_settings().token, '')

    def test_save_reload(self):
        config.save_settings('my-test-token', True, 123)
        self.assertNotIn('my-test-token', config.SETTINGS_PATH.read_text())
        self.assertNotIn('my-test-token', repr(config.load_settings()))
        self.assertEqual(config.load_settings(), config.MaxSettings('my-test-token', True, 123))

    def test_storage_overrides_env(self):
        (config.BASE_DIR / '.env').write_text('MAX_BOT_TOKEN=legacy-token\n')
        config.save_settings('new-token', False, 123)
        self.assertFalse(config.load_settings().auto_start)
        self.assertEqual(config.load_settings().token, 'new-token')

    def test_wrong_bot(self):
        config.save_settings('old-token', True, 123)
        with self.assertRaises(ValueError):
            config.save_settings('new-token', True, 456)
        self.assertEqual(config.load_settings().token, 'old-token')

    def test_corrupt_no_fallback(self):
        (config.BASE_DIR / '.env').write_text('MAX_BOT_TOKEN=legacy-token\n')
        config.SETTINGS_PATH.write_text('{}')
        with self.assertRaises(ValueError):
            config.load_settings()

    def test_failed_encryption_preserves_file(self):
        config.save_settings('old-token', True, 123)
        with patch.object(config, 'protect', side_effect=OSError):
            with self.assertRaises(OSError):
                config.save_settings('new-token', False, 123)
        self.assertEqual(config.load_settings().token, 'old-token')

    def test_restart_consistency(self):
        config.save_settings('old-token', True, 123)
        self.assertEqual(MaxClient().token, 'old-token')
        config.save_settings('new-token', True, 123)
        self.assertEqual(MaxClient().token, 'old-token')
        self.assertEqual(MaxClient('new-token').token, 'new-token')
        config.active_settings.cache_clear()
        self.assertEqual(MaxClient().token, 'new-token')

    def test_invalid_token(self):
        for token in ('', 'bad\nvalue', 'a b', 'токен'):
            with self.assertRaises(ValueError):
                config.save_settings(token, True, 123)

    def test_marker(self):
        self.assertIsNone(config.read_marker(123))
        config.save_marker(123, 123456789012)
        self.assertEqual(config.read_marker(123), 123456789012)
        self.assertIsNone(config.read_marker(456))
        with self.assertRaises(ValueError):
            config.save_marker(123, True)


class PollingTests(unittest.TestCase):
    def test_stop_before_poll(self):
        stop = Event()
        stop.set()
        client = Mock()
        self.assertEqual(run_polling(client, Mock(), stop_event=stop), 0)
        client.get_updates.assert_not_called()

    def test_checkpoint_after_batch(self):
        stop = Event()
        client, handler = Mock(), Mock()
        client.get_updates.return_value = {'updates': [{'x': 1}], 'marker': 42}
        checkpoint = Mock(side_effect=lambda _: stop.set())
        self.assertEqual(run_polling(client, handler, stop_event=stop, marker=19, checkpoint=checkpoint), 0)
        client.get_updates.assert_called_once_with(marker=19, timeout=10, limit=20)
        handler.handle_update.assert_called_once_with({'x': 1})
        checkpoint.assert_called_once_with(42)

    def test_partial_batch_not_acknowledged(self):
        stop = Event()
        client, handler, checkpoint = Mock(), Mock(), Mock()
        client.get_updates.return_value = {'updates': [{}, {}], 'marker': 42}
        handler.handle_update.side_effect = lambda _: stop.set()
        self.assertEqual(run_polling(client, handler, stop_event=stop, checkpoint=checkpoint), 0)
        handler.handle_update.assert_called_once()
        checkpoint.assert_not_called()

    def test_stop_on_network_backoff(self):
        stop = Event()
        client = Mock()
        client.get_updates.side_effect = requests.Timeout()
        notify = Mock(side_effect=lambda _: stop.set())
        self.assertEqual(run_polling(client, Mock(), stop_event=stop, status=notify), 0)
        client.get_updates.assert_called_once()

    def test_bad_checkpoint_stops(self):
        client = Mock()
        client.get_updates.return_value = {'updates': [], 'marker': 42}
        self.assertEqual(run_polling(client, Mock(), stop_event=Event(),
                                     checkpoint=Mock(side_effect=OSError)), 1)


class SchemaTests(unittest.TestCase):
    def test_old_db_migrates_once(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / 'dispatcher.db'
            with closing(sqlite3.connect(db)) as conn:
                conn.executescript('''CREATE TABLE crews(id INTEGER PRIMARY KEY, phone TEXT);
                    CREATE TABLE orders(id INTEGER PRIMARY KEY, crew_id INTEGER, status TEXT, address TEXT, description TEXT, priority TEXT);
                    INSERT INTO crews VALUES (1, '123');
                    INSERT INTO orders VALUES (1, 1, 'Новая', 'A', 'B', 'Обычная');''')
                conn.commit()
            backup = ensure_max_schema(db)
            self.assertTrue(backup.is_file())
            with closing(sqlite3.connect(backup)) as conn:
                self.assertNotIn('max_user_id', {r[1] for r in conn.execute('PRAGMA table_info(crews)')})
            with closing(sqlite3.connect(db)) as conn:
                self.assertEqual(conn.execute('SELECT address FROM orders').fetchone()[0], 'A')
                self.assertTrue(set(COLUMNS) <= {r[1] for r in conn.execute('PRAGMA table_info(orders)')})
                conn.execute('UPDATE crews SET max_user_id=123 WHERE id=1')
                with self.assertRaises(sqlite3.IntegrityError):
                    conn.execute('INSERT INTO crews(id, max_user_id) VALUES (2,123)')
                conn.execute("UPDATE orders SET max_send_state='sending' WHERE id=1")
                with self.assertRaises(sqlite3.IntegrityError):
                    conn.execute('UPDATE crews SET max_user_id=456 WHERE id=1')
                conn.rollback()
            self.assertIsNone(ensure_max_schema(db))


if __name__ == '__main__':
    unittest.main()
