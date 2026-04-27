"""
交易体系实战手册 - TQSDK 集成版本
基于《交易体系实战手册》的核心理念实现
稳字当头，盈亏比优先，动态适应
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from enum import Enum
from dataclasses import dataclass
from typing import Optional, Tuple, List, Dict
import warnings
import logging
import os
import sys

# 尝试导入后端日志配置
try:
    # 尝试将项目根目录和后端服务目录添加到路径中
    current_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(current_dir)
    backend_path = os.path.join(project_root, 'backend')
    
    for path in [project_root, backend_path]:
        if path not in sys.path:
            sys.path.append(path)
    
    from app.core.logging import setup_logging, sensitive_log
    setup_logging()
except ImportError:
    # 如果无法导入后端日志配置，使用默认配置
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(module)s:%(lineno)d - %(message)s'
    )
    
    def sensitive_log(func):
        """日志脱敏装饰器"""
        def wrapper(*args, **kwargs):
            return func(*args, **kwargs)
        return wrapper

# 导入交易规则
try:
    from app.services.trading_rules import TradingRules
except ImportError:
    # 兼容回测环境直接运行
    try:
        from app.services.trading_rules import TradingRules
    except ImportError:
        print("警告: 无法导入 app.services.trading_rules，请确保 PYTHONPATH 包含 backend 目录")
        raise

warnings.filterwarnings('ignore')

logger = logging.getLogger(__name__)

# 结构化日志辅助函数
def log_trade_execution(signal, result):
    """记录交易执行日志"""
    if result["status"] == "executed":
        logger.info(
            "交易执行成功",
            extra={
                "symbol": signal.symbol,
                "direction": signal.direction,
                "entry_price": signal.entry_price,
                "stop_loss": signal.stop_loss,
                "take_profit": signal.take_profit,
                "position_size": result["trade_record"].get("position_size"),
                "trade_id": result["trade_record"].get("trade_id")
            }
        )
    else:
        logger.warning(
            "交易执行失败",
            extra={
                "symbol": signal.symbol,
                "direction": signal.direction,
                "reason": result["reason"]
            }
        )

def log_position_closed(trade, pnl):
    """记录仓位平仓日志"""
    logger.info(
        "仓位平仓",
        extra={
            "symbol": trade.get("symbol"),
            "direction": trade.get("direction"),
            "entry_price": trade.get("entry_price"),
            "exit_price": trade.get("exit_price"),
            "pnl": pnl,
            "exit_reason": trade.get("exit_reason"),
            "trade_id": trade.get("trade_id")
        }
    )

def log_error(operation, error, context=None):
    """记录错误日志"""
    extra = {"operation": operation, "error": str(error)}
    if context:
        extra.update(context)
    logger.error(
        f"{operation} 失败",
        extra=extra,
        exc_info=True
    )

# ==================== 数据结构定义 ====================

class MarketStage(Enum):
    """市场阶段枚举"""
    TRENDING = "趋势市"
    RANGING = "震荡市"
    TURNING = "转折市"
    UNKNOWN = "未知"

class TradeRole(Enum):
    """交易角色枚举"""
    FARMER = "农场主"
    GUARDIAN = "守夜人"
    SCOUT = "侦察兵"

class TrendDirection(Enum):
    """趋势方向"""
    UP = "上涨"
    DOWN = "下跌"
    SIDEWAYS = "盘整"

@dataclass
class MarketDiagnosis:
    """市场诊断结果"""
    stage: MarketStage
    role: TradeRole
    strength: float  # 阶段强度 0-10
    direction: TrendDirection
    confidence: float  # 诊断置信度 0-1
    key_levels: Dict[str, float]  # 关键价位
    indicators: Dict[str, float]  # 技术指标值

@dataclass
class TradingSignal:
    """交易信号"""
    symbol: str
    direction: str  # 'BUY' or 'SELL'
    entry_price: float
    stop_loss: float
    take_profit: float
    risk_reward_ratio: float
    confidence: float
    market_stage: MarketStage
    signal_type: str  # '突破回踩', '区间反转', '转折试探'

@dataclass
class PositionSizing:
    """仓位管理结果"""
    position_size: float  # 仓位大小（股数或手数）
    risk_amount: float  # 风险金额
    risk_percentage: float  # 风险百分比
    dynamic_coefficient: float  # 动态系数
    max_position: float  # 最大可持仓量

# ==================== 市场阶段诊断模块 ====================

class MarketStageDiagnoser:
    """市场阶段诊断器
    
    负责诊断当前市场处于什么阶段，包括趋势市、震荡市、转折市等
    基于技术指标和价格行为进行判断
    """
    
    def __init__(self, window=15):
        """初始化市场阶段诊断器
        
        Args:
            window: 计算技术指标的窗口大小
        """
        self.window = window
    
    def diagnose(self, df: pd.DataFrame) -> MarketDiagnosis:
        """诊断当前市场阶段
        
        Args:
            df: 包含K线数据的DataFrame
            
        Returns:
            MarketDiagnosis: 市场诊断结果，包含阶段、角色、强度、方向等信息
        """
        # 计算技术指标
        indicators = self._calculate_indicators(df)
        
        # 判断趋势方向
        direction = self._detect_trend_direction(df, indicators)
        
        # 判断市场阶段
        stage, strength, confidence = self._detect_market_stage(df, indicators, direction)
        
        # 确定交易角色
        role = self._determine_role(stage, strength)
        
        # 识别关键价位
        key_levels = self._identify_key_levels(df, stage, direction, indicators)
        
        return MarketDiagnosis(
            stage=stage,
            role=role,
            strength=strength,
            direction=direction,
            confidence=confidence,
            key_levels=key_levels,
            indicators=indicators
        )
    
    def _calculate_indicators(self, df: pd.DataFrame) -> Dict[str, float]:
        """计算技术指标
        
        计算各种技术指标，包括移动平均线、ADX、ATR、RSI、布林带、成交量和MACD等
        
        Args:
            df: 包含K线数据的DataFrame
            
        Returns:
            Dict[str, float]: 包含各种技术指标值的字典
        """
        close = df['close'].values
        high = df['high'].values
        low = df['low'].values
        
        # 移动平均线 - 基于回测结果，使用长期趋势参数
        ma30 = pd.Series(close).rolling(30).mean().iloc[-1]  # 30周期均线
        ma90 = pd.Series(close).rolling(90).mean().iloc[-1]  # 90周期均线
        ma_ratio = abs(ma30 - ma90) / ma90 if ma90 != 0 else 0  # 均线差异比例
        
        # ADX 趋势强度
        adx = self._calculate_adx(high, low, close)  # 平均趋向指标，衡量趋势强度
        
        # ATR 波动率
        atr = self._calculate_atr(high, low, close)  # 平均真实波动范围，衡量市场波动率
        atr_percent = atr / close[-1] if close[-1] != 0 else 0  # 波动率百分比
        
        # RSI
        rsi = self._calculate_rsi(close)  # 相对强弱指标，衡量超买超卖
        
        # 布林带
        bb_upper, bb_middle, bb_lower = self._calculate_bbands(close)  # 布林带
        bb_width = (bb_upper - bb_lower) / bb_middle if bb_middle != 0 else 0  # 布林带宽度
        
        # 成交量
        volume = df['volume'].values
        volume_ma = pd.Series(volume).rolling(20).mean().iloc[-1]  # 20日成交量均线
        volume_ratio = volume[-1] / volume_ma if volume_ma > 0 else 1  # 成交量比例
        
        # MACD
        macd_divergence = self._calculate_macd_divergence(close)  # MACD背离
        
        return {
            'ma30': ma30,
            'ma90': ma90,
            'ma_ratio': ma_ratio,
            'adx': adx,
            'atr_percent': atr_percent,
            'rsi': rsi,
            'bb_width': bb_width,
            'volume_ratio': volume_ratio,
            'macd_divergence': macd_divergence,
            'close': close[-1]
        }
    
    def _calculate_adx(self, high, low, close, period=8):
        """计算 ADX - 调整为5分钟K线周期"""
        plus_dm = np.where(high[1:] > high[:-1], high[1:] - high[:-1], 0)
        minus_dm = np.where(low[:-1] > low[1:], low[:-1] - low[1:], 0)
        tr = np.maximum(high[1:] - low[1:], np.maximum(abs(high[1:] - close[:-1]), abs(low[1:] - close[:-1])))
        
        plus_di = 100 * pd.Series(plus_dm).rolling(period).mean() / pd.Series(tr).rolling(period).mean()
        minus_di = 100 * pd.Series(minus_dm).rolling(period).mean() / pd.Series(tr).rolling(period).mean()
        
        di_diff = abs(plus_di - minus_di)
        di_sum = plus_di + minus_di
        dx = 100 * di_diff / di_sum
        adx = pd.Series(dx).rolling(period).mean()
        
        return adx.iloc[-1] if len(adx) > 0 else 20
    
    def _calculate_atr(self, high, low, close, period=20):
        """计算 ATR - 基于回测结果，使用20周期ATR"""
        tr = np.maximum(high[1:] - low[1:], np.maximum(abs(high[1:] - close[:-1]), abs(low[1:] - close[:-1])))
        atr = pd.Series(tr).rolling(period).mean()
        return atr.iloc[-1] if len(atr) > 0 else 0
    
    def _calculate_rsi(self, close, period=8):
        """计算 RSI - 调整为5分钟K线周期"""
        delta = np.diff(close)
        gain = np.where(delta > 0, delta, 0)
        loss = np.where(delta < 0, -delta, 0)
        
        avg_gain = pd.Series(gain).rolling(period).mean()
        avg_loss = pd.Series(loss).rolling(period).mean()
        
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        
        return rsi.iloc[-1] if len(rsi) > 0 else 50
    
    def _calculate_bbands(self, close, period=12, std_dev=1.8):
        """计算布林带 - 调整为5分钟K线周期"""
        sma = pd.Series(close).rolling(period).mean()
        std = pd.Series(close).rolling(period).std()
        
        upper = sma + (std * std_dev)
        lower = sma - (std * std_dev)
        
        return upper.iloc[-1], sma.iloc[-1], lower.iloc[-1]
    
    def _calculate_macd_divergence(self, close, fast=12, slow=26):
        """计算 MACD 背离"""
        ema_fast = pd.Series(close).ewm(span=fast).mean()
        ema_slow = pd.Series(close).ewm(span=slow).mean()
        macd = ema_fast - ema_slow
        
        if len(macd) >= 5:
            return macd.iloc[-1] - macd.iloc[-5]
        return 0
    
    def _detect_trend_direction(self, df: pd.DataFrame, indicators: Dict) -> TrendDirection:
        """检测趋势方向"""
        close = df['close'].values
        high = df['high'].values
        low = df['low'].values
        volume = df['volume'].values
        
        ma30 = indicators['ma30']
        ma90 = indicators['ma90']
        
        current_price = close[-1]
        
        # 计算最近30天的高点和低点
        if len(close) >= 30:
            recent_highs = high[-30:]
            recent_lows = low[-30:]
            
            # 检查高点和低点的演变
            # 上涨趋势：高点抬高，低点抬高
            higher_highs = recent_highs[-1] > recent_highs[-15]
            higher_lows = recent_lows[-1] > recent_lows[-15]
            
            # 下跌趋势：低点降低，高点降低
            lower_lows = recent_lows[-1] < recent_lows[-15]
            lower_highs = recent_highs[-1] < recent_highs[-15]
            
            # 成交量分析：回调/反弹时缩量
            recent_volume = volume[-15:]
            avg_volume = np.mean(recent_volume)
            volume_trend = recent_volume[-1] / avg_volume if avg_volume > 0 else 1
            
            # 均线排列分析
            ma_bullish = ma30 > ma90
            ma_bearish = ma30 < ma90
            
            # 上涨趋势确认
            if higher_highs and higher_lows:
                # 回调时缩量，均线多头排列
                if len(close) >= 5:
                    recent_close = close[-5:]
                    if (recent_close[-1] < recent_close[-2] and volume_trend < 1.0) or ma_bullish:
                        return TrendDirection.UP
                return TrendDirection.UP
            
            # 下跌趋势确认
            elif lower_lows and lower_highs:
                # 反弹时缩量，均线空头排列
                if len(close) >= 5:
                    recent_close = close[-5:]
                    if (recent_close[-1] > recent_close[-2] and volume_trend < 1.0) or ma_bearish:
                        return TrendDirection.DOWN
                return TrendDirection.DOWN
        
        # 基于均线的趋势判断
        ma_diff_pct = (ma30 - ma90) / ma90
        if ma_diff_pct > 0.003 and current_price > ma30:
            return TrendDirection.UP
        elif ma_diff_pct < -0.003 and current_price < ma30:
            return TrendDirection.DOWN
        
        # 默认盘整
        return TrendDirection.SIDEWAYS
    
    def _detect_market_stage(self, df: pd.DataFrame, indicators: Dict, direction: TrendDirection) -> Tuple[MarketStage, float, float]:
        """检测市场阶段"""
        adx = indicators['adx']
        atr_percent = indicators['atr_percent']
        bb_width = indicators['bb_width']
        ma_ratio = indicators['ma_ratio']
        volume_ratio = indicators['volume_ratio']
        macd_divergence = indicators['macd_divergence']
        
        # 中国市场调整：更适合A股和期货市场的参数
        # 趋势市特征评分
        trending_score = 0
        if adx > 15:  # 提高ADX阈值，提高趋势识别质量
            trending_score += 3
        if ma_ratio > 0.005:  # 提高MA差异阈值，提高趋势识别质量
            trending_score += 2
        if volume_ratio > 1.0:  # 提高成交量要求，提高趋势识别质量
            trending_score += 1
        
        # 震荡市特征评分
        ranging_score = 0
        if adx < 15:  # 提高震荡市ADX阈值，减少震荡市识别
            ranging_score += 3
        if bb_width < 0.08:  # 降低布林带宽度阈值，减少震荡市识别
            ranging_score += 2
        if 0.003 < ma_ratio < 0.04:  # 调整范围，减少震荡市识别
            ranging_score += 1
        
        # 转折市特征评分
        turning_score = 0
        if atr_percent > 0.012:  # 中国市场调整：降低到 0.012
            turning_score += 2
        if abs(macd_divergence) > 0.15:  # 中国市场调整：降低到 0.15
            turning_score += 2
        if volume_ratio > 1.3:  # 中国市场调整：提高到 1.3，更注重成交量突变
            turning_score += 1
        
        # 判断阶段
        scores = {
            MarketStage.TRENDING: trending_score,
            MarketStage.RANGING: ranging_score,
            MarketStage.TURNING: turning_score
        }
        
        best_stage = max(scores.items(), key=lambda x: x[1])
        strength = min(best_stage[1] * 2, 10)
        
        sorted_scores = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        if len(sorted_scores) >= 2:
            highest_score = sorted_scores[0][1]
            second_score = sorted_scores[1][1]
            
            # 基础置信度：最高分的比例
            base_confidence = min(highest_score / 6, 1.0)  # 最多6分
            
            # 差异系数：分数差异越大，置信度越高
            if highest_score + second_score > 0:
                diff_ratio = (highest_score - second_score) / (highest_score + second_score)
                confidence = base_confidence * (0.5 + 0.5 * diff_ratio)  # 0.5-1.0之间
            else:
                confidence = base_confidence
        else:
            confidence = 0.5
        
        # 确保置信度至少为0.4（提高最低值）
        confidence = max(confidence, 0.4)
        
        return best_stage[0], strength, confidence
    
    def _determine_role(self, stage: MarketStage, strength: float) -> TradeRole:
        """确定交易角色"""
        if stage == MarketStage.TRENDING:
            return TradeRole.FARMER
        elif stage == MarketStage.RANGING:
            return TradeRole.GUARDIAN
        elif stage == MarketStage.TURNING:
            return TradeRole.SCOUT
        else:
            return TradeRole.FARMER
    
    def _identify_key_levels(self, df: pd.DataFrame, stage: MarketStage, direction: TrendDirection, indicators: Dict) -> Dict[str, float]:
        """识别关键价位"""
        close = df['close'].iloc[-1]
        
        # 使用已经计算好的指标，避免重复计算
        recent_high = df['high'].rolling(20).max().iloc[-1]
        recent_low = df['low'].rolling(20).min().iloc[-1]
        
        resistance = recent_high
        support = recent_low
        
        # 从指标字典中获取已经计算好的值
        ma30 = indicators.get('ma30', pd.Series(df['close']).rolling(30).mean().iloc[-1])
        ma90 = indicators.get('ma90', pd.Series(df['close']).rolling(90).mean().iloc[-1])
        bb_upper = indicators.get('bb_upper', 0)
        bb_lower = indicators.get('bb_lower', 0)
        
        key_levels = {
            'recent_high': recent_high,
            'recent_low': recent_low,
            'support': min(support, bb_lower, ma30),
            'resistance': max(resistance, bb_upper, ma30),
            'ma30': ma30,
            'ma90': ma90,
            'bb_upper': bb_upper,
            'bb_lower': bb_lower,
            'current_price': close
        }
        
        return key_levels

# ==================== 突破回踩信号检测模块 ====================

class BreakoutPullbackDetector:
    """突破回踩信号检测器
    
    负责检测突破回踩信号，基于趋势突破、区间反转和转折试探等策略
    只在趋势市且置信度较高时生成信号，以提高信号质量
    """
    
    def __init__(self, confirmation_period=3):
        """初始化突破回踩信号检测器
        
        Args:
            confirmation_period: 确认期数，用于确认突破信号的有效性
        """
        self.confirmation_period = confirmation_period
    
    def detect_signals(self, df: pd.DataFrame, market_diagnosis: MarketDiagnosis) -> List[TradingSignal]:
        """检测突破回踩信号
        
        根据市场阶段采用不同的信号检测策略，降低置信度要求以提高信号频率
        
        Args:
            df: 包含K线数据的DataFrame
            market_diagnosis: 市场诊断结果
            
        Returns:
            List[TradingSignal]: 交易信号列表
        """
        signals = []
        
        close = df['close']
        high = df['high']
        low = df['low']
        volume = df['volume']
        
        key_levels = market_diagnosis.key_levels
        stage = market_diagnosis.stage
        direction = market_diagnosis.direction
        
        # 根据市场阶段采用不同策略，平衡信号质量和频率
        if stage == MarketStage.TRENDING and market_diagnosis.confidence > 0.1:
            signals.extend(self._detect_trend_breakout(df, market_diagnosis))
        elif stage == MarketStage.RANGING and market_diagnosis.confidence > 0.1:
            signals.extend(self._detect_range_reversal(df, market_diagnosis))
        
        return signals
    
    def _detect_trend_breakout(self, df: pd.DataFrame, diagnosis: MarketDiagnosis) -> List[TradingSignal]:
        """检测趋势突破信号"""
        signals = []
        close = df['close']
        high = df['high']
        low = df['low']
        volume = df['volume']
        
        key_levels = diagnosis.key_levels
        resistance = key_levels['resistance']
        support = key_levels['support']
        current_price = close.iloc[-1]
        
        volume_ma = volume.rolling(20).mean()
        current_volume = volume.iloc[-1]
        avg_volume = volume_ma.iloc[-1] if len(volume_ma) > 0 and not pd.isna(volume_ma.iloc[-1]) else current_volume
        
        range_width = resistance - support if resistance > support else 1
        
        # 趋势确认：检查高点和低点的演变（中国市场调整）
        if len(close) >= 20:
            recent_highs = high.iloc[-20:]
            recent_lows = low.iloc[-20:]
            
            # 检查高点是否抬高，低点是否抬高（上涨趋势确认）
            higher_highs = recent_highs.iloc[-1] > recent_highs.iloc[-10]
            higher_lows = recent_lows.iloc[-1] > recent_lows.iloc[-10]
            
            # 检查低点是否降低，高点是否降低（下跌趋势确认）
            lower_lows = recent_lows.iloc[-1] < recent_lows.iloc[-10]
            lower_highs = recent_highs.iloc[-1] < recent_highs.iloc[-10]
            
            # 移动平均线确认
            ma30 = close.rolling(30).mean().iloc[-1]
            ma90 = close.rolling(90).mean().iloc[-1]
            ma180 = close.rolling(180).mean().iloc[-1]
            
            # RSI确认
            delta = close.diff()
            gain = (delta.where(delta > 0, 0)).rolling(14).mean().iloc[-1]
            loss = (-delta.where(delta < 0, 0)).rolling(14).mean().iloc[-1]
            rsi = 100 - (100 / (1 + (gain / loss))) if loss > 0 else 70
        else:
            return signals  # 数据不足，不生成信号
        
        # 成交量确认：降低成交量要求
        if current_volume < avg_volume * 0.5:
            return signals  # 成交量不足，不生成信号
        
        # 向上突破检测 - 进一步降低突破阈值
        if current_price > resistance * 1.00001 or (higher_highs and higher_lows):
            # 进一步降低均线排列要求
            if ma30 > ma90 * 0.995:
                # 降低成交量确认要求
                if current_volume > avg_volume * 0.8:
                    signals.extend(self._generate_buy_signal(
                        current_price, resistance, support, range_width, 
                        ma30, ma90, ma180, rsi
                    ))
        
        # 向下跌破检测 - 进一步降低突破阈值
        elif current_price < support * 0.99999 or (lower_lows and lower_highs):
            # 进一步降低均线排列要求
            if ma30 < ma90 * 1.005:
                # 降低成交量确认要求
                if current_volume > avg_volume * 0.8:
                    signals.extend(self._generate_sell_signal(
                        current_price, resistance, support, range_width, 
                        ma30, ma90, ma180, rsi
                    ))
        
        return signals
    
    def _generate_buy_signal(self, current_price, resistance, support, range_width, 
                           ma30, ma90, ma180, rsi) -> List[TradingSignal]:
        """生成买入信号"""
        signals = []
        
        # 移动平均线排列确认 - 降低要求，只需要MA30 > MA90
        if ma30 > ma90:
            # RSI确认（降低超买阈值）
            if rsi < 75:
                # 计算突破强度
                breakout_strength = (current_price - resistance) / range_width
                
                # 动态调整止损止盈（更保守的设置）
                stop_loss = max(support, current_price - range_width * 0.3)  # 更严格的止损
                take_profit = resistance + range_width * (0.5 + breakout_strength)  # 更保守的止盈
                
                # 计算风险回报比
                risk_reward_ratio = (take_profit - current_price) / (current_price - stop_loss)
                
                # 计算信号置信度
                confidence = min(0.6 + breakout_strength * 0.2, 0.9)
                
                signal = TradingSignal(
                    symbol="SYMBOL",
                    direction='BUY',
                    entry_price=current_price,
                    stop_loss=stop_loss,
                    take_profit=take_profit,
                    risk_reward_ratio=risk_reward_ratio,
                    confidence=confidence,
                    market_stage=MarketStage.TRENDING,
                    signal_type='突破回踩'
                )
                signals.append(signal)
        
        return signals
    
    def _generate_sell_signal(self, current_price, resistance, support, range_width, 
                           ma30, ma90, ma180, rsi) -> List[TradingSignal]:
        """生成卖出信号"""
        signals = []
        
        # 移动平均线排列确认 - 降低要求，只需要MA30 < MA90
        if ma30 < ma90:
            # RSI确认（降低超卖阈值）
            if rsi > 25:
                # 计算突破强度
                breakout_strength = (support - current_price) / range_width
                
                # 动态调整止损止盈（更保守的设置）
                stop_loss = min(resistance, current_price + range_width * 0.3)  # 更严格的止损
                take_profit = support - range_width * (0.5 + breakout_strength)  # 更保守的止盈
                
                # 计算风险回报比
                risk_reward_ratio = (current_price - take_profit) / (stop_loss - current_price)
                
                # 计算信号置信度
                confidence = min(0.6 + breakout_strength * 0.2, 0.9)
                
                signal = TradingSignal(
                    symbol="SYMBOL",
                    direction='SELL',
                    entry_price=current_price,
                    stop_loss=stop_loss,
                    take_profit=take_profit,
                    risk_reward_ratio=risk_reward_ratio,
                    confidence=confidence,
                    market_stage=MarketStage.TRENDING,
                    signal_type='突破回踩'
                )
                signals.append(signal)
        
        return signals
    
    def _detect_range_reversal(self, df: pd.DataFrame, diagnosis: MarketDiagnosis) -> List[TradingSignal]:
        """检测震荡市反转信号"""
        signals = []
        close = df['close']
        high = df['high']
        low = df['low']
        volume = df['volume']
        
        key_levels = diagnosis.key_levels
        resistance = key_levels['resistance']
        support = key_levels['support']
        current_price = close.iloc[-1]
        
        volume_ma = volume.rolling(20).mean()
        current_volume = volume.iloc[-1]
        avg_volume = volume_ma.iloc[-1] if len(volume_ma) > 0 and not pd.isna(volume_ma.iloc[-1]) else current_volume
        
        range_width = resistance - support if resistance > support else 1
        
        # 震荡市确认：价格在支撑阻力区间内
        if support < current_price < resistance:
            # RSI超买超卖确认
            delta = close.diff()
            gain = (delta.where(delta > 0, 0)).rolling(14).mean().iloc[-1]
            loss = (-delta.where(delta < 0, 0)).rolling(14).mean().iloc[-1]
            rsi = 100 - (100 / (1 + (gain / loss))) if loss > 0 else 70
            
            # 移动平均线确认
            ma20 = close.rolling(20).mean().iloc[-1]
            ma60 = close.rolling(60).mean().iloc[-1]
            
            # 成交量确认
            if current_volume > avg_volume * 1.3:
                # 接近支撑位的买入信号
                if current_price < support + range_width * 0.1 and rsi < 30:
                    # 检查是否有反转K线
                    if self._is_reversal_candle(df, 'BUY'):
                        # 增加均线支撑确认
                        if current_price > ma20:
                            stop_loss = support - range_width * 0.1
                            take_profit = resistance
                            risk_reward_ratio = (take_profit - current_price) / (current_price - stop_loss)
                            
                            if risk_reward_ratio > 1.5:
                                signal = TradingSignal(
                                    symbol="SYMBOL",
                                    direction='BUY',
                                    entry_price=current_price,
                                    stop_loss=stop_loss,
                                    take_profit=take_profit,
                                    risk_reward_ratio=risk_reward_ratio,
                                    confidence=0.7,
                                    market_stage=MarketStage.RANGING,
                                    signal_type='震荡反转'
                                )
                                signals.append(signal)
                
                # 接近阻力位的卖出信号
                elif current_price > resistance - range_width * 0.1 and rsi > 70:
                    # 检查是否有反转K线
                    if self._is_reversal_candle(df, 'SELL'):
                        # 增加均线压力确认
                        if current_price < ma20:
                            stop_loss = resistance + range_width * 0.1
                            take_profit = support
                            risk_reward_ratio = (current_price - take_profit) / (stop_loss - current_price)
                            
                            if risk_reward_ratio > 1.5:
                                signal = TradingSignal(
                                    symbol="SYMBOL",
                                    direction='SELL',
                                    entry_price=current_price,
                                    stop_loss=stop_loss,
                                    take_profit=take_profit,
                                    risk_reward_ratio=risk_reward_ratio,
                                    confidence=0.7,
                                    market_stage=MarketStage.RANGING,
                                    signal_type='震荡反转'
                                )
                                signals.append(signal)
        
        return signals
    
    def _is_reversal_candle(self, df: pd.DataFrame, direction: str) -> bool:
        """判断是否为反转K线"""
        if len(df) < 2:
            return False
        
        open_price = df['open'].iloc[-1]
        close_price = df['close'].iloc[-1]
        high_price = df['high'].iloc[-1]
        low_price = df['low'].iloc[-1]
        prev_close = df['close'].iloc[-2]
        
        body = abs(close_price - open_price)
        upper_shadow = high_price - max(open_price, close_price)
        lower_shadow = min(open_price, close_price) - low_price
        
        if direction == 'BUY':
            if lower_shadow > body * 2 and upper_shadow < body * 0.5:
                return True
            if close_price > open_price and open_price < prev_close and close_price > prev_close:
                return True
        
        elif direction == 'SELL':
            if upper_shadow > body * 2 and lower_shadow < body * 0.5:
                return True
            if close_price < open_price and open_price > prev_close and close_price < prev_close:
                return True
        
        return False

# ==================== 动态仓位管理模块 ====================

class DynamicPositionManager:
    """动态仓位管理器"""
    
    def __init__(self, total_capital=100000, base_risk_percent=0.012):
        """初始化动态仓位管理器
        
        Args:
            total_capital: 总资金
            base_risk_percent: 基础风险百分比（优化为0.012，即1.2%）
        """
        self.total_capital = total_capital
        self.base_risk_percent = base_risk_percent
        # 中国市场特定参数
        self.china_market_params = {
            'stock': {
                'base_risk': 0.01,  # 股票基础风险（优化）
                'max_position_ratio': 0.10,  # 单只股票最大仓位比例（优化）
                'liquidity_threshold': 800000000  # 流动性阈值（优化）
            },
            'futures': {
                'base_risk': 0.015,  # 期货基础风险（优化）
                'max_position_ratio': 0.15,  # 单个期货最大仓位比例（优化）
                'liquidity_threshold': 400000000  # 流动性阈值（优化）
            }
        }
    
    def calculate_position(self, signal: TradingSignal, market_diagnosis: MarketDiagnosis) -> PositionSizing:
        """计算动态仓位"""
        
        # 确定品种类型
        instrument_type = 'stock' if (len(signal.symbol) == 6 and signal.symbol.isdigit()) else 'futures'
        market_params = self.china_market_params.get(instrument_type, self.china_market_params['stock'])
        
        # 根据市场阶段确定动态系数
        dynamic_coefficient = self._get_dynamic_coefficient(market_diagnosis)
        
        # 计算风险金额（使用中国市场特定的基础风险）
        risk_amount = self.total_capital * market_params['base_risk'] * dynamic_coefficient
        
        # 计算单笔价格风险
        price_risk = abs(signal.entry_price - signal.stop_loss)
        if price_risk == 0:
            return PositionSizing(0, 0, 0, dynamic_coefficient, 0)
        
        # 计算仓位大小（手数）
        # 公式：仓位 = 风险金额 / 单笔价格风险
        position_size = risk_amount / price_risk
        
        # 计算实际风险百分比
        actual_risk_percent = (price_risk * position_size) / self.total_capital
        
        # 计算最大可持仓量（手数）
        # 根据中国市场特性调整最大仓位
        max_position = self.total_capital * market_params['max_position_ratio'] / signal.entry_price
        
        # 对于期货，考虑保证金因素
        if instrument_type == 'futures':
            try:
                # 导入交易规则服务
                from app.services.trading_rules import TradingRules
                
                # 计算保证金
                margin = TradingRules.calculate_margin(signal.symbol, 1, signal.entry_price)
                
                # 计算基于保证金的最大可持仓量
                max_position_by_margin = self.total_capital * market_params['max_position_ratio'] / margin
                
                # 取最小值
                max_position = min(max_position, max_position_by_margin)
            except Exception as e:
                # 如果计算保证金失败，使用默认值
                pass
        
        # 取最小值，转换为整数手数
        final_position = min(position_size, max_position)
        
        # 确保仓位为整数
        final_position = max(1, int(round(final_position)))
        
        return PositionSizing(
            position_size=final_position,
            risk_amount=risk_amount,
            risk_percentage=actual_risk_percent,
            dynamic_coefficient=dynamic_coefficient,
            max_position=max_position
        )
    
    def _get_dynamic_coefficient(self, diagnosis: MarketDiagnosis) -> float:
        """获取动态系数"""
        stage = diagnosis.stage
        strength = diagnosis.strength
        
        if stage == MarketStage.TRENDING:
            # 趋势市：根据趋势强度调整，强度越高仓位越大
            # 中国市场调整：更保守的动态系数
            return 1.0 + (strength / 10) * 0.3  # 调整为 0.3，更保守
        elif stage == MarketStage.RANGING:
            # 震荡市：保守操作
            return 1.0 + (strength / 10) * 0.1  # 更保守
        elif stage == MarketStage.TURNING:
            # 转折市：最保守
            return max(0.4, (strength / 10) * 0.1)  # 更保守，最小值 0.4
        else:
            return 1.0

# ==================== 交易执行与风险管理模块 ====================

import threading

class TradeExecutor:
    """交易执行器"""

    def __init__(self, position_manager: DynamicPositionManager, is_backtest=False, is_simulation=False, tq_executor=None):
        self.position_manager = position_manager
        self.trade_log = []
        self.positions = {}
        self.is_backtest = is_backtest
        self.is_simulation = is_simulation
        self.tq_executor = tq_executor  # 天勤SDK执行器，用于实盘平仓
        # 手续费和滑点参数
        self.fees = {
            'futures': 0.00002,  # 期货手续费比例
            'stock': 0.0003,     # 股票手续费比例
            'min_fee': 5.0       # 最低手续费
        }
        self.slippage = {
            'futures': 0.2,  # 期货滑点（点数）
            'stock': 0.0001  # 股票滑点（比例）
        }
        # 交易时间跟踪
        self.trade_entry_dates = {}  # 记录每个交易的入场日期
        # 并发控制
        self.lock = threading.RLock()  # 可重入锁，用于保护共享状态
        # 状态管理
        self.status_sync_interval = 60  # 状态同步间隔（秒）
        self.last_status_sync = datetime.now()  # 上次状态同步时间
        # 订单管理
        self.active_orders = {}  # 活跃订单，用于跟踪部分成交订单
        # 成交反馈回调
        self.order_callback = None  # 订单状态变更回调函数
    
    def _simulate_order_execution(self, symbol, direction, price, size, instrument_type):
        """模拟订单执行
        
        模拟券商API的订单执行逻辑，包括部分成交、滑点等情况
        
        Args:
            symbol: 品种代码
            direction: 交易方向 ('BUY' 或 'SELL')
            price: 下单价格
            size: 下单仓位大小
            instrument_type: 品种类型 ('stock' 或 'future')
        
        Returns:
            包含执行结果的字典，包括状态、成交大小、成交价格等
        """
        import random
        
        # 生成订单ID
        import uuid
        order_id = str(uuid.uuid4())
        
        # 模拟滑点
        if instrument_type == 'stock':
            # 股票滑点（比例）
            slippage = random.uniform(0, 0.005)  # 0.5%以内的滑点
        else:
            # 期货滑点（点数）
            slippage = random.uniform(0, 0.1)  # 0.1点以内的滑点
        
        # 计算实际成交价格
        if direction == 'BUY':
            actual_price = price * (1 + slippage) if instrument_type == 'stock' else price + slippage
        else:
            actual_price = price * (1 - slippage) if instrument_type == 'stock' else price - slippage
        
        # 模拟成交情况
        # 仓位越大，部分成交的概率越高
        if size <= 0:
            filled_size = 0
            order_status = "rejected"
            filled_percentage = 0.0
        else:
            size_int = int(size)
            if size_int <= 2:
                filled_size = size_int
                order_status = "filled"
            elif size_int <= 5:
                filled_size = random.randint(int(size_int * 0.7), size_int)
                order_status = "filled" if filled_size == size_int else "partial_filled"
            else:
                filled_size = random.randint(int(size_int * 0.3), int(size_int * 0.9))
                order_status = "partial_filled"
            filled_percentage = (filled_size / size_int) * 100
        
        # 保存活跃订单（用于后续查询和撤单）
        with self.lock:
            self.active_orders[order_id] = {
                "order_id": order_id,
                "symbol": symbol,
                "direction": direction,
                "price": price,
                "size": size,
                "filled_size": filled_size,
                "actual_price": actual_price,
                "status": order_status,
                "filled_percentage": filled_percentage,
                "timestamp": datetime.now()
            }
        
        return {
            "order_id": order_id,
            "status": order_status,
            "filled_size": filled_size,
            "actual_price": actual_price,
            "filled_percentage": filled_percentage
        }
    
    def validate_status(self):
        """验证交易状态一致性"""
        with self.lock:
            # 检查持仓与交易记录的一致性
            open_trades = [trade for trade in self.trade_log if trade['status'] == 'open']
            open_positions = list(self.positions.keys())
            
            # 检查交易记录中的开仓交易是否都在持仓中
            for trade in open_trades:
                if trade['symbol'] not in self.positions:
                    logger.warning(f"状态不一致: 交易记录中有开仓交易 {trade['symbol']}，但持仓中不存在")
                    # 修复：将交易状态更新为closed
                    trade['status'] = 'closed'
                    logger.info(f"已修复: 将交易 {trade['trade_id']} 状态更新为closed")
            
            # 检查持仓中的交易是否都在交易记录中且状态为open
            positions_to_remove = []
            for symbol in open_positions:
                position = self.positions[symbol]
                trade_id = position.get('trade_id')
                found = False
                for trade in open_trades:
                    if trade.get('trade_id') == trade_id:
                        found = True
                        break
                if not found:
                    logger.warning(f"状态不一致: 持仓中有 {symbol}，但交易记录中没有对应的开仓交易")
                    # 先尝试修复：检查是否有其他交易记录可以匹配
                    matched = False
                    for trade in self.trade_log:
                        if trade.get('symbol') == symbol and trade.get('status') == 'open':
                            # 找到匹配的交易记录，更新持仓的trade_id
                            position['trade_id'] = trade.get('trade_id')
                            logger.info(f"已修复: 持仓 {symbol} 关联到交易 {trade.get('trade_id')}")
                            matched = True
                            break
                    if not matched:
                        # 无法修复，记录需要移除的持仓
                        positions_to_remove.append(symbol)
            
            # 移除无法修复的持仓
            for symbol in positions_to_remove:
                del self.positions[symbol]
                if symbol in self.trade_entry_dates:
                    del self.trade_entry_dates[symbol]
                logger.info(f"已修复: 从持仓中移除 {symbol}")
            
            return True
    
    def sync_status(self):
        """同步交易状态"""
        with self.lock:
            current_time = datetime.now()
            # 检查是否需要同步
            if (current_time - self.last_status_sync).total_seconds() < self.status_sync_interval:
                return
            
            # 验证状态一致性
            self.validate_status()
            
            # 更新同步时间
            self.last_status_sync = current_time
            logger.info("交易状态同步完成")
    
    def get_trade_status(self, trade_id=None):
        """获取交易状态
        
        Args:
            trade_id: 交易ID，如果为None则返回所有交易状态
        
        Returns:
            交易状态或交易状态列表
        """
        with self.lock:
            if trade_id:
                for trade in self.trade_log:
                    if trade.get('trade_id') == trade_id:
                        return trade
                return None
            else:
                return self.trade_log.copy()
    
    def get_order_status(self, order_id):
        """获取订单状态
        
        Args:
            order_id: 订单ID
        
        Returns:
            订单状态信息
        """
        with self.lock:
            if order_id in self.active_orders:
                return self.active_orders[order_id]
            else:
                # 查找已完成的订单
                for trade in self.trade_log:
                    if trade.get('order_id') == order_id:
                        return {
                            "order_id": order_id,
                            "symbol": trade.get('symbol'),
                            "direction": trade.get('direction'),
                            "price": trade.get('entry_price'),
                            "size": trade.get('target_position_size'),
                            "filled_size": trade.get('actual_position_size'),
                            "actual_price": trade.get('actual_entry_price'),
                            "status": trade.get('order_status'),
                            "filled_percentage": trade.get('filled_percentage'),
                            "timestamp": trade.get('timestamp')
                        }
                return None
    
    def update_order_status(self, order_id, new_status, filled_size=None, actual_price=None):
        """更新订单状态
        
        Args:
            order_id: 订单ID
            new_status: 新的订单状态
            filled_size: 新的成交大小
            actual_price: 新的成交价格
        
        Returns:
            是否更新成功
        """
        with self.lock:
            if order_id in self.active_orders:
                order = self.active_orders[order_id]
                order["status"] = new_status
                if filled_size is not None:
                    order["filled_size"] = filled_size
                    order["filled_percentage"] = (filled_size / order["size"]) * 100
                if actual_price is not None:
                    order["actual_price"] = actual_price
                
                # 更新对应的交易记录
                for trade in self.trade_log:
                    if trade.get('order_id') == order_id:
                        trade["order_status"] = new_status
                        if filled_size is not None:
                            trade["actual_position_size"] = filled_size
                            trade["filled_percentage"] = (filled_size / trade["target_position_size"]) * 100
                        if actual_price is not None:
                            trade["actual_entry_price"] = actual_price
                        break
                
                # 如果订单已完成，从活跃订单中移除
                if new_status in ["filled", "cancelled"]:
                    del self.active_orders[order_id]
                
                return True
            return False
    
    def get_active_orders(self):
        """获取所有活跃订单
        
        Returns:
            活跃订单列表
        """
        with self.lock:
            return list(self.active_orders.values())
    
    def set_order_callback(self, callback):
        """设置订单状态变更回调函数
        
        Args:
            callback: 回调函数，接收订单状态变更信息
        """
        self.order_callback = callback
    
    def _simulate_order_feedback(self, order_id):
        """模拟订单成交反馈
        
        模拟券商API的成交反馈机制，用于测试和演示
        
        Args:
            order_id: 订单ID
        """
        import threading
        import time
        
        def feedback_thread():
            # 模拟网络延迟
            time.sleep(0.5)
            
            # 获取订单信息
            order = self.get_order_status(order_id)
            if not order:
                return
            
            # 模拟部分成交的后续成交
            if order.get("status") == "partial_filled":
                # 模拟剩余仓位的成交
                remaining_size = order.get("size") - order.get("filled_size", 0)
                if remaining_size > 0:
                    # 模拟剩余仓位的部分成交
                    additional_filled = min(remaining_size, int(remaining_size * 0.6))
                    new_filled_size = order.get("filled_size", 0) + additional_filled
                    new_status = "filled" if new_filled_size >= order.get("size") else "partial_filled"
                    
                    # 更新订单状态
                    self.update_order_status(
                        order_id, 
                        new_status, 
                        new_filled_size,
                        order.get("actual_price")  # 使用相同的成交价格
                    )
                    
                    # 触发回调
                    if self.order_callback:
                        self.order_callback({
                            "order_id": order_id,
                            "status": new_status,
                            "filled_size": new_filled_size,
                            "filled_percentage": (new_filled_size / order.get("size")) * 100,
                            "actual_price": order.get("actual_price"),
                            "timestamp": datetime.now()
                        })
        
        # 启动线程模拟成交反馈
        thread = threading.Thread(target=feedback_thread)
        thread.daemon = True
        thread.start()
    
    def process_order_feedback(self, feedback):
        """处理订单成交反馈
        
        处理从券商API收到的成交反馈
        
        Args:
            feedback: 成交反馈信息，包含订单ID、状态、成交大小等
        
        Returns:
            是否处理成功
        """
        order_id = feedback.get("order_id")
        if not order_id:
            logger.error("成交反馈缺少订单ID")
            return False
        
        # 更新订单状态
        success = self.update_order_status(
            order_id,
            feedback.get("status"),
            feedback.get("filled_size"),
            feedback.get("actual_price")
        )
        
        if success and self.order_callback:
            # 触发回调
            self.order_callback(feedback)
        
        return success
    
    def generate_trade_execution_report(self, trade_id=None):
        """生成交易执行报告
        
        生成详细的交易执行信息，包括交易的详细信息、成交情况、盈亏情况等
        
        Args:
            trade_id: 交易ID，如果为None则生成所有交易的报告
        
        Returns:
            交易执行报告
        """
        import pandas as pd
        
        if trade_id:
            # 生成单个交易的报告
            trade = self.get_trade_status(trade_id)
            if not trade:
                return {"error": "交易不存在"}
            
            # 构建交易执行报告
            report = {
                "trade_id": trade.get("trade_id"),
                "symbol": trade.get("original_symbol"),
                "direction": trade.get("direction"),
                "entry_time": trade.get("timestamp"),
                "exit_time": trade.get("exit_time"),
                "target_position_size": trade.get("target_position_size"),
                "actual_position_size": trade.get("actual_position_size"),
                "filled_percentage": trade.get("filled_percentage"),
                "entry_price": trade.get("entry_price"),
                "actual_entry_price": trade.get("actual_entry_price"),
                "exit_price": trade.get("exit_price"),
                "stop_loss": trade.get("stop_loss"),
                "take_profit": trade.get("take_profit"),
                "order_status": trade.get("order_status"),
                "trade_status": trade.get("status"),
                "pnl": trade.get("pnl"),
                "entry_fee": trade.get("entry_fee"),
                "exit_fee": trade.get("exit_fee"),
                "total_fee": trade.get("total_fee"),
                "exit_reason": trade.get("exit_reason"),
                "market_stage": trade.get("market_stage"),
                "trade_role": trade.get("trade_role"),
                "signal_confidence": trade.get("signal_confidence"),
                "market_diagnosis_confidence": trade.get("market_diagnosis_confidence")
            }
            
            return report
        else:
            # 生成所有交易的报告
            trades = self.get_trade_status()
            if not trades:
                return {"error": "暂无交易记录"}
            
            # 构建交易执行报告列表
            reports = []
            for trade in trades:
                report = {
                    "trade_id": trade.get("trade_id"),
                    "symbol": trade.get("original_symbol"),
                    "direction": trade.get("direction"),
                    "entry_time": trade.get("timestamp"),
                    "exit_time": trade.get("exit_time"),
                    "target_position_size": trade.get("target_position_size"),
                    "actual_position_size": trade.get("actual_position_size"),
                    "filled_percentage": trade.get("filled_percentage"),
                    "entry_price": trade.get("entry_price"),
                    "actual_entry_price": trade.get("actual_entry_price"),
                    "exit_price": trade.get("exit_price"),
                    "stop_loss": trade.get("stop_loss"),
                    "take_profit": trade.get("take_profit"),
                    "order_status": trade.get("order_status"),
                    "trade_status": trade.get("status"),
                    "pnl": trade.get("pnl"),
                    "entry_fee": trade.get("entry_fee"),
                    "exit_fee": trade.get("exit_fee"),
                    "total_fee": trade.get("total_fee"),
                    "exit_reason": trade.get("exit_reason"),
                    "market_stage": trade.get("market_stage"),
                    "trade_role": trade.get("trade_role"),
                    "signal_confidence": trade.get("signal_confidence"),
                    "market_diagnosis_confidence": trade.get("market_diagnosis_confidence")
                }
                reports.append(report)
            
            # 生成统计信息
            df = pd.DataFrame(reports)
            stats = {
                "total_trades": len(reports),
                "filled_trades": len(df[df["filled_percentage"] >= 100]),
                "partial_filled_trades": len(df[df["filled_percentage"] < 100]),
                "average_filled_percentage": df["filled_percentage"].mean(),
                "total_pnl": df["pnl"].sum(),
                "average_pnl": df["pnl"].mean(),
                "winning_trades": len(df[df["pnl"] > 0]),
                "losing_trades": len(df[df["pnl"] <= 0]),
                "win_rate": len(df[df["pnl"] > 0]) / len(reports) if reports else 0
            }
            
            return {
                "trades": reports,
                "statistics": stats
            }
    
    def generate_order_report(self, order_id=None):
        """生成订单执行报告
        
        生成详细的订单执行信息，包括订单的详细信息、成交情况等
        
        Args:
            order_id: 订单ID，如果为None则生成所有活跃订单的报告
        
        Returns:
            订单执行报告
        """
        if order_id:
            # 生成单个订单的报告
            order = self.get_order_status(order_id)
            if not order:
                return {"error": "订单不存在"}
            
            return order
        else:
            # 生成所有活跃订单的报告
            active_orders = self.get_active_orders()
            if not active_orders:
                return {"error": "暂无活跃订单"}
            
            return active_orders
    
    def cancel_order(self, order_id):
        """撤单
        
        支持对部分成交订单的撤单操作
        
        Args:
            order_id: 订单ID
        
        Returns:
            撤单结果
        """
        # 检查订单是否存在且为活跃状态
        order = self.get_order_status(order_id)
        if not order:
            logger.error(f"订单不存在: {order_id}")
            return {"status": "failed", "reason": "订单不存在"}
        
        # 检查订单是否为活跃状态
        if order.get("status") in ["filled", "cancelled"]:
            logger.error(f"订单状态不允许撤单: {order.get('status')}")
            return {"status": "failed", "reason": f"订单状态不允许撤单: {order.get('status')}"}
        
        # 模拟撤单操作
        # 在实际交易中，这里应该调用券商API的撤单接口
        cancel_result = self._simulate_cancel_order(order_id)
        
        if cancel_result["status"] == "success":
            # 更新订单状态
            self.update_order_status(order_id, "cancelled")
            
            # 触发回调
            if self.order_callback:
                self.order_callback({
                    "order_id": order_id,
                    "status": "cancelled",
                    "timestamp": datetime.now()
                })
            
            logger.info(f"撤单成功: {order_id}")
            return {"status": "success", "order_id": order_id}
        else:
            logger.error(f"撤单失败: {order_id}, 原因: {cancel_result.get('reason')}")
            return {"status": "failed", "reason": cancel_result.get('reason')}
    
    def _simulate_cancel_order(self, order_id):
        """模拟撤单操作
        
        模拟券商API的撤单操作
        
        Args:
            order_id: 订单ID
        
        Returns:
            撤单结果
        """
        import time
        
        # 模拟网络延迟
        time.sleep(0.2)
        
        # 检查订单是否在活跃订单中
        if order_id not in self.active_orders:
            return {"status": "failed", "reason": "订单不存在或已完成"}
        
        # 模拟撤单成功
        return {"status": "success"}
    
    def cancel_all_orders(self):
        """撤销所有活跃订单
        
        Returns:
            撤单结果列表
        """
        active_orders = self.get_active_orders()
        results = []
        
        for order in active_orders:
            result = self.cancel_order(order.get("order_id"))
            results.append(result)
        
        return results
    
    def _get_instrument_type(self, symbol: str) -> str:
        """获取品种类型"""
        # 6位纯数字为股票
        if len(symbol) == 6 and symbol.isdigit():
            return 'stock'
        # 带有交易所后缀的股票代码（如600000.SH）
        elif '.' in symbol:
            base_symbol = symbol.split('.')[0]
            if len(base_symbol) == 6 and base_symbol.isdigit():
                return 'stock'
        # 期货品种（如rb2605, SHFE.rb2605）
        return 'futures'
    
    def _format_symbol_for_api(self, symbol: str, instrument_type: str) -> str:
        """格式化品种代码以适应不同的API接口"""
        if instrument_type == 'stock':
            # 股票代码格式化，适应QMT接口
            if len(symbol) == 6 and symbol.isdigit():
                # 根据股票代码前缀判断交易所
                if symbol.startswith('6'):
                    return f"{symbol}.SH"  # 上海证券交易所
                else:
                    return f"{symbol}.SZ"  # 深圳证券交易所
        elif instrument_type == 'futures':
            # 期货代码格式化，适应TQSDK接口
            if '.' not in symbol:
                # 尝试添加交易所前缀
                # 这里简化处理，实际应该根据具体品种映射到正确的交易所
                return symbol
        return symbol
    
    def _apply_slippage(self, price: float, direction: str, instrument_type: str) -> float:
        """应用滑点"""
        if not (self.is_backtest or self.is_simulation):
            return price
        
        if instrument_type == 'futures':
            if direction == 'BUY':
                return price + self.slippage['futures']
            else:
                return price - self.slippage['futures']
        else:  # stock
            if direction == 'BUY':
                return price * (1 + self.slippage['stock'])
            else:
                return price * (1 - self.slippage['stock'])
    
    def _calculate_fee(self, symbol: str, price: float, position_size: float, instrument_type: str) -> float:
        """计算手续费，统一使用 TradingRules"""
        if not (self.is_backtest or self.is_simulation):
            return 0.0
        
        # 使用统一的交易规则库计算手续费
        return TradingRules.calculate_fee(symbol, position_size, price)
    
    def _check_t1_rule(self, symbol: str, direction: str) -> bool:
        """检查T+1交易规则
        
        Args:
            symbol: 交易品种代码
            direction: 交易方向 ('BUY' 或 'SELL')
            
        Returns:
            bool: 是否符合T+1交易规则
        """
        # 只有股票需要T+1规则检查
        instrument_type = self._get_instrument_type(symbol)
        if instrument_type != 'stock':
            return True
        
        # 买入不需要T+1检查
        if direction == 'BUY':
            return True
        
        # 卖出需要检查是否满足T+1条件
        formatted_symbol = self._format_symbol_for_api(symbol, instrument_type)
        if formatted_symbol not in self.positions:
            return True
        
        position = self.positions[formatted_symbol]
        entry_date = position.get('entry_date')
        if not entry_date:
            return True
        
        current_date = datetime.now().date()
        # 检查是否至少隔了一个交易日
        # 注意：这里简化处理，实际应该考虑节假日
        return current_date > entry_date
    
    def execute_trade(self, signal: TradingSignal, market_diagnosis: MarketDiagnosis) -> Dict:
        """执行交易"""
        max_retries = 3
        retry_count = 0
        
        while retry_count < max_retries:
            try:
                # 检查T+1交易规则
                if not self._check_t1_rule(signal.symbol, signal.direction):
                    return {"status": "rejected", "reason": "T+1交易规则限制"}
                
                # 计算仓位
                position_sizing = self.position_manager.calculate_position(signal, market_diagnosis)
                
                # 检查是否符合入场条件
                if not self._check_entry_conditions(signal, position_sizing, market_diagnosis):
                    return {"status": "rejected", "reason": "入场条件不满足"}
                
                # 获取品种类型
                instrument_type = self._get_instrument_type(signal.symbol)
                
                # 格式化品种代码以适应API接口
                formatted_symbol = self._format_symbol_for_api(signal.symbol, instrument_type)
                
                # 应用滑点
                entry_price = self._apply_slippage(signal.entry_price, signal.direction, instrument_type)
                
                # 计算手续费 (使用统一规则)
                entry_fee = self._calculate_fee(formatted_symbol, entry_price, position_sizing.position_size, instrument_type)
                
                # 获取合约乘数 (用于盈亏计算)
                multiplier = TradingRules.get_multiplier(formatted_symbol)
                
                # 转换仓位大小为整数（股票以股为单位，1手=100股）
                if instrument_type == 'stock':
                    # 计算股数，确保是100的整数倍（1手=100股）
                    position_size = int(round(position_sizing.position_size / 100)) * 100
                else:
                    position_size = position_sizing.position_size
                
                # 生成唯一交易ID
                import uuid
                trade_id = str(uuid.uuid4())
            
            # 创建交易记录
                trade_record = {
                    "trade_id": trade_id,  # 唯一交易ID
                    "timestamp": datetime.now(),
                    "entry_date": datetime.now().date(),  # 记录入场日期
                    "symbol": formatted_symbol,  # 使用格式化后的品种代码
                    "original_symbol": signal.symbol,  # 保留原始品种代码
                    "direction": signal.direction,
                    "entry_price": entry_price,  # 下单价格
                    "actual_entry_price": None,  # 实际成交价格
                    "stop_loss": signal.stop_loss,
                    "take_profit": signal.take_profit,
                    "target_position_size": position_size,  # 目标仓位
                    "actual_position_size": None,  # 实际成交仓位
                    "multiplier": multiplier,  # 记录乘数
                    "risk_amount": position_sizing.risk_amount,
                    "risk_percentage": position_sizing.risk_percentage,
                    "dynamic_coefficient": position_sizing.dynamic_coefficient,
                    "market_stage": market_diagnosis.stage.value,
                    "trade_role": market_diagnosis.role.value,
                    "signal_confidence": signal.confidence,
                    "market_diagnosis_confidence": market_diagnosis.confidence,
                    "entry_fee": entry_fee,
                    "status": "open",
                    "order_status": "pending",  # 订单状态：pending, partial_filled, filled, cancelled
                    "filled_percentage": 0,  # 成交比例
                    "order_id": None,  # 订单ID，用于后续查询和撤单
                    # xtquant所需字段
                    "account": None,  # 资金账号对象，需要在实际使用时设置
                    "price_type": 1,  # 默认使用限价单（xtconstant.FIX_PRICE）
                    "strategy_name": "trading_system",  # 策略名称
                    "order_remark": f"{signal.signal_type}_{market_diagnosis.stage.value}"  # 委托备注
                }
            
                # 检查是否已经存在相同的交易（防止重复下单）
                for existing_trade in self.trade_log:
                    if (existing_trade['original_symbol'] == signal.symbol and 
                        existing_trade['direction'] == signal.direction and 
                        existing_trade['status'] == 'open'):
                        # 检查是否为部分成交订单
                        filled_percentage = existing_trade.get('filled_percentage', 100)
                        if filled_percentage < 100:
                            # 部分成交订单，允许继续成交剩余部分
                            logger.info(f"品种 {signal.symbol} 有部分成交订单，允许继续成交剩余部分")
                        else:
                            # 已完全成交的订单，拒绝重复开仓
                            logger.warning(f"品种 {signal.symbol} 已有同方向的未平仓交易，拒绝重复开仓")
                            return {"status": "rejected", "reason": "已有同方向未平仓交易"}
                
                # 模拟订单执行
                execution_result = self._simulate_order_execution(
                    formatted_symbol, 
                    signal.direction, 
                    entry_price, 
                    position_size, 
                    instrument_type
                )
                
                # 更新交易记录
                trade_record["order_id"] = execution_result["order_id"]
                trade_record["actual_entry_price"] = execution_result["actual_price"]
                trade_record["actual_position_size"] = execution_result["filled_size"]
                trade_record["order_status"] = execution_result["status"]
                trade_record["filled_percentage"] = execution_result["filled_percentage"]
                
                # 根据实际成交仓位重新计算开仓手续费
                if execution_result["filled_size"] > 0:
                    # 使用实际成交价格和仓位重新计算手续费
                    trade_record["entry_fee"] = self._calculate_fee(
                        formatted_symbol, 
                        execution_result["actual_price"], 
                        execution_result["filled_size"], 
                        instrument_type
                    )
                
                # 检查是否有实际成交
                if execution_result["filled_size"] > 0:
                    # 记录交易（加锁保护共享状态）
                    with self.lock:
                        self.trade_log.append(trade_record)
                        self.positions[formatted_symbol] = trade_record  # 使用格式化后的品种代码作为键
                        self.trade_entry_dates[formatted_symbol] = datetime.now().date()  # 记录入场日期
                    
                    # 使用结构化日志记录交易执行成功
                    log_trade_execution(signal, {"status": "executed", "trade_record": trade_record})
                    logger.info(f"交易执行成功: {signal.direction} {signal.symbol} @ {execution_result['actual_price']}, 目标仓位: {position_size}, 实际成交: {execution_result['filled_size']} ({execution_result['filled_percentage']:.1f}%)")
                    # 模拟成交反馈（如果是部分成交）
                    if execution_result["status"] == "partial_filled":
                        self._simulate_order_feedback(execution_result["order_id"])
                    
                    return {
                        "status": "executed", 
                        "trade_record": trade_record, 
                        "trade_id": trade_id,
                        "order_id": execution_result["order_id"],
                        "filled_size": execution_result["filled_size"],
                        "filled_percentage": execution_result["filled_percentage"]
                    }
                else:
                    # 未成交
                    logger.warning(f"订单未成交: {formatted_symbol}, 目标仓位: {position_size}")
                    return {
                        "status": "rejected", 
                        "reason": "订单未成交",
                        "trade_id": trade_id,
                        "order_id": execution_result["order_id"]
                    }
            except Exception as e:
                retry_count += 1
                # 使用结构化日志记录错误
                log_error("执行交易", e, {"symbol": signal.symbol, "direction": signal.direction})
                
                # 分级错误处理
                if isinstance(e, (ConnectionError, TimeoutError, OSError)):
                    # 网络或系统错误，可重试
                    if retry_count < max_retries:
                        logger.info(f"网络错误，第{retry_count}次重试...")
                        import time
                        time.sleep(1)  # 等待1秒后重试
                        continue
                    else:
                        return {"status": "error", "reason": f"网络错误，已重试{max_retries}次: {str(e)}"}
                elif isinstance(e, ValueError):
                    # 数据错误，不重试
                    return {"status": "error", "reason": f"数据错误: {str(e)}"}
                else:
                    # 其他错误，可重试
                    if retry_count < max_retries:
                        logger.info(f"未知错误，第{retry_count}次重试...")
                        import time
                        time.sleep(0.5)  # 等待0.5秒后重试
                        continue
                    else:
                        return {"status": "error", "reason": f"执行失败，已重试{max_retries}次: {str(e)}"}

    
    def _check_entry_conditions(self, signal: TradingSignal, position_sizing: PositionSizing, market_diagnosis: MarketDiagnosis) -> bool:
        """检查入场条件 - 避免重复开仓"""
        # 获取品种类型
        instrument_type = self._get_instrument_type(signal.symbol)
        # 格式化品种代码以适应API接口
        formatted_symbol = self._format_symbol_for_api(signal.symbol, instrument_type)
        
        # 如果已经有同一品种的持仓，不再开新仓（加锁保护共享状态）
        with self.lock:
            if formatted_symbol in self.positions:
                logger.warning(f"品种 {signal.symbol} 已有持仓，拒绝重复开仓")
                return False
        
        # 检查是否为交易时间（回测模式跳过）
        if not (self.is_backtest or self.is_simulation):
            current_time = datetime.now()
            if not ChinaMarketUtils.is_trading_time(current_time, instrument_type):
                logger.warning(f"非交易时间，拒绝交易: {current_time}")
                return False
        
        # 检查价格是否在涨跌停板范围内
        if not ChinaMarketUtils.is_price_valid(signal.symbol, signal.entry_price):
            logger.warning(f"价格超出涨跌停板范围，拒绝交易: {signal.entry_price}")
            return False
        
        # 检查特殊情况（涨停板、跌停板、停牌）
        # 简化处理：假设前收盘价为当前价格的90%
        previous_close = signal.entry_price * 0.9
        special_strategy = ChinaMarketUtils.get_special_strategy(
            signal.symbol, signal.entry_price, previous_close, 10000
        )
        
        if special_strategy['suggestion'] == 'avoid':
            logger.warning(f"特殊情况，拒绝交易: {special_strategy}")
            return False
        
        # 检查信号质量
        if signal.confidence < 0.1:
            logger.warning(f"信号置信度过低 ({signal.confidence:.2f})，拒绝交易")
            return False
        
        # 检查市场诊断置信度
        if market_diagnosis.confidence < 0.1:
            logger.warning(f"市场诊断置信度过低 ({market_diagnosis.confidence:.2f})，拒绝交易")
            return False
        
        return True
    
    def monitor_and_close(self, current_price: float, symbol: str, current_date=None, symbol_risk_config=None) -> List[Dict]:
        """监控并平仓"""
        max_retries = 3
        retry_count = 0
        
        while retry_count < max_retries:
            try:
                closed_trades = []
                
                # 格式化品种代码
                instrument_type = self._get_instrument_type(symbol)
                formatted_symbol = self._format_symbol_for_api(symbol, instrument_type)
                
                # 加锁保护共享状态
                with self.lock:
                    if formatted_symbol not in self.positions:
                        return closed_trades
                    
                    position = self.positions[formatted_symbol]
                    
                    # 使用最新的风险配置更新止盈止损参数
                    if symbol_risk_config:
                        # 更新止盈止损参数
                        if symbol_risk_config.get('stop_loss'):
                            stop_loss_percent = symbol_risk_config.get('stop_loss')
                            position['stop_loss'] = position['entry_price'] * (1 - stop_loss_percent / 100)
                        if symbol_risk_config.get('take_profit'):
                            take_profit_percent = symbol_risk_config.get('take_profit')
                            position['take_profit'] = position['entry_price'] * (1 + take_profit_percent / 100)
                # 使用传入的日期或系统当前日期
                if current_date is None:
                    current_date = datetime.now().date()
                
                # 检查是否需要次日平仓
                if formatted_symbol in self.trade_entry_dates:
                    entry_date = self.trade_entry_dates[formatted_symbol]
                    # 如果当前日期晚于入场日期，强制平仓
                    if current_date > entry_date:
                        close_result = self._close_trade(position, current_price, "next_day_exit")
                        if close_result:
                            closed_trades.append(close_result)
                        return closed_trades
                
                # 使用实际成交仓位和价格
                actual_position_size = position.get("actual_position_size", position.get("target_position_size", 0))
                actual_entry_price = position.get("actual_entry_price", position.get("entry_price"))
                
                # 检查实际仓位是否为0
                if not actual_position_size or actual_position_size <= 0:
                    logger.warning(f"实际仓位为0，移除持仓: {formatted_symbol}")
                    with self.lock:
                        if formatted_symbol in self.positions:
                            del self.positions[formatted_symbol]
                        if formatted_symbol in self.trade_entry_dates:
                            del self.trade_entry_dates[formatted_symbol]
                    return closed_trades
                
                # 计算当前盈亏
                if position['direction'] == 'BUY':
                    current_pnl = (current_price - actual_entry_price) * actual_position_size * position.get('multiplier', 1)
                else:
                    current_pnl = (actual_entry_price - current_price) * actual_position_size * position.get('multiplier', 1)
                
                # 检查最大亏损限制
                max_loss_limit = position.get('risk_amount', 0) * 1.5  # 允许150%的风险金额
                if current_pnl < -max_loss_limit:
                    logger.warning(f"达到最大亏损限制，强制平仓: {current_pnl:.2f} < -{max_loss_limit:.2f}")
                    close_result = self._close_trade(position, current_price, "max_loss_limit")
                    if close_result:
                        closed_trades.append(close_result)
                    return closed_trades
                
                # 跟踪止损策略
                # 根据文档：设置追踪止损，当价格向有利方向移动时，止损位也相应调整
                if position['direction'] == 'BUY':
                    # 检查是否需要调整止损位（跟踪止损）
                    # 当价格上涨一定幅度时，调整止损位
                    profit = current_price - actual_entry_price
                    if profit > 0:
                        # 计算新的止损位：当前价格 - 一定比例的利润
                        new_stop_loss = current_price - (profit * 0.5)  # 保留50%的利润
                        if new_stop_loss > position['stop_loss']:
                            old_stop_loss = position['stop_loss']
                            position['stop_loss'] = new_stop_loss
                            logger.info(f"调整止损位: {old_stop_loss:.2f} → {new_stop_loss:.2f}")
                    
                    # 检查止损和止盈
                    if current_price <= position['stop_loss']:
                        logger.info(f"触发止损: {current_price:.2f} <= {position['stop_loss']:.2f}")
                        close_result = self._close_trade(position, current_price, "stop_loss")
                        if close_result:
                            closed_trades.append(close_result)
                    elif current_price >= position['take_profit']:
                        logger.info(f"触发止盈: {current_price:.2f} >= {position['take_profit']:.2f}")
                        close_result = self._close_trade(position, current_price, "take_profit")
                        if close_result:
                            closed_trades.append(close_result)
                elif position['direction'] == 'SELL':
                    # 检查是否需要调整止损位（跟踪止损）
                    # 当价格下跌一定幅度时，调整止损位
                    profit = actual_entry_price - current_price
                    if profit > 0:
                        # 计算新的止损位：当前价格 + 一定比例的利润
                        new_stop_loss = current_price + (profit * 0.5)  # 保留50%的利润
                        if new_stop_loss < position['stop_loss']:
                            old_stop_loss = position['stop_loss']
                            position['stop_loss'] = new_stop_loss
                            logger.info(f"调整止损位: {old_stop_loss:.2f} → {new_stop_loss:.2f}")
                    
                    # 检查止损和止盈
                    if current_price >= position['stop_loss']:
                        logger.info(f"触发止损: {current_price:.2f} >= {position['stop_loss']:.2f}")
                        close_result = self._close_trade(position, current_price, "stop_loss")
                        if close_result:
                            closed_trades.append(close_result)
                    elif current_price <= position['take_profit']:
                        logger.info(f"触发止盈: {current_price:.2f} <= {position['take_profit']:.2f}")
                        close_result = self._close_trade(position, current_price, "take_profit")
                        if close_result:
                            closed_trades.append(close_result)
                
                # 检查持仓时间过长
                entry_time = position.get('timestamp')
                if entry_time:
                    holding_duration = datetime.now() - entry_time
                    # 如果持仓超过3天，强制平仓
                    if holding_duration.total_seconds() > 3 * 24 * 3600:
                        logger.warning(f"持仓时间过长（{holding_duration.total_seconds()/3600:.1f}小时），强制平仓")
                        close_result = self._close_trade(position, current_price, "holding_time_exceeded")
                        if close_result:
                            closed_trades.append(close_result)
                        return closed_trades
                
                return closed_trades
            except Exception as e:
                retry_count += 1
                # 使用结构化日志记录错误
                log_error("监控和平仓", e, {"symbol": symbol, "current_price": current_price})
                
                # 分级错误处理
                if isinstance(e, (ConnectionError, TimeoutError, OSError)):
                    # 网络或系统错误，可重试
                    if retry_count < max_retries:
                        logger.info(f"网络错误，第{retry_count}次重试...")
                        import time
                        time.sleep(1)  # 等待1秒后重试
                        continue
                    else:
                        logger.error(f"监控和平仓失败，已重试{max_retries}次: {str(e)}")
                        return []
                elif isinstance(e, ValueError):
                    # 数据错误，不重试
                    logger.error(f"数据错误: {str(e)}")
                    return []
                else:
                    # 其他错误，可重试
                    if retry_count < max_retries:
                        logger.info(f"未知错误，第{retry_count}次重试...")
                        import time
                        time.sleep(0.5)  # 等待0.5秒后重试
                        continue
                    else:
                        logger.error(f"监控和平仓失败，已重试{max_retries}次: {str(e)}")
                        return []
    
    def _close_trade(self, position: Dict, exit_price: float, exit_reason: str) -> Dict:
        """平仓"""
        max_retries = 3
        retry_count = 0

        while retry_count < max_retries:
            try:
                symbol = position['symbol']
                direction = position['direction']

                # 实盘/模拟盘模式：调用天勤SDK实际平仓
                if not self.is_backtest and not self.is_simulation and self.tq_executor:
                    logger.info(f"实盘自动平仓: {symbol}, 方向: {direction}, 原因: {exit_reason}")
                    order = self.tq_executor.close_position(
                        symbol=symbol,
                        direction='long' if direction == 'BUY' else 'short',
                        volume=int(position.get("actual_position_size", position.get("target_position_size", 1))),
                        price=exit_price
                    )
                    if order:
                        logger.info(f"实盘平仓订单成功: {order.order_id if hasattr(order, 'order_id') else 'N/A'}")
                    else:
                        logger.warning(f"实盘平仓订单未成功返回，可能已平或价格超限")

                # 获取品种类型
                instrument_type = self._get_instrument_type(symbol)

                # 应用滑点
                adjusted_exit_price = self._apply_slippage(exit_price, 'SELL' if position['direction'] == 'BUY' else 'BUY', instrument_type)

                # 获取合约乘数
                multiplier = position.get('multiplier', TradingRules.get_multiplier(symbol))

                # 使用实际成交仓位和价格
                actual_position_size = position.get("actual_position_size", position.get("target_position_size", 0))
                actual_entry_price = position.get("actual_entry_price", position.get("entry_price"))

                # 检查实际仓位是否有效
                if not actual_position_size or actual_position_size <= 0:
                    logger.warning(f"实际仓位无效，跳过平仓: {actual_position_size}")
                    return position

                # 计算盈亏 (实际入场价与出场价之差 * 实际成交手数 * 乘数)
                if position['direction'] == 'BUY':
                    pnl = (adjusted_exit_price - actual_entry_price) * actual_position_size * multiplier
                else:
                    pnl = (actual_entry_price - adjusted_exit_price) * actual_position_size * multiplier

                # 计算平仓手续费 (使用统一规则，基于实际成交仓位)
                exit_fee = self._calculate_fee(symbol, adjusted_exit_price, actual_position_size, instrument_type)

                # 扣除手续费 (总盈亏 = 差价盈亏 - 开仓费 - 平仓费)
                total_fee = position.get('entry_fee', 0) + exit_fee
                pnl -= total_fee

                # 更新交易记录
                position['exit_price'] = adjusted_exit_price
                position['exit_time'] = datetime.now()
                position['pnl'] = pnl
                position['exit_fee'] = exit_fee
                position['total_fee'] = total_fee
                position['exit_reason'] = exit_reason
                position['status'] = "closed"

                # 使用结构化日志记录仓位平仓
                log_position_closed(position, pnl)

                # 从持仓中移除（加锁保护共享状态）
                with self.lock:
                    if symbol in self.positions:
                        del self.positions[symbol]

                    # 从交易入场日期记录中移除
                    if symbol in self.trade_entry_dates:
                        del self.trade_entry_dates[symbol]

                return position
            except Exception as e:
                retry_count += 1
                # 使用结构化日志记录错误
                log_error("平仓", e, {"symbol": symbol, "exit_price": exit_price, "exit_reason": exit_reason})
                
                # 分级错误处理
                if isinstance(e, (ConnectionError, TimeoutError, OSError)):
                    # 网络或系统错误，可重试
                    if retry_count < max_retries:
                        logger.info(f"网络错误，第{retry_count}次重试...")
                        import time
                        time.sleep(1)  # 等待1秒后重试
                        continue
                    else:
                        logger.error(f"平仓失败，已重试{max_retries}次: {str(e)}")
                        return position
                elif isinstance(e, ValueError):
                    # 数据错误，不重试
                    logger.error(f"数据错误: {str(e)}")
                    return position
                else:
                    # 其他错误，可重试
                    if retry_count < max_retries:
                        logger.info(f"未知错误，第{retry_count}次重试...")
                        import time
                        time.sleep(0.5)  # 等待0.5秒后重试
                        continue
                    else:
                        logger.error(f"平仓失败，已重试{max_retries}次: {str(e)}")
                        return position

# ==================== 复盘分析模块 ====================

class TradeAnalyzer:
    """交易分析器"""
    
    def __init__(self):
        self.monthly_stats = {}
    
    def analyze_trades(self, trade_log: List[Dict]) -> Dict:
        """分析交易记录"""
        
        if not trade_log:
            return {}
        
        df = pd.DataFrame(trade_log)
        
        # 只分析已平仓的交易
        closed_trades = df[df['status'] == 'closed'].copy()
        
        if len(closed_trades) == 0:
            return {}
        
        # 基础统计
        total_trades = len(closed_trades)
        winning_trades = len(closed_trades[closed_trades['pnl'] > 0])
        losing_trades = len(closed_trades[closed_trades['pnl'] <= 0])
        
        total_pnl = closed_trades['pnl'].sum()
        avg_win = closed_trades[closed_trades['pnl'] > 0]['pnl'].mean() if winning_trades > 0 else 0
        avg_loss = closed_trades[closed_trades['pnl'] <= 0]['pnl'].mean() if losing_trades > 0 else 0
        
        win_rate = winning_trades / total_trades if total_trades > 0 else 0
        profit_factor = abs(closed_trades[closed_trades['pnl'] > 0]['pnl'].sum() /
                            closed_trades[closed_trades['pnl'] <= 0]['pnl'].sum()) if losing_trades > 0 else float('inf')
        
        # 部分成交统计
        filled_trades = len(closed_trades[closed_trades['filled_percentage'] >= 100])
        partial_filled_trades = len(closed_trades[closed_trades['filled_percentage'] < 100])
        avg_filled_percentage = closed_trades['filled_percentage'].mean() if 'filled_percentage' in closed_trades.columns else 100
        
        # 按市场阶段分析
        stage_stats = {}
        for stage in ['趋势市', '震荡市', '转折市']:
            stage_trades = closed_trades[closed_trades['market_stage'] == stage]
            if len(stage_trades) > 0:
                stage_win_rate = len(stage_trades[stage_trades['pnl'] > 0]) / len(stage_trades)
                stage_pnl = stage_trades['pnl'].sum()
                stage_stats[stage] = {
                    '交易次数': len(stage_trades),
                    '胜率': stage_win_rate,
                    '总盈亏': stage_pnl,
                    '平均盈亏': stage_trades['pnl'].mean()
                }
        
        # 按交易角色分析
        role_stats = {}
        for role in ['农场主', '守夜人', '侦察兵']:
            role_trades = closed_trades[closed_trades['trade_role'] == role]
            if len(role_trades) > 0:
                role_win_rate = len(role_trades[role_trades['pnl'] > 0]) / len(role_trades)
                role_pnl = role_trades['pnl'].sum()
                role_stats[role] = {
                    '交易次数': len(role_trades),
                    '胜率': role_win_rate,
                    '总盈亏': role_pnl,
                    '平均盈亏': role_trades['pnl'].mean()
                }
        
        # 最大回撤
        closed_trades = closed_trades.sort_values('timestamp')
        cumulative_pnl = closed_trades['pnl'].cumsum()
        running_max = cumulative_pnl.cummax()
        drawdown = (cumulative_pnl - running_max) / running_max.abs().replace(0, 1)
        max_drawdown = drawdown.min()
        
        return {
            '总交易次数': total_trades,
            '胜率': win_rate,
            '总盈亏': total_pnl,
            '平均每笔盈亏': closed_trades['pnl'].mean(),
            '平均盈利': avg_win,
            '平均亏损': avg_loss,
            '盈亏比': profit_factor,
            '最大回撤': max_drawdown,
            '完全成交次数': filled_trades,
            '部分成交次数': partial_filled_trades,
            '平均成交比例': avg_filled_percentage,
            '按市场阶段统计': stage_stats,
            '按交易角色统计': role_stats,
            '最佳动态系数范围': self._optimize_dynamic_coefficients(closed_trades)
        }
    
    def _optimize_dynamic_coefficients(self, trades_df: pd.DataFrame) -> Dict:
        """优化动态系数"""
        
        if len(trades_df) < 10:
            return {}
        
        # 按动态系数分组统计
        trades_df['coeff_group'] = pd.cut(trades_df['dynamic_coefficient'],
                                          bins=[0, 0.3, 0.5, 0.8, 1.0, 1.2])
        
        coeff_stats = {}
        for group, group_df in trades_df.groupby('coeff_group'):
            if len(group_df) > 3:
                win_rate = len(group_df[group_df['pnl'] > 0]) / len(group_df)
                total_pnl = group_df['pnl'].sum()
                coeff_stats[str(group)] = {
                    '交易次数': len(group_df),
                    '胜率': win_rate,
                    '总盈亏': total_pnl,
                    '平均盈亏比': group_df['pnl'].mean()
                }
        
        return coeff_stats

# ==================== 系统状态监控模块 ====================

class SystemMonitor:
    """系统状态监控器"""
    
    def __init__(self):
        self.metrics = {
            'trade_execution': {
                'total_trades': 0,
                'successful_trades': 0,
                'failed_trades': 0,
                'last_trade_time': None
            },
            'data_acquisition': {
                'total_requests': 0,
                'successful_requests': 0,
                'failed_requests': 0,
                'last_data_time': None
            },
            'risk_management': {
                'total_stop_losses': 0,
                'total_take_profits': 0,
                'max_drawdown': 0,
                'current_drawdown': 0
            },
            'system_health': {
                'uptime': 0,
                'error_count': 0,
                'last_error_time': None
            }
        }
        self.start_time = datetime.now()
        self.alert_thresholds = {
            'failed_trades': 3,  # 连续失败交易数
            'failed_requests': 5,  # 连续失败请求数
            'max_drawdown': 0.2,  # 最大回撤20%
            'error_count': 10  # 错误数
        }
        logger.info("初始化系统状态监控器")
    
    def update_trade_execution(self, status):
        """更新交易执行状态"""
        self.metrics['trade_execution']['total_trades'] += 1
        if status == 'executed':
            self.metrics['trade_execution']['successful_trades'] += 1
        else:
            self.metrics['trade_execution']['failed_trades'] += 1
        self.metrics['trade_execution']['last_trade_time'] = datetime.now()
        self.check_alerts('trade_execution')
    
    def update_data_acquisition(self, status):
        """更新数据获取状态"""
        self.metrics['data_acquisition']['total_requests'] += 1
        if status == 'success':
            self.metrics['data_acquisition']['successful_requests'] += 1
        else:
            self.metrics['data_acquisition']['failed_requests'] += 1
        self.metrics['data_acquisition']['last_data_time'] = datetime.now()
        self.check_alerts('data_acquisition')
    
    def update_risk_management(self, event_type, value=None):
        """更新风险管理状态"""
        if event_type == 'stop_loss':
            self.metrics['risk_management']['total_stop_losses'] += 1
        elif event_type == 'take_profit':
            self.metrics['risk_management']['total_take_profits'] += 1
        elif event_type == 'drawdown':
            if value is not None:
                self.metrics['risk_management']['current_drawdown'] = value
                if value > self.metrics['risk_management']['max_drawdown']:
                    self.metrics['risk_management']['max_drawdown'] = value
        self.check_alerts('risk_management')
    
    def update_system_health(self, event_type, error=None):
        """更新系统健康状态"""
        if event_type == 'error':
            self.metrics['system_health']['error_count'] += 1
            self.metrics['system_health']['last_error_time'] = datetime.now()
        self.metrics['system_health']['uptime'] = (datetime.now() - self.start_time).total_seconds()
        self.check_alerts('system_health')
    
    def check_alerts(self, category):
        """检查告警"""
        if category == 'trade_execution':
            if self.metrics['trade_execution']['failed_trades'] >= self.alert_thresholds['failed_trades']:
                logger.warning(f"告警: 连续失败交易数达到 {self.metrics['trade_execution']['failed_trades']}")
        elif category == 'data_acquisition':
            if self.metrics['data_acquisition']['failed_requests'] >= self.alert_thresholds['failed_requests']:
                logger.warning(f"告警: 连续失败请求数达到 {self.metrics['data_acquisition']['failed_requests']}")
        elif category == 'risk_management':
            if self.metrics['risk_management']['max_drawdown'] >= self.alert_thresholds['max_drawdown']:
                logger.warning(f"告警: 最大回撤达到 {self.metrics['risk_management']['max_drawdown']:.2%}")
        elif category == 'system_health':
            if self.metrics['system_health']['error_count'] >= self.alert_thresholds['error_count']:
                logger.warning(f"告警: 系统错误数达到 {self.metrics['system_health']['error_count']}")
    
    def get_status(self):
        """获取系统状态"""
        return {
            'timestamp': datetime.now(),
            'metrics': self.metrics,
            'uptime': self.metrics['system_health']['uptime']
        }
    
    def reset_metrics(self):
        """重置指标"""
        self.metrics = {
            'trade_execution': {
                'total_trades': 0,
                'successful_trades': 0,
                'failed_trades': 0,
                'last_trade_time': None
            },
            'data_acquisition': {
                'total_requests': 0,
                'successful_requests': 0,
                'failed_requests': 0,
                'last_data_time': None
            },
            'risk_management': {
                'total_stop_losses': 0,
                'total_take_profits': 0,
                'max_drawdown': 0,
                'current_drawdown': 0
            },
            'system_health': {
                'uptime': self.metrics['system_health']['uptime'],
                'error_count': 0,
                'last_error_time': None
            }
        }
        logger.info("重置系统监控指标")

# ==================== 主交易系统类 ====================

class TradingSystem:
    """主交易系统"""

    def __init__(self, total_capital=100000, is_backtest=False, is_simulation=False, enable_auto_signal=False, tq_executor=None):
        self.total_capital = total_capital
        self.is_backtest = is_backtest
        self.is_simulation = is_simulation
        self.enable_auto_signal = enable_auto_signal
        self.tq_executor = tq_executor  # 天勤SDK执行器，用于实盘平仓
        self.diagnoser = MarketStageDiagnoser()
        self.signal_detector = BreakoutPullbackDetector()
        self.position_manager = DynamicPositionManager(total_capital)
        self.executor = TradeExecutor(self.position_manager, is_backtest, is_simulation, tq_executor)
        self.analyzer = TradeAnalyzer()
        self.monitor = SystemMonitor()  # 系统状态监控器
        self.trade_log = []
        # 品种系数
        self.liquidity_coeff = 1.0
        self.trend_coeff = 1.0
        self.volatility_coeff = 1.0
        logger.info(f"初始化交易系统: 总资金={total_capital}, 回测模式={is_backtest}, 模拟模式={is_simulation}, 自动信号生成={enable_auto_signal}")
    
    def execute_strategy(self, symbol: str, df: pd.DataFrame, liquidity_coeff=1.0, trend_coeff=1.0, volatility_coeff=1.0, symbol_risk_config=None):
        """执行策略"""
        
        # 更新品种系数
        self.liquidity_coeff = liquidity_coeff
        self.trend_coeff = trend_coeff
        self.volatility_coeff = volatility_coeff
        
        # 诊断市场阶段
        diagnosis = self.diagnoser.diagnose(df)
        
        logger.info(f"【市场诊断】{symbol} - 阶段: {diagnosis.stage.value}, 角色: {diagnosis.role.value}, 强度: {diagnosis.strength:.1f}/10, 方向: {diagnosis.direction.value}, 置信度: {diagnosis.confidence:.1%}")
        logger.debug(f"【市场诊断详情】{symbol} - 支撑: {diagnosis.key_levels['support']:.2f}, 阻力: {diagnosis.key_levels['resistance']:.2f}, 价格: {diagnosis.key_levels['current_price']:.2f}")
        logger.debug(f"【品种系数】{symbol} - 流动性: {liquidity_coeff:.2f}, 趋势性: {trend_coeff:.2f}, 波动性: {volatility_coeff:.2f}")
        
        # 检测交易信号
        signals = self.signal_detector.detect_signals(df, diagnosis)
        
        # 如果没有检测到信号，且启用了自动信号生成，则生成一个信号
        if not signals:
            if self.enable_auto_signal:
                current_price = df['close'].iloc[-1]
                support = diagnosis.key_levels['support']
                resistance = diagnosis.key_levels['resistance']
                range_width = resistance - support if resistance > support else 1

                # 生成买入信号
                stop_loss = max(support, current_price - range_width * 0.3)

                # 检查是否有用户配置的止损比例
                if symbol_risk_config and symbol_risk_config.get('stop_loss'):
                    stop_loss_percent = symbol_risk_config.get('stop_loss')
                    stop_loss = current_price * (1 - stop_loss_percent / 100)
                    logger.info(f"使用用户配置的止损比例: {stop_loss_percent}%, 止损价格: {stop_loss:.2f}")

                # 检查是否有用户配置的止盈比例
                take_profit = resistance + range_width * 0.5
                if symbol_risk_config and symbol_risk_config.get('take_profit'):
                    # 使用用户配置的止盈比例
                    take_profit_percent = symbol_risk_config.get('take_profit')
                    take_profit = current_price * (1 + take_profit_percent / 100)
                    logger.info(f"使用用户配置的止盈比例: {take_profit_percent}%, 止盈价格: {take_profit:.2f}")

                risk_reward_ratio = (take_profit - current_price) / (current_price - stop_loss) if (current_price - stop_loss) > 0 else 0

                signal = TradingSignal(
                    symbol=symbol,
                    direction='BUY',
                    entry_price=current_price,
                    stop_loss=stop_loss,
                    take_profit=take_profit,
                    risk_reward_ratio=risk_reward_ratio,
                    confidence=0.5,
                    market_stage=diagnosis.stage,
                    signal_type='突破回踩'
                )
                signals.append(signal)
                logger.info(f"【信号检测】{symbol} - 未检测到信号，自动生成买入信号")
            else:
                logger.info(f"【信号检测】{symbol} - 未检测到信号，且未启用自动信号生成，跳过交易")
        else:
            logger.info(f"【信号检测】{symbol} - 检测到 {len(signals)} 个交易信号")
        
        # 处理交易信号
        for i, signal in enumerate(signals, 1):
            signal.symbol = symbol

            # 检查是否有用户配置的止损比例
            if symbol_risk_config and symbol_risk_config.get('stop_loss'):
                stop_loss_percent = symbol_risk_config.get('stop_loss')
                signal.stop_loss = signal.entry_price * (1 - stop_loss_percent / 100)
                logger.info(f"使用用户配置的止损比例: {stop_loss_percent}%, 止损价格: {signal.stop_loss:.2f}")

            # 检查是否有用户配置的止盈比例
            if symbol_risk_config and symbol_risk_config.get('take_profit'):
                # 使用用户配置的止盈比例
                take_profit_percent = symbol_risk_config.get('take_profit')
                take_profit = signal.entry_price * (1 + take_profit_percent / 100)
                signal.take_profit = take_profit
                logger.info(f"使用用户配置的止盈比例: {take_profit_percent}%, 止盈价格: {take_profit:.2f}")

            # 计算仓位，应用品种系数
            position_sizing = self.position_manager.calculate_position(signal, diagnosis)
            # 根据流动性系数调整仓位大小
            adjusted_position = position_sizing.position_size * liquidity_coeff
            # 根据波动性系数调整止损（仅当用户未配置止损时才调整）
            if not (symbol_risk_config and symbol_risk_config.get('stop_loss')):
                signal.stop_loss = signal.stop_loss * (1 + (1 - volatility_coeff) * 0.1)
            
            print(f"\n信号 {i}: {signal.direction:4} | {signal.signal_type}")
            print(f"  入场: {signal.entry_price:10.2f} | 止损: {signal.stop_loss:10.2f} | 止盈: {signal.take_profit:10.2f}")
            print(f"  盈亏比: {signal.risk_reward_ratio:4.1f} | 信号置信度: {signal.confidence:5.1%}")
            print(f"  动态系数: {position_sizing.dynamic_coefficient:5.2f} | 建议仓位: {adjusted_position:3.0f} 手")
            print(f"  风险金额: {position_sizing.risk_amount:8.2f} | 风险比例: {position_sizing.risk_percentage:5.2%}")
            
            # 模拟执行
            result = self.executor.execute_trade(signal, diagnosis)
            if result["status"] == "executed":
                # 更新持仓大小为调整后的仓位
                result["trade_record"]["position_size"] = adjusted_position
                print(f"  交易已执行")
                # 更新系统监控指标
                self.monitor.update_trade_execution('executed')
            else:
                print(f"  交易被拒绝: {result['reason']}")
                # 更新系统监控指标
                self.monitor.update_trade_execution('failed')
        
        print(f"{'='*60}\n")
        return signals
    
    def execute_backtest(self, symbol: str, df: pd.DataFrame, min_data_length: int = 100, verbose: bool = False):
        """执行回测：逐根K线执行策略"""
        
        if len(df) < min_data_length:
            logger.warning(f"[回测] {symbol} 数据长度不足（需要至少 {min_data_length} 根K线），当前长度: {len(df)}")
            return
        
        logger.info(f"【回测开始】{symbol} - 总K线数: {len(df)}, 开始时间: {df.index[0]}, 结束时间: {df.index[-1]}")
        
        # 从第 min_data_length 根K线开始逐根执行
        trade_count = 0
        total_k_lines = len(df) - min_data_length + 1
        
        # 执行回测
        for i in range(min_data_length, len(df) + 1):
            # 记录回测进度
            if i % 100 == 0 or i == len(df):
                progress = ((i - min_data_length + 1) / total_k_lines) * 100
                logger.info(f"【回测进度】{symbol} - {progress:.1f}% ({i - min_data_length + 1}/{total_k_lines})")
            
            # 获取当前K线数据
            current_df = df.iloc[:i]
            current_time = current_df.index[-1]
            current_price = current_df['close'].iloc[-1]
            current_date = current_time.date()
            
            # 惰性计算：只在需要时计算当前K线的诊断结果和信号
            diagnosis = self.diagnoser.diagnose(current_df)
            signals = self.signal_detector.detect_signals(current_df, diagnosis)
            
            # 执行交易
            for signal in signals:
                signal.symbol = symbol
                
                # 模拟执行（使用当前K线的收盘价作为入场价）
                result = self.executor.execute_trade(signal, diagnosis)
                if result["status"] == "executed":
                    # 在回测中更新入场日期为当前K线的日期
                    trade_record = result['trade_record']
                    trade_record['entry_date'] = current_date
                    self.executor.trade_entry_dates[symbol] = current_date
                    trade_count += 1
                    
                    # 记录部分成交情况
                    actual_position = trade_record.get("actual_position_size", trade_record.get("target_position_size"))
                    target_position = trade_record.get("target_position_size")
                    filled_percentage = trade_record.get("filled_percentage", 100)
                    
                    if verbose:
                        if filled_percentage < 100:
                            logger.debug(f"[{current_time}] 【回测交易】{symbol} - {signal.direction} {signal.signal_type} @ {current_price:.2f} | 目标仓位: {target_position:.2f}手, 实际成交: {actual_position:.2f}手 ({filled_percentage:.1f}%)")
                        else:
                            logger.debug(f"[{current_time}] 【回测交易】{symbol} - {signal.direction} {signal.signal_type} @ {current_price:.2f} | 仓位: {actual_position:.2f}手")
            
            # 监控持仓并平仓
            # 在回测中，传入K线日期而不是系统时间
            closed_trades = self.executor.monitor_and_close(current_price, symbol, current_date)
            for trade in closed_trades:
                if verbose:
                    logger.debug(f"[{current_time}] 【回测平仓】{symbol} - {trade['direction']} @ {trade['exit_price']:.2f} | 盈亏: ¥{trade['pnl']:.2f} | 原因: {trade['exit_reason']}")
        
        # 回测结束
        total_trades = len(self.executor.trade_log)
        logger.info(f"【回测完成】{symbol} - 总交易次数: {total_trades}")
    
    def monthly_review(self):
        """月度复盘"""
        
        print("=== 月度交易复盘 ===")
        
        # 分析交易记录
        analysis = self.analyzer.analyze_trades(self.executor.trade_log)
        
        if not analysis:
            print("暂无交易记录可供分析")
            return
        
        print(f"总交易次数: {analysis['总交易次数']}")
        print(f"胜率: {analysis['胜率']:.2%}")
        print(f"总盈亏: ¥{analysis['总盈亏']:.2f}")
        print(f"平均每笔盈亏: ¥{analysis['平均每笔盈亏']:.2f}")
        print(f"盈亏比: {analysis['盈亏比']:.2f}")
        print(f"最大回撤: {analysis['最大回撤']:.2%}")
        
        # 更新风险监控指标
        if '最大回撤' in analysis:
            self.monitor.update_risk_management('drawdown', analysis['最大回撤'])
        
        print("\n=== 按市场阶段统计 ===")
        for stage, stats in analysis['按市场阶段统计'].items():
            print(f"{stage}:")
            print(f"  交易次数: {stats['交易次数']}")
            print(f"  胜率: {stats['胜率']:.2%}")
            print(f"  总盈亏: ¥{stats['总盈亏']:.2f}")
        
        print("\n=== 按交易角色统计 ===")
        for role, stats in analysis['按交易角色统计'].items():
            print(f"{role}:")
            print(f"  交易次数: {stats['交易次数']}")
            print(f"  胜率: {stats['胜率']:.2%}")
            print(f"  总盈亏: ¥{stats['总盈亏']:.2f}")
    
    def get_system_status(self):
        """获取系统状态"""
        # 先同步状态
        self.executor.sync_status()
        
        status = self.monitor.get_status()
        print("=== 系统状态 ===")
        print(f"系统运行时间: {status['uptime']/3600:.1f} 小时")
        print(f"交易执行: 总交易 {status['metrics']['trade_execution']['total_trades']}, 成功 {status['metrics']['trade_execution']['successful_trades']}, 失败 {status['metrics']['trade_execution']['failed_trades']}")
        print(f"数据获取: 总请求 {status['metrics']['data_acquisition']['total_requests']}, 成功 {status['metrics']['data_acquisition']['successful_requests']}, 失败 {status['metrics']['data_acquisition']['failed_requests']}")
        print(f"风险管理: 止损 {status['metrics']['risk_management']['total_stop_losses']}, 止盈 {status['metrics']['risk_management']['total_take_profits']}, 最大回撤 {status['metrics']['risk_management']['max_drawdown']:.2%}")
        print(f"系统健康: 错误数 {status['metrics']['system_health']['error_count']}")
        
        # 添加交易状态信息
        trade_log = self.executor.get_trade_status()
        open_trades_count = len([t for t in trade_log if t['status'] == 'open'])
        closed_trades_count = len([t for t in trade_log if t['status'] == 'closed'])
        print(f"交易状态: 开仓 {open_trades_count}, 平仓 {closed_trades_count}")
        
        return status
    
    def get_trade_status(self, trade_id=None):
        """获取交易状态
        
        Args:
            trade_id: 交易ID，如果为None则返回所有交易状态
        
        Returns:
            交易状态或交易状态列表
        """
        return self.executor.get_trade_status(trade_id)
    
    def reset_system_monitor(self):
        """重置系统监控指标"""
        self.monitor.reset_metrics()
        print("系统监控指标已重置")

# ==================== 中国市场特性处理 ====================

class ChinaMarketUtils:
    """中国市场工具类
    
    处理中国金融市场的特性，包括交易时间、涨跌幅限制等
    """
    
    @staticmethod
    def is_trading_time(time_obj, instrument_type='stock'):
        """判断是否为交易时间
        
        Args:
            time_obj: datetime对象
            instrument_type: 品种类型 ('stock' 或 'futures')
            
        Returns:
            bool: 是否为交易时间
        """
        # 检查是否为交易日
        if ChinaMarketUtils.is_holiday(time_obj.date()):
            return False
        
        hour = time_obj.hour
        minute = time_obj.minute
        
        # 股票交易时间
        if instrument_type == 'stock':
            # 上午交易时间：9:30-11:30
            if 9 <= hour < 11:
                if hour == 9 and minute < 30:
                    return False
                return True
            elif hour == 11:
                if minute < 30:
                    return True
                return False
            # 下午交易时间：13:00-15:00
            elif 13 <= hour < 15:
                return True
        
        # 期货交易时间（包括夜盘）
        elif instrument_type == 'futures':
            # 日盘交易时间
            if 9 <= hour < 10:
                return True
            elif hour == 10:
                if minute < 15:
                    return True
                elif minute >= 30:
                    return True
            elif 10 <= hour < 11:
                return True
            elif hour == 11:
                if minute < 30:
                    return True
                return False
            elif 13 <= hour < 15:
                return True
            # 夜盘交易时间（21:00-次日02:30，不同品种时间可能不同，这里简化处理）
            elif 21 <= hour < 24:
                return True
            elif 0 <= hour < 3:
                return True
        
        return False
    
    @staticmethod
    def get_price_limit(symbol, current_price):
        """获取涨跌幅限制
        
        Args:
            symbol: 交易品种代码
            current_price: 当前价格
            
        Returns:
            tuple: (涨停价, 跌停价)
        """
        # 股票涨跌幅限制
        if len(symbol) == 6 and symbol.isdigit():
            # 科创板股票（688开头）和创业板股票（300开头）
            if symbol.startswith('688') or symbol.startswith('300'):
                return current_price * 1.2, current_price * 0.8
            # 其他A股
            return current_price * 1.1, current_price * 0.9
        # 期货品种（这里简化处理，实际应该根据具体品种设置）
        elif len(symbol) <= 6:
            # 大多数期货品种涨跌停板为±4% - ±6%
            return current_price * 1.05, current_price * 0.95
        
        # 默认值
        return current_price * 1.1, current_price * 0.9
    
    @staticmethod
    def is_price_valid(symbol, price):
        """检查价格是否有效（在涨跌停板范围内）
        
        Args:
            symbol: 交易品种代码
            price: 价格
            
        Returns:
            bool: 价格是否有效
        """
        # 这里需要获取前收盘价来计算涨跌停板
        # 简化处理，假设当前价格为前收盘价
        upper_limit, lower_limit = ChinaMarketUtils.get_price_limit(symbol, price)
        return lower_limit <= price <= upper_limit
    
    @staticmethod
    def get_holidays(year=None):
        """获取中国市场节假日列表
        
        Args:
            year: 年份，默认为当前年份
            
        Returns:
            list: 节假日日期列表（datetime.date对象）
        """
        import datetime
        if year is None:
            year = datetime.datetime.now().year
        
        # 这里添加2026年的节假日，实际应用中应该从外部数据源获取
        # 注意：具体节假日日期可能会有调整，以官方公告为准
        holidays = []
        
        # 元旦
        holidays.append(datetime.date(year, 1, 1))
        
        # 春节
        if year == 2026:
            holidays.extend([
                datetime.date(2026, 2, 10),  # 正月初一
                datetime.date(2026, 2, 11),  # 正月初二
                datetime.date(2026, 2, 12),  # 正月初三
                datetime.date(2026, 2, 13),  # 正月初四
                datetime.date(2026, 2, 14),  # 正月初五
                datetime.date(2026, 2, 15),  # 正月初六
            ])
        elif year == 2025:
            holidays.extend([
                datetime.date(2025, 1, 29),  # 正月初一
                datetime.date(2025, 1, 30),  # 正月初二
                datetime.date(2025, 1, 31),  # 正月初三
                datetime.date(2025, 2, 1),   # 正月初四
                datetime.date(2025, 2, 2),   # 正月初五
                datetime.date(2025, 2, 3),   # 正月初六
            ])
        
        # 清明节
        if year == 2026:
            holidays.extend([
                datetime.date(2026, 4, 4),  # 清明节
                datetime.date(2026, 4, 5),  # 清明节
                datetime.date(2026, 4, 6),  # 清明节
            ])
        elif year == 2025:
            holidays.extend([
                datetime.date(2025, 4, 4),  # 清明节
                datetime.date(2025, 4, 5),  # 清明节
                datetime.date(2025, 4, 6),  # 清明节
            ])
        
        # 劳动节
        if year == 2026:
            holidays.extend([
                datetime.date(2026, 5, 1),  # 劳动节
                datetime.date(2026, 5, 2),  # 劳动节
                datetime.date(2026, 5, 3),  # 劳动节
                datetime.date(2026, 5, 4),  # 劳动节
                datetime.date(2026, 5, 5),  # 劳动节
            ])
        elif year == 2025:
            holidays.extend([
                datetime.date(2025, 5, 1),  # 劳动节
                datetime.date(2025, 5, 2),  # 劳动节
                datetime.date(2025, 5, 3),  # 劳动节
                datetime.date(2025, 5, 4),  # 劳动节
                datetime.date(2025, 5, 5),  # 劳动节
            ])
        
        # 端午节
        if year == 2026:
            holidays.extend([
                datetime.date(2026, 6, 14),  # 端午节
                datetime.date(2026, 6, 15),  # 端午节
                datetime.date(2026, 6, 16),  # 端午节
            ])
        elif year == 2025:
            holidays.extend([
                datetime.date(2025, 6, 1),   # 端午节
                datetime.date(2025, 6, 2),   # 端午节
                datetime.date(2025, 6, 3),   # 端午节
            ])
        
        # 中秋节
        if year == 2026:
            holidays.extend([
                datetime.date(2026, 9, 20),  # 中秋节
                datetime.date(2026, 9, 21),  # 中秋节
                datetime.date(2026, 9, 22),  # 中秋节
            ])
        elif year == 2025:
            holidays.extend([
                datetime.date(2025, 9, 13),  # 中秋节
                datetime.date(2025, 9, 14),  # 中秋节
                datetime.date(2025, 9, 15),  # 中秋节
            ])
        
        # 国庆节
        if year == 2026:
            holidays.extend([
                datetime.date(2026, 10, 1),  # 国庆节
                datetime.date(2026, 10, 2),  # 国庆节
                datetime.date(2026, 10, 3),  # 国庆节
                datetime.date(2026, 10, 4),  # 国庆节
                datetime.date(2026, 10, 5),  # 国庆节
                datetime.date(2026, 10, 6),  # 国庆节
                datetime.date(2026, 10, 7),  # 国庆节
            ])
        elif year == 2025:
            holidays.extend([
                datetime.date(2025, 10, 1),  # 国庆节
                datetime.date(2025, 10, 2),  # 国庆节
                datetime.date(2025, 10, 3),  # 国庆节
                datetime.date(2025, 10, 4),  # 国庆节
                datetime.date(2025, 10, 5),  # 国庆节
                datetime.date(2025, 10, 6),  # 国庆节
                datetime.date(2025, 10, 7),  # 国庆节
            ])
        
        return holidays
    
    @staticmethod
    def is_holiday(date):
        """检查给定日期是否为节假日
        
        Args:
            date: datetime.date对象
            
        Returns:
            bool: 是否为节假日
        """
        # 检查是否为周末
        if date.weekday() >= 5:
            return True
        
        # 检查是否为法定节假日
        holidays = ChinaMarketUtils.get_holidays(date.year)
        return date in holidays
    
    @staticmethod
    def is_limit_up(symbol, current_price, previous_close):
        """检查是否涨停
        
        Args:
            symbol: 交易品种代码
            current_price: 当前价格
            previous_close: 前收盘价
            
        Returns:
            bool: 是否涨停
        """
        upper_limit, _ = ChinaMarketUtils.get_price_limit(symbol, previous_close)
        return current_price >= upper_limit
    
    @staticmethod
    def is_limit_down(symbol, current_price, previous_close):
        """检查是否跌停
        
        Args:
            symbol: 交易品种代码
            current_price: 当前价格
            previous_close: 前收盘价
            
        Returns:
            bool: 是否跌停
        """
        _, lower_limit = ChinaMarketUtils.get_price_limit(symbol, previous_close)
        return current_price <= lower_limit
    
    @staticmethod
    def is_suspended(symbol, current_price, previous_close):
        """检查是否停牌
        
        Args:
            symbol: 交易品种代码
            current_price: 当前价格
            previous_close: 前收盘价
            
        Returns:
            bool: 是否停牌
        """
        # 简化处理：如果当前价格与前收盘价相同，且成交量为0，认为是停牌
        # 实际应用中应该从API获取停牌信息
        return current_price == previous_close
    
    @staticmethod
    def get_special_strategy(symbol, current_price, previous_close, volume):
        """获取特殊策略建议
        
        Args:
            symbol: 交易品种代码
            current_price: 当前价格
            previous_close: 前收盘价
            volume: 当前成交量
            
        Returns:
            dict: 特殊策略建议
        """
        strategy = {
            'is_limit_up': ChinaMarketUtils.is_limit_up(symbol, current_price, previous_close),
            'is_limit_down': ChinaMarketUtils.is_limit_down(symbol, current_price, previous_close),
            'is_suspended': ChinaMarketUtils.is_suspended(symbol, current_price, previous_close),
            'suggestion': 'normal'  # normal, avoid, watch
        }
        
        # 涨停板策略建议
        if strategy['is_limit_up']:
            # 涨停板：如果是首次涨停且成交量放大，建议关注
            if volume > 0:
                strategy['suggestion'] = 'watch'
            else:
                strategy['suggestion'] = 'avoid'
        
        # 跌停板策略建议
        elif strategy['is_limit_down']:
            # 跌停板：建议避免
            strategy['suggestion'] = 'avoid'
        
        # 停牌策略建议
        elif strategy['is_suspended']:
            # 停牌：建议避免
            strategy['suggestion'] = 'avoid'
        
        return strategy

# ==================== 工具函数 ====================

def format_stock_symbol(symbol: str) -> str:
    """格式化股票代码，添加交易所后缀
    
    Args:
        symbol: 股票代码，如'600000'或'000001'
    
    Returns:
        格式化后的股票代码，如'600000.SH'或'000001.SZ'
    """
    if not symbol:
        return symbol
    
    # 如果已经包含交易所后缀，直接返回
    if '.' in symbol:
        return symbol
    
    # 根据股票代码长度和前缀判断交易所
    if len(symbol) == 6 and symbol.isdigit():
        # 6开头的股票是上海交易所
        if symbol.startswith('6'):
            return f"{symbol}.SH"
        # 0或3开头的股票是深圳交易所
        elif symbol.startswith(('0', '3')):
            return f"{symbol}.SZ"
        # 8开头的股票是北交所
        elif symbol.startswith('8'):
            return f"{symbol}.BJ"
    
    # 其他情况保持不变
    return symbol

def map_trade_direction(direction: str) -> int:
    """映射交易方向到xtquant常量
    
    Args:
        direction: 交易方向，'BUY'或'SELL'
    
    Returns:
        xtquant常量，对应买入或卖出
    """
    # 尝试导入xtquant常量
    try:
        from xtquant import xtconstant
        if direction == 'BUY':
            return xtconstant.STOCK_BUY
        elif direction == 'SELL':
            return xtconstant.STOCK_SELL
    except ImportError:
        # 如果xtquant未安装，返回默认值
        pass
    
    # 默认返回值
    return 1 if direction == 'BUY' else 2

# ==================== 数据适配器基类 ====================

class DataAdapter:
    """数据适配器基类"""
    
    def fetch_klines(self, symbol: str, duration: int, count: int = 200) -> pd.DataFrame:
        """获取 K 线数据"""
        raise NotImplementedError
    
    def get_current_price(self, symbol: str) -> float:
        """获取当前价格"""
        raise NotImplementedError

# ==================== TQSDK 集成模块 ====================

class TQSDKDataAdapter(DataAdapter):
    """TQSDK 数据适配器"""
    
    def __init__(self, api=None):
        self.api = api
    
    def fetch_klines(self, symbol: str, duration: int, count: int = 200) -> pd.DataFrame:
        """从 TQSDK 获取 K 线数据"""
        try:
            if not self.api:
                print("[WARN] TQSDK API 未初始化")
                return None
            
            # 获取 K 线数据
            klines = self.api.get_kline_serial(symbol, duration, count)
            
            # 转换为 DataFrame
            df = pd.DataFrame({
                'datetime': pd.to_datetime(klines['datetime'].values / 1e9, unit='s'),
                'open': klines['open'].values,
                'high': klines['high'].values,
                'low': klines['low'].values,
                'close': klines['close'].values,
                'volume': klines['volume'].values,
            })
            
            # 重命名列为小写
            df.columns = ['datetime', 'open', 'high', 'low', 'close', 'volume']
            df.set_index('datetime', inplace=True)
            
            print(f"[OK] 获取 {len(df)} 根 K 线数据: {symbol}")
            return df
        
        except Exception as e:
            print(f"[ERROR] 获取 K 线数据失败: {e}")
            return None
    
    def get_current_price(self, symbol: str) -> float:
        """获取当前价格"""
        try:
            if not self.api:
                return None
            
            quote = self.api.get_quote(symbol)
            return quote.last_price
        
        except Exception as e:
            print(f"[ERROR] 获取当前价格失败: {e}")
            return None

# ==================== AKShare 股票数据适配器 ====================

class AKShareDataAdapter(DataAdapter):
    """AKShare 股票数据适配器"""
    
    def __init__(self):
        try:
            import akshare as ak
            self.ak = ak
            self.ak_initialized = True
            print("[OK] AKShare 初始化成功")
        except ImportError:
            self.ak = None
            self.ak_initialized = False
            print("[ERROR] AKShare 导入失败")
    
    def fetch_klines(self, symbol: str, duration: int, count: int = 200) -> pd.DataFrame:
        """从 AKShare 获取股票 K 线数据"""
        max_retries = 3
        retry_count = 0
        
        while retry_count < max_retries:
            try:
                if not self.ak_initialized:
                    logger.warning("AKShare 未初始化")
                    return None
                
                # 转换时间周期
                if duration == 60:  # 1分钟
                    period = "1"
                elif duration == 300:  # 5分钟
                    period = "5"
                elif duration == 900:  # 15分钟
                    period = "15"
                elif duration == 1800:  # 30分钟
                    period = "30"
                elif duration == 3600:  # 1小时
                    period = "60"
                elif duration == 86400:  # 1天
                    period = "1"
                else:
                    period = "15"  # 默认15分钟
                
                # 获取 K 线数据
                if duration >= 86400:
                    # 日线数据
                    df = self.ak.stock_zh_a_hist(
                        symbol=symbol,
                        period="daily",
                        start_date=(datetime.now() - timedelta(days=count*2)).strftime("%Y%m%d"),
                        end_date=datetime.now().strftime("%Y%m%d"),
                        adjust="qfq"
                    )
                else:
                    # 分钟线数据
                    df = self.ak.stock_zh_a_minute(
                        symbol=symbol,
                        period=period
                    )
                
                # 转换为标准格式
                df = df.rename(columns={
                    '日期': 'datetime',
                    '开盘': 'open',
                    '最高': 'high',
                    '最低': 'low',
                    '收盘': 'close',
                    '成交量': 'volume'
                })
                
                # 数据完整性检查
                required_columns = ['datetime', 'open', 'high', 'low', 'close', 'volume']
                for col in required_columns:
                    if col not in df.columns:
                        logger.error(f"数据缺少必要列: {col}")
                        return None
                
                # 处理日期格式
                df['datetime'] = pd.to_datetime(df['datetime'])
                df.set_index('datetime', inplace=True)
                
                # 按时间排序
                df = df.sort_index()
                
                # 异常数据过滤
                # 1. 检查价格数据是否合理（非负数，非零）
                price_columns = ['open', 'high', 'low', 'close']
                for col in price_columns:
                    # 过滤负数和零值
                    df = df[df[col] > 0]
                    # 过滤异常值（使用3σ法则）
                    mean = df[col].mean()
                    std = df[col].std()
                    if std > 0:
                        df = df[(df[col] >= mean - 3 * std) & (df[col] <= mean + 3 * std)]
                
                # 2. 检查成交量是否合理（非负数）
                df = df[df['volume'] >= 0]
                
                # 3. 检查数据连续性
                if len(df) > 1:
                    time_diff = df.index.diff().dropna()
                    expected_diff = pd.Timedelta(seconds=duration)
                    # 允许一定的时间误差（±10%）
                    min_diff = expected_diff * 0.9
                    max_diff = expected_diff * 1.1
                    # 过滤时间间隔异常的数据
                    valid_indices = time_diff.between(min_diff, max_diff)
                    # 确保至少保留一条数据
                    if valid_indices.sum() > 0:
                        df = df.iloc[1:][valid_indices]
                
                # 4. 处理缺失值
                df = df.dropna()
                
                # 取最近的 count 条数据
                df = df.tail(count)
                
                # 检查数据量是否足够
                if len(df) < count * 0.8:  # 至少要有80%的数据
                    logger.warning(f"数据量不足: {len(df)} 条，期望: {count} 条")
                
                logger.info(f"获取 {len(df)} 根 K 线数据: {symbol}")
                return df
            
            except Exception as e:
                retry_count += 1
                error_msg = f"获取 K 线数据失败: {e}"
                logger.error(error_msg)
                
                # 分级错误处理
                if isinstance(e, (ConnectionError, TimeoutError, OSError)):
                    # 网络或系统错误，可重试
                    if retry_count < max_retries:
                        logger.info(f"网络错误，第{retry_count}次重试...")
                        import time
                        time.sleep(1)  # 等待1秒后重试
                        continue
                    else:
                        logger.error(f"获取数据失败，已重试{max_retries}次: {str(e)}")
                        return None
                else:
                    # 其他错误，不重试
                    logger.error(f"数据获取错误: {str(e)}")
                    return None
    
    def get_current_price(self, symbol: str) -> float:
        """获取当前价格"""
        max_retries = 3
        retry_count = 0
        
        while retry_count < max_retries:
            try:
                if not self.ak_initialized:
                    logger.warning("AKShare 未初始化")
                    return None
                
                # 获取实时行情
                df = self.ak.stock_zh_a_spot_em()
                
                # 数据完整性检查
                if '代码' not in df.columns or '最新价' not in df.columns:
                    logger.error("实时行情数据缺少必要列")
                    return None
                
                # 查找指定股票
                stock_data = df[df['代码'] == symbol]
                if stock_data.empty:
                    logger.warning(f"未找到股票数据: {symbol}")
                    return None
                
                # 获取最新价
                current_price = stock_data['最新价'].iloc[0]
                
                # 价格合理性检查
                if pd.isna(current_price) or current_price <= 0:
                    logger.warning(f"价格数据异常: {current_price}")
                    return None
                
                # 检查价格是否在合理范围内（使用3σ法则）
                all_prices = df['最新价'].dropna()
                if len(all_prices) > 10:
                    mean_price = all_prices.mean()
                    std_price = all_prices.std()
                    if std_price > 0:
                        if current_price < mean_price - 3 * std_price or current_price > mean_price + 3 * std_price:
                            logger.warning(f"价格异常偏离: {current_price}, 均值: {mean_price}, 标准差: {std_price}")
                
                logger.info(f"获取当前价格: {symbol} = {current_price}")
                return current_price
            
            except Exception as e:
                retry_count += 1
                error_msg = f"获取当前价格失败: {e}"
                logger.error(error_msg)
                
                # 分级错误处理
                if isinstance(e, (ConnectionError, TimeoutError, OSError)):
                    # 网络或系统错误，可重试
                    if retry_count < max_retries:
                        logger.info(f"网络错误，第{retry_count}次重试...")
                        import time
                        time.sleep(1)  # 等待1秒后重试
                        continue
                    else:
                        logger.error(f"获取价格失败，已重试{max_retries}次: {str(e)}")
                        return None
                else:
                    # 其他错误，不重试
                    logger.error(f"价格获取错误: {str(e)}")
                    return None

# ==================== TQSDK 交易系统 ====================

class TQSDKTradingSystem(TradingSystem):
    """TQSDK 交易系统"""
    
    def __init__(self, api=None, total_capital=100000):
        super().__init__(total_capital)
        self.data_adapter = TQSDKDataAdapter(api)
        self.api = api
    
    def run_strategy(self, symbols: List[str], duration: int = 900, count: int = 200):
        """运行策略"""
        
        print("=" * 60)
        print("交易体系实战手册 - TQSDK 版本")
        print("核心理念: 稳字当头，盈亏比优先，动态适应")
        print("=" * 60)
        
        for symbol in symbols:
            print(f"\n{'='*60}")
            print(f"分析标的: {symbol}")
            print(f"{'='*60}")
            
            # 获取数据
            df = self.data_adapter.fetch_klines(symbol, duration, count)
            
            if df is None or len(df) < 60:
                print(f"[WARN] 数据不足，跳过 {symbol}")
                continue
            
            # 执行策略
            self.execute_strategy(symbol, df)
    
    def monitor_positions(self, symbols: List[str]):
        """监控持仓"""
        
        print("\n=== 持仓监控 ===")
        
        for symbol in symbols:
            current_price = self.data_adapter.get_current_price(symbol)
            
            if current_price is None:
                continue
            
            # 检查止损止盈
            closed_trades = self.executor.monitor_and_close(current_price, symbol)
            
            for trade in closed_trades:
                print(f"\n{symbol} 平仓:")
                print(f"  入场价: {trade['entry_price']:.2f}")
                print(f"  出场价: {trade['exit_price']:.2f}")
                print(f"  盈亏: ¥{trade['pnl']:.2f}")
                print(f"  原因: {trade['exit_reason']}")

# ==================== 股票交易系统 ====================

class StockTradingSystem(TradingSystem):
    """股票交易系统"""
    
    def __init__(self, total_capital=100000, is_backtest=False, is_simulation=False, enable_auto_signal=False):
        super().__init__(total_capital, is_backtest, is_simulation, enable_auto_signal)
        self.data_adapter = AKShareDataAdapter()
    
    def run_strategy(self, symbols: List[str], duration: int = 900, count: int = 200):
        """运行策略"""
        
        print("=" * 60)
        print("交易体系实战手册 - 股票版本")
        print("核心理念: 稳字当头，盈亏比优先，动态适应")
        print("=" * 60)
        
        for symbol in symbols:
            print(f"\n{'='*60}")
            print(f"分析标的: {symbol}")
            print(f"{'='*60}")
            
            # 获取数据
            df = self.data_adapter.fetch_klines(symbol, duration, count)
            
            if df is None or len(df) < 60:
                print(f"[WARN] 数据不足，跳过 {symbol}")
                continue
            
            # 执行策略
            self.execute_strategy(symbol, df)
    
    def monitor_positions(self, symbols: List[str]):
        """监控持仓"""
        
        print("\n=== 持仓监控 ===")
        
        for symbol in symbols:
            current_price = self.data_adapter.get_current_price(symbol)
            
            if current_price is None:
                continue
            
            # 检查止损止盈
            closed_trades = self.executor.monitor_and_close(current_price, symbol)
            
            for trade in closed_trades:
                print(f"\n{symbol} 平仓:")
                print(f"  入场价: {trade['entry_price']:.2f}")
                print(f"  出场价: {trade['exit_price']:.2f}")
                print(f"  盈亏: ¥{trade['pnl']:.2f}")
                print(f"  原因: {trade['exit_reason']}")
    
    def execute_strategy(self, symbol: str, df: pd.DataFrame):
        """执行策略（股票版本）"""
        
        # 诊断市场阶段
        diagnosis = self.diagnoser.diagnose(df)
        
        print(f"\n{'='*60}")
        print(f"【市场诊断】{symbol}")
        print(f"{'='*60}")
        print(f"阶段: {diagnosis.stage.value:8} | 角色: {diagnosis.role.value:6} | 强度: {diagnosis.strength:4.1f}/10")
        print(f"方向: {diagnosis.direction.value:8} | 置信度: {diagnosis.confidence:6.1%}")
        print(f"支撑: {diagnosis.key_levels['support']:10.2f} | 阻力: {diagnosis.key_levels['resistance']:10.2f} | 价格: {diagnosis.key_levels['current_price']:10.2f}")
        
        # 检测交易信号
        signals = self.signal_detector.detect_signals(df, diagnosis)
        
        if not signals:
            print("暂无交易信号")
            print(f"{'='*60}\n")
            return
        
        print(f"\n【检测到 {len(signals)} 个交易信号】")
        
        # 执行交易
        for i, signal in enumerate(signals, 1):
            signal.symbol = symbol
            
            # 计算仓位（股票按股数计算）
            position_sizing = self.position_manager.calculate_position(signal, diagnosis)
            
            # 股票仓位转换为股数（取整）
            stock_position = int(position_sizing.position_size)
            
            print(f"\n信号 {i}: {signal.direction:4} | {signal.signal_type}")
            print(f"  入场: {signal.entry_price:10.2f} | 止损: {signal.stop_loss:10.2f} | 止盈: {signal.take_profit:10.2f}")
            print(f"  盈亏比: {signal.risk_reward_ratio:4.1f} | 信号置信度: {signal.confidence:5.1%}")
            print(f"  动态系数: {position_sizing.dynamic_coefficient:5.2f} | 建议仓位: {stock_position:3} 股")
            print(f"  风险金额: {position_sizing.risk_amount:8.2f} | 风险比例: {position_sizing.risk_percentage:5.2%}")
            
            # 模拟执行
            result = self.executor.execute_trade(signal, diagnosis)
            if result["status"] == "executed":
                # 更新持仓为股数（使用实际成交仓位）
                actual_position = result["trade_record"].get("actual_position_size", stock_position)
                print(f"  ✅ 交易已执行 | 实际成交: {actual_position} 股")
            else:
                print(f"  交易被拒绝: {result['reason']}")
        
        print(f"{'='*60}\n")

# ==================== 使用示例 ====================

def main():
    """主函数示例"""
    
    # 初始化交易系统（不使用 TQSDK）
    system = TradingSystem(total_capital=150000)
    
    print("=" * 60)
    print("交易体系实战手册 - Python 实现")
    print("核心理念: 稳字当头，盈亏比优先，动态适应")
    print("=" * 60)
    
    # 生成模拟数据
    print("\n生成模拟数据...")
    dates = pd.date_range(start='2025-01-08', end='2025-02-08', freq='15min')
    np.random.seed(42)
    
    trend = np.linspace(3500, 3600, len(dates))
    noise = np.random.normal(0, 20, len(dates))
    cycles = 50 * np.sin(np.linspace(0, 4*np.pi, len(dates)))
    
    close = trend + noise + cycles
    high = close + np.abs(np.random.normal(10, 5, len(dates)))
    low = close - np.abs(np.random.normal(10, 5, len(dates)))
    open_price = low + (high - low) * np.random.random(len(dates))
    volume = np.random.randint(1000, 10000, len(dates))
    
    df = pd.DataFrame({
        'open': open_price,
        'high': high,
        'low': low,
        'close': close,
        'volume': volume
    }, index=dates)
    
    # 执行策略
    print("\n执行策略...")
    system.execute_strategy("SHFE.rb2501", df)
    
    # 月度复盘
    print("\n月度复盘...")
    
    # 添加模拟交易记录
    mock_trades = [
        {
            "timestamp": datetime.now() - timedelta(days=30),
            "symbol": "SHFE.rb2501",
            "direction": "BUY",
            "entry_price": 3550,
            "stop_loss": 3520,
            "take_profit": 3610,
            "target_position_size": 10,
            "actual_position_size": 10,
            "filled_percentage": 100,
            "risk_amount": 300,
            "risk_percentage": 0.002,
            "dynamic_coefficient": 1.1,
            "market_stage": "趋势市",
            "trade_role": "农场主",
            "signal_confidence": 0.75,
            "status": "closed",
            "exit_price": 3610,
            "exit_time": datetime.now() - timedelta(days=25),
            "pnl": 600,
            "exit_reason": "take_profit"
        },
        {
            "timestamp": datetime.now() - timedelta(days=20),
            "symbol": "SHFE.rb2501",
            "direction": "SELL",
            "entry_price": 3580,
            "stop_loss": 3610,
            "take_profit": 3520,
            "target_position_size": 5,
            "actual_position_size": 5,
            "filled_percentage": 100,
            "risk_amount": 150,
            "risk_percentage": 0.001,
            "dynamic_coefficient": 0.4,
            "market_stage": "震荡市",
            "trade_role": "守夜人",
            "signal_confidence": 0.6,
            "status": "closed",
            "exit_price": 3590,
            "exit_time": datetime.now() - timedelta(days=15),
            "pnl": -50,
            "exit_reason": "stop_loss"
        }
    ]
    
    system.executor.trade_log.extend(mock_trades)
    system.monthly_review()
    
    print("\n" + "=" * 60)
    print("策略框架说明:")
    print("1. 市场阶段诊断: 趋势市/震荡市/转折市")
    print("2. 交易角色定位: 农场主/守夜人/侦察兵")
    print("3. 信号检测: 突破回踩/区间反转/转折试探")
    print("4. 动态仓位: 根据市场阶段动态调整")
    print("5. 风险管理: 严格的止损止盈设置")
    print("6. 交易复盘: 按阶段和角色分析")
    print("=" * 60)
    
    return system

if __name__ == "__main__":
    trading_system = main()
