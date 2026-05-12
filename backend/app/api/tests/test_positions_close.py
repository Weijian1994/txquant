import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.db import get_db


client = TestClient(app)


class TestPositionsClose(unittest.TestCase):
    def setUp(self):
        from app.models.user import User
        from app.core.deps import get_current_user

        self.user = User(id=1, username="testuser", password_hash="x")
        app.dependency_overrides[get_current_user] = lambda: self.user

        self.db = Mock()

        q = Mock()
        q.filter.return_value = q
        q.all.return_value = []
        q.first.return_value = None
        self.db.query.return_value = q

        def override_get_db():
            yield self.db

        app.dependency_overrides[get_db] = override_get_db

    def tearDown(self):
        app.dependency_overrides = {}

    def test_close_reject_non_trading_time_when_enabled(self):
        from app.config import settings

        with patch.object(settings, "enable_trading_day_check", True):
            with patch("app.services.trading_rules.TradingRules.is_trading_time", return_value=False):
                with patch("app.api.positions.verify_password", return_value=True):
                    r = client.post(
                        "/api/positions/close",
                        headers={"Authorization": "Bearer test_token"},
                        json={"symbols": ["rb2605"], "password": "test123"},
                    )
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["code"], 1010)

    def test_close_position_not_exists(self):
        cache_stub = Mock()
        cache_stub.delete.return_value = None
        cache_stub.clear_pattern.return_value = None

        with patch("app.api.positions.cache", cache_stub):
            with patch("engine.runner.format_tqsdk_symbol", return_value="SHFE.rb2605"):
                with patch("app.api.positions.verify_password", return_value=True):
                    with patch("app.services.trading_rules.TradingRules.is_trading_time", return_value=True):
                        with patch("app.api.positions.get_future_executor") as mock_get_executor:
                            ex = Mock()
                            ex.connected = True
                            ex.get_positions.return_value = {}
                            mock_get_executor.return_value = ex

                            r = client.post(
                                "/api/positions/close",
                                headers={"Authorization": "Bearer test_token"},
                                json={"symbols": ["rb2605"], "password": "test123"},
                            )

        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["code"], 0)
        self.assertEqual(body["data"]["results"][0]["success"], False)
        self.assertEqual(body["data"]["results"][0]["message"], "持仓不存在")

    def test_close_success_auto_direction(self):
        cache_stub = Mock()
        cache_stub.delete.return_value = None
        cache_stub.clear_pattern.return_value = None

        with patch("app.api.positions.cache", cache_stub):
            with patch("engine.runner.format_tqsdk_symbol", return_value="SHFE.rb2605"):
                with patch("app.api.positions.verify_password", return_value=True):
                    with patch("app.services.trading_rules.TradingRules.is_trading_time", return_value=True):
                        with patch("app.api.positions.get_future_executor") as mock_get_executor:
                            ex = Mock()
                            ex.connected = True

                            pos = Mock()
                            pos.pos_long = 1
                            pos.pos_short = 0
                            pos.last_price = 4000.0
                            ex.get_positions.return_value = {"SHFE.rb2605": pos}

                            ex.api = None
                            order = Mock()
                            order.order_id = "oid"
                            ex.place_order.return_value = order
                            ex.sync_to_db.return_value = None
                            mock_get_executor.return_value = ex

                            r = client.post(
                                "/api/positions/close",
                                headers={"Authorization": "Bearer test_token"},
                                json={"symbols": ["rb2605"], "password": "test123"},
                            )

        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["code"], 0)
        self.assertEqual(body["data"]["results"][0]["success"], True)
        self.assertEqual(body["data"]["results"][0]["message"], "平仓成功")
