import json
from dataclasses import asdict, dataclass
from pathlib import Path
import tempfile

from app.database.connection import BASE_DIR

SETTINGS_PATH = BASE_DIR / "settings.json"


@dataclass(frozen=True)
class ConnectionSettings:
    ami_host: str = "127.0.0.1"
    ami_port: int = 5038
    ami_username: str = "dispatcher"
    ssh_host: str = "192.168.52.127"
    ssh_port: int = 22
    ssh_username: str = "admin"

    def __post_init__(self):
        for name in ("ami_host", "ami_username", "ssh_host", "ssh_username"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value):
                raise ValueError(f"Некорректное поле: {name}")
        for name in ("ami_port", "ssh_port"):
            value = getattr(self, name)
            if type(value) is not int or not 1 <= value <= 65535:
                raise ValueError(f"Некорректный порт: {name}")


def load_settings(path=None):
    path = Path(path) if path is not None else SETTINGS_PATH
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return ConnectionSettings()
    if not isinstance(data, dict):
        raise ValueError("Настройки должны содержать JSON-объект")
    defaults = asdict(ConnectionSettings())
    defaults.update({key: data[key] for key in defaults if key in data})
    return ConnectionSettings(**defaults)


def save_settings(settings, path=None):
    if not isinstance(settings, ConnectionSettings):
        raise TypeError("Ожидается ConnectionSettings")
    path = Path(path) if path is not None else SETTINGS_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
            temp = Path(file.name)
            json.dump(asdict(settings), file, ensure_ascii=False, indent=4)
            file.write("\n")
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
