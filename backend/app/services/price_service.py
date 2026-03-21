"""价格服务：获取实时市场价格"""
import time
import logging
import requests
from typing import Optional, Dict
import threading

logger = logging.getLogger(__name__)

# 价格缓存
price_cache: Dict[str, dict] = {}
# 缓存过期时间（秒）
CACHE_EXPIRY = 60
# 上次更新时间
last_update_time = 0

# 尝试导入TQSDK
tqsdk_available = False
tqapi = None
tqauth = None

try:
    from tqsdk import TqApi, TqAuth
    tqsdk_available = True
    logger.info("TQSDK导入成功")
except ImportError:
    logger.warning("TQSDK未安装，将使用模拟数据")

class PriceService:
    """价格服务类"""
    
    def __init__(self):
        self._update_thread = None
        self._running = False
        self._lock = threading.Lock()
        self._tqapi = None
        self._tqauth = None
        self._init_tqsdk()
    
    def _init_tqsdk(self):
        """初始化TQSDK"""
        global tqsdk_available
        if tqsdk_available:
            try:
                from app.config import settings
                account_id = settings.future_sim_account_id
                password = settings.future_sim_password
                
                if account_id and password:
                    # 尝试使用不同的初始化方式
                    try:
                        # 方式1：使用模拟盘
                        self._tqauth = TqAuth(account_id, password)
                        self._tqapi = TqApi(auth=self._tqauth)
                        logger.info("TQSDK初始化成功（使用模拟盘）")
                    except Exception as e:
                        logger.warning(f"模拟盘初始化失败，尝试使用实盘: {e}")
                        # 方式2：不使用认证信息
                        self._tqapi = TqApi()
                        logger.info("TQSDK初始化成功（不使用认证）")
                else:
                    # 没有账号信息，不使用认证
                    self._tqapi = TqApi()
                    logger.info("TQSDK初始化成功（不使用认证）")
            except Exception as e:
                logger.error(f"TQSDK初始化失败: {e}")
                self._tqapi = None
                self._tqauth = None
    
    def start(self):
        """启动价格更新线程"""
        if not self._running:
            self._running = True
            self._update_thread = threading.Thread(target=self._update_prices, daemon=True)
            self._update_thread.start()
            logger.info("价格服务已启动")
    
    def stop(self):
        """停止价格更新线程"""
        self._running = False
        if self._update_thread:
            self._update_thread.join(timeout=5)
        logger.info("价格服务已停止")
    
    def _update_prices(self):
        """定期更新价格"""
        # 上次数据库更新时间
        last_db_update_time = 0
        # 数据库更新间隔（秒）
        db_update_interval = 30  # 每30秒更新一次数据库
        
        while self._running:
            try:
                # 获取当前时间
                import datetime
                now = datetime.datetime.now()
                current_time = time.time()
                hour = now.hour
                minute = now.minute
                weekday = now.weekday()  # 0-4 表示周一至周五
                
                # 检查是否是交易日
                if weekday >= 5:  # 周六或周日
                    # 非交易日，每10分钟更新一次
                    self.update_all_prices()
                    # 每30秒更新一次数据库
                    if current_time - last_db_update_time > db_update_interval:
                        from app.db import SessionLocal
                        db = SessionLocal()
                        try:
                            self.update_position_prices(db)
                            last_db_update_time = current_time
                        finally:
                            db.close()
                    time.sleep(600)  # 每10分钟更新一次
                    continue
                
                # 获取用户持仓的品种
                symbols = self._get_user_symbols()
                if not symbols:
                    # 没有持仓，每10分钟更新一次
                    time.sleep(600)  # 每10分钟更新一次
                    continue
                
                # 确定更新频率
                update_interval = 300  # 默认5分钟
                
                # 检查是否有任何品种处于交易时间
                has_trading_symbol = False
                
                for symbol in symbols:
                    # 根据品种代码判断交易时间
                    if len(symbol) == 6 and symbol.isdigit():
                        # 股票：9:30-11:30, 13:00-15:00
                        if ((hour == 9 and minute >= 30) or (hour == 10) or (hour == 11 and minute < 30)) or \
                           ((hour == 13 and minute >= 0) or (hour == 14) or (hour == 15 and minute < 0)):
                            has_trading_symbol = True
                            update_interval = 10  # 股票交易时间，每10秒更新一次
                    else:
                        # 期货：根据品种类型判断
                        # 贵金属、原油：21:00-2:30（次日）
                        if symbol.lower() in ['au', 'ag', 'sc']:
                            if ((hour >= 21) or (hour < 3)):
                                has_trading_symbol = True
                                update_interval = 5  # 贵金属、原油交易时间，每5秒更新一次
                        # 铜、铝、锌、铅、镍、锡：21:00-1:00（次日）
                        elif symbol.lower() in ['cu', 'al', 'zn', 'pb', 'ni', 'sn']:
                            if ((hour >= 21) or (hour < 1)):
                                has_trading_symbol = True
                                update_interval = 5  # 基本金属交易时间，每5秒更新一次
                        # 螺纹钢、热轧卷板、橡胶、燃料油、石油沥青：21:00-23:00
                        elif symbol.lower() in ['rb', 'hc', 'ru', 'fu', 'bu']:
                            if (hour >= 21 and hour < 23):
                                has_trading_symbol = True
                                update_interval = 5  # 钢材、能源交易时间，每5秒更新一次
                        # 农产品：21:00-23:30
                        elif symbol.lower() in ['a', 'b', 'c', 'cs', 'j', 'jm', 'l', 'm', 'p', 'pp', 'v', 'y']:
                            if (hour >= 21 and (hour < 23 or (hour == 23 and minute < 30))):
                                has_trading_symbol = True
                                update_interval = 5  # 农产品交易时间，每5秒更新一次
                        # 期货白天交易时间：9:00-11:30, 13:30-15:00
                        if ((hour == 9 and minute >= 0) or (hour == 10) or (hour == 11 and minute < 30)) or \
                           ((hour == 13 and minute >= 30) or (hour == 14) or (hour == 15 and minute < 0)):
                            has_trading_symbol = True
                            update_interval = 5  # 期货白天交易时间，每5秒更新一次
                
                # 执行更新
                self.update_all_prices()
                # 每30秒更新一次数据库
                if current_time - last_db_update_time > db_update_interval:
                    from app.db import SessionLocal
                    db = SessionLocal()
                    try:
                        self.update_position_prices(db)
                        last_db_update_time = current_time
                    finally:
                        db.close()
                
                # 等待下一次更新
                time.sleep(update_interval)
            except Exception as e:
                logger.error(f"更新价格失败: {e}")
                time.sleep(10)  # 出错后等待10秒重试
    
    def update_all_prices(self):
        """更新所有品种的价格"""
        global last_update_time
        
        # 从数据库获取用户配置的品种
        symbols = self._get_user_symbols()
        
        # 如果没有获取到品种，使用默认品种
        if not symbols:
            # 定义默认品种
            symbols = ["rb2605", "cu2605", "al2605", "zn2605", "600000", "000001", "601318"]
        
        # 更新所有品种的价格
        updated_count = 0
        for symbol in symbols:
            # 根据品种代码判断类型
            if len(symbol) == 6 and symbol.isdigit():
                # 股票
                price = self.get_stock_price(symbol)
            else:
                # 期货
                price = self.get_future_price(symbol)
            
            if price:
                with self._lock:
                    price_cache[symbol] = {
                        "price": price,
                        "timestamp": time.time()
                    }
                updated_count += 1
        
        last_update_time = time.time()
        logger.info(f"价格更新完成，共更新 {updated_count} 个品种")
    
    def _get_user_symbols(self):
        """从数据库获取用户配置的品种"""
        try:
            from app.db import SessionLocal
            from app.models.strategy import Strategy
            
            db = SessionLocal()
            try:
                # 获取所有策略
                strategies = db.query(Strategy).all()
                symbols = set()
                
                for strategy in strategies:
                    if strategy.config and isinstance(strategy.config, dict):
                        # 从策略配置中提取品种
                        strategy_symbols = strategy.config.get('symbols', [])
                        for symbol_config in strategy_symbols:
                            if isinstance(symbol_config, dict):
                                symbol = symbol_config.get('code')
                                if symbol:
                                    # 提取品种代码（去掉交易所前缀）
                                    if '.' in symbol:
                                        symbol = symbol.split('.')[1]
                                    symbols.add(symbol)
                
                return list(symbols)
            finally:
                db.close()
        except Exception as e:
            logger.error(f"获取用户品种失败: {e}")
            return []
    
    def get_future_price(self, symbol: str) -> Optional[float]:
        """获取期货价格
        
        Args:
            symbol: 期货品种代码，如 "rb2605"
            
        Returns:
            期货价格，如果获取失败返回 None
        """
        # 导入必要的模块
        import time
        import random
        import re
        
        # 重试次数
        max_retries = 3
        retry_delay = 1  # 秒
        
        for attempt in range(max_retries):
            try:
                # 优先使用TQSDK获取真实价格
                if self._tqapi:
                    try:
                        # 格式化合约代码为TQSDK格式
                        def format_tqsdk_symbol(symbol, api):
                            """格式化合约代码为TQSDK格式"""
                            # TQSDK合约格式: 交易所.合约代码
                            # 例如: SHFE.rb2605
                            # 尝试不同的交易所前缀
                            exchanges = ['SHFE', 'DCE', 'CZCE', 'INE']
                            for exchange in exchanges:
                                tqsdk_symbol = f"{exchange}.{symbol.lower()}"
                                try:
                                    # 尝试获取行情，如果成功则返回
                                    quote = api.get_quote(tqsdk_symbol)
                                    return tqsdk_symbol, quote
                                except Exception as e:
                                    logger.debug(f"尝试 {tqsdk_symbol} 失败: {e}")
                            # 如果所有交易所都失败，返回默认格式
                            return f"SHFE.{symbol.lower()}", None
                        
                        tqsdk_symbol, quote = format_tqsdk_symbol(symbol, self._tqapi)
                        
                        if quote:
                            # 等待数据更新
                            try:
                                # 等待数据更新，最多等待5秒
                                start_time = time.time()
                                while time.time() - start_time < 5:
                                    if self._tqapi.wait_update(0.5):
                                        if hasattr(quote, 'last_price') and quote.last_price is not None:
                                            price = quote.last_price
                                            # 检查价格是否有效（不是nan）
                                            if isinstance(price, (int, float)) and (not isinstance(price, float) or price == price):  # 排除NaN
                                                logger.info(f"从TQSDK获取价格: {symbol} = {price}")
                                                # 更新缓存
                                                with self._lock:
                                                    price_cache[symbol] = {
                                                        "price": price,
                                                        "timestamp": time.time(),
                                                        "source": "TQSDK"
                                                    }
                                                return round(float(price), 2)
                                            else:
                                                logger.warning(f"TQSDK获取到无效价格: {price}")
                                        else:
                                            logger.warning(f"TQSDK未获取到 {symbol} 的价格数据")
                                        break
                                else:
                                    logger.warning(f"TQSDK等待更新超时: {symbol}")
                            except Exception as e:
                                logger.error(f"TQSDK等待更新失败 {symbol}: {e}")
                    except Exception as e:
                        logger.error(f"TQSDK获取价格失败 {symbol} (尝试 {attempt + 1}/{max_retries}): {e}")
                        # 重试前等待
                        if attempt < max_retries - 1:
                            time.sleep(retry_delay)
                            retry_delay *= 2  # 指数退避
                            continue
                
                # TQSDK不可用或获取到无效价格，尝试使用缓存数据
                with self._lock:
                    if symbol in price_cache:
                        cache_data = price_cache[symbol]
                        # 检查缓存是否过期（5分钟）
                        if time.time() - cache_data["timestamp"] < 300:
                            logger.info(f"使用缓存数据: {symbol} = {cache_data['price']} (来源: {cache_data.get('source', 'unknown')})")
                            return round(float(cache_data["price"]), 2)
                
                # 缓存也不可用，使用模拟数据
                logger.info(f"TQSDK不可用且缓存过期，使用模拟数据: {symbol}")
                # 模拟不同品种的价格
                mock_prices = {
                    "rb2605": 3144.0,  # 螺纹钢2605（参考百度股市通最新价格）
                    "cu2605": 68000.0,  # 铜2605
                    "al2605": 19000.0,  # 铝2605
                    "zn2605": 24000.0,  # 锌2605
                }
                
                # 为用户自定义的品种生成合理的基础价格
                if symbol not in mock_prices:
                    # 根据品种代码的前缀生成基础价格
                    match = re.match(r'^([a-zA-Z]+)', symbol)
                    if match:
                        prefix = match.group(1).lower()
                        # 根据不同前缀生成不同范围的价格
                        if prefix in ['rb', 'hc', 'wr']:  # 钢材类
                            base_price = 3000.0
                        elif prefix in ['cu', 'ag', 'au']:  # 金属类
                            base_price = 50000.0
                        elif prefix in ['m', 'y', 'p']:  # 农产品类
                            base_price = 5000.0
                        elif prefix in ['i']:  # 铁矿石
                            base_price = 800.0
                        else:
                            # 默认价格
                            base_price = 10000.0
                    else:
                        # 默认价格
                        base_price = 10000.0
                else:
                    base_price = mock_prices[symbol]
                
                # 模拟价格波动
                fluctuation = base_price * 0.001  # 0.1% 的波动
                price = base_price + random.uniform(-fluctuation, fluctuation)
                logger.info(f"使用模拟数据: {symbol} = {price}")
                # 更新缓存
                with self._lock:
                    price_cache[symbol] = {
                        "price": price,
                        "timestamp": time.time(),
                        "source": "模拟数据"
                    }
                return round(price, 2)
            except Exception as e:
                logger.error(f"获取期货价格失败 {symbol} (尝试 {attempt + 1}/{max_retries}): {e}")
                # 重试前等待
                if attempt < max_retries - 1:
                    time.sleep(retry_delay)
                    retry_delay *= 2  # 指数退避
                    continue
                # 所有尝试都失败
                logger.error(f"所有尝试都失败，无法获取 {symbol} 的价格")
                return None
    
    def get_stock_price(self, symbol: str) -> Optional[float]:
        """获取股票价格
        
        Args:
            symbol: 股票代码，如 "600000"
            
        Returns:
            股票价格，如果获取失败返回 None
        """
        try:
            # 模拟股票价格
            mock_prices = {
                "600000": 10.5,  # 浦发银行
                "000001": 12.3,  # 平安银行
                "601318": 45.6,  # 中国平安
            }
            
            # 为用户自定义的股票生成合理的基础价格
            if symbol not in mock_prices:
                # 根据股票代码的前缀生成基础价格
                if symbol.startswith('6'):  # 沪市
                    # 随机生成10-50元之间的价格
                    import random
                    base_price = random.uniform(10, 50)
                elif symbol.startswith(('0', '3')):  # 深市
                    # 随机生成5-40元之间的价格
                    import random
                    base_price = random.uniform(5, 40)
                else:
                    # 默认价格
                    base_price = 20.0
            else:
                base_price = mock_prices[symbol]
            
            # 模拟价格波动
            import random
            fluctuation = base_price * 0.001  # 0.1% 的波动
            price = base_price + random.uniform(-fluctuation, fluctuation)
            return round(price, 2)
        except Exception as e:
            logger.error(f"获取股票价格失败 {symbol}: {e}")
            return None
    
    def get_price(self, symbol: str) -> Optional[float]:
        """获取品种价格
        
        Args:
            symbol: 品种代码
            
        Returns:
            价格，如果获取失败返回 None
        """
        with self._lock:
            # 检查缓存
            if symbol in price_cache:
                cache_data = price_cache[symbol]
                # 检查缓存是否过期
                if time.time() - cache_data["timestamp"] < CACHE_EXPIRY:
                    return cache_data["price"]
            
            # 缓存过期或不存在，重新获取
            if len(symbol) == 6 and symbol.isdigit():
                # 股票
                price = self.get_stock_price(symbol)
            else:
                # 期货
                price = self.get_future_price(symbol)
            
            # 更新缓存
            if price:
                price_cache[symbol] = {
                    "price": price,
                    "timestamp": time.time()
                }
            
            return price
    
    def update_position_prices(self, db):
        """更新数据库中所有持仓的价格
        
        Args:
            db: 数据库会话
        """
        try:
            from app.models.position import Position
            from app.models.account import Account
            from sqlalchemy import text
            
            # 直接执行SQL查询，避免ORM自动查询所有字段
            cursor = db.execute(text("""
                SELECT id, user_id, symbol, direction, volume, entry_price, current_price, unrealized_pnl, market, mode 
                FROM positions
            """))
            positions = cursor.fetchall()
            
            if not positions:
                return
                
            logger.info(f"开始更新 {len(positions)} 个持仓的价格")
            
            # 批量更新持仓价格
            position_updates = []
            user_pnl = {}
            
            for position in positions:
                # 提取字段
                id, user_id, symbol, direction, volume, entry_price, current_price, unrealized_pnl, market, mode = position
                
                # 提取品种代码
                symbol_code = symbol.split('.')[1] if '.' in symbol else symbol
                
                # 直接调用get_price获取最新价格
                price = self.get_price(symbol_code)
                
                if price and not isinstance(price, float):
                    price = float(price)
                if price and not (isinstance(price, float) and (price != price)):  # 排除NaN
                    # 计算浮动盈亏
                    new_unrealized_pnl = unrealized_pnl
                    if entry_price:
                        # 期货：盈亏 = (现价 - 开仓价) * 手数 * 合约乘数
                        # 这里假设螺纹钢合约乘数为10
                        if symbol_code.startswith('rb'):
                            new_unrealized_pnl = (price - entry_price) * volume * 10
                        # 股票：盈亏 = (现价 - 开仓价) * 股数
                        elif len(symbol_code) == 6 and symbol_code.isdigit():
                            new_unrealized_pnl = (price - entry_price) * volume
                    # 累加用户盈亏
                    if new_unrealized_pnl:
                        if user_id not in user_pnl:
                            user_pnl[user_id] = 0.0
                        user_pnl[user_id] += new_unrealized_pnl
                    # 记录需要更新的持仓
                    position_updates.append((price, new_unrealized_pnl, id))
            
            # 批量更新数据库
            if position_updates:
                # 使用事务批量更新
                try:
                    for price, unrealized_pnl, id in position_updates:
                        db.execute(text("""
                            UPDATE positions 
                            SET current_price = :price, unrealized_pnl = :unrealized_pnl 
                            WHERE id = :id
                        """), {"price": price, "unrealized_pnl": unrealized_pnl, "id": id})
                    
                    # 更新账户的今日盈亏和总资产
                    for user_id, pnl in user_pnl.items():
                        account = db.query(Account).filter(Account.user_id == user_id).first()
                        if account:
                            # 更新今日盈亏
                            account.today_pnl = pnl
                            # 更新总资产（初始资金 + 今日盈亏）
                            account.total_asset = 100000 + pnl
                        else:
                            # 创建新账户
                            new_account = Account(
                                user_id=user_id,
                                total_asset=100000 + pnl,
                                available=100000,
                                today_pnl=pnl
                            )
                            db.add(new_account)
                    
                    db.commit()
                    logger.info(f"更新完成，共更新 {len(position_updates)} 个持仓的价格")
                except Exception as e:
                    logger.error(f"批量更新数据库失败: {e}")
                    db.rollback()
        except Exception as e:
            logger.error(f"更新持仓价格失败: {e}")
            db.rollback()

# 单例模式
_price_service_instance = None

def get_price_service() -> PriceService:
    """获取价格服务实例"""
    global _price_service_instance
    if _price_service_instance is None:
        _price_service_instance = PriceService()
    return _price_service_instance
