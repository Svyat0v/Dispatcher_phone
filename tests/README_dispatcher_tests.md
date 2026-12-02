# Проверка Dispatcher Phone

Из корня проекта в активном venv:

```bash
python -m pip install pytest
python -m pytest -q tests/test_dispatcher_core.py
```

Тесты используют временную SQLite, не подключаются к Asterisk и не скачивают записи. Не заменяйте существующие тесты. Для Excel нужен openpyxl.
