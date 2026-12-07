"""One-time index for the separate map DB; no downloads or main DB changes."""
from pathlib import Path
import sqlite3

path = Path(__file__).resolve().parents[1] / 'map_data' / 'offline_map.sqlite'
if not path.is_file():
    raise SystemExit('Карта не найдена: ' + str(path))
with sqlite3.connect(path) as db:
    print('Оптимизация локальной карты...', flush=True)
    db.execute('CREATE INDEX IF NOT EXISTS feature_zoom_idx ON features(minzoom,id)')
    db.commit()
print('Готово. Запустите приложение.')
