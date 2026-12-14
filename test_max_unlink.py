import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.crew import Crew
from app.services import crew_service as service


class MaxUnlinkTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        self.addCleanup(self.engine.dispose)
        Crew.__table__.create(self.engine)
        self.session_patch = patch.object(
            service, "SessionLocal", sessionmaker(bind=self.engine)
        )
        self.session_patch.start()
        self.addCleanup(self.session_patch.stop)
        self.crew_id = service.add_crew("Тест", "Исполнитель", "+79001234567")
        self.assertIsNotNone(self.crew_id)
        self.assertEqual(service.bind_max_user("+79001234567", 123456789), "linked")

    def test_unlink(self):
        self.assertTrue(service.unbind_max_user(self.crew_id, 123456789)[0])
        crew = service.get_crew_by_id(self.crew_id)
        self.assertIsNone(crew.max_user_id)
        self.assertEqual(crew.phone, "+79001234567")
        self.assertEqual(crew.leader, "Исполнитель")
        self.assertEqual(crew.name, "Тест")

    def test_stale_binding(self):
        self.assertTrue(service.unbind_max_user(self.crew_id, 123456789)[0])
        self.assertEqual(service.bind_max_user("+79001234567", 987654321), "linked")
        self.assertFalse(service.unbind_max_user(self.crew_id, 123456789)[0])
        self.assertEqual(service.get_crew_by_id(self.crew_id).max_user_id, 987654321)

    def test_already_unlinked(self):
        self.assertTrue(service.unbind_max_user(self.crew_id, 123456789)[0])
        self.assertTrue(service.unbind_max_user(self.crew_id, 123456789)[0])

    def test_unknown_crew(self):
        self.assertFalse(service.unbind_max_user(999999, 123456789)[0])

    def test_invalid_user_id(self):
        self.assertFalse(service.unbind_max_user(self.crew_id, True)[0])
        self.assertFalse(service.unbind_max_user(self.crew_id, 0)[0])
        self.assertEqual(service.get_crew_by_id(self.crew_id).max_user_id, 123456789)

    def test_reregister(self):
        self.assertTrue(service.unbind_max_user(self.crew_id, 123456789)[0])
        self.assertEqual(service.bind_max_user("+79001234567", 123456789), "linked")


if __name__ == "__main__":
    unittest.main(verbosity=2)
