import logging
import time

import requests

logger = logging.getLogger(__name__)


def process_batch(data, handler):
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
        handler.handle_update(update)
    return marker


def run_polling(client, handler):
    marker = None
    delay = 2
    while True:
        try:
            data = client.get_updates(marker=marker)
        except requests.exceptions.SSLError:
            logger.error("Ошибка TLS. Проверьте доверенные сертификаты.")
            return 1
        except requests.HTTPError as error:
            status = error.response.status_code if error.response is not None else None
            if status != 429 and not (status is not None and 500 <= status < 600):
                logger.error("MAX API: HTTP %s. Опрос остановлен.", status)
                return 1
            logger.warning("MAX API: HTTP %s. Повтор через %s с.", status, delay)
        except (requests.ConnectionError, requests.Timeout):
            logger.warning("Ошибка сети. Повтор через %s с.", delay)
        except requests.RequestException as error:
            logger.error("Ошибка API (%s). Опрос остановлен.", type(error).__name__)
            return 1
        else:
            # Do not silently acknowledge a batch if a handler fails.
            # A failed send may already have reached MAX; avoid blind POST retries.
            try:
                marker = process_batch(data, handler)
            except Exception as error:
                logger.error("Ошибка обработки (%s). Опрос остановлен.", type(error).__name__)
                return 1
            delay = 2
            if not data["updates"]:
                time.sleep(0.2)
            continue
        time.sleep(delay)
        delay = min(delay * 2, 60)


def main():
    from app.integrations.max_bot.client import MaxClient
    from app.integrations.max_bot.handlers import MaxHandler

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        client = MaxClient()
        client.get_me()
        logger.info("Авторизация MAX успешна. Long Polling запущен.")
        return run_polling(client, MaxHandler(client))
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
    except ValueError:
        logger.error("Проверьте токен MAX и конфигурацию подключения.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
