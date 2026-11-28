import os
import unittest

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-with-at-least-32-bytes")

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app


class CategoryEndpointTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine)

        def get_session():
            with self.session_factory() as session:
                yield session

        app.dependency_overrides[get_db] = get_session
        self.client = TestClient(app)
        self.first_headers = self.register_and_login("first@example.com")
        self.other_headers = self.register_and_login("other@example.com")

    def tearDown(self):
        app.dependency_overrides.clear()
        self.client.close()
        self.engine.dispose()

    def register_and_login(self, email):
        registration = self.client.post(
            "/api/auth/register",
            json={"name": "Category User", "email": email, "password": "test-password-123"},
        )
        if registration.status_code != 201:
            raise AssertionError(registration.text)
        login = self.client.post(
            "/api/auth/login",
            json={"email": email, "password": "test-password-123"},
        )
        if login.status_code != 200:
            raise AssertionError(login.text)
        return {"Authorization": f"Bearer {login.json()['access_token']}"}

    def test_categories_are_created_and_listed_per_user(self):
        initial = self.client.get("/api/categories", headers=self.first_headers)
        self.assertEqual(initial.status_code, 200, initial.text)
        self.assertEqual(initial.json(), [])

        created = self.client.post(
            "/api/categories",
            json={"name": " Work "},
            headers=self.first_headers,
        )
        self.assertEqual(created.status_code, 201, created.text)
        category = created.json()
        self.assertGreater(category["id"], 0)
        self.assertEqual(category["name"], "Work")

        duplicate = self.client.post(
            "/api/categories",
            json={"name": "work"},
            headers=self.first_headers,
        )
        self.assertEqual(duplicate.status_code, 409, duplicate.text)

        other_categories = self.client.get("/api/categories", headers=self.other_headers)
        self.assertEqual(other_categories.status_code, 200, other_categories.text)
        self.assertEqual(other_categories.json(), [])

    def test_task_category_id_must_exist_and_belong_to_current_user(self):
        own_category = self.client.post(
            "/api/categories",
            json={"name": "Personal"},
            headers=self.first_headers,
        ).json()
        other_category = self.client.post(
            "/api/categories",
            json={"name": "Private"},
            headers=self.other_headers,
        ).json()

        created = self.client.post(
            "/api/tasks",
            json={"title": "Categorized task", "category_id": own_category["id"]},
            headers=self.first_headers,
        )
        self.assertEqual(created.status_code, 200, created.text)
        self.assertEqual(created.json()["category_id"], own_category["id"])
        own_tasks = self.client.get("/api/tasks", headers=self.first_headers)
        self.assertEqual(own_tasks.status_code, 200, own_tasks.text)
        self.assertEqual(own_tasks.json()[0]["id"], created.json()["id"])

        zero_id = self.client.post(
            "/api/tasks",
            json={"title": "Invalid category", "category_id": 0},
            headers=self.first_headers,
        )
        self.assertEqual(zero_id.status_code, 422, zero_id.text)

        foreign_category = self.client.post(
            "/api/tasks",
            json={"title": "Foreign category", "category_id": other_category["id"]},
            headers=self.first_headers,
        )
        self.assertEqual(foreign_category.status_code, 404, foreign_category.text)

        updated = self.client.put(
            f"/api/tasks/{created.json()['id']}",
            json={"category_id": other_category["id"]},
            headers=self.first_headers,
        )
        self.assertEqual(updated.status_code, 404, updated.text)

        uncategorized = self.client.put(
            f"/api/tasks/{created.json()['id']}",
            json={"category_id": None},
            headers=self.first_headers,
        )
        self.assertEqual(uncategorized.status_code, 200, uncategorized.text)
        self.assertIsNone(uncategorized.json()["category_id"])

        other_tasks = self.client.get("/api/tasks", headers=self.other_headers)
        self.assertEqual(other_tasks.json(), [])

    def test_category_routes_require_authentication(self):
        response = self.client.get("/api/categories")
        self.assertIn(response.status_code, (401, 403))

    def test_task_fields_validate_status_priority_and_date(self):
        invalid_payloads = (
            {"title": "Bad status", "status": "blocked"},
            {"title": "Bad priority", "priority": "urgent"},
            {"title": "Bad date", "due_date": "not-a-date"},
        )
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                response = self.client.post(
                    "/api/tasks",
                    json=payload,
                    headers=self.first_headers,
                )
                self.assertEqual(response.status_code, 422, response.text)


if __name__ == "__main__":
    unittest.main()
