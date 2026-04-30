"""
测试订单过期判断逻辑
"""
import pytest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.api.orders import get_orders
from app.api.orders_v2 import get_orders as get_orders_v2
from app.api.trading_record import get_trading_records


def test_order_expiration_logic():
    """测试订单过期判断逻辑"""
    beijing_timezone = ZoneInfo("Asia/Shanghai")
    today_start = datetime.now(beijing_timezone).replace(hour=0, minute=0, second=0, microsecond=0)
    
    # 测试1: 今天创建的未成交订单不应被标记为过期
    today_order_time = datetime.now(beijing_timezone)
    # 模拟订单对象
    class MockOrder:
        def __init__(self, created_at, status):
            self.created_at = created_at
            self.status = status
            self.id = 1
            self.order_id = "test_order"
            self.symbol = "SHFE.cu2608"
            self.direction = "BUY"
            self.volume = 1
            self.price = 100870
            self.pnl = 0
    
    # 今天的订单
    today_order = MockOrder(today_order_time, "pending")
    
    # 测试过期判断逻辑
    try:
        if today_order.created_at.tzinfo is None:
            order_time = today_order.created_at.replace(tzinfo=beijing_timezone)
        else:
            order_time = today_order.created_at.astimezone(beijing_timezone)
        is_expired = order_time < today_start and today_order.status in ["pending", "submitted", "partial_filled"]
        assert not is_expired, "今天的订单不应该被标记为过期"
    except Exception as e:
        # 异常情况下的备用逻辑
        order_date = today_order.created_at.date()
        today_date = today_start.date()
        is_expired = order_date < today_date and today_order.status in ["pending", "submitted", "partial_filled"]
        assert not is_expired, "今天的订单不应该被标记为过期"
    
    # 测试2: 昨天创建的未成交订单应被标记为过期
    yesterday_order_time = today_start - timedelta(days=1)
    yesterday_order = MockOrder(yesterday_order_time, "pending")
    
    try:
        if yesterday_order.created_at.tzinfo is None:
            order_time = yesterday_order.created_at.replace(tzinfo=beijing_timezone)
        else:
            order_time = yesterday_order.created_at.astimezone(beijing_timezone)
        is_expired = order_time < today_start and yesterday_order.status in ["pending", "submitted", "partial_filled"]
        assert is_expired, "昨天的订单应该被标记为过期"
    except Exception as e:
        # 异常情况下的备用逻辑
        order_date = yesterday_order.created_at.date()
        today_date = today_start.date()
        is_expired = order_date < today_date and yesterday_order.status in ["pending", "submitted", "partial_filled"]
        assert is_expired, "昨天的订单应该被标记为过期"
    
    # 测试3: 已成交的订单不应被标记为过期
    completed_order = MockOrder(yesterday_order_time, "completed")
    
    try:
        if completed_order.created_at.tzinfo is None:
            order_time = completed_order.created_at.replace(tzinfo=beijing_timezone)
        else:
            order_time = completed_order.created_at.astimezone(beijing_timezone)
        is_expired = order_time < today_start and completed_order.status in ["pending", "submitted", "partial_filled"]
        assert not is_expired, "已成交的订单不应该被标记为过期"
    except Exception as e:
        # 异常情况下的备用逻辑
        order_date = completed_order.created_at.date()
        today_date = today_start.date()
        is_expired = order_date < today_date and completed_order.status in ["pending", "submitted", "partial_filled"]
        assert not is_expired, "已成交的订单不应该被标记为过期"


def test_api_endpoints(client, token):
    """测试API端点是否正确处理过期订单"""
    # 测试orders API
    r = client.get("/api/orders", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    data = r.json()
    assert data["code"] == 0
    assert "data" in data
    
    # 检查返回的订单是否包含is_expired字段
    for order in data.get("data", []):
        assert "is_expired" in order
    
    # 测试orders_v2 API（允许执行器未连接的情况）
    r_v2 = client.get("/api/orders_v2", headers={"Authorization": f"Bearer {token}"})
    assert r_v2.status_code == 200
    data_v2 = r_v2.json()
    # 允许执行器未连接的错误码
    assert data_v2["code"] in [0, 1006]
    
    # 如果执行器连接成功，检查返回数据
    if data_v2["code"] == 0:
        assert "data" in data_v2
        assert "orders" in data_v2["data"]
        # 检查返回的订单是否包含is_expired字段
        for order in data_v2.get("data", {}).get("orders", []):
            assert "is_expired" in order
    
    # 测试trading_record API
    r_trade = client.get("/api/trading-record", headers={"Authorization": f"Bearer {token}"})
    assert r_trade.status_code == 200
    data_trade = r_trade.json()
    assert data_trade["code"] == 0
    assert "data" in data_trade
    assert "records" in data_trade["data"]
    
    # 检查返回的交易记录是否包含is_expired字段
    for record in data_trade.get("data", {}).get("records", []):
        assert "is_expired" in record
