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

# 导入交易规则
try:
    from app.services.trading_rules import TradingRules
except ImportError:
    # 兼容回测环境直接运行
    import sys
    import os
    # 尝试将项目根目录和后端服务目录添加到路径中
    current_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(current_dir)
    backend_path = os.path.join(project_root, 'backend')
    
    for path in [project_root, backend_path]:
        if path not in sys.path:
            sys.path.append(path)
    
    try:
        from app.services.trading_rules import TradingRules
    except ImportError:
        print("警告: 无法导入 app.services.trading_rules，请确保 PYTHONPATH 包含 backend 目录")
        raise

warnings.filterwarnings('ignore')

logger = logging.getLogger(__name__)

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
        
        # 移动平均线
        ma20 = pd.Series(close).rolling(20).mean().iloc[-1]  # 20日均线
        ma60 = pd.Series(close).rolling(60).mean().iloc[-1]  # 60日均线
        ma_ratio = abs(ma20 - ma60) / ma60 if ma60 != 0 else 0  # 均线差异比例
        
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
        
        # 中国市场调整：更适合A股和期货市场的参数
        # 趋势市特征评分
        trending_score = 0
        if adx > 20:  # 中国市场调整：降低到 20，更符合中国市场特点
            trending_score += 3
        if ma_ratio > 0.015:  # 中国市场调整：降低到 0.015
            trending_score += 2
        if volume_ratio > 1.1:  # 中国市场调整：提高到 1.1，更注重成交量
            trending_score += 1
        
        # 震荡市特征评分
        ranging_score = 0
        if adx < 22:  # 中国市场调整：降低到 22
            ranging_score += 3
        if bb_width < 0.12:  # 中国市场调整：降低到 0.12，更符合中国市场波动性
            ranging_score += 2
        if 0.008 < ma_ratio < 0.06:  # 中国市场调整：调整范围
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
        
        根据市场阶段采用不同的信号检测策略，只在趋势市且置信度较高时生成信号
        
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
        
        # 根据市场阶段采用不同策略
        if stage == MarketStage.TRENDING and market_diagnosis.confidence > 0.4:
            signals.extend(self._detect_trend_breakout(df, market_diagnosis))
        elif stage == MarketStage.RANGING and market_diagnosis.confidence > 0.5:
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
            ma20 = close.rolling(20).mean().iloc[-1]
            ma60 = close.rolling(60).mean().iloc[-1]
            ma120 = close.rolling(120).mean().iloc[-1]
            
            # RSI确认
            delta = close.diff()
            gain = (delta.where(delta > 0, 0)).rolling(14).mean().iloc[-1]
            loss = (-delta.where(delta < 0, 0)).rolling(14).mean().iloc[-1]
            rsi = 100 - (100 / (1 + (gain / loss))) if loss > 0 else 70
        else:
            return signals  # 数据不足，不生成信号
        
        # 成交量确认：需要放量（中国市场调整：更注重成交量）
        if current_volume < avg_volume * 1.3:
            return signals  # 成交量不足，不生成信号
        
        # 向上突破检测 - 中国市场调整：更符合A股特点，降低突破阈值
        if current_price > resistance * 1.001 and higher_highs and higher_lows:
            # 增加均线排列确认
            if ma20 > ma60 > ma120:
                # 增加成交量确认
                if current_volume > avg_volume * 1.5:
                    signals.extend(self._generate_buy_signal(
                        current_price, resistance, support, range_width, 
                        ma20, ma60, ma120, rsi
                    ))
        
        # 向下跌破检测 - 中国市场调整：更符合A股特点，降低突破阈值
        elif current_price < support * 0.999 and lower_lows and lower_highs:
            # 增加均线排列确认
            if ma20 < ma60 < ma120:
                # 增加成交量确认
                if current_volume > avg_volume * 1.5:
                    signals.extend(self._generate_sell_signal(
                        current_price, resistance, support, range_width, 
                        ma20, ma60, ma120, rsi
                    ))
        
        return signals
    
    def _generate_buy_signal(self, current_price, resistance, support, range_width, 
                           ma20, ma60, ma120, rsi) -> List[TradingSignal]:
        """生成买入信号"""
        signals = []
        
        # 移动平均线排列确认
        if ma20 > ma60 > ma120:
            # RSI确认（避免超买）
            if rsi < 70:
                # 计算突破强度
                breakout_strength = (current_price - resistance) / range_width
                
                # 动态调整止损止盈（中国市场调整：更保守的止损）
                stop_loss = max(support, current_price - range_width * 0.6)  # 更保守的止损
                take_profit = resistance + range_width * (0.8 + breakout_strength)  # 更合理的止盈
                
                # 计算风险回报比
                risk_reward_ratio = (take_profit - current_price) / (current_price - stop_loss)
                
                # 计算信号置信度
                confidence = min(0.7 + breakout_strength * 0.2, 0.95)
                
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
                           ma20, ma60, ma120, rsi) -> List[TradingSignal]:
        """生成卖出信号"""
        signals = []
        
        # 移动平均线排列确认
        if ma20 < ma60 < ma120:
            # RSI确认（避免超卖）
            if rsi > 30:
                # 计算突破强度
                breakout_strength = (support - current_price) / range_width
                
                # 动态调整止损止盈（中国市场调整：更保守的止损）
                stop_loss = min(resistance, current_price + range_width * 0.6)  # 更保守的止损
                take_profit = support - range_width * (0.8 + breakout_strength)  # 更合理的止盈
                
                # 计算风险回报比
                risk_reward_ratio = (current_price - take_profit) / (stop_loss - current_price)
                
                # 计算信号置信度
                confidence = min(0.7 + breakout_strength * 0.2, 0.95)
                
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
                'base_risk': 0.012,  # 股票基础风险（优化）
                'max_position_ratio': 0.10,  # 单只股票最大仓位比例（优化）
                'liquidity_threshold': 800000000  # 流动性阈值（优化）
            },
            'futures': {
                'base_risk': 0.018,  # 期货基础风险（优化）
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
        
        # 取最小值，但允许小数手数
        final_position = min(position_size, max_position)
        
        # 如果计算出来小于0.01手，允许交易（降低最小手数以确保回测有成交）
        # 注意：实盘交易时需要根据具体品种设置最小手数
        if final_position < 0.01:
            final_position = max(final_position, 0.01)
        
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

class TradeExecutor:
    """交易执行器"""
    
    def __init__(self, position_manager: DynamicPositionManager, is_backtest=False, is_simulation=False):
        self.position_manager = position_manager
        self.trade_log = []
        self.positions = {}
        self.is_backtest = is_backtest
        self.is_simulation = is_simulation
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
            
            # 创建交易记录
            trade_record = {
                "timestamp": datetime.now(),
                "entry_date": datetime.now().date(),  # 记录入场日期
                "symbol": formatted_symbol,  # 使用格式化后的品种代码
                "original_symbol": signal.symbol,  # 保留原始品种代码
                "direction": signal.direction,
                "entry_price": entry_price,
                "stop_loss": signal.stop_loss,
                "take_profit": signal.take_profit,
                "position_size": position_size,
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
                # xtquant所需字段
                "account": None,  # 资金账号对象，需要在实际使用时设置
                "price_type": 1,  # 默认使用限价单（xtconstant.FIX_PRICE）
                "strategy_name": "trading_system",  # 策略名称
                "order_remark": f"{signal.signal_type}_{market_diagnosis.stage.value}"  # 委托备注
            }
            
            self.trade_log.append(trade_record)
            self.positions[formatted_symbol] = trade_record  # 使用格式化后的品种代码作为键
            self.trade_entry_dates[formatted_symbol] = datetime.now().date()  # 记录入场日期
            
            return {"status": "executed", "trade_record": trade_record}
        except Exception as e:
            print(f"执行交易时出错: {e}")
            return {"status": "error", "reason": str(e)}
    
    def _check_entry_conditions(self, signal: TradingSignal, position_sizing: PositionSizing, market_diagnosis: MarketDiagnosis) -> bool:
        """检查入场条件 - 避免重复开仓"""
        # 如果已经有同一品种的持仓，不再开新仓
        if signal.symbol in self.positions:
            return False
        
        # 检查是否为交易时间（回测模式跳过）
        if not (self.is_backtest or self.is_simulation):
            current_time = datetime.now()
            # 获取品种类型
            instrument_type = self._get_instrument_type(signal.symbol)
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
        
        return True
    
    def monitor_and_close(self, current_price: float, symbol: str, current_date=None) -> List[Dict]:
        """监控并平仓"""
        try:
            closed_trades = []
            
            # 格式化品种代码
            instrument_type = self._get_instrument_type(symbol)
            formatted_symbol = self._format_symbol_for_api(symbol, instrument_type)
            
            if formatted_symbol not in self.positions:
                return closed_trades
            
            position = self.positions[formatted_symbol]
            # 使用传入的日期或系统当前日期
            if current_date is None:
                current_date = datetime.now().date()
            
            # 检查是否需要次日平仓
            if formatted_symbol in self.trade_entry_dates:
                entry_date = self.trade_entry_dates[formatted_symbol]
                # 如果当前日期晚于入场日期，强制平仓
                if current_date > entry_date:
                    closed_trades.append(self._close_trade(position, current_price, "next_day_exit"))
                    return closed_trades
            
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
        except Exception as e:
            print(f"监控和平仓时出错: {e}")
            return []
    
    def _close_trade(self, position: Dict, exit_price: float, exit_reason: str) -> Dict:
        """平仓"""
        try:
            symbol = position['symbol']
            # 获取品种类型
            instrument_type = self._get_instrument_type(symbol)
            
            # 应用滑点
            adjusted_exit_price = self._apply_slippage(exit_price, 'SELL' if position['direction'] == 'BUY' else 'BUY', instrument_type)
            
            # 获取合约乘数
            multiplier = position.get('multiplier', TradingRules.get_multiplier(symbol))
            
            # 计算盈亏 (入场价与出场价之差 * 手数 * 乘数)
            if position['direction'] == 'BUY':
                pnl = (adjusted_exit_price - position['entry_price']) * position['position_size'] * multiplier
            else:
                pnl = (position['entry_price'] - adjusted_exit_price) * position['position_size'] * multiplier
            
            # 计算平仓手续费 (使用统一规则)
            exit_fee = self._calculate_fee(symbol, adjusted_exit_price, position['position_size'], instrument_type)
            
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
            
            # 从持仓中移除
            if symbol in self.positions:
                del self.positions[symbol]
            
            # 从交易入场日期记录中移除
            if symbol in self.trade_entry_dates:
                del self.trade_entry_dates[symbol]
            
            return position
        except Exception as e:
            print(f"平仓时出错: {e}")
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
    
    def __init__(self, total_capital=100000, is_backtest=False, is_simulation=False):
        self.total_capital = total_capital
        self.is_backtest = is_backtest
        self.is_simulation = is_simulation
        self.diagnoser = MarketStageDiagnoser()
        self.signal_detector = BreakoutPullbackDetector()
        self.position_manager = DynamicPositionManager(total_capital)
        self.executor = TradeExecutor(self.position_manager, is_backtest, is_simulation)
        self.analyzer = TradeAnalyzer()
        self.trade_log = []
        # 品种系数
        self.liquidity_coeff = 1.0
        self.trend_coeff = 1.0
        self.volatility_coeff = 1.0
        logger.info(f"初始化交易系统: 总资金={total_capital}, 回测模式={is_backtest}, 模拟模式={is_simulation}")
    
    def execute_strategy(self, symbol: str, df: pd.DataFrame, liquidity_coeff=1.0, trend_coeff=1.0, volatility_coeff=1.0):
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
        
        if not signals:
            logger.info(f"【信号检测】{symbol} - 暂无交易信号")
            return []
        
        logger.info(f"【信号检测】{symbol} - 检测到 {len(signals)} 个交易信号")
        
        # 处理交易信号
        for i, signal in enumerate(signals, 1):
            signal.symbol = symbol
            
            # 计算仓位，应用品种系数
            position_sizing = self.position_manager.calculate_position(signal, diagnosis)
            # 根据流动性系数调整仓位大小
            adjusted_position = position_sizing.position_size * liquidity_coeff
            # 根据趋势系数调整止损止盈
            signal.stop_loss = signal.stop_loss * (1 + (1 - volatility_coeff) * 0.1)
            signal.take_profit = signal.take_profit * (1 + (trend_coeff - 1) * 0.1)
            
            print(f"\n信号 {i}: {signal.direction:4} | {signal.signal_type}")
            print(f"  入场: {signal.entry_price:10.2f} | 止损: {signal.stop_loss:10.2f} | 止盈: {signal.take_profit:10.2f}")
            print(f"  盈亏比: {signal.risk_reward_ratio:4.1f} | 信号置信度: {signal.confidence:5.1%}")
            print(f"  动态系数: {position_sizing.dynamic_coefficient:5.2f} | 建议仓位: {adjusted_position:3.0f} 手")
            print(f"  风险金额: ¥{position_sizing.risk_amount:8.2f} | 风险比例: {position_sizing.risk_percentage:5.2%}")
            
            # 模拟执行
            result = self.executor.execute_trade(signal, diagnosis)
            if result["status"] == "executed":
                # 更新持仓大小为调整后的仓位
                result["trade_record"]["position_size"] = adjusted_position
                print(f"  ✅ 交易已执行")
            else:
                print(f"  ❌ 交易被拒绝: {result['reason']}")
        
        print(f"{'='*60}\n")
        return signals
    
    def execute_backtest(self, symbol: str, df: pd.DataFrame, min_data_length: int = 100, verbose: bool = False):
        """执行回测：逐根K线执行策略"""
        
        if len(df) < min_data_length:
            logger.warning(f"[回测] {symbol} 数据长度不足（需要至少 {min_data_length} 根K线），当前长度: {len(df)}")
            return
        
        logger.info(f"【回测开始】{symbol} - 总K线数: {len(df)}, 开始时间: {df.index[0]}, 结束时间: {df.index[-1]}")
        
        # 预计算技术指标，避免重复计算
        close = df['close']
        high = df['high']
        low = df['low']
        volume = df['volume']
        
        # 预计算移动平均线
        ma20 = close.rolling(20).mean()
        ma60 = close.rolling(60).mean()
        ma120 = close.rolling(120).mean()
        
        # 预计算RSI
        delta = close.diff()
        gain = (delta.where(delta > 0, 0)).rolling(14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
        rsi = 100 - (100 / (1 + (gain / loss)))
        rsi = rsi.fillna(50)  # 填充NaN值
        
        # 预计算成交量移动平均线
        volume_ma = volume.rolling(20).mean()
        
        # 从第 min_data_length 根K线开始逐根执行
        trade_count = 0
        total_k_lines = len(df) - min_data_length + 1
        
        for i in range(min_data_length, len(df) + 1):
            # 记录回测进度
            if i % 100 == 0 or i == len(df):
                progress = ((i - min_data_length + 1) / total_k_lines) * 100
                logger.info(f"【回测进度】{symbol} - {progress:.1f}% ({i - min_data_length + 1}/{total_k_lines})")
            
            # 获取到当前K线为止的历史数据（使用视图，避免创建新DataFrame）
            current_df = df.iloc[:i]
            current_time = current_df.index[-1]
            current_price = current_df['close'].iloc[-1]
            current_date = current_time.date()
            
            # 诊断市场阶段
            diagnosis = self.diagnoser.diagnose(current_df)
            
            # 检测交易信号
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
                    logger.debug(f"[{current_time}] 【回测交易】{symbol} - {signal.direction} {signal.signal_type} @ {current_price:.2f} | 仓位: {result['trade_record']['position_size']:.2f}手")
            
            # 监控持仓并平仓
            # 在回测中，传入K线日期而不是系统时间
            closed_trades = self.executor.monitor_and_close(current_price, symbol, current_date)
            for trade in closed_trades:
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
    
    def __init__(self, total_capital=100000, is_backtest=False, is_simulation=False):
        super().__init__(total_capital, is_backtest, is_simulation)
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