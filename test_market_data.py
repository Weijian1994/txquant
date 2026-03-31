# -*- coding: utf-8 -*-
"""
测试市场数据分析
"""
import pandas as pd
import numpy as np
from datetime import datetime
from tqsdk import TqApi, TqAuth
import os
import sys

# 添加项目根目录到路径
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# 导入配置
from backend.app.config import settings

# 测试品种
symbol = "ag2608"
exchange = "SHFE"
tqsdk_symbol = f"{exchange}.{symbol}"

print(f"获取 {tqsdk_symbol} 的K线数据...")

# 连接TQSDK
api = TqApi(auth=TqAuth(settings.future_sim_account_id, settings.future_sim_password))
try:
    # 获取15分钟K线数据
    klines = api.get_kline_serial(tqsdk_symbol, duration_seconds=60*15, data_length=200)
    
    # 转换为DataFrame
    df = pd.DataFrame({
        'datetime': klines['datetime'],
        'open': klines['open'],
        'high': klines['high'],
        'low': klines['low'],
        'close': klines['close'],
        'volume': klines['volume']
    })
    
    # 计算技术指标
    df['ma20'] = df['close'].rolling(20).mean()
    df['ma60'] = df['close'].rolling(60).mean()
    df['ma120'] = df['close'].rolling(120).mean()
    df['volume_ma20'] = df['volume'].rolling(20).mean()
    
    # 计算支撑和阻力位
    df['support'] = df['low'].rolling(20).min()
    df['resistance'] = df['high'].rolling(20).max()
    
    # 显示最新数据
    print("\n最新K线数据:")
    latest = df.iloc[-1]
    print(f"时间: {datetime.fromtimestamp(latest['datetime']/1e9)}")
    print(f"开盘: {latest['open']:.2f}")
    print(f"最高: {latest['high']:.2f}")
    print(f"最低: {latest['low']:.2f}")
    print(f"收盘: {latest['close']:.2f}")
    print(f"成交量: {latest['volume']:.0f}")
    print(f"20日均价: {latest['ma20']:.2f}")
    print(f"60日均价: {latest['ma60']:.2f}")
    print(f"120日均价: {latest['ma120']:.2f}")
    print(f"20日平均成交量: {latest['volume_ma20']:.0f}")
    print(f"支撑位: {latest['support']:.2f}")
    print(f"阻力位: {latest['resistance']:.2f}")
    
    # 计算信号检测条件
    current_price = latest['close']
    resistance = latest['resistance']
    support = latest['support']
    volume = latest['volume']
    avg_volume = latest['volume_ma20']
    ma20 = latest['ma20']
    ma60 = latest['ma60']
    ma120 = latest['ma120']
    
    print("\n信号检测条件:")
    print(f"价格 > 阻力位 * 1.0005: {current_price > resistance * 1.0005}")
    print(f"价格 < 支撑位 * 0.9995: {current_price < support * 0.9995}")
    print(f"成交量 > 平均成交量 * 1.1: {volume > avg_volume * 1.1}")
    print(f"成交量 > 平均成交量 * 1.2: {volume > avg_volume * 1.2}")
    print(f"MA20 > MA60 > MA120: {ma20 > ma60 > ma120}")
    print(f"MA20 < MA60 < MA120: {ma20 < ma60 < ma120}")
    
    # 检查高点和低点趋势
    if len(df) >= 20:
        recent_highs = df['high'].iloc[-20:]
        recent_lows = df['low'].iloc[-20:]
        higher_highs = recent_highs.iloc[-1] > recent_highs.iloc[-10]
        higher_lows = recent_lows.iloc[-1] > recent_lows.iloc[-10]
        lower_lows = recent_lows.iloc[-1] < recent_lows.iloc[-10]
        lower_highs = recent_highs.iloc[-1] < recent_highs.iloc[-10]
        
        print("\n趋势确认:")
        print(f"更高的高点: {higher_highs}")
        print(f"更高的低点: {higher_lows}")
        print(f"更低的低点: {lower_lows}")
        print(f"更低的高点: {lower_highs}")
finally:
    api.close()
