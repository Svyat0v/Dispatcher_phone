import copy
import hashlib
import hmac
import unittest
from unittest.mock import Mock

from app.integrations.max_bot.handlers import MaxHandler

TOKEN = "test-token-not-real"
USER_ID = 123456789
PHONE = "79001234567"


def make_update():
    vcf = f"BEGIN:VCARD\r\nVERSION:3.0\r\nTEL;TYPE=cell:{PHONE}\r\nFN:Test User\r\nEND:VCARD\r\n"
    signature = hmac.new(TOKEN.encode(), vcf.encode(), hashlib.sha256).hexdigest()
    return {
        "update_type": "message_created",
        "message": {
            "sender": {"user_id": USER_ID, "is_bot": False},
            "recipient": {"chat_type": "dialog"},
            "body": {"attachments": [{"type": "contact", "payload": {
                "vcf_info": vcf, "hash": signature, "max_info": {"user_id": USER_ID}
            }}]}
        }
    }


def payload(update):
    return update["message"]["body"]["attachments"][0]["payload"]


class TestMaxContact(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.binder = Mock(return_value="linked")
        self.handler = MaxHandler(self.client, token=TOKEN, bind_user=self.binder)
        self.update = make_update()

    def test_valid_contact(self):
        self.handler.handle_update(self.update)
        self.binder.assert_called_once_with(PHONE, USER_ID)
        self.client.send_message.assert_called_once_with(USER_ID, "Регистрация успешно завершена!")

    def test_already_linked(self):
        self.binder.return_value = "already_linked"
        self.handler.handle_update(self.update)
        self.client.send_message.assert_called_once_with(USER_ID, "Вы уже зарегистрированы.")

    def test_start(self):
        self.handler.handle_update({"update_type": "bot_started", "user": {"user_id": USER_ID}})
        self.binder.assert_not_called()
        self.assertEqual(self.client.send_message.call_args.kwargs["attachments"][0]["payload"]["buttons"][0][0]["type"], "request_contact")

    def test_changed_phone(self):
        data = payload(self.update)
        data["vcf_info"] = data["vcf_info"].replace(PHONE, "79001234568")
        self.handler.handle_update(self.update)
        self.binder.assert_not_called()

    def test_missing_hash(self):
        payload(self.update).pop("hash")
        self.handler.handle_update(self.update)
        self.binder.assert_not_called()

    def test_wrong_hash(self):
        payload(self.update)["hash"] = "0" * 64
        self.handler.handle_update(self.update)
        self.binder.assert_not_called()

    def test_another_account(self):
        self.update["message"]["sender"]["user_id"] += 1
        self.handler.handle_update(self.update)
        self.binder.assert_not_called()

    def test_missing_owner(self):
        payload(self.update).pop("max_info")
        self.handler.handle_update(self.update)
        self.binder.assert_not_called()

    def test_forwarded_contact(self):
        self.update["message"]["link"] = {"type": "forward"}
        self.handler.handle_update(self.update)
        self.binder.assert_not_called()

    def test_group_chat(self):
        self.update["message"]["recipient"]["chat_type"] = "chat"
        self.handler.handle_update(self.update)
        self.binder.assert_not_called()
        self.client.send_message.assert_not_called()

    def test_multiple_contacts(self):
        attachments = self.update["message"]["body"]["attachments"]
        attachments.append(copy.deepcopy(attachments[0]))
        self.handler.handle_update(self.update)
        self.binder.assert_not_called()

    def test_plain_text_phone(self):
        self.update["message"]["body"] = {"text": PHONE}
        self.handler.handle_update(self.update)
        self.binder.assert_not_called()

    def test_no_token(self):
        self.handler.token = ""
        self.handler.handle_update(self.update)
        self.binder.assert_not_called()

    def test_unregistered_phone(self):
        self.binder.return_value = "not_found"
        self.handler.handle_update(self.update)
        self.client.send_message.assert_called_once_with(USER_ID, "Регистрация недоступна. Обратитесь к диспетчеру.")


if __name__ == "__main__":
    unittest.main()
