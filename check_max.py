import requests

from app.integrations.max_bot.client import MaxClient


def main():
    try:
        client = MaxClient()
        bot = client.get_me()

        print("Подключение успешно!")
        print("ID:", bot["user_id"])
        print("Название:", bot["first_name"])
        print("Username:", bot.get("username"))

    except ValueError as error:
        print(error)

    except requests.RequestException as error:
        print("Ошибка подключения:", error)


if __name__ == "__main__":
    main()