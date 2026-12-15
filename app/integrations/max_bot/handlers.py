import logging
import re

from app.integrations.max_bot.contact_security import verified_phone

logger = logging.getLogger(__name__)


class MaxHandler:
    def __init__(self, client, token=None, bind_user=None):
        self.client = client
        self.token = token
        self.bind_user = bind_user

    def handle_update(self, update):
        update_type = update.get("update_type")
        if update_type == "bot_started":
            self.handle_start(update)
        elif update_type == "message_created":
            self.handle_message(update)
        elif update_type == "message_callback":
            self.handle_callback(update)

    def handle_start(self, update):
        user = update.get("user") or {}
        user_id = user.get("user_id")
        if type(user_id) is not int or user_id <= 0 or user.get("is_bot"):
            return
        self.client.send_message(
            user_id,
            "Добро пожаловать!\nДля регистрации поделитесь номером телефона.",
            attachments=[{
                "type": "inline_keyboard",
                "payload": {"buttons": [[{
                    "type": "request_contact",
                    "text": "Поделиться номером телефона"
                }]]}
            }]
        )

    def handle_message(self, update):
        message = update.get("message") or {}
        sender = message.get("sender") or {}
        recipient = message.get("recipient") or {}
        user_id = sender.get("user_id")
        if type(user_id) is not int or not 0 < user_id <= 2**63 - 1 or sender.get("is_bot"):
            return
        if recipient.get("chat_type") != "dialog":
            return

        body = message.get("body") or {}
        contacts = [a for a in (body.get("attachments") or [])
                    if isinstance(a, dict) and a.get("type") == "contact"]
        if not contacts:
            if body.get("text") == "/start":
                self.handle_start({"user": sender})
            return

        phone = None
        if len(contacts) == 1 and not message.get("link"):
            token = self.token
            if token is None:
                from app.integrations.max_bot.config import active_settings
                token = active_settings().token
            phone = verified_phone(contacts[0].get("payload"), user_id, token)

        if phone is None:
            self.client.send_message(
                user_id, "Не удалось подтвердить номер. Используйте кнопку регистрации."
            )
            return

        binder = self.bind_user
        if binder is None:
            from app.services.crew_service import bind_max_user
            binder = bind_max_user
        result = binder(phone, user_id)
        responses = {
            "linked": "Регистрация успешно завершена!",
            "already_linked": "Вы уже зарегистрированы.",
            "error": "Временная ошибка. Попробуйте позже."
        }
        self.client.send_message(
            user_id,
            responses.get(result, "Регистрация недоступна. Обратитесь к диспетчеру.")
        )


    def handle_callback(self, update):
        callback = update.get("callback")
        if not isinstance(callback, dict):
            return
        callback_id = callback.get("callback_id")
        if not isinstance(callback_id, str) or not callback_id.strip():
            return
        user = callback.get("user")
        payload = callback.get("payload")
        if not isinstance(user, dict) or not isinstance(payload, str):
            return
        user_id = user.get("user_id")
        match = re.fullmatch(r"order:([1-9][0-9]{0,18}):(accept|start|finish)", payload)
        if (match is None or type(user_id) is not int or not 0 < user_id <= 2**63 - 1
                or user.get("is_bot")):
            return
        message = update.get("message")
        if not isinstance(message, dict):
            return
        body, recipient = message.get("body"), message.get("recipient")
        if not isinstance(body, dict) or not isinstance(recipient, dict):
            return
        mid = body.get("mid")
        if (recipient.get("chat_type") != "dialog" or
                recipient.get("user_id") not in (None, user_id) or
                not isinstance(mid, str) or not mid):
            return

        from app.services.order_service import apply_max_order_action
        result, card = apply_max_order_action(int(match[1]), user_id, mid, match[2])
        try:
            if card is not None:
                self.client.answer_callback(callback_id, message=card)
            else:
                # No edit of an unauthorized or obsolete message.
                self.client.answer_callback(callback_id)
        except Exception as error:
            # A committed transition must not be repeated or rolled back on HTTP failure.
            logger.warning("MAX не подтвердил ответ на кнопку (%s)", type(error).__name__)
        if result in ("denied", "error"):
            try:
                self.client.send_message(user_id, "Действие недоступно. Проверьте актуальность заявки у диспетчера.")
            except Exception as error:
                logger.warning("Не удалось сообщить об отказе MAX (%s)", type(error).__name__)
