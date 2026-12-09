"""История заявок по номеру телефона, без изменения схемы БД."""
import logging

logger = logging.getLogger(__name__)

from app.database.connection import SessionLocal
from app.models.client import Client
from app.models.order import Order
from app.services.client_phone import phone_key


def get_client_orders(client_id):
    with SessionLocal() as session:
        client = session.get(Client, client_id)
        if client is None:
            return []
        key = phone_key(client.phone)
        if key is None:
            return []
        # Если в старой БД есть разные клиенты с одинаковым нормализованным
        # номером, показываем только заявки с точным номером этой карточки.
        owners = [row.id for row in session.query(Client.id, Client.phone)
                  if phone_key(row.phone) == key]
        exact_only = len(owners) != 1
        orders = session.query(Order).order_by(Order.created_at.desc(), Order.id.desc()).all()
        result = [order for order in orders
                  if (order.phone == client.phone if exact_only
                      else phone_key(order.phone) == key)]
        logger.info("Загружена история заявок клиента ID=%s, записей=%s", client_id, len(result))
        return result
