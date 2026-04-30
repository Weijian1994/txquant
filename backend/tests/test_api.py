"""
关键接口集成测试（计划「测试（可选）」）：登录、strategies、回测提交。
"""
import pytest


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert "timestamp" in data


def test_login_success(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "Admin123456!"})
    assert r.status_code == 200
    data = r.json()
    assert data["code"] == 0
    assert "token" in (data.get("data") or {})


def test_login_fail(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "wrong12"})
    assert r.status_code == 200
    assert r.json().get("code") == 1003


def test_get_strategies(client, token):
    r = client.get("/api/strategies", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    data = r.json()
    assert data["code"] == 0
    assert "data" in data
    assert "symbols" in data["data"]


def test_engine_status_endpoint(client, token):
    r = client.get("/api/engine/status", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    data = r.json()
    assert data.get("status") in ["running", "stopped"]


def test_engine_diagnostics_endpoint(client, token):
    r = client.get("/api/engine/diagnostics", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    data = r.json()
    assert "engine_running" in data
    assert "strategy" in data
    assert "symbols" in data
    assert "real_trading_mode" in data
    assert "trade_arm_next_signal_open" in data
    assert "notes" in data


def test_engine_trade_arm_toggle(client, token):
    r0 = client.get("/api/engine/trade-arm", headers={"Authorization": f"Bearer {token}"})
    assert r0.status_code == 200
    assert "armed" in r0.json()

    r1 = client.post(
        "/api/engine/trade-arm",
        json={"armed": True, "password": "Admin123456!"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r1.status_code == 200
    assert r1.json().get("armed") is True

    r2 = client.get("/api/engine/trade-arm", headers={"Authorization": f"Bearer {token}"})
    assert r2.status_code == 200
    assert r2.json().get("armed") is True

    r3 = client.post(
        "/api/engine/trade-arm",
        json={"armed": False, "password": "Admin123456!"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r3.status_code == 200
    assert r3.json().get("armed") is False


def test_put_strategies(client, token):
    payload = {
        "config": {
            "symbols": [{"code": "rb2605", "market": "future", "liquidity": 1.0, "trend": 1.0, "volatility": 1.0, "enabled": True}],
            "risk": {"max_position_per_symbol": 10, "daily_loss_limit": 5000},
        },
        "password": "Admin123456!",
    }
    r = client.put("/api/strategies", json=payload, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["code"] == 0


def test_put_strategies_invalid_symbol(client, token):
    payload = {
        "config": {
            "symbols": [{"code": "invalid", "market": "future", "liquidity": 1.0, "trend": 1.0, "volatility": 1.0, "enabled": True}],
            "risk": {"max_position_per_symbol": 10, "daily_loss_limit": 5000},
        },
        "password": "Admin123456!",
    }
    r = client.put("/api/strategies", json=payload, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["code"] == 1001


def test_post_backtest(client, token):
    r = client.post(
        "/api/backtest",
        json={
            "symbols": ["rb2605"],
            "start_date": "2025-01-01",
            "end_date": "2025-01-10",
            "initial_capital": 100000,
            "password": "Admin123456!",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["code"] == 0
    assert "task_id" in (data.get("data") or {})


def test_get_backtest(client, token):
    # 先创建任务
    r0 = client.post(
        "/api/backtest",
        json={
            "symbols": ["rb2605"],
            "start_date": "2025-01-01",
            "end_date": "2025-01-10",
            "initial_capital": 100000,
            "password": "Admin123456!",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r0.json()["code"] == 0
    task_id = r0.json()["data"]["task_id"]
    # 再查询
    r = client.get(f"/api/backtest/{task_id}", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    data = r.json()
    assert data["code"] == 0
    assert data["data"]["status"] in ["running", "completed", "failed"]


def test_get_account_summary(client, token):
    r = client.get("/api/account/summary", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    data = r.json()
    assert data["code"] == 0
    assert "total_asset" in data["data"]
    assert "today_pnl" in data["data"]


def test_get_positions(client, token):
    r = client.get("/api/positions", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    data = r.json()
    assert data["code"] == 0
    assert isinstance(data["data"], list)


def test_get_trades_and_orders_v2_no_crash(client, token):
    r_trades = client.get("/api/trades", headers={"Authorization": f"Bearer {token}"})
    assert r_trades.status_code == 200
    j_trades = r_trades.json()
    assert j_trades.get("code") in [0, 1005, 1006]

    r_orders = client.get("/api/orders_v2", headers={"Authorization": f"Bearer {token}"})
    assert r_orders.status_code == 200
    j_orders = r_orders.json()
    assert j_orders.get("code") in [0, 1005, 1006]


def test_strategy_start_stop(client, token):
    # 启动策略
    r_start = client.post("/api/strategies/start-all", json={"password": "Admin123456!"}, headers={"Authorization": f"Bearer {token}"})
    assert r_start.status_code == 200
    assert r_start.json()["code"] == 0
    
    # 暂停策略
    r_pause = client.post("/api/strategies/pause-all", json={"password": "Admin123456!"}, headers={"Authorization": f"Bearer {token}"})
    assert r_pause.status_code == 200
    assert r_pause.json()["code"] == 0


def test_change_password(client, token):
    # 尝试修改密码
    r = client.put("/api/auth/password", json={"password": "Admin123456!", "old_pwd": "Admin123456!", "new_pwd": "newpassword123"}, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["code"] == 0
    
    # 用新密码登录
    r_login = client.post("/api/auth/login", json={"username": "admin", "password": "newpassword123"})
    assert r_login.status_code == 200
    assert r_login.json()["code"] == 0
    assert "token" in (r_login.json().get("data") or {})
    
    # 改回原密码
    r_revert = client.put("/api/auth/password", json={"password": "newpassword123", "old_pwd": "newpassword123", "new_pwd": "Admin123456!"}, headers={"Authorization": f"Bearer {r_login.json()['data']['token']}"})
    assert r_revert.status_code == 200
    assert r_revert.json()["code"] == 0


def test_stock_account_management(client, token):
    # 获取股票账户
    r_get = client.get("/api/account/stock", headers={"Authorization": f"Bearer {token}"})
    assert r_get.status_code == 200
    assert r_get.json()["code"] == 0
    
    # 保存股票账户
    payload = {
        "account_id": "12345678",
        "password": "Admin123456!",
        "broker_id": "720200",
        "mode": "sim",
        "login_pwd": "Admin123456!"
    }
    r_put = client.put("/api/account/stock", json=payload, headers={"Authorization": f"Bearer {token}"})
    assert r_put.status_code == 200
    assert r_put.json()["code"] == 0
    
    # 再次获取股票账户，验证保存成功
    r_get_again = client.get("/api/account/stock", headers={"Authorization": f"Bearer {token}"})
    assert r_get_again.status_code == 200
    assert r_get_again.json()["code"] == 0
    assert r_get_again.json()["data"]["account_id"] == "12345678"
    assert r_get_again.json()["data"]["broker_id"] == "720200"
    assert r_get_again.json()["data"]["mode"] == "sim"


def test_stock_account_test_connection(client, token):
    # 测试股票账户连接
    payload = {
        "account_id": "12345678",
        "password": "Admin123456!",
        "broker_id": "720200"
    }
    r = client.post("/api/account/stock/test", json=payload, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["code"] == 0


def test_stock_backtest(client, token):
    # 测试股票回测
    r = client.post(
        "/api/backtest",
        json={
            "symbols": ["600000"],  # 浦发银行
            "start_date": "2025-01-01",
            "end_date": "2025-01-10",
            "initial_capital": 100000,
            "password": "Admin123456!",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["code"] == 0
    assert "task_id" in (data.get("data") or {})
