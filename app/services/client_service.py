import logging

logger = logging.getLogger(__name__)

from app.database.connection import SessionLocal
from app.models.client import Client
from app.models.call import Call
from app.services.client_phone import matching_clients


def add_client(full_name,
               phone,
               address=None,
               comment=None,
               email=None
               ):

    session = SessionLocal()

    try:
        client = Client(
            full_name=full_name,
            phone=phone,
            address=address,
            comment=comment,
            email=email
        )

        session.add(client)
        session.flush()
        client_id = client.id
        session.commit()
        logger.info("Создан клиент ID=%s", client_id)

        return True

    except Exception as error:
        session.rollback()
        logger.error("Ошибка при добавлении клиента (%s)", type(error).__name__)
        return False

    finally:
        session.close()

def get_all_clients():

    session = SessionLocal()

    try:
        clients = session.query(Client).all()

        return clients

    finally:
        session.close()

def get_client_by_phone(phone):

    session = SessionLocal()

    try:
        matches = matching_clients(session, phone)
        return matches[0] if len(matches) == 1 else None

    finally:
        session.close()


def get_client_by_name(full_name):

    session = SessionLocal()

    try:
        client = session.query(Client).filter(
            Client.full_name == full_name
        ).first()

        return client

    finally:
        session.close()

def update_client_phone(new_phone, client_id):

    session = SessionLocal()

    try:
        client = session.query(Client).filter(
            Client.id == client_id
        ).first()

        if client:

            client.phone = new_phone

            session.commit()
            logger.info("Изменён телефон клиента ID=%s", client_id)

            return True

        else:
            logger.warning("Изменение телефона: клиент ID=%s не найден", client_id)
            return False

    finally:
        session.close()

def delete_client(client_id):

    session = SessionLocal()

    try:
        client = session.query(Client).filter(
            Client.id == client_id
        ).first()

        if client:

            session.query(Call).filter(Call.client_id == client_id).update(
                {Call.client_id: None}, synchronize_session=False
            )
            session.delete(client)
            session.commit()
            logger.info("Удалён клиент ID=%s", client_id)
            return True

        else:
            logger.warning("Удаление: клиент ID=%s не найден", client_id)
            return False

    except Exception as error:
        session.rollback()
        logger.error("Ошибка удаления клиента (%s)", type(error).__name__)
        return False

    finally:
        session.close()

def get_client_by_id(client_id):

    session = SessionLocal()

    try:
        client = session.query(Client).filter(
            Client.id == client_id
            ).first()

        if client:
            return client

        return None

    finally:
        session.close()

_UNCHANGED = object()


def update_client(client_id, full_name, phone, address, email=_UNCHANGED, *, comment=_UNCHANGED):

    session = SessionLocal()

    try:
        client = session.query(Client).filter(
            Client.id == client_id
            ).first()

        if not client:
            return False

        note_changed = comment is not _UNCHANGED and client.comment != comment
        changed = (client.full_name != full_name or client.phone != phone
                   or client.address != address or note_changed
                   or (email is not _UNCHANGED and client.email != email))
        client.full_name = full_name
        client.phone = phone
        client.address = address
        if email is not _UNCHANGED:
            client.email = email
        if comment is not _UNCHANGED:
            client.comment = comment

        session.commit()
        if changed:
            logger.info("Отредактирована карточка клиента ID=%s", client_id)
        if note_changed:
            logger.info("Изменено описание клиента ID=%s", client_id)
        return True

    except Exception as error:
        session.rollback()
        logger.error("Ошибка обновления клиента (%s)", type(error).__name__)
        return False

    finally:
        session.close()

