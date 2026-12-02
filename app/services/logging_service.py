import logging
import sys
import traceback
from logging.handlers import RotatingFileHandler

from app.database.connection import BASE_DIR

LOG_DIR = BASE_DIR / "logs"
LOG_PATH = LOG_DIR / "dispatcher.log"


def setup_logging():
    logger = logging.getLogger("app")
    if getattr(logger, "_dispatcher_configured", False):
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
    )
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    logger.addHandler(console)
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            LOG_PATH, maxBytes=2 * 1024 * 1024, backupCount=5,
            encoding="utf-8"
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    except OSError as error:
        logger.warning("Не удалось открыть журнал (%s)", type(error).__name__)
    logger._dispatcher_configured = True
    previous_hook = sys.excepthook

    def exception_hook(exc_type, exc_value, tb):
        if issubclass(exc_type, KeyboardInterrupt):
            previous_hook(exc_type, exc_value, tb)
            return
        # No exception text or local variables: SQL and AMI may contain personal data.
        frames = traceback.extract_tb(tb)
        locations = " -> ".join(
            f"{frame.name}:{frame.lineno}" for frame in frames
        )
        logger.error("Необработанное исключение %s | %s", exc_type.__name__, locations)
        previous_hook(exc_type, exc_value, tb)

    sys.excepthook = exception_hook
    return logger
