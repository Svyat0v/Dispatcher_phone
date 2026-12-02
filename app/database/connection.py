import os
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker


# Определяем режим запуска
if getattr(sys, "frozen", False):

    BASE_DIR = (
        Path(os.environ["LOCALAPPDATA"])
        / "DispatcherPhone"
    )

else:

    BASE_DIR = Path(__file__).resolve().parents[2]


BASE_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_PATH = BASE_DIR / "dispatcher.db"

DATABASE_URL = f"sqlite:///{DATABASE_PATH.as_posix()}"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False}
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False
)

Base = declarative_base()