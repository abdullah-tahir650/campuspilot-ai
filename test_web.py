import os
import re
import secrets
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        with patch.dict(os.environ, DATA_DIR=cls.tmp.name, COOKIE_SECURE="1",
                        DATABASE_URL=os.getenv("TEST_DATABASE_URL", "")):
            from backend import web
        cls.web = web
        cls.addClassCleanup(cls.tmp.cleanup)

    def client(self):
        return TestClient(self.web.app, base_url="https://testserver")

    def register(self, client):
        data = {"username": secrets.token_hex(6), "password": secrets.token_urlsafe(16)}
        result = client.post("/register", data=data)
        self.assertEqual(result.url.path, "/")
        self.assertIn("CampusPilot", result.text)
        return data

    def test_accounts(self):
        a, b = self.client(), self.client()
        self.assertEqual(a.get("/tasks").status_code, 401)
        self.assertEqual(a.post("/api/chat", json={"message":"Show tasks"}).status_code, 401)
        login = self.register(a)
        self.register(b)
        task = a.post("/tasks", json={"title": "Algebra"}).json()
        path = f"/tasks/{task['id']}"
        self.assertEqual(b.get("/tasks").json()["tasks"], [])
        self.assertEqual(b.patch(path+"/complete").status_code, 404)
        self.assertEqual(b.delete(path).status_code, 404)
        reply = b.post("/api/chat", json={"message":"List all tasks"}).json()["reply"]
        self.assertNotIn("Algebra", reply)
        self.assertEqual(a.patch(path+"/complete").status_code, 200)
        self.assertEqual(a.patch(path+"/reopen").status_code, 200)
        self.assertEqual(a.post("/logout", headers={"Origin":"https://elsewhere.test"}).status_code, 403)
        a.post("/logout")
        self.assertEqual(a.get("/tasks").status_code, 401)
        a.post("/login", data=dict(login, password=secrets.token_hex(12)))
        self.assertEqual(a.get("/tasks").status_code, 401)
        a.post("/login", data=login)
        self.assertEqual(a.get("/tasks").json()["tasks"][0]["title"], "Algebra")
        self.assertEqual(a.delete(path).status_code, 200)

    @patch("backend.ai_assistant.API_KEY", "")
    def test_voice(self):
        a = self.client()
        self.register(a)
        prompts = re.findall('data-prompt="([^"]+)"', a.get("/alexa-demo").text)
        self.assertEqual(len(prompts), 4)
        for i in (2, 0, 1, 3):
            result = a.post("/api/chat", json={"message":prompts[i]}).json()
            self.assertIn("Review OOP pointers", result["reply"])
        tasks = a.get("/tasks").json()["tasks"]
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["title"], "Review OOP pointers")
        self.assertTrue(tasks[0]["due_date"])

    def test_gemini_failure(self):
        from backend import ai_assistant as ai
        with patch.object(ai, "API_KEY", secrets.token_hex()), patch.object(ai.genai, "Client", side_effect=TimeoutError):
            self.assertIn("temporarily unavailable", ai.ask_ai("Explain photosynthesis")["reply"])
