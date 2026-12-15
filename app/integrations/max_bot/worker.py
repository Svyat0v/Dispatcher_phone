import logging
from threading import Event

import requests
from PySide6.QtCore import QThread, Signal
from app.integrations.max_bot.bot import run_polling
from app.integrations.max_bot.client import MaxClient
from app.integrations.max_bot.config import read_marker, save_marker
from app.integrations.max_bot.handlers import MaxHandler
from app.integrations.max_bot.poll_lock import acquire_poll_lock

logger = logging.getLogger(__name__)


def error_message(error):
    if isinstance(error, requests.exceptions.SSLError):
        return 'Ошибка SSL. Проверьте сертификат Минцифры.'
    if isinstance(error, requests.HTTPError):
        code = error.response.status_code if error.response is not None else None
        if code in (401, 403):
            return 'MAX не принял токен.'
        return f'Ошибка MAX: HTTP {code}.'
    if isinstance(error, (requests.ConnectionError, requests.Timeout)):
        return 'Нет соединения с MAX.'
    if isinstance(error, OSError):
        return 'Проверьте сертификат и доступ к файлам настроек.'
    return 'Ошибка настройки или ответа MAX.'


def checked_bot(client):
    info = client.get_me()
    if (not isinstance(info, dict) or type(info.get('user_id')) is not int
            or not 0 < info['user_id'] <= 2**63 - 1):
        raise ValueError('Некорректный ответ MAX')
    return info


class MaxWorker(QThread):
    status = Signal(str)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.stop_event = Event()

    def stop(self):
        self.stop_event.set()

    def run(self):
        lock = None
        try:
            self.status.emit('подключение…')
            client = MaxClient(self.settings.token)
            # Retry a temporary startup network failure without blocking GUI.
            delay = 2
            while not self.stop_event.is_set():
                try:
                    info = checked_bot(client)
                    break
                except requests.exceptions.SSLError:
                    raise
                except (requests.ConnectionError, requests.Timeout):
                    self.status.emit(f'нет связи, повтор через {delay} с')
                except requests.HTTPError as error:
                    code = error.response.status_code if error.response is not None else None
                    if code != 429 and not (code is not None and 500 <= code < 600):
                        raise
                    self.status.emit(f'HTTP {code}, повтор через {delay} с')
                if self.stop_event.wait(delay):
                    return
                delay = min(delay * 2, 60)
            else:
                return
            if self.stop_event.is_set():
                return
            bot_id = info['user_id']
            if self.settings.bot_id is not None and self.settings.bot_id != bot_id:
                raise ValueError('Неверный ID бота')
            lock = acquire_poll_lock(bot_id)
            if lock is None:
                self.status.emit('уже запущен в другом процессе')
                return
            marker = read_marker(bot_id)
            self.status.emit('работает')
            run_polling(client, MaxHandler(client, token=client.token),
                        stop_event=self.stop_event, status=self.status.emit,
                        marker=marker, checkpoint=lambda value: save_marker(bot_id, value))
        except Exception as error:
            logger.warning('MAX worker: %s', type(error).__name__)
            self.status.emit(error_message(error))
        finally:
            if lock is not None:
                lock.unlock()
            if self.stop_event.is_set():
                self.status.emit('остановлен')


class MaxCheckWorker(QThread):
    result = Signal(object, str)

    def __init__(self, token, parent=None):
        super().__init__(parent)
        self.token = token

    def run(self):
        try:
            self.result.emit(checked_bot(MaxClient(self.token)), '')
        except Exception as error:
            self.result.emit(None, error_message(error))
