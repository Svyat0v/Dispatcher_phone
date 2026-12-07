"""Advisory duplicate check for active orders. No database changes."""
from app.database.connection import SessionLocal
from app.models.order import Order
from app.windows.offline_geocoder import norm, parse_address


def address_key(address):
    parsed = parse_address(address)
    if parsed and parsed[0] and parsed[2]:
        return ('building', *parsed)
    # Unstructured addresses: compare only normalized text, never guess a house.
    return ('text', norm(address))


def find_active_duplicates(address, exclude_id=None):
    if not norm(address):
        return []
    key = address_key(address)
    with SessionLocal() as session:
        query = session.query(Order.id, Order.address, Order.description, Order.status)
        query = query.filter(Order.status.in_(("Новая", "В работе")))
        if exclude_id is not None:
            query = query.filter(Order.id != exclude_id)
        rows = query.order_by(Order.id.desc()).all()
        return [row for row in rows if address_key(row.address) == key]
