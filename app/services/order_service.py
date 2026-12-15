import logging
import hashlib
from datetime import datetime

import requests

logger = logging.getLogger(__name__)

from app.database.connection import SessionLocal
from app.models.order import Order
from app.models.crew import Crew
from app.models.call import Call
from app.models.order_history import OrderHistory
from sqlalchemy import text
from app.services.client_phone import ensure_order_client, phone_key
from app.services.order_history_service import add_order_history


def add_order(
    client_name,
    phone,
    address,
    description,
    priority,
    call_id=None
):

    session = SessionLocal()

    try:

        # Блокируем параллельную запись до поиска клиента.
        session.execute(text("BEGIN IMMEDIATE"))
        call = session.get(Call, call_id) if call_id is not None else None
        if call_id is not None and call is None:
            logger.warning("Создание заявки отклонено: звонок ID=%s не найден", call_id)
            return None

        client, client_action = ensure_order_client(
            session, client_name, phone, address, with_action=True
        )
        if (client is not None and call is not None and call.client_id is None
                and phone_key(call.phone) == phone_key(phone)):
            call.client_id = client.id

        order = Order(
            client_name=client_name,
            phone=phone,
            address=address,
            description=description,
            priority=priority,
            status="Новая",
            call_id=call_id
        )

        session.add(order)
        session.flush()
        add_order_history(session, order.id, "Создание заявки", new_value=order.status)
        order_id = order.id
        client_id = client.id if client is not None else None
        session.commit()
        logger.info("Создана заявка ID=%s", order_id)
        if client_action == "created":
            logger.info("Автоматически создан клиент ID=%s, заявка ID=%s", client_id, order_id)
        elif client_action == "updated":
            logger.info("Заполнены недостающие данные клиента ID=%s, заявка ID=%s", client_id, order_id)
        elif client_action == "existing":
            logger.info("Найден существующий клиент ID=%s, заявка ID=%s", client_id, order_id)
        elif client_action == "ambiguous":
            logger.warning("Заявка ID=%s: неоднозначный номер, клиент не привязан", order_id)
        else:
            logger.info("Заявка ID=%s: нет подходящего номера для карточки клиента", order_id)

        return order_id

    except Exception as error:

        session.rollback()
        logger.error("Ошибка создания заявки (%s)", type(error).__name__)

        return None

    finally:
        session.close()


def get_all_orders():

    session = SessionLocal()

    try:
        orders = session.query(Order).order_by(
            Order.id.desc()
        ).all()

        return orders

    finally:
        session.close()


def update_order_status(order_id, new_status):

    session = SessionLocal()

    try:
        session.execute(text("BEGIN IMMEDIATE"))

        order = session.query(Order).filter(
            Order.id == order_id
        ).first()

        if order is None:
            return False

        allowed_statuses = [
            "Новая",
            "В работе",
            "Выполнена",
            "Отменена"
        ]

        if new_status not in allowed_statuses:
            logger.warning("Изменение статуса отклонено: заявка ID=%s, недопустимый статус", order_id)
            return False

        # Запрещаем начало работы без бригады
        if new_status == "В работе" and order.crew_id is None:
            logger.warning("Изменение статуса отклонено: заявка ID=%s, исполнитель не назначен", order_id)
            return False

        # Проверяем занятость бригады
        if new_status == "В работе":

            active_order = session.query(Order).filter(
                Order.crew_id == order.crew_id,
                Order.status == "В работе",
                Order.id != order_id
            ).first()

            if active_order:
                logger.warning("Изменение статуса отклонено: заявка ID=%s, исполнитель занят", order_id)
                return False

        if order.status == new_status:
            return True

        add_order_history(session, order.id, "Изменение статуса", order.status, new_status)
        order.status = new_status

        session.commit()
        logger.info("Изменён статус заявки ID=%s: %s", order_id, new_status)
        return True

    except Exception as error:
        session.rollback()
        logger.error("Ошибка обновления заявки (%s)", type(error).__name__)
        return False

    finally:
        session.close()


def assign_crew(order_id, crew_id):

    session = SessionLocal()

    try:
        session.execute(text("BEGIN IMMEDIATE"))

        order = session.query(Order).filter(
            Order.id == order_id
        ).first()

        crew = session.query(Crew).filter(
            Crew.id == crew_id
        ).first()

        if order is None or crew is None:
            return False

        active_orders = session.query(Order).filter(
            Order.crew_id == crew_id,
            Order.status == "В работе",
            Order.id != order_id
        ).all()

        if active_orders:
            logger.warning("Назначение отклонено: заявка ID=%s, исполнитель ID=%s занят", order_id, crew_id)
            return False

        if order.crew_id == crew.id:
            return True

        old_crew = session.get(Crew, order.crew_id) if order.crew_id is not None else None
        old_name = old_crew.name if old_crew else (
            f"ID {order.crew_id}" if order.crew_id is not None else None
        )
        add_order_history(session, order.id, "Назначение исполнитель", old_name, crew.name)
        order.crew_id = crew.id

        session.commit()
        logger.info("Назначен исполнитель ID=%s, заявка ID=%s", crew_id, order_id)
        return True

    except Exception as error:
        session.rollback()
        logger.error("Ошибка назначения (%s)", type(error).__name__)
        return False

    finally:
        session.close()


def get_active_orders_by_crew(crew_id):

    session = SessionLocal()

    try:
        orders = session.query(Order).filter(
            Order.crew_id == crew_id,
            Order.status == "В работе"
        ).all()

        return orders

    finally:
        session.close()


def is_crew_available(crew_id):

    active_orders = get_active_orders_by_crew(crew_id)

    if active_orders:
        return False

    return True

def get_order_by_id(order_id):

    session = SessionLocal()

    try:
        return session.query(Order).filter(
            Order.id == order_id
        ).first()

    finally:
        session.close()

def update_order(
    order_id,
    client_name,
    phone,
    address,
    description,
    priority
):

    session = SessionLocal()

    try:
        session.execute(text("BEGIN IMMEDIATE"))

        order = session.query(Order).filter(
            Order.id == order_id
        ).first()

        if order is None:
            return False

        changes = [
            ("client_name", "Изменение заявителя", client_name),
            ("phone", "Изменение телефона", phone),
            ("address", "Изменение адреса", address),
            ("description", "Изменение описания", description),
            ("priority", "Изменение приоритета", priority),
        ]

        changed = False
        for field, action, new_value in changes:
            old_value = getattr(order, field)
            if old_value != new_value:
                add_order_history(session, order.id, action, old_value, new_value)
                setattr(order, field, new_value)
                changed = True

        session.commit()
        if changed:
            logger.info("Отредактирована заявка ID=%s", order_id)

        return True

    except Exception as error:

        session.rollback()
        logger.error("Ошибка редактирования заявки (%s)", type(error).__name__)

        return False

    finally:
        session.close()



def delete_order(order_id):
    """Удаляем только заявку и её историю; звонок и клиент остаются."""
    with SessionLocal() as session:
        try:
            session.execute(text("BEGIN IMMEDIATE"))
            order = session.get(Order, order_id)
            if order is None:
                return False
            session.query(OrderHistory).filter(OrderHistory.order_id == order_id).delete(
                synchronize_session=False
            )
            session.delete(order)
            session.commit()
            logger.info("Удалена заявка ID=%s вместе с её историей", order_id)
            return True
        except Exception as error:
            session.rollback()
            logger.error("Ошибка удаления заявки (%s)", type(error).__name__)
            return False


# --- MAX: отправка заявки (без изменения её рабочего статуса) ---

def max_order_message(order):
    # ФИО, телефон заявителя и записи звонков намеренно не передаются.
    return (
        f"Заявка №{order.id}\n"
        f"Приоритет: {order.priority or 'Обычная'}\n"
        f"Адрес: {order.address}\n"
        f"Описание: {order.description}"
    )


def max_order_snapshot(order, user_id):
    payload = f"{order.crew_id}\0{max_order_message(order)}"
    return (order.crew_id, user_id, hashlib.sha256(payload.encode("utf-8")).hexdigest())


def max_order_status(order, user_id):
    state = order.max_send_state
    if state == "sent":
        if (order.max_recipient_id != user_id or
                order.max_payload_hash != max_order_snapshot(order, user_id)[2]):
            return "Отправлена ранее*"
        if order.max_accepted_at is not None:
            return {"В работе": "В работе", "Выполнена": "Выполнена",
                    "Отменена": "Отменена"}.get(order.status, "Принята")
        return "Отправлена"
    return {
        None: "Не отправлена",
        "sending": "Отправляется",
        "failed": "Ошибка отправки",
        "unknown": "Не подтверждена",
    }.get(state, "Не подтверждена")


def _finish_max_send(order_id, state, message_id=None):
    with SessionLocal() as session:
        session.execute(text("BEGIN IMMEDIATE"))
        order = session.get(Order, order_id)
        if order is None or order.max_send_state != "sending":
            raise RuntimeError("Резервирование отправки потеряно")
        order.max_send_state = state
        order.max_message_id = message_id
        order.max_sent_at = datetime.now() if state == "sent" else None
        label = {"sent": "Отправлена", "failed": "Ошибка отправки",
                 "unknown": "Результат не подтверждён"}[state]
        add_order_history(session, order_id, "Отправка в MAX", new_value=label)
        session.commit()


def send_order_to_max(order_id, expected_snapshot=None, client=None):
    """Returns (success, safe_message). One successful submission per order.

    Reserve in SQLite before HTTP; never hold a DB write lock over the network.
    Ambiguous outcomes are not retried. The migration installs write guards.
    """
    if client is None:
        try:
            from app.integrations.max_bot.client import MaxClient
            client = MaxClient()
        except ValueError:
            return False, "Токен MAX не указан или некорректен."
        except Exception as error:
            logger.error("Ошибка инициализации MAX (%s)", type(error).__name__)
            return False, "Не удалось инициализировать MAX."

    try:
        with SessionLocal() as session:
            session.execute(text("BEGIN IMMEDIATE"))
            guards = session.execute(text("""
                SELECT COUNT(*) FROM sqlite_master WHERE type = 'trigger'
                AND name IN ('max_order_busy_update', 'max_order_busy_delete',
                             'max_crew_busy_update', 'max_crew_busy_delete')
            """)).scalar_one()
            if guards != 4:
                return False, "Сначала выполните миграцию migrate_max_orders.py."
            order = session.get(Order, order_id)
            if order is None:
                return False, "Заявка не найдена."
            if order.max_send_state not in (None, "failed"):
                return False, "Повторная отправка запрещена: проверьте статус MAX."
            if order.status not in ("Новая", "В работе"):
                return False, "Закрытую заявку отправлять нельзя."
            crew = session.get(Crew, order.crew_id) if order.crew_id is not None else None
            if crew is None:
                return False, "Сначала назначьте исполнителя."
            user_id = crew.max_user_id
            if type(user_id) is not int or not 0 < user_id <= 2**63 - 1:
                return False, "Исполнитель не привязан к MAX."
            snapshot = max_order_snapshot(order, user_id)
            if expected_snapshot is not None and tuple(expected_snapshot) != snapshot:
                return False, "Данные заявки или привязка изменились. Обновите таблицу."
            message_body = max_order_card(order)
            message = message_body["text"]
            if len(message.encode("utf-16-le")) // 2 > 4000:
                return False, "Сообщение слишком длинное для MAX."
            order.max_send_state = "sending"
            order.max_recipient_id = user_id
            order.max_payload_hash = snapshot[2]
            order.max_message_id = None
            order.max_sent_at = None
            order.max_accepted_at = None
            session.commit()
    except Exception as error:
        logger.error("Ошибка резервирования MAX (%s)", type(error).__name__)
        return False, "Не удалось подготовить отправку. Проверьте базу и миграцию."

    state = "unknown"
    mid = None
    detail = "Ответ MAX не подтверждён. Не повторяйте отправку до проверки чата."
    try:
        response = client.send_message(user_id, message, attachments=message_body["attachments"])
        if isinstance(response, dict) and response.get("success") is not False:
            result = response.get("message") or {}
            body = result.get("body") or {}
            recipient = result.get("recipient") or {}
            candidate = body.get("mid")
            if (isinstance(candidate, str) and candidate.strip() and
                    recipient.get("chat_type") == "dialog" and
                    recipient.get("user_id") == user_id):
                state, mid = "sent", candidate
                detail = "MAX подтвердил создание сообщения. Заявка отправлена."
    except requests.HTTPError as error:
        code = error.response.status_code if error.response is not None else None
        if code in (400, 401, 403, 404, 405, 429):
            state = "failed"
            detail = f"MAX отклонил запрос (HTTP {code}). Устраните причину и повторите вручную."
        else:
            logger.warning("Неопределённый HTTP-ответ MAX: %s", code)
    except Exception as error:
        logger.warning("Отправка MAX не подтверждена (%s)", type(error).__name__)

    try:
        _finish_max_send(order_id, state, mid)
    except Exception as error:
        logger.error("Ошибка сохранения результата MAX (%s)", type(error).__name__)
        return False, "Не удалось сохранить результат MAX. Не повторяйте отправку; сообщите администратору."
    return state == "sent", detail


# --- MAX: обратная связь исполнителя ---

def max_order_card(order, notice=None):
    """The payload hash still refers to max_order_message, not this changing card."""
    action = None
    if order.status == "Выполнена":
        label = "Выполнена"
    elif order.status == "Отменена":
        label = "Отменена"
    elif order.max_accepted_at is None:
        label = "Ожидает принятия"
        action = ("accept", "Принять заявку")
    elif order.status == "В работе":
        label = "В работе"
        action = ("finish", "Завершить заявку")
    else:
        label = "Принята"
        action = ("start", "Начать выполнение")
    attachments = []
    if action:
        attachments = [{"type": "inline_keyboard", "payload": {"buttons": [[{
            "type": "callback", "text": action[1],
            "payload": f"order:{order.id}:{action[0]}"
        }]]}}]
    message = max_order_message(order) + f"\n\nСтатус: {label}"
    if notice:
        message += "\n" + notice
    return {"text": message, "attachments": attachments, "notify": False}


def _max_order_is_current(session, order, user_id, message_id):
    if (type(user_id) is not int or not 0 < user_id <= 2**63 - 1 or
            order is None or order.max_send_state != "sent" or
            not isinstance(message_id, str) or not message_id or
            order.max_message_id != message_id or order.max_recipient_id != user_id):
        return False
    crew = session.get(Crew, order.crew_id) if order.crew_id is not None else None
    return (crew is not None and crew.max_user_id == user_id and
            order.max_payload_hash == max_order_snapshot(order, user_id)[2])


def apply_max_order_action(order_id, user_id, message_id, action):
    """Return (result code, updated message or None). DB is authoritative.

    All permission checks, state transition and audit entries share one SQLite
    write transaction. Repeated callbacks do not create repeated history.
    """
    if (type(order_id) is not int or not 0 < order_id <= 2**63 - 1 or
            type(user_id) is not int or not 0 < user_id <= 2**63 - 1 or
            action not in ("accept", "start", "finish")):
        return "denied", None
    try:
        with SessionLocal() as session:
            session.execute(text("BEGIN IMMEDIATE"))
            order = session.get(Order, order_id)
            if not _max_order_is_current(session, order, user_id, message_id):
                return "denied", None
            if order.status in ("Выполнена", "Отменена"):
                return "closed", max_order_card(order)
            if order.status not in ("Новая", "В работе"):
                return "denied", None
            result = "unchanged"
            if action == "accept" and order.max_accepted_at is None:
                order.max_accepted_at = datetime.now()
                add_order_history(session, order.id, "Принятие заявки в MAX", new_value="Принята")
                result = "accepted"
            elif action == "start" and order.max_accepted_at is not None and order.status == "Новая":
                busy = session.query(Order.id).filter(
                    Order.crew_id == order.crew_id, Order.status == "В работе", Order.id != order.id
                ).first()
                if busy:
                    return "busy", max_order_card(order, "Сначала завершите другую активную заявку.")
                add_order_history(session, order.id, "Изменение статуса через MAX", order.status, "В работе")
                order.status = "В работе"
                result = "started"
            elif action == "finish" and order.max_accepted_at is not None and order.status == "В работе":
                add_order_history(session, order.id, "Изменение статуса через MAX", order.status, "Выполнена")
                order.status = "Выполнена"
                result = "finished"
            # Render current stage even for stale clicks, so a failed API answer can be repaired.
            card = max_order_card(order)
            session.commit()
            return result, card
    except Exception as error:
        logger.error("Ошибка обработки статуса MAX (%s)", type(error).__name__)
        return "error", None


def restore_max_order_buttons(order_id, client=None):
    """Edit an already sent, unchanged order. No new message or DB mutation."""
    try:
        with SessionLocal() as session:
            order = session.get(Order, order_id)
            if (order is None or order.status not in ("Новая", "В работе") or
                    not _max_order_is_current(session, order, order.max_recipient_id, order.max_message_id)):
                return False, "Нет актуального отправленного сообщения для открытой заявки."
            mid = order.max_message_id
            card = max_order_card(order)
        if client is None:
            from app.integrations.max_bot.client import MaxClient
            client = MaxClient()
        client.edit_message(mid, card["text"], card["attachments"])
        return True, "Кнопки обновлены в существующем сообщении MAX."
    except Exception as error:
        logger.warning("Не удалось обновить кнопки MAX (%s)", type(error).__name__)
        return False, "MAX не подтвердил изменение сообщения. Проверьте чат. Новое сообщение не отправлялось."
