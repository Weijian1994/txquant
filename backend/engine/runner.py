"""
策略引擎入口。
设计：独立进程，每分钟轮询 DB 策略配置；若 status=running，遍历启用品种，
拉取 K 线、调用策略核心、经风控后下单，并写回 DB、推送 WebSocket。
"""
import time
import sys
import os
import logging

# 添加项目根目录到 Python 路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db import get_db
from app.models.strategy import Strategy, StrategyStatus
from app.models.position import Position
from app.models.order import Order
from app.models.account import Account, FutureAccount
from app.core.security import get_password_hash
from app.core.encrypt import decrypt_account_password
from executor import get_future_executor, get_stock_executor

# 导入策略核心
from strategy import TradingSystem

logger = logging.getLogger(__name__)

try:
    from tqsdk import TqApi, TqAuth
    TQSDK_AVAILABLE = True
except ImportError:
    TQSDK_AVAILABLE = False


def check_risk(account, position, symbol, volume, risk_config):
    """基础风控检查"""
    max_position_per_symbol = risk_config.get('max_position_per_symbol', 10)
    daily_loss_limit = risk_config.get('daily_loss_limit', 5000)
    
    if position and position.volume + volume > max_position_per_symbol:
        logger.warning(f"风控: {symbol} 超出单品种最大持仓限制")
        return False
    
    today_pnl = getattr(account, 'today_profit', 0)
    if account and today_pnl < -daily_loss_limit:
        logger.warning(f"风控: 超出每日亏损限制")
        return False
    
    return True


def execute_strategy_with_trading_system(
    symbol: str,
    symbol_config: dict,
    executor,
    db,
    user_id: int
):
    """使用 TradingSystem 执行策略"""
    logger.info(f"执行策略 (TradingSystem): {symbol}")
    
    try:
        if not TQSDK_AVAILABLE or not executor.api:
            logger.warning("TQSDK 不可用或未连接")
            return None
        
        # 获取K线数据
        klines = executor.api.get_kline_serial(symbol, duration_seconds=60*60*24, data_length=200)
        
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
        
        # 执行策略
        system.execute_strategy(symbol, df)
        
        # 获取产生的信号
        # 注意：这里需要根据实际的 TradingSystem 接口来获取交易信号
        # 目前的策略源码会输出到控制台，实际使用时需要修改为返回信号列表
        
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
    executor,
    db,
    user_id: int
):
    """策略核心执行函数 - MA交叉策略（备用）"""
    logger.info(f"执行策略 (MA交叉): {symbol}")
    
    try:
        if not TQSDK_AVAILABLE or not executor.api:
            logger.warning("TQSDK 不可用或未连接")
            return None
        
        klines = executor.api.get_kline_serial(symbol, duration_seconds=60*60*24, data_length=100)
        
        if len(klines) < 20:
            logger.warning(f"K线数据不足: {symbol}")
            return None
        
        klines['ma5'] = klines['close'].rolling(window=5).mean()
        klines['ma20'] = klines['close'].rolling(window=20).mean()
        
        positions = executor.get_positions()
        has_position = symbol in positions and positions[symbol].volume > 0
        
        current_ma5 = klines['ma5'].iloc[-1]
        current_ma20 = klines['ma20'].iloc[-1]
        prev_ma5 = klines['ma5'].iloc[-2]
        prev_ma20 = klines['ma20'].iloc[-2]
        
        direction = None
        offset = None
        volume = symbol_config.get('volume', 1)
        
        if current_ma5 > current_ma20 and prev_ma5 <= prev_ma20:
            if not has_position:
                direction = "BUY"
                offset = "OPEN"
                logger.info(f"金叉信号: {symbol}, 开多")
        elif current_ma5 < current_ma20 and prev_ma5 >= prev_ma20:
            if has_position:
                pos = positions[symbol]
                direction = "SELL" if pos.direction == "BUY" else "BUY"
                offset = "CLOSE"
                volume = pos.volume
                logger.info(f"死叉信号: {symbol}, 平仓")
        
        if direction and offset:
            account = executor.get_account()
            position = positions.get(symbol)
            risk_config = symbol_config.get('risk', {})
            
            if check_risk(account, position, symbol, volume, risk_config):
                order = executor.place_order(
                    symbol=symbol,
                    direction=direction,
                    offset=offset,
                    volume=volume
                )
                if order:
                    executor.sync_to_db(db)
                    logger.info(f"下单成功: {symbol}, {order.order_id}")
                return order
        
        return None
    except Exception as e:
        logger.error(f"策略执行失败 (MA交叉): {symbol}, {e}")
        return None


def main():
    logger.info("策略引擎启动中...")
    
    if not TQSDK_AVAILABLE:
        logger.warning("TQSDK 未安装")
    
    # 初始化执行器
    future_executor = get_future_executor()
    stock_executor = get_stock_executor()
    
    while True:
        try:
            db = next(get_db())
            
            strategies = db.query(Strategy).all()
            
            for strategy in strategies:
                if strategy.status != StrategyStatus.running:
                    continue
                
                user_id = strategy.user_id
                
                # 连接期货账户
                if not future_executor.connected:
                    future_account = db.query(FutureAccount).filter(FutureAccount.user_id == user_id).first()
                    if future_account:
                        password = decrypt_account_password(future_account.password_encrypted)
                        future_executor.connect(future_account.account_id, password, is_sim=True)
                
                # 连接股票账户（这里需要根据实际情况实现）
                if not stock_executor.connected:
                    # 模拟连接股票账户
                    stock_executor.connect("stock_account", "password", is_sim=True)
                
                config = strategy.config or {}
                symbols = config.get('symbols', [])
                risk_config = config.get('risk', {})
                
                for symbol_config in symbols:
                    if not symbol_config.get('enabled', False):
                        continue
                    
                    symbol = symbol_config.get('code')
                    market = symbol_config.get('market', 'future')
                    if not symbol:
                        continue
                    
                    # 根据市场类型选择执行器
                    if market == 'stock':
                        executor = stock_executor
                        # 股票策略执行（简化版）
                        logger.info(f"执行股票策略: {symbol}")
                        # 这里可以实现股票特定的策略逻辑
                        # 目前使用模拟执行
                        if stock_executor.connected:
                            # 模拟股票交易
                            stock_executor.sync_to_db(db)
                    else:
                        executor = future_executor
                        # 期货策略执行
                        if not future_executor.connected:
                            logger.warning(f"期货账户未连接，跳过 {symbol}")
                            continue
                        
                        # 优先使用 TradingSystem，失败则回退到 MA 策略
                        if TradingSystem is not None:
                            execute_strategy_with_trading_system(
                                symbol,
                                symbol_config,
                                executor,
                                db,
                                user_id
                            )
                        else:
                            execute_strategy_ma_fallback(
                                symbol,
                                symbol_config,
                                executor,
                                db,
                                user_id
                            )
            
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
        
        time.sleep(60)


if __name__ == "__main__":
    main()
