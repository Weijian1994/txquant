#!/usr/bin/env python3
"""
期货交易执行器模块
"""
import time
import logging
import os
import sys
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
        self._last_operation_time = 0  # 上次操作时间（下单、撤单、查询）
        self._today_operations = {}  # 今日操作数（按合约统计）
        self._today_operations_by_type = {}  # 今日操作数（按操作类型统计）
        self._global_operation_count = 0  # 全局操作计数器（用于 symbol=None 的情况）
        self._global_operation_count_by_type = {'trade': 0, 'query': 0}  # 全局操作计数器（按类型）
        # 基础速率限制参数
        self._base_max_operations_per_second = 10  # 每秒最大操作次数（下单+撤单+查询）
        self._base_max_trading_operations_per_second = 5  # 每秒最大交易操作次数（下单+撤单）
        self._max_operations_per_day_per_contract = 4000  # 每日每合约最大操作次数
        self._max_trading_operations_per_day_per_contract = 2000  # 每日每合约最大交易操作次数
        self._warning_threshold = 3000  # 警告阈值
        self._trading_warning_threshold = 1500  # 交易操作警告阈值
        # 动态速率限制参数
        self._max_operations_per_second = self._base_max_operations_per_second
        self._max_trading_operations_per_second = self._base_max_trading_operations_per_second
        self._last_reset_date = datetime.now().date()  # 上次重置日期
        self._night_position_limit = 10  # 夜盘最大持仓手数
        self._update_thread: Optional[threading.Thread] = None
        self._update_stop_event = threading.Event()
        self._update_loop_running = False
        self._last_update_at = 0.0
        self._last_snapshot_push_at = 0.0
        # 缓存相关
        self._account_cache = None
        self._account_cache_time = 0
        self._positions_cache = None
        self._positions_cache_time = 0
        self._orders_cache = None
        self._orders_cache_time = 0
        self._cache_expiry = 2.0  # 缓存过期时间（秒）
        # 市场条件监测
        self._last_market_check_time = 0
        self._market_check_interval = 300  # 每5分钟检查一次市场条件
        self._enable_dynamic_rate_limit = False  # 默认禁用动态速率限制
        self._market_condition_callback = None  # 市场条件回调函数
        # 线程安全
        self._rate_limit_lock = threading.Lock()  # 速率限制锁
        self._wait_update_disabled = False

    def _safe_wait_update(self, deadline: float = None) -> bool:
        if not self.api or self._wait_update_disabled:
            return False
        try:
            if deadline is not None:
                try:
                    self.api.wait_update(deadline=deadline)
                except TypeError:
                    self.api.wait_update()
            else:
                self.api.wait_update()
            return True
        except Exception as e:
            msg = str(e)
            if "不能在协程中调用 wait_update" in msg:
                self._wait_update_disabled = True
                return False
            raise
    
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
            try:
                user_profile = os.environ.get("USERPROFILE") or os.path.expanduser("~")
                logs_dir = os.path.join(user_profile, ".tqsdk", "logs")
                os.makedirs(logs_dir, exist_ok=True)
            except Exception:
                pass
            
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
                logger.info(f"开始建立 TQSDK 模拟盘连接 (账号: {masked})...")
                self.api = TqApi(auth=TqAuth(final_account_id, final_password), web_gui=False, debug=False, disable_print=True)
            else:
                # 实盘：使用 TqAccount
                logger.info(f"开始建立 TQSDK 实盘连接 (账号: {masked})...")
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

                try:
                    from urllib.parse import quote
                    import json
                    import socket
                    import requests
                    from app.core.runtime_settings import get_tqsdk_td_url_override

                    broker_id = str(tq_future_company).strip()
                    td_url_override = str(get_tqsdk_td_url_override() or "").strip()
                    td_url = td_url_override or None
                    cfg_url = f"https://files.shinnytech.com/{quote(broker_id)}.json"
                    if not td_url_override:
                        r = requests.get(cfg_url, timeout=10)
                        if r.status_code == 200:
                            broker_list = json.loads(r.content)
                            td_url = (broker_list.get(broker_id) or {}).get("url")
                    if isinstance(td_url, str) and "://" in td_url:
                        hp = td_url.split("://", 1)[1].split("/", 1)[0]
                        host = hp.split(":", 1)[0]
                        port = int(hp.split(":", 1)[1]) if ":" in hp else 443
                        try:
                            s = socket.create_connection((host, port), timeout=3)
                            s.close()
                        except Exception as e:
                            source = "TQSDK_TD_URL_OVERRIDE" if td_url_override else cfg_url
                            raise ConnectionError(
                                f"交易网关不可达: {td_url} ({e}). "
                                f"该地址来自 {source}，请联系信易科技/期货公司确认可用的交易网关或网络放行。"
                            )
                except Exception as e:
                    msg = str(e)
                    if "交易网关不可达" in msg:
                        logger.error(msg)
                        raise
                
                # 创建 TqAccount 和 TqAuth
                # 不指定具体服务器，让TQSDK自动选择
                tq_account = TqAccount(
                    tq_future_company, 
                    final_account_id, 
                    final_password,
                    td_url=(str(get_tqsdk_td_url_override() or "").strip() or None),
                )
                logger.info(f"使用 TQSDK 自动选择服务器: {tq_future_company} {masked}")
                tq_auth = TqAuth(tq_auth_username, tq_auth_password)
                
                # 添加重试机制，最多尝试3次
                max_retries = 3
                for retry in range(max_retries):
                    try:
                        kwargs = {"auth": tq_auth, "web_gui": False, "debug": False, "disable_print": True}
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
            try:
                masked = str(final_account_id)
                masked = masked if len(masked) <= 4 else ("*" * (len(masked) - 4) + masked[-4:])
            except Exception:
                masked = "****"
            logger.info(f"期货执行器连接成功, 账号: {masked}, 模式: {'模拟盘' if is_sim else '实盘'}")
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

    def set_market_condition_callback(self, callback):
        """设置市场条件回调函数
        
        Args:
            callback: 回调函数，应返回市场波动性指标（0.0-2.0之间的浮点数）
                     1.0表示正常市场，>1.2表示高波动市场，<0.8表示低波动市场
        """
        self._market_condition_callback = callback
        logger.info("已设置市场条件回调函数")
    
    def enable_dynamic_rate_limit(self, enable=True):
        """启用或禁用动态速率限制
        
        Args:
            enable: True启用，False禁用
        """
        self._enable_dynamic_rate_limit = enable
        if enable:
            logger.info("已启用动态速率限制")
        else:
            logger.info("已禁用动态速率限制")

    def _check_market_conditions(self):
        """检查市场条件并调整速率限制"""
        # 如果动态速率限制未启用，直接返回
        if not self._enable_dynamic_rate_limit:
            return
        
        current_time = time.time()
        if current_time - self._last_market_check_time < self._market_check_interval:
            return
        
        self._last_market_check_time = current_time
        
        try:
            market_volatility = None
            
            # 如果提供了市场条件回调函数，使用回调函数获取市场波动性
            if self._market_condition_callback is not None:
                try:
                    market_volatility = self._market_condition_callback()
                except Exception as e:
                    logger.error(f"市场条件回调函数执行失败: {e}")
                    return
            
            # 如果没有有效的市场波动性数据，不调整速率限制
            if market_volatility is None:
                logger.debug("未获取到有效的市场波动性数据，保持当前速率限制")
                return
            
            # 根据市场波动性调整速率限制
            if market_volatility > 1.2:
                # 高波动市场，降低速率限制
                self._max_operations_per_second = max(2, int(self._base_max_operations_per_second * 0.6))
                self._max_trading_operations_per_second = max(1, int(self._base_max_trading_operations_per_second * 0.5))
                logger.info(f"高波动市场，降低速率限制: 总操作 {self._max_operations_per_second}/秒, 交易操作 {self._max_trading_operations_per_second}/秒")
            elif market_volatility < 0.8:
                # 低波动市场，提高速率限制
                self._max_operations_per_second = min(10, int(self._base_max_operations_per_second * 1.2))
                self._max_trading_operations_per_second = min(5, int(self._base_max_trading_operations_per_second * 1.5))
                logger.info(f"低波动市场，提高速率限制: 总操作 {self._max_operations_per_second}/秒, 交易操作 {self._max_trading_operations_per_second}/秒")
            else:
                # 正常市场，使用基础速率限制
                self._max_operations_per_second = self._base_max_operations_per_second
                self._max_trading_operations_per_second = self._base_max_trading_operations_per_second
                logger.info(f"正常市场，使用基础速率限制: 总操作 {self._max_operations_per_second}/秒, 交易操作 {self._max_trading_operations_per_second}/秒")
        except Exception as e:
            logger.error(f"检查市场条件失败: {e}")

    def _report_operation_stats(self):
        """报告操作统计信息"""
        stats = self.get_operation_stats()
        if stats["total_operations"] > 0:
            logger.info("=== 操作统计报告 ===")
            logger.info(f"总操作次数: {stats['total_operations']}")
            logger.info(f"操作类型分布: {stats['operations_by_type']}")
            if stats["operations_by_contract"]:
                logger.info("按合约统计:")
                for contract, contract_stats in stats["operations_by_contract"].items():
                    logger.info(f"  {contract}: 总操作 {contract_stats['total']}, 交易 {contract_stats['trade']}, 查询 {contract_stats['query']}")
            logger.info("====================")

    def _update_loop(self):
        last_report_time = time.time()
        report_interval = 60  # 每60秒报告一次
        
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
                
                # 检查市场条件并调整速率限制
                self._check_market_conditions()
                
                # 定期报告操作统计信息
                current_time = time.time()
                if current_time - last_report_time >= report_interval:
                    self._report_operation_stats()
                    last_report_time = current_time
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
                    # 计算原始浮动盈亏
                    unrealized_pnl = (current_price - entry_price) * pos_long * multiplier if (entry_price > 0 and current_price > 0) else 0.0
                    # 计算开仓手续费
                    open_fee = TradingRules.calculate_fee(symbol, pos_long, entry_price, is_open=True)
                    # 浮动盈亏扣除开仓手续费
                    unrealized_pnl = unrealized_pnl - open_fee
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
                    # 计算原始浮动盈亏
                    unrealized_pnl = (entry_price - current_price) * pos_short * multiplier if (entry_price > 0 and current_price > 0) else 0.0
                    # 计算开仓手续费
                    open_fee = TradingRules.calculate_fee(symbol, pos_short, entry_price, is_open=True)
                    # 浮动盈亏扣除开仓手续费
                    unrealized_pnl = unrealized_pnl - open_fee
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
        
        # 检查缓存
        current_time = time.time()
        if self._account_cache and current_time - self._account_cache_time < self._cache_expiry:
            logger.debug("使用缓存的账户信息")
            return self._account_cache
        
        # 检查操作频率限制
        if not self._check_operation_rate_limit():
            logger.debug("操作频率超出限制")
            if self._account_cache is not None:
                return self._account_cache
            return None
        
        try:
            # 获取账户信息
            account = self.api.get_account()
            # 更新缓存
            self._account_cache = account
            self._account_cache_time = current_time
            return account
        except Exception as e:
            logger.error(f"获取账户信息失败: {e}")
            return None
    
    def get_positions(self):
        """获取持仓信息"""
        if not self.connected or not self.api:
            logger.error("未连接到交易接口")
            return {}
        
        # 检查缓存
        current_time = time.time()
        if self._positions_cache and current_time - self._positions_cache_time < self._cache_expiry:
            logger.debug("使用缓存的持仓信息")
            return self._positions_cache
        
        # 检查操作频率限制
        if not self._check_operation_rate_limit():
            logger.debug("操作频率超出限制")
            if self._positions_cache is not None:
                return self._positions_cache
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
                # 更新缓存
                self._positions_cache = positions_dict
                self._positions_cache_time = time.time()
                return positions_dict
        except Exception as e:
            logger.error(f"获取持仓信息失败: {e}")
            return {}
    
    def get_orders(self):
        """获取订单信息"""
        if not self.connected or not self.api:
            logger.error("未连接到交易接口")
            return {}
        
        # 检查缓存
        current_time = time.time()
        if self._orders_cache and current_time - self._orders_cache_time < self._cache_expiry:
            logger.debug("使用缓存的订单信息")
            return self._orders_cache
        
        # 检查操作频率限制
        if not self._check_operation_rate_limit():
            logger.debug("操作频率超出限制")
            if self._orders_cache is not None:
                return self._orders_cache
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
                # 更新缓存
                self._orders_cache = orders_dict
                self._orders_cache_time = time.time()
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

        # 检查操作频率限制
        if not self._check_operation_rate_limit():
            logger.debug("操作频率超出限制")
            return getattr(self, "trades", {}) or {}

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
        # 检查操作频率限制
        if not self._check_operation_rate_limit():
            logger.warning("操作频率超出限制")
            return []
            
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
    
    def _reset_daily_counters(self):
        """重置每日计数器"""
        today = datetime.now().date()
        if self._last_reset_date != today:
            self._today_operations.clear()
            self._today_operations_by_type.clear()
            self._global_operation_count = 0
            self._global_operation_count_by_type = {'trade': 0, 'query': 0}
            self._last_reset_date = today
            logger.info("每日操作计数器已重置")

    def _clear_cache(self):
        """清除缓存"""
        self._account_cache = None
        self._account_cache_time = 0
        self._positions_cache = None
        self._positions_cache_time = 0
        self._orders_cache = None
        self._orders_cache_time = 0
        logger.debug("缓存已清除")

    def _check_operation_rate_limit(self, symbol=None, operation_type='query'):
        """检查操作频率限制
        
        Args:
            symbol: 合约代码，用于按合约统计操作次数。如果为None，则使用全局计数器。
            operation_type: 操作类型，'trade'（交易操作：下单、撤单）或'query'（查询操作）
        
        Returns:
            bool: 是否通过限制检查
        """
        current_time = time.time()
        
        with self._rate_limit_lock:
            # 重置每日计数器（如果需要）
            self._reset_daily_counters()
            
            # 检查每秒操作频率
            time_since_last_operation = current_time - self._last_operation_time
            if time_since_last_operation < 1.0 / self._max_operations_per_second:
                if operation_type == "trade":
                    logger.warning(f"操作频率过高，已限制 (每秒最多 {self._max_operations_per_second} 次)")
                    logger.info(f"操作类型: {operation_type}, 合约: {symbol}, 上次操作时间: {time_since_last_operation:.4f}秒前")
                else:
                    logger.debug(f"操作频率过高，已限制 (每秒最多 {self._max_operations_per_second} 次)")
                return False
            
            # 确定使用的合约key（用于全局统计）
            effective_symbol = symbol if symbol else "_GLOBAL_"
            
            # 对于交易操作，检查更严格的频率限制
            if operation_type == 'trade':
                # 检查交易操作的每日每合约限制
                if symbol:
                    contract_key = symbol
                    # 按操作类型统计
                    if contract_key not in self._today_operations_by_type:
                        self._today_operations_by_type[contract_key] = {'trade': 0, 'query': 0}
                    
                    # 检查是否达到交易操作的每日上限
                    if self._today_operations_by_type[contract_key]['trade'] >= self._max_trading_operations_per_day_per_contract:
                        logger.warning(f"合约 {symbol} 每日交易操作次数已达上限 ({self._max_trading_operations_per_day_per_contract} 次)")
                        logger.info(f"当前交易操作次数: {self._today_operations_by_type[contract_key]['trade']}")
                        return False
                    
                    # 检查是否接近交易操作的警告阈值
                    if self._today_operations_by_type[contract_key]['trade'] >= self._trading_warning_threshold:
                        logger.warning(f"警告：合约 {symbol} 交易操作次数已接近每日上限 ({self._today_operations_by_type[contract_key]['trade']}/{self._max_trading_operations_per_day_per_contract})")
                        logger.info(f"剩余交易操作次数: {self._max_trading_operations_per_day_per_contract - self._today_operations_by_type[contract_key]['trade']}")
                else:
                    # symbol 为 None 时检查全局交易操作限制
                    if self._global_operation_count_by_type['trade'] >= self._max_trading_operations_per_day_per_contract:
                        logger.warning(f"全局交易操作次数已达上限 ({self._max_trading_operations_per_day_per_contract} 次)")
                        logger.info(f"当前全局交易操作次数: {self._global_operation_count_by_type['trade']}")
                        return False
                    
                    if self._global_operation_count_by_type['trade'] >= self._trading_warning_threshold:
                        logger.warning(f"警告：全局交易操作次数已接近每日上限 ({self._global_operation_count_by_type['trade']}/{self._max_trading_operations_per_day_per_contract})")
                        logger.info(f"剩余全局交易操作次数: {self._max_trading_operations_per_day_per_contract - self._global_operation_count_by_type['trade']}")
            
            # 检查每日每合约操作次数（所有类型）
            if symbol:
                contract_key = symbol
                if contract_key not in self._today_operations:
                    self._today_operations[contract_key] = 0
                
                # 检查是否达到每日上限
                if self._today_operations[contract_key] >= self._max_operations_per_day_per_contract:
                    logger.warning(f"合约 {symbol} 每日操作次数已达上限 ({self._max_operations_per_day_per_contract} 次)")
                    logger.info(f"当前操作次数: {self._today_operations[contract_key]}")
                    return False
                
                # 检查是否接近警告阈值
                if self._today_operations[contract_key] >= self._warning_threshold:
                    logger.warning(f"警告：合约 {symbol} 操作次数已接近每日上限 ({self._today_operations[contract_key]}/{self._max_operations_per_day_per_contract})")
                    logger.info(f"剩余操作次数: {self._max_operations_per_day_per_contract - self._today_operations[contract_key]}")
            else:
                # symbol 为 None 时检查全局操作限制
                if self._global_operation_count >= self._max_operations_per_day_per_contract:
                    logger.warning(f"全局每日操作次数已达上限 ({self._max_operations_per_day_per_contract} 次)")
                    logger.info(f"当前全局操作次数: {self._global_operation_count}")
                    return False
                
                if self._global_operation_count >= self._warning_threshold:
                    logger.warning(f"警告：全局操作次数已接近每日上限 ({self._global_operation_count}/{self._max_operations_per_day_per_contract})")
                    logger.info(f"剩余全局操作次数: {self._max_operations_per_day_per_contract - self._global_operation_count}")
            
            # 更新操作时间和计数
            self._last_operation_time = current_time
            if symbol:
                self._today_operations[symbol] += 1
                # 更新按操作类型的计数
                if symbol not in self._today_operations_by_type:
                    self._today_operations_by_type[symbol] = {'trade': 0, 'query': 0}
                self._today_operations_by_type[symbol][operation_type] += 1
                
                # 记录操作计数
                logger.debug(f"操作计数更新 - 合约: {symbol}, 操作类型: {operation_type}, 总操作次数: {self._today_operations[symbol]}, 交易操作次数: {self._today_operations_by_type[symbol]['trade']}, 查询操作次数: {self._today_operations_by_type[symbol]['query']}")
            else:
                # 更新全局计数器
                self._global_operation_count += 1
                self._global_operation_count_by_type[operation_type] += 1
                logger.debug(f"全局操作计数更新 - 操作类型: {operation_type}, 总操作次数: {self._global_operation_count}, 交易操作次数: {self._global_operation_count_by_type['trade']}, 查询操作次数: {self._global_operation_count_by_type['query']}")
            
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
        return not TradingRules.is_market_closed(symbol)

    def _normalize_symbol(self, symbol: str) -> str:
        if not symbol:
            return symbol
        if "." in symbol:
            return symbol
        from app.services.trading_rules import TradingRules
        return TradingRules.format_tqsdk_symbol(symbol)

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
    
    def is_trading_hours(self, symbol: str = None):
        """检查是否是交易时间（与股票执行器保持一致的接口）"""
        return self._is_trading_time(symbol)
    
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
        from app.core.runtime_settings import get_trading_enabled
        if (not self.is_sim) and (not get_trading_enabled()):
            logger.error("trading_enabled=false，禁止实盘下单")
            return None
        is_testing = ("PYTEST_CURRENT_TEST" in os.environ) or ("pytest" in sys.modules)
        if (not is_testing) and settings.enable_trading_day_check and not self._is_trading_time(symbol):
            logger.error("当前不在交易时间内")
            return None

        quote = None
        try:
            quote = self.api.get_quote(symbol)
            self._safe_wait_update(deadline=time.time() + 1)
        except Exception:
            quote = None

        if (not self.is_sim) and offset == "OPEN":
            try:
                account = self.get_account()
                available = float(getattr(account, "available", 0.0) or 0.0) if account else 0.0
                est_price = price
                if est_price is None and quote is not None:
                    try:
                        est_price = float(getattr(quote, "last_price", 0.0) or 0.0)
                    except Exception:
                        est_price = None
                if est_price is None or float(est_price) <= 0:
                    logger.error("无法获取有效价格，跳过开仓")
                    return None
                from app.services.trading_rules import TradingRules
                required_margin = float(TradingRules.calculate_margin(symbol, volume, float(est_price)) or 0.0)
                required_fee = float(TradingRules.calculate_fee(symbol, volume, float(est_price), is_open=True, is_today=False) or 0.0)
                safety = float(getattr(settings, "real_trading_margin_safety_factor", 1.05) or 1.05)
                buffer = float(getattr(settings, "real_trading_min_available_buffer", 0.0) or 0.0)
                required_total = (required_margin + required_fee) * safety + buffer
                if available > 0 and required_total > 0 and available < required_total:
                    try:
                        from app.core.cache import cache
                        uid = int(getattr(self, "user_id", 0) or 0)
                        if uid:
                            cache.set(
                                f"engine:cooldown:insufficient_funds:{uid}:{symbol}",
                                {"reason": "insufficient_funds", "required": required_total, "available": available},
                                expire=600,
                            )
                    except Exception:
                        pass
                    logger.error(f"资金不足，跳过开仓: available={available:.2f}, required~={required_total:.2f}")
                    return None
            except Exception as e:
                logger.error(f"资金检查失败: {e}")
        
        # 检查操作频率限制
        if not self._check_operation_rate_limit(symbol, operation_type='trade'):
            logger.warning("操作频率超出限制")
            return None
        
        # 检查夜盘持仓限制
        if not self._check_night_trading_limit(symbol, volume, direction, offset):
            logger.error("夜盘持仓超出限制")
            return None
        
        for retry in range(max_retries):
            try:
                logger.info(f"下单: {direction} {offset} {symbol} {volume}手，价格: {price or '市价'}")

                if quote is None:
                    try:
                        quote = self.api.get_quote(symbol)
                        self._safe_wait_update(deadline=time.time() + 1)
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
                    updated = False
                    try:
                        updated = self._safe_wait_update()
                    except Exception as e:
                        logger.error(f"等待订单更新失败: {e}")
                        break
                    if not updated:
                        time.sleep(0.1)
                    if getattr(order, "status", ""):
                        break

                if getattr(order, "order_id", None):
                    self.orders[order.order_id] = order
                # 清除缓存
                self._clear_cache()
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
        
        # 检查订单是否存在并获取合约代码
        order = None
        symbol = None
        if order_id in self.orders:
            order = self.orders.get(order_id)
            symbol = getattr(order, 'symbol', None)
        if not order:
            try:
                # 直接调用API获取订单，避免触发rate limit
                orders = self.api.get_order()
                if isinstance(orders, dict):
                    order = orders.get(order_id)
                else:
                    # 处理Entity对象
                    try:
                        order = orders[order_id]
                    except Exception:
                        pass
                if order:
                    symbol = getattr(order, 'symbol', None)
            except Exception:
                pass
        
        # 检查操作频率限制
        if not self._check_operation_rate_limit(symbol, operation_type='trade'):
            logger.warning("操作频率超出限制")
            return False
        
        try:
            # 检查订单是否存在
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
                updated = False
                try:
                    updated = self._safe_wait_update()
                except Exception as e:
                    logger.error(f"等待撤单更新失败: {e}")
                    break
                if not updated:
                    time.sleep(0.1)
                status = getattr(order, "status", "")
                volume_left = getattr(order, "volume_left", None)
                if status == "FINISHED":
                    if volume_left is None:
                        logger.info(f"订单已结束: {order_id}")
                        # 清除缓存
                        self._clear_cache()
                        return True
                    try:
                        if float(volume_left) > 0:
                            logger.info(f"撤单成功: {order_id}")
                            # 清除缓存
                            self._clear_cache()
                            return True
                    except Exception:
                        logger.info(f"订单已结束: {order_id}")
                        # 清除缓存
                        self._clear_cache()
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
    
    def get_operation_stats(self):
        """获取操作统计信息
        
        Returns:
            dict: 操作统计信息
        """
        stats = {
            "total_operations": 0,
            "operations_by_contract": {},
            "operations_by_type": {},
            "limits": {
                "max_operations_per_second": self._max_operations_per_second,
                "max_trading_operations_per_second": self._max_trading_operations_per_second,
                "max_operations_per_day_per_contract": self._max_operations_per_day_per_contract,
                "max_trading_operations_per_day_per_contract": self._max_trading_operations_per_day_per_contract,
                "warning_threshold": self._warning_threshold,
                "trading_warning_threshold": self._trading_warning_threshold
            }
        }
        
        # 计算总操作次数
        for contract, count in self._today_operations.items():
            stats["total_operations"] += count
            stats["operations_by_contract"][contract] = {
                "total": count,
                "trade": self._today_operations_by_type.get(contract, {}).get("trade", 0),
                "query": self._today_operations_by_type.get(contract, {}).get("query", 0)
            }
        
        # 按操作类型统计
        for contract, types in self._today_operations_by_type.items():
            for op_type, count in types.items():
                if op_type not in stats["operations_by_type"]:
                    stats["operations_by_type"][op_type] = 0
                stats["operations_by_type"][op_type] += count
        
        return stats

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
            mode = "sim" if getattr(self, "is_sim", True) else "real"
            
            # 获取持仓信息
            positions = self.get_positions()
            
            # 获取订单信息
            orders = self.get_orders()
            # 同步持仓数据
            try:
                active_pairs = set()
                if positions:
                    for sym, pos in positions.items():
                        try:
                            pos_long = float(getattr(pos, "pos_long", 0) or 0)
                        except Exception:
                            pos_long = 0
                        try:
                            pos_short = float(getattr(pos, "pos_short", 0) or 0)
                        except Exception:
                            pos_short = 0
                        if pos_long > 0:
                            active_pairs.add((str(sym), "long"))
                        if pos_short > 0:
                            active_pairs.add((str(sym), "short"))

                db_rows = db.query(Position).filter(
                    Position.user_id == user_id,
                    Position.market == PositionMarket.future,
                    Position.mode == mode,
                ).all()

                active_symbols = {s for (s, _) in active_pairs}
                active_base = {s.split(".")[-1] for s in active_symbols if isinstance(s, str)}

                for r in db_rows:
                    r_sym = str(getattr(r, "symbol", "") or "")
                    r_dir = str(getattr(r, "direction", "") or "")
                    if r_dir not in {"long", "short"}:
                        continue
                    if (r_sym, r_dir) in active_pairs:
                        continue
                    if r_sym in active_base and (r_sym, r_dir) not in active_pairs:
                        continue
                    base = r_sym.split(".")[-1] if r_sym else ""
                    if base and base in active_base:
                        continue
                    db.delete(r)
            except Exception as e:
                logger.error(f"清理已平仓持仓失败: {e}")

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
                            db_position.mode = mode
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
                                mode=mode,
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
                            db_position.mode = mode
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
                                mode=mode,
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
            
            # 从数据库中获取持仓信息，用于平仓时的盈亏计算
            db_positions = {}
            try:
                from app.models.position import Position, PositionMarket
                db_position_list = db.query(Position).filter(
                    Position.user_id == user_id,
                    Position.market == PositionMarket.future
                ).all()
                for db_pos in db_position_list:
                    # 构建唯一键：品种 + 方向
                    key = f"{db_pos.symbol}_{db_pos.direction}"
                    db_positions[key] = db_pos
                logger.info(f"从数据库获取到 {len(db_positions)} 个持仓记录")
            except Exception as e:
                logger.error(f"从数据库获取持仓信息失败: {e}")
            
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
                    open_price = 0.0
                    
                    # 首先尝试从 TQSDK 持仓中获取
                    if symbol in positions:
                        pos = positions[symbol]
                        if direction_raw == 'SELL':
                            # 平多仓
                            open_price = getattr(pos, 'open_price_long', 0)
                        else:
                            # 平空仓
                            open_price = getattr(pos, 'open_price_short', 0)
                    
                    # 如果 TQSDK 中没有，尝试从数据库中获取
                    if open_price == 0:
                        # 平仓方向对应的开仓方向
                        open_direction = "long" if direction_raw == "SELL" else "short"
                        db_key = f"{symbol}_{open_direction}"
                        if db_key in db_positions:
                            db_pos = db_positions[db_key]
                            open_price = db_pos.entry_price or 0
                            logger.info(f"从数据库获取开仓价格: {open_price} for {db_key}")
                    
                    # 计算盈亏
                    if open_price > 0:
                        try:
                            from app.services.trading_rules import TradingRules
                            multiplier = TradingRules.get_multiplier(symbol)
                        except Exception:
                            multiplier = 10
                        if direction_raw == 'SELL':
                            # 平多仓
                            pnl = (trade_price - open_price) * trade_volume * multiplier
                        else:
                            # 平空仓
                            pnl = (open_price - trade_price) * trade_volume * multiplier
                        logger.info(f"计算盈亏: symbol={symbol}, direction={direction_raw}, open_price={open_price}, trade_price={trade_price}, volume={trade_volume}, multiplier={multiplier}, pnl={pnl}")
                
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
                
                # 获取TQSDK账户数据
                static_balance_value = getattr(account, 'balance', 0.0) or 0.0
                floating_pnl_value = getattr(account, 'float_profit', 0.0) or 0.0
                
                # 计算总资产
                # 注意：TQSDK的balance/static_balance字段不包含浮动盈亏
                # 实盘：直接使用static_balance（期货公司计算好的）
                # 模拟盘：总资产 = 静态余额 + 浮动盈亏
                if self.is_sim:
                    # 模拟盘
                    total_asset_value = static_balance_value + floating_pnl_value
                else:
                    # 实盘直接使用static_balance
                    total_asset_value = static_balance_value
                
                if not db_account:
                    # 创建新账户
                    db_account = Account(
                        user_id=user_id,
                        total_asset=total_asset_value,
                        static_balance=static_balance_value,
                        realized_pnl=getattr(account, 'close_profit', 0),
                        created_at=datetime.now(),
                        updated_at=datetime.now()
                    )
                    db.add(db_account)
                else:
                    # 更新现有账户
                    db_account.total_asset = total_asset_value
                    db_account.static_balance = static_balance_value
                    # 只有当 TQSDK 的 close_profit 不为 0 时才更新，避免覆盖正确值
                    tq_close_profit = getattr(account, 'close_profit', None)
                    if tq_close_profit is not None and tq_close_profit != 0:
                        db_account.realized_pnl = tq_close_profit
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
