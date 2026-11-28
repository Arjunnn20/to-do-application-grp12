import json
import os
import unittest
from datetime import date, timedelta
from unittest.mock import patch

os.environ.setdefault("DATABASE_URL", "sqlite://")

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.dependencies import get_current_user
from app.main import app
from app.models import Task, TaskPriority, TaskStatus, User


class DeadlineRiskEndpointTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)()
        self.user = User(name="Test", email="test@example.com", password_hash="hash")
        self.other_user = User(name="Other", email="other@example.com", password_hash="hash")
        self.session.add_all([self.user, self.other_user])
        self.session.commit()

        def get_session():
            yield self.session

        app.dependency_overrides[get_db] = get_session
        app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(app)
        self.rate_limit_patch = patch("app.ai._rate_limit")
        self.rate_limit_patch.start()

    def tearDown(self):
        self.rate_limit_patch.stop()
        app.dependency_overrides.clear()
        self.client.close()
        self.session.close()
        self.engine.dispose()

    def add_task(self, title, *, user=None, status=TaskStatus.Pending, due_date=None, priority=TaskPriority.medium):
        task = Task(
            user_id=(user or self.user).id,
            title=title,
            status=status,
            due_date=due_date,
            priority=priority,
        )
        self.session.add(task)
        self.session.commit()
        return task

    def test_analyzes_overdue_and_approaching_tasks_only_for_current_user(self):
        overdue = self.add_task(
            "Overdue report",
            due_date=date.today() - timedelta(days=1),
            priority=TaskPriority.high,
        )
        upcoming = self.add_task(
            "Tomorrow presentation",
            status=TaskStatus.InProgress,
            due_date=date.today() + timedelta(days=1),
        )
        self.add_task("Finished task", status=TaskStatus.Completed)
        self.add_task("Private task", user=self.other_user, due_date=date.today())

        ai_result = {
            "summary": "Two tasks need attention.",
            "risk_assessments": [
                {"task_id": overdue.id, "risk": "High Risk", "explanation": "This task is overdue."},
                {"task_id": upcoming.id, "risk": "Medium Risk", "explanation": "The due date is tomorrow."},
            ],
            "recovery_plan": [
                {"task_id": overdue.id, "reason": "Recover this first.", "steps": ["Review", "Draft"]},
                {"task_id": upcoming.id, "reason": "Prepare next.", "steps": []},
            ],
            "recommendations": ["Reserve a focused work block."],
            "next_action": "Start the overdue report.",
        }
        with patch("app.ai._ask", return_value=json.dumps(ai_result)) as ask:
            response = self.client.post("/api/ai/deadline-risk", json={})

        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual({item["task_id"] for item in result["risk_assessments"]}, {overdue.id, upcoming.id})
        self.assertEqual(result["risk_assessments"][0]["risk"], "High Risk")
        self.assertEqual(result["recovery_plan"][0]["steps"], ["Review", "Draft"])
        self.assertNotIn("Private task", response.text)
        self.assertNotIn("Finished task", response.text)
        ask.assert_called_once()

    def test_empty_open_task_list_does_not_call_gemini(self):
        self.add_task("Finished task", status=TaskStatus.Completed)

        with patch("app.ai._ask") as ask:
            response = self.client.post("/api/ai/deadline-risk", json={})

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["risk_assessments"], [])
        ask.assert_not_called()

    def test_requires_authentication(self):
        app.dependency_overrides.pop(get_current_user)

        requests = (
            ("/api/ai/deadline-risk", {}),
            ("/api/ai/parse-task", {"text": "Prepare the presentation"}),
            ("/api/ai/plan", {}),
        )
        for path, body in requests:
            with self.subTest(path=path):
                response = self.client.post(path, json=body)
                self.assertIn(response.status_code, (401, 403))

    def test_gemini_failure_is_reported(self):
        self.add_task("Open task", due_date=date.today())

        with patch(
            "app.ai._ask",
            side_effect=HTTPException(status_code=502, detail="The AI service could not be reached."),
        ):
            response = self.client.post("/api/ai/deadline-risk", json={})

        self.assertEqual(response.status_code, 502)
        self.assertIn("could not be reached", response.json()["detail"])

    def test_parse_task_endpoint_returns_validated_gemini_result(self):
        parsed = {
            "title": "Submit report",
            "description": "Include the latest numbers.",
            "priority": "high",
            "due_date": "2026-12-01",
        }
        with patch("app.ai._ask", return_value=json.dumps(parsed)) as ask:
            response = self.client.post(
                "/api/ai/parse-task",
                json={"text": "Submit the report by Tuesday, urgent", "provider": "gemini"},
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["title"], "Submit report")
        self.assertEqual(response.json()["provider"], "gemini")
        ask.assert_called_once()

    def test_plan_endpoint_returns_user_task_ids(self):
        task = self.add_task("Prepare presentation")
        plan = {
            "summary": "Start with the presentation.",
            "plan": [{"task_id": task.id, "reason": "It is your next open task."}],
        }
        with patch("app.ai._ask", return_value=json.dumps(plan)) as ask:
            response = self.client.post(
                "/api/ai/plan",
                json={"provider": "gemini"},
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["plan"][0]["task_id"], task.id)
        self.assertEqual(response.json()["provider"], "gemini")
        ask.assert_called_once()

    def test_missing_gemini_key_returns_configuration_error(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "", "XAI_API_KEY": ""}):
            response = self.client.post(
                "/api/ai/parse-task",
                json={"text": "Prepare the presentation", "provider": "gemini"},
            )

        self.assertEqual(response.status_code, 503, response.text)
        self.assertIn("backend/.env", response.json()["detail"])

    def test_rate_limit_is_reported(self):
        self.add_task("Open task", due_date=date.today())

        with patch(
            "app.ai._ask",
            side_effect=HTTPException(status_code=429, detail="The AI provider rate limit was reached."),
        ):
            response = self.client.post("/api/ai/deadline-risk", json={})

        self.assertEqual(response.status_code, 429)
        self.assertIn("rate limit", response.json()["detail"])

    def test_unrecognized_task_ids_in_ai_result_are_rejected(self):
        self.add_task("Open task")
        invalid_result = {
            "summary": "A task needs attention.",
            "risk_assessments": [{"task_id": 999, "risk": "High Risk", "explanation": "Urgent."}],
            "recovery_plan": [{"task_id": 999, "reason": "Start here.", "steps": []}],
            "recommendations": ["Focus on one task."],
            "next_action": "Begin now.",
        }

        with patch("app.ai._ask", return_value=json.dumps(invalid_result)):
            response = self.client.post("/api/ai/deadline-risk", json={})

        self.assertEqual(response.status_code, 502)
        self.assertIn("every open task", response.json()["detail"])


if __name__ == "__main__":
    unittest.main()
