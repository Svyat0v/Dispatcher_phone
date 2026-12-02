from app.database.connection import SessionLocal
from app.models.order_history import OrderHistory


def add_order_history(
    session,
    order_id,
    action,
    old_value=None,
    new_value=None
):

    history = OrderHistory(
        order_id=order_id,
        action=action,
        old_value=old_value,
        new_value=new_value
    )

    session.add(history)


def get_order_history(order_id):

    session = SessionLocal()

    try:

        return session.query(OrderHistory).filter(
            OrderHistory.order_id == order_id
        ).order_by(
            OrderHistory.created_at.asc(),
            OrderHistory.id.asc()
        ).all()

    finally:
        session.close()