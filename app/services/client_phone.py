"""Сопоставление телефона клиента без изменения хранящихся номеров."""
import re
from app.models.client import Client


def phone_key(value):
    text = str(value or '').strip()
    if not re.fullmatch(r'\+?[0-9 ()\-\.]+', text):
        return None
    digits = re.sub(r'[^0-9]', '', text)
    if len(digits) == 10 and not text.startswith('+'):
        return '7' + digits
    if len(digits) == 11 and digits[0] in '78' and not (text.startswith('+') and digits[0] == '8'):
        return '7' + digits[1:]
    if 5 <= len(digits) <= 15:
        return digits
    return None


def matching_clients(session, phone):
    """Точное совпадение приоритетно; неоднозначные варианты не объединяем."""
    raw = str(phone or '').strip()
    if not raw:
        return []
    exact = session.query(Client).filter(Client.phone == raw).first()
    if exact is not None:
        return [exact]
    key = phone_key(raw)
    if key is None:
        return []
    ids = [row.id for row in session.query(Client.id, Client.phone)
           if phone_key(row.phone) == key]
    return [session.get(Client, client_id) for client_id in ids]


def ensure_order_client(session, name, phone, address, *, with_action=False):
    """Новая карточка в той же транзакции, что и заявка."""
    if phone_key(phone) is None:
        return (None, "invalid_phone") if with_action else None
    candidates = matching_clients(session, phone)
    if len(candidates) > 1:
        return (None, "ambiguous") if with_action else None
    action = "existing"
    if candidates:
        client = candidates[0]
        if not (client.full_name or '').strip() or client.full_name.strip().casefold() == 'неизвестный клиент':
            client.full_name = name
            action = "updated"
        if not (client.address or '').strip():
            client.address = address
            action = "updated"
    else:
        client = Client(full_name=name, phone=str(phone).strip(), address=address)
        session.add(client)
        action = "created"
    session.flush()
    return (client, action) if with_action else client
