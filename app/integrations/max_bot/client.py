import requests

from app.integrations.max_bot.config import (
    active_settings, valid_token,
    MAX_API_URL,
    MAX_CA_BUNDLE
)


class MaxClient:

    def __init__(self, token=None):
        self.ca_bundle = str(MAX_CA_BUNDLE)

        token = active_settings().token if token is None else token.strip()
        if not valid_token(token):
            raise ValueError("Токен MAX не указан")

        self.token = token
        self.base_url = MAX_API_URL

        self.headers = {
            "Authorization": token,
            "Content-Type": "application/json"
        }

    def get_me(self):
        response = requests.get(
            f"{self.base_url}/me",
            headers=self.headers,
            timeout=10,
            verify=self.ca_bundle,
        )

        response.raise_for_status()

        return response.json()

    def send_message(self, user_id, text, attachments=None):
        data = {"text": text}

        if attachments is not None:
            data["attachments"] = attachments

        response = requests.post(
            f"{self.base_url}/messages",
            headers=self.headers,
            params={"user_id": user_id},
            json=data,
            timeout=10,
            verify=self.ca_bundle,
        )

        response.raise_for_status()

        return response.json()

    def get_updates(self, marker=None, timeout=30, limit=100):
        params = {
            "timeout": timeout,
            "limit": limit
        }

        if marker is not None:
            params["marker"] = marker

        response = requests.get(
            f"{self.base_url}/updates",
            headers=self.headers,
            params=params,
            timeout=(5, timeout + 10),
            verify=self.ca_bundle,
        )

        response.raise_for_status()

        return response.json()
    def answer_callback(self, callback_id, message=None):
        data = {} if message is None else {"message": message}
        response = requests.post(
            f"{self.base_url}/answers",
            headers=self.headers,
            params={"callback_id": callback_id},
            json=data,
            timeout=10,
            verify=self.ca_bundle,
        )
        response.raise_for_status()
        result = response.json()
        if not isinstance(result, dict) or result.get("success") is not True:
            raise RuntimeError("MAX не подтвердил ответ на кнопку")
        return result

    def edit_message(self, message_id, text, attachments):
        response = requests.put(
            f"{self.base_url}/messages",
            headers=self.headers,
            params={"message_id": message_id},
            json={"text": text, "attachments": attachments, "notify": False},
            timeout=10,
            verify=self.ca_bundle,
        )
        response.raise_for_status()
        result = response.json()
        if not isinstance(result, dict) or result.get("success") is not True:
            raise RuntimeError("MAX не подтвердил изменение сообщения")
        return result
