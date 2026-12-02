import logging

logger = logging.getLogger(__name__)

from app.database.connection import SessionLocal
from app.models.call import Call
from datetime import datetime


def add_call(
    phone,
    call_type,
    status,
    client_id=None,
    asterisk_id=None
):

    session = SessionLocal()

    try:
        call = Call(
            phone=phone,
            call_type=call_type,
            status=status,
            client_id=client_id,
            asterisk_id=asterisk_id
        )

        session.add(call)
        session.commit()

        return call.id

    except Exception as error:
        session.rollback()
        logger.error("Ошибка сохранения звонка (%s)", type(error).__name__)
        return False

    finally:
        session.close()


def get_all_calls():

    session = SessionLocal()

    try:
        calls = session.query(Call).order_by(
            Call.created_at.desc()
        ).all()

        return calls

    finally:
        session.close()


def update_call_status(call_id, new_status):

	session = SessionLocal()

	try:
		call = session.query(Call).filter(
			Call.id == call_id
			).first()

		if not call:
			return False

		call.status = new_status

		session.commit()

		return True

	except Exception as error:
		session.rollback()
		logger.error("Ошибка изменения статуса (%s)", type(error).__name__)
		return False

	finally:
		session.close()


def get_call_by_id(call_id):

	session = SessionLocal()

	try:
		call = session.query(Call).filter(
			Call.id == call_id
			).first()

		if call:
			return call

		else:
			return None

	finally:
		session.close()

def answer_call(call_id):

    session = SessionLocal()

    try:
        call = session.get(Call, call_id)

        if not call or call.ended_at is not None:
            return False

        call.status = "answered"

        if call.answered_at is None:
            call.answered_at = datetime.now()

        session.commit()

        return True

    except Exception as error:
        session.rollback()
        logger.error("Ошибка ответа на звонок (%s)", type(error).__name__)
        return False

    finally:
        session.close()

def finish_call(call_id, status):

    session = SessionLocal()

    try:
        call = session.get(Call, call_id)

        if not call:
            return False

        if call.ended_at is not None:
            return True

        call.ended_at = datetime.now()
        call.status = status

        if call.answered_at is not None:

            duration = (
                call.ended_at - call.answered_at
            ).total_seconds()

            call.duration = max(0, int(duration))

        else:
            call.duration = 0

        session.commit()

        return True

    except Exception as error:
        session.rollback()
        logger.error("Ошибка завершения звонка (%s)", type(error).__name__)
        return False

    finally:
        session.close()

def update_recording_path(call_id, recording_path):

    session = SessionLocal()

    try:

        call = session.get(Call, call_id)

        if not call:
            return False

        call.recording_path = recording_path

        session.commit()

        return True

    except Exception as error:

        session.rollback()

        logger.error("Ошибка сохранения записи (%s)", type(error).__name__)

        return False

    finally:

        session.close()

def get_call_by_asterisk_id(asterisk_id):

    session = SessionLocal()

    try:

        return session.query(Call).filter(
            Call.asterisk_id == asterisk_id
        ).first()

    finally:

        session.close()