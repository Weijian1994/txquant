"""测试平仓接口"""
import unittest
from unittest.mock import Mock, patch
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.db import get_db
from app.models.user import User
from app.models.position import Position, PositionDirection, PositionMarket
from app.schemas.common import ApiResponse

client = TestClient(app)


class TestPositionsClose(unittest.TestCase):
    """测试平仓接口"""
    
    def setUp(self):
        """设置测试环境"""
        # 创建测试用户
        self.test_user = User(
            id=1,
            username="testuser",
            password_hash="$2b$12$EixZaYVK1fsbw1ZfbX3OXePaWxn96p36WQoeG6Lruj3vjPGga31lW"  # 密码: test123
        )
        
        # 创建测试持仓
        self.test_position = Position(
            id=1,
            user_id=1,
            symbol="SHFE.rb2605",
            direction=PositionDirection.long,
            volume=1,
            entry_price=4000.0,
            current_price=3144.0,
            unrealized_pnl=-856.0,
            market=PositionMarket.future,
            mode="sim"
        )
    
    def test_close_positions_non_trading_day(self):
        """测试非交易日的平仓请求"""
        # 模拟非交易日（周六）
        with patch('datetime.datetime') as mock_datetime:
            mock_now = Mock()
            mock_now.weekday.return_value = 5  # 周六
            mock_datetime.now.return_value = mock_now
            
            # 模拟当前用户
            from app.core.deps import get_current_user
            app.dependency_overrides[get_current_user] = lambda: self.test_user
            
            # 模拟密码验证
            with patch('app.api.positions.verify_password', return_value=True):
                # 发送平仓请求
                response = client.post(
                    "/api/positions/close",
                    headers={"Authorization": "Bearer test_token"},
                    json={"symbols": ["rb2605"], "password": "test123"}
                )
                
                # 验证响应
                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertEqual(data["code"], 1006)
                self.assertEqual(data["msg"], "非交易日，无法平仓")
    
    def test_close_positions_non_trading_time(self):
        """测试非交易时间的平仓请求"""
        # 模拟非交易时间（13:00，螺纹钢交易时间是13:30开始）
        with patch('datetime.datetime') as mock_datetime:
            mock_now = Mock()
            mock_now.weekday.return_value = 0  # 周一
            mock_now.hour = 13
            mock_now.minute = 0
            mock_datetime.now.return_value = mock_now
            
            # 模拟数据库会话
            def override_get_db():
                db = Mock()
                db.query.return_value.filter.return_value.first.return_value = self.test_position
                return db
            
            app.dependency_overrides[get_db] = override_get_db
            
            # 模拟当前用户
            from app.core.deps import get_current_user
            app.dependency_overrides[get_current_user] = lambda: self.test_user
            
            # 模拟密码验证
            with patch('app.api.positions.verify_password', return_value=True):
                # 模拟执行器
                with patch('app.api.positions.get_future_executor') as mock_get_executor:
                    mock_executor = Mock()
                    mock_executor.connected = True
                    mock_get_executor.return_value = mock_executor
                    
                    # 发送平仓请求
                    response = client.post(
                        "/api/positions/close",
                        headers={"Authorization": "Bearer test_token"},
                        json={"symbols": ["rb2605"], "password": "test123"}
                    )
                    
                    # 验证响应
                    self.assertEqual(response.status_code, 200)
                    data = response.json()
                    self.assertEqual(data["code"], 0)
                    self.assertEqual(data["msg"], "success")
                    results = data["data"]["results"]
                    self.assertEqual(len(results), 1)
                    self.assertEqual(results[0]["symbol"], "rb2605")
                    self.assertEqual(results[0]["success"], False)
                    self.assertEqual(results[0]["message"], "非交易时间，无法平仓")
    
    def test_close_positions_position_not_exists(self):
        """测试持仓不存在的情况"""
        # 模拟交易时间
        with patch('datetime.datetime') as mock_datetime:
            mock_now = Mock()
            mock_now.weekday.return_value = 0  # 周一
            mock_now.hour = 14
            mock_now.minute = 0
            mock_datetime.now.return_value = mock_now
            
            # 模拟数据库会话（持仓不存在）
            def override_get_db():
                db = Mock()
                db.query.return_value.filter.return_value.first.return_value = None
                return db
            
            app.dependency_overrides[get_db] = override_get_db
            
            # 模拟当前用户
            from app.core.deps import get_current_user
            app.dependency_overrides[get_current_user] = lambda: self.test_user
            
            # 模拟密码验证
            with patch('app.api.positions.verify_password', return_value=True):
                # 发送平仓请求
                response = client.post(
                    "/api/positions/close",
                    headers={"Authorization": "Bearer test_token"},
                    json={"symbols": ["rb2605"], "password": "test123"}
                )
                
                # 验证响应
                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertEqual(data["code"], 0)
                self.assertEqual(data["msg"], "success")
                results = data["data"]["results"]
                self.assertEqual(len(results), 1)
                self.assertEqual(results[0]["symbol"], "rb2605")
                self.assertEqual(results[0]["success"], False)
                self.assertEqual(results[0]["message"], "持仓不存在")
    
    def test_close_positions_executor_not_connected(self):
        """测试执行器未连接的情况"""
        # 模拟交易时间
        with patch('datetime.datetime') as mock_datetime:
            mock_now = Mock()
            mock_now.weekday.return_value = 0  # 周一
            mock_now.hour = 14
            mock_now.minute = 0
            mock_datetime.now.return_value = mock_now
            
            # 模拟数据库会话
            def override_get_db():
                db = Mock()
                # 模拟查询Position
                def mock_query(*args):
                    mock_query_obj = Mock()
                    # 检查是否是查询FutureAccount
                    if args and hasattr(args[0], '__name__') and args[0].__name__ == "FutureAccount":
                        mock_query_obj.filter.return_value.first.return_value = None
                    else:
                        # 对于其他查询（包括Position查询），返回一个具有正确属性的对象
                        # 创建一个普通对象，而不是Mock对象
                        class PositionObject:
                            def __init__(self):
                                self.id = 1
                                self.user_id = 1
                                self.symbol = "SHFE.rb2605"
                                self.direction = "long"
                                self.volume = 1
                                self.entry_price = 4000.0
                                self.current_price = 3144.0
                                self.unrealized_pnl = -856.0
                                self.mode = "sim"
                        
                        position_obj = PositionObject()
                        # 为market属性创建一个带有value属性的对象
                        class MarketObject:
                            @property
                            def value(self):
                                return "future"
                        
                        position_obj.market = MarketObject()
                        mock_query_obj.filter.return_value.first.return_value = position_obj
                    return mock_query_obj
                db.query = mock_query
                return db
            
            app.dependency_overrides[get_db] = override_get_db
            
            # 模拟当前用户
            from app.core.deps import get_current_user
            app.dependency_overrides[get_current_user] = lambda: self.test_user
            
            # 模拟密码验证
            with patch('app.api.positions.verify_password', return_value=True):
                # 模拟执行器（未连接）
                with patch('app.api.positions.get_future_executor') as mock_get_executor:
                    mock_executor = Mock()
                    mock_executor.connected = False
                    mock_get_executor.return_value = mock_executor
                    
                    # 发送平仓请求
                    response = client.post(
                        "/api/positions/close",
                        headers={"Authorization": "Bearer test_token"},
                        json={"symbols": ["rb2605"], "password": "test123"}
                    )
                    
                    # 验证响应
                    self.assertEqual(response.status_code, 200)
                    data = response.json()
                    self.assertEqual(data["code"], 0)
                    self.assertEqual(data["msg"], "success")
                    results = data["data"]["results"]
                    self.assertEqual(len(results), 1)
                    self.assertEqual(results[0]["symbol"], "rb2605")
                    self.assertEqual(results[0]["success"], False)
                    self.assertEqual(results[0]["message"], "平仓失败")
    
    def test_close_positions_success(self):
        """测试正常交易时间的平仓操作"""
        # 模拟交易时间
        with patch('datetime.datetime') as mock_datetime:
            mock_now = Mock()
            mock_now.weekday.return_value = 0  # 周一
            mock_now.hour = 14
            mock_now.minute = 0
            mock_datetime.now.return_value = mock_now
            
            # 模拟数据库会话
            def override_get_db():
                db = Mock()
                db.query.return_value.filter.return_value.first.return_value = self.test_position
                return db
            
            app.dependency_overrides[get_db] = override_get_db
            
            # 模拟当前用户
            from app.core.deps import get_current_user
            app.dependency_overrides[get_current_user] = lambda: self.test_user
            
            # 模拟密码验证
            with patch('app.api.positions.verify_password', return_value=True):
                # 模拟执行器
                with patch('app.api.positions.get_future_executor') as mock_get_executor:
                    mock_executor = Mock()
                    mock_executor.connected = True
                    # 模拟平仓成功
                    mock_order = Mock()
                    mock_order.order_id = "test_order_123"
                    mock_executor.close_position.return_value = mock_order
                    mock_get_executor.return_value = mock_executor
                    
                    # 发送平仓请求
                    response = client.post(
                        "/api/positions/close",
                        headers={"Authorization": "Bearer test_token"},
                        json={"symbols": ["rb2605"], "password": "test123"}
                    )
                    
                    # 验证响应
                    self.assertEqual(response.status_code, 200)
                    data = response.json()
                    self.assertEqual(data["code"], 0)
                    self.assertEqual(data["msg"], "success")
                    results = data["data"]["results"]
                    self.assertEqual(len(results), 1)
                    self.assertEqual(results[0]["symbol"], "rb2605")
                    self.assertEqual(results[0]["success"], True)
                    self.assertEqual(results[0]["order_id"], "test_order_123")
                    self.assertEqual(results[0]["message"], "平仓成功")
    
    def tearDown(self):
        """清理测试环境"""
        app.dependency_overrides.clear()


if __name__ == "__main__":
    unittest.main()
