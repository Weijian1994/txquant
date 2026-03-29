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

# 强制设置系统输出编码为 UTF-8，防止在部分终端乱码
if sys.platform.startswith('win'):
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

# 添加项目根目录到 Python 路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 确保使用正确的数据库配置
db_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'txquant.db')
os.environ['DATABASE_URL'] = f'sqlite:///{db_path}'

from app.db import get_db
from app.config import settings
print("数据库连接URL:", settings.database_url)
from app.models.strategy import Strategy, StrategyStatus
from app.models.position import Position
from app.models.order import Order
from app.models.account import Account, FutureAccount
from app.core.security import get_password_hash
from app.core.encrypt import decrypt_account_password
from executor import get_future_executor, get_stock_executor

# 导入策略核心
import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from strategy import TradingSystem

logger = logging.getLogger(__name__)

try:
    from tqsdk import TqApi, TqAuth
    TQSDK_AVAILABLE = True
except ImportError:
    TQSDK_AVAILABLE = False


def get_exchange_prefix(symbol: str) -> str:
    """获取期货品种对应的交易所前缀"""
    # 常见期货品种的交易所映射
    exchange_map = {
        # 上海期货交易所
        'cu': 'SHFE',  # 铜
        'al': 'SHFE',  # 铝
        'zn': 'SHFE',  # 锌
        'pb': 'SHFE',  # 铅
        'ni': 'SHFE',  # 镍
        'sn': 'SHFE',  # 锡
        'au': 'SHFE',  # 黄金
        'ag': 'SHFE',  # 白银
        'rb': 'SHFE',  # 螺纹钢
        'wr': 'SHFE',  # 线材
        'hc': 'SHFE',  # 热轧卷板
        'fu': 'SHFE',  # 燃料油
        'sc': 'INE',   # 原油
        'lu': 'INE',   # 低硫燃料油
        'pg': 'INE',   # 液化石油气
        'br': 'INE',   # 20号胶
        # 大连商品交易所
        'm': 'DCE',    # 豆粕
        'y': 'DCE',    # 豆油
        'a': 'DCE',    # 豆一
        'b': 'DCE',    # 豆二
        'p': 'DCE',    # 棕榈油
        'c': 'DCE',    # 玉米
        'cs': 'DCE',   # 玉米淀粉
        'l': 'DCE',    # 塑料
        'v': 'DCE',    # PVC
        'pp': 'DCE',   # PP
        'j': 'DCE',    # 焦炭
        'jm': 'DCE',   # 焦煤
        'i': 'DCE',    # 铁矿石
        'eg': 'DCE',   # 乙二醇
        'eb': 'DCE',   # 苯乙烯
        'st': 'DCE',   # 粳米
        'rr': 'DCE',   # 粳米
        # 郑州商品交易所
        'czce': 'CZCE',  # 郑州商品交易所前缀
        'sr': 'CZCE',  # 白糖
        'cf': 'CZCE',  # 棉花
        'pm': 'CZCE',  # 普麦
        'rm': 'CZCE',  # 菜粕
        'rs': 'CZCE',  # 菜籽
        'oi': 'CZCE',  # 菜油
        'fg': 'CZCE',  # 玻璃
        'ma': 'CZCE',  # 甲醇
        'ta': 'CZCE',  # PTA
        'zc': 'CZCE',  # 动力煤
        'sp': 'CZCE',  # 棉纱
        'ri': 'CZCE',  # 早籼稻
        'lr': 'CZCE',  # 晚籼稻
        'wh': 'CZCE',  # 小麦
        # 中金所
        'if': 'CFFEX', # 沪深300股指
        'ih': 'CFFEX', # 上证50股指
        'ic': 'CFFEX', # 中证500股指
        'tf': 'CFFEX', # 10年期国债
        't': 'CFFEX',  # 5年期国债
        'ts': 'CFFEX', # 2年期国债
        # 广州期货交易所
        'ss': 'GFEX',  # 工业硅
        'pb2': 'GFEX', # 铅
        'al2': 'GFEX', # 铝
    }
    
    # 提取品种代码前缀（1-2个字母）
    import re
    match = re.match(r'^([a-zA-Z]{1,2})', symbol)
    if match:
        product_code = match.group(1).lower()
        return exchange_map.get(product_code, 'SHFE')  # 默认返回上海期货交易所
    
    return 'SHFE'  # 默认返回上海期货交易所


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
    
    # 如果已经是TQSDK格式（包含.），直接返回
    if '.' in symbol:
        return symbol
    
    # 获取交易所前缀
    exchange = get_exchange_prefix(symbol)
    # 组合成TQSDK格式
    return f"{exchange}.{symbol}"


# 导入风控管理器
from .risk_manager import get_risk_manager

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
        
        # 获取K线数据 - 使用TQSDK格式的合约代码
        klines = executor.api.get_kline_serial(tqsdk_symbol, duration_seconds=60*15, data_length=200)
        
        if len(klines) < 60:
            logger.warning(f"K线数据不足: {symbol}")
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
        account = executor.get_account()
        total_capital = account.balance + account.float_profit if account else 100000
        system = TradingSystem(total_capital=total_capital)
        
        # 应用品种系数（流动性、趋势性、波动性）
        # 注意：这里可以根据系数调整策略参数
        liquidity_coeff = symbol_config.get('liquidity', 1.0)
        trend_coeff = symbol_config.get('trend', 1.0)
        volatility_coeff = symbol_config.get('volatility', 1.0)
        
        logger.info(f"品种系数 - 流动性: {liquidity_coeff}, 趋势性: {trend_coeff}, 波动性: {volatility_coeff}")
        
        # 执行策略，传递品种系数
        signals = system.execute_strategy(
            symbol, 
            df, 
            liquidity_coeff=liquidity_coeff, 
            trend_coeff=trend_coeff, 
            volatility_coeff=volatility_coeff
        )
        
        # 执行交易信号
        if signals:
            logger.info(f"执行 {len(signals)} 个交易信号")
            positions = executor.get_positions()
            has_position = tqsdk_symbol in positions and positions[tqsdk_symbol].volume > 0
            
            # 一次性获取风控管理器和风控配置
            risk_manager = get_risk_manager()
            risk_config = config.get('risk', {})
            symbol_risk_config = symbol_config.get('risk', {})
            
            # 获取当前价格作为限价（SHFE等交易所不支持市价单）
            current_price = klines['close'].iloc[-1]
            
            for signal in signals:
                # 确保信号使用TQSDK格式的symbol
                signal.symbol = tqsdk_symbol
                
                direction = signal.direction
                # 根据信号类型和当前持仓状态决定开平方向
                if not has_position:
                    offset = "OPEN"
                else:
                    # 如果已有持仓，根据信号方向决定是平仓还是反手
                    current_pos = positions[tqsdk_symbol]
                    if current_pos.direction == direction:
                        # 同方向，继续开仓
                        offset = "OPEN"
                    else:
                        # 反方向，先平仓
                        offset = "CLOSE"
                
                # 计算合适的仓位大小
                volume = symbol_config.get('volume', 1)
                
                # 检查风控
                position = positions.get(tqsdk_symbol)
                
                # 1. 检查账户风险度 (仅在开仓时检查)
                if offset == "OPEN":
                    # 获取当前所有持仓
                    db_positions = db.query(Position).filter(Position.user_id == user_id).all()
                    risk_degree = risk_manager.calculate_risk_degree(account, db_positions)
                    
                    # 如果风险度超过 80%，禁止开新仓
                    if risk_degree > 80:
                        logger.warning(f"风控拦截: 当前风险度 {risk_degree}% 过高，禁止开新仓")
                        continue # 跳过当前信号
                
                # 2. 执行基础风控检查 (持仓限制、每日亏损等)
                if check_risk(account, position, tqsdk_symbol, volume, risk_config, symbol_risk_config):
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
                
                klines = executor.api.get_kline_serial(tqsdk_symbol, duration_seconds=60, data_length=1)
                if len(klines) > 0:
                    current_price = klines['close'][-1]
                    # 模拟环境中手动注入 current_price
                    if mode == 'sim' and current_price == 0:
                        current_price = system.executor.positions[tqsdk_symbol]['entry_price'] # 兜底
                    
                    # 监控止盈止损
                    closed_trades = system.executor.monitor_and_close(current_price, tqsdk_symbol)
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
    """策略核心执行函数 - MA交叉策略（备用）"""
    # 实盘/模拟盘不做主连映射，直接使用原始合约代码
    # 但需要格式化为TQSDK格式（添加交易所前缀）
    tqsdk_symbol = format_tqsdk_symbol(symbol)
    logger.info(f"执行策略 (MA交叉): {symbol} -> {tqsdk_symbol}")
    
    try:
        if not TQSDK_AVAILABLE or not executor.api:
            logger.warning("TQSDK 不可用或未连接")
            return None
        
        # 获取参数 - 切换为速通模式 (2/5)
        fast_period = 2
        slow_period = 5
        logger.info(f"速通模式参数 - 快线: {fast_period}, 慢线: {slow_period}")

        # 获取K线数据 - 切换为 1 分钟周期，加速信号产生
        klines = executor.api.get_kline_serial(tqsdk_symbol, duration_seconds=60, data_length=100)
        
        # 诊断：输出当前最新 K 线的时间和价格
        if len(klines) > 0:
            last_k = klines.iloc[-1]
            from datetime import datetime
            k_time = datetime.fromtimestamp(last_k.datetime / 1e9).strftime('%H:%M:%S')
            logger.info(f"[{symbol}] 最新K线时间: {k_time}, 收盘价: {last_k.close:.2f}")
        
        if len(klines) < slow_period + 5:
            logger.warning(f"K线数据不足: {symbol} (当前数量: {len(klines)}, 需要: {slow_period + 5})")
            return None
        
        klines['fast_ma'] = klines['close'].rolling(window=fast_period).mean()
        klines['slow_ma'] = klines['close'].rolling(window=slow_period).mean()
        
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
        has_position = tqsdk_symbol in positions and positions[tqsdk_symbol].volume > 0
        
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
                logger.info(f"状态信号: {symbol}, 开多 ({fast_period}/{slow_period})")
        elif current_fast < current_slow:
            if has_position:
                pos = positions[tqsdk_symbol]
                # 仅当持有多头时才平仓
                if pos.direction == "BUY":
                    direction = "SELL"
                    offset = "CLOSE"
                    volume = pos.volume
                    logger.info(f"状态信号: {symbol}, 平仓 ({fast_period}/{slow_period})")
        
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
            
            # 2. 执行基础风控检查 (持仓限制、每日亏损等)
            if check_risk(account, position, tqsdk_symbol, volume, risk_config, symbol_risk_config):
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
        klines = future_executor.api.get_kline_serial(tqsdk_symbol, duration_seconds=60, data_length=1)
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
    
    # 初始化缓存
    from app.core.cache import cache
    cache.init()
    
    if not TQSDK_AVAILABLE:
        logger.warning("TQSDK 未安装")
    
    # 初始化执行器 - 分别为实盘和模拟盘创建独立的执行器实例
    # 使用 new_instance=True 确保 sim 和 real 是不同的 TqApi 连接
    future_executor_sim = get_future_executor(new_instance=True)
    future_executor_real = get_future_executor(new_instance=True)
    stock_executor = get_stock_executor()
    
    # 标记执行器是否已连接
    future_sim_connected = False
    future_real_connected = False
    
    # 记录上次策略执行时间
    last_strategy_run_time = 0
    
    while True:
        try:
            db = next(get_db())
            
            # 检查连接健康状况并尝试重连（每轮循环都执行，频率由 sleep 决定）
            current_time = time.time()
            
            # 策略执行逻辑：仅在分钟切换时执行（或间隔 > 55s）
            should_run_strategy = (current_time - last_strategy_run_time >= 55)
            
            if should_run_strategy:
                last_strategy_run_time = current_time
                logger.info(f"开始执行周期性策略检查: {time.strftime('%Y-%m-%d %H:%M:%S')}")
            
            strategies = db.query(Strategy).all()
            
            for strategy in strategies:
                if strategy.status != StrategyStatus.running:
                    continue
                
                user_id = strategy.user_id
                
                # 连接模拟盘期货账户
                try:
                    from app.config import settings
                    if not future_executor_sim.connected or not future_executor_sim.is_healthy():
                        logger.info("检测到模拟盘连接断开，尝试自动重连...")
                        future_executor_sim.connect(settings.future_sim_account_id, settings.future_sim_password, is_sim=True)
                        future_sim_connected = future_executor_sim.connected
                except Exception as e:
                    logger.error(f"重连模拟盘失败: {e}")
                
                # 连接实盘期货账户
                try:
                    if not future_executor_real.connected or not future_executor_real.is_healthy():
                        future_account = db.query(FutureAccount).filter(FutureAccount.user_id == user_id).first()
                        if future_account:
                            logger.info("检测到实盘连接断开，尝试自动重连...")
                            password = decrypt_account_password(future_account.password_encrypted)
                            future_executor_real.connect(future_account.account_id, password, is_sim=False)
                            future_real_connected = future_executor_real.connected
                except Exception as e:
                    logger.error(f"重连实盘失败: {e}")
                
                # 连接股票账户
                if not stock_executor.connected:
                    from app.config import settings
                    stock_executor.connect(settings.stock_sim_account_id, settings.stock_sim_password, is_sim=True)
                
                # 如果没有到策略执行时间，且连接正常，则跳过耗时的策略计算
                if not should_run_strategy and (future_executor_sim.connected or future_executor_real.connected):
                    continue

                config = strategy.config or {}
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
                            logger.warning(f"执行器未连接，跳过 {symbol}")
                            continue
                        
                        # 根据配置选择策略
                        strategy_type = symbol_config.get('strategy_type', 'trading_system')
                        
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
                future_executor_sim.sync_to_db(db)
                logger.info("同步模拟盘期货账户数据到数据库")
                
                # 全局风险监控 (模拟盘)
                try:
                    risk_manager = get_risk_manager()
                    account = db.query(Account).filter(Account.user_id == 1).first()
                    positions = db.query(Position).filter(Position.user_id == 1, Position.mode == "sim").all()
                    
                    risk_degree = risk_manager.calculate_risk_degree(account, positions)
                    logger.info(f"模拟盘风险度: {risk_degree}%")
                    
                    # 缓存风险度到 Redis 供前端显示
                    cache.set("risk:degree:sim", risk_degree, expire=60)
                    
                    # 只有在交易时间且风险超标时才触发强平
                    from app.services.trading_rules import TradingRules
                    if TradingRules.is_trading_time("au") and risk_manager.check_liquidation_trigger(account, positions):
                        logger.warning("模拟盘触发风控强平！")
                        risk_manager.trigger_liquidation(1, db, future_executor_sim)
                        # 发送告警
                        from app.core.alert import notifier
                        notifier.send_alert("模拟盘强平告警", f"模拟盘风险度达到 {risk_degree}%，已执行全仓强平。")
                except Exception as e:
                    logger.error(f"模拟盘风险监控失败: {e}")

            if future_executor_real.connected:
                future_executor_real.sync_to_db(db)
                logger.info("同步实盘期货账户数据到数据库")
                
                # 全局风险监控 (实盘)
                try:
                    risk_manager = get_risk_manager()
                    account = db.query(Account).filter(Account.user_id == 1).first()
                    positions = db.query(Position).filter(Position.user_id == 1, Position.mode == "real").all()
                    
                    risk_degree = risk_manager.calculate_risk_degree(account, positions)
                    logger.info(f"实盘风险度: {risk_degree}%")
                    
                    # 缓存风险度到 Redis
                    cache.set("risk:degree:real", risk_degree, expire=60)
                    
                    # 只有在交易时间且风险超标时才触发强平
                    from app.services.trading_rules import TradingRules
                    if TradingRules.is_trading_time("au") and risk_manager.check_liquidation_trigger(account, positions):
                        logger.error("实盘触发风控强平！")
                        risk_manager.trigger_liquidation(1, db, future_executor_real)
                        # 发送告警
                        from app.core.alert import notifier
                        notifier.send_alert("实盘强平告警", f"实盘风险度达到 {risk_degree}%，已执行全仓强平！", level="error")
                except Exception as e:
                    logger.error(f"实盘风险监控失败: {e}")
            if stock_executor.connected:
                stock_executor.sync_to_db(db)
                logger.info("同步股票账户数据到数据库")
            
            db.commit()
            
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
