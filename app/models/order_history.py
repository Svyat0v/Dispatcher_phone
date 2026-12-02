from datetime import datetime

from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    ForeignKey
)

from app.database.connection import Base


class OrderHistory(Base):

    __tablename__ = "order_history"

    id = Column(Integer, primary_key=True)

    order_id = Column(
        Integer,
        ForeignKey("orders.id"),
        nullable=False,
        index=True
    )

    action = Column(String(100), nullable=False)

    old_value = Column(String(500), nullable=True)

    new_value = Column(String(500), nullable=True)

    created_at = Column(
        DateTime,
        default=datetime.now,
        nullable=False
    )
