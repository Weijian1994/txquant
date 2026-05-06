"""
数据一致性检查服务

定期验证不同数据源的数据是否一致，确保数据的准确性
"""
import time
import logging
from datetime import datetime
from typing import Dict, List, Optional

from app.core.cache import cache
from app.core.cache_utils import get_cache, set_cache
from app.db import SessionLocal
from app.models.position import Position
from app.models.account import Account
from app.services.trading_rules import TradingRules

logger = logging.getLogger(__name__)

class DataConsistencyService:
    """数据一致性检查服务"""
    
    def __init__(self):
        self.last_check_time = 0
        self.check_interval = 30  # 检查间隔（秒），从60秒改为30秒，提高数据同步的实时性
        self.sync_retries = 3  # 同步重试次数
        
    def check_data_consistency(self):
        """检查数据一致性"""
        current_time = time.time()
        if current_time - self.last_check_time < self.check_interval:
            return
        
        try:
            logger.info("开始数据一致性检查...")
            
            # 检查持仓数据一致性
            self._check_positions_consistency()
            
            # 检查账户数据一致性
            self._check_accounts_consistency()
            
            # 检查价格数据一致性
            self._check_prices_consistency()
            
            logger.info("数据一致性检查完成")
            self.last_check_time = current_time
        except Exception as e:
            logger.error(f"数据一致性检查失败: {e}")
    
    def _check_positions_consistency(self):
        """检查持仓数据一致性"""
        db = SessionLocal()
        try:
            # 从数据库获取持仓
            db_positions = db.query(Position).all()
            
            for position in db_positions:
                # 从Redis获取持仓
                redis_position = cache.hget(f"data:{position.user_id}:positions", str(position.id))
                
                if redis_position:
                    # 验证关键字段
                    if isinstance(redis_position, dict):
                        # 检查价格一致性
                        if 'current_price' in redis_position:
                            redis_price = redis_position['current_price']
                            db_price = position.current_price
                            if abs(redis_price - db_price) > 0.01:  # 允许0.01的误差
                                logger.warning(f"持仓价格不一致: ID={position.id}, Redis={redis_price}, DB={db_price}")
                                # 尝试同步，增加重试机制
                                for retry in range(self.sync_retries):
                                    try:
                                        self._sync_position_price(position, redis_price)
                                        break
                                    except Exception as e:
                                        logger.error(f"同步持仓价格失败 (重试 {retry+1}/{self.sync_retries}): {e}")
                                        time.sleep(0.5)
                else:
                    logger.warning(f"Redis中缺少持仓数据: ID={position.id}")
                    # 尝试从数据库同步到Redis，增加重试机制
                    for retry in range(self.sync_retries):
                        try:
                            self._sync_position_to_redis(position)
                            break
                        except Exception as e:
                            logger.error(f"同步持仓到Redis失败 (重试 {retry+1}/{self.sync_retries}): {e}")
                            time.sleep(0.5)
        except Exception as e:
            logger.error(f"检查持仓数据一致性失败: {e}")
        finally:
            db.close()
    
    def _check_accounts_consistency(self):
        """检查账户数据一致性"""
        db = SessionLocal()
        try:
            # 从数据库获取账户
            db_accounts = db.query(Account).all()
            
            for account in db_accounts:
                # 从Redis获取账户
                redis_account = get_cache("account", user_id=account.user_id)
                
                if redis_account:
                    # 验证关键字段
                    if isinstance(redis_account, dict):
                        # 检查总资产一致性
                        if 'total_asset' in redis_account:
                            redis_asset = redis_account['total_asset']
                            db_asset = account.total_asset
                            if abs(redis_asset - db_asset) > 0.01:  # 允许0.01的误差
                                logger.warning(f"账户总资产不一致: UserID={account.user_id}, Redis={redis_asset}, DB={db_asset}")
                                # 尝试同步，增加重试机制
                                for retry in range(self.sync_retries):
                                    try:
                                        self._sync_account_asset(account, redis_asset)
                                        break
                                    except Exception as e:
                                        logger.error(f"同步账户资产失败 (重试 {retry+1}/{self.sync_retries}): {e}")
                                        time.sleep(0.5)
                else:
                    logger.warning(f"Redis中缺少账户数据: UserID={account.user_id}")
                    # 尝试从数据库同步到Redis，增加重试机制
                    for retry in range(self.sync_retries):
                        try:
                            self._sync_account_to_redis(account)
                            break
                        except Exception as e:
                            logger.error(f"同步账户到Redis失败 (重试 {retry+1}/{self.sync_retries}): {e}")
                            time.sleep(0.5)
        except Exception as e:
            logger.error(f"检查账户数据一致性失败: {e}")
        finally:
            db.close()
    
    def _check_prices_consistency(self):
        """检查价格数据一致性"""
        db = SessionLocal()
        try:
            # 从数据库获取所有持仓的品种
            positions = db.query(Position.symbol).distinct().all()
            symbols = [p.symbol for p in positions]
            
            for symbol in symbols:
                # 从Redis获取价格
                redis_price = get_cache("price", symbol=symbol)
                
                if redis_price and "price" in redis_price:
                    # 从数据库获取价格（如果有）
                    from app.models.instrument import Instrument
                    symbol_code = symbol.split('.')[-1] if '.' in symbol else symbol
                    instrument = db.query(Instrument).filter(
                        Instrument.symbol == symbol_code,
                        Instrument.is_active == True
                    ).first()
                    
                    if instrument and instrument.last_price:
                        db_price = instrument.last_price
                        redis_price_value = redis_price["price"]
                        if abs(redis_price_value - db_price) > 0.01:  # 允许0.01的误差
                            logger.warning(f"价格数据不一致: Symbol={symbol}, Redis={redis_price_value}, DB={db_price}")
                            # 尝试同步，增加重试机制
                            for retry in range(self.sync_retries):
                                try:
                                    self._sync_price_to_db(symbol_code, redis_price_value)
                                    break
                                except Exception as e:
                                    logger.error(f"同步价格到数据库失败 (重试 {retry+1}/{self.sync_retries}): {e}")
                                    time.sleep(0.5)
                    else:
                        # 数据库中没有该品种的价格数据，尝试从Redis同步
                        logger.debug(f"数据库中缺少价格数据: Symbol={symbol}")
                        symbol_code = symbol.split('.')[-1] if '.' in symbol else symbol
                        for retry in range(self.sync_retries):
                            try:
                                self._sync_price_to_db(symbol_code, redis_price["price"])
                                break
                            except Exception as e:
                                logger.error(f"同步价格到数据库失败 (重试 {retry+1}/{self.sync_retries}): {e}")
                                time.sleep(0.5)
                else:
                    logger.warning(f"Redis中缺少价格数据: Symbol={symbol}")
        except Exception as e:
            logger.error(f"检查价格数据一致性失败: {e}")
        finally:
            db.close()
    
    def _sync_position_price(self, position: Position, price: float):
        """同步持仓价格到数据库"""
        db = SessionLocal()
        try:
            position.current_price = price
            # 重新计算浮动盈亏
            from app.services.trading_rules import TradingRules
            multiplier = TradingRules.get_multiplier(position.symbol)
            if position.direction == "long" or position.direction == 1:
                new_unrealized_pnl = (price - position.entry_price) * position.volume * multiplier
            else:
                new_unrealized_pnl = (position.entry_price - price) * position.volume * multiplier
            position.unrealized_pnl = new_unrealized_pnl - (position.fee or 0.0)
            db.commit()
            logger.info(f"同步持仓价格到数据库: ID={position.id}, Price={price}")
        except Exception as e:
            logger.error(f"同步持仓价格失败: {e}")
            db.rollback()
        finally:
            db.close()
    
    def _sync_position_to_redis(self, position: Position):
        """同步持仓到Redis"""
        try:
            try:
                volume = float(getattr(position, "volume", 0.0) or 0.0)
            except Exception:
                volume = 0.0
            if volume <= 0:
                cache.hdel(f"data:{position.user_id}:positions", str(position.id))
                return

            # 格式化时间
            formatted_created_at = None
            if position.created_at:
                if hasattr(position.created_at, 'isoformat'):
                    formatted_created_at = position.created_at.isoformat()
                else:
                    formatted_created_at = str(position.created_at)
            
            position_data = {
                "symbol": position.symbol.split('.')[-1] if '.' in position.symbol else position.symbol,
                "direction": position.direction if isinstance(position.direction, str) else ("long" if position.direction == 1 else "short"),
                "volume": volume,
                "entry_price": position.entry_price,
                "current_price": position.current_price,
                "unrealized_pnl": position.unrealized_pnl,
                "fee": position.fee or 0.0,
                "market": position.market or "future",
                "mode": position.mode or "sim",
                "created_at": formatted_created_at
            }
            
            cache.hset(f"data:{position.user_id}:positions", str(position.id), position_data)
            cache.expire(f"data:{position.user_id}:positions", 86400)
            logger.info(f"同步持仓到Redis: ID={position.id}, UserID={position.user_id}")
        except Exception as e:
            logger.error(f"同步持仓到Redis失败: {e}")
    
    def _sync_account_asset(self, account: Account, total_asset: float):
        """同步账户资产到数据库"""
        db = SessionLocal()
        try:
            account.total_asset = total_asset
            db.commit()
            logger.info(f"同步账户资产到数据库: UserID={account.user_id}, TotalAsset={total_asset}")
        except Exception as e:
            logger.error(f"同步账户资产失败: {e}")
            db.rollback()
        finally:
            db.close()
    
    def _sync_account_to_redis(self, account: Account):
        """同步账户到Redis"""
        try:
            # 计算浮动盈亏：用 today_pnl - realized_pnl
            # 因为 total_asset = static_balance + floating_pnl
            # 所以 floating_pnl = today_pnl - realized_pnl
            floating_pnl = (account.today_pnl or 0.0) - (account.realized_pnl or 0.0)
            account_data = {
                "total_asset": account.total_asset or 0.0,
                "static_balance": account.static_balance or 0.0,
                "today_pnl": account.today_pnl or 0.0,
                "realized_pnl": account.realized_pnl or 0.0,
                "floating_pnl": floating_pnl
            }
            
            set_cache("account", account_data, user_id=account.user_id)
            logger.info(f"同步账户到Redis: UserID={account.user_id}")
        except Exception as e:
            logger.error(f"同步账户到Redis失败: {e}")
    
    def _sync_price_to_db(self, symbol: str, price: float):
        """同步价格到数据库"""
        db = SessionLocal()
        try:
            from app.models.instrument import Instrument
            instrument = db.query(Instrument).filter(
                Instrument.symbol == symbol,
                Instrument.is_active == True
            ).first()
            
            if instrument:
                instrument.last_price = price
                instrument.updated_at = datetime.now()
                db.commit()
                logger.info(f"同步价格到数据库: Symbol={symbol}, Price={price}")
        except Exception as e:
            logger.error(f"同步价格到数据库失败: {e}")
            db.rollback()
        finally:
            db.close()

# 单例实例
_data_consistency_service_instance: Optional[DataConsistencyService] = None

def get_data_consistency_service() -> DataConsistencyService:
    """获取数据一致性检查服务实例"""
    global _data_consistency_service_instance
    if _data_consistency_service_instance is None:
        _data_consistency_service_instance = DataConsistencyService()
    return _data_consistency_service_instance
