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
warnings.filterwarnings('ignore')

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
    """市场阶段诊断器"""
    
    def __init__(self, window=20):
        self.window = window
    
    def diagnose(self, df: pd.DataFrame) -> MarketDiagnosis:
        """诊断当前市场阶段"""
        # 计算技术指标
        indicators = self._calculate_indicators(df)
        
        # 判断趋势方向
        direction = self._detect_trend_direction(df, indicators)
        
        # 判断市场阶段
        stage, strength, confidence = self._detect_market_stage(df, indicators, direction)
        
        # 确定交易角色
        role = self._determine_role(stage, strength)
        
        # 识别关键价位
        key_levels = self._identify_key_levels(df, stage, direction)
        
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
        """计算技术指标"""
        close = df['close'].values
        high = df['high'].values
        low = df['low'].values
        
        # 移动平均线
        ma20 = pd.Series(close).rolling(20).mean().iloc[-1]
        ma60 = pd.Series(close).rolling(60).mean().iloc[-1]
        ma_ratio = abs(ma20 - ma60) / ma60 if ma60 != 0 else 0
        
        # ADX 趋势强度
        adx = self._calculate_adx(high, low, close)
        
        # ATR 波动率
        atr = self._calculate_atr(high, low, close)
        atr_percent = atr / close[-1] if close[-1] != 0 else 0
        
        # RSI
        rsi = self._calculate_rsi(close)
        
        # 布林带
        bb_upper, bb_middle, bb_lower = self._calculate_bbands(close)
        bb_width = (bb_upper - bb_lower) / bb_middle if bb_middle != 0 else 0
        
        # 成交量
        volume = df['volume'].values
        volume_ma = pd.Series(volume).rolling(20).mean().iloc[-1]
        volume_ratio = volume[-1] / volume_ma if volume_ma > 0 else 1
        
        # MACD
        macd_divergence = self._calculate_macd_divergence(close)
        
        return {
            'ma20': ma20,
            'ma60': ma60,
            'ma_ratio': ma_ratio,
            'adx': adx,
            'atr_percent': atr_percent,
            'rsi': rsi,
            'bb_width': bb_width,
            'volume_ratio': volume_ratio,
            'macd_divergence': macd_divergence,
            'close': close[-1]
        }
    
    def _calculate_adx(self, high, low, close, period=14):
        """计算 ADX"""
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
    
    def _calculate_atr(self, high, low, close, period=14):
        """计算 ATR"""
        tr = np.maximum(high[1:] - low[1:], np.maximum(abs(high[1:] - close[:-1]), abs(low[1:] - close[:-1])))
        atr = pd.Series(tr).rolling(period).mean()
        return atr.iloc[-1] if len(atr) > 0 else 0
    
    def _calculate_rsi(self, close, period=14):
        """计算 RSI"""
        delta = np.diff(close)
        gain = np.where(delta > 0, delta, 0)
        loss = np.where(delta < 0, -delta, 0)
        
        avg_gain = pd.Series(gain).rolling(period).mean()
        avg_loss = pd.Series(loss).rolling(period).mean()
        
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        
        return rsi.iloc[-1] if len(rsi) > 0 else 50
    
    def _calculate_bbands(self, close, period=20, std_dev=2):
        """计算布林带"""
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
        volume = df['volume'].values
        
        ma20 = indicators['ma20']
        ma60 = indicators['ma60']
        volume_ratio = indicators['volume_ratio']
        
        current_price = close[-1]
        
        # 计算 MA 的差异百分比
        ma_diff_pct = (ma20 - ma60) / ma60
        
        # 计算最近N天的成交量变化
        recent_volume = volume[-10:]
        avg_volume = np.mean(recent_volume)
        volume_trend = recent_volume[-1] / avg_volume if avg_volume > 0 else 1
        
        # 判断逻辑：优先看价格相对于 MA 的位置
        # 上升趋势：价格 > MA20，且 MA20 >= MA60（或接近）
        # 加入成交量分析：回调时缩量
        if current_price > ma20 and ma20 >= ma60 * 0.998:
            # 检查是否有缩量回调
            if len(close) >= 5:
                recent_close = close[-5:]
                if recent_close[-1] < recent_close[-2] and volume_trend < 1.0:
                    # 缩量回调，确认上涨趋势
                    return TrendDirection.UP
            return TrendDirection.UP
        
        # 下降趋势：价格 < MA20，且 MA20 <= MA60（或接近）
        # 加入成交量分析：反弹时缩量
        elif current_price < ma20 and ma20 <= ma60 * 1.002:
            # 检查是否有缩量反弹
            if len(close) >= 5:
                recent_close = close[-5:]
                if recent_close[-1] > recent_close[-2] and volume_trend < 1.0:
                    # 缩量反弹，确认下跌趋势
                    return TrendDirection.DOWN
            return TrendDirection.DOWN
        
        # 强上升：MA20 明显 > MA60，价格 > MA20
        elif ma_diff_pct > 0.005 and current_price > ma20:
            return TrendDirection.UP
        
        # 强下降：MA20 明显 < MA60，价格 < MA20
        elif ma_diff_pct < -0.005 and current_price < ma20:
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
        
        # 趋势市特征评分（更严格）
        trending_score = 0
        if adx > 22:  # 提高到 22（更严格）
            trending_score += 3
        if ma_ratio > 0.020:  # 提高到 0.020（更严格）
            trending_score += 2
        if volume_ratio > 1.0:  # 提高到 1.0（更严格）
            trending_score += 1
        
        # 震荡市特征评分（更严格）
        ranging_score = 0
        if adx < 25:  # 降低到 25（更严格）
            ranging_score += 3
        if bb_width < 0.15:  # 降低到 0.15（更严格）
            ranging_score += 2
        if 0.010 < ma_ratio < 0.08:  # 调整范围（更严格）
            ranging_score += 1
        
        # 转折市特征评分（更严格）
        turning_score = 0
        if atr_percent > 0.015:  # 提高到 0.015（更严格）
            turning_score += 2
        if abs(macd_divergence) > 0.20:  # 提高到 0.20（更严格）
            turning_score += 2
        if volume_ratio > 1.2:  # 提高到 1.2（更严格）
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
    
    def _identify_key_levels(self, df: pd.DataFrame, stage: MarketStage, direction: TrendDirection) -> Dict[str, float]:
        """识别关键价位"""
        close = df['close'].iloc[-1]
        
        recent_high = df['high'].rolling(20).max().iloc[-1]
        recent_low = df['low'].rolling(20).min().iloc[-1]
        
        resistance = recent_high
        support = recent_low
        
        ma20 = pd.Series(df['close']).rolling(20).mean().iloc[-1]
        ma60 = pd.Series(df['close']).rolling(60).mean().iloc[-1]
        
        bb_upper, bb_middle, bb_lower = self._calculate_bbands(df['close'].values)
        
        key_levels = {
            'recent_high': recent_high,
            'recent_low': recent_low,
            'support': min(support, bb_lower, ma20),
            'resistance': max(resistance, bb_upper, ma20),
            'ma20': ma20,
            'ma60': ma60,
            'bb_upper': bb_upper,
            'bb_lower': bb_lower,
            'current_price': close
        }
        
        return key_levels

# ==================== 突破回踩信号检测模块 ====================

class BreakoutPullbackDetector:
    """突破回踩信号检测器"""
    
    def __init__(self, confirmation_period=3):
        self.confirmation_period = confirmation_period
    
    def detect_signals(self, df: pd.DataFrame, market_diagnosis: MarketDiagnosis) -> List[TradingSignal]:
        """检测突破回踩信号"""
        signals = []
        
        close = df['close']
        high = df['high']
        low = df['low']
        volume = df['volume']
        
        key_levels = market_diagnosis.key_levels
        stage = market_diagnosis.stage
        direction = market_diagnosis.direction
        
        # 根据市场阶段采用不同策略
        if stage == MarketStage.TRENDING:
            signals.extend(self._detect_trend_breakout(df, market_diagnosis))
        elif stage == MarketStage.RANGING:
            signals.extend(self._detect_range_reversal(df, market_diagnosis))
        elif stage == MarketStage.TURNING:
            signals.extend(self._detect_turning_test(df, market_diagnosis))
        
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
        avg_volume = volume_ma.iloc[-1]
        
        range_width = resistance - support
        
        # 趋势确认：检查高点和低点的演变
        if len(close) >= 10:
            recent_highs = high.iloc[-10:]
            recent_lows = low.iloc[-10:]
            
            # 检查高点是否抬高，低点是否抬高（上涨趋势确认）
            higher_highs = recent_highs.iloc[-1] > recent_highs.iloc[-5]
            higher_lows = recent_lows.iloc[-1] > recent_lows.iloc[-5]
            
            # 检查低点是否降低，高点是否降低（下跌趋势确认）
            lower_lows = recent_lows.iloc[-1] < recent_lows.iloc[-5]
            lower_highs = recent_highs.iloc[-1] < recent_highs.iloc[-5]
        else:
            higher_highs = False
            higher_lows = False
            lower_lows = False
            lower_highs = False
        
        # 向上突破检测 - 加入趋势确认
        if current_price > resistance:
            if current_volume > avg_volume * 0.8:  # 提高到 0.8（更严格）
                # 趋势确认：高点抬高，低点抬高
                if higher_highs and higher_lows:
                    pullback_level = resistance
                    stop_loss = support
                    take_profit = resistance + (resistance - support) * 1.2  # 提高到 1.2（更好的盈亏比）
                    
                    signal = TradingSignal(
                        symbol="SYMBOL",
                        direction='BUY',
                        entry_price=pullback_level,
                        stop_loss=stop_loss,
                        take_profit=take_profit,
                        risk_reward_ratio=1.2,  # 提高到 1.2
                        confidence=0.60,  # 提高到 0.60 因为有趋势确认
                        market_stage=MarketStage.TRENDING,
                        signal_type='突破回踩'
                    )
                    signals.append(signal)
        
        # 向下跌破检测 - 加入趋势确认
        elif current_price < support:
            if current_volume > avg_volume * 0.8:  # 提高到 0.8（更严格）
                # 趋势确认：低点降低，高点降低
                if lower_lows and lower_highs:
                    pullback_level = support
                    stop_loss = resistance
                    take_profit = support - (resistance - support) * 1.2  # 提高到 1.2（更好的盈亏比）
                    
                    signal = TradingSignal(
                        symbol="SYMBOL",
                        direction='SELL',
                        entry_price=pullback_level,
                        stop_loss=stop_loss,
                        take_profit=take_profit,
                        risk_reward_ratio=1.2,  # 提高到 1.2
                        confidence=0.60,  # 提高到 0.60 因为有趋势确认
                        market_stage=MarketStage.TRENDING,
                        signal_type='突破回踩'
                    )
                    signals.append(signal)
        
        # 靠近阻力位的做多信号 - 更严格的范围
        elif current_price > resistance - range_width * 0.35:  # 降低到 0.35（更严格）
            if current_volume > avg_volume * 0.8:  # 提高到 0.8（更严格）
                # 趋势确认：高点抬高，低点抬高
                if higher_highs and higher_lows:
                    price_risk = current_price - support
                    take_profit_price = current_price + price_risk * 1.0  # 提高到 1.0（更好的盈亏比）
                    
                    signal = TradingSignal(
                        symbol="SYMBOL",
                        direction='BUY',
                        entry_price=current_price,
                        stop_loss=support,
                        take_profit=take_profit_price,
                        risk_reward_ratio=1.0,  # 提高到 1.0
                        confidence=0.50,  # 提高到 0.50 因为有趋势确认
                        market_stage=MarketStage.TRENDING,
                        signal_type='靠近阻力'
                    )
                    signals.append(signal)
        
        # 靠近支撑位的做空信号 - 更严格的范围
        elif current_price < support + range_width * 0.35:  # 降低到 0.35（更严格）
            if current_volume > avg_volume * 0.8:  # 提高到 0.8（更严格）
                # 趋势确认：低点降低，高点降低
                if lower_lows and lower_highs:
                    price_risk = resistance - current_price
                    take_profit_price = current_price - price_risk * 1.0  # 提高到 1.0（更好的盈亏比）
                    
                    signal = TradingSignal(
                        symbol="SYMBOL",
                        direction='SELL',
                        entry_price=current_price,
                        stop_loss=resistance,
                        take_profit=take_profit_price,
                        risk_reward_ratio=1.0,  # 提高到 1.0
                        confidence=0.50,  # 提高到 0.50 因为有趋势确认
                        market_stage=MarketStage.TRENDING,
                        signal_type='靠近支撑'
                    )
                    signals.append(signal)
        
        return signals
    
    def _detect_range_reversal(self, df: pd.DataFrame, diagnosis: MarketDiagnosis) -> List[TradingSignal]:
        """检测区间反转信号"""
        signals = []
        close = df['close']
        high = df['high']
        low = df['low']
        volume = df['volume']
        
        key_levels = diagnosis.key_levels
        resistance = key_levels['resistance']
        support = key_levels['support']
        current_price = close.iloc[-1]
        
        range_width = resistance - support
        
        # 靠近上边界，寻找做空信号 - 更严格的范围
        if current_price > resistance - range_width * 0.40:  # 降低到 0.40（更严格）
            # 条件1：反转K线（优先）
            if self._is_reversal_candle(df, direction='SELL'):
                signal = TradingSignal(
                    symbol="SYMBOL",
                    direction='SELL',
                    entry_price=current_price,
                    stop_loss=resistance + range_width * 0.15,  # 降低到 0.15（更严格）
                    take_profit=support,
                    risk_reward_ratio=2.0,
                    confidence=0.55,  # 提高到 0.55
                    market_stage=MarketStage.RANGING,
                    signal_type='区间反转'
                )
                signals.append(signal)
            # 条件2：或者价格非常接近阻力（更严格）
            elif current_price > resistance - range_width * 0.20:  # 降低到 0.20（更严格）
                signal = TradingSignal(
                    symbol="SYMBOL",
                    direction='SELL',
                    entry_price=current_price,
                    stop_loss=resistance + range_width * 0.15,  # 降低到 0.15（更严格）
                    take_profit=support,
                    risk_reward_ratio=2.0,
                    confidence=0.45,  # 提高到 0.45
                    market_stage=MarketStage.RANGING,
                    signal_type='靠近阻力'
                )
                signals.append(signal)
        
        # 靠近下边界，寻找做多信号 - 更严格的范围
        elif current_price < support + range_width * 0.40:  # 降低到 0.40（更严格）
            # 条件1：反转K线（优先）
            if self._is_reversal_candle(df, direction='BUY'):
                signal = TradingSignal(
                    symbol="SYMBOL",
                    direction='BUY',
                    entry_price=current_price,
                    stop_loss=support - range_width * 0.15,  # 降低到 0.15（更严格）
                    take_profit=resistance,
                    risk_reward_ratio=2.0,
                    confidence=0.55,  # 提高到 0.55
                    market_stage=MarketStage.RANGING,
                    signal_type='区间反转'
                )
                signals.append(signal)
            # 条件2：或者价格非常接近支撑（更严格）
            elif current_price < support + range_width * 0.20:  # 降低到 0.20（更严格）
                signal = TradingSignal(
                    symbol="SYMBOL",
                    direction='BUY',
                    entry_price=current_price,
                    stop_loss=support - range_width * 0.15,  # 降低到 0.15（更严格）
                    take_profit=resistance,
                    risk_reward_ratio=2.0,
                    confidence=0.45,  # 提高到 0.45
                    market_stage=MarketStage.RANGING,
                    signal_type='靠近支撑'
                )
                signals.append(signal)
        
        return signals
    
    def _detect_turning_test(self, df: pd.DataFrame, diagnosis: MarketDiagnosis) -> List[TradingSignal]:
        """检测转折试探信号"""
        signals = []
        close = df['close']
        high = df['high']
        low = df['low']
        volume = df['volume']
        
        key_levels = diagnosis.key_levels
        resistance = key_levels['resistance']
        support = key_levels['support']
        current_price = close.iloc[-1]
        
        # 检查最近的蜡烛线是否形成反转形态
        if len(df) >= 3:
            # 向上试探后反转（看跌）
            if high.iloc[-1] > resistance and close.iloc[-1] < close.iloc[-2]:
                signal = TradingSignal(
                    symbol="SYMBOL",
                    direction='SELL',
                    entry_price=current_price,
                    stop_loss=high.iloc[-1] + (high.iloc[-1] - support) * 0.08,  # 降低到 0.08（更严格）
                    take_profit=support,
                    risk_reward_ratio=1.5,
                    confidence=0.50,  # 提高到 0.50
                    market_stage=MarketStage.TURNING,
                    signal_type='转折试探'
                )
                signals.append(signal)
            
            # 向下试探后反转（看涨）
            elif low.iloc[-1] < support and close.iloc[-1] > close.iloc[-2]:
                signal = TradingSignal(
                    symbol="SYMBOL",
                    direction='BUY',
                    entry_price=current_price,
                    stop_loss=low.iloc[-1] - (resistance - low.iloc[-1]) * 0.08,  # 降低到 0.08（更严格）
                    take_profit=resistance,
                    risk_reward_ratio=1.5,
                    confidence=0.50,  # 提高到 0.50
                    market_stage=MarketStage.TURNING,
                    signal_type='转折试探'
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
    
    def __init__(self, total_capital=100000, base_risk_percent=0.02):
        self.total_capital = total_capital
        self.base_risk_percent = base_risk_percent
    
    def calculate_position(self, signal: TradingSignal, market_diagnosis: MarketDiagnosis) -> PositionSizing:
        """计算动态仓位"""
        
        # 根据市场阶段确定动态系数
        dynamic_coefficient = self._get_dynamic_coefficient(market_diagnosis)
        
        # 计算风险金额
        risk_amount = self.total_capital * self.base_risk_percent * dynamic_coefficient
        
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
        # 根据文档：初始仓位建议控制在总资金的10%以内
        max_position = self.total_capital * 0.1 / signal.entry_price
        
        # 取最小值，但允许小数手数
        final_position = min(position_size, max_position)
        
        # 如果计算出来小于0.1手，不交易（提高最小手数）
        if final_position < 0.1:
            final_position = 0
        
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
            # 文档：趋势市可适当增加仓位
            return 1.0 + (strength / 10) * 0.4  # 调整为 0.4，趋势市可以更积极
        elif stage == MarketStage.RANGING:
            # 震荡市：保守操作
            return 1.0 + (strength / 10) * 0.15  # 保持保守
        elif stage == MarketStage.TURNING:
            # 转折市：最保守
            return max(0.5, (strength / 10) * 0.15)  # 更保守，最小值 0.5
        else:
            return 1.0

# ==================== 交易执行与风险管理模块 ====================

class TradeExecutor:
    """交易执行器"""
    
    def __init__(self, position_manager: DynamicPositionManager):
        self.position_manager = position_manager
        self.trade_log = []
        self.positions = {}
    
    def execute_trade(self, signal: TradingSignal, market_diagnosis: MarketDiagnosis) -> Dict:
        """执行交易"""
        
        # 计算仓位
        position_sizing = self.position_manager.calculate_position(signal, market_diagnosis)
        
        # 检查是否符合入场条件
        if not self._check_entry_conditions(signal, position_sizing, market_diagnosis):
            return {"status": "rejected", "reason": "入场条件不满足"}
        
        # 创建交易记录
        trade_record = {
            "timestamp": datetime.now(),
            "symbol": signal.symbol,
            "direction": signal.direction,
            "entry_price": signal.entry_price,
            "stop_loss": signal.stop_loss,
            "take_profit": signal.take_profit,
            "position_size": position_sizing.position_size,
            "risk_amount": position_sizing.risk_amount,
            "risk_percentage": position_sizing.risk_percentage,
            "dynamic_coefficient": position_sizing.dynamic_coefficient,
            "market_stage": market_diagnosis.stage.value,
            "trade_role": market_diagnosis.role.value,
            "signal_confidence": signal.confidence,
            "market_diagnosis_confidence": market_diagnosis.confidence,
            "status": "open"
        }
        
        self.trade_log.append(trade_record)
        self.positions[signal.symbol] = trade_record
        
        return {"status": "executed", "trade_record": trade_record}
    
    def _check_entry_conditions(self, signal: TradingSignal, position_sizing: PositionSizing, market_diagnosis: MarketDiagnosis) -> bool:
        """检查入场条件 - 无条件成交"""
        # 只要有信号就立即成交
        return True
    
    def monitor_and_close(self, current_price: float, symbol: str) -> List[Dict]:
        """监控并平仓"""
        closed_trades = []
        
        if symbol not in self.positions:
            return closed_trades
        
        position = self.positions[symbol]
        
        # 跟踪止损策略
        # 根据文档：设置追踪止损，当价格向有利方向移动时，止损位也相应调整
        if position['direction'] == 'BUY':
            # 检查是否需要调整止损位（跟踪止损）
            # 当价格上涨一定幅度时，调整止损位
            profit = current_price - position['entry_price']
            if profit > 0:
                # 计算新的止损位：当前价格 - 一定比例的利润
                new_stop_loss = current_price - (profit * 0.5)  # 保留50%的利润
                if new_stop_loss > position['stop_loss']:
                    position['stop_loss'] = new_stop_loss
            
            # 检查止损和止盈
            if current_price <= position['stop_loss']:
                closed_trades.append(self._close_trade(position, current_price, "stop_loss"))
            elif current_price >= position['take_profit']:
                closed_trades.append(self._close_trade(position, current_price, "take_profit"))
        elif position['direction'] == 'SELL':
            # 检查是否需要调整止损位（跟踪止损）
            # 当价格下跌一定幅度时，调整止损位
            profit = position['entry_price'] - current_price
            if profit > 0:
                # 计算新的止损位：当前价格 + 一定比例的利润
                new_stop_loss = current_price + (profit * 0.5)  # 保留50%的利润
                if new_stop_loss < position['stop_loss']:
                    position['stop_loss'] = new_stop_loss
            
            # 检查止损和止盈
            if current_price >= position['stop_loss']:
                closed_trades.append(self._close_trade(position, current_price, "stop_loss"))
            elif current_price <= position['take_profit']:
                closed_trades.append(self._close_trade(position, current_price, "take_profit"))
        
        return closed_trades
    
    def _close_trade(self, position: Dict, exit_price: float, exit_reason: str) -> Dict:
        """平仓"""
        
        # 计算盈亏
        if position['direction'] == 'BUY':
            pnl = (exit_price - position['entry_price']) * position['position_size']
        else:
            pnl = (position['entry_price'] - exit_price) * position['position_size']
        
        # 更新交易记录
        position['exit_price'] = exit_price
        position['exit_time'] = datetime.now()
        position['pnl'] = pnl
        position['exit_reason'] = exit_reason
        position['status'] = "closed"
        
        # 从持仓中移除
        if position['symbol'] in self.positions:
            del self.positions[position['symbol']]
        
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

# ==================== 主交易系统类 ====================

class TradingSystem:
    """主交易系统"""
    
    def __init__(self, total_capital=100000):
        self.total_capital = total_capital
        self.diagnoser = MarketStageDiagnoser()
        self.signal_detector = BreakoutPullbackDetector()
        self.position_manager = DynamicPositionManager(total_capital)
        self.executor = TradeExecutor(self.position_manager)
        self.analyzer = TradeAnalyzer()
        self.trade_log = []
    
    def execute_strategy(self, symbol: str, df: pd.DataFrame):
        """执行策略"""
        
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
            
            # 计算仓位
            position_sizing = self.position_manager.calculate_position(signal, diagnosis)
            
            print(f"\n信号 {i}: {signal.direction:4} | {signal.signal_type}")
            print(f"  入场: {signal.entry_price:10.2f} | 止损: {signal.stop_loss:10.2f} | 止盈: {signal.take_profit:10.2f}")
            print(f"  盈亏比: {signal.risk_reward_ratio:4.1f} | 信号置信度: {signal.confidence:5.1%}")
            print(f"  动态系数: {position_sizing.dynamic_coefficient:5.2f} | 建议仓位: {position_sizing.position_size:3.0f} 手")
            print(f"  风险金额: ¥{position_sizing.risk_amount:8.2f} | 风险比例: {position_sizing.risk_percentage:5.2%}")
            
            # 模拟执行
            result = self.executor.execute_trade(signal, diagnosis)
            if result["status"] == "executed":
                print(f"  ✅ 交易已执行")
            else:
                print(f"  ❌ 交易被拒绝: {result['reason']}")
        
        print(f"{'='*60}\n")
    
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
        try:
            if not self.ak_initialized:
                print("[WARN] AKShare 未初始化")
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
            
            # 处理日期格式
            df['datetime'] = pd.to_datetime(df['datetime'])
            df.set_index('datetime', inplace=True)
            
            # 按时间排序
            df = df.sort_index()
            
            # 取最近的 count 条数据
            df = df.tail(count)
            
            print(f"[OK] 获取 {len(df)} 根 K 线数据: {symbol}")
            return df
        
        except Exception as e:
            print(f"[ERROR] 获取 K 线数据失败: {e}")
            return None
    
    def get_current_price(self, symbol: str) -> float:
        """获取当前价格"""
        try:
            if not self.ak_initialized:
                return None
            
            # 获取实时行情
            df = self.ak.stock_zh_a_spot_em()
            stock_data = df[df['代码'] == symbol]
            if not stock_data.empty:
                return stock_data['最新价'].iloc[0]
            else:
                return None
        
        except Exception as e:
            print(f"[ERROR] 获取当前价格失败: {e}")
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
    
    def __init__(self, total_capital=100000):
        super().__init__(total_capital)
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
            print(f"  风险金额: ¥{position_sizing.risk_amount:8.2f} | 风险比例: {position_sizing.risk_percentage:5.2%}")
            
            # 模拟执行
            result = self.executor.execute_trade(signal, diagnosis)
            if result["status"] == "executed":
                # 更新持仓为股数
                result["trade_record"]["position_size"] = stock_position
                print(f"  ✅ 交易已执行")
            else:
                print(f"  ❌ 交易被拒绝: {result['reason']}")
        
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
            "position_size": 10,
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
            "position_size": 5,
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