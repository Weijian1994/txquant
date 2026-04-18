#!/usr/bin/env python3
"""
期货交易执行器模块
"""
import time
import logging
import os
import threading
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
        self._update_thread: Optional[threading.Thread] = None
        self._update_stop_event = threading.Event()
        self._update_loop_running = False
        self._last_update_at = 0.0
        self._last_snapshot_push_at = 0.0
    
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
            if is_sim:
                final_account_id = account_id or settings.future_sim_account_id
                final_password = password or settings.future_sim_password
            else:
                final_account_id = account_id or settings.future_real_account_id
                final_password = password or settings.future_real_password
            
            if not final_account_id or not final_password:
                logger.error("未提供 TQSDK 账号或密码")
                return False
                
            try:
                masked = str(final_account_id)
                masked = masked if len(masked) <= 4 else ("*" * (len(masked) - 4) + masked[-4:])
            except Exception:
                masked = "****"
            logger.info(f"正在使用账号连接 TQSDK: {masked}")
            
            # 禁用TQSDK日志，减少资源消耗
            import os
            os.environ['TQSDK_LOG_LEVEL'] = 'ERROR'
            
            if getattr(settings, "disable_proxy_for_tqsdk", False):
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
                tq_auth_username = settings.effective_tq_auth_username
                tq_auth_password = settings.effective_tq_auth_password
                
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
                # 不指定具体服务器，让TQSDK自动选择
                tq_account = TqAccount(
                    tq_future_company, 
                    final_account_id, 
                    final_password
                )
                logger.info(f"使用 TQSDK 自动选择服务器: {tq_future_company} {final_account_id}")
                tq_auth = TqAuth(tq_auth_username, tq_auth_password)
                
                # 添加重试机制，最多尝试3次
                max_retries = 3
                for retry in range(max_retries):
                    try:
                        kwargs = {"auth": tq_auth, "web_gui": False}
                        try:
                            import inspect
                            sig = inspect.signature(TqApi.__init__)
                            if "connect_timeout" in sig.parameters:
                                kwargs["connect_timeout"] = int(getattr(settings, "tqsdk_connect_timeout_seconds", 30) or 30)
                        except Exception:
                            pass
                        self.api = TqApi(tq_account, **kwargs)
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
            self._start_update_loop()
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
                self._stop_update_loop()
                self.api.close()
                logger.info("期货执行器已断开连接")
            except Exception as e:
                logger.warning(f"断开连接时出错: {e}")
            self.api = None
        self.connected = False
        self.is_sim = True  # 重置为默认值
        self.orders.clear()
        self.positions.clear()

    def _start_update_loop(self):
        if not self.api or self._update_loop_running:
            return
        if os.environ.get("TXQUANT_TQ_EVENT_LOOP", "1") != "1":
            return
        if os.environ.get("PYTEST_CURRENT_TEST"):
            return
        self._update_stop_event.clear()
        self._update_thread = threading.Thread(target=self._update_loop, name="tqsdk-update-loop", daemon=True)
        self._update_loop_running = True
        self._update_thread.start()

    def _stop_update_loop(self):
        if not self._update_loop_running:
            return
        self._update_stop_event.set()
        t = self._update_thread
        if t and t.is_alive():
            t.join(timeout=2.0)
        self._update_loop_running = False
        self._update_thread = None

    def _update_loop(self):
        while not self._update_stop_event.is_set():
            try:
                from app.config import settings
                deadline_s = float(getattr(settings, "tqsdk_update_deadline_seconds", 0.5) or 0.5)
                try:
                    self.api.wait_update(deadline=time.time() + deadline_s)
                except TypeError:
                    self.api.wait_update()
                self._last_update_at = time.time()
                self._refresh_local_state()
                self._push_snapshot_to_cache()
            except Exception as e:
                logger.error(f"TQSDK 更新循环异常: {e}")
                if logger.isEnabledFor(logging.DEBUG):
                    logger.debug(traceback.format_exc())
                time.sleep(0.2)
        self._update_loop_running = False

    def _refresh_local_state(self):
        try:
            orders = self.api.get_order()
            if isinstance(orders, dict):
                self.orders = orders
        except Exception:
            pass
        try:
            positions = self.api.get_position()
            if isinstance(positions, dict):
                self.positions = positions
        except Exception:
            pass

    def _push_snapshot_to_cache(self, user_id: Optional[int] = None):
        try:
            now = time.time()
            if now - self._last_snapshot_push_at < 0.5:
                return
            self._last_snapshot_push_at = now
            from app.core.cache import cache
            from app.core.cache_utils import get_cache_key, set_cache
            from app.services.trading_rules import TradingRules
            import json

            uid = int(user_id or getattr(self, "user_id", 1) or 1)

            account = None
            try:
                account = self.api.get_account()
            except Exception:
                account = None

            if account:
                account_key = get_cache_key("account", user_id=uid)
                account_base = {
                    "static_balance": float(getattr(account, "static_balance", getattr(account, "balance", 0.0)) or 0.0),
                    "realized_pnl": float(getattr(account, "close_profit", getattr(account, "realized_pnl", 0.0)) or 0.0),
                    "available": float(getattr(account, "available", 0.0) or 0.0),
                    "margin": float(getattr(account, "margin", 0.0) or 0.0),
                    "float_profit": float(getattr(account, "float_profit", getattr(account, "floating_pnl", 0.0)) or 0.0),
                }
                cache.set(account_key, account_base, expire=5)

            positions_key = get_cache_key("positions", user_id=uid)
            cache.delete(positions_key)
            for k, pos in (self.positions or {}).items():
                symbol = getattr(pos, "symbol", None) or (k if isinstance(k, str) else "")
                if not symbol:
                    exchange_id = getattr(pos, "exchange_id", "")
                    instrument_id = getattr(pos, "instrument_id", "")
                    if exchange_id and instrument_id:
                        symbol = f"{exchange_id}.{instrument_id}"
                if not symbol:
                    continue

                symbol_code = symbol.split(".")[-1]
                mode = "sim" if self.is_sim else "real"

                pos_long = int(getattr(pos, "pos_long", 0) or 0)
                pos_short = int(getattr(pos, "pos_short", 0) or 0)
                if pos_long <= 0 and pos_short <= 0:
                    continue

                last_price = float(getattr(pos, "last_price", 0.0) or 0.0)
                open_price_long = float(getattr(pos, "open_price_long", 0.0) or 0.0)
                open_price_short = float(getattr(pos, "open_price_short", 0.0) or 0.0)

                if pos_long > 0:
                    multiplier = TradingRules.get_multiplier(symbol)
                    entry_price = open_price_long
                    current_price = last_price if last_price > 0 else entry_price
                    unrealized_pnl = (current_price - entry_price) * pos_long * multiplier if (entry_price > 0 and current_price > 0) else 0.0
                    position_data = {
                        "symbol": symbol_code,
                        "direction": "long",
                        "volume": pos_long,
                        "entry_price": entry_price,
                        "actual_entry_price": entry_price,
                        "current_price": current_price,
                        "unrealized_pnl": float(unrealized_pnl),
                        "fee": 0.0,
                        "market": "future",
                        "mode": mode,
                        "created_at": datetime.now().isoformat(),
                    }
                    cache.hset(positions_key, f"{symbol_code}_long_{mode}", json.dumps(position_data, ensure_ascii=False))

                if pos_short > 0:
                    multiplier = TradingRules.get_multiplier(symbol)
                    entry_price = open_price_short
                    current_price = last_price if last_price > 0 else entry_price
                    unrealized_pnl = (entry_price - current_price) * pos_short * multiplier if (entry_price > 0 and current_price > 0) else 0.0
                    position_data = {
                        "symbol": symbol_code,
                        "direction": "short",
                        "volume": pos_short,
                        "entry_price": entry_price,
                        "actual_entry_price": entry_price,
                        "current_price": current_price,
                        "unrealized_pnl": float(unrealized_pnl),
                        "fee": 0.0,
                        "market": "future",
                        "mode": mode,
                        "created_at": datetime.now().isoformat(),
                    }
                    cache.hset(positions_key, f"{symbol_code}_short_{mode}", json.dumps(position_data, ensure_ascii=False))

            cache.expire(positions_key, 10)
            try:
                cache.set("service:status:tqsdk_last_update", str(int(self._last_update_at)), expire=30)
            except Exception:
                pass
        except Exception as e:
            logger.error(f"TQSDK 快照写缓存失败: {e}")
            if logger.isEnabledFor(logging.DEBUG):
                logger.debug(traceback.format_exc())
    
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
                # 尝试使用TQSDK的方法获取持仓数据
                try:
                    # 遍历Entity对象中的所有合约
                    for symbol in positions:
                        pos = positions[symbol]
                        # 检查是否是持仓对象
                        if hasattr(pos, 'pos_long') or hasattr(pos, 'pos_short'):
                            positions_dict[symbol] = pos
                except Exception as e:
                    logger.error(f"遍历TQSDK持仓失败: {e}")
                    # 回退到使用__dict__的方式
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
                
                # 尝试从Entity对象中提取订单数据
                try:
                    # 遍历Entity对象中的所有订单
                    for order_id, order in orders.items():
                        # 检查是否是订单对象
                        if hasattr(order, 'order_id') or hasattr(order, 'id'):
                            orders_dict[order_id] = order
                except Exception as e:
                    logger.error(f"遍历TQSDK订单失败: {e}")
                    # 回退到使用__dict__的方式
                    if hasattr(orders, '__dict__'):
                        # 尝试获取订单数据
                        for key, value in orders.__dict__.items():
                            # 跳过私有属性
                            if not key.startswith('_'):
                                # 检查value是否是订单对象
                                if hasattr(value, 'order_id') or hasattr(value, 'id'):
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

        try:
            # 获取成交信息（TQSDK的方法名是get_trade）
            trades = self.api.get_trade()
            
            # 处理TQSDK返回的成交格式
            if isinstance(trades, dict):
                # 保存到实例变量
                self.trades = trades
                logger.info(f"获取到 {len(trades)} 个成交")
                return trades
            else:
                # 处理Entity对象
                logger.warning(f"TQSDK返回的成交格式是Entity: {type(trades)}")
                # 创建一个空字典
                trades_dict = {}
                
                # 尝试从Entity对象中提取成交数据
                try:
                    # 遍历Entity对象中的所有成交
                    for trade_id, trade in trades.items():
                        # 检查是否是成交对象
                        if hasattr(trade, 'trade_id') or hasattr(trade, 'id'):
                            trades_dict[trade_id] = trade
                except Exception as e:
                    logger.error(f"遍历TQSDK成交失败: {e}")
                    # 回退到使用__dict__的方式
                    if hasattr(trades, '__dict__'):
                        # 尝试获取成交数据
                        for key, value in trades.__dict__.items():
                            # 跳过私有属性
                            if not key.startswith('_'):
                                # 检查value是否是成交对象
                                if hasattr(value, 'trade_id') or hasattr(value, 'id'):
                                    trades_dict[key] = value
                logger.info(f"获取到 {len(trades_dict)} 个成交")
                return trades_dict
        except Exception as e:
            logger.error(f"获取成交信息失败: {e}")
            import traceback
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

    def _normalize_symbol(self, symbol: str) -> str:
        if not symbol:
            return symbol
        if "." in symbol:
            return symbol
        from app.services.trading_rules import TradingRules
        exchange = TradingRules.get_exchange_prefix(symbol)
        return f"{exchange}.{symbol}"

    def _normalize_offset(self, symbol: str, offset: str, direction: str, volume: int) -> str:
        if not offset:
            return offset
        o = str(offset).upper().replace(" ", "")
        o = o.replace("CLOSE_TODAY", "CLOSETODAY").replace("CLOSEYESTERDAY", "CLOSE")
        o = o.replace("CLOSE_YESTERDAY", "CLOSE").replace("CLOSE_TODAY", "CLOSETODAY")
        if o not in {"OPEN", "CLOSE", "CLOSETODAY"}:
            return o
        if o != "CLOSE":
            return o
        try:
            if symbol.startswith(("SHFE.", "INE.")):
                pos = (self.positions or {}).get(symbol)
                if pos:
                    is_buy = str(direction).upper() == "BUY"
                    if is_buy:
                        today = int(getattr(pos, "volume_short_today", 0) or 0)
                    else:
                        today = int(getattr(pos, "volume_long_today", 0) or 0)
                    if today > 0:
                        return "CLOSETODAY"
        except Exception:
            pass
        return "CLOSE"
    
    def is_trading_hours(self):
        """检查是否是交易时间（与股票执行器保持一致的接口）"""
        return self._is_trading_time(None)
    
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

        symbol = self._normalize_symbol(symbol)
        direction = str(direction).upper()
        offset = self._normalize_offset(symbol, offset, direction, int(volume))
        if price is not None:
            try:
                price = float(price)
            except Exception:
                price = None
            if price is not None and price <= 0:
                price = None
        volume = int(volume)
        if volume <= 0:
            logger.error("下单数量无效")
            return None
        
        # 检查交易时间
        from app.config import settings
        if (not self.is_sim) and (not getattr(settings, "trading_enabled", False)):
            logger.error("trading_enabled=false，禁止实盘下单")
            return None
        if settings.enable_trading_day_check and not self._is_trading_time(symbol):
            logger.error("当前不在交易时间内")
            return None
        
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

                quote = None
                try:
                    quote = self.api.get_quote(symbol)
                    try:
                        self.api.wait_update(deadline=time.time() + 1)
                    except TypeError:
                        self.api.wait_update()
                except Exception:
                    quote = None

                if quote and price:
                    upper = getattr(quote, "upper_limit", None)
                    lower = getattr(quote, "lower_limit", None)
                    try:
                        upper_v = float(upper) if upper is not None else None
                        lower_v = float(lower) if lower is not None else None
                    except Exception:
                        upper_v, lower_v = None, None
                    if lower_v is not None and upper_v is not None and (price < lower_v or price > upper_v):
                        logger.error(f"价格不合法: {price} 不在涨跌停区间 [{lower_v}, {upper_v}]")
                        return None
                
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

                start_time = time.time()
                while time.time() - start_time < min(timeout, 2):
                    self.api.wait_update()
                    if getattr(order, "status", ""):
                        break

                if getattr(order, "order_id", None):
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
            order = None
            if order_id in self.orders:
                order = self.orders.get(order_id)
            if order is None:
                try:
                    orders = self.get_orders()
                    order = orders.get(order_id)
                except Exception:
                    order = None
            if order is None:
                logger.error(f"订单不存在: {order_id}")
                return False

            logger.info(f"撤单: {order_id}")
            
            # 撤单
            self.api.cancel_order(order)
            
            # 等待撤单完成
            start_time = time.time()
            timeout = 10
            while time.time() - start_time < timeout:
                self.api.wait_update()
                status = getattr(order, "status", "")
                volume_left = getattr(order, "volume_left", None)
                if status == "FINISHED":
                    if volume_left is None:
                        logger.info(f"订单已结束: {order_id}")
                        return True
                    try:
                        if float(volume_left) > 0:
                            logger.info(f"撤单成功: {order_id}")
                            return True
                    except Exception:
                        logger.info(f"订单已结束: {order_id}")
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
            from app.models.order import Order, OrderStatus, OrderDirection, Market
            from datetime import datetime
            
            # 获取用户ID
            user_id = getattr(self, 'user_id', 1)  # 默认用户ID为1
            
            # 获取持仓信息
            positions = self.get_positions()
            
            # 获取订单信息
            orders = self.get_orders()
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
            logger.info(f"开始同步订单信息，共 {len(orders)} 个订单")
            trades_by_order = {}
            try:
                trades_map = self.get_trades()
                for _, trade_list in (trades_map or {}).items():
                    for t in trade_list or []:
                        oid = getattr(t, "order_id", "") or ""
                        if oid:
                            trades_by_order.setdefault(oid, []).append(t)
                logger.info(f"同步成交信息，共 {len(trades_by_order)} 个订单有成交记录")
            except Exception as e:
                logger.error(f"获取成交信息失败: {e}")
                trades_by_order = {}
            for order_id, order in orders.items():
                # 获取订单信息
                symbol = getattr(order, 'symbol', getattr(order, 'instrument_id', ''))
                direction_raw = str(getattr(order, 'direction', '') or '').upper()
                direction = OrderDirection.buy if direction_raw == "BUY" else OrderDirection.sell if direction_raw == "SELL" else OrderDirection.buy
                volume = float(getattr(order, 'volume', 0) or 0)
                price = getattr(order, 'limit_price', getattr(order, 'price', 0))
                status_raw = str(getattr(order, 'status', '') or '')
                volume_orign = getattr(order, "volume_orign", None)
                if volume_orign is None:
                    volume_orign = getattr(order, "volume", 0)
                try:
                    volume_orign = float(volume_orign or 0)
                except Exception:
                    volume_orign = 0.0
                volume_left = getattr(order, "volume_left", None)
                filled_volume = 0.0
                if volume_left is not None:
                    try:
                        filled_volume = max(0.0, volume_orign - float(volume_left))
                    except Exception:
                        filled_volume = 0.0

                trade_price = 0.0
                trade_volume = filled_volume
                fee = 0.0
                tlist = trades_by_order.get(order_id, [])
                if tlist:
                    try:
                        total = 0.0
                        notional = 0.0
                        for t in tlist:
                            v = float(getattr(t, "volume", 0) or 0)
                            p = float(getattr(t, "price", 0) or 0)
                            total += v
                            notional += v * p
                            fee += float(getattr(t, "fee", 0) or 0)
                        if total > 0:
                            trade_volume = total
                            trade_price = notional / total if notional > 0 else 0.0
                    except Exception:
                        pass
                
                # 计算成交盈亏
                pnl = 0.0
                if status_raw == 'FINISHED' and trade_price > 0 and trade_volume > 0:
                    # 从持仓中获取开仓价格
                    if symbol in positions:
                        pos = positions[symbol]
                        if direction_raw == 'SELL':
                            # 平多仓或开空仓
                            open_price = getattr(pos, 'open_price_long', 0)
                            if open_price > 0:
                                # 平多仓
                                try:
                                    from app.services.trading_rules import TradingRules
                                    multiplier = TradingRules.get_multiplier(symbol)
                                except Exception:
                                    multiplier = 10
                                pnl = (trade_price - open_price) * trade_volume * multiplier
                            else:
                                # 开空仓，暂时不计算盈亏
                                pass
                        else:
                            # 平空仓或开多仓
                            open_price = getattr(pos, 'open_price_short', 0)
                            if open_price > 0:
                                # 平空仓
                                try:
                                    from app.services.trading_rules import TradingRules
                                    multiplier = TradingRules.get_multiplier(symbol)
                                except Exception:
                                    multiplier = 10
                                pnl = (open_price - trade_price) * trade_volume * multiplier
                            else:
                                # 开多仓，暂时不计算盈亏
                                pass
                
                # 转换订单状态
                last_msg = str(getattr(order, "last_msg", "") or "")
                if status_raw == "ALIVE":
                    db_status = OrderStatus.partial_filled if filled_volume > 0 else OrderStatus.submitted
                elif status_raw == "FINISHED":
                    if volume_orign > 0 and filled_volume >= volume_orign:
                        db_status = OrderStatus.filled
                    elif filled_volume > 0:
                        db_status = OrderStatus.canceled
                    else:
                        if ("拒绝" in last_msg) or ("失败" in last_msg) or ("REJECT" in last_msg.upper()):
                            db_status = OrderStatus.rejected
                        else:
                            db_status = OrderStatus.canceled
                else:
                    db_status = OrderStatus.pending
                
                # 检查数据库中是否已有该订单
                db_order = db.query(Order).filter(
                    Order.order_id == order_id,
                    Order.user_id == user_id
                ).first()
                
                if db_order:
                    # 更新现有订单
                    db_order.symbol = symbol
                    db_order.direction = direction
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
                        volume=volume,
                        price=price,
                        status=db_status,
                        market=Market.future,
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

def get_executor(new_instance: bool = False):
    """获取期货执行器实例

    new_instance=True 时返回独立实例（用于同时维护 sim/real 两条连接，或多账号隔离）。
    """
    global _future_executor_instance
    if new_instance:
        return FutureExecutor()
    if _future_executor_instance is None:
        _future_executor_instance = FutureExecutor()
    return _future_executor_instance
