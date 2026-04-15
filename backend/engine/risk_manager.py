"""
风控管理器：独立的风控模块，负责执行风控检查和管理风控规则。
"""
import logging
import time
from typing import Optional, Dict, Any, List
from engine.delivery_month_manager import DeliveryMonthManager

logger = logging.getLogger(__name__)


class RiskManager:
    """风控管理器"""
    
    def __init__(self):
        """初始化风控管理器"""
        # 风控规则配置
        self.rules = {
            'max_orders_per_second': 300,  # 每秒最大申报/撤单次数
            'max_orders_per_day': 20000,  # 每日最大交易次数
            'position_ratio_limit': 0.05,  # 持仓比例限制（市场总持仓的5%）
            'max_position_concentration': 0.25,  # 单一品种持仓集中度限制（25%）
            'max_leverage': 4.0,  # 最大杠杆倍数
            'min_margin_ratio': 0.25,  # 最低保证金比例
            'intraday_volatility_limit': 0.08,  # 日内波动限制（8%）
            'consecutive_loss_limit': 3,  # 连续亏损限制（3天）
            'max_position_holding_days': 10,  # 最大持仓天数
            'market_volatility_threshold': 0.05,  # 市场异常波动阈值（5%）
            'extreme_market_threshold': 0.07,  # 极端市场阈值（7%）
            'extreme_market_position_reduction': 0.5,  # 极端市场仓位减少比例（50%）
            'circuit_breaker_pause': True,  # 熔断暂停交易
            'max_order_size': 100,  # 最大订单大小（手）
            'min_order_size': 1,  # 最小订单大小（手）
            'order_price_deviation_limit': 0.02,  # 订单价格偏差限制（2%）
        }
        
        # 交割月管理器
        self.delivery_month_manager = DeliveryMonthManager()
        
        # 交易频率监控
        self._order_times = []  # 存储交易时间戳
        self._today = ''  # 当前日期
        self._daily_order_count = 0  # 每日交易次数
        
        # 风控检查缓存
        self._risk_check_cache = {}  # 缓存风控检查结果
        self._cache_ttl = 30  # 缓存过期时间（秒）
        self._last_cache_cleanup = time.time()  # 上次清理缓存的时间
    
    def _cleanup_cache(self):
        """清理过期缓存"""
        current_time = time.time()
        if current_time - self._last_cache_cleanup > self._cache_ttl:
            expired_keys = []
            for key, (result, timestamp) in self._risk_check_cache.items():
                if current_time - timestamp > self._cache_ttl:
                    expired_keys.append(key)
            
            for key in expired_keys:
                del self._risk_check_cache[key]
            
            self._last_cache_cleanup = current_time
    
    def _generate_cache_key(self, account, position, symbol, volume, risk_config, symbol_risk_config):
        """生成缓存键"""
        # 提取关键信息生成缓存键
        account_info = hash(str(account)) if account else 0
        position_info = hash(str(position)) if position else 0
        symbol_info = hash(symbol)
        volume_info = volume
        risk_config_info = hash(str(risk_config))
        symbol_risk_config_info = hash(str(symbol_risk_config)) if symbol_risk_config else 0
        
        return f"{account_info}:{position_info}:{symbol_info}:{volume_info}:{risk_config_info}:{symbol_risk_config_info}"

    def _get_position_volume(self, position: Optional[Any]) -> int:
        if not position:
            return 0
        if hasattr(position, "volume"):
            try:
                return int(getattr(position, "volume") or 0)
            except Exception:
                pass
        try:
            pos_long = int(getattr(position, "pos_long", 0) or 0)
            pos_short = int(getattr(position, "pos_short", 0) or 0)
            return pos_long + pos_short
        except Exception:
            return 0

    def _get_position_price(self, position: Optional[Any]) -> float:
        if not position:
            return 0.0
        for k in ("current_price", "last_price", "price"):
            if hasattr(position, k):
                try:
                    v = float(getattr(position, k) or 0.0)
                    if v > 0:
                        return v
                except Exception:
                    continue
        return 0.0
    
    def check_position_limit(self, position: Optional[Any], symbol: str, volume: int, 
                           risk_config: Dict[str, Any], symbol_risk_config: Optional[Dict[str, Any]] = None) -> bool:
        """检查持仓限制
        
        Args:
            position: 当前持仓
            symbol: 品种代码
            volume: 交易数量
            risk_config: 全局风控配置
            symbol_risk_config: 品种级风控配置
            
        Returns:
            bool: 是否通过风控检查
        """
        from app.services.trading_rules import TradingRules
        
        # 优先使用品种级别的风控参数
        if symbol_risk_config:
            # 品种级别的风控参数
            max_position = symbol_risk_config.get('max_position')
        else:
            # 全局风控参数
            if TradingRules.is_security(symbol):
                # 股票最大持仓（手）
                max_position = risk_config.get('max_position_stock', 10)
                # 转换为股数/份数 (1手=100股/份)
                max_position *= TradingRules.get_multiplier(symbol)
            else:
                # 期货最大持仓（手）
                max_position = risk_config.get('max_position_future', 10)
        
        # 检查单品种最大持仓限制
        current_volume = self._get_position_volume(position)
        if current_volume + volume > max_position:
            logger.warning(f"风控: {symbol} 超出单品种最大持仓限制")
            return False
        
        return True
    
    def check_liquidity_risk(self, symbol: str, volume: int, price: float) -> bool:
        """检查流动性风险
        
        Args:
            symbol: 品种代码
            volume: 交易数量
            price: 交易价格
            
        Returns:
            bool: 是否通过流动性风险检查
        """
        from app.services.trading_rules import TradingRules
        
        # 计算交易金额
        multiplier = TradingRules.get_multiplier(symbol)
        trade_amount = volume * price * multiplier
        
        # 流动性风险评估
        # 这里简化处理，实际应该根据历史成交量、盘口深度等数据评估
        
        # 股票流动性风险检查
        if TradingRules.is_security(symbol):
            # 小市值股票的流动性风险
            # 这里简化处理，根据股票代码判断
            clean_symbol = symbol.split('.')[-1] if '.' in symbol else symbol
            
            # 假设6开头的是沪市，0开头的是深市，3开头的是创业板，688开头的是科创板
            # 小市值股票的流动性限制
            small_cap_limit = 5000000  # 500万
            if trade_amount > small_cap_limit:
                logger.warning(f"风控: {symbol} 交易金额过大，可能面临流动性风险")
                return False
        
        # 期货流动性风险检查
        else:
            # 期货品种的流动性限制
            future_limit = 10000000  # 1000万
            if trade_amount > future_limit:
                logger.warning(f"风控: {symbol} 交易金额过大，可能面临流动性风险")
                return False
        
        return True
    
    def check_order_size(self, volume: int) -> bool:
        """检查订单大小限制
        
        Args:
            volume: 订单数量
            
        Returns:
            bool: 是否通过订单大小检查
        """
        # 检查最小订单大小
        if volume < self.rules['min_order_size']:
            logger.warning(f"风控: 订单大小低于最小限制（当前: {volume}, 最小: {self.rules['min_order_size']}")
            return False
        
        # 检查最大订单大小
        if volume > self.rules['max_order_size']:
            logger.warning(f"风控: 订单大小超出最大限制（当前: {volume}, 最大: {self.rules['max_order_size']}")
            return False
        
        return True
    
    def check_order_price_deviation(self, symbol: str, order_price: float, current_price: float) -> bool:
        """检查订单价格偏差限制
        
        Args:
            symbol: 品种代码
            order_price: 订单价格
            current_price: 当前市场价格
            
        Returns:
            bool: 是否通过价格偏差检查
        """
        if current_price <= 0:
            return True
        
        # 计算价格偏差
        deviation = abs(order_price - current_price) / current_price
        
        # 检查价格偏差限制
        if deviation > self.rules['order_price_deviation_limit']:
            logger.warning(f"风控: 订单价格偏差超出限制（当前: {deviation*100:.2f}%, 限制: {self.rules['order_price_deviation_limit']*100:.2f}%")
            return False
        
        return True
    
    def check_order_level_risk(self, symbol: str, volume: int, order_price: float, current_price: float) -> bool:
        """检查订单级别的风险
        
        Args:
            symbol: 品种代码
            volume: 订单数量
            order_price: 订单价格
            current_price: 当前市场价格
            
        Returns:
            bool: 是否通过订单级别风险检查
        """
        # 检查订单大小
        if not self.check_order_size(volume):
            return False
        
        # 检查订单价格偏差
        if not self.check_order_price_deviation(symbol, order_price, current_price):
            return False
        
        # 检查流动性风险
        if not self.check_liquidity_risk(symbol, volume, order_price):
            return False
        
        return True
    
    def check_daily_loss_limit(self, account: Optional[Any], daily_loss_limit: float) -> bool:
        """检查每日亏损限制
        
        Args:
            account: 账户信息
            daily_loss_limit: 每日亏损限额
            
        Returns:
            bool: 是否通过风控检查
        """
        if account and hasattr(account, 'today_pnl'):
            today_pnl = account.today_pnl
            if today_pnl < -daily_loss_limit:
                logger.warning(f"风控: 超出每日亏损限制")
                return False
        
        return True
    
    def check_position_ratio_limit(self, position: Optional[Any], symbol: str, volume: int) -> bool:
        """检查持仓比例限制（不超过市场总持仓的5%）
        
        Args:
            position: 当前持仓
            symbol: 品种代码
            volume: 交易数量
            
        Returns:
            bool: 是否通过风控检查
        """
        # 获取市场总持仓数据
        market_total_position = self.get_market_total_position(symbol)
        current_position = self._get_position_volume(position)
        new_position = current_position + volume
        position_ratio = new_position / market_total_position if market_total_position > 0 else 0
        
        if position_ratio > self.rules['position_ratio_limit']:
            logger.warning(f"风控: {symbol} 持仓比例超出市场总持仓的{self.rules['position_ratio_limit']*100}%限制")
            return False
        
        return True
    
    def get_market_total_position(self, symbol: str) -> int:
        """从交易所API获取市场总持仓
        
        Args:
            symbol: 品种代码
            
        Returns:
            int: 市场总持仓
        """
        try:
            # 方法1: 从TQSDK获取
            from executor.future_executor import get_executor
            executor = get_executor()
            if executor and executor.connected and executor.api:
                # 确保合约代码格式正确
                if '.' not in symbol:
                    from app.services.trading_rules import TradingRules
                    exchange = TradingRules.get_exchange_prefix(symbol)
                    tqsdk_symbol = f"{exchange}.{symbol}"
                else:
                    tqsdk_symbol = symbol
                
                quote = executor.api.get_quote(tqsdk_symbol)
                if quote and hasattr(quote, 'open_interest'):
                    return int(quote.open_interest)
            
            # 方法2: 从缓存获取
            from app.core.cache import cache
            cache_key = f"market:position:{symbol}"
            cached_position = cache.get(cache_key)
            if cached_position:
                return cached_position
            
            # 方法3: 返回默认值（配置文件）
            from app.config import settings
            return settings.default_market_position
            
        except Exception as e:
            logger.error(f"获取市场总持仓失败: {e}")
            from app.config import settings
            return settings.default_market_position
    
    def check_intraday_volatility_limit(self, symbol: str, current_price: float, opening_price: float) -> bool:
        """检查日内波动限制
        
        Args:
            symbol: 品种代码
            current_price: 当前价格
            opening_price: 开盘价格
            
        Returns:
            bool: 是否通过风控检查
        """
        if opening_price > 0:
            volatility = abs(current_price - opening_price) / opening_price
            if volatility > self.rules['intraday_volatility_limit']:
                logger.warning(f"风控: {symbol} 日内波动超出限制（当前: {volatility*100:.2f}%, 限制: {self.rules['intraday_volatility_limit']*100:.2f}%")
                return False
        
        return True
    
    def check_consecutive_loss_limit(self, account: Optional[Any]) -> bool:
        """检查连续亏损限制
        
        Args:
            account: 账户信息
            
        Returns:
            bool: 是否通过风控检查
        """
        # 从数据库获取连续亏损天数
        consecutive_loss_days = self.get_consecutive_loss_days(account)
        
        if consecutive_loss_days >= self.rules['consecutive_loss_limit']:
            logger.warning(f"风控: 连续亏损天数超出限制（当前: {consecutive_loss_days}天, 限制: {self.rules['consecutive_loss_limit']}天")
            return False
        
        return True
    
    def get_consecutive_loss_days(self, account: Optional[Any]) -> int:
        """从数据库获取连续亏损天数
        
        Args:
            account: 账户信息
            
        Returns:
            int: 连续亏损天数
        """
        try:
            if not account or not hasattr(account, 'user_id'):
                return 0
            
            # 从数据库获取用户ID
            user_id = account.user_id
            
            # 查询最近的交易记录
            from datetime import datetime, timedelta
            from app.db import SessionLocal
            from app.models.trading_record import TradingRecord
            
            db = SessionLocal()
            try:
                # 获取最近30天的交易记录
                thirty_days_ago = datetime.now() - timedelta(days=30)
                records = db.query(TradingRecord).filter(
                    TradingRecord.user_id == user_id,
                    TradingRecord.created_at >= thirty_days_ago
                ).order_by(TradingRecord.created_at.desc()).all()
                
                # 计算连续亏损天数
                consecutive_loss_days = 0
                for record in records:
                    if record.pnl and record.pnl < 0:
                        consecutive_loss_days += 1
                    else:
                        break  # 遇到盈利或平局，停止计数
                
                return consecutive_loss_days
                
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"获取连续亏损天数失败: {e}")
            return 0
    
    def check_position_holding_days(self, position: Optional[Any]) -> bool:
        """检查最大持仓天数
        
        Args:
            position: 当前持仓
            
        Returns:
            bool: 是否通过风控检查
        """
        if position and hasattr(position, 'create_time'):
            import datetime
            holding_days = (datetime.datetime.now() - position.create_time).days
            if holding_days > self.rules['max_position_holding_days']:
                logger.warning(f"风控: {position.symbol} 持仓天数超出限制（当前: {holding_days}天, 限制: {self.rules['max_position_holding_days']}天")
                return False
        
        return True
    
    def check_market_volatility(self, market_index: float, previous_market_index: float) -> bool:
        """检查市场异常波动
        
        Args:
            market_index: 当前市场指数
            previous_market_index: 前一交易日市场指数
            
        Returns:
            bool: 是否通过风控检查
        """
        if previous_market_index > 0:
            market_volatility = abs(market_index - previous_market_index) / previous_market_index
            if market_volatility > self.rules['market_volatility_threshold']:
                logger.warning(f"风控: 市场异常波动（当前: {market_volatility*100:.2f}%, 限制: {self.rules['market_volatility_threshold']*100:.2f}%")
                return False
        
        return True
    
    def check_extreme_market(self, market_index: float, previous_market_index: float) -> bool:
        """检查极端市场情况
        
        Args:
            market_index: 当前市场指数
            previous_market_index: 前一交易日市场指数
            
        Returns:
            bool: 是否通过风控检查
        """
        if previous_market_index > 0:
            market_volatility = abs(market_index - previous_market_index) / previous_market_index
            if market_volatility > self.rules['extreme_market_threshold']:
                logger.warning(f"风控: 极端市场情况（当前: {market_volatility*100:.2f}%, 限制: {self.rules['extreme_market_threshold']*100:.2f}%")
                return False
        
        return True
    
    def check_circuit_breaker(self, market_index: float, previous_close: float) -> bool:
        """检查熔断情况
        
        Args:
            market_index: 当前市场指数
            previous_close: 前收盘价
            
        Returns:
            bool: 是否需要暂停交易
        """
        if not self.rules['circuit_breaker_pause']:
            return True
        
        if previous_close > 0:
            # 计算涨跌幅
            change_percent = (market_index - previous_close) / previous_close * 100
            
            # 模拟A股熔断机制，应该先检查7%再检查5%
            if abs(change_percent) >= 7:
                logger.warning(f"风控: 触发7%熔断，暂停交易至收盘")
                return False
            elif abs(change_percent) >= 5:
                logger.warning(f"风控: 触发5%熔断，暂停交易15分钟")
                return False
        
        return True
    
    def calculate_portfolio_risk(self, positions: Dict[str, Any], account: Optional[Any]) -> Dict[str, float]:
        """计算投资组合的整体风险
        
        Args:
            positions: 所有持仓
            account: 账户信息
            
        Returns:
            Dict[str, float]: 风险评估结果
        """
        total_risk = 0.0
        position_risks = {}
        
        if not positions:
            return {'total_risk': 0.0, 'position_risks': position_risks}
        
        # 计算每个持仓的风险
        for symbol, position in positions.items():
            v = self._get_position_volume(position)
            p = self._get_position_price(position)
            if v > 0 and p > 0:
                position_value = v * p
                position_risks[symbol] = position_value
                total_risk += position_value
        
        # 计算风险占比
        risk_ratios = {symbol: value / total_risk if total_risk > 0 else 0 for symbol, value in position_risks.items()}
        
        return {
            'total_risk': total_risk,
            'position_risks': position_risks,
            'risk_ratios': risk_ratios
        }
    
    def check_portfolio_risk(self, positions: Dict[str, Any], account: Optional[Any], risk_config: Dict[str, Any]) -> bool:
        """检查投资组合的整体风险
        
        Args:
            positions: 所有持仓
            account: 账户信息
            risk_config: 全局风控配置
            
        Returns:
            bool: 是否通过风控检查
        """
        # 计算投资组合风险
        risk_assessment = self.calculate_portfolio_risk(positions, account)
        total_risk = risk_assessment['total_risk']
        risk_ratios = risk_assessment['risk_ratios']
        
        # 检查总风险敞口限制
        if account and hasattr(account, 'total_asset'):
            total_asset = account.total_asset
            risk_percentage = total_risk / total_asset if total_asset > 0 else 0
            
            # 总风险敞口限制（默认不超过总资产的50%）
            max_risk_percentage = risk_config.get('max_risk_percentage', 0.5)
            if risk_percentage > max_risk_percentage:
                logger.warning(f"风控: 投资组合总风险敞口超出限制（当前: {risk_percentage*100:.2f}%, 限制: {max_risk_percentage*100:.2f}%")
                return False
            
            # 检查杠杆倍数
            leverage = risk_percentage  # 简化计算，实际杠杆计算可能更复杂
            max_leverage = self.rules.get('max_leverage', 5.0)
            if leverage > max_leverage:
                logger.warning(f"风控: 杠杆倍数超出限制（当前: {leverage:.2f}, 限制: {max_leverage:.2f}")
                return False
        
        # 检查单一品种风险占比限制（默认不超过总风险的30%）
        max_position_risk_ratio = risk_config.get('max_position_risk_ratio', self.rules['max_position_concentration'])
        for symbol, ratio in risk_ratios.items():
            if ratio > max_position_risk_ratio:
                logger.warning(f"风控: {symbol} 风险占比超出限制（当前: {ratio*100:.2f}%, 限制: {max_position_risk_ratio*100:.2f}%")
                return False
        
        return True
    
    def check_all(self, account: Optional[Any], position: Optional[Any], symbol: str, volume: int, 
                 risk_config: Dict[str, Any], symbol_risk_config: Optional[Dict[str, Any]] = None) -> bool:
        """执行所有风控检查
        
        Args:
            account: 账户信息
            position: 当前持仓
            symbol: 品种代码
            volume: 交易数量
            risk_config: 全局风控配置
            symbol_risk_config: 品种级风控配置
            
        Returns:
            bool: 是否通过所有风控检查
        """
        # 清理过期缓存
        self._cleanup_cache()
        
        # 生成缓存键
        cache_key = self._generate_cache_key(account, position, symbol, volume, risk_config, symbol_risk_config)
        
        # 检查缓存
        current_time = time.time()
        if cache_key in self._risk_check_cache:
            cached_result, timestamp = self._risk_check_cache[cache_key]
            if current_time - timestamp < self._cache_ttl:
                return cached_result
        
        # 检查持仓限制
        if not self.check_position_limit(position, symbol, volume, risk_config, symbol_risk_config):
            self._risk_check_cache[cache_key] = (False, current_time)
            return False
        
        # 检查交割月规则
        from app.services.trading_rules import TradingRules
        if not TradingRules.is_security(symbol):
            # 只对期货品种检查交割月
            delivery_result = self.delivery_month_manager.check_delivery_month(symbol, volume)
            if delivery_result['should_close']:
                logger.warning(f"风控: 交割月限制 - {delivery_result['close_reason']}")
                self._risk_check_cache[cache_key] = (False, current_time)
                return False
            if delivery_result['should_adjust']:
                logger.warning(f"风控: 交割月持仓调整 - {delivery_result['adjust_reason']}")
        
        # 检查每日亏损限制
        daily_loss_limit = risk_config.get('daily_loss_limit', 5000)
        if not self.check_daily_loss_limit(account, daily_loss_limit):
            self._risk_check_cache[cache_key] = (False, current_time)
            return False
        
        # 检查持仓比例限制
        if not self.check_position_ratio_limit(position, symbol, volume):
            self._risk_check_cache[cache_key] = (False, current_time)
            return False
        
        # 检查连续亏损限制
        if not self.check_consecutive_loss_limit(account):
            self._risk_check_cache[cache_key] = (False, current_time)
            return False
        
        # 检查持仓天数限制
        if not self.check_position_holding_days(position):
            self._risk_check_cache[cache_key] = (False, current_time)
            return False
        
        # 检查流动性风险
        price = self._get_position_price(position)
        if price > 0:
            if not self.check_liquidity_risk(symbol, volume, price):
                self._risk_check_cache[cache_key] = (False, current_time)
                return False
        
        # 缓存结果
        self._risk_check_cache[cache_key] = (True, current_time)
        return True

    def calculate_risk_degree(self, account: Any, positions: List[Any]) -> float:
        """计算账户风险度 (Margin / Equity * 100%)
        
        Args:
            account: 账户对象 (包含 balance, total_asset 等)
            positions: 持仓列表
            
        Returns:
            float: 风险度百分比
        """
        if not account or not hasattr(account, 'total_asset') or account.total_asset <= 0:
            return 0.0
            
        total_margin = 0.0
        from app.services.trading_rules import TradingRules
        
        for pos in positions:
            if hasattr(pos, 'symbol') and hasattr(pos, 'volume'):
                # 优先使用当前价格计算保证金，这样更准确
                if hasattr(pos, 'current_price') and pos.current_price > 0:
                    margin = TradingRules.calculate_margin(pos.symbol, pos.volume, pos.current_price)
                elif hasattr(pos, 'entry_price') and pos.entry_price > 0:
                    margin = TradingRules.calculate_margin(pos.symbol, pos.volume, pos.entry_price)
                else:
                    continue  # 没有价格信息，跳过
                total_margin += margin
                
        # 风险度 = 占用保证金 / 动态权益
        risk_degree = (total_margin / account.total_asset) * 100
        return round(risk_degree, 2)

    def check_liquidation_trigger(self, account: Any, positions: List[Any], threshold: float = 100.0) -> bool:
        """检查是否触发强平
        
        Args:
            account: 账户对象
            positions: 持仓列表
            threshold: 强平阈值 (默认 100%)
            
        Returns:
            bool: 是否触发强平
        """
        risk_degree = self.calculate_risk_degree(account, positions)
        if risk_degree >= threshold:
            logger.warning(f"风控强平触发: 风险度 {risk_degree}% 已超过阈值 {threshold}%")
            return True
        return False

    def trigger_liquidation(self, user_id: int, db: Any, executor: Any):
        """执行全仓强平"""
        from app.models.position import Position
        positions = db.query(Position).filter(Position.user_id == user_id).all()
        
        success_count = 0
        for pos in positions:
            try:
                # 尝试平仓
                logger.info(f"正在执行风控强平: {pos.symbol}, 数量: {pos.volume}")
                if executor.close_position(pos.symbol, pos.direction, pos.volume):
                    # 只有在实际下单成功后才删除数据库记录 (避免误删)
                    db.delete(pos)
                    success_count += 1
                else:
                    logger.error(f"强平下单失败: {pos.symbol} (可能处于休市或网络异常)")
            except Exception as e:
                logger.error(f"强平过程出错 {pos.symbol}: {e}")
        
        db.commit()
        return success_count
    
    def adjust_position_for_extreme_market(self, user_id: int, db: Any, executor: Any):
        """极端市场情况下调整仓位"""
        from app.models.position import Position
        positions = db.query(Position).filter(Position.user_id == user_id).all()
        
        success_count = 0
        reduction_ratio = self.rules['extreme_market_position_reduction']
        
        for pos in positions:
            try:
                # 计算需要减少的仓位
                reduce_volume = int(pos.volume * reduction_ratio)
                if reduce_volume <= 0:
                    continue
                
                # 尝试减仓
                logger.info(f"极端市场调整仓位: {pos.symbol}, 减少数量: {reduce_volume}")
                if executor.close_position(pos.symbol, pos.direction, reduce_volume):
                    # 更新数据库记录
                    pos.volume -= reduce_volume
                    if pos.volume <= 0:
                        db.delete(pos)
                    success_count += 1
                else:
                    logger.error(f"减仓下单失败: {pos.symbol} (可能处于休市或网络异常)")
            except Exception as e:
                logger.error(f"极端市场调整仓位出错 {pos.symbol}: {e}")
        
        db.commit()
        return success_count


# 单例模式
_risk_manager_instance = None

def get_risk_manager() -> RiskManager:
    """获取风控管理器实例"""
    global _risk_manager_instance
    if _risk_manager_instance is None:
        _risk_manager_instance = RiskManager()
    return _risk_manager_instance
