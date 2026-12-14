from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.crew import Crew
from app.services import crew_service as service


def main():
    engine = create_engine("sqlite:///:memory:")
    Crew.__table__.create(engine)
    TestSession = sessionmaker(bind=engine)

    try:
        with patch.object(service, "SessionLocal", TestSession):
            assert service.normalize_phone("8 (900) 123-45-67") == "+79001234567"
            assert service.normalize_phone("+7 900 123-45-67") == "+79001234567"
            assert service.normalize_phone("9001234567") == "+79001234567"
            assert service.normalize_phone("abc89001234567") is None
            assert service.normalize_phone(None) is None
            first = service.add_crew("Тест 1", "Исполнитель 1", "8 (900) 123-45-67")
            second = service.add_crew("Тест 2", "Исполнитель 2", "+79001234568")
            assert first is not None and second is not None
            assert service.bind_max_user("+79001234567", 123456789) == "linked"
            assert service.get_crew_by_id(first).max_user_id == 123456789
            assert service.bind_max_user("89001234567", 123456789) == "already_linked"
            assert service.bind_max_user("89001234567", 987654321) == "crew_already_linked"
            assert service.bind_max_user("89001234568", 123456789) == "user_already_linked"
            assert service.bind_max_user("89001234569", 987654321) == "not_found"
            assert service.bind_max_user("123", 987654321) == "invalid_phone"
            assert service.bind_max_user("89001234568", True) == "invalid_user_id"
            assert service.update_crew(first, "Тест 1", "Исполнитель 1", "+79001234567")
            assert service.get_crew_by_id(first).max_user_id == 123456789
            assert service.update_crew(first, "Тест 1", "Исполнитель 1", "+79001234570")
            assert service.get_crew_by_id(first).max_user_id is None
            assert service.add_crew("Тест 3", "Исполнитель 3", "8 (900) 123-45-68") is not None
            assert service.bind_max_user("+79001234568", 987654321) == "duplicate_phone"
            assert service.get_crew_by_id(second).max_user_id is None
    finally:
        engine.dispose()

    print("Все тесты регистрации MAX пройдены!")


if __name__ == "__main__":
    main()
