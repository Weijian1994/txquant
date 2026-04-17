import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


class TestMonitorTqsdk(unittest.TestCase):
    def setUp(self):
        from app.models.user import User

        self.test_user = User(
            id=1,
            username="testuser",
            password_hash="x",
        )
        from app.core.deps import get_current_user

        app.dependency_overrides[get_current_user] = lambda: self.test_user

    def tearDown(self):
        app.dependency_overrides = {}

    def test_monitor_tqsdk_ok(self):
        from app.core.cache import cache as real_cache

        ps = Mock()
        ps.is_running = True
        ps.subscribed_symbols = set(["rb2605"])

        ex = Mock()
        ex.connected = False
        ex.is_sim = True
        ex.is_healthy.return_value = True
        ex._last_update_at = 0.0

        with patch.object(real_cache, "get", return_value=b"connected"):
            with patch("app.services.price_service_v2.get_price_service_v2", return_value=ps):
                with patch("executor.future_executor.get_executor", return_value=ex):
                    r = client.get("/api/monitor/tqsdk", headers={"Authorization": "Bearer test_token"})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["code"], 0)
        self.assertEqual(body["msg"], "success")
        self.assertEqual(body["data"]["tqsdk_status"], "connected")
        self.assertIn("settings", body["data"])
        self.assertIn("price_service", body["data"])
        self.assertIn("executor", body["data"])
