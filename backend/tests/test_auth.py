import os
import unittest

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-with-at-least-32-bytes")

import bcrypt
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app


class AuthenticationEndpointTests(unittest.TestCase):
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

    def tearDown(self):
        app.dependency_overrides.clear()
        self.client.close()
        self.engine.dispose()

    def register(self, email="person@example.com", password="correct-horse-battery"):
        return self.client.post(
            "/api/auth/register",
            json={"name": "Test Person", "email": email, "password": password},
        )

    def login(self, email, password):
        return self.client.post(
            "/api/auth/login",
            json={"email": email, "password": password},
        )

    def test_registration_hashes_password_and_rejects_duplicate_email(self):
        response = self.register()

        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["email"], "person@example.com")
        with self.session_factory() as session:
            stored_hash = session.execute(
                Base.metadata.tables["users"].select()
            ).mappings().one()["password_hash"]
        self.assertNotEqual(stored_hash, "correct-horse-battery")
        self.assertTrue(bcrypt.checkpw(b"correct-horse-battery", stored_hash.encode()))

        duplicate = self.register(email="PERSON@example.com")
        self.assertEqual(duplicate.status_code, 409, duplicate.text)

    def test_login_rejects_bad_password_and_token_authenticates_profile(self):
        self.assertEqual(self.register().status_code, 201)
        rejected = self.login("person@example.com", "incorrect-password")
        self.assertEqual(rejected.status_code, 401, rejected.text)

        response = self.login("person@example.com", "correct-horse-battery")
        self.assertEqual(response.status_code, 200, response.text)
        token = response.json()["access_token"]
        profile = self.client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(profile.status_code, 200, profile.text)
        self.assertEqual(profile.json()["email"], "person@example.com")

    def test_malformed_json_returns_clear_422(self):
        response = self.client.post(
            "/api/auth/login",
            content='{"email":"person@example.com","password":"bad",}',
            headers={"Content-Type": "application/json"},
        )

        self.assertEqual(response.status_code, 422)
        self.assertIn("invalid JSON", response.json()["detail"][0]["msg"])

    def test_task_crud_is_scoped_to_authenticated_user(self):
        self.assertEqual(self.register().status_code, 201)
        self.assertEqual(
            self.register(email="other@example.com").status_code,
            201,
        )
        first_token = self.login("person@example.com", "correct-horse-battery").json()["access_token"]
        other_token = self.login("other@example.com", "correct-horse-battery").json()["access_token"]
        first_headers = {"Authorization": f"Bearer {first_token}"}
        other_headers = {"Authorization": f"Bearer {other_token}"}

        created = self.client.post(
            "/api/tasks",
            json={"title": "Private task"},
            headers=first_headers,
        )
        self.assertEqual(created.status_code, 200, created.text)
        task_id = created.json()["id"]

        other_tasks = self.client.get("/api/tasks", headers=other_headers)
        self.assertEqual(other_tasks.status_code, 200, other_tasks.text)
        self.assertEqual(other_tasks.json(), [])
        self.assertEqual(
            self.client.get(f"/api/tasks/{task_id}", headers=other_headers).status_code,
            404,
        )

        updated = self.client.put(
            f"/api/tasks/{task_id}",
            json={"title": "Updated task"},
            headers=first_headers,
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["title"], "Updated task")
        deleted = self.client.delete(f"/api/tasks/{task_id}", headers=first_headers)
        self.assertEqual(deleted.status_code, 200, deleted.text)
        self.assertEqual(self.client.get("/api/tasks", headers=first_headers).json(), [])


if __name__ == "__main__":
    unittest.main()
