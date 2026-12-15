import base64
import json
import os
import sys
import tempfile
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import dotenv_values
from app.integrations.max_bot.secret_store import protect, unprotect

FROZEN = bool(getattr(sys, 'frozen', False))
BASE_DIR = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parents[3]
USER_DIR = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / '.local' / 'share')))
SETTINGS_DIR = USER_DIR / ('DispatcherPhone' if FROZEN else 'DispatcherPhoneDev')
SETTINGS_PATH = SETTINGS_DIR / 'max_settings.json'
MAX_API_URL = 'https://platform-api2.max.ru'


def _certificate_path():
    candidates = [BASE_DIR / 'certs' / 'max-root.crt']
    if FROZEN:
        candidates.insert(0, SETTINGS_DIR / 'certs' / 'max-root.crt')
        if getattr(sys, '_MEIPASS', None):
            candidates.append(Path(sys._MEIPASS) / 'certs' / 'max-root.crt')
    return next((p for p in candidates if p.is_file()), candidates[0])


MAX_CA_BUNDLE = _certificate_path()


@dataclass(frozen=True)
class MaxSettings:
    token: str = field(default='', repr=False)
    auto_start: bool = True
    bot_id: int | None = None


def valid_token(token):
    return isinstance(token, str) and 0 < len(token) <= 4096 and all(33 <= ord(c) <= 126 for c in token)


def atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as f:
            name = f.name
            json.dump(data, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if name is not None and os.path.exists(name):
            os.unlink(name)


def load_settings():
    if not SETTINGS_PATH.exists():
        # Legacy fallback only for development. Never embed .env in the installer.
        if FROZEN:
            return MaxSettings()
        values = dotenv_values(BASE_DIR / '.env')
        token = (os.environ.get('MAX_BOT_TOKEN', values.get('MAX_BOT_TOKEN') or '')).strip()
        if token and not valid_token(token):
            raise ValueError('Некорректный токен MAX')
        return MaxSettings(token=token)
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding='utf-8'))
        if data['version'] != 1 or type(data['auto_start']) is not bool:
            raise ValueError()
        bot_id = data['bot_id']
        if type(bot_id) is not int or not 0 < bot_id <= 2**63 - 1:
            raise ValueError()
        token = unprotect(base64.b64decode(data['token_dpapi'], validate=True)).decode('utf-8')
        if not valid_token(token):
            raise ValueError()
        return MaxSettings(token, data['auto_start'], bot_id)
    except Exception:
        raise ValueError('Не удалось прочитать защищённые настройки MAX') from None


@lru_cache(maxsize=1)
def active_settings():
    """Immutable credentials per application run; settings changes apply on restart."""
    return load_settings()


def save_settings(token, auto_start, bot_id):
    if (not valid_token(token) or type(auto_start) is not bool or
            type(bot_id) is not int or not 0 < bot_id <= 2**63 - 1):
        raise ValueError('Некорректные настройки MAX')
    old = load_settings() if SETTINGS_PATH.exists() else None
    if old and old.bot_id != bot_id:
        raise ValueError('Нельзя заменить бота другим: старые заявки привязаны к прежнему боту')
    encoded = base64.b64encode(protect(token.encode('utf-8'))).decode('ascii')
    atomic_json(SETTINGS_PATH, {'version': 1, 'token_dpapi': encoded,
                               'auto_start': auto_start, 'bot_id': bot_id})


def marker_path(bot_id):
    return SETTINGS_DIR / f'max_marker_{bot_id}.json'


def read_marker(bot_id):
    path = marker_path(bot_id)
    if not path.exists():
        return None
    marker = json.loads(path.read_text(encoding='utf-8'))['marker']
    if marker is not None and type(marker) is not int:
        raise ValueError('Некорректный маркер MAX')
    return marker


def save_marker(bot_id, marker):
    if marker is not None and type(marker) is not int:
        raise ValueError('Некорректный маркер MAX')
    atomic_json(marker_path(bot_id), {'marker': marker})


def __getattr__(name):
    if name == 'MAX_BOT_TOKEN':
        return active_settings().token
    raise AttributeError(name)
