import requests

from app.integrations.max_bot.config import (
    MAX_BOT_TOKEN,
    MAX_API_URL
)


class MaxClient:

    def __init__(self):
        if not MAX_BOT_TOKEN:
            raise ValueError("Токен MAX не указан")

        self.base_url = MAX_API_URL

        self.headers = {
            "Authorization": MAX_BOT_TOKEN,
            "Content-Type": "application/json"
        }

    def get_me(self):
        response = requests.get(
            f"{self.base_url}/me",
            headers=self.headers,
            timeout=10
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
            timeout=10
        )

        response.raise_for_status()

        return response.json()

    def get_updates(self, marker=None):
        params = {
            "timeout": 30,
            "limit": 100
        }

        if marker is not None:
            params["marker"] = marker

        response = requests.get(
            f"{self.base_url}/updates",
            headers=self.headers,
            params=params,
            timeout=40
        )

        response.raise_for_status()

        return response.json()