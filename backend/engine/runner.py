# -*- coding: utf-8 -*-
"""
策略引擎入口。
设计：独立进程，每分钟轮询 DB 策略配置；若 status=running，遍历启用品种，
拉取 K 线、调用策略核心、经风控后下单，并写回 DB、推送 WebSocket。
"""
import time
import sys
import os
import logging
import json

# 强制设置系统输出编码为 UTF-8，防止在部分终端乱码
if sys.platform.startswith('win'):
    if "PYTEST_CURRENT_TEST" not in os.environ:
        try:
            sys.stdout.reconfigure(encoding="utf-8")
            sys.stderr.reconfigure(encoding="utf-8")
        except Exception:
            pass

# 添加项目根目录和 backend 目录到 Python 路径
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
project_root = os.path.dirname(backend_dir)
sys.path.append(project_root)
sys.path.append(backend_dir)

# 确保使用正确的数据库配置
if "DATABASE_URL" not in os.environ or not str(os.environ.get("DATABASE_URL") or "").strip():
    db_path = os.path.join(backend_dir, 'txquant.db')
    os.environ['DATABASE_URL'] = f'sqlite:///{db_path}'

from app.db import get_db
from app.config import settings
from app.models.strategy import Strategy, StrategyStatus
from app.models.position import Position
from app.models.order import Order
from app.models.account import Account, FutureAccount
from app.models.user import User
from app.core.security import get_password_hash
from app.core.encrypt import decrypt_account_password
from executor.future_executor import get_executor as get_future_executor
from executor.stock_executor import get_stock_executor

# 导入策略核心
from strategy import TradingSystem

logger = logging.getLogger(__name__)

try:
    from tqsdk import TqApi, TqAuth, TqAccount
    TQSDK_AVAILABLE = True
except ImportError:
    TQSDK_AVAILABLE = False


def get_exchange_prefix(symbol: str) -> str:
    """获取期货品种对应的交易所前缀"""
    from app.services.trading_rules import TradingRules
    return TradingRules.get_exchange_prefix(symbol)


def get_main_contract_code(symbol: str) -> str:
    """将期货品种代码转换为主连代码"""
    if not symbol:
        return symbol
    
    import re
    # 匹配类似 rb2605 -> rb888
    # 匹配字母部分（1-2个字母，后面跟数字
    match = re.match(r'^([a-zA-Z]{1,2})\d+', symbol)
    if match:
        product_code = match.group(1).upper()
        # 返回主连代码，例如：rb888
        return f"{product_code}888"
    
    return symbol


def format_tqsdk_symbol(symbol: str) -> str:
    """格式化期货代码为TQSDK格式（添加交易所前缀）"""
    if not symbol:
        return symbol
    from app.services.trading_rules import TradingRules
    return TradingRules.format_tqsdk_symbol(symbol)


# 导入风控管理器
from engine.risk_manager import get_risk_manager

# 延迟导入推送服务
push_service = None

try:
    from app.main import push_service
except ImportError:
    pass


def check_risk(account, position, symbol, volume, risk_config, symbol_risk_config=None):
    """基础风控检查"""
    # 使用独立的风控管理器进行风控检查
    risk_manager = get_risk_manager()
    return risk_manager.check_all(account, position, symbol, volume, risk_config, symbol_risk_config)


def _normalize_strategy_config(raw: object) -> dict:
    cfg = raw or {}
    if isinstance(cfg, str):
        try:
            cfg = json.loads(cfg)
        except Exception:
            cfg = {}
    if not isinstance(cfg, dict):
        cfg = {}
    nested = cfg.get("config")
    if isinstance(nested, dict):
        merged = dict(nested)
        for k, v in cfg.items():
            if k == "config":
                continue
            merged[k] = v
        cfg = merged
    if not isinstance(cfg.get("symbols"), list):
        cfg["symbols"] = []
    if not isinstance(cfg.get("risk"), dict):
        cfg["risk"] = {}
    return cfg


def _allow_real_open_order(
    executor,
    user_id: int,
    symbol: str,
    direction: str,
    offset: str,
    tqsdk_symbol: str,
    volume: int,
) -> bool:
    if offset != "OPEN" or getattr(executor, "is_sim", True) is True:
        return True

    try:
        from app.core.runtime_settings import real_trading_requires_arm

        requires_arm = bool(real_trading_requires_arm())
    except Exception:
        requires_arm = True

    if requires_arm:
        try:
            from app.core.cache import cache
            arm_key = f"engine:trade_arm_next_signal:{user_id}"
            armed_data = cache.get(arm_key)
            if isinstance(armed_data, dict):
                armed = bool(armed_data.get("armed"))
            else:
                armed = bool(armed_data)
        except Exception:
            armed = False

        if not armed:
            logger.warning(f"实盘开仓信号已拦截(未放行): {symbol} {direction} {offset} {tqsdk_symbol} {volume}手")
            return False

        try:
            from app.core.cache import cache
            cache.delete(arm_key)
        except Exception:
            pass
        logger.warning(f"实盘开仓信号已放行(一次性): {symbol} {direction} {offset} {tqsdk_symbol} {volume}手")

    try:
        from app.core.cache import cache
        if cache.get(f"engine:cooldown:insufficient_funds:{user_id}:{tqsdk_symbol}"):
            logger.warning(f"实盘开仓跳过(资金冷却): {symbol} {tqsdk_symbol}")
            return False
        if cache.get(f"engine:cooldown:market_closed:{user_id}:{tqsdk_symbol}"):
            logger.warning(f"实盘开仓跳过(休市冷却): {symbol} {tqsdk_symbol}")
            return False
    except Exception:
        pass

    return True


def execute_strategy_with_trading_system(
    symbol: str,
    symbol_config: dict,
    config: dict,
    executor,
    db,
    user_id: int
):
    """使用 TradingSystem 执行策略"""
    # 实盘/模拟盘不做主连映射，直接使用原始合约代码
    # 但需要格式化为TQSDK格式（添加交易所前缀）
    tqsdk_symbol = format_tqsdk_symbol(symbol)
    logger.info(f"执行策略 (TradingSystem): {symbol} -> {tqsdk_symbol}")
    
    try:
        if not TQSDK_AVAILABLE or not executor.api:
            logger.warning("TQSDK 不可用或未连接")
            return None
        
        # 获取K线数据 - 使用TQSDK格式的合约代码，改为5分钟周期
        klines = executor.api.get_kline_serial(tqsdk_symbol, duration_seconds=300, data_length=50)
        
        logger.info(f"获取K线数据: {symbol}, 数量: {len(klines)}")
        
        if len(klines) < 50:
            logger.warning(f"K线数据不足: {symbol}, 当前数量: {len(klines)}, 需要: 50")
            return None
        
        # 转换为 DataFrame
        import pandas as pd
        df = pd.DataFrame({
            'datetime': klines['datetime'],
            'open': klines['open'],
            'high': klines['high'],
            'low': klines['low'],
            'close': klines['close'],
            'volume': klines['volume']
        })
        
        # 初始化交易系统
        # 从数据库获取账户信息，使用total_asset作为总资金
        from app.models.account import Account
        db_account = db.query(Account).filter(Account.user_id == user_id).first()
        total_capital = db_account.total_asset if db_account else 100000
        system = TradingSystem(total_capital=total_capital, enable_auto_signal=True, tq_executor=executor)
        
        # 获取账户信息，用于风险计算
        account = executor.get_account()
        
        # 应用品种系数（流动性、趋势性、波动性）
        # 注意：这里可以根据系数调整策略参数
        liquidity_coeff = symbol_config.get('liquidity', 1.0)
        trend_coeff = symbol_config.get('trend', 1.0)
        volatility_coeff = symbol_config.get('volatility', 1.0)
        symbol_risk_config = symbol_config.get('risk', {})
        
        logger.info(f"品种系数 - 流动性: {liquidity_coeff}, 趋势性: {trend_coeff}, 波动性: {volatility_coeff}")
        logger.info(f"风险配置 - 止盈: {symbol_risk_config.get('take_profit')}%, 止损: {symbol_risk_config.get('stop_loss')}%")
        
        # 执行策略，传递品种系数和风险配置
        logger.info(f"开始执行策略: {symbol}")
        signals = system.execute_strategy(
            symbol, 
            df, 
            liquidity_coeff=liquidity_coeff, 
            trend_coeff=trend_coeff, 
            volatility_coeff=volatility_coeff,
            symbol_risk_config=symbol_risk_config
        )
        
        logger.info(f"策略执行完成: {symbol}, 生成信号数量: {len(signals) if signals else 0}")
        
        # 执行交易信号
        if signals:
            logger.info(f"执行 {len(signals)} 个交易信号")
            positions = executor.get_positions()
            current_pos = positions.get(tqsdk_symbol)
            pos_long = int(getattr(current_pos, "pos_long", 0) or 0) if current_pos else 0
            pos_short = int(getattr(current_pos, "pos_short", 0) or 0) if current_pos else 0
            has_position = (pos_long + pos_short) > 0
            
            # 一次性获取风控管理器和风控配置
            risk_manager = get_risk_manager()
            risk_config = config.get('risk', {})
            symbol_risk_config = symbol_config.get('risk', {})
            
            # 获取当前价格作为限价（SHFE等交易所不支持市价单）
            current_price = klines['close'].iloc[-1]
            
            # 一次性获取所有持仓，避免在循环中重复查询
            db_positions = None
            # 检查是否有开仓信号
            has_open_signal = any(True for signal in signals)
            if has_open_signal:
                db_positions = db.query(Position).filter(Position.user_id == user_id).all()
                risk_degree = risk_manager.calculate_risk_degree(account, db_positions)
                if risk_degree > 80:
                    logger.warning(f"风控拦截: 当前风险度 {risk_degree}% 过高，禁止开新仓")
                    return  # 直接返回，不再处理任何信号
            
            for signal in signals:
                # 确保信号使用TQSDK格式的symbol
                signal.symbol = tqsdk_symbol
                
                direction = signal.direction
                # 根据信号类型和当前持仓状态决定开平方向
                if not has_position:
                    offset = "OPEN"
                else:
                    # 如果已有持仓，根据信号方向决定是平仓还是反手
                    current_pos = positions.get(tqsdk_symbol)
                    has_long_pos = int(getattr(current_pos, "pos_long", 0) or 0) > 0 if current_pos else False
                    has_short_pos = int(getattr(current_pos, "pos_short", 0) or 0) > 0 if current_pos else False
                    current_direction = "BUY" if has_long_pos and not has_short_pos else "SELL" if has_short_pos and not has_long_pos else None
                    if current_direction == direction:
                        # 同方向，继续开仓
                        offset = "OPEN"
                    else:
                        # 反方向，先平仓
                        offset = "CLOSE"
                
                # 计算合适的仓位大小
                volume = symbol_config.get('volume', 1)
                
                # 计算实际可开仓量
                current_position = positions.get(tqsdk_symbol)
                current_volume = 0
                if current_position:
                    current_volume = int(getattr(current_position, "pos_long", 0) or 0) + int(getattr(current_position, "pos_short", 0) or 0)
                
                # 获取最大持仓限制
                max_position = 10  # 默认值
                if symbol_risk_config and symbol_risk_config.get('max_position'):
                    max_position = symbol_risk_config.get('max_position')
                elif risk_config and risk_config.get('max_position_future'):
                    max_position = risk_config.get('max_position_future')
                
                # 计算实际可开仓量
                available_volume = max_position - current_volume
                if available_volume <= 0:
                    logger.warning(f"已达到最大持仓限制，跳过开仓: {symbol}")
                    continue
                if volume > available_volume:
                    volume = available_volume
                    logger.info(f"调整开仓量以符合最大持仓限制: {volume}手")
                
                # 检查风控
                position = positions.get(tqsdk_symbol)
                
                # 2. 执行基础风控检查 (持仓限制、每日亏损等)
                # 无论开仓还是平仓，都执行风控检查
                if check_risk(account, position, tqsdk_symbol, volume, risk_config, symbol_risk_config):
                    if not _allow_real_open_order(executor, user_id, symbol, direction, offset, tqsdk_symbol, volume):
                        continue

                    # 量化监控：信号触发至订单提交耗时
                    signal_to_order_start = time.time()
                    
                    order = executor.place_order(
                        symbol=tqsdk_symbol,
                        direction=direction,
                        offset=offset,
                        volume=volume,
                        price=current_price
                    )
                    
                    if order:
                        status = str(getattr(order, "status", "") or "")
                        last_msg = str(getattr(order, "last_msg", "") or "")
                        try:
                            volume_traded = float(getattr(order, "volume_traded", 0.0) or 0.0)
                        except Exception:
                            volume_traded = 0.0
                        if status == "FINISHED" and volume_traded <= 0 and last_msg:
                            logger.error(f"下单被拒绝: {symbol}, {last_msg}")
                            if "资金不足" in last_msg:
                                try:
                                    from app.core.cache import cache
                                    cache.set(
                                        f"engine:cooldown:insufficient_funds:{user_id}:{tqsdk_symbol}",
                                        {"reason": "insufficient_funds", "msg": last_msg},
                                        expire=600,
                                    )
                                except Exception:
                                    pass
                            continue

                        order_submit_duration = (time.time() - signal_to_order_start) * 1000
                        logger.info(f"下单成功: {symbol}, {order.order_id}, 耗时: {order_submit_duration:.2f}ms (目标 < 500ms)")
                        
                        # 同步到数据库
                        sync_start = time.time()
                        executor.sync_to_db(db)
                        sync_duration = (time.time() - sync_start) * 1000
                        logger.info(f"数据库同步完成, 耗时: {sync_duration:.2f}ms (目标 < 2000ms)")
                        
                        # 发送推送通知
                        if push_service:
                            from app.models.user import User
                            from app.services.notification_formatter import NotificationFormatter
                            from app.core.alert import notifier as alert_notifier
                            user = db.query(User).filter(User.id == user_id).first()
                            if user:
                                direction_str = "买入" if direction == "BUY" else "卖出"
                                offset_str = "开仓" if offset == "OPEN" else "平仓"
                                
                                # 根据开仓/平仓选择不同的通知类型
                                if offset == "OPEN":
                                    # 开仓通知
                                    notification_data = NotificationFormatter.format_open_position(
                                        symbol=symbol,
                                        direction=f"{direction_str}{offset_str}",
                                        volume=volume,
                                        price=order.price if hasattr(order, 'price') else 0,
                                        url="/positions"
                                    )
                                else:
                                    # 平仓通知（简化版，实际盈亏需要计算）
                                    notification_data = NotificationFormatter.format_close_position(
                                        symbol=symbol,
                                        pnl=0,  # 系统平仓的盈亏需要额外计算
                                        volume=volume,
                                        url="/positions"
                                    )
                                push_service.send_formatted_notification(user, notification_data)
                                
                                # 同时发送到钉钉/企业微信 Webhook
                                try:
                                    alert_notifier.send_alert(
                                        title=notification_data.get("title", "交易提醒"),
                                        message=notification_data.get("body", "")
                                    )
                                except Exception as e:
                                    logger.error(f"发送 Webhook 告警失败: {e}")
                        # 不立即返回，继续处理其他信号
                        has_position = True  # 更新持仓状态
        
        # 监控止盈止损
        if tqsdk_symbol in system.executor.positions:
            # 获取当前价格
            try:
                # 增加日志以验证监控是否运行
                # logger.debug(f"监控持仓止损止盈: {symbol}")
                
                klines = executor.api.get_kline_serial(tqsdk_symbol, duration_seconds=300, data_length=1)
                if len(klines) > 0:
                    current_price = klines['close'][-1]
                    # 模拟环境中手动注入 current_price
                    if symbol_config.get('mode') == 'sim' and current_price == 0:
                        current_price = system.executor.positions[tqsdk_symbol]['entry_price'] # 兜底
                    
                    # 监控止盈止损，传递最新的风险配置
                    closed_trades = system.executor.monitor_and_close(current_price, tqsdk_symbol, symbol_risk_config=symbol_risk_config)
                    if closed_trades:
                        for trade in closed_trades:
                            logger.info(f"平仓: {symbol}, 原因: {trade['exit_reason']}, 盈亏: {trade['pnl']:.2f}")
                            # 发送推送通知
                            if push_service:
                                from app.models.user import User
                                from app.services.notification_formatter import NotificationFormatter
                                from app.core.alert import notifier as alert_notifier
                                user = db.query(User).filter(User.id == user_id).first()
                                if user:
                                    entry_price = trade.get('entry_price', 0)
                                    exit_price = trade.get('exit_price', 0)
                                    pnl_percent = ((exit_price - entry_price) / entry_price * 100) if entry_price else 0
                                    
                                    notification_data = None
                                    if trade['exit_reason'] == 'stop_loss':
                                        notification_data = NotificationFormatter.format_stop_loss(
                                            symbol=symbol,
                                            pnl=trade['pnl'],
                                            pnl_percent=pnl_percent,
                                            price=exit_price,
                                            url="/positions"
                                        )
                                    elif trade['exit_reason'] == 'take_profit':
                                        notification_data = NotificationFormatter.format_take_profit(
                                            symbol=symbol,
                                            pnl=trade['pnl'],
                                            pnl_percent=pnl_percent,
                                            price=exit_price,
                                            url="/positions"
                                        )
                                    
                                    if notification_data:
                                        push_service.send_formatted_notification(user, notification_data)
                                        
                                        # 同时发送到钉钉/企业微信 Webhook
                                        try:
                                            alert_notifier.send_alert(
                                                title=notification_data.get("title", "策略离场"),
                                                message=notification_data.get("body", "")
                                            )
                                        except Exception as e:
                                            logger.error(f"发送 Webhook 告警失败: {e}")
            except Exception as e:
                logger.error(f"监控止损止盈异常: {e}")
                import traceback
                traceback.print_exc()
        
        logger.info(f"策略执行完成: {symbol}")
        
        return None
        
    except Exception as e:
        logger.error(f"策略执行失败 (TradingSystem): {symbol}, {e}")
        import traceback
        traceback.print_exc()
        return None


def execute_strategy_ma_fallback(
    symbol: str,
    symbol_config: dict,
    config: dict,
    executor,
    db,
    user_id: int
):
    """策略核心执行函数 - MA交叉策略（备用）
    
    参数配置（可通过symbol_config覆盖）：
    - ma_short: 短期MA周期，默认30
    - ma_long: 长期MA周期，默认90
    - kline_duration: K线周期(秒)，默认60
    - kline_data_length: K线数据长度，默认200
    """
    # 实盘/模拟盘不做主连映射，直接使用原始合约代码
    # 但需要格式化为TQSDK格式（添加交易所前缀）
    tqsdk_symbol = format_tqsdk_symbol(symbol)
    logger.info(f"执行策略 (MA交叉): {symbol} -> {tqsdk_symbol}")
    
    try:
        if not TQSDK_AVAILABLE or not executor.api:
            logger.warning("TQSDK 不可用或未连接")
            return None
        
        # 获取参数 - MA30/90 策略 (可通过配置覆盖)
        ma_short = symbol_config.get('ma_short', 30)
        ma_long = symbol_config.get('ma_long', 90)
        kline_duration = symbol_config.get('kline_duration', 60)  # 60秒=1分钟K线
        kline_data_length = symbol_config.get('kline_data_length', 200)  # 确保有足够数据计算MA90
        
        logger.info(f"MA策略参数 - 快线: {ma_short}, 慢线: {ma_long}, K线周期: {kline_duration}秒")

        # 获取K线数据
        klines = executor.api.get_kline_serial(tqsdk_symbol, duration_seconds=kline_duration, data_length=kline_data_length)
        
        # 诊断：输出当前最新 K 线的时间和价格
        if len(klines) > 0:
            last_k = klines.iloc[-1]
            from datetime import datetime
            k_time = datetime.fromtimestamp(last_k.datetime / 1e9).strftime('%H:%M:%S')
            logger.info(f"[{symbol}] 最新K线时间: {k_time}, 收盘价: {last_k.close:.2f}")
        
        if len(klines) < ma_long + 5:
            logger.warning(f"K线数据不足: {symbol} (当前数量: {len(klines)}, 需要: {ma_long + 5})")
            return None
        
        klines['fast_ma'] = klines['close'].rolling(window=ma_short).mean()
        klines['slow_ma'] = klines['close'].rolling(window=ma_long).mean()
        
        # 量化监控：缓存 MA Diff 到 Redis 供前端实时显示
        try:
            from app.core.cache import cache
            current_fast = klines['fast_ma'].iloc[-1]
            current_slow = klines['slow_ma'].iloc[-1]
            ma_diff = float(current_fast - current_slow)
            # 缓存 5 分钟，确保数据实时性
            cache.set(f"strategy:ma_diff:{symbol}", {
                "fast_ma": float(current_fast),
                "slow_ma": float(current_slow),
                "diff": ma_diff,
                "timestamp": int(time.time())
            }, expire=300)
            logger.debug(f"缓存 MA Diff: {symbol}, Diff: {ma_diff:.2f}")
        except Exception as e:
            logger.error(f"缓存 MA Diff 失败: {e}")
        
        positions = executor.get_positions()
        current_pos = positions.get(tqsdk_symbol)
        pos_long = int(getattr(current_pos, "pos_long", 0) or 0) if current_pos else 0
        pos_short = int(getattr(current_pos, "pos_short", 0) or 0) if current_pos else 0
        has_position = (pos_long + pos_short) > 0
        
        current_fast = klines['fast_ma'].iloc[-1]
        current_slow = klines['slow_ma'].iloc[-1]
        prev_fast = klines['fast_ma'].iloc[-2]
        prev_slow = klines['slow_ma'].iloc[-2]
        
        direction = None
        offset = None
        volume = symbol_config.get('volume', 1)
        
        if current_fast > current_slow:
            if not has_position:
                direction = "BUY"
                offset = "OPEN"
                logger.info(f"状态信号: {symbol}, 开多 ({ma_short}/{ma_long})")
        elif current_fast < current_slow:
            if has_position:
                pos = positions.get(tqsdk_symbol)
                pos_long = int(getattr(pos, "pos_long", 0) or 0) if pos else 0
                if pos_long > 0:
                    direction = "SELL"
                    offset = "CLOSE"
                    volume = pos_long
                    logger.info(f"状态信号: {symbol}, 平仓 ({ma_short}/{ma_long})")
        
        if direction and offset:
            account = executor.get_account()
            position = positions.get(tqsdk_symbol)
            risk_config = config.get('risk', {})
            symbol_risk_config = symbol_config.get('risk', {})
            
            # 获取当前价格作为限价（SHFE等交易所不支持市价单）
            current_price = klines['close'].iloc[-1]
            
            # 执行风控检查
            risk_manager = get_risk_manager()
            
            # 1. 检查账户风险度 (仅在开仓时检查)
            if offset == "OPEN":
                # 获取当前所有持仓
                db_positions = db.query(Position).filter(Position.user_id == user_id).all()
                risk_degree = risk_manager.calculate_risk_degree(account, db_positions)
                
                # 如果风险度超过 80%，禁止开新仓
                if risk_degree > 80:
                    logger.warning(f"风控拦截: 当前风险度 {risk_degree}% 过高，禁止开新仓")
                    return None
                
                # 计算实际可开仓量
                current_volume = 0
                if position:
                    current_volume = int(getattr(position, "pos_long", 0) or 0) + int(getattr(position, "pos_short", 0) or 0)
                
                # 获取最大持仓限制
                max_position = 10  # 默认值
                if symbol_risk_config and symbol_risk_config.get('max_position'):
                    max_position = symbol_risk_config.get('max_position')
                elif risk_config and risk_config.get('max_position_future'):
                    max_position = risk_config.get('max_position_future')
                
                # 计算实际可开仓量
                available_volume = max_position - current_volume
                if available_volume <= 0:
                    logger.warning(f"已达到最大持仓限制，跳过开仓: {symbol}")
                    return None
                if volume > available_volume:
                    volume = available_volume
                    logger.info(f"调整开仓量以符合最大持仓限制: {volume}手")
            
            # 2. 执行基础风控检查 (持仓限制、每日亏损等)
            if check_risk(account, position, tqsdk_symbol, volume, risk_config, symbol_risk_config):
                if not _allow_real_open_order(executor, user_id, symbol, direction, offset, tqsdk_symbol, volume):
                    return None

                # 量化监控：信号触发至订单提交耗时
                signal_to_order_start = time.time()
                
                order = executor.place_order(
                    symbol=tqsdk_symbol,
                    direction=direction,
                    offset=offset,
                    volume=volume,
                    price=current_price
                )
                if order:
                    status = str(getattr(order, "status", "") or "")
                    last_msg = str(getattr(order, "last_msg", "") or "")
                    try:
                        volume_traded = float(getattr(order, "volume_traded", 0.0) or 0.0)
                    except Exception:
                        volume_traded = 0.0
                    if status == "FINISHED" and volume_traded <= 0 and last_msg:
                        logger.error(f"下单被拒绝: {symbol}, {last_msg}")
                        if "资金不足" in last_msg:
                            try:
                                from app.core.cache import cache
                                cache.set(
                                    f"engine:cooldown:insufficient_funds:{user_id}:{tqsdk_symbol}",
                                    {"reason": "insufficient_funds", "msg": last_msg},
                                    expire=600,
                                )
                            except Exception:
                                pass
                        return None
                    order_submit_duration = (time.time() - signal_to_order_start) * 1000
                    logger.info(f"下单成功: {symbol}, {order.order_id}, 耗时: {order_submit_duration:.2f}ms (目标 < 500ms)")
                    
                    # 同步到数据库
                    sync_start = time.time()
                    executor.sync_to_db(db)
                    sync_duration = (time.time() - sync_start) * 1000
                    logger.info(f"数据库同步完成, 耗时: {sync_duration:.2f}ms (目标 < 2000ms)")
                    
                    # 发送推送通知
                    if push_service:
                        from app.models.user import User
                        from app.services.notification_formatter import NotificationFormatter
                        from app.core.alert import notifier as alert_notifier
                        user = db.query(User).filter(User.id == user_id).first()
                        if user:
                            direction_str = "买入" if direction == "BUY" else "卖出"
                            offset_str = "开仓" if offset == "OPEN" else "平仓"
                            
                            # 根据开仓/平仓选择不同的通知类型
                            if offset == "OPEN":
                                notification_data = NotificationFormatter.format_open_position(
                                    symbol=symbol,
                                    direction=f"{direction_str}{offset_str}",
                                    volume=volume,
                                    price=order.price if hasattr(order, 'price') else 0,
                                    url="/positions"
                                )
                            else:
                                notification_data = NotificationFormatter.format_close_position(
                                    symbol=symbol,
                                    pnl=0,
                                    volume=volume,
                                    url="/positions"
                                )
                            push_service.send_formatted_notification(user, notification_data)
                            
                            # 同时发送到 Webhook
                            try:
                                alert_notifier.send_alert(
                                    title=notification_data.get("title", "交易提醒"),
                                    message=notification_data.get("body", "")
                                )
                            except Exception as e:
                                logger.error(f"发送 Webhook 告警失败: {e}")
                return order
        
        return None
    except Exception as e:
        logger.error(f"策略执行失败 (MA交叉): {symbol}, {e}")
        return None


def test_open_position(future_executor):
    """测试开仓功能"""
    logger.info("测试开仓功能...")
    
    if not TQSDK_AVAILABLE:
        logger.warning("TQSDK 未安装")
        return
    
    if not future_executor.connected:
        logger.error("期货账户连接失败")
        return
    
    # 测试开仓 - 使用主连合约
    symbol = "rb888"
    tqsdk_symbol = format_tqsdk_symbol(symbol)
    
    try:
        logger.info(f"测试合约: {tqsdk_symbol}")
        
        # 获取当前价格作为限价
        klines = future_executor.api.get_kline_serial(tqsdk_symbol, duration_seconds=300, data_length=1)
        logger.info(f"获取K线数据: {len(klines)} 条")
        
        if len(klines) > 0:
            current_price = klines['close'][-1]
            logger.info(f"当前价格: {current_price}")
            
            # 使用限价单
            logger.info("准备下单...")
            order = future_executor.place_order(
                symbol=tqsdk_symbol,
                direction="BUY",
                offset="OPEN",
                volume=1,
                limit_price=current_price
            )
            
            if order:
                logger.info(f"测试开仓成功: {symbol}, 订单ID: {order.order_id}")
                # 同步到数据库
                db = next(get_db())
                future_executor.sync_to_db(db)
                db.commit()
                db.close()
            else:
                logger.error("测试开仓失败")
        else:
            logger.error("获取价格失败")
    except Exception as e:
        logger.error(f"测试开仓出错: {e}")
        import traceback
        traceback.print_exc()

def main():
    # 初始化日志
    from app.core.logging import setup_logging
    setup_logging()
    
    logger.info("策略引擎启动中...")
    
    # 导入必要的模块
    from app.models.strategy import Strategy, StrategyStatus
    from app.models.position import Position, PositionMarket
    from app.config import settings
    from app.core.cache import cache
    
    # 初始化缓存
    cache.init()
    
    if not TQSDK_AVAILABLE:
        logger.warning("TQSDK 未安装")
    
    # 初始化执行器 - 分别为实盘和模拟盘创建独立的执行器实例
    future_executor_sim = get_future_executor(new_instance=True)
    future_executor_real = get_future_executor(new_instance=True)
    stock_executor = get_stock_executor()
    
    # 标记执行器是否已连接
    future_sim_connected = False
    future_real_connected = False
    
    # 记录上次策略执行时间
    last_strategy_run_time = 0
    
    # 记录上次交易时间判断结果
    last_trading_time_check = 0
    last_is_trading = False
    
    while True:
        try:
            db = next(get_db())
            
            # 检查连接健康状况并尝试重连（每轮循环都执行，频率由 sleep 决定）
            current_time = time.time()
            
            # 连接检查 - 每次循环都检查连接状态
            logger.info("开始连接检查...")
            # 连接模拟盘期货账户
            try:
                logger.info(f"模拟盘当前连接状态: {future_executor_sim.connected}")
                if not future_executor_sim.connected or not future_executor_sim.is_healthy():
                    logger.info("检测到模拟盘连接断开，尝试自动重连...")
                    if settings.future_sim_account_id and settings.future_sim_password:
                        result = future_executor_sim.connect(settings.future_sim_account_id, settings.future_sim_password, is_sim=True)
                    else:
                        result = False
                    future_sim_connected = future_executor_sim.connected
                    logger.info(f"模拟盘连接结果: {result}, 连接状态: {future_executor_sim.connected}")
                else:
                    logger.info("模拟盘连接正常")
            except Exception as e:
                logger.error(f"重连模拟盘失败: {e}")
                import traceback
                logger.error(traceback.format_exc())
            
            # 连接股票账户
            try:
                logger.info(f"股票账户当前连接状态: {stock_executor.connected}")
                if not stock_executor.connected:
                    result = stock_executor.connect(settings.stock_sim_account_id, settings.stock_sim_password, is_sim=True)
                    logger.info(f"股票账户连接结果: {result}, 连接状态: {stock_executor.connected}")
                else:
                    logger.info("股票账户连接正常")
            except Exception as e:
                logger.error(f"重连股票账户失败: {e}")
                import traceback
                logger.error(traceback.format_exc())
            
            # 策略执行逻辑：仅在分钟切换时执行（或间隔 > 55s）
            should_run_strategy = (current_time - last_strategy_run_time >= 55)
            
            if should_run_strategy:
                last_strategy_run_time = current_time
                logger.info(f"开始执行周期性策略检查: {time.strftime('%Y-%m-%d %H:%M:%S')}")
            
            # 每30秒检查一次交易时间，减少重复计算
            if current_time - last_trading_time_check >= 30:
                # 检查当前是否处于交易时间（根据市场类型）
                is_trading = False
                
                # 对于期货市场
                if future_executor_sim.connected:
                    is_trading = future_executor_sim.is_trading_hours()
                elif future_executor_real.connected:
                    is_trading = future_executor_real.is_trading_hours()
                # 对于股票市场
                elif stock_executor.connected:
                    is_trading = stock_executor.is_trading_hours()
                
                last_trading_time_check = current_time
                last_is_trading = is_trading
            else:
                is_trading = last_is_trading
            
            # 如果没有到策略执行时间，且连接正常，且不处于交易时间，则跳过耗时的策略计算
            if not should_run_strategy and (future_executor_sim.connected or future_executor_real.connected or stock_executor.connected) and not is_trading:
                logger.debug("当前不在交易时间，跳过策略执行")
                time.sleep(1)
                db.close()
                continue
            
            strategies = db.query(Strategy).all()
            
            # 检查每个策略的持仓列表，控制交易引擎的开启和关闭
            for strategy in strategies:
                user_id = strategy.user_id
                
                # 检查用户的持仓列表
                positions = db.query(Position).filter(Position.user_id == user_id, Position.market == PositionMarket.future).all()
                
                # 尊重用户设置的策略状态，不强制修改
                # 只有当策略状态为 running 时才执行策略逻辑
                logger.info(f"用户 {user_id} 策略状态: {strategy.status}")
                
                # 记录持仓状态（只在策略执行时记录，减少日志输出）
                if should_run_strategy:
                    if positions:
                        logger.info(f"用户 {user_id} 有 {len(positions)} 笔持仓")
                    else:
                        logger.info(f"用户 {user_id} 没有持仓，策略仍然运行以分析市场数据")
            
            # 只处理状态为 running 的策略
            running_strategies = [s for s in strategies if s.status == StrategyStatus.running]
            if not running_strategies:
                logger.info("没有运行中的策略，跳过执行")
                db.close()
                time.sleep(1)
                continue
            
            for strategy in running_strategies:
                user_id = strategy.user_id
                
                # 连接实盘期货账户（只在有策略需要执行时检查）
                try:
                    from app.core.runtime_settings import get_trading_enabled

                    if get_trading_enabled() and (not future_executor_real.connected or not future_executor_real.is_healthy()):
                        future_account = db.query(FutureAccount).filter(FutureAccount.user_id == user_id, FutureAccount.mode == "real").first()
                        if future_account and future_account.account_id and future_account.future_company and future_account.password_encrypted:
                            logger.info("检测到实盘连接断开，尝试自动重连...")
                            password = None
                            try:
                                password = decrypt_account_password(future_account.password_encrypted)
                            except Exception as e:
                                logger.error(f"解密实盘密码失败: {e}")
                            future_executor_real.connect(
                                future_account.account_id, 
                                password, 
                                is_sim=False,
                                future_company=future_account.future_company
                            )
                            future_real_connected = future_executor_real.connected
                except Exception as e:
                    logger.error(f"重连实盘失败: {e}")


                config = _normalize_strategy_config(strategy.config)
                symbols = config.get('symbols', [])
                risk_config = config.get('risk', {})
                
                for symbol_config in symbols:
                    if not symbol_config.get('enabled', False):
                        continue
                    
                    symbol = symbol_config.get('code')
                    market = symbol_config.get('market', 'future')
                    mode = symbol_config.get('mode', 'sim')
                    if not symbol:
                        continue
                    
                    # 根据市场类型选择执行器
                    if market == 'stock':
                        executor = stock_executor
                        logger.info(f"执行股票策略: {symbol}")
                        if stock_executor.connected:
                            stock_executor.sync_to_db(db)
                    else:
                        # 根据品种的交易模式选择执行器
                        if mode == 'real' and future_real_connected:
                            executor = future_executor_real
                            logger.info(f"使用实盘执行器: {symbol}")
                        else:
                            executor = future_executor_sim
                            logger.info(f"使用模拟盘执行器: {symbol}")
                        
                        # 期货策略执行
                        if not executor.connected:
                            try:
                                desired_mode = "real" if mode == "real" else "sim"
                                future_account = db.query(FutureAccount).filter(FutureAccount.user_id == user_id, FutureAccount.mode == desired_mode).first()
                                if future_account and future_account.account_id and future_account.future_company and future_account.password_encrypted:
                                    password = None
                                    try:
                                        password = decrypt_account_password(future_account.password_encrypted)
                                    except Exception as e:
                                        logger.error(f"解密期货账户密码失败: {e}")
                                    is_sim = desired_mode != "real"
                                    if (not is_sim) and (not get_trading_enabled()):
                                        logger.error("trading_enabled=false，跳过实盘连接")
                                    else:
                                        executor.connect(
                                            future_account.account_id, 
                                            password, 
                                            is_sim=is_sim,
                                            future_company=future_account.future_company
                                        )
                                        if is_sim:
                                            future_sim_connected = executor.connected
                                        else:
                                            future_real_connected = executor.connected
                            except Exception as e:
                                logger.error(f"连接执行器失败: {e}")
                            logger.warning(f"执行器未连接，跳过 {symbol}")
                            continue
                        
                        # 根据配置选择策略（默认使用MA30/90策略）
                        strategy_type = symbol_config.get('strategy_type', 'ma_fallback')
                        
                        if strategy_type == 'trading_system' and TradingSystem is not None:
                            execute_strategy_with_trading_system(
                                symbol,
                                symbol_config,
                                config,
                                executor,
                                db,
                                user_id
                            )
                        else:
                            execute_strategy_ma_fallback(
                                symbol,
                                symbol_config,
                                config,
                                executor,
                                db,
                                user_id
                            )
            
            # 同步数据到数据库
            if future_executor_sim.connected:
                # 遍历所有用户，为每个用户同步数据
                users = db.query(User).all()
                for user in users:
                    user_id = user.id
                    future_executor_sim.user_id = user_id
                    
                    # 检查策略状态
                    from app.models.strategy import Strategy, StrategyStatus
                    strategy = db.query(Strategy).filter(Strategy.user_id == user_id).first()
                    if strategy and strategy.status == StrategyStatus.paused:
                        logger.info(f"用户 {user_id} 的策略状态为暂停，跳过同步数据")
                        continue
                    
                    # 检查是否有持仓记录，如果没有，跳过同步数据
                    from app.models.position import Position, PositionMarket
                    db_positions = db.query(Position).filter(Position.user_id == user_id, Position.market == PositionMarket.future).all()
                    if not db_positions:
                        logger.info(f"用户 {user_id} 没有持仓记录，跳过同步数据")
                        continue
                    
                    # 同步数据到数据库
                    future_executor_sim.sync_to_db(db)
                    logger.info(f"同步用户 {user_id} 模拟盘期货账户数据到数据库")
                    
                    # 检查是否有持仓记录
                    db_positions = db.query(Position).filter(Position.user_id == user_id, Position.market == PositionMarket.future).all()
                    if db_positions:
                        logger.info(f"用户 {user_id} 仍然有 {len(db_positions)} 条持仓记录")
                        # 打印持仓记录的详细信息
                        for pos in db_positions:
                            logger.info(f"持仓记录: id={pos.id}, symbol={pos.symbol}, user_id={pos.user_id}, updated_at={pos.updated_at}")
                    else:
                        logger.info(f"用户 {user_id} 没有持仓记录")
                    
                    if strategy:
                        logger.info(f"用户 {user_id} 的策略状态: {strategy.status}")
                    else:
                        logger.info(f"用户 {user_id} 没有策略")
                
                # 全局风险监控 (模拟盘)
                try:
                    risk_manager = get_risk_manager()
                    # 遍历所有用户的账户和持仓
                    users = db.query(User).all()
                    for user in users:
                        user_id = user.id
                        account = db.query(Account).filter(Account.user_id == user_id).first()
                        positions = db.query(Position).filter(Position.user_id == user_id, Position.mode == "sim").all()
                        
                        if account:
                            risk_degree = risk_manager.calculate_risk_degree(account, positions)
                            logger.info(f"用户 {user_id} 模拟盘风险度: {risk_degree}%")
                            
                            from app.core.cache_utils import set_cache
                            set_cache("risk_degree", risk_degree, user_id=user_id, mode="sim")
                            
                            # 只有在交易时间且风险超标时才触发强平
                            from app.services.trading_rules import TradingRules
                            if TradingRules.is_trading_time("au") and risk_manager.check_liquidation_trigger(account, positions):
                                logger.warning(f"用户 {user_id} 模拟盘触发风控强平！")
                                risk_manager.trigger_liquidation(user_id, db, future_executor_sim)
                                # 发送告警
                                from app.core.alert import notifier
                                notifier.send_alert("模拟盘强平告警", f"用户 {user_id} 模拟盘风险度达到 {risk_degree}%，已执行全仓强平。")
                except Exception as e:
                    logger.error(f"模拟盘风险监控失败: {e}")

            if future_executor_real.connected:
                # 遍历所有用户，为每个用户同步数据
                users = db.query(User).all()
                for user in users:
                    user_id = user.id
                    future_executor_real.user_id = user_id
                    future_executor_real.sync_to_db(db)
                    logger.info(f"同步用户 {user_id} 实盘期货账户数据到数据库")
                
                # 全局风险监控 (实盘)
                try:
                    risk_manager = get_risk_manager()
                    # 遍历所有用户的账户和持仓
                    users = db.query(User).all()
                    for user in users:
                        user_id = user.id
                        account = db.query(Account).filter(Account.user_id == user_id).first()
                        positions = db.query(Position).filter(Position.user_id == user_id, Position.mode == "real").all()
                        
                        if account:
                            risk_degree = risk_manager.calculate_risk_degree(account, positions)
                            logger.info(f"用户 {user_id} 实盘风险度: {risk_degree}%")
                            
                            from app.core.cache_utils import set_cache
                            set_cache("risk_degree", risk_degree, user_id=user_id, mode="real")
                            
                            # 只有在交易时间且风险超标时才触发强平
                            from app.services.trading_rules import TradingRules
                            if TradingRules.is_trading_time("au") and risk_manager.check_liquidation_trigger(account, positions):
                                logger.error(f"用户 {user_id} 实盘触发风控强平！")
                                risk_manager.trigger_liquidation(user_id, db, future_executor_real)
                                # 发送告警
                                from app.core.alert import notifier
                                notifier.send_alert("实盘强平告警", f"用户 {user_id} 实盘风险度达到 {risk_degree}%，已执行全仓强平！", level="error")
                except Exception as e:
                    logger.error(f"实盘风险监控失败: {e}")
            if stock_executor.connected:
                stock_executor.sync_to_db(db)
                logger.info("同步股票账户数据到数据库")
            
            db.commit()
            
            # 清除相关缓存，确保数据一致性
            try:
                from app.core.cache import cache
                # 遍历所有用户，清除相关缓存
                users = db.query(User).all()
                for user in users:
                    user_id = user.id
                    cache.clear_pattern(f"data:{user_id}:dashboard*")
                    cache.clear_pattern(f"data:{user_id}:positions*")
                    cache.clear_pattern(f"data:{user_id}:account*")
                    cache.clear_pattern(f"dashboard:{user_id}:*")
                    cache.clear_pattern(f"positions:{user_id}:*")
                    cache.clear_pattern(f"account:{user_id}:*")
                    logger.info(f"清除用户 {user_id} 的相关缓存，确保数据一致性")
            except Exception as e:
                logger.error(f"清除缓存失败: {e}")
            
        except Exception as e:
            logger.error(f"策略引擎执行出错: {e}")
            try:
                db.rollback()
            except:
                pass
        finally:
            try:
                db.close()
            except:
                pass
        
        # 将轮询频率改为 5 秒，以实现快速重连监控
        time.sleep(5)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        import traceback
        print("\n" + "="*50)
        print("策略引擎发生严重错误并退出:")
        print(str(e))
        traceback.print_exc()
        print("="*50)
        input("\n按回车键关闭窗口...")
