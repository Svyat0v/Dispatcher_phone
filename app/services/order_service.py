import logging

logger = logging.getLogger(__name__)

from app.database.connection import SessionLocal
from app.models.order import Order
from app.models.crew import Crew
from app.models.call import Call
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

        if call_id is not None and session.get(Call, call_id) is None:
            print("Связанный звонок не найден!")
            return None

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
        session.commit()

        return order.id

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
            return False

        # Запрещаем начало работы без бригады
        if new_status == "В работе" and order.crew_id is None:
            print("Сначала назначьте исполнителя!")
            return False

        # Проверяем занятость бригады
        if new_status == "В работе":

            active_order = session.query(Order).filter(
                Order.crew_id == order.crew_id,
                Order.status == "В работе",
                Order.id != order_id
            ).first()

            if active_order:
                print(
                    f"Исполнитель уже выполняет заявку № {active_order.id}"
                )
                return False

        if order.status == new_status:
            return True

        add_order_history(session, order.id, "Изменение статуса", order.status, new_status)
        order.status = new_status

        session.commit()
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
            print("Исполнитель уже выполняет другую заявку!")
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

        for field, action, new_value in changes:
            old_value = getattr(order, field)
            if old_value != new_value:
                add_order_history(session, order.id, action, old_value, new_value)
                setattr(order, field, new_value)

        session.commit()

        return True

    except Exception as error:

        session.rollback()
        logger.error("Ошибка редактирования заявки (%s)", type(error).__name__)

        return False

    finally:
        session.close()

