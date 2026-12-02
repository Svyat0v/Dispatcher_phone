import logging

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
        logger.error("Ошибка создания бригады (%s)", type(error).__name__)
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

            crew = session.get(Crew, crew_id)
            if crew is None:
                return False

            crew.name = name
            crew.leader = leader
            crew.phone = phone or None
            session.commit()
            return True

        except Exception as error:
            session.rollback()
            logger.error("Ошибка редактирования бригады (%s)", type(error).__name__)
            return False


def delete_crew(crew_id):
    """Return (success, message). Never delete a crew linked to an order."""
    with SessionLocal() as session:
        try:
            # Reserve the SQLite write lock before checking linked orders.
            from sqlalchemy import text
            session.execute(text("BEGIN IMMEDIATE"))
            crew = session.get(Crew, crew_id)
            if crew is None:
                return False, "Бригада не найдена."

            linked_order = session.query(Order.id).filter(
                Order.crew_id == crew_id
            ).first()
            if linked_order is not None:
                return False, (
                    "Удаление запрещено: с бригадой связаны заявки. "
                    "История работ должна быть сохранена."
                )

            session.delete(crew)
            session.commit()
            return True, "Бригада удалена."

        except Exception as error:
            session.rollback()
            logger.error("Ошибка удаления бригады (%s)", type(error).__name__)
            return False, "Не удалось удалить бригаду."



def get_crew_orders(crew_id):
    """Return all orders currently linked to the selected crew."""
    with SessionLocal() as session:
        return session.query(Order).filter(
            Order.crew_id == crew_id
        ).order_by(Order.created_at.desc(), Order.id.desc()).all()
