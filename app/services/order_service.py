import logging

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
