#!/usr/bin/env python3
"""
期货交易执行器模块
"""
import time
import logging
import os
import asyncio
import traceback
from datetime import datetime
from typing import Dict, List, Optional, Any
from types import SimpleNamespace

# 尝试导入TQSDK
TQSDK_AVAILABLE = False
try:
    from tqsdk import TqApi, TqAuth, TqAccount
    TQSDK_AVAILABLE = True
except ImportError:
    logging.error("TQSDK 未安装，期货交易功能将不可用")

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class FutureExecutor:
    """期货交易执行器"""
    
    def __init__(self):
        """初始化期货执行器"""
        self.api = None
        self.connected = False
        self.is_sim = True  # 默认使用模拟盘
        self.orders = {}  # 存储订单
        self.positions = {}  # 存储持仓
        self._last_connect_time = 0
        self._reconnect_interval = 5  # 连接间隔（秒）
        self._last_order_time = 0  # 上次下单时间
        self._today_orders = 0  # 今日订单数
        self._max_trades_per_second = 5  # 每秒最大交易次数
        self._max_trades_per_day = 1000  # 每日最大交易次数
        self._night_position_limit = 10  # 夜盘最大持仓手数
    
    def is_healthy(self):
        """检查连接是否健康"""
        if not self.connected or not self.api:
            return False
        
        try:
            # 尝试获取账户信息来验证连接
            account = self.api.get_account()
            return account is not None
        except Exception:
            return False

    def connect(self, account_id: str = None, password: str = None, is_sim: bool = True, future_company: str = None):
        """连接到交易接口"""
        if not TQSDK_AVAILABLE:
            logger.error("TQSDK 未安装，无法连接")
            return False
        
        # 检查连接频率，避免频繁连接 (如果当前是断开状态，允许立即重连)
        current_time = time.time()
        if self.connected and current_time - self._last_connect_time < self._reconnect_interval:
            logger.warning("连接过于频繁，且当前已连接，请稍后再试")
            return True
        
        try:
            # 如果已经连接且健康，则直接返回
            if self.connected and self.is_healthy():
                return True

            if self.api:
                self.disconnect()
            
            # 保存交易模式
            self.is_sim = is_sim
            
            # 优先使用传入参数，否则使用配置文件的账号和密码
            from app.config import settings
            final_account_id = account_id or settings.future_sim_account_id
            final_password = password or settings.future_sim_password
            
            if not final_account_id or not final_password:
                logger.error("未提供 TQSDK 账号或密码")
                return False
                
            logger.info(f"正在使用账号连接 TQSDK: {final_account_id}")
            
            # 禁用TQSDK日志，减少资源消耗
            import os
            os.environ['TQSDK_LOG_LEVEL'] = 'ERROR'
            
            # 强制禁用代理，避免沙箱环境网络干扰
            os.environ['HTTP_PROXY'] = ''
            os.environ['HTTPS_PROXY'] = ''
            os.environ['http_proxy'] = ''
            os.environ['https_proxy'] = ''
            
            # 连接交易接口
            start_connect_time = time.time()
            
            # 根据交易模式选择连接方式
            if is_sim:
                # 模拟盘：使用 TqAuth
                logger.info(f"开始建立 TQSDK 模拟盘连接 (账号: {final_account_id})...")
                self.api = TqApi(auth=TqAuth(final_account_id, final_password))
            else:
                # 实盘：使用 TqAccount
                logger.info(f"开始建立 TQSDK 实盘连接 (账号: {final_account_id})...")
                # 优先使用传入的期货公司名称，否则使用配置文件的
                tq_future_company = future_company or settings.tq_future_company
                tq_auth_username = settings.tq_auth_username
                tq_auth_password = settings.tq_auth_password
                
                if not tq_future_company:
                    error_msg = f"期货公司名称不能为空，请检查配置或传入参数"
                    logger.error(error_msg)
                    raise ValueError(error_msg)
                
                # 检查期货公司名称格式
                if not tq_future_company.startswith('H'):
                    logger.warning(f"期货公司名称可能格式不正确，TQSDK推荐格式为'H+期货公司名称'，如'H徽商期货'")
                
                if not tq_auth_username:
                    error_msg = "快期认证用户名不能为空"
                    logger.error(error_msg)
                    raise ValueError(error_msg)
                
                if not tq_auth_password:
                    error_msg = "快期认证密码不能为空"
                    logger.error(error_msg)
                    raise ValueError(error_msg)
                
                # 创建 TqAccount 和 TqAuth
                tq_account = TqAccount(tq_future_company, final_account_id, final_password)
                tq_auth = TqAuth(tq_auth_username, tq_auth_password)
                
                # 添加重试机制，最多尝试3次
                max_retries = 3
                for retry in range(max_retries):
                    try:
                        # 使用 TqAccount 连接实盘
                        self.api = TqApi(tq_account, auth=tq_auth, web_gui=False)
                        break
                    except Exception as e:
                        # 处理 TqAccount 特有的异常
                        error_msg = str(e)
                        if "期货公司" in error_msg:
                            logger.error(f"期货公司配置错误: {error_msg}")
                            logger.error(f"请检查期货公司名称格式是否正确，TQSDK格式应为'H+期货公司名称'，如'H徽商期货'")
                        elif "账户" in error_msg or "密码" in error_msg:
                            logger.error(f"账户验证失败: {error_msg}")
                            logger.error(f"请检查账号、密码和快期认证信息是否正确")
                        elif "网络" in error_msg or "连接" in error_msg:
                            logger.error(f"网络连接失败: {error_msg}")
                            logger.error(f"请检查网络连接和防火墙设置")
                        else:
                            logger.error(f"连接实盘失败: {error_msg}")
                        
                        if retry < max_retries - 1:
                            logger.warning(f"连接实盘失败，第 {retry + 1} 次重试")
                            time.sleep(2)  # 等待2秒后重试
                        else:
                            logger.error(f"连接实盘失败，已尝试 {max_retries} 次")
                            raise
            
            # 更新 TQSDK 状态到 Redis
            try:
                from app.core.cache import cache
                cache.set("service:status:tqsdk", "connected", expire=30)
            except Exception:
                pass

            # 量化验证：测量握手耗时
            handshake_duration = time.time() - start_connect_time
            logger.info(f"TQSDK 握手成功！耗时: {handshake_duration:.2f}s (目标 < 30s)")
            self.connected = True
            
            if handshake_duration > 30:
                logger.warning(f"警告：连接耗时过长，可能存在网络阻塞。")
            
            self._last_connect_time = current_time
            logger.info(f"期货执行器连接成功, 账号: {final_account_id}, 模式: {'模拟盘' if is_sim else '实盘'}")
            return True
        except Exception as e:
            logger.error(f"连接失败: {e}")
            import traceback
            logger.error(traceback.format_exc())
            # 更新 TQSDK 状态到 Redis
            try:
                from app.core.cache import cache
                cache.set("service:status:tqsdk", "error", expire=30)
            except Exception:
                pass
            self.connected = False
            self.api = None
            self._last_connect_time = current_time
            return False
    
    def disconnect(self):
        """断开连接"""
        if self.api:
            try:
                self.api.close()
                logger.info("期货执行器已断开连接")
            except Exception as e:
                logger.warning(f"断开连接时出错: {e}")
            self.api = None
        self.connected = False
        self.is_sim = True  # 重置为默认值
        self.orders.clear()
        self.positions.clear()
    
    def reconnect(self, max_attempts=3, delay=2):
        """重新连接到交易接口
        
        Args:
            max_attempts: 最大尝试次数
            delay: 每次尝试之间的延迟（秒）
            
        Returns:
            bool: 是否连接成功
        """
        for attempt in range(max_attempts):
            try:
                logger.info(f"尝试重新连接，第 {attempt + 1}/{max_attempts} 次")
                # 先断开现有连接
                self.disconnect()
                # 延迟后重新连接
                time.sleep(delay)
                # 调用实际的连接方法，使用配置文件的账号和密码
                from app.config import settings
                success = self.connect(
                    account_id=settings.future_sim_account_id,
                    password=settings.future_sim_password,
                    is_sim=True
                )
                if success:
                    logger.info("重新连接成功")
                    return True
            except Exception as e:
                logger.error(f"重新连接失败: {e}")
                if attempt < max_attempts - 1:
                    logger.info(f"{delay}秒后重试...")
                    time.sleep(delay)
        
        logger.error("达到最大尝试次数，连接失败")
        self.connected = False
        return False
    
    def get_account(self):
        """获取账户信息"""
        if not self.connected or not self.api:
            logger.error("未连接到交易接口")
            return None
        
        try:
            # 获取账户信息
            account = self.api.get_account()
            return account
        except Exception as e:
            logger.error(f"获取账户信息失败: {e}")
            return None
    
    def get_positions(self):
        """获取持仓信息"""
        if not self.connected or not self.api:
            logger.error("未连接到交易接口")
            return {}
        
        try:
            # 获取持仓信息（TQSDK的方法名是get_position）
            positions = self.api.get_position()
            
            # 处理TQSDK返回的持仓格式
            if isinstance(positions, dict):
                # 保存到实例变量
                self.positions = positions
                logger.info(f"获取到 {len(positions)} 个持仓")
                return positions
            else:
                # 处理Entity对象
                logger.warning(f"TQSDK返回的持仓格式是Entity: {type(positions)}")
                # 创建一个空字典
                positions_dict = {}
                # 检查Entity对象是否有持仓数据
                if hasattr(positions, '__dict__'):
                    # 尝试获取持仓数据
                    for key, value in positions.__dict__.items():
                        # 跳过私有属性
                        if not key.startswith('_'):
                            # 检查value是否是持仓对象
                            if hasattr(value, 'pos_long') or hasattr(value, 'pos_short'):
                                positions_dict[key] = value
                logger.info(f"获取到 {len(positions_dict)} 个持仓")
                return positions_dict
        except Exception as e:
            logger.error(f"获取持仓信息失败: {e}")
            return {}
    
    def get_orders(self):
        """获取订单信息"""
        if not self.connected or not self.api:
            logger.error("未连接到交易接口")
            return {}
        
        try:
            # 获取订单信息（TQSDK的方法名是get_order）
            orders = self.api.get_order()
            
            # 处理TQSDK返回的订单格式
            if isinstance(orders, dict):
                # 保存到实例变量
                self.orders = orders
                logger.info(f"获取到 {len(orders)} 个订单")
                return orders
            else:
                # 处理Entity对象
                logger.warning(f"TQSDK返回的订单格式是Entity: {type(orders)}")
                # 创建一个空字典
                orders_dict = {}
                # 检查Entity对象是否有订单数据
                if hasattr(orders, '__dict__'):
                    # 尝试获取订单数据
                    for key, value in orders.__dict__.items():
                        # 跳过私有属性
                        if not key.startswith('_'):
                            # 检查value是否是订单对象
                            if hasattr(value, 'order_id') or hasattr(value, 'status'):
                                orders_dict[key] = value
                logger.info(f"获取到 {len(orders_dict)} 个订单")
                return orders_dict
        except Exception as e:
            logger.error(f"获取订单信息失败: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return {}

    def get_trades(self):
        """获取成交信息"""
        if not self.connected or not self.api:
            logger.error("未连接到交易接口")
            return {}

        def _parse_dt(value) -> datetime:
            if isinstance(value, datetime):
                return value
            if isinstance(value, (int, float)):
                ts = float(value)
                if ts > 1e18:
                    ts = ts / 1e9
                elif ts > 1e15:
                    ts = ts / 1e6
                elif ts > 1e12:
                    ts = ts / 1e3
                return datetime.fromtimestamp(ts)
            if isinstance(value, str):
                try:
                    return datetime.fromisoformat(value.replace("Z", "+00:00"))
                except Exception:
                    pass
                try:
                    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
                except Exception:
                    pass
            return datetime.now()

        def _to_trade_ns(trade_id: str, t: Any) -> Any:
            exchange_id = getattr(t, "exchange_id", None)
            instrument_id = getattr(t, "instrument_id", None)
            symbol = getattr(t, "symbol", None)
            if not symbol and exchange_id and instrument_id:
                symbol = f"{exchange_id}.{instrument_id}"
            if not symbol and instrument_id:
                symbol = str(instrument_id)
            if not symbol:
                symbol = ""

            trade_time = getattr(t, "trade_time", None)
            if trade_time is None:
                trade_time = getattr(t, "datetime", None)
            if trade_time is None:
                trade_time = getattr(t, "trade_date_time", None)

            fee = getattr(t, "fee", None)
            if fee is None:
                fee = getattr(t, "commission", 0.0)

            return SimpleNamespace(
                trade_id=str(getattr(t, "trade_id", trade_id)),
                symbol=symbol,
                direction=getattr(t, "direction", ""),
                offset=getattr(t, "offset", ""),
                price=float(getattr(t, "price", 0.0) or 0.0),
                volume=float(getattr(t, "volume", 0) or 0),
                trade_time=_parse_dt(trade_time),
                fee=float(fee or 0.0),
                order_id=str(getattr(t, "order_id", "") or ""),
            )

        try:
            trades = None
            if hasattr(self.api, "get_trade"):
                try:
                    trades = self.api.get_trade()
                except Exception:
                    trades = None

            if trades is None:
                try:
                    account = self.api.get_account()
                    trades = getattr(account, "trades", None)
                except Exception:
                    trades = None

            if trades is None:
                return {}

            if isinstance(trades, dict):
                result = {}
                for tid, t in trades.items():
                    ns = _to_trade_ns(str(tid), t)
                    symbol_key = ns.symbol.split(".")[-1] if ns.symbol else ""
                    result.setdefault(symbol_key, []).append(ns)
                return result

            trades_dict = {}
            if hasattr(trades, "__dict__"):
                for key, value in trades.__dict__.items():
                    if key.startswith("_"):
                        continue
                    if hasattr(value, "trade_id") or hasattr(value, "price") or hasattr(value, "volume"):
                        trades_dict[key] = value

            result = {}
            for tid, t in trades_dict.items():
                ns = _to_trade_ns(str(tid), t)
                symbol_key = ns.symbol.split(".")[-1] if ns.symbol else ""
                result.setdefault(symbol_key, []).append(ns)
            return result
        except Exception as e:
            logger.error(f"获取成交信息失败: {e}")
            logger.error(traceback.format_exc())
            return {}
    
    def download_orders(self, start_date, end_date):
        """下载历史订单记录
        
        Args:
            start_date: 开始日期，格式为"YYYY-MM-DD"
            end_date: 结束日期，格式为"YYYY-MM-DD"
        
        Returns:
            下载的订单记录列表
        """
        try:
            from tqsdk import TqDownloader
            
            # 创建下载器
            downloader = TqDownloader(self.api, "downloads")
            
            # 下载订单记录
            orders = downloader.download_orders(start_date, end_date)
            logger.info(f"下载到 {len(orders)} 条历史订单记录")
            return orders
        except Exception as e:
            logger.error(f"下载历史订单记录失败: {e}")
            return []
    
    def _check_order_rate_limit(self):
        """检查交易频率限制"""
        current_time = time.time()
        
        # 检查每秒交易频率
        time_since_last_order = current_time - self._last_order_time
        if time_since_last_order < 1.0 / self._max_trades_per_second:
            logger.warning(f"交易频率过高，已限制 (每秒最多 {self._max_trades_per_second} 次)")
            return False
        
        # 检查每日交易次数
        if self._today_orders >= self._max_trades_per_day:
            logger.warning(f"每日交易次数已达上限 ({self._max_trades_per_day} 次)")
            return False
        
        # 更新订单时间和计数
        self._last_order_time = current_time
        self._today_orders += 1
        return True
    
    def _check_night_trading_limit(self, symbol, volume, direction, offset):
        """检查夜盘交易限制"""
        # 检查是否是夜盘时间
        from app.services.trading_rules import TradingRules
        if TradingRules.is_night_trading():
            # 计算当前持仓
            current_position = 0
            if symbol in self.positions:
                pos = self.positions[symbol]
                if direction == 'BUY':
                    # 使用TQSDK的pos_long属性
                    current_position = getattr(pos, 'pos_long', 0)
                else:
                    # 使用TQSDK的pos_short属性
                    current_position = getattr(pos, 'pos_short', 0)
            
            # 检查夜盘持仓限制
            if current_position + volume > self._night_position_limit:
                logger.warning(f"夜盘持仓超过限制 (最大 {self._night_position_limit} 手)")
                return False
        return True
    
    def _is_trading_time(self, symbol):
        """检查是否是交易时间"""
        from app.services.trading_rules import TradingRules
        return not TradingRules.is_market_closed()
    
    def place_order(self, symbol: str, direction: str, offset: str, volume: int, price: float = None, timeout: int = 30, max_retries: int = 3):
        """下单
        
        Args:
            symbol: 合约代码
            direction: 买卖方向 ('BUY' 或 'SELL')
            offset: 开平方向 ('OPEN' 或 'CLOSE' 或 'CLOSE_TODAY' 或 'CLOSE_YESTERDAY')
            volume: 下单数量
            price: 下单价格，None表示市价单
            timeout: 超时时间（秒）
            max_retries: 最大重试次数
        
        Returns:
            订单对象或None
        """
        if not self.connected or not self.api:
            logger.error("未连接到交易接口")
            return None
        
        # 检查交易时间
        from app.config import settings
        if settings.enable_trading_day_check and not self._is_trading_time(symbol):
            logger.error("当前不在交易时间内")
            return None
        else:
            # 测试模式：跳过交易时间检查
            logger.info("测试模式：跳过交易时间检查")
        
        # 检查交易频率限制
        if not self._check_order_rate_limit():
            logger.error("交易频率超出限制")
            return None
        
        # 检查夜盘持仓限制
        if not self._check_night_trading_limit(symbol, volume, direction, offset):
            logger.error("夜盘持仓超出限制")
            return None
        
        for retry in range(max_retries):
            try:
                logger.info(f"下单: {direction} {offset} {symbol} {volume}手，价格: {price or '市价'}")
                
                # 下单
                if price:
                    # 限价单
                    order = self.api.insert_order(
                        symbol=symbol,
                        direction=direction,
                        offset=offset,
                        volume=volume,
                        limit_price=price
                    )
                else:
                    # 市价单
                    order = self.api.insert_order(
                        symbol=symbol,
                        direction=direction,
                        offset=offset,
                        volume=volume
                    )
                
                # 等待订单成交或超时
                start_time = time.time()
                while time.time() - start_time < timeout:
                    self.api.wait_update()
                    if order.status == 'FINISHED':
                        logger.info(f"订单已成交: {order.order_id}")
                        break
                
                # 保存订单
                self.orders[order.order_id] = order
                return order
            except Exception as e:
                logger.error(f"下单失败: {e}")
                if retry < max_retries - 1:
                    logger.info(f"{retry + 1}秒后重试...")
                    time.sleep(1)
                else:
                    logger.error(f"下单失败，已尝试 {max_retries} 次")
        
        return None
    
    def cancel_order(self, order_id: str):
        """撤单
        
        Args:
            order_id: 订单ID
        
        Returns:
            bool: 是否撤单成功
        """
        if not self.connected or not self.api:
            logger.error("未连接到交易接口")
            return False
        
        # 检查交易频率限制
        if not self._check_order_rate_limit():
            logger.error("交易频率超出限制")
            return False
        
        try:
            # 检查订单是否存在
            if order_id not in self.orders:
                logger.error(f"订单不存在: {order_id}")
                return False
            
            order = self.orders[order_id]
            logger.info(f"撤单: {order_id}")
            
            # 撤单
            self.api.cancel_order(order)
            
            # 等待撤单完成
            start_time = time.time()
            timeout = 10
            while time.time() - start_time < timeout:
                self.api.wait_update()
                if order.status == 'CANCELLED':
                    logger.info(f"撤单成功: {order_id}")
                    return True
            
            logger.warning(f"撤单超时: {order_id}")
            return False
        except Exception as e:
            logger.error(f"撤单失败: {e}")
            if logger.isEnabledFor(logging.DEBUG):
                logger.debug(traceback.format_exc())
            return False
    
    def _execute_close_order(self, symbol: str, trade_direction: str, offset: str, volume: int, price: float, timeout: int, order_id: str = None) -> object:
        """执行平仓订单
        
        Args:
            symbol: 合约代码
            trade_direction: 交易方向 ('BUY' 或 'SELL')
            offset: 开平方向 ('CLOSE')
            volume: 平仓数量
            price: 平仓价格，None表示市价单
            timeout: 超时时间（秒）
            order_id: 订单ID，用于日志记录
        
        Returns:
            订单对象或None
        """
        if order_id:
            logger.info(f"按订单ID平仓: {trade_direction} {offset} {symbol} {volume}手，订单ID: {order_id}")
        else:
            logger.info(f"平仓: {trade_direction} {offset} {symbol} {volume}手")
        
        # 下单平仓
        return self.place_order(
            symbol=symbol,
            direction=trade_direction,
            offset=offset,
            volume=volume,
            price=price,
            timeout=timeout
        )
    
    def close_position(self, symbol: str, direction: str = None, volume: int = None, price: float = None, timeout: int = 30):
        """平仓
        
        Args:
            symbol: 合约代码
            direction: 持仓方向 ('long' 或 'short')，None表示自动检测
            volume: 平仓数量，None表示全部平仓
            price: 平仓价格，None表示市价单
            timeout: 超时时间（秒）
        
        Returns:
            订单对象或None
        """
        # 参数验证
        if not symbol or not isinstance(symbol, str):
            logger.error("合约代码无效")
            return None
        
        if direction and direction not in ['long', 'short']:
            logger.error(f"无效的平仓方向: {direction}")
            return None
        
        if volume is not None and (not isinstance(volume, (int, float)) or volume <= 0):
            logger.error(f"无效的平仓数量: {volume}")
            return None
        
        if price is not None and (not isinstance(price, (int, float)) or price <= 0):
            logger.error(f"无效的平仓价格: {price}")
            return None
        
        if not isinstance(timeout, int) or timeout <= 0:
            logger.error(f"无效的超时时间: {timeout}")
            return None
        
        if not self.connected or not self.api:
            logger.error("未连接到交易接口")
            return None
        
        try:
            # 获取持仓
            positions = self.get_positions()
            if not positions:
                logger.error("获取持仓失败")
                return None
            
            if symbol not in positions:
                logger.error(f"无持仓: {symbol}")
                return None
            
            position = positions[symbol]
            
            # 确定平仓方向和数量
            # 使用TQSDK的Position对象属性
            pos_long = getattr(position, 'pos_long', 0)
            pos_short = getattr(position, 'pos_short', 0)
            
            if direction == 'long' and pos_long > 0:
                # 平多仓
                trade_direction = 'SELL'
                close_volume = volume or pos_long
                # 确保平仓数量不超过持仓数量
                close_volume = min(int(close_volume), pos_long)
                offset = 'CLOSE'
            elif direction == 'short' and pos_short > 0:
                # 平空仓
                trade_direction = 'BUY'
                close_volume = volume or pos_short
                # 确保平仓数量不超过持仓数量
                close_volume = min(int(close_volume), pos_short)
                offset = 'CLOSE'
            elif direction is None:
                # 自动检测方向
                if pos_long > 0:
                    # 平多仓
                    trade_direction = 'SELL'
                    close_volume = volume or pos_long
                    # 确保平仓数量不超过持仓数量
                    close_volume = min(int(close_volume), pos_long)
                    offset = 'CLOSE'
                elif pos_short > 0:
                    # 平空仓
                    trade_direction = 'BUY'
                    close_volume = volume or pos_short
                    # 确保平仓数量不超过持仓数量
                    close_volume = min(int(close_volume), pos_short)
                    offset = 'CLOSE'
                else:
                    logger.error(f"无持仓可平: {symbol}")
                    return None
            else:
                logger.error(f"指定方向 {direction} 无持仓可平: {symbol}")
                return None
            
            # 确保平仓数量为正整数
            if close_volume <= 0:
                logger.error(f"无效的平仓数量: {close_volume}")
                return None
            
            # 执行平仓订单
            return self._execute_close_order(
                symbol=symbol,
                trade_direction=trade_direction,
                offset=offset,
                volume=close_volume,
                price=price,
                timeout=timeout
            )
        except Exception as e:
            logger.error(f"平仓失败: {e}")
            return None
    
    def close_order(self, order_id: str, volume: int = None, price: float = None, timeout: int = 30):
        """根据订单ID平仓
        
        Args:
            order_id: 开仓订单ID
            volume: 平仓数量，None表示全部平仓
            price: 平仓价格，None表示市价单
            timeout: 超时时间（秒）
        
        Returns:
            订单对象或None
        """
        # 参数验证
        if not order_id or not isinstance(order_id, str):
            logger.error("订单ID无效")
            return None
        
        if volume is not None and (not isinstance(volume, (int, float)) or volume <= 0):
            logger.error(f"无效的平仓数量: {volume}")
            return None
        
        if price is not None and (not isinstance(price, (int, float)) or price <= 0):
            logger.error(f"无效的平仓价格: {price}")
            return None
        
        if not isinstance(timeout, int) or timeout <= 0:
            logger.error(f"无效的超时时间: {timeout}")
            return None
        
        if not self.connected or not self.api:
            logger.error("未连接到交易接口")
            return None
        
        try:
            # 获取订单信息
            orders = self.get_orders()
            if not orders:
                logger.error("获取订单失败")
                return None
            
            if order_id not in orders:
                logger.error(f"订单不存在: {order_id}")
                return None
            
            order = orders[order_id]
            symbol = getattr(order, 'symbol', getattr(order, 'instrument_id', None))
            if not symbol:
                logger.error(f"订单 {order_id} 无合约代码")
                return None
            
            # 确定平仓方向
            direction = getattr(order, 'direction', 'buy')
            if direction.lower() == 'buy':
                # 多头开仓，需要空头平仓
                trade_direction = 'SELL'
                offset = 'CLOSE'
            elif direction.lower() == 'sell':
                # 空头开仓，需要多头平仓
                trade_direction = 'BUY'
                offset = 'CLOSE'
            else:
                logger.error(f"订单 {order_id} 方向无效: {direction}")
                return None
            
            # 确定平仓数量
            order_volume = getattr(order, 'volume', 0)
            if order_volume <= 0:
                logger.error(f"订单 {order_id} 数量无效: {order_volume}")
                return None
            
            trade_volume = volume or order_volume
            # 确保平仓数量不超过订单数量
            trade_volume = min(int(trade_volume), order_volume)
            
            # 确保平仓数量为正整数
            if trade_volume <= 0:
                logger.error(f"无效的平仓数量: {trade_volume}")
                return None
            
            # 执行平仓订单
            return self._execute_close_order(
                symbol=symbol,
                trade_direction=trade_direction,
                offset=offset,
                volume=trade_volume,
                price=price,
                timeout=timeout,
                order_id=order_id
            )
        except Exception as e:
            logger.error(f"按订单ID平仓失败: {e}")
            return None
    
    def sync_to_db(self, db):
        """将持仓、订单和账户数据同步到数据库
        
        Args:
            db: 数据库会话
        """
        try:
            from app.models.position import Position, PositionMarket
            from app.models.account import Account, FutureAccount
            from app.models.order import Order, OrderStatus
            from datetime import datetime
            
            # 获取用户ID
            user_id = getattr(self, 'user_id', 1)  # 默认用户ID为1
            
            # 获取持仓信息
            positions = self.get_positions()
            
            # 获取订单信息
            orders = self.get_orders()
            
            # 同步订单数据
            if orders:
                for order_id, order in orders.items():
                    # 检查订单是否已经存在
                    existing_order = db.query(Order).filter(
                        Order.order_id == order_id,
                        Order.user_id == user_id
                    ).first()
                    
                    if not existing_order:
                        # 获取订单属性
                        symbol = getattr(order, 'instrument_id', getattr(order, 'symbol', ''))
                        direction = getattr(order, 'direction', '')
                        volume = getattr(order, 'volume', 0)
                        price = getattr(order, 'price', getattr(order, 'limit_price', 0))
                        status = getattr(order, 'status', '')
                        
                        # 创建新订单记录
                        new_order = Order(
                            user_id=user_id,
                            order_id=order_id,
                            symbol=symbol,
                            direction=direction,
                            volume=volume,
                            price=price,
                            status=status,
                            created_at=datetime.now()
                        )
                        db.add(new_order)
            
            # 同步持仓数据
            if positions:
                for symbol, pos in positions.items():
                    # 获取持仓信息
                    pos_long = getattr(pos, 'pos_long', 0)
                    pos_short = getattr(pos, 'pos_short', 0)
                    
                    # 处理多头持仓
                    if pos_long > 0:
                        volume = pos_long
                        direction = 'long'
                        entry_price = getattr(pos, 'open_price_long', 0)
                        current_price = getattr(pos, 'last_price', entry_price)
                        
                        # 计算浮动盈亏
                        unrealized_pnl = 0
                        if volume > 0 and entry_price > 0 and current_price > 0:
                            try:
                                from app.services.trading_rules import TradingRules
                                multiplier = TradingRules.get_multiplier(symbol)
                            except Exception:
                                multiplier = 10
                            unrealized_pnl = (current_price - entry_price) * volume * multiplier
                        
                        # 尝试获取对应的订单ID
                        order_id = None
                        if orders:
                            # 查找最近的开仓订单
                            for oid, order in orders.items():
                                order_symbol = getattr(order, 'instrument_id', getattr(order, 'symbol', ''))
                                order_direction = getattr(order, 'direction', '')
                                order_status = getattr(order, 'status', '')
                                if order_symbol == symbol and order_status == 'FINISHED':
                                    if direction == 'long' and order_direction.lower() == 'buy':
                                        order_id = oid
                                        break
                        
                        # 检查数据库中是否已有该持仓
                        db_position = db.query(Position).filter(
                            Position.user_id == user_id,
                            Position.symbol == symbol,
                            Position.market == PositionMarket.future,
                            Position.direction == direction
                        ).first()
                        
                        if db_position:
                            # 更新现有持仓
                            db_position.volume = volume
                            db_position.direction = direction
                            db_position.entry_price = entry_price
                            db_position.actual_entry_price = entry_price
                            db_position.current_price = current_price
                            db_position.unrealized_pnl = unrealized_pnl
                            if order_id:
                                db_position.order_id = order_id
                            db_position.updated_at = datetime.now()
                        else:
                            # 创建新持仓
                            new_position = Position(
                                user_id=user_id,
                                symbol=symbol,
                                market=PositionMarket.future,
                                direction=direction,
                                volume=volume,
                                entry_price=entry_price,
                                actual_entry_price=entry_price,
                                current_price=current_price,
                                unrealized_pnl=unrealized_pnl,
                                order_id=order_id,
                                created_at=datetime.now(),
                                updated_at=datetime.now()
                            )
                            db.add(new_position)
                    
                    # 处理空头持仓
                    if pos_short > 0:
                        volume = pos_short
                        direction = 'short'
                        entry_price = getattr(pos, 'open_price_short', 0)
                        current_price = getattr(pos, 'last_price', entry_price)
                        
                        # 计算浮动盈亏
                        unrealized_pnl = 0
                        if volume > 0 and entry_price > 0 and current_price > 0:
                            try:
                                from app.services.trading_rules import TradingRules
                                multiplier = TradingRules.get_multiplier(symbol)
                            except Exception:
                                multiplier = 10
                            unrealized_pnl = (entry_price - current_price) * volume * multiplier
                        
                        # 尝试获取对应的订单ID
                        order_id = None
                        if orders:
                            # 查找最近的开仓订单
                            for oid, order in orders.items():
                                order_symbol = getattr(order, 'instrument_id', getattr(order, 'symbol', ''))
                                order_direction = getattr(order, 'direction', '')
                                order_status = getattr(order, 'status', '')
                                if order_symbol == symbol and order_status == 'FINISHED':
                                    if direction == 'short' and order_direction.lower() == 'sell':
                                        order_id = oid
                                        break
                        
                        # 检查数据库中是否已有该持仓
                        db_position = db.query(Position).filter(
                            Position.user_id == user_id,
                            Position.symbol == symbol,
                            Position.market == PositionMarket.future,
                            Position.direction == direction
                        ).first()
                        
                        if db_position:
                            # 更新现有持仓
                            db_position.volume = volume
                            db_position.direction = direction
                            db_position.entry_price = entry_price
                            db_position.actual_entry_price = entry_price
                            db_position.current_price = current_price
                            db_position.unrealized_pnl = unrealized_pnl
                            if order_id:
                                db_position.order_id = order_id
                            db_position.updated_at = datetime.now()
                        else:
                            # 创建新持仓
                            new_position = Position(
                                user_id=user_id,
                                symbol=symbol,
                                market=PositionMarket.future,
                                direction=direction,
                                volume=volume,
                                entry_price=entry_price,
                                actual_entry_price=entry_price,
                                current_price=current_price,
                                unrealized_pnl=unrealized_pnl,
                                order_id=order_id,
                                created_at=datetime.now(),
                                updated_at=datetime.now()
                            )
                            db.add(new_position)
            
            # 同步订单信息
            orders = self.get_orders()
            for order_id, order in orders.items():
                # 获取订单信息
                symbol = getattr(order, 'symbol', getattr(order, 'instrument_id', ''))
                direction = getattr(order, 'direction', 'buy').lower()
                offset = getattr(order, 'offset', 'OPEN')
                volume = getattr(order, 'volume', 0)
                price = getattr(order, 'limit_price', getattr(order, 'price', 0))
                status = getattr(order, 'status', 'PENDING')
                # 尝试获取成交价格和成交数量
                trade_price = getattr(order, 'trade_price', getattr(order, 'last_price', 0))  # 成交价格
                trade_volume = getattr(order, 'trade_volume', volume)  # 成交数量，默认为订单数量
                
                # 计算成交盈亏
                pnl = 0.0
                if status == 'FINISHED' and trade_price > 0 and trade_volume > 0:
                    # 从持仓中获取开仓价格
                    if symbol in positions:
                        pos = positions[symbol]
                        if direction == 'SELL':
                            # 平多仓或开空仓
                            open_price = getattr(pos, 'open_price_long', 0)
                            if open_price > 0:
                                # 平多仓
                                pnl = (trade_price - open_price) * trade_volume * 10  # 假设乘数为10
                            else:
                                # 开空仓，暂时不计算盈亏
                                pass
                        else:
                            # 平空仓或开多仓
                            open_price = getattr(pos, 'open_price_short', 0)
                            if open_price > 0:
                                # 平空仓
                                pnl = (open_price - trade_price) * trade_volume * 10  # 假设乘数为10
                            else:
                                # 开多仓，暂时不计算盈亏
                                pass
                
                # 计算手续费
                fee = 0.0
                if trade_price > 0 and trade_volume > 0:
                    from app.services.trading_rules import TradingRules
                    fee = TradingRules.calculate_fee(symbol, trade_volume, trade_price, is_open=False)
                
                # 转换订单状态
                status_map = {
                    'PENDING': OrderStatus.pending,
                    'SUBMITTED': OrderStatus.submitted,
                    'PARTIAL_FILLED': OrderStatus.partial_filled,
                    'FINISHED': OrderStatus.filled,
                    'CANCELLED': OrderStatus.canceled,
                    'REJECTED': OrderStatus.rejected
                }
                db_status = status_map.get(status, OrderStatus.pending)
                
                # 检查数据库中是否已有该订单
                db_order = db.query(Order).filter(
                    Order.order_id == order_id,
                    Order.user_id == user_id
                ).first()
                
                if db_order:
                    # 更新现有订单
                    db_order.symbol = symbol
                    db_order.direction = direction
                    db_order.offset = offset
                    db_order.volume = volume
                    db_order.price = price
                    db_order.status = db_status
                    db_order.pnl = pnl
                    db_order.fee = fee
                    db_order.updated_at = datetime.now()
                else:
                    # 创建新订单
                    new_order = Order(
                        user_id=user_id,
                        order_id=order_id,
                        symbol=symbol,
                        direction=direction,
                        offset=offset,
                        volume=volume,
                        price=price,
                        status=db_status,
                        pnl=pnl,
                        fee=fee,
                        created_at=datetime.now(),
                        updated_at=datetime.now()
                    )
                    db.add(new_order)
            
            # 同步账户信息
            account = self.get_account()
            if account:
                # 检查数据库中是否已有该账户
                db_account = db.query(Account).filter(Account.user_id == user_id).first()
                if not db_account:
                    # 创建新账户
                    db_account = Account(
                        user_id=user_id,
                        total_asset=getattr(account, 'equity', 100000),
                        static_balance=getattr(account, 'balance', 100000),
                        realized_pnl=getattr(account, 'close_profit', 0),
                        created_at=datetime.now(),
                        updated_at=datetime.now()
                    )
                    db.add(db_account)
                else:
                    # 更新现有账户
                    db_account.total_asset = getattr(account, 'equity', db_account.total_asset)
                    db_account.static_balance = getattr(account, 'balance', db_account.static_balance)
                    db_account.realized_pnl = getattr(account, 'close_profit', db_account.realized_pnl)
                    db_account.updated_at = datetime.now()
            
            # 提交数据库事务
            db.commit()
            logger.info("数据同步完成")
        except Exception as e:
            logger.error(f"同步数据到数据库失败: {e}")
            import traceback
            logger.error(traceback.format_exc())
            db.rollback()


# 全局期货执行器实例
_future_executor_instance = None

def get_executor():
    """获取期货执行器实例"""
    global _future_executor_instance
    if _future_executor_instance is None:
        _future_executor_instance = FutureExecutor()
    return _future_executor_instance
