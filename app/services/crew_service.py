import logging
import re

from sqlalchemy import text

logger = logging.getLogger(__name__)

from app.database.connection import SessionLocal
from app.models.crew import Crew
from app.models.order import Order


def add_crew(name, leader, phone=None):

    session = SessionLocal()

    try:
        crew = Crew(
            name=name,
            leader=leader,
            phone=phone,
            status="Свободна"
        )

        session.add(crew)
        session.commit()

        return crew.id

    except Exception as error:
        session.rollback()
        logger.error("Ошибка создания исполнителя (%s)", type(error).__name__)
        return None

    finally:
        session.close()


def get_all_crews():

    session = SessionLocal()

    try:
        return session.query(Crew).order_by(
            Crew.id
        ).all()

    finally:
        session.close()


def get_crew_by_id(crew_id):
    with SessionLocal() as session:
        return session.get(Crew, crew_id)


def update_crew(crew_id, name, leader, phone=None):
    with SessionLocal() as session:
        try:
            name = name.strip()
            leader = leader.strip()
            if not name or not leader:
                return False

            session.execute(text("BEGIN IMMEDIATE"))
            crew = session.get(Crew, crew_id)
            if crew is None:
                return False

            if normalize_phone(crew.phone) != normalize_phone(phone):
                crew.max_user_id = None
            elif normalize_phone(phone) is None:
                crew.max_user_id = None

            crew.name = name
            crew.leader = leader
            crew.phone = phone or None
            session.commit()
            return True

        except Exception as error:
            session.rollback()
            logger.error("Ошибка редактирования исполнителя (%s)", type(error).__name__)
            return False


def delete_crew(crew_id):
    """Return (success, message). Never delete a crew linked to an order."""
    with SessionLocal() as session:
        try:
            # Reserve the SQLite write lock before checking linked orders.
            session.execute(text("BEGIN IMMEDIATE"))
            crew = session.get(Crew, crew_id)
            if crew is None:
                return False, "Исполнитель не найдена."

            linked_order = session.query(Order.id).filter(
                Order.crew_id == crew_id
            ).first()
            if linked_order is not None:
                return False, (
                    "Удаление запрещено: с исполнителем связаны заявки. "
                    "История работ должна быть сохранена."
                )

            session.delete(crew)
            session.commit()
            return True, "Исполнитель удалён."

        except Exception as error:
            session.rollback()
            logger.error("Ошибка удаления исполнителя (%s)", type(error).__name__)
            return False, "Не удалось удалить исполнителя."



def get_crew_orders(crew_id):
    """Return all orders currently linked to the selected crew."""
    with SessionLocal() as session:
        return session.query(Order).filter(
            Order.crew_id == crew_id
        ).order_by(Order.created_at.desc(), Order.id.desc()).all()


def normalize_phone(phone):
    """Normalize Russian phone numbers; return None for unsupported values."""
    if not isinstance(phone, str):
        return None

    phone = re.sub(r"[\s()\-]", "", phone)

    if re.fullmatch(r"\+7[0-9]{10}", phone):
        return phone
    if re.fullmatch(r"[78][0-9]{10}", phone):
        return "+7" + phone[1:]
    if re.fullmatch(r"[0-9]{10}", phone):
        return "+7" + phone

    return None


def bind_max_user(phone, user_id):
    """Bind only a previously authenticated MAX contact; return a result code."""
    phone = normalize_phone(phone)
    if phone is None:
        return "invalid_phone"
    if type(user_id) is not int or not 0 < user_id <= 2**63 - 1:
        return "invalid_user_id"

    with SessionLocal() as session:
        try:
            session.execute(text("BEGIN IMMEDIATE"))

            crews = session.query(Crew).all()
            matches = [
                crew for crew in crews
                if normalize_phone(crew.phone) == phone
            ]

            if not matches:
                return "not_found"
            if len(matches) != 1:
                return "duplicate_phone"

            crew = matches[0]

            if crew.max_user_id == user_id:
                return "already_linked"
            if crew.max_user_id is not None:
                return "crew_already_linked"

            if session.query(Crew.id).filter(
                Crew.max_user_id == user_id
            ).first() is not None:
                return "user_already_linked"

            crew.max_user_id = user_id
            session.commit()
            return "linked"

        except Exception as error:
            session.rollback()
            logger.error("Ошибка привязки MAX (%s)", type(error).__name__)
            return "error"



def unbind_max_user(crew_id, expected_user_id):
    """Remove a specific MAX binding, without deleting the crew or its orders."""
    if type(expected_user_id) is not int or expected_user_id <= 0:
        return False, "Некорректный идентификатор MAX."

    with SessionLocal() as session:
        try:
            session.execute(text("BEGIN IMMEDIATE"))
            crew = session.get(Crew, crew_id)
            if crew is None:
                return False, "Исполнитель не найден."
            if crew.max_user_id is None:
                return True, "Аккаунт MAX уже отвязан."
            if crew.max_user_id != expected_user_id:
                return False, "Привязка MAX изменилась. Повторите операцию."

            crew.max_user_id = None
            session.commit()
            return True, "Аккаунт MAX отвязан."

        except Exception as error:
            session.rollback()
            logger.error("Ошибка отвязки MAX (%s)", type(error).__name__)
            return False, "Не удалось отвязать аккаунт MAX."
