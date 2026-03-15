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
from executor.future_executor import get_executor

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


def execute_strategy(symbol, config, executor, db, user_id):
    """策略核心执行函数"""
    logger.info(f"执行策略: {symbol}")
    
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
        volume = config.get('volume', 1)
        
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
            risk_config = config.get('risk', {})
            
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
        logger.error(f"策略执行失败: {symbol}, {e}")
        return None


def main():
    logger.info("策略引擎启动中...")
    
    if not TQSDK_AVAILABLE:
        logger.warning("TQSDK 未安装")
    
    executor = get_executor()
    
    while True:
        try:
            db = next(get_db())
            
            strategies = db.query(Strategy).all()
            
            for strategy in strategies:
                if strategy.status != StrategyStatus.running:
                    continue
                
                user_id = strategy.user_id
                
                if not executor.connected:
                    future_account = db.query(FutureAccount).filter(FutureAccount.user_id == user_id).first()
                    if future_account:
                        password = decrypt_account_password(future_account.password_encrypted)
                        executor.connect(future_account.account_id, password, is_sim=True)
                
                if not executor.connected:
                    logger.warning(f"用户 {user_id} 期货账户未连接")
                    continue
                
                config = strategy.config or {}
                symbols = config.get('symbols', [])
                
                for symbol_config in symbols:
                    if not symbol_config.get('enabled', False):
                        continue
                    
                    symbol = symbol_config.get('code')
                    if not symbol:
                        continue
                    
                    execute_strategy(symbol, symbol_config, executor, db, user_id)
            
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
