import logging
import time

import requests

logger = logging.getLogger(__name__)


def process_batch(data, handler, stop_event=None):
    """Process a batch before advancing the MAX marker."""
    if not isinstance(data, dict):
        raise ValueError("Некорректный ответ MAX")
    updates = data.get("updates")
    marker = data.get("marker")
    if (not isinstance(updates, list) or "marker" not in data
            or (marker is not None and type(marker) is not int)
            or any(not isinstance(update, dict) for update in updates)):
        raise ValueError("Некорректный пакет событий MAX")
    for update in updates:
        if stop_event is not None and stop_event.is_set():
            raise InterruptedError
        handler.handle_update(update)
    return marker


def run_polling(client, handler, *, stop_event=None, status=None, marker=None, checkpoint=None):
    notify = status or (lambda _message: None)

    def pause(seconds):
        if stop_event is None:
            time.sleep(seconds)
        else:
            stop_event.wait(seconds)
    delay = 2
    while stop_event is None or not stop_event.is_set():
        try:
            if stop_event is None:
                data = client.get_updates(marker=marker)
            else:
                data = client.get_updates(marker=marker, timeout=10, limit=20)
        except requests.exceptions.SSLError:
            logger.error("Ошибка TLS. Проверьте доверенные сертификаты.")
            notify("ошибка сертификата")
            return 1
        except requests.HTTPError as error:
            status = error.response.status_code if error.response is not None else None
            if status != 429 and not (status is not None and 500 <= status < 600):
                logger.error("MAX API: HTTP %s. Опрос остановлен.", status)
                notify(f"ошибка API HTTP {status}")
                return 1
            logger.warning("MAX API: HTTP %s. Повтор через %s с.", status, delay)
        except (requests.ConnectionError, requests.Timeout):
            logger.warning("Ошибка сети. Повтор через %s с.", delay)
        except requests.RequestException as error:
            logger.error("Ошибка API (%s). Опрос остановлен.", type(error).__name__)
            notify("ошибка API")
            return 1
        else:
            # Do not silently acknowledge a batch if a handler fails.
            # A failed send may already have reached MAX; avoid blind POST retries.
            try:
                if stop_event is not None and stop_event.is_set():
                    return 0
                marker = process_batch(data, handler, stop_event)
                if checkpoint is not None:
                    checkpoint(marker)
            except InterruptedError:
                return 0
            except Exception as error:
                logger.error("Ошибка обработки (%s). Опрос остановлен.", type(error).__name__)
                notify("ошибка обработки событий")
                return 1
            notify("работает")
            delay = 2
            if not data["updates"]:
                pause(0.2)
            continue
        notify(f"связь потеряна, повтор через {delay} с")
        pause(delay)
        delay = min(delay * 2, 60)
    return 0


def main():
    from app.integrations.max_bot.client import MaxClient
    from app.integrations.max_bot.handlers import MaxHandler

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        client = MaxClient()
        from PySide6.QtCore import QCoreApplication
        qt_app = QCoreApplication.instance() or QCoreApplication([])
        from app.integrations.max_bot.config import read_marker, save_marker
        from app.integrations.max_bot.poll_lock import acquire_poll_lock
        bot_id = client.get_me()["user_id"]
        lock = acquire_poll_lock(bot_id)
        if lock is None:
            logger.error("Другой процесс уже получает события этого бота")
            return 1
        try:
            logger.info("Авторизация MAX успешна. Long Polling запущен.")
            return run_polling(client, MaxHandler(client, token=client.token),
                               marker=read_marker(bot_id),
                               checkpoint=lambda value: save_marker(bot_id, value))
        finally:
            lock.unlock()
    except KeyboardInterrupt:
        logger.info("Бот остановлен пользователем.")
        return 0
    except requests.exceptions.SSLError:
        logger.error("Ошибка TLS. Проверьте доверенные сертификаты.")
    except requests.HTTPError as error:
        status = error.response.status_code if error.response is not None else None
        logger.error("Ошибка авторизации или API: HTTP %s", status)
    except requests.RequestException as error:
        logger.error("Ошибка подключения (%s)", type(error).__name__)
    except (ValueError, OSError, KeyError):
        logger.error("Проверьте токен MAX, сертификат и конфигурацию подключения.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
