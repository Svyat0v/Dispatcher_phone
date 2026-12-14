from unittest.mock import Mock

from app.integrations.max_bot.handlers import MaxHandler


client = Mock()
handler = MaxHandler(client)

update = {
    "update_type": "bot_started",
    "user": {
        "user_id": 123456789
    }
}

handler.handle_update(update)

client.send_message.assert_called_once()

print("Тест успешно пройден!")