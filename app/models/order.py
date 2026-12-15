from datetime import datetime

from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    DateTime,
    ForeignKey,
)
from app.database.connection import Base


class Order(Base):

    __tablename__ = "orders"

    id = Column(Integer, primary_key=True)

    client_name = Column(String(150), nullable=False)

    phone = Column(String(30), nullable=False)

    address = Column(String(250), nullable=False)

    description = Column(String(1000), nullable=False)

    priority = Column(String(30), default="Обычная")

    status = Column(String(30), default="Новая")

    created_at = Column(DateTime, default=datetime.now)

    crew_id = Column(
        Integer,
        ForeignKey("crews.id"),
        nullable=True
    )

    call_id = Column(
        Integer,
        ForeignKey("calls.id"),
        nullable=True
    )


    # Отправка в MAX не меняет рабочий статус заявки.
    max_send_state = Column(String(16), nullable=True)
    max_message_id = Column(String, nullable=True)
    max_recipient_id = Column(BigInteger, nullable=True)
    max_payload_hash = Column(String(64), nullable=True)
    max_sent_at = Column(DateTime, nullable=True)
    max_accepted_at = Column(DateTime, nullable=True)
