"""
风控管理器：独立的风控模块，负责执行风控检查和管理风控规则。
"""
import logging
import time
from typing import Optional, Dict, Any, List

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
        }
        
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
        # 优先使用品种级别的风控参数
        if symbol_risk_config:
            # 品种级别的风控参数
            max_position = symbol_risk_config.get('max_position')
        else:
            # 全局风控参数
            # 判断是否为股票（6位数字或带有交易所后缀的股票代码）
            is_stock = False
            if len(symbol) == 6 and symbol.isdigit():
                is_stock = True
            elif '.' in symbol:
                base_symbol = symbol.split('.')[0]
                if len(base_symbol) == 6 and base_symbol.isdigit():
                    is_stock = True
            
            if is_stock:
                # 股票最大持仓（手）
                max_position = risk_config.get('max_position_stock', 10)
                # 转换为股数（1手=100股）
                max_position *= 100
            else:
                # 期货最大持仓（手）
                max_position = risk_config.get('max_position_future', 10)
        
        # 检查单品种最大持仓限制
        if position and hasattr(position, 'volume'):
            if position.volume + volume > max_position:
                logger.warning(f"风控: {symbol} 超出单品种最大持仓限制")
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
        # 这里需要获取市场总持仓数据，暂时使用模拟数据
        # 实际项目中应该从交易所API获取市场总持仓数据
        market_total_position = 10000  # 模拟市场总持仓
        current_position = position.volume if (position and hasattr(position, 'volume')) else 0
        new_position = current_position + volume
        position_ratio = new_position / market_total_position if market_total_position > 0 else 0
        
        if position_ratio > self.rules['position_ratio_limit']:
            logger.warning(f"风控: {symbol} 持仓比例超出市场总持仓的{self.rules['position_ratio_limit']*100}%限制")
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
            if hasattr(position, 'volume') and hasattr(position, 'current_price'):
                # 简单风险计算：持仓价值
                position_value = position.volume * position.current_price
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
        
        # 检查单一品种风险占比限制（默认不超过总风险的30%）
        max_position_risk_ratio = risk_config.get('max_position_risk_ratio', 0.3)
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
        
        # 检查每日亏损限制
        daily_loss_limit = risk_config.get('daily_loss_limit', 5000)
        if not self.check_daily_loss_limit(account, daily_loss_limit):
            self._risk_check_cache[cache_key] = (False, current_time)
            return False
        
        # 检查持仓比例限制
        if not self.check_position_ratio_limit(position, symbol, volume):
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
            if hasattr(pos, 'symbol') and hasattr(pos, 'volume') and hasattr(pos, 'entry_price'):
                margin = TradingRules.calculate_margin(pos.symbol, pos.volume, pos.entry_price)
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

    def trigger_liquidation(self, user_id: int, db: Any, executor: Any) -> bool:
        """执行强平操作
        
        Args:
            user_id: 用户 ID
            db: 数据库 Session
            executor: 交易执行器
            
        Returns:
            bool: 是否执行成功
        """
        from app.models.position import Position
        positions = db.query(Position).filter(Position.user_id == user_id).all()
        
        if not positions:
            return True
            
        success = True
        for pos in positions:
            try:
                logger.info(f"正在执行风控强平: {pos.symbol}, 数量: {pos.volume}")
                # 调用执行器平仓
                order = executor.close_position(pos.symbol)
                if not order:
                    success = False
                    logger.error(f"强平下单失败: {pos.symbol}")
            except Exception as e:
                success = False
                logger.error(f"执行强平异常 {pos.symbol}: {e}")
                
        return success


# 单例模式
_risk_manager_instance = None

def get_risk_manager() -> RiskManager:
    """获取风控管理器实例"""
    global _risk_manager_instance
    if _risk_manager_instance is None:
        _risk_manager_instance = RiskManager()
    return _risk_manager_instance
