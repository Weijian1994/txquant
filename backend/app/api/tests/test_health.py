import unittest

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


class TestHealth(unittest.TestCase):
    def test_health_ok(self):
        r = client.get("/health")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body.get("status"), "ok")
