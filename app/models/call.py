from datetime import datetime

from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    ForeignKey
)

from app.database.connection import Base


class Call(Base):

    __tablename__ = "calls"

    id = Column(Integer, primary_key=True, index=True)

    phone = Column(String(30), nullable=False)

    call_type = Column(String(20), nullable=False)

    status = Column(String(30), nullable=False)

    created_at = Column(DateTime, default=datetime.now)

    answered_at = Column(DateTime, nullable=True)

    ended_at = Column(DateTime, nullable=True)

    duration = Column(Integer, nullable=True)

    client_id = Column(
        Integer,
        ForeignKey("clients.id"),
        nullable=True
    )

    asterisk_id = Column(String(100), nullable=True)

    recording_path = Column(String(500), nullable=True)